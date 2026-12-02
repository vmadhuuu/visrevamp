"""Study-session reset (decision 316): refused unless enabled, and it removes one case's governance history only."""

import json
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.core.config import get_settings
from app.db.models import ReferenceConvention, ReferenceConventionVersion
from app.db.session import SessionLocal

API = "/api/reference-plans"
PEOPLE = json.loads((Path(__file__).parent / "fixtures/conventions/contextual/reddit-el-people-walkthrough.json").read_text())


@pytest.fixture()
def study(monkeypatch):
    def enable(on: bool) -> None:
        monkeypatch.setenv("STUDY_RESET_ENABLED", "1" if on else "0")
        get_settings.cache_clear()

    yield enable
    get_settings.cache_clear()


def _convention(client, case_id: str) -> dict:
    created = client.post(f"{API}/cases/{case_id}/conventions", json=PEOPLE["convention"])
    assert created.status_code == 201, created.text
    item = created.json()
    assert client.post(f"{API}/conventions/{item['id']}/authorize", json={"expected_version": 1, "reason": "study"}).status_code == 200
    return item


def _counts(case_id: str) -> tuple[int, int]:
    with SessionLocal() as db:
        ids = list(db.scalars(select(ReferenceConvention.id).where(ReferenceConvention.case_id == case_id)))
        versions = db.scalar(select(func.count()).select_from(ReferenceConventionVersion).where(ReferenceConventionVersion.convention_id.in_(ids))) if ids else 0
        return len(ids), versions


def test_study_reset_is_refused_unless_the_server_enables_it(client, study):
    study(False)
    _convention(client, "reddit-el-people")
    assert client.post(f"{API}/cases/reddit-el-people/study-reset").status_code == 403
    assert _counts("reddit-el-people") == (1, 2)  # nothing removed; undo history intact


def test_study_reset_removes_one_case_and_its_history_only(client, study):
    study(True)
    _convention(client, "reddit-el-people")
    _convention(client, "reddit-el-money")
    response = client.post(f"{API}/cases/reddit-el-people/study-reset")
    assert response.status_code == 200, response.text
    assert response.json()["removed"]["reference_conventions"] == 1
    assert response.json()["removed"]["reference_convention_versions"] == 2
    assert _counts("reddit-el-people") == (0, 0)
    assert client.get(f"{API}/cases/reddit-el-people/conventions").json() == []
    assert _counts("reddit-el-money") == (1, 2)  # another case keeps everything
    assert client.post(f"{API}/cases/no-such-case/study-reset").status_code == 404


def test_study_reset_can_start_from_the_prepared_convention(client, study):
    study(True)
    _convention(client, "reddit-el-people")  # a participant's own convention (Task 1)
    response = client.post(f"{API}/cases/reddit-el-people/study-reset?prepare=true")
    assert response.status_code == 200, response.text
    made = response.json()["prepared"]
    conventions = client.get(f"{API}/cases/reddit-el-people/conventions").json()
    assert [c["id"] for c in conventions] == [made["convention_id"]]  # the participant's convention is gone
    assert conventions[0]["status"] == "authorized" and conventions[0]["statement"] == PEOPLE["convention"]["statement"]
    assert _counts("reddit-el-people") == (1, 2)  # draft + authorization, nothing older
    assert client.post(f"{API}/cases/reddit-el-money/study-reset?prepare=true").status_code == 404  # no prepared convention
    assert _counts("reddit-el-money") == (0, 0)
