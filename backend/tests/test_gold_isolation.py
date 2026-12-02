"""Evaluation gold never reaches a reviewer-visible API or a planner input."""

import json
import re
from pathlib import Path

import pytest

from app.evaluation.reference_gold import gold_case_ids, load_gold
from app.reference_planner.cases import case_ids, dataset_manifest, load_case

APP = Path(__file__).parents[1] / "app"


def gold_markers(case_id: str) -> list[str]:
    """JSON fragments that would only appear if a withheld source or panel leaked."""
    gold = load_gold(case_id)
    markers = ['"panel":'] if gold["panels"] else []
    for source, label in gold["sources"].items():
        markers += [f'"{source}":', f'["{source}"', f', "{source}"', f'"{source}"]', label]
    return markers


def test_every_withholding_dataset_has_gold_files_and_its_cases_contain_none_of_it():
    assert gold_case_ids(), "the MSNBC and Reddit cases withhold their gold"
    for case_id in gold_case_ids():
        case, gold = load_case(case_id), load_gold(case_id)
        assert set(gold["labels"]) <= {o.id for o in case.occurrences}
        assert not set(gold["sources"]) & set(case.references)
        for o in case.occurrences:
            assert not set(gold["sources"]) & set(o.references)
            assert not set(gold["sources"]) & {p.source for p in o.predictions}
            assert o.panel is None or not gold["panels"]
        manifest = dataset_manifest(case_id)
        assert not set(gold["sources"]) & {v["source"] for v in manifest["annotation_versions"]}
        assert manifest["evaluation_withheld"] and manifest.get("annotator_panel") is None or not gold["panels"]
        assert not any(label in case.description for label in gold["sources"].values())


def test_no_reviewer_visible_case_shows_a_mention_with_the_gold_another_case_withholds():
    """AIDA's dev mentions are also in the hand-picked stress tests, which show both references: those mentions
    are left out of the AIDA dataset (build_aida_text_fixtures.py), so its gold is nowhere a reviewer looks."""
    withheld = {o: set(load_gold(c)["sources"]) for c in gold_case_ids() for o in load_gold(c)["labels"]}
    for case_id in case_ids():
        for o in load_case(case_id).occurrences:
            assert not set(o.references) & withheld.get(o.id, set()), (case_id, o.id)


def test_every_dataset_declares_what_it_withholds():
    for case_id in case_ids():
        assert "evaluation_withheld" in dataset_manifest(case_id), case_id


def test_no_reviewer_visible_endpoint_returns_withheld_gold(client):
    api = "/api/reference-plans"
    # A manifest may say WHICH sources are withheld (evaluation_withheld); never their labels.
    datasets = [{k: v for k, v in d.items() if k != "evaluation_withheld"} for d in client.get(f"{api}/datasets").json()]
    summaries = client.get(f"{api}/cases").json()
    for case_id in gold_case_ids():
        markers = gold_markers(case_id)
        # A development fixture may show the same source openly (the AIDA stress tests show AIDA and CleanCoNLL)
        # on other mentions (test_no_reviewer_visible_case_shows_a_mention_with_the_gold_another_case_withholds):
        # its entries name the source and are left out here; every other dataset and case summary is checked.
        sources = set(load_gold(case_id)["sources"])
        open_ = {d["id"] for d in datasets if sources & {v["source"] for v in d.get("annotation_versions", [])}}
        payloads = {"datasets": json.dumps([d for d in datasets if d["id"] not in open_]),
                    "cases": json.dumps([c for c in summaries if c["dataset_id"] not in open_])}
        responses = [client.get(f"{api}/cases/{case_id}"), client.get(f"{api}/cases/{case_id}/plan"),
                     client.post(f"{api}/cases/{case_id}/region"),
                     client.post(f"{api}/cases/{case_id}/preview", json={"draft_decisions": []})]
        for response in responses:
            assert response.status_code == 200, response.text
            leaked = [m for m in markers if m in response.text]
            assert not leaked, (case_id, response.request.url, leaked)
        for name, text in payloads.items():
            assert not [m for m in markers if m in text], (name, case_id)


def test_the_planner_cannot_be_asked_to_adopt_withheld_gold(client):
    case_id = next(c for c in gold_case_ids() if c.startswith("msnbc-"))
    case = load_case(case_id)
    source = next(iter(load_gold(case_id)["sources"]))
    draft = {"kind": "select_reference", "reference": source, "rationale": "adopt gold",
             "scope": {"kind": "corpus", "surface": case.occurrences[0].surface, "justification": "j"}}
    response = client.post(f"/api/reference-plans/cases/{case_id}/preview", json={"draft_decisions": [draft]})
    assert response.status_code == 422 and "unknown source" in response.text


@pytest.mark.parametrize("path", sorted(p for p in APP.rglob("*.py") if "evaluation" not in p.relative_to(APP).parts))
def test_only_offline_evaluation_code_can_read_the_gold(path):
    text = path.read_text()
    assert not re.search(r"reference_gold|gold/reference_planner|gold\" / \"reference_planner", text), path


def test_gold_is_loadable_for_offline_evaluation():
    case_id = next(c for c in gold_case_ids() if c.startswith("reddit-el-"))
    gold = load_gold(case_id)
    assert gold["panels"] and all(p.size == 3 for p in gold["panels"].values())
    assert json.loads(json.dumps(sorted(gold["sources"]))) == ["annotator-majority"]
