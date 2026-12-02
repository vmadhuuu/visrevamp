"""Final study, B2 (Convera automatic) inference: LIVE once per case, every model and Wikidata answer recorded.

    cd backend && .venv/bin/python -I scripts/eurovis/final_study/infer_fs.py [case ...]

Per case, as View 3's "Interpret with AI" does it in the evaluated code: intent recovery, P1 with the intent, the fidelity
check, the intent applied with NO reviewer approval (what the check flags stays withheld); the reading is frozen. Then the
contextual stage (P2a/P2b with the recovery pass; live model and live Wikidata, both recorded) and the plan. A recorded
reading or answer is reused, never re-sampled. Gold is never read (asserted at the end). Provider policy is asserted per case.
"""

from __future__ import annotations

import json
import platform
import sys
import time
import traceback
from datetime import UTC, datetime
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[3])]
from common import METER, STAGE_OF_SCHEMA, dump, install_metering  # noqa: E402
from fs_common import (  # noqa: E402
    PROTOCOL,
    RECORDINGS,
    STUDY,
    case_surface,
    cases,
    convention_for,
    inputs_of,
    template_of,
)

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


def freeze_conventions() -> dict:
    """The instantiated convention of every case, written once before the first inference and never changed."""
    path = STUDY / "conventions.json"
    if path.is_file():
        return json.loads(path.read_text())
    out = {}
    for case_id in cases():
        surface = case_surface(load_case(case_id))
        out[case_id] = {"template": template_of(case_id), "inputs": inputs_of(case_id, surface), "convention": convention_for(case_id, surface)}
    dump(path, {"_note": "Instantiated from protocol.json's templates before any inference; frozen.", "frozen_at": datetime.now(UTC).isoformat(timespec="seconds"), "cases": out})
    return json.loads(path.read_text())


def read(case, convention: dict, text: str, client, model: str, kg) -> tuple[InterpretationBody, dict, dict]:
    path = RECORDINGS / "readings" / f"{case.id}.json"
    if path.is_file():
        stored = json.loads(path.read_text())
        return InterpretationBody.model_validate(stored["interpretation"]), stored["proposed_by"], {**stored.get("timing_seconds", {}), "reused": True}
    timing: dict = {}
    t = time.perf_counter()
    intent_map, note, fidelity_note = None, None, None
    try:
        intent_map = intent_mod.recover(case, text, client, model)
    except Exception as exc:
        note = f"intent not recovered: {type(exc).__name__}: {str(exc)[:200]}"
    timing["intent"] = round(time.perf_counter() - t, 3)
    t = time.perf_counter()
    body, proposer = compiler.propose(case, convention, text, client=client, kg=kg, intent=intent_map)
    timing["P1"] = round(time.perf_counter() - t, 3)
    if intent_map is not None:
        t = time.perf_counter()
        try:
            intent_map = intent_mod.fidelity(body, intent_map, text, client, model)
        except Exception as exc:
            fidelity_note = f"fidelity not checked: {type(exc).__name__}: {str(exc)[:200]}"
        timing["fidelity"] = round(time.perf_counter() - t, 3)
        body = intent_mod.apply(body, intent_map, convention_text=text)
    dump(path, {"_note": "AGENT-PROPOSED reading, recorded once; no reviewer approval was given (flagged items withheld).",
                "case_id": case.id, "convention": convention, "interpretation": body.model_dump(mode="json"), "proposed_by": proposer,
                "intent": intent_map.model_dump(mode="json") if intent_map is not None else None, "intent_note": note,
                "fidelity_note": fidelity_note, "timing_seconds": timing, "recorded_at": datetime.now(UTC).isoformat(timespec="seconds")})
    return body, proposer, timing


def run_case(case_id: str, conventions: dict, client, model: str, log: dict) -> None:
    allowed, policy = provider_policy(case_id)
    assert allowed, f"{case_id}: provider inference not allowed ({policy})"
    case = load_case(case_id)
    convention = conventions["cases"][case_id]["convention"]
    text = convention_text(convention)
    kg = RecordingKG(WikidataKG())
    METER.case = case_id
    print(f"== {case_id} ({len(case.occurrences)})", flush=True)
    started = datetime.now(UTC).isoformat(timespec="seconds")
    body, proposer, timing = read(case, convention, text, client, model, kg)
    concept = conventions["cases"][case_id]["inputs"].get("concept_qid")
    if concept:  # the named concept's facts, for B1 (recorded with the rest)
        kg.facts([concept], ["P31"])
    contextual._CACHE.clear()
    provider = ReplayProvider(RECORDINGS / "contextual" / f"{case_id}.json", live=OpenAIProvider(client, model))
    t = time.perf_counter()
    results, run = contextual_stage(case_id, convention, body, kg, provider, "", requested=True)
    timing["P2_stage"] = round(time.perf_counter() - t, 3)
    t = time.perf_counter()
    result = evaluate(case, "eurovis-final", text, body, kg, [], contextual=results, contextual_run=run)
    timing["planning"] = round(time.perf_counter() - t, 3)
    path = RECORDINGS / "kg" / f"{case_id}.json"
    snapshot = kg.snapshot()
    if path.is_file():
        earlier = json.loads(path.read_text())
        merge_snapshot(earlier, snapshot)
        snapshot = earlier
    snapshot["retrieved_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    dump(path, snapshot)
    summary = {k: result.summary.get(k) for k in ("eligibility", "proposed_changes", "actions", "contextual")}
    print("  ", json.dumps(summary)[:300], flush=True)
    log["cases"][case_id] = {"occurrences": len(case.occurrences), "started_at": started, "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
                             "timing_seconds": timing, "summary": summary, "run": run.model_dump(mode="json"), "tokens": METER.totals(case_id),
                             "unsupported": proposer.get("unsupported")}


def main() -> None:
    only = set(sys.argv[1:])
    settings = get_settings()
    if not settings.openai_api_key:
        raise SystemExit("no provider key configured")
    from openai import OpenAI

    client = OpenAI(api_key=settings.openai_api_key, timeout=180, max_retries=1)
    model = settings.convention_compiler_model or settings.openai_validation_model
    assert model == PROTOCOL["model"]["model"] and settings.openai_reasoning_effort == PROTOCOL["model"]["reasoning_effort"], "model differs from the protocol"
    conventions = freeze_conventions()
    log_path = RECORDINGS / "usage" / "infer-log.json"
    log = json.loads(log_path.read_text()) if log_path.is_file() else {"cases": {}, "errors": {}}
    log.update({"model": model, "reasoning_effort": settings.openai_reasoning_effort, "started_at": datetime.now(UTC).isoformat(timespec="seconds"),
                "host": {"machine": platform.machine(), "platform": platform.platform(), "python": platform.python_version()}})
    for case_id in cases():
        if (only and case_id not in only) or (case_id in log["cases"] and not only):
            continue
        try:
            run_case(case_id, conventions, client, model, log)
            log["errors"].pop(case_id, None)
        except Exception as exc:
            log["errors"][case_id] = f"{type(exc).__name__}: {exc}\n{traceback.format_exc()[-1500:]}"
            print("  FAILED:", log["errors"][case_id][:400], flush=True)
        log["calls"] = [c for c in log.get("calls", []) if c["case"] != case_id] + [c for c in METER.calls if c["case"] == case_id]
        dump(log_path, log)
    log["finished_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    dump(log_path, log)
    assert "app.evaluation.reference_gold" not in sys.modules, "gold was imported during inference"
    print("gold isolation: app.evaluation.reference_gold never imported in this process; errors:", list(log["errors"]))


if __name__ == "__main__":
    main()
