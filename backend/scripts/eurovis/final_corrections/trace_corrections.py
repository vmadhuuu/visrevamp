"""Final corrections: before/after behavioural traces for the defects Revision 1 exposed, on the CORRECTED code, replaying
Revision 1's recordings only (no model call, no live Wikidata: the provider key is blanked and every recording is read
from a temporary copy, so nothing under evaluation/eurovis/revision1 is written).

  F13 (reddit-el-history, "conversation history"): the same challenge Revision 1's harness raised (wrong entity, expected
      no link). Before: Revision 1's recorded outcome (raw/api_checks.json). After: the corrected diagnosis and options;
      Revision 1's RECORDED P3 refinement re-previewed with the challenge (does it produce the expected NIL?); the one-off
      NIL correction previewed, then authorized; authorized plan = preview.
  CS-C / F12 (reddit-el-game): a wrong-entity challenge with no expectation, diagnosed as insufficient evidence. Before:
      revision1/case-studies/observed.json (only "Set the right entity" offered). After: the corrected options.
  Planner actions: the corrected compile of every Revision 1 case against Revision 1's recorded R outcomes (eligibility
      must be identical; only the action name of "not governed here" changes, keep -> outside_scope).
No gold is read.

    cd backend && .venv/bin/python -I scripts/eurovis/final_corrections/trace_corrections.py
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2].parent
REVISION = ROOT / "evaluation" / "eurovis" / "revision1"
OUT = ROOT / "evaluation" / "eurovis" / "final-corrections"
_tmp = Path(tempfile.mkdtemp(prefix="visrevamp-final-"))
shutil.copytree(REVISION / "recorded" / "R" / "api", _tmp / "api")
os.environ.update({"DATABASE_URL": f"sqlite:///{_tmp}/fc.db", "APP_ENV": "test", "PARQUET_DATA_DIR": f"{_tmp}/parquet", "ANNOTATION_ARTIFACT_DIR": f"{_tmp}/runs",
                   "REFERENCE_CONTEXTUAL_REPLAY": str(_tmp / "api"), "OPENAI_API_KEY": "", "OPEN_API_KEY": ""})
for key in ("REFERENCE_CONTEXTUAL_RECORD", "REFERENCE_KG_REPLAY"):
    os.environ.pop(key, None)
sys.path.insert(0, str(HERE.parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app.api import reference_planner as api  # noqa: E402
from app.db.models import Base  # noqa: E402
from app.db.session import engine  # noqa: E402
from app.main import app  # noqa: E402
from app.reference_planner import contextual  # noqa: E402
from app.reference_planner.kg import ChainKG, ReplayKG  # noqa: E402
from app.reference_planner.refinement import effective_label  # noqa: E402

API = "/api/reference-plans"


def pinned_kg(case_id: str):
    kg = ReplayKG.from_file(REVISION / "recorded" / "R" / "kg" / f"{case_id}.json")
    extra = REVISION / "recorded" / "R" / "api-kg" / f"{case_id}.json"
    return ChainKG(kg, ReplayKG.from_file(extra)) if extra.is_file() else kg


api.compile_kg = pinned_kg  # type: ignore[assignment]
R_ROWS = [json.loads(line) for line in (REVISION / "raw" / "predictions_R.jsonl").read_text().splitlines()]


def compiled_case(client: TestClient, case_id: str) -> tuple[dict, dict]:
    reading = json.loads((REVISION / "recorded" / "R" / "readings" / f"{case_id}.json").read_text())
    made = client.post(f"{API}/cases/{case_id}/convention-drafts/authorize", json={
        "convention": reading["convention"], "body": reading["interpretation"], "examples": [], "reason": "final corrections trace"}).json()
    interpretation = made["interpretation"]
    client.post(f"{API}/interpretations/{interpretation['id']}/approve", json={"expected_version": interpretation["version"], "reason": "final corrections trace"})
    return interpretation, client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={"contextual": True}).json()


def plan_of(outcomes: list[dict]) -> dict[str, dict]:
    return {o["occurrence_id"]: effective_label(o) for o in outcomes}


def actions_against_revision1(client: TestClient, case_id: str) -> dict:
    """One case: eligibility identical to Revision 1's recorded R; the action differs only where keep -> outside_scope."""
    contextual._CACHE.clear()
    _, compiled = compiled_case(client, case_id)
    mine = {a["occurrence_id"]: a for a in compiled["assessments"]}
    rows = [r for r in R_ROWS if r["case"] == case_id]
    eligibility = [r["occurrence_id"] for r in rows if mine[r["occurrence_id"]]["eligibility"]["status"] != r["eligibility"]]
    changed = [r for r in rows if r["action"] != mine[r["occurrence_id"]]["action"]]
    renamed = Counter((r["action"], mine[r["occurrence_id"]]["action"]) for r in changed)
    return {case_id: {"occurrences": len(rows), "eligibility_differs": eligibility, "action_changes": {f"{a}->{b}": n for (a, b), n in renamed.items()},
                      "only_keep_to_outside_scope_on_not_applicable": all(a == "keep" and b == "outside_scope" for a, b in renamed)
                      and all(mine[r["occurrence_id"]]["eligibility"]["status"] == "not_applicable" for r in changed)}}


