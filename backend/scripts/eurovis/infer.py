"""EuroVis evaluation, 6.1 inference (LIVE, run once): reading -> A (deterministic) -> B (contextual, run 1)
-> B run 2 (variance only). Gold is never read in this process (asserted at the end).

For each held-out case of evaluation/eurovis/protocol.json:
  1. the frozen convention (template) is interpreted exactly as View 3's "Interpret with AI" does it:
     intent recovery, P1 with the intent, the intent's requirements added; the reading is frozen;
  2. A: the deterministic compile of that reading against live Wikidata (recorded);
  3. B run 1: the same reading + P2a/P2b (live model, recorded by dependency key);
  4. B run 2: P2 again with an empty cache into a separate recording, for run-to-run variance only.
Everything the run read is recorded under evaluation/eurovis/recorded/; replay.py recomputes A and B offline.

Run: cd backend && .venv/bin/python -I scripts/eurovis/infer.py [case ...]
"""

from __future__ import annotations

import json
import sys
import time
import traceback
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import METER, PROTOCOL, RECORDED, convention_for, dump, install_metering  # noqa: E402

install_metering()

from app.core.config import get_settings  # noqa: E402
from app.reference_planner import compiler, contextual  # noqa: E402
from app.reference_planner import intent as intent_mod  # noqa: E402
from app.reference_planner.cases import load_case, provider_policy  # noqa: E402
from app.reference_planner.compilation import evaluate  # noqa: E402
from app.reference_planner.contextual import OpenAIProvider, ReplayProvider  # noqa: E402
from app.reference_planner.interpretation import InterpretationBody  # noqa: E402
from app.reference_planner.interpretations import contextual_stage, convention_text  # noqa: E402
from app.reference_planner.kg import RecordingKG, WikidataKG, merge_snapshot  # noqa: E402


def summary_of(result) -> dict:
    return {k: result.summary.get(k) for k in ("applicability", "eligibility", "proposed_changes", "contextual", "why_no_repairs")}


