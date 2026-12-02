"""Final study 6.1: Table 1 against the RESOLVED independent references (protocol.json `metrics_6_1`).

    cd backend && .venv/bin/python -I scripts/eurovis/final_study/score_fs.py

Without complete resolved references (references/resolved/, written by score_references.py) every reference-dependent
cell is reported as BLOCKED; nothing is substituted. Text and tables are always separate; B1 exists only for noun
conventions, so the noun subset is reported with B0, B1 and B2 on identical occurrences. Tables are weighted by the
inverse of their stratum's inclusion probability (sample_design.json). Intervals: cluster bootstrap over conventions
(2000 resamples, seed 20261121). Reads no benchmark gold.
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[3])]
from fs_common import RAW, STUDY, SUMMARY, read_jsonl, selection  # noqa: E402

SEED, RESAMPLES = 20261121, 2000
RESOLVED = STUDY / "references" / "resolved"


def is_nil(label: str | None) -> bool:
    return bool(label) and label.startswith("nil")


def same(a: str | None, b: str | None) -> bool:
    return (is_nil(a) and is_nil(b)) or (a is not None and a == b)


def correct(resulting: str | None, reference: str, baseline: str | None) -> bool | None:
    if reference == "undecidable":
        return None
    if reference == "not_established":  # tables: "the cell stays as it is"
        return same(resulting, baseline)
    return same(resulting, reference)


def counts(rows: list[dict], refs: dict[str, dict], weight: dict[str, float]) -> dict[str, float]:
    c: dict[str, float] = defaultdict(float)
    for r in rows:
        ref = refs.get(r["occurrence_id"])
        if ref is None:
            continue
        w = weight.get(r["occurrence_id"], 1.0)
        ok, base_ok = correct(r["resulting"], ref["reference"], r["baseline"]), correct(r["baseline"], ref["reference"], r["baseline"])
        if ok is None:
            c["undecidable"] += w
            continue
        changed = not same(r["resulting"], r["baseline"])
        c["decidable"] += w
        c["correct"] += w * ok
        c["changed"] += w * changed
        c["changed_correct"] += w * (changed and ok)
        c["baseline_wrong"] += w * (not base_ok)
        c["corrected"] += w * ((not base_ok) and ok)
        c["harmful"] += w * (base_ok and not ok)
        c["n_rows"] += 1
    return c


def ratios(c: dict[str, float]) -> dict[str, float | None]:
    def div(a: str, b: str) -> float | None:
        return c[a] / c[b] if c.get(b) else None

    return {"repair_precision": div("changed_correct", "changed"), "error_correction_recall": div("corrected", "baseline_wrong"), "final_accuracy": div("correct", "decidable")}


def bootstrap(rows: list[dict], refs: dict[str, dict], weight: dict[str, float]) -> dict[str, list[float | None]]:
    by_case: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_case[r["case"]].append(r)
    cases = sorted(by_case)
    rng = random.Random(SEED)
    draws: dict[str, list[float]] = defaultdict(list)
    for _ in range(RESAMPLES):
        sample = [r for case in (rng.choice(cases) for _ in cases) for r in by_case[case]]
        for k, v in ratios(counts(sample, refs, weight)).items():
            if v is not None:
                draws[k].append(v)
    out = {}
    for k in ("repair_precision", "error_correction_recall", "final_accuracy"):
        values = sorted(draws.get(k, []))
        out[k] = [values[int(0.025 * len(values))], values[min(len(values) - 1, int(0.975 * len(values)))]] if len(values) >= 100 else None
    return out


def coverage(rows: list[dict], condition: str) -> dict:
    n = len(rows)
    if condition == "B0":
        return {"resolved": None, "note": "not a decision procedure"}
    if condition == "B1":
        resolved = sum(1 for r in rows if r.get("action") in ("set_entity", "keep"))
        return {"resolved": resolved / n if n else None, "k": resolved, "n": n}
    actions = Counter(r.get("action") for r in rows)
    resolved = actions["set_entity"] + actions["set_nil"] + actions["keep"]
    return {"resolved": resolved / n if n else None, "k": resolved, "n": n, "outside_scope": actions["outside_scope"] / n if n else None,
            "withhold": actions["withhold"] / n if n else None, "actions": dict(actions)}


def table_weights() -> dict[str, float]:
    design = json.loads((STUDY / "references" / "sample_design.json").read_text())["table"]["strata"]
    keys = json.loads((STUDY / "references" / "keys" / "R2_items.json").read_text())
    return {v["occurrence_id"]: 1 / design[v["stratum"]]["inclusion_probability"] for v in keys.values()}


def load_refs() -> tuple[dict[str, dict], dict[str, str]]:
    refs, status = {}, {}
    for sheet, name in (("R1", "R1_text.json"), ("R2", "R2_table.json")):
        path = RESOLVED / name
        data = json.loads(path.read_text()) if path.is_file() else {}
        status[sheet] = data.get("status", "missing")
        if data.get("status") == "complete":
            refs.update(data["references"])
    return refs, status


def block(rows_by_condition: dict[str, list[dict]], refs: dict[str, dict], weight: dict[str, float]) -> dict:
    out = {}
    for condition, rows in rows_by_condition.items():
        c = counts(rows, refs, weight) if refs else {}
        out[condition] = {"occurrences": len(rows), "coverage": coverage(rows, condition),
                          **({"counts": dict(c), **ratios(c), "ci95_cluster_bootstrap": bootstrap(rows, refs, weight)} if c.get("decidable") else
                             {"reference_dependent": "BLOCKED: no complete resolved independent references for these occurrences"})}
    return out


def failure_categories(rows: list[dict], refs: dict[str, dict]) -> dict:
    out: Counter[str] = Counter()
    items = []
    for r in rows:
        ref = refs.get(r["occurrence_id"])
        if ref is None or correct(r["resulting"], ref["reference"], r["baseline"]) is not False:
            continue
        cx = r.get("contextual") or {}
        reference = ref["reference"]
        if r["action"] == "set_entity" and r.get("grounded") is False:
            category = "unsupported evidence"
        elif r["action"] == "set_nil":
            category = "incorrect NIL"
        elif r["action"] in ("withhold", "outside_scope", "keep"):
            category = {"withhold": "incorrect abstention (withheld on a wrong annotation)", "outside_scope": "convention judged not to govern a wrong annotation",
                        "keep": "wrong annotation confirmed as the target"}[r["action"]]
        elif reference.startswith("entity:") and reference[7:] not in (cx.get("candidates") or []):
            category = "missing candidate"
        elif reference.startswith("entity:"):
            category = "wrong contextual target (candidate present)"
        else:
            category = "entity proposed where the reference is no link / not established"
        out[category] += 1
        items.append({"occurrence_id": r["occurrence_id"], "case": r["case"], "action": r["action"], "resulting": r["resulting"], "reference": reference, "category": category})
    return {"counts": dict(out), "items": items,
            "note": "assigned mechanically from the trace; granularity (broader/narrower entity) and intent mismatch need the reviewers' reading and are listed per item for them"}


def main() -> None:
    refs, status = load_refs()
    conditions = {c: read_jsonl(RAW / f"predictions_{c}.jsonl") for c in ("B0", "B1", "B2")}
    shared = {o for row in selection()["cases"] for o in row.get("thread_shared_with_earlier_case", [])}
    weight = table_weights() if (STUDY / "references" / "keys" / "R2_items.json").is_file() else {}
    nouns = {r["occurrence_id"] for r in conditions["B1"]}
    text = {c: [r for r in rows if r.get("modality") == "text"] for c, rows in conditions.items() if c != "B1"}
    report = {
        "reference_status": status,
        "text_all": block(text, refs, {}),
        "text_nouns_matched": block({c: [r for r in rows if r["occurrence_id"] in nouns] for c, rows in conditions.items() if c != "B1"} | {"B1": conditions["B1"]}, refs, {}),
        "text_thread_disjoint": block({c: [r for r in rows if r["occurrence_id"] not in shared] for c, rows in text.items()}, refs, {}),
        "tables_weighted": block({c: [r for r in rows if r.get("modality") == "table" and (not weight or r["occurrence_id"] in weight)] for c, rows in conditions.items() if c != "B1"}, refs, weight),
        "tables_population_coverage": {c: coverage([r for r in rows if r.get("modality") == "table"], c) for c, rows in conditions.items() if c != "B1"},
        "failure_categories_B2": failure_categories(conditions["B2"], refs) if refs else "BLOCKED",
    }
    SUMMARY.mkdir(parents=True, exist_ok=True)
    (SUMMARY / "table1_semantic_repair_quality.json").write_text(json.dumps(report, indent=1, default=str) + "\n")
    print(json.dumps({k: (v if k == "reference_status" else "written") for k, v in report.items()}, indent=1))
    assert "app.evaluation.reference_gold" not in sys.modules


if __name__ == "__main__":
    main()
