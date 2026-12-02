"""Section 6.2 (focused evaluation): the results table and the pre-registered contrast, from the experiment's outputs.

    cd backend && .venv/bin/python -I scripts/eurovis/final_eval/results62.py

Reads summary/experiment.json, raw/steps.jsonl and summary/control.json (experiment.py run / control). Before the
experiment has run it writes the same tables with dashes, so the layout is fixed in advance. Every number is reported for
Governor and Liberal separately and jointly; annotation outcome agreement and semantic decision agreement are reported
separately (amendment A-2). Seed-bootstrap intervals describe variability across review orders, not population-level
generalizability. Writes section6_2/table_6_2.tex, table_6_2.md and contrast_6_2.json. Reads TEST references only through experiment.references()
and only for scoring, after the run.
"""

from __future__ import annotations

import json
import random
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVAL = HERE.parents[3] / "evaluation" / "eurovis" / "final-eval"
OUT = EVAL / "section6_2"
CASES = {"mewsli9-en-governor-eval": "Governor (news)", "mammotab-liberal-eval": "Liberal (tables)"}
CONDITIONS = {"S1": "S1 Instance-only", "S2": "S2 Fixed scope", "S3": "S3 Fixed scope + verification", "S4": "S4 Unguarded LLM refinement",
              "S5": "S5 ConVera verified refinement"}
TEST_CLASSES = ["beneficial", "harmful", "lateral", "preserved", "applicability_only", "unresolved", "unchanged_wrong"]


JOINT = "Joint (both)"
AGREEMENT = ["outcome", "decision", "both", "outcome_without_decision"]
BOOTSTRAP_NOTE = ("Seeds are review orders over one fixed derivation/test split: seed-bootstrap intervals describe variability across "
                  "review orders, not population-level generalizability.")


def value(summary: dict | None, case: str, cond: str, key: str, sub: str | None = None):
    """One number; for the joint row, the sum over both populations (counts and per-seed means are additive)."""
    if case == JOINT:
        parts = [value(summary, c, cond, key, sub) for c in CASES]
        return None if any(p is None for p in parts) else sum(parts)
    try:
        v = summary["conditions"][case][cond][key]
        return v.get(sub, 0) if sub is not None else v
    except (TypeError, KeyError, AttributeError):
        return None


def fmt(v) -> str:
    return "--" if v is None else (f"{v:.1f}" if isinstance(v, float) else str(v))


def rejected(summary: dict | None, case: str, cond: str) -> str:
    cases = list(CASES) if case == JOINT else [case]
    try:
        total: dict = defaultdict(int)
        for c in cases:
            for k, v in summary["conditions"][c][cond].get("rejected_by_clause", {}).items():
                total[k] += v
    except (TypeError, KeyError):
        return "--"
    return " / ".join(f"{k}:{v}" for k, v in sorted(total.items())) or "0"


def rows(summary: dict | None) -> list[list[str]]:
    out = []
    for case, case_name in [*CASES.items(), (JOINT, JOINT)]:
        for cond, name in CONDITIONS.items():
            refinement = cond in ("S4", "S5")
            accepted = "authorized" if refinement else ("propagations" if cond in ("S2", "S3") else None)
            out.append([case_name, name, fmt(value(summary, case, cond, "counterexamples")),
                        fmt(value(summary, case, cond, accepted)) if accepted else "--",
                        fmt(value(summary, case, cond, "verification_judgments")) if cond in ("S3", "S5") else "--",
                        *[fmt(value(summary, case, cond, "test_outcomes_per_seed_mean", k)) for k in TEST_CLASSES],
                        fmt(value(summary, case, cond, "preview_incomplete")) if refinement else "--",
                        rejected(summary, case, cond) if refinement else "--"])
    return out


HEADER = ["Population", "Condition", "Counterexamples", "Generalizing changes accepted", "Verification judgments",
          "Beneficial", "Harmful", "Lateral", "Preserved", "Applicability-only", "Unresolved", "Unchanged (wrong)",
          "Failed previews", "Rejected (clause)"]


def agreement(summary: dict | None, case: str, cond: str, when: str, kind: str = "all") -> dict | None:
    """Amendment A-2 counts (n, outcome, decision, both, outcome_without_decision); the joint row sums both populations."""
    cases = list(CASES) if case == JOINT else [case]
    total = {k: 0.0 for k in ("n", *AGREEMENT)}
    try:
        for c in cases:
            t = summary["conditions"][c][cond]["test_agreement"][when].get(kind)
            for k in total:
                total[k] += (t or {}).get(k, 0)
    except (TypeError, KeyError):
        return None
    return total


def pct(t: dict | None, k: str) -> str:
    return "--" if not t or not t["n"] else f"{100 * t[k] / t['n']:.1f}"


AGREEMENT_HEADER = ["Population", "Condition", "Test n", "B2 outcome", "B2 decision", "B2 outcome w/o decision",
                    "Final outcome", "Final decision", "Final both", "Final outcome w/o decision"]