def run_case(case_id: str, client, model: str, log: dict) -> None:
    allowed, policy = provider_policy(case_id)
    assert allowed, f"{case_id}: provider inference not allowed ({policy})"
    case = load_case(case_id)
    convention = convention_for(case_id)
    text = convention_text(convention)
    kg = RecordingKG(WikidataKG())
    METER.case = case_id
    entry: dict = {"case": case_id, "occurrences": len(case.occurrences), "convention": convention, "timing_seconds": {}}
    print(f"== {case_id} ({len(case.occurrences)}): {convention['statement'][:110]}", flush=True)

    # 1. intent recovery + P1 (the "Interpret with AI" path of the API), frozen. A reading already recorded is reused,
    #    never re-sampled (a rerun after a failure must not draw a second reading).
    reading_path = RECORDED / "readings" / f"{case_id}.json"
    if reading_path.is_file():
        stored = json.loads(reading_path.read_text())
        body = InterpretationBody.model_validate(stored["interpretation"])
        proposer = stored["proposed_by"]
        entry["timing_seconds"].update(stored.get("timing_seconds", {}))
        entry["reading_reused"] = True
    else:
        t = time.perf_counter()
        intent_map, intent_note = None, None
        try:
            intent_map = intent_mod.recover(case, text, client, model)
        except Exception as exc:  # the API proceeds from the words alone; so does the evaluation, and says so
            intent_note = f"intent not recovered: {type(exc).__name__}: {str(exc)[:200]}"
        entry["timing_seconds"]["intent"] = round(time.perf_counter() - t, 3)
        t = time.perf_counter()
        body, proposer = compiler.propose(case, convention, text, client=client, kg=kg, intent=intent_map)
        if intent_map is not None:
            body = intent_mod.apply(body, intent_map)
        entry["timing_seconds"]["P1"] = round(time.perf_counter() - t, 3)
        dump(reading_path, {
            "_note": "AGENT-PROPOSED reading of the frozen convention (intent recovery + P1), recorded once and used unchanged by A and B.",
            "case_id": case_id, "convention": convention, "interpretation": body.model_dump(mode="json"), "proposed_by": proposer,
            "intent": intent_map.model_dump(mode="json") if intent_map is not None else None, "intent_note": intent_note,
            "timing_seconds": dict(entry["timing_seconds"])})
    print("  reading target:", json.dumps(body.target.model_dump(mode="json", exclude_none=True), ensure_ascii=False)[:300], flush=True)
    print("  semantic requirements:", len(body.semantic_requirements), "| unsupported:", proposer.get("unsupported"), flush=True)

    # 2. A: deterministic (KG retrieval + planning; live Wikidata, recorded).
    t = time.perf_counter()
    plain = evaluate(case, "eurovis", text, body, kg, [])
    entry["timing_seconds"]["A_retrieval_and_planning"] = round(time.perf_counter() - t, 3)
    entry["A"] = summary_of(plain)
    print("  A:", plain.summary.get("eligibility"), flush=True)

    # 3. B run 1.
    contextual._CACHE.clear()
    provider = ReplayProvider(RECORDED / "contextual" / f"{case_id}.json", live=OpenAIProvider(client, model))  # asks only unrecorded keys
    t = time.perf_counter()
    results, run = contextual_stage(case_id, convention, body, kg, provider, "", requested=True)
    t_stage = time.perf_counter() - t
    t = time.perf_counter()
    ctx = evaluate(case, "eurovis", text, body, kg, [], contextual=results, contextual_run=run)
    entry["timing_seconds"]["B_contextual_stage"] = round(t_stage, 3)
    entry["timing_seconds"]["B_planning"] = round(time.perf_counter() - t, 3)
    entry["B_run1"] = {"run": run.model_dump(mode="json"), **summary_of(ctx)}
    print("  B:", ctx.summary.get("eligibility"), "| run:", {k: getattr(run, k) for k in ("status", "assessed", "calls", "unanswered", "kg_gaps")}, flush=True)
    kg_path = RECORDED / "kg" / f"{case_id}.json"
    snapshot = kg.snapshot()
    if kg_path.is_file():  # a rerun keeps what the earlier attempt read
        earlier = json.loads(kg_path.read_text())
        merge_snapshot(earlier, snapshot)
        snapshot = earlier
    snapshot["retrieved_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    dump(RECORDED / "kg" / f"{case_id}.json", snapshot)

    # 4. B run 2 (variance only; never the primary result).
    contextual._CACHE.clear()
    provider2 = ReplayProvider(RECORDED / "contextual-run2" / f"{case_id}.json", live=OpenAIProvider(client, model))
    t = time.perf_counter()
    results2, run2 = contextual_stage(case_id, convention, body, kg, provider2, "", requested=True)
    entry["timing_seconds"]["B_run2_contextual_stage"] = round(time.perf_counter() - t, 3)
    entry["B_run2"] = {"run": run2.model_dump(mode="json")}
    merged = kg.snapshot()
    stored = json.loads((RECORDED / "kg" / f"{case_id}.json").read_text())
    merge_snapshot(stored, merged)
    dump(RECORDED / "kg" / f"{case_id}.json", stored)
    entry["tokens"] = METER.totals(case_id)
    log["cases"][case_id] = entry


def main() -> None:
    only = set(sys.argv[1:])
    settings = get_settings()
    if not settings.openai_api_key:
        raise SystemExit("no provider key configured")
    from openai import OpenAI

    client = OpenAI(api_key=settings.openai_api_key, timeout=180, max_retries=1)
    model = settings.convention_compiler_model or settings.openai_validation_model
    assert model == PROTOCOL["model"]["model"], f"model {model} differs from the frozen protocol"
    assert settings.openai_reasoning_effort == PROTOCOL["model"]["reasoning_effort"]
    log_path = RECORDED / "usage" / "infer-log.json"
    log = json.loads(log_path.read_text()) if log_path.is_file() else {"cases": {}, "errors": {}}
    log["model"], log["started_at"] = model, datetime.now(UTC).isoformat(timespec="seconds")
    import platform

    log["host"] = {"machine": platform.machine(), "platform": platform.platform(), "python": platform.python_version()}
    for case_id in PROTOCOL["splits"]["held_out_contextual"]["cases"]:
        if only and case_id not in only:
            continue
        if case_id in log["cases"] and not only:
            print("skip (already recorded):", case_id)
            continue
        try:
            run_case(case_id, client, model, log)
            log["errors"].pop(case_id, None)
        except Exception as exc:
            log["errors"][case_id] = f"{type(exc).__name__}: {exc}\n{traceback.format_exc()[-1500:]}"
            print("  FAILED:", log["errors"][case_id][:400], flush=True)
        log["calls"] = [c for c in log.get("calls", []) if c["case"] != case_id] + [c for c in METER.calls if c["case"] == case_id]
        dump(log_path, log)
    assert "app.evaluation.reference_gold" not in sys.modules, "gold was imported during inference"
    print("gold isolation: app.evaluation.reference_gold never imported in this process")


if __name__ == "__main__":
    main()
