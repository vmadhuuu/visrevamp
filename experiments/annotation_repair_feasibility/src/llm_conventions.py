"""Track A, paid: does an LLM gain more from corrected examples or from an explicit convention?

Three arms on the same label-blind pool (randomly sampled test documents, so correct and wrong
ReFinED links appear in their natural mix) and the same evidence
(at most PER_DOC mentions per document, in reading order).
- L0 autonomous: mention, context, NER tag (AIDA), ReFinED's current link, candidates (ReFinED's
  top-k plus the Wikipedia anchor prior for the surface) with title, coarse type, description;
- L1 + examples: L0 plus the simulated reviewer's verdicts on the first N_EXAMPLES dev mentions
  of the label-free W1b selector (boundary order with ReFinED's confidence as prior). These are
  individual corrected/confirmed examples from the same dataset, never from test;
- L2 + convention: L0 plus a written annotation convention with scopes
  (prompts/conventions_<ds>.txt), sourced from published dataset documentation and dev
  observations only.

Prompts never contain test reference labels. Scored against the reference (aida pool also against
original AIDA, where conventions 2 and 3 are known to differ).

Run: python -I src/llm_conventions.py estimate
     python -I src/llm_conventions.py run aidaclean_rf cweb_rf
     python -I src/llm_conventions.py score
"""

from __future__ import annotations

import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CONFIG, CORPUS, LLM, NIL, PROMPTS, RAW, BudgetExceeded, append_jsonl, read_jsonl, total_spent, write_json
from conventions import Resolver, load
from human_knowledge import HK, Lookups
from protocol import Reviewer, gold_labels, pool
from refined_corpus import zelda_titles

TARGET_MENTIONS = {"aidaclean_rf": 240, "cweb_rf": 200}
CONVENTIONS = {"aidaclean_rf": "conventions_aidaclean.txt", "cweb_rf": "conventions_cweb.txt"}
DESCRIPTIONS = {"aidaclean_rf": "AIDA CoNLL-YAGO (CleanCoNLL links): Reuters news 1996, mentions linked to Wikipedia",
                "cweb_rf": "ZELDA WNED-CWEB: web pages, mentions linked to Wikipedia"}
N_EXAMPLES, CHUNK, POOL_SEED, N_CANDIDATES, PER_DOC = 12, 12, 2026, 10, 30
OUT = HK / "llm"


def _str(enum=None):
    return {"type": "string", "enum": enum} if enum else {"type": "string"}


SCHEMA = {"type": "object", "additionalProperties": False, "required": ["decisions"], "properties": {"decisions": {"type": "array", "items": {
    "type": "object", "additionalProperties": False, "required": ["id", "action", "label", "reason"],
    "properties": {"id": _str(), "action": _str(["keep", "change", "nil", "abstain"]), "label": _str(), "reason": _str()}}}}}


class Evidence:
    def __init__(self, ds: str):
        self.ds, self.lk, self.zt = ds, Lookups(), zelda_titles()
        self.res = Resolver(ds, self.lk, self.zt)
        kb = pd.read_parquet(CORPUS / ds / "kb.parquet").drop_duplicates("entity_id").set_index("entity_id")
        self.desc = kb.get("description", pd.Series(dtype=str)).fillna("").to_dict()
        if not ds.startswith("aida"):
            self.desc = self._zelda_descriptions()

    def _zelda_descriptions(self) -> dict[str, str]:
        out = {}
        with (RAW / "zelda" / "x" / "zelda" / "other" / "entity_descriptions.jsonl").open() as handle:
            for line in handle:
                e = json.loads(line)
                out[f"W{e['wikipedia_id']}"] = e["description"][:160]
        return out

    def candidates(self, r) -> list[str]:
        """Dataset entity ids: ReFinED's candidates then the anchor prior (label-free)."""
        ids = [c for c in r.candidates if c != NIL] + [self.res.to_id(q) for q in self.lk.prior(r.mention)[:N_CANDIDATES]]
        return list(dict.fromkeys([r.initial] + ids if r.initial != NIL else ids))[:N_CANDIDATES + 2]

    def card(self, e: str) -> dict:
        coarse, title, _, _ = self.lk.info(e)
        return {"title": title or e, "type": coarse.lower(), "description": str(self.desc.get(e, ""))[:160]}

    def title(self, e: str) -> str:
        return NIL if e == NIL else (self.lk.info(e)[1] or e)


