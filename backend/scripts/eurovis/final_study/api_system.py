"""The S3 condition's view of Convera: the real HTTP API (what Views 3 and 4 call) on a temporary database.

Each simulated seed gets a fresh database. Per case, on first use: the frozen B2 reading is authorized and approved and
compiled with contextual inference REPLAYED from the final study's recordings (a key the recordings lack is asked live
once and recorded under recordings/api/, as are P3 answers, by dependency key). Nothing here reads a reference: the
oracle's answer for the queried occurrence is passed in by the simulation.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

from fs_common import RECORDINGS

API_DIR = RECORDINGS / "api"
_tmp = tempfile.mkdtemp(prefix="visrevamp-final-sim-")
os.environ.update({"DATABASE_URL": f"sqlite:///{_tmp}/sim.db", "APP_ENV": "test", "PARQUET_DATA_DIR": f"{_tmp}/parquet",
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


def _pinned_kg(case_id: str) -> ChainKG:
    if case_id not in _KG:
        live = RecordingKG(WikidataKG())
        _KG[case_id] = (ChainKG(ReplayKG.from_file(RECORDINGS / "kg" / f"{case_id}.json"), live), live)
    return _KG[case_id][0]


def label_key(label: dict | None) -> str | None:
    if not label:
        return None
    return f"entity:{label['id']}" if label["kind"] == "entity" else f"{label['kind']}:"


def resulting(assessment: dict) -> str | None:
    """The annotation an occurrence carries when the plan is applied (protocol conditions_6_1)."""
    if assessment.get("action") == "set_entity":
        return label_key(assessment.get("proposal"))
    if assessment.get("action") == "set_nil":
        return "nil:"
    return label_key(assessment.get("current"))


def expected_of(reference: str) -> dict[str, Any]:
    if reference.startswith("entity:"):
        return {"expected_action": "set_entity", "expected": {"kind": "entity", "id": reference.removeprefix("entity:")}}
    if reference.startswith("nil"):
        return {"expected_action": "set_nil"}
    return {"expected_action": "withhold"}


class ApiSystem:
    def __init__(self, client: TestClient) -> None:
        self.client = client
        self.cases: dict[str, dict[str, Any]] = {}

    @classmethod
    def factory(cls):  # noqa: ANN206
        api.compile_kg = _pinned_kg  # type: ignore[assignment]
        state: dict[str, Any] = {}

        def make() -> ApiSystem:
            if "client" not in state:
                state["client"] = TestClient(app).__enter__()
            Base.metadata.drop_all(engine)
            Base.metadata.create_all(engine)
            contextual._CACHE.clear()
            return cls(state["client"])

        return make

    def _case(self, case_id: str) -> dict[str, Any]:
        if case_id in self.cases:
            return self.cases[case_id]
        reading = json.loads((RECORDINGS / "readings" / f"{case_id}.json").read_text())
        if not (API_DIR / f"{case_id}.json").is_file():
            API_DIR.mkdir(parents=True, exist_ok=True)
            shutil.copy(RECORDINGS / "contextual" / f"{case_id}.json", API_DIR / f"{case_id}.json")
        made = self.client.post(f"{API}/cases/{case_id}/convention-drafts/authorize", json={
            "convention": reading["convention"], "body": reading["interpretation"], "examples": [], "reason": "final study: oracle simulation"}).json()
        interpretation = made["interpretation"]
        self.client.post(f"{API}/interpretations/{interpretation['id']}/approve", json={"expected_version": interpretation["version"], "reason": "final study"})
        compiled = self.client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={"contextual": True}).json()
        self.cases[case_id] = {"convention": made["convention"]["id"], "interpretation": interpretation["id"], "compiled": compiled, "decisions": {}}
        return self.cases[case_id]

    def challenge(self, case_id: str, oid: str, answer: Any, with_reason: bool) -> dict[str, Any]:
        c = self._case(case_id)
        response = self.client.post(f"{API}/interpretations/{c['interpretation']}/challenges", json={
            "kind": "wrong_target", "occurrence_ids": [oid], "feedback": answer.reason if with_reason else "", "compilation_id": c["compiled"]["id"],
            **expected_of(answer.reference)})
        if response.status_code != 201:
            return {"error": f"challenge {response.status_code}: {response.text[:300]}"}
        challenge = response.json()
        diagnosis = self.client.get(f"{API}/challenges/{challenge['id']}/suggestions").json().get("diagnosis") or {}
        out: dict[str, Any] = {"challenge_id": challenge["id"], "source": diagnosis.get("source"), "route": diagnosis.get("route"),
                               "routed_actions": diagnosis.get("actions"), "p3_called": False}
        if (diagnosis.get("actions") or [None])[0] != "agent_revision":
            return out
        reply = self.client.post(f"{API}/challenges/{challenge['id']}/agent-revision", json={"contextual": True})
        out.update({"p3_called": True, "p3_http": reply.status_code})
        if reply.status_code != 200:
            out["error"] = reply.text[:300]
            return out
        option = reply.json()
        out.update({"p3_kind": option.get("kind"), "expectation": option.get("expectation"), "extra": option.get("extra"),
                    "distinction": option.get("distinction"), "description": option.get("description")})
        if option.get("kind") == "agent_revision":
            out["after_labels"] = {d["occurrence_id"]: (c["decisions"].get(d["occurrence_id"]) or resulting(d["after"])) for d in option["preview"].get("diffs", [])}
            out["_option"] = option
        return out

    def authorize(self, case_id: str, attempt: dict[str, Any]) -> dict[str, str | None]:
        c = self._case(case_id)
        option = attempt["_option"]
        current = self.client.get(f"{API}/conventions/{c['convention']}/interpretations").json()[0]
        revised = self.client.patch(f"{API}/interpretations/{c['interpretation']}", json={
            "expected_version": current["version"], "body": option["body"], "reason": "final study: oracle authorization policy passed",
            "challenge_ids": [attempt["challenge_id"]], "suggestion_id": option["suggestion_id"]}).json()
        self.client.post(f"{API}/interpretations/{c['interpretation']}/approve", json={"expected_version": revised["version"], "reason": "final study"})
        c["compiled"] = self.client.post(f"{API}/interpretations/{c['interpretation']}/compile", json={"contextual": True}).json()
        return {a["occurrence_id"]: c["decisions"].get(a["occurrence_id"]) or resulting(a) for a in c["compiled"]["assessments"]}

    def correct(self, case_id: str, oid: str, answer: Any) -> None:
        """The one-occurrence correction (target / NIL correction, an exact decision): a reviewer decision on exactly that occurrence."""
        if not answer.decidable:
            return  # withhold writes nothing: the current annotation stays
        c = self._case(case_id)
        label = {"kind": "entity", "id": answer.reference.removeprefix("entity:")} if answer.reference.startswith("entity:") else {"kind": "nil"}
        response = self.client.post(f"{API}/cases/{case_id}/decisions", json={
            "kind": "explicit_label", "label": label, "scope": {"kind": "annotation", "occurrence_ids": [oid]},
            "rationale": "final study: oracle answer for the queried occurrence", "actor": "oracle (simulation)"})
        assert response.status_code == 201, response.text
        c["decisions"][oid] = label_key(label)


def flush_kg(path: Path) -> None:
    for case_id, (_, live) in _KG.items():
        if live.entities or live.searches or live.selects:
            (path / f"{case_id}.json").parent.mkdir(parents=True, exist_ok=True)
            (path / f"{case_id}.json").write_text(json.dumps(live.snapshot(), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
