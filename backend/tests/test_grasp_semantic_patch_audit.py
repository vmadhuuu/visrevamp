from app.evaluation.grasp_semantic_patch_audit import (
    Patch,
    _action,
    _mention_shape,
    _patch_matches,
    _role,
    mine_patches,
)


def _row(target_id: str, *, split: str = "train", correct: bool = False) -> dict:
    candidate = {
        "uri": "Q-event",
        "label": "1999 Championship",
        "description": "1999 edition of a championship event",
        "aliases": [],
        "ranker_score": 0.9,
        "ranker_signals": {"semantic_similarity": 0.8},
    }
    return {
        "target_id": target_id,
        "table_id": f"table-{target_id}",
        "normalized_value": target_id,
        "raw_value": "1999",
        "grasp_uri": "Q-year",
        "grasp_is_nil": False,
        "label_state": "labeled",
        "accepted_uris": ["Q-event"],
        "official_label": "Q-event",
        "correct": correct,
        "candidates": [candidate],
        "predicted_role": "year_or_date",
        "expected_role": "numeric_or_temporal",
        "header_role": "other_or_unknown",
        "mention_shape": "year",
        "structure": "temporal_or_event",
        "mechanism_hint": "generic_year_vs_event_or_edition",
        "ambiguity_band": "high",
        "row_context": "winner | 1999",
        "split": split,
    }


def test_role_and_shape_are_interpretable_cached_evidence_categories():
    assert _role("1999 edition of the football championship") == "event_or_edition"
    assert _role("administrative district in Queensland") == "administrative_place"
    assert _mention_shape("NASA") == "acronym"
    assert _mention_shape("1999") == "year"


def test_patch_dsl_does_not_require_gold_qid_or_specific_mention():
    patch = Patch(
        patch_id="patch",
        conditions=(("mechanism_hint", "generic_year_vs_event_or_edition"),),
        action="select_context_compatible_candidate",
        mechanism="generic_year_vs_event_or_edition",
        train_applications=5,
        train_correct_actions=5,
        train_errors_fixed=5,
        train_harmful=0,
        train_precision=1.0,
        train_distinct_mentions=5,
        train_distinct_tables=5,
        before_rule="before",
        after_rule="after",
    )
    row = _row("seed")

    assert _patch_matches(row, patch)
    assert _action(row, patch.action) == "Q-event"
    assert all(
        field not in {"table_id", "target_id", "normalized_value", "official_label"}
        for field, _ in patch.conditions
    )


def test_patch_mining_uses_training_rows_and_requires_repeated_support():
    training = [_row(f"seed-{index}") for index in range(6)]
    patches = mine_patches(training)

    assert patches
    assert all(patch.train_applications >= 5 for patch in patches)
    assert all(patch.train_errors_fixed >= 2 for patch in patches)
    assert any(patch.train_precision == 1.0 for patch in patches)


def test_action_abstains_without_required_candidate_evidence():
    row = _row("seed")
    row["candidates"] = []

    assert _action(row, "select_context_compatible_candidate") is None
    assert _action(row, "resolve_alias_under_domain") is None
