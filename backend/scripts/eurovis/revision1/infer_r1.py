"""Revision 1 inference (LIVE, run once per case and condition): reading -> contextual stage -> plan, recorded.

    cd backend && .venv/bin/python -I scripts/eurovis/revision1/infer_r1.py R [case ...]   # revised code
    cd backend && .venv/bin/python -I scripts/eurovis/revision1/infer_r1.py O [case ...]   # original code (overlay)

R runs on the development cases (the first evaluation's held-out cases) and the new held-out cases; O runs only on the
new held-out cases (on development cases O is the first evaluation's B run 1, already recorded). Each case: the frozen
convention (revision1/protocol.json) interpreted exactly as View 3's "Interpret with AI" does it in that code version
(R: intent recovery, P1 with the intent, the fidelity check, the intent applied with no reviewer approval; O: intent
recovery, P1, the intent applied), frozen; then the contextual stage (live model and live Wikidata, both recorded); then
the plan. A recorded reading is reused, never re-sampled. Gold is never read (asserted at the end).
"""

from __future__ import annotations

import json
import sys
import time
import traceback
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONDITION = sys.argv[1] if len(sys.argv) > 1 else ""
if CONDITION not in ("O", "R"):
    raise SystemExit("usage: infer_r1.py O|R [case ...]")
sys.path.insert(0, str(HERE))
if CONDITION == "O":
    from original_overlay import install

    install()
sys.path.insert(0, str(HERE.parent))
from common import METER, STAGE_OF_SCHEMA, dump, install_metering  # noqa: E402

STAGE_OF_SCHEMA["FidelityBatch"] = "fidelity"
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

REVISION = HERE.parents[2].parent / "evaluation" / "eurovis" / "revision1"
PROTOCOL = json.loads((REVISION / "protocol.json").read_text())
RECORDED = REVISION / "recorded" / CONDITION


def convention_for(case_id: str) -> dict[str, str]:
    inputs = PROTOCOL["case_inputs"][case_id]
    template = PROTOCOL["convention_templates"][inputs["template"]]
    return {k: template[k].format(**inputs) for k in ("statement", "applies_when", "granularity", "authority", "exceptions")}


def cases_for_condition() -> list[str]:
    held_out = PROTOCOL["splits"]["held_out_revision1"]["cases"]
    if CONDITION == "O":
        return held_out
    first = json.loads((REVISION.parent / "protocol.json").read_text())["splits"]["held_out_contextual"]["cases"]
    return first + held_out


def read(case, convention: dict, text: str, client, model: str, kg) -> tuple[InterpretationBody, dict, dict]:
    """The reading as this code version's "Interpret with AI" makes it (frozen once recorded)."""
    path = RECORDED / "readings" / f"{case.id}.json"
    if path.is_file():
        stored = json.loads(path.read_text())
        return InterpretationBody.model_validate(stored["interpretation"]), stored["proposed_by"], {**stored.get("timing_seconds", {}), "reused": True}
    timing: dict = {}
    t = time.perf_counter()
    intent_map, note = None, None
    try:
        intent_map = intent_mod.recover(case, text, client, model)
    except Exception as exc:
        note = f"intent not recovered: {type(exc).__name__}: {str(exc)[:200]}"
    timing["intent"] = round(time.perf_counter() - t, 3)
    t = time.perf_counter()
    body, proposer = compiler.propose(case, convention, text, client=client, kg=kg, intent=intent_map)
    timing["P1"] = round(time.perf_counter() - t, 3)
    fidelity_note = None
    if intent_map is not None and CONDITION == "R":
        t = time.perf_counter()
        try:
            intent_map = intent_mod.fidelity(body, intent_map, text, client, model)
        except Exception as exc:
            fidelity_note = f"fidelity not checked: {type(exc).__name__}: {str(exc)[:200]}"
        timing["fidelity"] = round(time.perf_counter() - t, 3)
        body = intent_mod.apply(body, intent_map, convention_text=text)  # no reviewer approval: flagged items stay withheld
    elif intent_map is not None:
        body = intent_mod.apply(body, intent_map)
    dump(path, {"_note": f"AGENT-PROPOSED reading ({CONDITION} code), recorded once; no reviewer approval was given.",
                "case_id": case.id, "condition": CONDITION, "convention": convention, "interpretation": body.model_dump(mode="json"),
                "proposed_by": proposer, "intent": intent_map.model_dump(mode="json") if intent_map is not None else None,
                "intent_note": note, "fidelity_note": fidelity_note, "timing_seconds": timing})
    return body, proposer, timing


