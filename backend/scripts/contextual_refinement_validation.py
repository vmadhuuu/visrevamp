"""Cases B and C of the focused validation: counterexample-guided refinement (P3) on real populations, live.

Against a temporary database (nothing of the project's data is touched), for each scenario: authorize the
sentence and its recorded reading, compile with the RECORDED contextual answers (no P2 model calls), then
challenge one proposed repair as the reviewer would in View 4 and ask P3 (live model) for at most one
reusable refinement. The backend's own checks (addresses the counterexample, preserves the accepted
examples, grounded, executable, exact partition) are recorded, the answer is kept for replay
(tests/fixtures/contextual/<case>-refinements.json), and everything goes into the validation report.

Run (backend venv, network, OPENAI key): .venv/bin/python -I scripts/contextual_refinement_validation.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
FIXTURES = BACKEND / "tests" / "fixtures"
DOCS = BACKEND.parent / "docs" / "reference-planner"

_tmp = tempfile.mkdtemp(prefix="visrevamp-p3-")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/p3.db"
os.environ["APP_ENV"] = "test"
os.environ["PARQUET_DATA_DIR"] = f"{_tmp}/parquet"
os.environ["ANNOTATION_ARTIFACT_DIR"] = f"{_tmp}/runs"
os.environ["REFERENCE_KG_REPLAY"] = str(FIXTURES / "kg")
os.environ["REFERENCE_CONTEXTUAL_REPLAY"] = str(FIXTURES / "contextual")

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.models import Base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.reference_planner import refinement  # noqa: E402
from app.reference_planner.contextual import OpenAIProvider, RecordingProvider  # noqa: E402
from app.reference_planner.refinement import agent_revision  # noqa: E402


def _recording_provider(case_id: str, client=None):
    """P3's what-if re-evaluates stale judgments with the LIVE model and records them (keyed by the refined
    reading), so the replay fixture also holds the refined reading's answers."""
    from openai import OpenAI

    settings = get_settings()
    model = settings.convention_compiler_model or settings.openai_validation_model
    live = OpenAIProvider(OpenAI(api_key=settings.openai_api_key, timeout=180, max_retries=1), model)
    return RecordingProvider(live, FIXTURES / "contextual" / f"{case_id}.json"), ""


refinement.provider_for = _recording_provider  # type: ignore[assignment]

API = "/api/reference-plans"

# Which proposed repair the reviewer challenges, and why (View 4's challenge). The occurrence is chosen from the
# recorded contextual run's proposals: a repair a careful reviewer would dispute, with an accepted positive example.
SCENARIOS = {
    "reddit-el-people": {
        "case": "B (counterexample refinement)",
        # "Get a grip, people." — a form of address, not a reference to a group of humans: a real semantic distinction
        # no predicate states (an earlier attempt, "citizens of one country" on an occurrence whose context did not
        # say so, was rightly refused: no_generalization; kept in the report's history).
        "challenge": {"kind": "outside_scope", "feedback": "here “people” is a form of address to the readers (vocative), not a reference to a group of humans"},
        "pick": "reddit:post:7p0qjq:1",
        "accept": 2,  # the first two other proposed repairs are marked as accepted examples
    },
    "reddit-el-he": {
        "case": "C (no valid generalization expected)",
        "challenge": {"kind": "outside_scope", "feedback": "this one refers to a person the comment never names; it should stay unlinked"},
        "pick": "first",
        "accept": 2,
    },
}