def f13(client: TestClient) -> dict:
    failures = {f["id"]: f for f in json.loads((REVISION / "sets" / "failure_types.json").read_text())["items"]}
    item = failures["F13"]
    before = next(b for b in json.loads((REVISION / "raw" / "api_checks.json").read_text())["reddit-el-history"]["boundaries"] if b["item"] == "F13")
    contextual._CACHE.clear()
    interpretation, compiled = compiled_case(client, "reddit-el-history")
    oid = item["occurrence_id"]
    challenge = client.post(f"{API}/interpretations/{interpretation['id']}/challenges", json={
        "kind": item["concern"], "occurrence_ids": [oid], "feedback": item["rationale"], "compilation_id": compiled["id"], "expected": item["expected"]}).json()
    suggested = client.get(f"{API}/challenges/{challenge['id']}/suggestions").json()
    after: dict = {"challenge": {k: challenge.get(k) for k in ("kind", "expected", "expected_action", "feedback")},
                   "diagnosis": {k: suggested["diagnosis"].get(k) for k in ("source", "route", "p3_warranted", "actions")},
                   "options": [{"kind": o["kind"], "routed": o.get("routed"), **({"note": o["note"]} if o.get("note") else {})} for o in suggested["options"]]}
    # Revision 1's RECORDED P3 refinement for this very challenge, previewed again with the challenge (no model call).
    recorded = json.loads((REVISION / "recorded" / "R" / "api" / "reddit-el-history-refinements.json").read_text())
    proposal = next(iter(recorded.values()))["proposal"]
    preview = client.post(f"{API}/interpretations/{interpretation['id']}/what-if", json={
        "body": proposal["body"], "decisions": [], "compilation_id": compiled["id"], "contextual": True, "challenge_id": challenge["id"]}).json()
    after["recorded_p3_refinement"] = {"distinction": proposal["distinction"], "preview_complete": preview.get("complete"), "reason": preview.get("reason"),
                                       "challenged_after": next((d["after"] for d in preview.get("diffs", []) if d["occurrence_id"] == oid), None),
                                       "expectation": preview.get("expectation")}
    exception = next(o for o in suggested["options"] if o["kind"] == "exception")
    after["exact_exception"] = {"expectation": client.post(f"{API}/interpretations/{interpretation['id']}/what-if", json={
        "body": exception["body"], "decisions": [], "compilation_id": compiled["id"], "challenge_id": challenge["id"]}).json().get("expectation")}
    nil = next(o for o in suggested["options"] if o["kind"] == "nil_correction")
    nil_preview = client.post(f"{API}/interpretations/{interpretation['id']}/what-if", json={
        "decisions": nil["decisions"], "compilation_id": compiled["id"], "challenge_id": challenge["id"]}).json()
    decisions_before = len(client.get(f"{API}/cases/reddit-el-history/decisions").json())
    for draft in [*compiled["drafts"], *nil["decisions"]]:  # authorization, as View 3 saves it
        assert client.post(f"{API}/cases/reddit-el-history/decisions", json={**draft, "actor": "final-corrections trace"}).status_code == 201
    authorized = plan_of(client.get(f"{API}/cases/reddit-el-history/plan").json()["outcomes"])
    previewed = plan_of(nil_preview["candidate_plan"]["outcomes"])
    after["nil_correction"] = {"expectation": nil_preview.get("expectation"), "decisions_saved_by_preview": decisions_before,
                               "authorized_effective": authorized[oid], "authorized_plan_equals_preview": authorized == previewed,
                               "mismatches": sorted(k for k in previewed if previewed[k] != authorized.get(k))}
    return {"item": "F13", "occurrence_id": oid, "before_revision1": before, "after": after}


