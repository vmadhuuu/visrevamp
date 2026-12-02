"""Revision 1, through the HTTP calls Views 3 and 4 make, on a temporary database (the project's data is untouched).

Per R case (revised code, its frozen reading, its recorded P2 answers and Wikidata snapshot):
  1. authorize the convention with R's reading, approve, compile with contextual inference (replayed; a key the
     recordings lack is asked live once and recorded under recorded/R/api/); the compile must equal the offline replay;
  2. for the failure-set items that are GENUINE semantic boundaries (sets/failure_types.json: F12, F13) in this case,
     when R's outcome still contradicts the reviewer's expectation: challenge it as View 4 does (concern + expectation),
     read the diagnosis, and, only where it routes to P3, ask P3 (recorded) and, for a refinement, authorize it as View 3
     does and recompile: the recompile must equal the preview;
  3. authorization consistency: save the compiled proposal's drafts as decisions (as View 3's authorization does) and
     read the plan: every occurrence's outcome must equal the previewed plan (set_entity and set_nil alike).
No gold is read.

    cd backend && .venv/bin/python -I scripts/eurovis/revision1/refine_r1.py [case ...]
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from common import METER, STAGE_OF_SCHEMA, dump, install_metering  # noqa: E402

STAGE_OF_SCHEMA["FidelityBatch"] = "fidelity"
install_metering()
REVISION = HERE.parents[2].parent / "evaluation" / "eurovis" / "revision1"
R = REVISION / "recorded" / "R"
API_DIR = R / "api"
_tmp = tempfile.mkdtemp(prefix="visrevamp-r1-api-")
os.environ.update({"DATABASE_URL": f"sqlite:///{_tmp}/r1.db", "APP_ENV": "test", "PARQUET_DATA_DIR": f"{_tmp}/parquet",
                   "ANNOTATION_ARTIFACT_DIR": f"{_tmp}/runs", "REFERENCE_CONTEXTUAL_REPLAY": str(API_DIR), "REFERENCE_CONTEXTUAL_RECORD": "1"})
os.environ.pop("REFERENCE_KG_REPLAY", None)

from fastapi.testclient import TestClient  # noqa: E402

from app.api import reference_planner as api  # noqa: E402
from app.db.models import Base  # noqa: E402
from app.db.session import engine  # noqa: E402
from app.main import app  # noqa: E402
from app.reference_planner import contextual  # noqa: E402
from app.reference_planner.kg import ChainKG, RecordingKG, ReplayKG, WikidataKG  # noqa: E402

API = "/api/reference-plans"
_KG: dict[str, tuple[ChainKG, RecordingKG]] = {}
FAILURES = json.loads((REVISION / "sets" / "failure_types.json").read_text())["items"]


def pinned_kg(case_id: str) -> ChainKG:
    if case_id not in _KG:
        live = RecordingKG(WikidataKG())
        _KG[case_id] = (ChainKG(ReplayKG.from_file(R / "kg" / f"{case_id}.json"), live), live)
    return _KG[case_id][0]


api.compile_kg = pinned_kg  # type: ignore[assignment]


def outcomes(compiled: dict) -> dict[str, tuple]:
    return {a["occurrence_id"]: (a["eligibility"]["status"], a.get("action"), (a.get("proposal") or {}).get("kind") if a["eligibility"]["status"] == "eligible" else None,
                                 (a.get("proposal") or {}).get("id") if a["eligibility"]["status"] == "eligible" else None) for a in compiled["assessments"]}


def label_key(label: dict | None) -> str | None:
    if not label:
        return None
    return f"entity:{label['id']}" if label["kind"] == "entity" else f"{label['kind']}:"


def plan_map(plan: dict) -> dict[str, tuple]:
    return {o["occurrence_id"]: (o["status"], label_key(o.get("proposed"))) for o in plan["outcomes"]}


def run_case(case_id: str, client: TestClient) -> dict:
    reading = json.loads((R / "readings" / f"{case_id}.json").read_text())
    if not (API_DIR / f"{case_id}.json").is_file():
        API_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copy(R / "contextual" / f"{case_id}.json", API_DIR / f"{case_id}.json")
    replayed = {r["occurrence_id"]: r for r in map(json.loads, (REVISION / "raw" / "predictions_R.jsonl").read_text().splitlines()) if r["case"] == case_id}
    METER.case = case_id
    out: dict = {"case": case_id, "timing_seconds": {}}
    made = client.post(f"{API}/cases/{case_id}/convention-drafts/authorize", json={
        "convention": reading["convention"], "body": reading["interpretation"], "examples": [], "reason": "evaluation revision 1"}).json()
    interpretation = made["interpretation"]
    client.post(f"{API}/interpretations/{interpretation['id']}/approve", json={"expected_version": interpretation["version"], "reason": "evaluation revision 1"})
    t = time.perf_counter()
    compiled = client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={"contextual": True}).json()
    out["timing_seconds"]["compile"] = round(time.perf_counter() - t, 3)
    base = outcomes(compiled)
    mismatch = sorted(oid for oid, row in replayed.items() if (base[oid][0], base[oid][1]) != (row["eligibility"], row["action"]))
    out["api_compile_equals_replay"] = {"equal": not mismatch, "mismatches": mismatch, "calls": compiled["contextual"].get("calls")}
    out["actions"] = {k: sum(1 for v in base.values() if v[1] == k) for k in ("keep", "set_entity", "set_nil", "withhold")}
    # 2. genuine semantic boundaries in this case
    out["boundaries"] = []
    for item in [f for f in FAILURES if f["case"] == case_id and f["semantic_boundary"]]:
        oid, expected = item["occurrence_id"], item["expected"]
        a = next(x for x in compiled["assessments"] if x["occurrence_id"] == oid)
        final = label_key(a["proposal"]) if a["eligibility"]["status"] == "eligible" else label_key(a["current"])
        record: dict = {"item": item["id"], "occurrence_id": oid, "expected": label_key(expected), "R_outcome": {"action": a.get("action"), "final": final,
                        "contextual": {k: (a.get("contextual") or {}).get(k) for k in ("status", "selection", "selected", "meaning")}}}
        if final == label_key(expected):
            record["resolved_without_challenge"] = True
            out["boundaries"].append(record)
            continue
        challenge = client.post(f"{API}/interpretations/{interpretation['id']}/challenges", json={
            "kind": item["concern"], "occurrence_ids": [oid], "feedback": item["rationale"], "compilation_id": compiled["id"], "expected": expected}).json()
        suggested = client.get(f"{API}/challenges/{challenge['id']}/suggestions").json()
        record["diagnosis"] = suggested.get("diagnosis")
        if (suggested.get("diagnosis") or {}).get("p3_warranted"):
            t = time.perf_counter()
            response = client.post(f"{API}/challenges/{challenge['id']}/agent-revision", json={"contextual": True})
            record["p3_seconds"] = round(time.perf_counter() - t, 3)
            option = response.json()
            record["p3"] = {"http": response.status_code, **{k: option.get(k) for k in ("kind", "description", "distinction", "why_included", "changes", "constraints", "partition", "affected", "extra", "detail")}}
            if option.get("kind") == "agent_revision" and option.get("preview", {}).get("complete"):
                current = client.get(f"{API}/conventions/{made['convention']['id']}/interpretations").json()[0]
                revised = client.patch(f"{API}/interpretations/{interpretation['id']}", json={
                    "expected_version": current["version"], "body": option["body"], "reason": "evaluation revision 1: authorize P3's refinement",
                    "challenge_ids": [challenge["id"]], "suggestion_id": option["suggestion_id"]}).json()
                client.post(f"{API}/interpretations/{interpretation['id']}/approve", json={"expected_version": revised["version"], "reason": "evaluation revision 1"})
                after = client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={"contextual": True}).json()
                final_map = outcomes(after)
                predicted = dict(base)
                for d in option["preview"].get("diffs", []):
                    e = d["after"]["eligibility"]
                    predicted[d["occurrence_id"]] = (e, d["after"].get("action"), (d["after"].get("proposal") or {}).get("kind") if e == "eligible" else None,
                                                     (d["after"].get("proposal") or {}).get("id") if e == "eligible" else None)
                differs = sorted(oid2 for oid2 in final_map if (final_map[oid2][0], final_map[oid2][3]) != (predicted.get(oid2, (None,) * 4)[0], predicted.get(oid2, (None,) * 4)[3]))
                record["authorized"] = {"recompile_equals_preview": not differs, "mismatches": differs, "contextual": {k: after["contextual"].get(k) for k in ("re_inference", "calls", "cached", "checked", "kept")},
                                        "challenged_after": final_map.get(oid)}
                compiled, base = after, final_map
        out["boundaries"].append(record)
    # 3. authorization consistency: the proposal's drafts saved as decisions; the authorized plan equals the preview
    preview = plan_map(compiled["plan"])
    for draft in compiled.get("drafts", []):
        response = client.post(f"{API}/cases/{case_id}/decisions", json={**draft, "actor": "evaluation reviewer", "rationale": draft["rationale"]})
        assert response.status_code == 201, response.text
    authorized = plan_map(client.get(f"{API}/cases/{case_id}/plan").json())
    differs = sorted(oid for oid in preview if preview[oid] != authorized.get(oid))
    out["authorization"] = {"drafts": len(compiled.get("drafts", [])), "set_nil_drafts": sum(1 for d in compiled.get("drafts", []) if d["label"]["kind"] == "nil"),
                            "authorized_plan_equals_preview": not differs, "mismatches": differs[:20]}
    print(f"== {case_id}: replay={out['api_compile_equals_replay']['equal']} actions={out['actions']} authorized=preview:{out['authorization']['authorized_plan_equals_preview']}"
          f" boundaries={[(b['item'], b.get('resolved_without_challenge') or (b.get('diagnosis') or {}).get('source'), (b.get('p3') or {}).get('kind')) for b in out['boundaries']]}", flush=True)
    return out


def main() -> None:
    first = json.loads((REVISION.parent / "protocol.json").read_text())["splits"]["held_out_contextual"]["cases"]
    protocol = json.loads((REVISION / "protocol.json").read_text())
    cases = first + protocol["splits"]["held_out_revision1"]["cases"]
    only = set(sys.argv[1:])
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    path = REVISION / "raw" / "api_checks.json"
    results = json.loads(path.read_text()) if path.is_file() else {}
    with TestClient(app) as client:
        for case_id in cases:
            if only and case_id not in only:
                continue
            contextual._CACHE.clear()
            try:
                results[case_id] = run_case(case_id, client)
            except Exception as exc:
                import traceback

                results[case_id] = {"error": f"{type(exc).__name__}: {exc}", "trace": traceback.format_exc()[-1500:]}
                print("  ERROR:", case_id, results[case_id]["error"], flush=True)
            results[case_id]["tokens"] = METER.totals(case_id)
            dump(path, results)
    for case_id, (_, live) in _KG.items():
        if live.entities or live.searches or live.selects:
            dump(R / "api-kg" / f"{case_id}.json", live.snapshot())
    dump(R / "usage" / "api-calls.json", METER.calls)
    assert "app.evaluation.reference_gold" not in sys.modules


if __name__ == "__main__":
    main()