def agreement_rows(summary: dict | None) -> list[list[str]]:
    out = []
    for case, case_name in [*CASES.items(), (JOINT, JOINT)]:
        for cond, name in CONDITIONS.items():
            start, final = agreement(summary, case, cond, "initial_B2"), agreement(summary, case, cond, "final_per_seed_mean")
            out.append([case_name, name, f"{final['n']:.0f}" if final else "--", pct(start, "outcome"), pct(start, "decision"),
                        pct(start, "outcome_without_decision"), pct(final, "outcome"), pct(final, "decision"), pct(final, "both"),
                        pct(final, "outcome_without_decision")])
    return out


def _tex_body(table_rows: list[list[str]]) -> str:
    body, last = [], None
    for r in table_rows:
        if last is not None and r[0] != last:
            body.append(r"\midrule")
        body.append(" & ".join([r[0] if r[0] != last else ""] + r[1:]) + r" \\")
        last = r[0]
    return "\n".join(body)


def refs_label(summary: dict | None) -> str:
    """The reference kind recorded with the run (amendment A-3), so AI references are never captioned as human."""
    kind = (summary or {}).get("references") or "References: not run yet."
    if kind.startswith("AI references"):
        return ("References: AI-generated under the stated reference policies (blind Claude annotators, a different model family from "
                "\\sys's), not validated by a human; results are agreement with these references.")
    return f"References: {kind}."


def tex(summary: dict | None) -> str:
    return (r"""% Section 6.2 focused evaluation (generated by backend/scripts/eurovis/final_eval/results62.py). "--": not run yet / not applicable.
\begin{table*}[t]
\centering
\caption{\label{tab:refinement}Counterexample-guided repair on held-out populations, reported per population and jointly (joint = sum).
""" + refs_label(summary) + r""" \emph{Counterexamples}: held-out derivation occurrences whose
current annotation differed from the reference (summed over 25 seeds). \emph{Generalizing changes accepted}: propagations (S2, S3) or
authorized refinements (S4, S5). \emph{Verification judgments}: budget-charged checks of affected derivation occurrences (V = 2). Test columns:
mean per seed over held-out TEST occurrences, which no condition queried, verified or read before an interpretation was frozen:
\emph{Beneficial} wrong$\to$right, \emph{Harmful} right$\to$wrong, \emph{Lateral} wrong$\to$differently wrong, \emph{Preserved} right and
unchanged, \emph{Applicability-only} annotation unchanged but its reading changed, \emph{Unresolved} changed with an undecidable reference,
\emph{Unchanged (wrong)}. \emph{Failed previews} and \emph{Rejected} (by clause a: expectation, b: reviewed occurrence contradicted, c:
verification) for S4/S5. Withholding and non-applicability references count as right when the existing annotation stays; a right annotation
is not evidence of right reasoning (Table~\ref{tab:agreement}). """ + BOOTSTRAP_NOTE + r"""}
\scriptsize
\setlength{\tabcolsep}{2.4pt}
\begin{tabular}{l l r r r rrrrrrr r l}
\toprule
 & & & & & \multicolumn{7}{c}{Held-out test occurrences (mean per seed)} & & \\
\cmidrule(lr){6-12}
""" + " & ".join(HEADER) + r" \\" + "\n\\midrule\n" + _tex_body(rows(summary)) + "\n\\bottomrule\n\\end{tabular}\n\\end{table*}\n\n"
            + r"""\begin{table}[t]
\centering
\caption{\label{tab:agreement}Annotation outcome agreement vs.\ semantic decision agreement on decidable held-out test occurrences (\%;
final values are means over seeds). \emph{Outcome}: the annotation equals the reference's correct final state. \emph{Decision}: the decision
behind it (link, NIL, withhold, outside the convention) equals the reference's kind. \emph{Outcome w/o decision}: the right annotation for a
different reason, e.g.\ an existing annotation kept although the occurrence is outside the convention.}
\scriptsize
\setlength{\tabcolsep}{2.4pt}
\begin{tabular}{l l r rrr rrrr}
\toprule
""" + " & ".join(AGREEMENT_HEADER) + r" \\" + "\n\\midrule\n" + _tex_body(agreement_rows(summary)) + "\n\\bottomrule\n\\end{tabular}\n\\end{table}\n")


def md(summary: dict | None) -> str:
    def table(header, body):
        return "\n".join(["| " + " | ".join(header) + " |", "|" + "---|" * len(header)] + ["| " + " | ".join(r) + " |" for r in body])
    return ("**" + refs_label(summary) + "**\n\n## Table 6.2: outcomes (per population and joint)\n\n" + table(HEADER, rows(summary))
            + "\n\n## Table 6.2b: annotation outcome vs semantic decision agreement (%, test)\n\n" + table(AGREEMENT_HEADER, agreement_rows(summary))
            + "\n\n" + BOOTSTRAP_NOTE + "\n")


