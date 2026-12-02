"""Workflow figure (DRAFT): one LIVE run of Reddit "power" with a plain-language convention, recorded for replay.

    cd backend && .venv/bin/python -I scripts/eurovis/final_eval/figure_power_infer.py

The final study's convention text named a Wikidata id; the figure shows a first-time reviewer's own words instead, and the
recorded answers must match the text on screen, so this asks the model again with that text: intent recovery, P1, the
fidelity check (as View 3's "Interpret with AI"), then the contextual stage, every answer recorded under
evaluation/eurovis/final-eval/figure-replay/ (which is wiped first). The frozen final-study recordings are not touched.
Illustration only: no evaluation result comes from this run.
"""

from __future__ import annotations

import json
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(BACKEND))

from app.core.config import get_settings  # noqa: E402
from app.reference_planner import compiler, contextual  # noqa: E402
from app.reference_planner import intent as intent_mod  # noqa: E402
from app.reference_planner.cases import load_case, provider_policy  # noqa: E402
from app.reference_planner.compilation import evaluate  # noqa: E402
from app.reference_planner.contextual import OpenAIProvider, ReplayProvider  # noqa: E402
from app.reference_planner.interpretations import contextual_stage, convention_text  # noqa: E402
from app.reference_planner.kg import RecordingKG, WikidataKG  # noqa: E402

CASE = "reddit-el-power"
OUT = BACKEND.parent / "evaluation" / "eurovis" / "final-eval" / "figure-replay"
CONVENTION = {
    "statement": ("When a comment uses the word “power”, link it to what the writer means by it: a specific group or organisation "
                  "if it stands for one, or the general idea of power if it's used that way. If it doesn't really refer to anything, "
                  "leave it unlinked."),
    "applies_when": "the word power", "granularity": "what the writer means: a specific group, or the general idea",
    "authority": "", "exceptions": "uses that don't refer to anything",
}


def main() -> dict:
    allowed, policy = provider_policy(CASE)
    assert allowed, policy
    settings = get_settings()
    from openai import OpenAI

    client = OpenAI(api_key=settings.openai_api_key, timeout=180, max_retries=1)
    model = settings.convention_compiler_model or settings.openai_validation_model
    shutil.rmtree(OUT, ignore_errors=True)  # a new run replaces the old recordings entirely
    for sub in ("readings", "contextual", "kg"):
        (OUT / sub).mkdir(parents=True)
    case = load_case(CASE)
    text = convention_text(CONVENTION)
    kg = RecordingKG(WikidataKG())
    intent_map = intent_mod.recover(case, text, client, model)
    body, proposer = compiler.propose(case, CONVENTION, text, client=client, kg=kg, intent=intent_map)
    intent_map = intent_mod.fidelity(body, intent_map, text, client, model)
    body = intent_mod.apply(body, intent_map, convention_text=text)
    (OUT / "readings" / f"{CASE}.json").write_text(json.dumps({
        "_note": "Workflow-figure reading: AGENT-PROPOSED from the plain-language convention, recorded once.", "case_id": CASE,
        "convention": CONVENTION, "interpretation": body.model_dump(mode="json"), "proposed_by": proposer,
        "intent": intent_map.model_dump(mode="json"), "recorded_at": datetime.now(UTC).isoformat(timespec="seconds")}, indent=1, ensure_ascii=False) + "\n")
    contextual._CACHE.clear()
    provider = ReplayProvider(OUT / "contextual" / f"{CASE}.json", live=OpenAIProvider(client, model))
    results, run = contextual_stage(CASE, CONVENTION, body, kg, provider, "", requested=True)
    result = evaluate(case, "figure", text, body, kg, [], contextual=results, contextual_run=run)
    (OUT / "kg" / f"{CASE}.json").write_text(json.dumps(kg.snapshot(), ensure_ascii=False) + "\n")
    plan = {a.occurrence_id: {"action": a.action, "proposal": a.proposal.title if a.proposal else None, "current": a.current.title or a.current.kind,
                              "status": a.contextual.status if a.contextual else None} for a in result.assessments}
    return {"model": model, "contextual": run.status, "calls": run.calls, "plan": plan}


if __name__ == "__main__":
    print(json.dumps(main(), indent=1, ensure_ascii=False))
    assert "app.evaluation.reference_gold" not in sys.modules
