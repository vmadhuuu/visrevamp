"""Final evaluation, LIVE once: the original reading (P1) on the DERIVATION view, then B2 on the whole case, all recorded.

    cd backend && REFERENCE_PROVIDER_AUTHORIZED_DATASETS=mewsli9-en-eval \
        .venv/bin/python -I scripts/eurovis/final_eval/infer.py
    then: .venv/bin/python -I scripts/eurovis/final_eval/fe.py replay_fs.py      # B2 predictions, replayed twice

The reading is proposed exactly as the final study's infer_fs.read does it (intent recovery, P1, the fidelity check, the
intent applied without reviewer approval), but from the derivation-only view, so no test occurrence informs the original
interpretation. It is frozen and copied to the whole case, whose contextual stage (P2a/P2b with recovery) is then run and
recorded: the starting annotations of every occurrence. Refuses unless the conventions are FINAL and the code and protocol are frozen.
A recorded answer is reused, never re-sampled.
"""

from __future__ import annotations

import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "final_study"), str(HERE.parent), str(HERE.parents[2])]
import fe  # noqa: E402  (rebinds fs_common to final-eval)
import splitcases  # noqa: E402

STUDY = fe.STUDY


def main() -> dict:
    conventions = json.loads((STUDY / "conventions.json").read_text()) if (STUDY / "conventions.json").is_file() else None
    if not conventions or not str(conventions.get("_status", "")).startswith("FINAL"):
        raise SystemExit("BLOCKED: conventions.json is not FINAL (fe.py freeze-conventions after the author sets the policy)")
    protocol = json.loads((STUDY / "protocol.json").read_text())
    if not protocol.get("code_frozen_at") or not protocol.get("frozen_at"):
        raise SystemExit("BLOCKED: freeze the implementation (experiment.py freeze-code) and the protocol (experiment.py freeze) first")
    import experiment  # noqa: PLC0415

    experiment.check_digests()
    splitcases.install()
    import infer_fs  # noqa: PLC0415  (installs metering; reads fs_common as rebound)
    from openai import OpenAI  # noqa: PLC0415

    from app.core.config import get_settings  # noqa: PLC0415
    from app.reference_planner import contextual  # noqa: PLC0415
    from app.reference_planner.cases import load_case, provider_policy  # noqa: PLC0415
    from app.reference_planner.compilation import evaluate  # noqa: PLC0415
    from app.reference_planner.contextual import OpenAIProvider, ReplayProvider  # noqa: PLC0415
    from app.reference_planner.interpretations import (  # noqa: PLC0415
        contextual_stage,
        convention_text,
    )
    from app.reference_planner.kg import RecordingKG, WikidataKG, merge_snapshot  # noqa: PLC0415

    settings = get_settings()
    model = settings.convention_compiler_model or settings.openai_validation_model
    assert model == protocol["model"]["model"] and settings.openai_reasoning_effort == protocol["model"]["reasoning_effort"], "model differs from the protocol"
    client = OpenAI(api_key=settings.openai_api_key, timeout=180, max_retries=1)
    rec = fe.fs_common.RECORDINGS
    log_path = rec / "usage" / "infer-log.json"
    log = json.loads(log_path.read_text()) if log_path.is_file() else {"cases": {}}
    for case_id in fe.CASES:
        allowed, policy = provider_policy(case_id)
        assert allowed, f"{case_id}: {policy}"
        convention = conventions["cases"][case_id]["convention"]
        text = convention_text(convention)
        kg = RecordingKG(WikidataKG())
        infer_fs.METER.case = case_id
        started = time.perf_counter()
        derivation_case = load_case(splitcases.derivation(case_id))
        body, proposer, timing = infer_fs.read(derivation_case, convention, text, client, model, kg)  # readings/<case>--derivation.json
        reading = json.loads((rec / "readings" / f"{derivation_case.id}.json").read_text())
        reading["_note"] = "Proposed on the DERIVATION view only (no test occurrence informed it), then frozen for the whole case."
        reading["case_id"] = case_id
        (rec / "readings" / f"{case_id}.json").write_text(json.dumps(reading, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        contextual._CACHE.clear()
        provider = ReplayProvider(rec / "contextual" / f"{case_id}.json", live=OpenAIProvider(client, model))
        results, run = contextual_stage(case_id, convention, body, kg, provider, "", requested=True)
        result = evaluate(load_case(case_id), "eurovis-final-eval", text, body, kg, [], contextual=results, contextual_run=run)
        path = rec / "kg" / f"{case_id}.json"
        snapshot = kg.snapshot()
        if path.is_file():
            earlier = json.loads(path.read_text())
            merge_snapshot(earlier, snapshot)
            snapshot = earlier
        snapshot["retrieved_at"] = datetime.now(UTC).isoformat(timespec="seconds")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(snapshot, ensure_ascii=False) + "\n", encoding="utf-8")
        log["cases"][case_id] = {"occurrences": len(result.assessments), "seconds": round(time.perf_counter() - started, 1), "timing": timing,
                                 "contextual": run.model_dump(mode="json"), "tokens": infer_fs.METER.totals(case_id), "proposed_by": proposer,
                                 "summary": {k: result.summary.get(k) for k in ("eligibility", "proposed_changes", "actions")}}
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(json.dumps(log, indent=1, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    assert "app.evaluation.reference_gold" not in sys.modules, "gold was imported during inference"
    return {c: v["summary"] for c, v in log["cases"].items()}


if __name__ == "__main__":
    print(json.dumps(main(), indent=1, ensure_ascii=False, default=str))