def _harm_by_seed_and_document(steps_path: Path, experiment, case: str, refs, b2) -> dict:
    """condition -> seed -> document -> harmful TEST changes (final state right -> wrong), from the recorded steps."""
    resolved = experiment.resolve(refs[case], {o: r["baseline"] for o, r in b2.items() if r["case"] == case})
    fixture = json.loads((HERE.parents[2] / "app" / "reference_planner" / "fixtures" / f"{case}.json").read_text())
    doc = {o["id"]: o["document_id"] for o in fixture["occurrences"]}
    state = defaultdict(dict)
    for line in steps_path.read_text().splitlines():
        s = json.loads(line)
        if s["case"] != case or s["condition"] not in ("S3", "S5"):
            continue
        for ch in s["changes"]:
            if ch.get("split") == "test":
                state[(s["condition"], s["seed"])][ch["occurrence_id"]] = ch["to"]
    harm: dict = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
    for (cond, seed), final in state.items():
        for o, label in final.items():
            ref = resolved.get(o)
            if ref is not None and ref.decidable and experiment.same(b2[o]["resulting"], ref.reference) and not experiment.same(label, ref.reference):
                harm[cond][seed][doc[o]] += 1
    return harm


def contrast() -> dict:
    """Pre-registered: S5 vs S3 on harmful TEST changes, per seed (paired), per population and jointly. Seed bootstrap
    (2,000 resamples) = variability across review orders. Governor adds a cluster bootstrap over its test articles;
    Liberal's test split has 2 tables, too few to resample."""
    steps_path = EVAL / "raw" / "steps.jsonl"
    if not steps_path.is_file():
        return {"status": "not run"}
    sys.path[:0] = [str(HERE), str(HERE.parent / "final_study"), str(HERE.parent), str(HERE.parents[2])]
    import experiment  # noqa: PLC0415

    refs, b2 = experiment.references(), experiment.b2_rows()
    seeds = list(range(1, 26))
    harm = {case: _harm_by_seed_and_document(steps_path, experiment, case, refs, b2) for case in CASES}

    def per_seed(cases: list[str], cond: str) -> list[int]:
        return [sum(sum(harm[c][cond][s].values()) for c in cases) for s in seeds]

    out: dict = {"interpretation": BOOTSTRAP_NOTE}
    for name, cases in [*((c, [c]) for c in CASES), ("joint", list(CASES))]:
        s3, s5 = per_seed(cases, "S3"), per_seed(cases, "S5")
        diffs = [b - a for a, b in zip(s3, s5, strict=True)]
        rng = random.Random(20261129)
        boots = sorted(sum(rng.choice(diffs) for _ in diffs) / len(diffs) for _ in range(2000))
        out[name] = {"mean_harmful_S3": sum(s3) / len(seeds), "mean_harmful_S5": sum(s5) / len(seeds),
                     "paired_difference_mean": sum(diffs) / len(diffs), "ci95_seed_bootstrap": [boots[49], boots[1949]],
                     "note": "S5 minus S3; negative = fewer harmful test changes under S5"}
    governor = "mewsli9-en-governor-eval"
    test_docs = sorted({d for d, split in experiment.SPLITS[governor]["assignment"].items() if split == "test"})
    rng = random.Random(20261130)
    boots = []
    for _ in range(2000):
        sample = [rng.choice(test_docs) for _ in test_docs]
        boots.append(sum(sum(harm[governor]["S5"][s].get(d, 0) - harm[governor]["S3"][s].get(d, 0) for d in sample) for s in seeds) / len(seeds))
    boots.sort()
    out[governor]["ci95_article_cluster_bootstrap"] = [boots[49], boots[1949]]
    out[governor]["test_articles"] = len(test_docs)
    return out


def unverified_accepts() -> dict:
    """Generalizing changes accepted with ZERO verification judgments (the candidate changed no other unreviewed derivation
    occurrence, so nothing could be verified), per population and condition, summed over seeds; plus the joint total."""
    steps_path = EVAL / "raw" / "steps.jsonl"
    if not steps_path.is_file():
        return {"status": "not run"}
    out: dict = defaultdict(lambda: defaultdict(lambda: {"accepted": 0, "accepted_without_verification": 0}))
    for line in steps_path.read_text().splitlines():
        s = json.loads(line)
        accepted = (s["condition"] in ("S2", "S3") and (s.get("propagation") or {}).get("accepted") and (s.get("propagation") or {}).get("affected")) \
            or (s["condition"] in ("S4", "S5") and s.get("kind") == "refinement_authorized")
        if accepted:
            for case in (s["case"], "joint"):
                entry = out[case][s["condition"]]
                entry["accepted"] += 1
                entry["accepted_without_verification"] += not s.get("verification")
    return json.loads(json.dumps(out))


if __name__ == "__main__":
    path = EVAL / "summary" / "experiment.json"
    summary = json.loads(path.read_text()) if path.is_file() else None
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "table_6_2.tex").write_text(tex(summary))
    (OUT / "table_6_2.md").write_text(md(summary))
    (OUT / "contrast_6_2.json").write_text(json.dumps({"primary_S5_vs_S3_harmful_test": contrast(), "accepted_without_verification": unverified_accepts()}, indent=1) + "\n")
    print(md(summary))
