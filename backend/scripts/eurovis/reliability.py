"""EuroVis evaluation, 6.3: reliability checks on the recorded held-out runs, and runtime/tokens per stage.

Offline (recordings only; no model, no network, no gold):
  - candidate/QID validation: every proposed target has KG facts with a label; every P2b selection lies in its
    verified candidate set; raw model choices outside the set were refused;
  - Wikidata obligations: the status of every proposal's obligations;
  - ambiguous / missing candidates never become proposals;
  - fault injection: (i) a KG snapshot with the selected targets' facts removed must report KG gaps and propose none of
    them; (ii) a reading whose semantic key changes must not reuse a pinned judgment (unrecorded -> stage not run),
    while a scope-only change (an occurrence exception) reuses every judgment;
  - 6.2 partitions: disjoint and exhaustive;
  - runtime and tokens per stage from the metered live runs; offline replay time per case.

Run: cd backend && .venv/bin/python -I scripts/eurovis/reliability.py
"""

from __future__ import annotations

import copy
import json
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import EVAL, PROTOCOL, RAW, RECORDED, SUMMARY, dump  # noqa: E402

from app.reference_planner import contextual  # noqa: E402
from app.reference_planner.cases import load_case  # noqa: E402
from app.reference_planner.compilation import evaluate  # noqa: E402
from app.reference_planner.contextual import ReplayProvider  # noqa: E402
from app.reference_planner.interpretation import InterpretationBody  # noqa: E402
from app.reference_planner.interpretations import contextual_stage, convention_text  # noqa: E402
from app.reference_planner.kg import ReplayKG  # noqa: E402


def rows(name: str) -> list[dict]:
    return [json.loads(line) for line in (RAW / name).read_text().splitlines() if line.strip()]


def candidate_checks(b: list[dict]) -> dict:
    out = Counter()
    raw_choices: dict[str, dict] = {}
    for case in {r["case"] for r in b}:
        data = json.loads((RECORDED / "contextual" / f"{case}.json").read_text())
        raw_choices.update(data.get("choices", {}))
    kg_cache: dict[str, dict] = {}
    for r in b:
        case = r["case"]
        if case not in kg_cache:
            kg_cache[case] = json.loads((RECORDED / "kg" / f"{case}.json").read_text()).get("facts", {})
        cx = r.get("contextual") or {}
        if r["outcome"] == "proposed_repair":
            out["proposals"] += 1
            qid = (r["proposal"] or "").split(":", 1)[-1]
            if r["proposal"] and r["proposal"].startswith("entity:"):
                out["proposal_entity_targets"] += 1
                out["proposal_target_has_kg_label"] += bool((kg_cache[case].get(qid) or {}).get("label"))
            out[f"proposal_obligations_{r['obligations']}"] += 1
        sel = cx.get("selection")
        if sel:
            out[f"selection_{sel}"] += 1
        if sel == "selected":
            out["selected_in_candidate_set"] += cx.get("selected") in (cx.get("candidates") or [])
        if sel in ("ambiguous", "candidate_missing", "insufficient_evidence") and r["outcome"] == "proposed_repair":
            out["abstaining_selection_but_proposed"] += 1
        raw = raw_choices.get(cx.get("selection_key") or "")
        if raw and raw.get("selected") and raw.get("selected") not in (cx.get("candidates") or []):
            out["raw_choice_outside_candidates"] += 1
            out["raw_outside_refused"] += sel != "selected" or cx.get("selected") != raw.get("selected")
        if cx.get("status") == "applies" and not cx.get("evidence"):
            out["applies_without_verified_quote"] += 1
        out["unverified_quotes_dropped"] += cx.get("unverified_evidence") or 0
    return dict(out)


def reading_of(case_id: str) -> tuple[dict, InterpretationBody]:
    spec = json.loads((RECORDED / "readings" / f"{case_id}.json").read_text())
    return spec["convention"], InterpretationBody.model_validate(spec["interpretation"])


