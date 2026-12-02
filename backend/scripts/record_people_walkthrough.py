"""Case B, recorded exactly as the browser walkthrough will replay it (Reddit "people", "Get a grip, people.").

Through the same HTTP calls View 3 and View 4 make, on a temporary database: authorize the convention with two
accepted examples (Teach by examples: the examples are fixed BEFORE the baseline is computed), approve and compile
with contextual inference, challenge reddit:post:7p0qjq:1 as View 4 does (feedback empty), and ask P3 for a
refinement with contextual re-evaluation. Recorded answers are replayed; only what is missing is asked live and
recorded (REFERENCE_CONTEXTUAL_RECORD), so tests and the browser get identical answers without a live call.

Run (backend venv, network, OPENAI key): .venv/bin/python -I scripts/record_people_walkthrough.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
FIXTURES = BACKEND / "tests" / "fixtures"
_tmp = tempfile.mkdtemp(prefix="visrevamp-walkthrough-")
os.environ.update({"DATABASE_URL": f"sqlite:///{_tmp}/w.db", "APP_ENV": "test", "PARQUET_DATA_DIR": f"{_tmp}/parquet",
                   "ANNOTATION_ARTIFACT_DIR": f"{_tmp}/runs", "REFERENCE_KG_REPLAY": str(FIXTURES / "kg"),
                   "REFERENCE_CONTEXTUAL_REPLAY": str(FIXTURES / "contextual"), "REFERENCE_CONTEXTUAL_RECORD": "1"})

from fastapi.testclient import TestClient  # noqa: E402

from app.db.models import Base  # noqa: E402
from app.db.session import engine  # noqa: E402
from app.main import app  # noqa: E402

API = "/api/reference-plans"
CASE = "reddit-el-people"
CHALLENGED = "reddit:post:7p0qjq:1"
# The reviewer's accepted examples: two proposals where "people" plainly refers to people in general.
ACCEPTED = ["reddit:comment:dtjksyp:0", "reddit:comment:dvgy2la:4"]
WALKTHROUGH = FIXTURES / "conventions" / "contextual" / "reddit-el-people-walkthrough.json"


def main() -> None:
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    spec = json.loads((FIXTURES / "conventions" / "contextual" / f"{CASE}.json").read_text())
    examples = [{"occurrence_id": oid, "judgment": "applies", "origin": "View 3 list"} for oid in ACCEPTED]
    WALKTHROUGH.write_text(json.dumps({"_note": "The Case B walkthrough: the agent's recorded reading of the sentence, authorized with two accepted examples "
                                                "(scripts/record_people_walkthrough.py; replayed by frontend/e2e/contextual-repair.spec.ts).",
                                       "case_id": CASE, "convention": spec["convention"], "interpretation": spec["interpretation"], "examples": examples,
                                       "challenged": CHALLENGED}, indent=1, ensure_ascii=False) + "\n")
    with TestClient(app) as client:
        made = client.post(f"{API}/cases/{CASE}/convention-drafts/authorize", json={"convention": spec["convention"], "body": spec["interpretation"],
                                                                                   "examples": examples, "reason": "walkthrough"}).json()
        interpretation = made["interpretation"]
        client.post(f"{API}/interpretations/{interpretation['id']}/approve", json={"expected_version": interpretation["version"], "reason": "matches my intent"})
        compiled = client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={"contextual": True}).json()
        status = {a["occurrence_id"]: a["eligibility"]["status"] for a in compiled["assessments"]}
        print("baseline:", compiled["summary"]["eligibility"], "| contextual:", compiled["summary"]["contextual"], "| run:", {k: compiled["contextual"][k] for k in ("calls", "cached", "unanswered")})
        print("challenged occurrence:", status[CHALLENGED], "| accepted:", {oid: status[oid] for oid in ACCEPTED})
        challenge = client.post(f"{API}/interpretations/{interpretation['id']}/challenges", json={
            "kind": "outside_scope", "occurrence_ids": [CHALLENGED], "feedback": "", "compilation_id": compiled["id"]}).json()
        option = client.post(f"{API}/challenges/{challenge['id']}/agent-revision", json={"contextual": True}).json()
        print("P3:", option.get("kind"), "|", option.get("distinction", option.get("detail", ""))[:300])
        if option.get("kind") == "agent_revision":
            print("changes:", option["changes"])
            print("constraints:", option["constraints"])
            print("partition:", {k: v for k, v in option["partition"].items() if k != "unchanged"}, "unchanged", len(option["partition"]["unchanged"]))
            print("contextual:", option["preview"]["contextual"])
            # Authorize as View 3 does: revise (with the challenge), approve, recompile; the result must equal the preview.
            current = client.get(f"{API}/conventions/{made['convention']['id']}/interpretations").json()[0]
            revised = client.patch(f"{API}/interpretations/{interpretation['id']}", json={
                "expected_version": current["version"], "body": option["body"], "reason": "vocative address (walkthrough)", "challenge_ids": [challenge["id"]], "suggestion_id": option["suggestion_id"]}).json()
            client.post(f"{API}/interpretations/{interpretation['id']}/approve", json={"expected_version": revised["version"], "reason": "authorized"})
            after = client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={"contextual": True}).json()
            moved = {a["occurrence_id"] for a in after["assessments"] if a["eligibility"]["status"] != status[a["occurrence_id"]]}
            print("authorized recompile:", after["summary"]["eligibility"], "| re_inference:", after["contextual"]["re_inference"],
                  "| calls:", after["contextual"]["calls"], "| changed vs baseline:", sorted(moved), "| preview affected:", option["affected"])


if __name__ == "__main__":
    main()
