from __future__ import annotations

from app.consequences import mammotab_consequence, mammotab_runtime
from app.datasets.fixtures import BOUNDARY_TEACHING_REGION_ID
from app.db.models import Dataset
from app.db.session import SessionLocal


def _register_mammotab() -> None:
    with SessionLocal() as db:
        db.add(
            Dataset(
                id="mammotab25-runtime",
                name="MAmmoTab25 runtime projection fixture",
                version="2025",
                source="mammotab25",
                manifest_path=None,
                raw_parquet_location=None,
                metadata_json={},
            )
        )
        db.commit()


def _case(target_id: str, surface: str, related: list[str]) -> dict[str, object]:
    return {
        "annotation_id": target_id,
        "dataset_id": "mammotab25-runtime",
        "table_id": "runtime-table",
        "row_index": 0,
        "column_index": 0,
        "surface_value": surface,
        "current_predicted_entity": {
            "entity_id": "Q1",
            "uri": "Q1",
            "label": "Current",
            "kg_source": "Wikidata",
        },
        "candidate_entities": [],
        "row_context": {"values": [surface]},
        "column_context": {"header": "name"},
        "table_context": {"headers": ["name"]},
        "risk_signals": {},
        "related_case_ids": related,
        "region_ids": [],
        "review_status": "flagged",
        "dataset_metadata": {"annotation_type": "CEA"},
    }


def test_endpoint_would_change_exactly_matches_sim_scope_for_mammotab25(client) -> None:
    dataset, scopes = mammotab_runtime()
    populations = dataset.observations.groupby("normalized_value", sort=False).indices
    population = next(indices for indices in populations.values() if len(indices) >= 3)
    chosen = [int(position) for position in population[:3]]
    loader_ids = dataset.observations.loc[chosen, "target_id"].astype(str).tolist()
    ids = [f"mammotab25:{target_id}" for target_id in loader_ids]
    surface = str(dataset.observations.at[chosen[0], "raw_value"])
    _register_mammotab()
    region = client.post(
        "/api/risk-regions",
        json={
            "region_id": "mammotab25-consequence-region",
            "dataset_id": "mammotab25-runtime",
            "name": "MAmmoTab25 consequence fixture",
            "cases": [_case(target_id, surface, ids) for target_id in ids],
            "risk_signals": {},
            "metadata": {"surface_value": surface},
        },
    )
    assert region.status_code == 201, region.text

    expected_scope = scopes.authorized_boundary(
        chosen[0],
        correction="Q2",
        authorized_include_ids=[loader_ids[0]],
        authorized_exclude_ids=[loader_ids[2]],
        machine_proposed_include_ids=[loader_ids[1]],
    )
    response = client.post(
        "/api/consequence-projections",
        json={
            "dataset_key": "mammotab25",
            "region_id": "mammotab25-consequence-region",
            "seed_annotation_id": ids[0],
            "proposed_correction": {
                "target_case_id": ids[0],
                "task_type": "CEA",
                "surface_value": surface,
                "decision": "replace",
                "current_entity": {"uri": "Q1"},
                "proposed_entity": {"uri": "Q2"},
                "selection_source": "candidate",
            },
            "authorized_include_ids": [ids[0]],
            "authorized_exclude_ids": [ids[2]],
            "deferred_ids": [],
            "machine_proposed_include_ids": [ids[1]],
            "machine_flagged_conflict_ids": [ids[2]],
        },
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["would_change"] == {
        "value": len(expected_scope.indices),
        "basis": "computed",
    }
    assert set(payload["would_change_annotation_ids"]) == set(
        f"mammotab25:{target_id}"
        for target_id in dataset.observations.loc[expected_scope.indices, "target_id"].astype(str)
    )
    assert payload["divergent_label"]["basis"] == "computed"
    assert payload["nil_mismatch"]["basis"] == "computed"
    assert payload["annotator_disagree"]["basis"] == "computed"
    assert payload["verification_calls"] == {"value": 1, "basis": "computed"}
    assert payload["compute_cost"] == {"value": 1.0, "basis": "computed"}
    assert (
        payload["trusted_coverage_current"]["count"]
        == payload["trusted_coverage_corpus_current"]["count"]
    )
    assert (
        payload["trusted_coverage_projected"]["count"]
        == payload["trusted_coverage_corpus_projected"]["count"]
    )
    assert (
        payload["trusted_coverage_projected"]["fraction"]["value"]
        > payload["trusted_coverage_corpus_projected"]["fraction"]["value"]
    )


def test_endpoint_uses_gold_free_runtime_adapter_for_other_datasets(client) -> None:
    region = client.get(f"/api/risk-regions/{BOUNDARY_TEACHING_REGION_ID}").json()
    seed = region["cases"][0]
    current = seed["current_predicted_entity"] or {"uri": "NIL", "entity_id": "NIL"}
    response = client.post(
        "/api/consequence-projections",
        json={
            "dataset_key": "toughtables",
            "region_id": region["id"],
            "seed_annotation_id": seed["annotation_id"],
            "proposed_correction": {
                "target_case_id": seed["annotation_id"],
                "task_type": "CEA",
                "surface_value": seed["surface_value"],
                "decision": "replace",
                "current_entity": current,
                "proposed_entity": {"uri": "Q-runtime-projection"},
                "selection_source": "search",
            },
            "authorized_include_ids": [seed["annotation_id"]],
            "authorized_exclude_ids": [],
            "deferred_ids": region["case_ids"][1:],
            "explicitly_deferred_ids": region["case_ids"][1:2],
            "machine_proposed_include_ids": [],
            "machine_flagged_conflict_ids": [],
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["would_change"] == {"value": 1, "basis": "computed"}
    assert response.json()["explicitly_deferred"] == {"value": 1, "basis": "computed"}


def test_deliberately_sloppy_mammotab_boundary_changes_exact_evidence() -> None:
    dataset, scopes = mammotab_runtime()
    seed_id = "m25-00020009fe2667a222ac28a2"
    seed = int(dataset.observations.index[dataset.observations["target_id"].eq(seed_id)][0])
    population = scopes.population(seed)
    population_ids = dataset.observations.loc[population, "target_id"].astype(str).tolist()
    common = {
        "seed_annotation_id": seed_id,
        "proposed_label": "Q-DELIBERATELY-DIFFERENT",
        "current_authorized_include_ids": [],
        "current_authorized_exclude_ids": [],
        "authorized_exclude_ids": [],
        "deferred_ids": [],
        "explicitly_deferred_ids": [],
        "machine_proposed_include_ids": [],
        "machine_flagged_conflict_ids": [],
        "corpus_other_authorized_ids": ["mammotab25:previously-authorized-elsewhere"],
        "interaction_events": [],
    }
    careful = mammotab_consequence(
        authorized_include_ids=[seed_id],
        **common,
    )
    sloppy = mammotab_consequence(
        authorized_include_ids=population_ids,
        **common,
    )

    assert careful["divergent_label"] == {"value": 0, "basis": "computed"}
    assert careful["trusted_coverage_current"]["count"]["value"] == 0
    assert careful["trusted_coverage_corpus_current"]["count"]["value"] == 1
    assert careful["trusted_coverage_corpus_projected"]["count"]["value"] == 2
    assert sloppy["divergent_label"]["value"] > careful["divergent_label"]["value"]
    assert (
        sloppy["similarity_spread"]["minimum"]["value"]
        < careful["similarity_spread"]["minimum"]["value"]
    )
    assert sloppy["would_change"]["value"] == len(population_ids)
