"""Section 6.1, recomputed independently from the frozen raw files (no summary JSON is read for a number).

    cd backend && .venv/bin/python -I scripts/eurovis/final_eval/section61.py

Inputs: final-study and extension-mewsli9 raw/predictions_{B0,B1,B2}.jsonl and raw/benchmark_references.json (benchmark
gold, post hoc), and llm-judge/resolved/R{1,2,3}_*.json (unvalidated LLM-judge references). Every rate is written with its
numerator and denominator. Table cells: the LLM judge labelled a stratified sample (all 54 changes, all 17 withheld cells,
20 of the 186 kept cells), so table rates are given on the sample AND weighted to the 257 cells by inverse inclusion
probability. No human reference exists for any of these occurrences.
Writes evaluation/eurovis/final-eval/section6_1/results_6_1.json.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
FS = ROOT / "evaluation" / "eurovis" / "final-study"
OUT = ROOT / "evaluation" / "eurovis" / "final-eval" / "section6_1"


def jl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def nil(x) -> bool:
    return bool(x) and str(x).startswith("nil")


def same(a, b) -> bool:
    return (nil(a) and nil(b)) or (a is not None and a == b)


def frac(k: float, n: float) -> dict:
    return {"k": round(k, 3) if isinstance(k, float) else k, "n": round(n, 3) if isinstance(n, float) else n, "pct": round(100 * k / n, 1) if n else None}


def load(ds: str) -> tuple[dict[str, list[dict]], dict, dict, dict]:
    base = FS if ds != "mewsli9" else FS / "extension-mewsli9"
    prefix = {"reddit": "reddit:", "mammotab": "mammotab:", "mewsli9": "mewsli:"}[ds]  # the final-study files hold Reddit AND MAmmoTab rows
    rows = {c: [r for r in jl(base / "raw" / f"predictions_{c}.jsonl") if r["occurrence_id"].startswith(prefix)] for c in ("B0", "B1", "B2")}
    bench = json.loads((base / "raw" / "benchmark_references.json").read_text())["references"]
    sheet = {"reddit": "R1_text", "mammotab": "R2_table", "mewsli9": "R3_mewsli9"}[ds]
    lj = json.loads((FS / "llm-judge" / "resolved" / f"{sheet}.json").read_text())["references"]
    weights = {}
    if ds == "mammotab":
        design = json.loads((FS / "references" / "sample_design.json").read_text())["table"]["strata"]
        weights = {k: 1 / v["inclusion_probability"] for k, v in design.items()}
    return rows, bench, lj, weights


def stratum(row: dict) -> str:
    return "T1_change" if not same(row["resulting"], row["baseline"]) else ("T2_withhold" if row["action"] == "withhold" else "T3_keep_or_outside_scope")


def decisions(b2: list[dict]) -> dict:
    actions = Counter(r["action"] for r in b2)
    changed = [r for r in b2 if not same(r["resulting"], r["baseline"])]
    abst = Counter(r.get("abstention") or "none" for r in b2 if r["action"] == "withhold")
    grounded = [r for r in b2 if r["action"] == "set_entity"]
    def document(oid: str) -> str:  # a table cell's document is its table; a mention's is its comment, post or article
        return oid.split(":")[1] if oid.startswith("mammotab:") else oid.rsplit(":", 1)[0]

    return {"n": len(b2), "documents": len({document(r["occurrence_id"]) for r in b2}),
            "decided": frac(actions["set_entity"] + actions["set_nil"] + actions["keep"] + actions.get("outside_scope", 0), len(b2)),
            "changed": frac(len(changed), len(b2)), "entity_changes": sum(1 for r in changed if r["action"] == "set_entity"),
            "nil_changes": sum(1 for r in changed if r["action"] == "set_nil"), "kept": actions["keep"], "withheld": frac(actions["withhold"], len(b2)),
            "withheld_reasons": dict(abst),
            "grounding": {"entity_proposals": len(grounded), "grounded_true": sum(1 for r in grounded if r.get("grounded") is True),
                          "grounded_values": dict(Counter(str(r.get("grounded")) for r in grounded))}}


def benchmark(rows: list[dict], bench: dict) -> dict:
    lab = [r for r in rows if (bench.get(r["occurrence_id"]) or {}).get("reference")]
    ref = {r["occurrence_id"]: bench[r["occurrence_id"]]["reference"] for r in lab}
    changed = [r for r in lab if not same(r["resulting"], r["baseline"])]
    wrong = [r for r in lab if not same(r["baseline"], ref[r["occurrence_id"]])]
    right = [r for r in lab if same(r["baseline"], ref[r["occurrence_id"]])]
    return {"n_b": len(lab), "accuracy": frac(sum(same(r["resulting"], ref[r["occurrence_id"]]) for r in lab), len(lab)),
            "precision": frac(sum(same(r["resulting"], ref[r["occurrence_id"]]) for r in changed), len(changed)),
            "recall": frac(sum(same(r["resulting"], ref[r["occurrence_id"]]) for r in wrong), len(wrong)),
            "harm": frac(sum(not same(r["resulting"], ref[r["occurrence_id"]]) for r in right), len(right))}


def judge(rows: list[dict], lj: dict, weights: dict, b2_by: dict) -> dict:
    """LLM-judge measures on decidable judged occurrences; with `weights`, also inverse-probability weighted by B2 stratum."""
    covered = [r for r in rows if r["occurrence_id"] in lj]
    dec = [r for r in covered if lj[r["occurrence_id"]]["reference"] != "undecidable"]
    ref = {r["occurrence_id"]: lj[r["occurrence_id"]]["reference"] for r in dec}

    def w(r) -> float:
        return weights.get(stratum(b2_by[r["occurrence_id"]]), 1.0) if weights else 1.0

    def measures(weigh) -> dict:
        changed = [r for r in dec if not same(r["resulting"], r["baseline"])]
        wrong = [r for r in dec if not same(r["baseline"], ref[r["occurrence_id"]])]
        right = [r for r in dec if same(r["baseline"], ref[r["occurrence_id"]])]
        def s(xs: list[dict]) -> float:
            return sum(weigh(r) for r in xs)
        return {"accuracy": frac(s([r for r in dec if same(r["resulting"], ref[r["occurrence_id"]])]), s(dec)),
                "precision": frac(s([r for r in changed if same(r["resulting"], ref[r["occurrence_id"]])]), s(changed)),
                "recall": frac(s([r for r in wrong if same(r["resulting"], ref[r["occurrence_id"]])]), s(wrong)),
                "harm": frac(s([r for r in right if not same(r["resulting"], ref[r["occurrence_id"]])]), s(right))}

    out = {"judged": len(covered), "undecidable": len(covered) - len(dec), "decidable": len(dec), "unweighted": measures(lambda r: 1.0)}
    if weights:
        out["weighted"] = measures(w)
    return out


def main() -> dict:
    report: dict = {"_sources": "raw predictions, benchmark_references.json (benchmark gold), llm-judge/resolved (LLM-judge references, unvalidated); no human references"}
    for ds in ("reddit", "mewsli9", "mammotab"):
        rows, bench, lj, weights = load(ds)
        b2 = rows["B2"]
        b2_by = {r["occurrence_id"]: r for r in b2}
        nouns = {r["occurrence_id"] for r in rows["B1"]}
        block = {"decisions_B2": decisions(b2)}
        for label, ids in (("all", None), ("nouns", nouns)):
            if ds == "mammotab" and label == "nouns":
                continue
            if ds == "mewsli9" and label == "nouns":
                continue  # every Mewsli-9 convention is a noun convention: "all" is the noun set
            sub = {}
            for c in ("B0", "B1", "B2"):
                rs = [r for r in rows[c] if ids is None or r["occurrence_id"] in ids]
                if c == "B1" and (ds == "mammotab" or (ds == "reddit" and label == "all")):
                    continue
                if not rs:
                    continue
                entry = {"n": len(rs), "changed": frac(sum(not same(r["resulting"], r["baseline"]) for r in rs), len(rs)),
                         "benchmark": benchmark(rs, bench), "llm_judge": judge(rs, lj, weights, b2_by)}
                if c == "B2":
                    entry["decided"] = frac(sum(r["action"] != "withhold" for r in rs), len(rs))
                    entry["entity_changes"] = sum(1 for r in rs if r["action"] == "set_entity" and not same(r["resulting"], r["baseline"]))
                    entry["nil_changes"] = sum(1 for r in rs if r["action"] == "set_nil" and not same(r["resulting"], r["baseline"]))
                if c == "B1":
                    b2_ids = {r["occurrence_id"]: r for r in rows["B2"]}
                    entry["differs_from_B2"] = sum(1 for r in rs if not same(r["resulting"], b2_ids[r["occurrence_id"]]["resulting"]))
                sub[c] = entry
            block[label] = sub
        report[ds] = block
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "results_6_1.json").write_text(json.dumps(report, indent=1) + "\n")
    return report


if __name__ == "__main__":
    r = main()
    for ds in ("reddit", "mewsli9", "mammotab"):
        d = r[ds]["decisions_B2"]
        print(ds, "n", d["n"], "docs", d["documents"], "decided", d["decided"], "changed", d["changed"], "entity", d["entity_changes"], "nil", d["nil_changes"],
              "withheld", d["withheld"], d["withheld_reasons"], "grounding", d["grounding"])
        for label in ("all", "nouns"):
            for c, e in (r[ds].get(label) or {}).items():
                print(f"  {label:5} {c} n={e['n']} chg={e['changed']['k']} bench n_b={e['benchmark']['n_b']} acc={e['benchmark']['accuracy']['k']}/{e['benchmark']['accuracy']['n']}"
                      f" prec={e['benchmark']['precision']['k']}/{e['benchmark']['precision']['n']} rec={e['benchmark']['recall']['k']}/{e['benchmark']['recall']['n']}"
                      f" harm={e['benchmark']['harm']['k']}/{e['benchmark']['harm']['n']} | LJ dec={e['llm_judge']['decidable']}/{e['llm_judge']['judged']}"
                      f" acc={e['llm_judge']['unweighted']['accuracy']['k']}/{e['llm_judge']['unweighted']['accuracy']['n']}"
                      f" prec={e['llm_judge']['unweighted']['precision']['k']}/{e['llm_judge']['unweighted']['precision']['n']}"
                      f" rec={e['llm_judge']['unweighted']['recall']['k']}/{e['llm_judge']['unweighted']['recall']['n']}"
                      f" harm={e['llm_judge']['unweighted']['harm']['k']}/{e['llm_judge']['unweighted']['harm']['n']}"
                      + (f" | W acc={e['llm_judge']['weighted']['accuracy']['pct']} prec={e['llm_judge']['weighted']['precision']['pct']} rec={e['llm_judge']['weighted']['recall']['pct']} harm={e['llm_judge']['weighted']['harm']['pct']}" if 'weighted' in e['llm_judge'] else "")
                      + (f" | differs_from_B2={e['differs_from_B2']}" if 'differs_from_B2' in e else ""))
