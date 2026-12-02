"""Before/after: does P3's constraint check count a scope exclusion as addressing a challenge whose reviewer expects NO LINK?

One scripted scenario, no model and no network: the England test fixture (backend/tests), occurrence aida:1113:12 (proposed
Q47762, currently linked), challenged as a wrong entity with expected NIL; a scripted P3 answer adds an outside-scope
condition that excludes the occurrence (so its current link stays). Run under the Revision 1 code snapshot
(final-corrections/before_code, loaded as `app.reference_planner` and `app.api.reference_planner`) and under the corrected
code; each run prints its constraint verdict as JSON.

    cd backend && .venv/bin/python -I scripts/eurovis/final_corrections/exclusion_check.py before|after
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[2]
BEFORE = BACKEND.parent / "evaluation" / "eurovis" / "final-corrections" / "before_code" / "backend"
which = sys.argv[1] if len(sys.argv) > 1 else "after"
tmp = tempfile.mkdtemp(prefix="visrevamp-exclusion-")
os.environ.update({"DATABASE_URL": f"sqlite:///{tmp}/x.db", "APP_ENV": "test", "PARQUET_DATA_DIR": f"{tmp}/parquet", "ANNOTATION_ARTIFACT_DIR": f"{tmp}/runs",
                   "OPENAI_API_KEY": "", "OPEN_API_KEY": ""})
for key in ("REFERENCE_CONTEXTUAL_REPLAY", "REFERENCE_CONTEXTUAL_RECORD", "REFERENCE_KG_REPLAY"):
    os.environ.pop(key, None)
sys.path[:0] = [str(BACKEND), str(BACKEND / "tests")]

if which == "before":  # the Revision 1 planner package and API module, in place of the corrected ones
    import app

    spec = importlib.util.spec_from_file_location("app.reference_planner", BEFORE / "reference_planner" / "__init__.py",
                                                  submodule_search_locations=[str(BEFORE / "reference_planner")])
    package = importlib.util.module_from_spec(spec)
    sys.modules["app.reference_planner"] = package
    spec.loader.exec_module(package)  # type: ignore[union-attr]
    app.reference_planner = package  # type: ignore[attr-defined]
    api_spec = importlib.util.spec_from_file_location("app.api.reference_planner", BEFORE / "reference_planner.py")
    api_module = importlib.util.module_from_spec(api_spec)
    sys.modules["app.api.reference_planner"] = api_module
    api_spec.loader.exec_module(api_module)  # type: ignore[union-attr]

from fastapi.testclient import TestClient  # noqa: E402
from test_convention_compilation import _FakeClient  # noqa: E402
from test_refinement import kg, spec  # noqa: E402

from app.api import reference_planner as api  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.db.models import Base  # noqa: E402
from app.db.session import engine  # noqa: E402
from app.main import app as application  # noqa: E402
from app.reference_planner import compiler, refinement  # noqa: E402
from app.reference_planner.interpretation import InterpretationBody, Predicate  # noqa: E402

API = "/api/reference-plans"
OID = "aida:1113:12"


def main() -> None:
    assert refinement.__file__.startswith(str(BEFORE if which == "before" else BACKEND / "app")), refinement.__file__
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    api.compile_kg = lambda case_id: kg("england")  # type: ignore[assignment]
    get_settings().reference_provider_authorized_datasets = "aida-stress-tests"  # the fixture's own authorization (tests do the same)
    revised = InterpretationBody.model_validate(spec("england")["interpretation"])
    revised.outside_scope.append(Predicate(field="before", op="ends_with", values=["in"], clause="A dateline place name stays the country"))
    fake = _FakeClient(refinement.RefinementProposal(outcome="refinement", distinction="a dateline place is not governed", body=revised, rationale="narrow"))
    compiler.available = lambda: (True, "", "test-model")  # type: ignore[assignment]
    refinement.provider_client = lambda: (fake, "test-model")  # type: ignore[assignment]
    with TestClient(application) as client:
        case_id = spec("england")["case_id"]
        client.post(f"{API}/cases/{case_id}/region")
        convention = client.post(f"{API}/cases/{case_id}/conventions", json=spec("england")["convention"]).json()
        client.post(f"{API}/conventions/{convention['id']}/authorize", json={"expected_version": 1, "reason": "ok"})
        interpretation = client.post(f"{API}/conventions/{convention['id']}/interpretations", json=spec("england")["interpretation"]).json()
        client.post(f"{API}/interpretations/{interpretation['id']}/approve", json={"expected_version": 1, "reason": "ok"})
        compiled = client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={}).json()
        challenge = client.post(f"{API}/interpretations/{interpretation['id']}/challenges", json={
            "kind": "wrong_target", "occurrence_ids": [OID], "feedback": "this mention refers to nothing", "compilation_id": compiled["id"], "expected": {"kind": "nil"}}).json()
        option = client.post(f"{API}/challenges/{challenge['id']}/agent-revision", json={}).json()
        after = next((d["after"] for d in option["preview"]["diffs"] if d["occurrence_id"] == OID), None)
        before = next(a for a in compiled["assessments"] if a["occurrence_id"] == OID)
        print(json.dumps({"code": which, "challenged_before": {"eligibility": before["eligibility"]["status"], "proposal": (before.get("proposal") or {}).get("id"),
                                                               "current": before["current"].get("id")},
                          "challenged_after_refinement": {k: (after or {}).get(k) for k in ("eligibility", "applicability", "proposal", "action")} | {"current": ((after or {}).get("current") or {}).get("id")},
                          "constraints": {k: option["constraints"].get(k) for k in ("addresses_counterexample", "supported", "reasons")},
                          "expectation": (option.get("expectation") or {}).get("status")}, indent=1))


if __name__ == "__main__":
    main()