def mention_view(ds: str, r) -> dict:
    view = {"text": r.mention, "context": f"...{r.left_context[-200:]}[[{r.mention}]]{r.right_context[:200]}...", "document": r.doc_title[:100]}
    return view | ({"ner": r.type_tag} if ds.startswith("aida") else {})


def llm_pool(ds: str) -> pd.DataFrame:
    m = load(ds)
    m = m[m.split == "test"]
    docs = sorted(m.doc_id.unique())
    random.Random(POOL_SEED).shuffle(docs)
    m = m.sort_values(["doc_id", "row"])
    parts, n = [], 0
    for d in docs:  # whole documents in random order, at most PER_DOC mentions each (in reading order)
        part = m[m.doc_id == d].head(PER_DOC)
        parts.append(part)
        n += len(part)
        if n >= TARGET_MENTIONS[ds]:
            break
    return pd.concat(parts).reset_index(drop=True)


def reviewer_examples(ds: str, ev: Evidence) -> list[dict]:
    from evaluate import CALIBRATION
    from selection import boundary_order

    tau = json.loads(CALIBRATION.read_text())[ds]["D1p"]["tau"]
    dev = pool(ds, "dev", "full")
    q = np.clip(1 - dev.initial_margin.to_numpy(float), 0.01, 0.99)
    order = boundary_order(ds, dev, tau, q, random.Random("track-a-examples"), Reviewer(ds))[:N_EXAMPLES]
    reviewer, rows = Reviewer(ds), {r.mention_id: r for r in dev.itertuples()}
    out = []
    for mid in order:
        r = rows[mid]
        j = reviewer.judge(mid, r.initial)
        verdict = {"confirm": "confirmed: correct", "correct": f"corrected to: {ev.title(j.label)}", "defer": "deferred"}[j.verdict]
        out.append({**mention_view(ds, r), "linker_label": ev.title(r.initial), "reviewer_verdict": verdict})
    return out


def payloads(ds: str, arm: str) -> list[tuple[dict, dict[str, str], dict[str, str]]]:
    ev = Evidence(ds)
    frame = llm_pool(ds)
    extra = {}
    if arm == "L1":
        extra = {"reviewer_examples": reviewer_examples(ds, ev)}
    elif arm == "L2":
        extra = {"annotation_conventions": (PROMPTS / CONVENTIONS[ds]).read_text()}
    out = []
    for _, doc in frame.groupby("doc_id", sort=True):
        for start in range(0, len(doc), CHUNK):
            part = doc.iloc[start:start + CHUNK]
            codes: dict[str, str] = {NIL: NIL}
            ids, rows = {}, []
            for n, r in enumerate(part.itertuples()):
                for e in ev.candidates(r):
                    codes.setdefault(e, f"e{len(codes) - 1}")
                ids[f"m{n}"] = r.mention_id
                rows.append({"id": f"m{n}", **mention_view(ds, r), "current_label": codes.get(r.initial, NIL),
                             "candidates": [codes[e] for e in ev.candidates(r)]})
            cards = [{"id": c, **ev.card(e)} for e, c in codes.items() if e != NIL]
            payload = {"dataset": DESCRIPTIONS[ds], **extra, "entities": cards, "mentions": rows}
            out.append((payload, ids, {c: e for e, c in codes.items()}))
    return out