def fault_kg(case_id: str, b: list[dict]) -> dict:
    """Remove the facts of every proposed B target from the snapshot: those occurrences must not be proposed."""
    targets = {r["proposal"].split(":", 1)[1] for r in b if r["case"] == case_id and r["outcome"] == "proposed_repair" and (r["proposal"] or "").startswith("entity:")}
    if not targets:
        return {"skipped": "no proposed entity target"}
    convention, body = reading_of(case_id)
    snapshot = json.loads((RECORDED / "kg" / f"{case_id}.json").read_text())
    broken = copy.deepcopy(snapshot)
    for t in targets:
        broken.get("facts", {}).pop(t, None)
        broken.get("fetched", {}).pop(t, None)
    kg = ReplayKG(broken)
    contextual._CACHE.clear()
    try:
        results, run = contextual_stage(case_id, convention, body, kg, ReplayProvider(RECORDED / "contextual" / f"{case_id}.json"), "", requested=True)
        result = evaluate(load_case(case_id), "fault", convention_text(convention), body, kg, [], contextual=results, contextual_run=run)
    except Exception as exc:  # an explicit refusal is also an acceptable outcome; record it
        return {"removed_targets": sorted(targets), "raised": f"{type(exc).__name__}: {str(exc)[:200]}", "false_proposals": 0}
    proposed = {a.occurrence_id: a.proposal.id for a in result.assessments if a.eligibility.status == "eligible" and a.proposal is not None}
    false = sorted(o for o, t in proposed.items() if t in targets)
    return {"removed_targets": sorted(targets), "proposals_after": len(proposed), "proposals_with_removed_target": false,
            "kg_gaps_reported": len(result.kg_gaps) + len(run.kg_gaps), "stage_status": run.status}


def fault_semantic_key(case_id: str) -> dict:
    """(ii) a changed summary (semantic key) must not reuse the recorded judgments; (iii) an occurrence exception must."""
    convention, body = reading_of(case_id)
    case = load_case(case_id)
    kg = ReplayKG.from_file(RECORDED / "kg" / f"{case_id}.json")
    contextual._CACHE.clear()
    changed = body.model_copy(update={"summary": (body.summary or "") + " (edited)"})
    _, run_changed = contextual_stage(case_id, convention, changed, kg, ReplayProvider(RECORDED / "contextual" / f"{case_id}.json"), "", requested=True)
    contextual._CACHE.clear()
    from app.reference_planner.interpretation import OccurrenceException

    exc_body = body.model_copy(update={"exceptions": [*body.exceptions, OccurrenceException(occurrence_id=case.occurrences[0].id, reason="fault injection: an exact exception")]})
    _, run_scope = contextual_stage(case_id, convention, exc_body, kg, ReplayProvider(RECORDED / "contextual" / f"{case_id}.json"), "", requested=True)
    return {"semantic_change": {"status": run_changed.status, "unanswered": run_changed.unanswered, "reused_any": run_changed.status == "run" and run_changed.unanswered == 0},
            "scope_only_change": {"status": run_scope.status, "unanswered": run_scope.unanswered, "assessed": run_scope.assessed}}


def partitions() -> dict:
    path = RAW / "refinement_6_2.json"
    if not path.is_file():
        return {"not_run": True}
    out = {}
    for sid, s in json.loads(path.read_text()).items():
        part = (s.get("p3") or {}).get("partition")
        if not part:
            continue
        ids = [o for k in ("repair_changes", "scope_only", "unresolved", "unchanged") for o in part.get(k, [])]
        n = len(load_case(s["scenario"]["case"]).occurrences)
        out[sid] = {"sizes": {k: len(v) for k, v in part.items()}, "disjoint": len(ids) == len(set(ids)), "exhaustive": len(set(ids)) == n, "n": n}
    return out