def main() -> None:
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    only = set(sys.argv[1:])
    report: dict = {"run_at": datetime.now(UTC).isoformat(timespec="seconds"), "scenarios": {}}
    with TestClient(app) as client:
        for case_id, scenario in SCENARIOS.items():
            if only and case_id not in only:
                continue
            spec = json.loads((FIXTURES / "conventions" / "contextual" / f"{case_id}.json").read_text())
            convention = client.post(f"{API}/cases/{case_id}/conventions", json=spec["convention"]).json()
            client.post(f"{API}/conventions/{convention['id']}/authorize", json={"expected_version": 1, "reason": "validation"})
            interpretation = client.post(f"{API}/conventions/{convention['id']}/interpretations", json=spec["interpretation"]).json()
            client.post(f"{API}/interpretations/{interpretation['id']}/approve", json={"expected_version": 1, "reason": "validation"})
            compiled = client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={"contextual": True}).json()
            assert compiled["contextual"]["status"] == "run", compiled.get("contextual")
            proposed = [a for a in compiled["assessments"] if a["eligibility"]["status"] == "eligible"]
            case = client.get(f"{API}/cases/{case_id}").json()
            by_id = {o["id"]: o for o in case["occurrences"]}
            target = next(a for a in proposed if a["occurrence_id"] == scenario["pick"]) if scenario["pick"] != "first" else proposed[0]
            accepted = [a["occurrence_id"] for a in proposed if a["occurrence_id"] != target["occurrence_id"]][: scenario["accept"]]
            # The accepted examples are recorded on the interpretation (as Teach by examples would), then re-approved.
            with SessionLocal() as db:
                from app.reference_planner.interpretations import STORE

                row = STORE.row(db, interpretation["id"])
                version = STORE.current(db, row)
                version.payload = {**version.payload, "examples": [{"occurrence_id": oid, "judgment": "applies", "origin": "validation"} for oid in accepted]}
                db.commit()
            challenge = client.post(f"{API}/interpretations/{interpretation['id']}/challenges", json={
                **scenario["challenge"], "occurrence_ids": [target["occurrence_id"]], "compilation_id": compiled["id"]}).json()
            print(f"== {case_id}: challenging {target['occurrence_id']} ({by_id[target['occurrence_id']]['context']['left'][-80:]!r} … ) ; accepted {accepted}", flush=True)
            # Deterministic suggestions (the exact exception and shared-context restrictions) as View 4 shows them.
            suggestions = client.get(f"{API}/challenges/{challenge['id']}/suggestions").json()
            # P3, live, recorded for replay.
            with SessionLocal() as db:
                option = agent_revision(db, challenge["id"], None, None, True, record_to=FIXTURES / "contextual" / f"{case_id}-refinements.json")
            summary = {k: option.get(k) for k in ("kind", "description", "why_included", "distinction", "rationale", "changes", "constraints", "partition", "affected", "extra")}
            if option.get("preview"):
                summary["preview_summary"] = option["preview"].get("summary")
                summary["preview_contextual"] = option["preview"].get("contextual")
            print("  P3:", json.dumps({k: summary[k] for k in ("kind", "distinction", "changes", "constraints")}, ensure_ascii=False)[:1200], flush=True)
            report["scenarios"][case_id] = {"case": scenario["case"], "challenged": target["occurrence_id"],
                                            "challenged_context": by_id[target["occurrence_id"]]["context"], "challenge": scenario["challenge"],
                                            "accepted_examples": accepted, "original_proposal": target["proposal"],
                                            "deterministic_suggestions": [{k: o.get(k) for k in ("kind", "description", "basis", "affected", "extra")} for o in suggestions["options"]],
                                            "p3": summary, "compilation_proposed": len(proposed)}
    out = DOCS / "contextual-validation.json"
    existing = json.loads(out.read_text()) if out.is_file() else {"scenarios": {}}
    previous = existing.get("refinement", {"scenarios": {}})
    existing["refinement"] = {**report, "scenarios": {**previous.get("scenarios", {}), **report["scenarios"]},
                              "history": previous.get("history", []) + [{k: v for k, v in previous.get("scenarios", {}).items() if k in report["scenarios"]}]}
    out.write_text(json.dumps(existing, indent=1, ensure_ascii=False) + "\n")
    print("wrote", out)


if __name__ == "__main__":
    main()