def estimate() -> dict:
    prices = CONFIG["llm"]["prices_per_million_usd"]
    system = len((PROMPTS / "L_link_v1.txt").read_text()) / 4
    report = {}
    for ds in TARGET_MENTIONS:
        for arm in ("L0", "L1", "L2"):
            ps = payloads(ds, arm)
            tokens_in = sum(len(json.dumps(p, indent=1)) / 4 + system for p, _, _ in ps)
            mentions = sum(len(p["mentions"]) for p, _, _ in ps)
            tokens_out = mentions * 45 + len(ps) * 600  # decisions + low-effort reasoning, conservative
            cost = tokens_in * prices["cache_write_input"] / 1e6 + tokens_out * prices["output"] / 1e6
            report[f"{ds}:{arm}"] = {"calls": len(ps), "mentions": mentions, "input_tokens": round(tokens_in), "est_usd": round(cost, 2)}
    report["total_est_usd"] = round(sum(v["est_usd"] for v in report.values()), 2)
    report["spent_so_far_usd"] = round(total_spent(), 2)
    report["config_cap_usd"] = CONFIG["llm"]["budget_usd"]
    return report


def run(ds: str, arms=("L0", "L1", "L2"), workers: int = 4) -> None:
    llm = LLM()
    for arm in arms:
        def work(item, arm=arm):
            payload, ids, codes = item
            res = llm.call(step=f"TrackA-{arm}", prompt_file="L_link_v1.txt", payload=payload, schema=SCHEMA)
            append_jsonl(OUT / f"{ds}_{arm}.jsonl", {"ids": ids, "codes": codes, "result": res})

        (OUT / f"{ds}_{arm}.jsonl").unlink(missing_ok=True)
        with ThreadPoolExecutor(workers) as ex:
            list(ex.map(work, payloads(ds, arm)))
        print(ds, arm, f"spent ${total_spent():.2f}", flush=True)


def score() -> dict:
    from human_knowledge import classify

    lk = Lookups()
    out = {}
    for ds in TARGET_MENTIONS:
        frame = llm_pool(ds).set_index("mention_id")
        refs = {ds: gold_labels(ds)} | ({"aida_rf": gold_labels("aida_rf")} if ds.startswith("aida") else {})
        classes = classify(ds, lk).set_index("mention_id").primary
        for arm in ("L0", "L1", "L2"):
            recs = read_jsonl(OUT / f"{ds}_{arm}.jsonl")
            if not recs:
                continue
            new, abstained, cost = {}, set(), 0.0
            for rec in recs:
                cost += rec["result"]["cost_usd"]
                for d in ((rec["result"].get("output") or {}).get("decisions") or []):
                    mid = rec["ids"].get(d["id"])
                    if mid is None:
                        continue
                    if d["action"] == "change" and d["label"] in rec["codes"]:
                        new[mid] = rec["codes"][d["label"]]
                    elif d["action"] == "nil":
                        new[mid] = NIL
                    elif d["action"] == "abstain":
                        abstained.add(mid)
            for name, gold in refs.items():
                ev = [m for m in frame.index if gold[m] != "UNMAPPED"]
                fixed = damaged = w2w = 0
                by_class: dict[str, list[int]] = {}
                for m in ev:
                    before, after, g = frame.initial[m], new.get(m, frame.initial[m]), gold[m]
                    cls = classes.get(m, "correct initially") if name == ds else "-"
                    slot = by_class.setdefault(cls, [0, 0, 0])
                    slot[0] += before != g
                    if after == before:
                        continue
                    if before != g and after == g:
                        fixed += 1
                        slot[1] += 1
                    elif before == g:
                        damaged += 1
                        slot[2] += 1
                    else:
                        w2w += 1
                errors = sum(frame.initial[m] != gold[m] for m in ev)
                out[f"{ds}:{arm}@{name}"] = {"mentions": len(ev), "initial_errors": int(errors), "fixed": fixed, "damaged": damaged,
                                             "wrong_to_wrong": w2w, "net": fixed - damaged, "abstained": len(abstained), "cost_usd": round(cost, 4),
                                             **({"by_class (errors, fixed, damaged)": by_class} if name == ds else {})}
    write_json(HK / "llm_conventions.json", out)
    return out


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "estimate":
        print(json.dumps(estimate(), indent=1))
    elif cmd == "run":
        try:
            for name in sys.argv[2:]:
                run(name)
        except BudgetExceeded as exc:
            print("STOPPED:", exc)
    else:
        print(json.dumps(score(), indent=1))