def run_case(case_id: str, client, model: str, log: dict) -> None:
    allowed, policy = provider_policy(case_id)
    assert allowed, f"{case_id}: provider inference not allowed ({policy})"
    case = load_case(case_id)
    convention = convention_for(case_id)
    text = convention_text(convention)
    kg = RecordingKG(WikidataKG())
    METER.case = case_id
    print(f"== [{CONDITION}] {case_id} ({len(case.occurrences)})", flush=True)
    body, proposer, timing = read(case, convention, text, client, model, kg)
    inputs = PROTOCOL["case_inputs"][case_id]
    if inputs.get("concept_qid"):  # the named concept's facts, for the A_named comparison (recorded with the rest)
        kg.facts([inputs["concept_qid"]], ["P31"])
    contextual._CACHE.clear()
    provider = ReplayProvider(RECORDED / "contextual" / f"{case_id}.json", live=OpenAIProvider(client, model))
    t = time.perf_counter()
    results, run = contextual_stage(case_id, convention, body, kg, provider, "", requested=True)
    timing["P2_stage"] = round(time.perf_counter() - t, 3)
    t = time.perf_counter()
    result = evaluate(case, "eurovis-r1", text, body, kg, [], contextual=results, contextual_run=run)
    timing["planning"] = round(time.perf_counter() - t, 3)
    path = RECORDED / "kg" / f"{case_id}.json"
    snapshot = kg.snapshot()
    if path.is_file():
        earlier = json.loads(path.read_text())
        merge_snapshot(earlier, snapshot)
        snapshot = earlier
    snapshot["retrieved_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    dump(path, snapshot)
    summary = {k: result.summary.get(k) for k in ("eligibility", "proposed_changes", "actions", "contextual")}
    print("  ", json.dumps(summary)[:400], "| run:", {k: getattr(run, k, None) for k in ("calls", "unanswered", "recovery_runs", "recovered")}, flush=True)
    log["cases"][case_id] = {"occurrences": len(case.occurrences), "timing_seconds": timing, "summary": summary,
                             "run": run.model_dump(mode="json"), "tokens": METER.totals(case_id), "unsupported": proposer.get("unsupported")}


def main() -> None:
    only = set(sys.argv[2:])
    settings = get_settings()
    if not settings.openai_api_key:
        raise SystemExit("no provider key configured")
    from openai import OpenAI

    client = OpenAI(api_key=settings.openai_api_key, timeout=180, max_retries=1)
    model = settings.convention_compiler_model or settings.openai_validation_model
    assert model == PROTOCOL["model"]["model"] and settings.openai_reasoning_effort == PROTOCOL["model"]["reasoning_effort"], "model differs from the protocol"
    log_path = RECORDED / "usage" / "infer-log.json"
    log = json.loads(log_path.read_text()) if log_path.is_file() else {"cases": {}, "errors": {}}
    log.update({"condition": CONDITION, "model": model, "started_at": datetime.now(UTC).isoformat(timespec="seconds")})
    import platform

    log["host"] = {"machine": platform.machine(), "platform": platform.platform(), "python": platform.python_version()}
    for case_id in cases_for_condition():
        if (only and case_id not in only) or (case_id in log["cases"] and not only):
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