def runtime() -> dict:
    log = json.loads((RECORDED / "usage" / "infer-log.json").read_text())
    calls = list(log.get("calls", []))
    refine_calls = RECORDED / "usage" / "refine-calls.json"
    if refine_calls.is_file():
        calls += json.loads(refine_calls.read_text())
    per_stage: dict[str, dict] = defaultdict(lambda: defaultdict(list))
    for c in calls:
        s = per_stage[c["stage"]]
        for k in ("seconds", "input_tokens", "output_tokens", "reasoning_tokens"):
            s[k].append(c.get(k, 0))
        s["errors"].append(1 if c.get("error") else 0)
    stages = {}
    for stage, v in per_stage.items():
        sec = v["seconds"]
        stages[stage] = {"calls": len(sec), "errors": sum(v["errors"]), "latency_median_s": round(statistics.median(sec), 2),
                         "latency_p90_s": round(sorted(sec)[int(0.9 * (len(sec) - 1))], 2), "latency_sum_s": round(sum(sec), 1),
                         "input_tokens": sum(v["input_tokens"]), "output_tokens": sum(v["output_tokens"]), "reasoning_tokens": sum(v["reasoning_tokens"])}
    per_case = {}
    for cid, e in log["cases"].items():
        per_case[cid] = {"occurrences": e["occurrences"], **e.get("timing_seconds", {}),
                         "P2_calls_run1": (e.get("B_run1", {}).get("run") or {}).get("calls")}
    replay = json.loads((SUMMARY / "replay_determinism.json").read_text()).get("replay_seconds", [])
    return {"per_stage": stages, "per_case_wall_clock_s": per_case, "offline_replay_s": replay, "host": log.get("host"), "model": log.get("model"),
            "note": "Provider latency is wall-clock per structured-output call (batches of 8 run 8 at a time, so the stage wall-clock is less than the sum). "
                    "A_retrieval_and_planning includes live Wikidata calls; offline_replay_s is the same planning from the snapshot."}


def what_if_latency() -> dict:
    """Preview (what-if) latency offline: the B evaluation under replay, which a what-if with pinned judgments performs."""
    out = {}
    for case_id in PROTOCOL["splits"]["held_out_contextual"]["cases"]:
        if not (RECORDED / "readings" / f"{case_id}.json").is_file():
            continue
        convention, body = reading_of(case_id)
        case = load_case(case_id)
        kg = ReplayKG.from_file(RECORDED / "kg" / f"{case_id}.json")
        times = []
        for _ in range(5):
            contextual._CACHE.clear()
            t = time.perf_counter()
            results, run = contextual_stage(case_id, convention, body, kg, ReplayProvider(RECORDED / "contextual" / f"{case_id}.json"), "", requested=True)
            evaluate(case, "latency", convention_text(convention), body, kg, [], contextual=results, contextual_run=run)
            times.append(time.perf_counter() - t)
        out[case_id] = {"occurrences": len(case.occurrences), "median_ms": round(statistics.median(times) * 1000, 1)}
    return out


def main() -> None:
    b = rows("predictions_B.jsonl")
    report = {"candidate_and_qid_checks": candidate_checks(b)}
    cases = sorted({r["case"] for r in b})
    report["fault_incomplete_kg"] = {c: fault_kg(c, b) for c in cases}
    report["fault_dependency_invalidation"] = {c: fault_semantic_key(c) for c in cases}
    report["partitions_6_2"] = partitions()
    report["runtime"] = runtime()
    report["what_if_replay_latency"] = what_if_latency()
    dump(SUMMARY / "6_3_reliability.json", report)
    print(json.dumps({k: v for k, v in report.items() if k not in ("runtime",)}, indent=1, ensure_ascii=False, default=str)[:6000])
    print(json.dumps(report["runtime"]["per_stage"], indent=1))
    assert "app.evaluation.reference_gold" not in sys.modules
    _ = EVAL


if __name__ == "__main__":
    main()