def cs_c(client: TestClient) -> dict:
    observed = json.loads((REVISION / "case-studies" / "observed.json").read_text())["CS-C"]
    item = next(f for f in json.loads((REVISION / "sets" / "failure_types.json").read_text())["items"] if f["id"] == "F12")
    contextual._CACHE.clear()
    interpretation, compiled = compiled_case(client, "reddit-el-game")
    challenge = client.post(f"{API}/interpretations/{interpretation['id']}/challenges", json={
        "kind": item["concern"], "occurrence_ids": [item["occurrence_id"]], "feedback": item["rationale"], "compilation_id": compiled["id"]}).json()
    suggested = client.get(f"{API}/challenges/{challenge['id']}/suggestions").json()
    return {"item": "F12 / CS-C", "before_revision1": {"diagnosis": observed["challenge"]["diagnosis"], "options_shown_in_view4": observed["challenge"]["options"]},
            "after": {"diagnosis": {k: suggested["diagnosis"].get(k) for k in ("source", "route", "p3_warranted", "actions")},
                      "options": [{"kind": o["kind"], "routed": o.get("routed")} for o in suggested["options"]]}}


def fresh() -> None:
    """Each trace starts from an empty database (no convention or decision of another trace governs its case)."""
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


def main() -> None:
    traces = {}
    with TestClient(app) as client:
        fresh()
        traces["F13_nil_vs_scope_exclusion"] = f13(client)
        fresh()
        traces["CS-C_withhold_routing"] = cs_c(client)
        actions = {}
        for case_id in sorted({r["case"] for r in R_ROWS}):
            fresh()
            actions.update(actions_against_revision1(client, case_id))
        traces["planner_actions_vs_revision1"] = actions
    assert "app.evaluation.reference_gold" not in sys.modules
    (OUT / "traces").mkdir(parents=True, exist_ok=True)
    (OUT / "traces" / "behaviour_traces.json").write_text(json.dumps(traces, indent=1, ensure_ascii=False) + "\n")
    f, c, a = traces["F13_nil_vs_scope_exclusion"]["after"], traces["CS-C_withhold_routing"]["after"], traces["planner_actions_vs_revision1"]
    print(json.dumps({"F13": {"diagnosis": f["diagnosis"], "recorded_p3": (f["recorded_p3_refinement"]["expectation"] or {}).get("status"),
                              "p3_preview_complete": f["recorded_p3_refinement"]["preview_complete"], "p3_reason": f["recorded_p3_refinement"]["reason"],
                              "exception": (f["exact_exception"]["expectation"] or {}).get("status"), "nil": (f["nil_correction"]["expectation"] or {}).get("status"),
                              "authorized_equals_preview": f["nil_correction"]["authorized_plan_equals_preview"]},
                      "CS-C": c, "actions": {k: (v["eligibility_differs"], v["action_changes"], v["only_keep_to_outside_scope_on_not_applicable"]) for k, v in a.items()}}, indent=1))


if __name__ == "__main__":
    main()
