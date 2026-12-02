"""Final study 6.3 verification, through the HTTP calls Views 3 and 4 make, on a temporary database (project data untouched).

    cd backend && .venv/bin/python -I scripts/eurovis/final_study/api_checks_fs.py

Per case: authorize and approve the frozen B2 reading, compile with contextual inference REPLAYED from the recordings
(the provider key is blanked: nothing can be asked live), and check
  1. API compile = offline replay (eligibility and action of every occurrence);
  2. the outcome partition sums to the population;
  3. previews write nothing (a what-if leaves the decision/interpretation tables and the case records unchanged);
  4. authorized plan = preview: the compile's drafts saved as decisions (as View 3's authorization does), the plan read
     back must equal the previewed plan for every occurrence (set_entity and set_nil alike);
  5. NIL proposals are drafts with an explicit NIL label, distinct from scope exclusions (outside_scope keeps the link).
No gold is read. Writes raw/api_checks.json and summary/verification.json.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[3])]
from fs_common import RAW, RECORDINGS, SUMMARY, cases, read_jsonl  # noqa: E402

_tmp = tempfile.mkdtemp(prefix="visrevamp-final-checks-")
_replay = Path(_tmp) / "replay"
shutil.copytree(RECORDINGS / "contextual", _replay)
os.environ.update({"DATABASE_URL": f"sqlite:///{_tmp}/checks.db", "APP_ENV": "test", "PARQUET_DATA_DIR": f"{_tmp}/parquet", "ANNOTATION_ARTIFACT_DIR": f"{_tmp}/runs",
                   "REFERENCE_CONTEXTUAL_REPLAY": str(_replay), "OPENAI_API_KEY": "", "OPEN_API_KEY": ""})
for key in ("REFERENCE_CONTEXTUAL_RECORD", "REFERENCE_KG_REPLAY"):
    os.environ.pop(key, None)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import func, select  # noqa: E402

from app.api import reference_planner as api  # noqa: E402
from app.db.models import (  # noqa: E402
    AnnotationCaseRecord,
    Base,
    ReferenceDecisionVersion,
    ReferenceInterpretationVersion,
)
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.reference_planner import contextual  # noqa: E402
from app.reference_planner.kg import ReplayKG  # noqa: E402

API = "/api/reference-plans"
api.compile_kg = lambda case_id: ReplayKG.from_file(RECORDINGS / "kg" / f"{case_id}.json")  # type: ignore[assignment]


def writes() -> tuple:
    with SessionLocal() as db:
        return tuple(db.scalar(select(func.count()).select_from(m)) for m in (ReferenceDecisionVersion, ReferenceInterpretationVersion)) + (
            json.dumps([(r.id, r.current_prediction) for r in db.scalars(select(AnnotationCaseRecord).order_by(AnnotationCaseRecord.id))], default=str),)


def label_key(label: dict | None) -> str | None:
    if not label:
        return None
    return f"entity:{label['id']}" if label["kind"] == "entity" else f"{label['kind']}:"


def plan_map(plan: dict) -> dict[str, tuple]:
    return {o["occurrence_id"]: (o["status"], label_key(o.get("proposed"))) for o in plan["outcomes"]}


def run_case(case_id: str, client: TestClient, replayed: dict[str, dict]) -> dict:
    reading = json.loads((RECORDINGS / "readings" / f"{case_id}.json").read_text())
    made = client.post(f"{API}/cases/{case_id}/convention-drafts/authorize", json={
        "convention": reading["convention"], "body": reading["interpretation"], "examples": [], "reason": "final study verification"}).json()
    interpretation = made["interpretation"]
    client.post(f"{API}/interpretations/{interpretation['id']}/approve", json={"expected_version": interpretation["version"], "reason": "final study"})
    compiled = client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={"contextual": True}).json()
    got = {a["occurrence_id"]: (a["eligibility"]["status"], a.get("action")) for a in compiled["assessments"]}
    mismatch = sorted(o for o, r in replayed.items() if got.get(o) != (r["eligibility"], r["action"]))
    partition = Counter(a.get("action") for a in compiled["assessments"])
    before = writes()
    client.post(f"{API}/interpretations/{interpretation['id']}/what-if", json={"body": reading["interpretation"], "decisions": [], "compilation_id": compiled["id"]})
    preview_writes_nothing = writes() == before
    preview = plan_map(compiled["plan"])
    drafts = compiled.get("drafts", [])
    for draft in drafts:
        response = client.post(f"{API}/cases/{case_id}/decisions", json={**draft, "actor": "evaluation reviewer", "rationale": draft["rationale"]})
        assert response.status_code == 201, response.text
    authorized = plan_map(client.get(f"{API}/cases/{case_id}/plan").json())
    differs = sorted(o for o in preview if preview[o] != authorized.get(o))
    nil_drafts = [d for d in drafts if (d.get("label") or {}).get("kind") == "nil"]
    outside = [a for a in compiled["assessments"] if a.get("action") == "outside_scope"]
    return {"occurrences": len(compiled["assessments"]), "api_compile_equals_replay": not mismatch, "mismatches": mismatch[:20],
            "partition": dict(partition), "partition_sums_to_population": sum(partition.values()) == len(replayed),
            "preview_writes_nothing": preview_writes_nothing, "drafts": len(drafts), "nil_drafts": len(nil_drafts),
            "authorized_plan_equals_preview": not differs, "authorization_mismatches": differs[:20],
            "outside_scope_keeps_current_link": all(a.get("proposal") is None or a["eligibility"]["status"] != "eligible" for a in outside),
            "nil_drafts_are_explicit_nil": all(d["kind"] == "explicit_label" for d in nil_drafts)}


def main() -> None:
    b2 = read_jsonl(RAW / "predictions_B2.jsonl")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    results = {}
    with TestClient(app) as client:
        for case_id in cases():
            contextual._CACHE.clear()
            replayed = {r["occurrence_id"]: r for r in b2 if r["case"] == case_id}
            try:
                results[case_id] = run_case(case_id, client, replayed)
            except Exception as exc:
                results[case_id] = {"error": f"{type(exc).__name__}: {str(exc)[:300]}"}
            print(case_id, {k: results[case_id].get(k) for k in ("api_compile_equals_replay", "authorized_plan_equals_preview", "preview_writes_nothing", "error")}, flush=True)
    (RAW / "api_checks.json").write_text(json.dumps(results, indent=1) + "\n")
    ok = [r for r in results.values() if "error" not in r]
    summary = {k: {"k": sum(1 for r in ok if r[k]), "n": len(results)} for k in
               ("api_compile_equals_replay", "partition_sums_to_population", "preview_writes_nothing", "authorized_plan_equals_preview",
                "outside_scope_keeps_current_link", "nil_drafts_are_explicit_nil")}
    summary["drafts"] = sum(r["drafts"] for r in ok)
    summary["nil_drafts"] = sum(r["nil_drafts"] for r in ok)
    summary["errors"] = {c: r["error"] for c, r in results.items() if "error" in r}
    (SUMMARY / "verification.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps(summary, indent=1))
    assert "app.evaluation.reference_gold" not in sys.modules


if __name__ == "__main__":
    main()
