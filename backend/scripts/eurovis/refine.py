"""EuroVis evaluation, 6.2: counterexample-guided refinement on predeclared scenarios (evaluation/eurovis/scenarios_6_2.json).

Through the same HTTP calls Views 3 and 4 make, on a temporary database (nothing of the project's data is touched):
  1. authorize the frozen convention with the 6.1 reading and the scenario's accepted examples, approve, compile with
     contextual inference (6.1's recorded answers where the keys match; examples change the keys, so the rest is asked
     live once and recorded: recorded/refinement/<case>.json);
  2. challenge the scenario's occurrence with the researcher's written reason;
  3. record the exact exception and the deterministic suggestions (GET /suggestions) and P3 (POST /agent-revision),
     recorded for replay (recorded/refinement/<case>-refinements.json);
  4. if P3 proposes a refinement: authorize it as View 3 does and recompile; compare with the preview.
Wikidata: 6.1's pinned snapshot first, live only for what it lacks (recorded into recorded/refinement-kg/).
No gold is read.

Run: cd backend && .venv/bin/python -I scripts/eurovis/refine.py [scenario id ...]
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import EVAL, METER, RECORDED, dump, install_metering  # noqa: E402

install_metering()
REFINE_DIR = RECORDED / "refinement"
REFINE_KG = RECORDED / "refinement-kg"
_tmp = tempfile.mkdtemp(prefix="visrevamp-eurovis-p3-")
os.environ.update({"DATABASE_URL": f"sqlite:///{_tmp}/p3.db", "APP_ENV": "test", "PARQUET_DATA_DIR": f"{_tmp}/parquet",
                   "ANNOTATION_ARTIFACT_DIR": f"{_tmp}/runs", "REFERENCE_CONTEXTUAL_REPLAY": str(REFINE_DIR),
                   "REFERENCE_CONTEXTUAL_RECORD": "1"})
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


def pinned_kg(case_id: str) -> ChainKG:
    if case_id not in _KG:
        live = RecordingKG(WikidataKG())
        _KG[case_id] = (ChainKG(ReplayKG.from_file(RECORDED / "kg" / f"{case_id}.json"), live), live)
    return _KG[case_id][0]


api.compile_kg = pinned_kg  # type: ignore[assignment]


def outcome_map(compiled: dict) -> dict[str, tuple[str, str | None]]:
    return {a["occurrence_id"]: (a["eligibility"]["status"], (a.get("proposal") or {}).get("id") if a["eligibility"]["status"] == "eligible" else None)
            for a in compiled["assessments"]}


def run(scenario: dict, client: TestClient) -> dict:
    case_id = scenario["case"]
    reading = json.loads((RECORDED / "readings" / f"{case_id}.json").read_text())
    if not (REFINE_DIR / f"{case_id}.json").is_file() and (RECORDED / "contextual" / f"{case_id}.json").is_file():
        REFINE_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copy(RECORDED / "contextual" / f"{case_id}.json", REFINE_DIR / f"{case_id}.json")
    METER.case = scenario["id"]
    examples = [{"occurrence_id": oid, "judgment": "applies", "origin": "evaluation: accepted example"} for oid in scenario["accepted"]]
    out: dict = {"scenario": scenario, "timing_seconds": {}}
    made = client.post(f"{API}/cases/{case_id}/convention-drafts/authorize", json={
        "convention": reading["convention"], "body": reading["interpretation"], "examples": examples, "reason": "evaluation 6.2"}).json()
    interpretation = made["interpretation"]
    client.post(f"{API}/interpretations/{interpretation['id']}/approve", json={"expected_version": interpretation["version"], "reason": "evaluation 6.2"})
    t = time.perf_counter()
    compiled = client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={"contextual": True}).json()
    out["timing_seconds"]["baseline_compile"] = round(time.perf_counter() - t, 3)
    base = outcome_map(compiled)
    out["baseline"] = {"eligibility": compiled["summary"]["eligibility"], "contextual": {k: compiled["contextual"].get(k) for k in ("status", "calls", "cached", "unanswered", "assessed")},
                       "challenged": base.get(scenario["challenged"]), "accepted": {oid: base.get(oid) for oid in scenario["accepted"]}}
    print(f"== {scenario['id']} ({case_id}) baseline {out['baseline']['eligibility']} challenged {out['baseline']['challenged']} accepted {out['baseline']['accepted']}", flush=True)
    if out["baseline"]["challenged"] is None or out["baseline"]["challenged"][0] != scenario["expected_baseline"]:
        out["void"] = f"the challenged occurrence's baseline outcome is {out['baseline']['challenged']}, not {scenario['expected_baseline']} as in 6.1 (examples changed the P2 keys; model variance)"
    challenge = client.post(f"{API}/interpretations/{interpretation['id']}/challenges", json={
        "kind": scenario["kind"], "occurrence_ids": [scenario["challenged"]], "feedback": scenario["reason"], "compilation_id": compiled["id"]}).json()
    suggestions = client.get(f"{API}/challenges/{challenge['id']}/suggestions").json()
    out["deterministic_options"] = [{k: o.get(k) for k in ("kind", "description", "basis", "affected", "extra")} for o in suggestions.get("options", [])]
    t = time.perf_counter()
    response = client.post(f"{API}/challenges/{challenge['id']}/agent-revision", json={"contextual": True})
    out["timing_seconds"]["P3_with_what_if"] = round(time.perf_counter() - t, 3)
    option = response.json()
    if response.status_code != 200:
        out["p3"] = {"http": response.status_code, "detail": option.get("detail")}
        print("  P3 failed:", out["p3"], flush=True)
        return out
    out["p3"] = {k: option.get(k) for k in ("kind", "description", "why_included", "distinction", "rationale", "changes", "constraints", "partition", "affected", "extra", "unsupported_body")}
    if option.get("preview"):
        out["p3"]["preview_contextual"] = option["preview"].get("contextual")
        out["p3"]["preview_summary"] = {k: option["preview"].get("summary", {}).get(k) for k in ("eligibility",)}
        out["p3"]["preview_complete"] = option["preview"].get("complete")
        out["p3"]["preview_reason"] = option["preview"].get("reason")
        out["p3"]["preview_diffs"] = [{"occurrence_id": d["occurrence_id"], "changes": d["changes"],
                                       "before": (d["before"]["eligibility"], (d["before"].get("proposal") or {}).get("id")),
                                       "after": (d["after"]["eligibility"], (d["after"].get("proposal") or {}).get("id"))}
                                      for d in option["preview"].get("diffs", [])]
    print("  P3:", option.get("kind"), "|", (option.get("distinction") or option.get("description") or "")[:200], flush=True)
    if option.get("kind") == "agent_revision":
        part = option.get("partition") or {}
        print("  partition:", {k: len(v) for k, v in part.items()}, "| extra:", option.get("extra"), "| check:", (option.get("constraints") or {}).get("supported"), flush=True)
        current = client.get(f"{API}/conventions/{made['convention']['id']}/interpretations").json()[0]
        revised = client.patch(f"{API}/interpretations/{interpretation['id']}", json={
            "expected_version": current["version"], "body": option["body"], "reason": "evaluation 6.2: authorize P3's refinement",
            "challenge_ids": [challenge["id"]], "suggestion_id": option["suggestion_id"]}).json()
        client.post(f"{API}/interpretations/{interpretation['id']}/approve", json={"expected_version": revised["version"], "reason": "evaluation 6.2"})
        t = time.perf_counter()
        after = client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={"contextual": True}).json()
        out["timing_seconds"]["authorized_recompile"] = round(time.perf_counter() - t, 3)
        final = outcome_map(after)
        moved = sorted(oid for oid in final if final[oid] != base.get(oid))
        predicted = dict(base)
        for d in option["preview"].get("diffs", []):
            e = d["after"]["eligibility"]
            predicted[d["occurrence_id"]] = (e, (d["after"].get("proposal") or {}).get("id") if e == "eligible" else None)
        mismatch = sorted(oid for oid in final if final[oid] != predicted.get(oid))
        out["authorized"] = {"eligibility": after["summary"]["eligibility"], "contextual": {k: after["contextual"].get(k) for k in ("status", "calls", "cached", "re_inference", "checked", "kept")},
                             "changed_vs_baseline": moved, "preview_affected": sorted(option.get("affected") or []),
                             "outcome_mismatches_vs_preview": mismatch, "equals_preview": not mismatch,
                             "challenged_after": final.get(scenario["challenged"]), "accepted_after": {oid: final.get(oid) for oid in scenario["accepted"]},
                             "per_occurrence": {oid: {"before": base.get(oid), "after": final[oid]} for oid in moved}}
        print("  authorized:", after["summary"]["eligibility"], "| changed:", moved, "| equals preview:", out["authorized"]["equals_preview"], flush=True)
    return out


def main() -> None:
    scenarios = json.loads((EVAL / "scenarios_6_2.json").read_text())["scenarios"]
    only = set(sys.argv[1:])
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    results_path = EVAL / "raw" / "refinement_6_2.json"
    results = json.loads(results_path.read_text()) if results_path.is_file() else {}
    with TestClient(app) as client:
        for scenario in scenarios:
            if only and scenario["id"] not in only:
                continue
            contextual._CACHE.clear()
            try:
                results[scenario["id"]] = run(scenario, client)
            except Exception as exc:
                import traceback

                results[scenario["id"]] = {"scenario": scenario, "error": f"{type(exc).__name__}: {exc}", "trace": traceback.format_exc()[-1500:]}
                print("  ERROR:", results[scenario["id"]]["error"], flush=True)
            results[scenario["id"]]["tokens"] = METER.totals(scenario["id"])
            dump(results_path, results)
    for case_id, (_, live) in _KG.items():
        dump(REFINE_KG / f"{case_id}.json", live.snapshot())
    dump(RECORDED / "usage" / "refine-calls.json", METER.calls)
    assert "app.evaluation.reference_gold" not in sys.modules


if __name__ == "__main__":
    main()
