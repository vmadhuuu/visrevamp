"""Can annotation conventions act as constraints in the similarity-graph propagation (D1n)?

Free, simulated-reviewer experiment on the full ReFinED test pools, same seeds/budgets as W1b.
Seeds come from the label-free boundary selector (linker-confidence prior) and from random order.
Propagators (HarmonyGNN is not touched):

- D1n: same-population nearest-seed rule with confirmations as negatives (W1b).
- D1n+context: D1n, but a propagated change is kept only if a seed corrected to that target shares
  the mention's context class (AIDA: sports headline prefix vs news; NER tag). A convention's
  scope used as a cannot-link mask.
- D1n+document: D1n plus "one sense per discourse": a correction also applies to unreviewed
  same-surface mentions in the seed's own document (must-link), unless a confirmation sits there.
- D1n+lift: D1n plus generalising each corrected seed into a convention: if the correction changes
  the entity's coarse type (e.g. place -> team, entity -> NIL), the same transformation is applied
  to every unreviewed mention in the seed's full convention scope (any surface; conventions.py
  scope and resolver). Each lifted convention costs one extra authorisation, counted as a
  judgment. This is what "generalise this correction" would do without a consequence preview.
- D1n+lift+preview: the same, but before authorising each lifted convention the reviewer checks
  PREVIEW_K sampled consequences (counted as judgments; wrong ones are corrected directly) and
  authorises it only if at least PREVIEW_ACCEPT of them are right.

Run: python -I src/convention_constraints.py aida_rf aidaclean_rf cweb_rf wnedwiki_rf
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import NIL
from conventions import Resolver, load
from evaluate import CALIBRATION, score
from human_knowledge import HK, Lookups
from methods import Outcome, emb_nn_posneg, organise
from protocol import Reviewer, gold_labels, pool
from refined_corpus import zelda_titles
from selection import SEEDS, _static, boundary_order

BUDGETS = (20, 50)
PREVIEW_K, PREVIEW_ACCEPT = 5, 4


def context_mask(frame: pd.DataFrame, o: Outcome, judgments, ctx: dict[str, tuple]) -> Outcome:
    t = organise(frame, judgments)
    key_of = dict(zip(frame.mention_id, frame.key, strict=True))
    kept = Outcome(changes={}, direct=set(o.direct), abstained=set(o.abstained), notes=o.notes)
    for mid, label in o.changes.items():
        seeds = t.positives.get(key_of[mid], {}).get(label, [])
        if mid in o.direct or any(ctx[s] == ctx[mid] for s in seeds):
            kept.changes[mid] = label
    return kept


def document_must_link(frame: pd.DataFrame, o: Outcome, judgments) -> Outcome:
    t = organise(frame, judgments)
    doc_of = dict(zip(frame.mention_id, frame.doc_id, strict=True))
    initial = dict(zip(frame.mention_id, frame.initial, strict=True))
    confirmed_docs = {(k, doc_of[m]) for k, ms in t.confirms.items() for m in ms}
    free = frame[~frame.mention_id.isin(t.reviewed | t.defers)]
    out = Outcome(changes=dict(o.changes), direct=set(o.direct), abstained=set(o.abstained), notes=o.notes)
    for k, targets in t.positives.items():
        for b, ids in targets.items():
            docs = {doc_of[i] for i in ids} - {d for kk, d in confirmed_docs if kk == k}
            for mid in free[(free.key == k) & free.doc_id.isin(docs)].mention_id:
                if initial[mid] != b and out.changes.get(mid, b) == b:
                    out.changes[mid] = b
    return out


def lift(frame: pd.DataFrame, o: Outcome, judgments, res: Resolver, scope: dict[str, tuple], preview: Reviewer | None = None,
         rng: random.Random | None = None) -> tuple[Outcome, int]:
    """Returns the outcome and the extra human actions (authorisations plus previewed checks)."""
    rows = frame.set_index("mention_id")
    t = organise(frame, judgments)
    out = Outcome(changes=dict(o.changes), direct=set(o.direct), abstained=set(o.abstained), notes=o.notes)
    lifted, extra = set(), 0
    for j in judgments:
        if j.verdict != "correct":
            continue
        r = rows.loc[j.mention_id]
        before, after = res.lk.info(r.initial)[0], res.lk.info(j.label)[0]
        if before == after:
            continue
        action = NIL if j.label == NIL else after
        if (scope[j.mention_id], action) in lifted:
            continue
        lifted.add((scope[j.mention_id], action))
        extra += 1
        same = np.array([scope[m] == scope[j.mention_id] for m in frame.mention_id])
        members = frame[same & ~frame.mention_id.isin(t.reviewed | t.defers).to_numpy()]
        proposed = {}
        for r2 in members.itertuples():
            new = res.apply(r2, action)
            if new is not None and new != r2.initial and r2.mention_id not in out.changes:
                proposed[r2.mention_id] = new
        if preview is not None and proposed:
            # Consequence preview: the reviewer checks PREVIEW_K sampled proposed changes and
            # authorises the convention only if at least PREVIEW_ACCEPT of them are right.
            sample = rng.sample(sorted(proposed), min(PREVIEW_K, len(proposed)))
            verdicts = [preview.judge(m, proposed[m]) for m in sample]
            extra += len(sample)
            for m, v in zip(sample, verdicts, strict=True):  # checked items are fixed directly either way
                if v.verdict == "correct":
                    out.changes[m] = v.label
                    out.direct.add(m)
                    proposed.pop(m)
            if sum(v.verdict == "confirm" for v in verdicts) < PREVIEW_ACCEPT * len(sample) / PREVIEW_K:
                proposed = {m: b for m, b in proposed.items() if m in {s for s in sample}}
        out.changes.update(proposed)
    return out, extra


def run(ds: str) -> list[dict]:
    lk, zt = Lookups(), zelda_titles()
    res = Resolver(ds, lk, zt)
    taus = {k: v["tau"] for k, v in json.loads(CALIBRATION.read_text())[ds].items()}
    frame = pool(ds, "test", "full")
    sport = load(ds).set_index("mention_id").sport
    frame = frame.assign(sport=frame.mention_id.map(sport).fillna(""))
    full_scope = {r.mention_id: tuple(res.scope(r)) for r in frame.itertuples()}
    ctx = {m: s[:2] for m, s in full_scope.items()}
    gold = gold_labels(ds)
    initial = dict(zip(frame.mention_id, frame.initial, strict=True))
    linker_q = np.clip(1 - frame.initial_margin.to_numpy(float), 0.01, 0.99)
    rows = []
    for seed in SEEDS:
        orders = {"boundary-linker_q": boundary_order(ds, frame, taus["D1p"], linker_q, random.Random(f"{seed}-b-l"), Reviewer(ds)),
                  "random": _static(frame, np.zeros(len(frame)), random.Random(f"{seed}-random"))}
        for strategy, order in orders.items():
            reviewer = Reviewer(ds)
            answers = [reviewer.judge(m, initial[m]) for m in order]
            for budget in BUDGETS:
                j = answers[:budget]
                base = emb_nn_posneg(ds, frame, j, taus["D1p"])
                lifted, n_lift = lift(frame, base, j, res, full_scope)
                previewed, n_prev = lift(frame, base, j, res, full_scope, Reviewer(ds), random.Random(f"{seed}-{budget}-preview"))
                arms = {"D1n": (base, 0), "D1n+context": (context_mask(frame, base, j, ctx), 0),
                        "D1n+document": (document_must_link(frame, base, j), 0), "D1n+lift": (lifted, n_lift),
                        "D1n+lift+preview": (previewed, n_prev)}
                for arm, (o, extra) in arms.items():
                    rows.append({"dataset": ds, "strategy": strategy, "budget": budget, "trial_seed": seed, "arm": arm,
                                 "authorisations": extra, **score(frame, o, gold, budget + extra)})
        print(ds, seed, flush=True)
    return rows


if __name__ == "__main__":
    HK.mkdir(parents=True, exist_ok=True)
    allrows = []
    for name in sys.argv[1:]:
        allrows += run(name)
    df = pd.DataFrame(allrows)
    df.to_csv(HK / "convention_constraints.csv", index=False)
    print(df.groupby(["dataset", "strategy", "budget", "arm"])[["net_gain", "benefit", "damage", "authorisations"]].mean().round(1).to_string())
