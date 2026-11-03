"""Text datasets beyond AIDA, built by the generic pipeline (scripts/text_dataset_bundle.py ->
link_text_dataset.py -> build_text_dataset_fixtures.py): every case belongs to one dataset
manifest, AI links are the working annotation, and only the evidence a dataset has is shown."""

from collections import Counter

import pytest

from app.reference_planner.cases import case_ids, load_case, load_datasets
from app.reference_planner.planner import plan
from app.reference_planner.region_bridge import annotation_cases

DATASETS = {d["id"]: d for d in load_datasets()}
GENERATED = [d for d in DATASETS.values() if d.get("annotation_versions") and any(
    v["source"] == "refined" and v["kind"] == "prediction" for v in d["annotation_versions"]) and d["id"] != "aida-conll-yago"]


def test_every_case_belongs_to_exactly_one_dataset_and_every_listed_case_exists():
    owners = Counter(case for d in DATASETS.values() for case in d["cases"])
    assert set(owners) == set(case_ids())
    assert set(owners.values()) == {1}


@pytest.mark.parametrize("dataset", GENERATED, ids=lambda d: d["id"])
def test_ai_links_are_reviewed_against_only_the_evidence_the_dataset_has(dataset):
    references = [v["source"] for v in dataset["annotation_versions"] if v["kind"] == "reference"]
    for case_id in dataset["cases"]:
        case = load_case(case_id)
        assert case.working_reference == "refined" and sorted(case.references) == sorted(references)
        saved = plan(case, [])
        assert saved.counts["retained"] == len(case.occurrences)  # no decision, no change
        for occurrence, outcome in zip(case.occurrences, saved.outcomes, strict=True):
            current = case.current(occurrence).key()
            # Disputes come only from a reference that exists here and differs: none are invented.
            assert outcome.dispute == {s: label for s, label in occurrence.references.items() if label.key() != current}
            if dataset.get("annotator_panel"):
                assert occurrence.panel is not None and occurrence.panel.size == dataset["annotator_panel"]["size"]
            else:
                assert occurrence.panel is None


@pytest.mark.parametrize("dataset", GENERATED, ids=lambda d: d["id"])
def test_cases_open_as_review_regions_of_their_own_dataset(dataset):
    workspace = annotation_cases(load_case(dataset["cases"][0]))
    assert {item.dataset_id for item in workspace} == {f"reference-planner-{dataset['id']}"}
    assert workspace[0].table_context["source"] == dataset["document_source"]
    assert workspace[0].dataset_metadata["working_annotation_source"] == "prediction:refined"
    assert workspace[0].dataset_metadata["working_annotation_label"] == "Working (AI: ReFinED)"


def test_single_reference_dataset_supports_correction_scope_and_preview(client):
    single = [d for d in GENERATED if len([v for v in d["annotation_versions"] if v["kind"] == "reference"]) == 1
              and not d.get("annotator_panel")]
    assert single, "a single-reference text dataset is integrated"
    dataset = single[0]
    listed = [c for c in client.get("/api/reference-plans/cases").json() if c["dataset_id"] == dataset["id"]]
    assert sorted(c["id"] for c in listed) == sorted(dataset["cases"])
    target = max(listed, key=lambda c: c["disputed_count"])
    case = load_case(target["id"])
    occurrence = next(o for o in case.occurrences if o.references and next(iter(o.references.values())).key() != case.current(o).key())
    reference = next(iter(occurrence.references.values()))
    # Correct one mention to the reference's label, then widen the same correction to its document.
    draft = {"kind": "explicit_label", "label": reference.model_dump(exclude_none=True), "rationale": "the reference is right here",
             "scope": {"kind": "document", "document_ids": [occurrence.document_id], "surface": occurrence.surface}}
    preview = client.post(f"/api/reference-plans/cases/{case.id}/preview", json={"draft_decisions": [draft]}).json()
    changed = {o["occurrence_id"] for o in preview["outcomes"] if o["status"] == "changed"}
    assert occurrence.id in changed and preview["committed"] is False
    assert client.get(f"/api/reference-plans/cases/{case.id}/decisions").json() == []  # preview wrote nothing
    region = client.post(f"/api/reference-plans/cases/{case.id}/region")
    assert region.status_code == 200 and region.json()["dataset_id"] == f"reference-planner-{dataset['id']}"
