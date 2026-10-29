from __future__ import annotations

from copy import deepcopy

from app.real_data.source_headers import enrich_review_case, verified_mammotab_headers


def test_mammotab_source_headers_are_positionally_verified_for_real_semtab_table() -> None:
    source = verified_mammotab_headers("0AFIQG32")
    assert source["verified"] is True
    assert source["equal_cell_fraction"] == 1.0
    assert source["headers"][:4] == ["Season", "Club", "League", "Apps"]
    case = {
        "table_id": "mammotab25:0AFIQG32",
        "column_index": 2,
        "row_context": {"values": ["1997", "Júbilo Iwata", "J1 League", "0"]},
        "column_context": {"header": "col2"},
        "table_context": {"headers": [f"col{i}" for i in range(11)]},
    }
    original = deepcopy(case)
    shown = enrich_review_case(case)
    assert shown["column_context"]["header"] == "League"
    assert shown["column_context"]["benchmark_header"] == "col2"
    assert shown["table_context"]["headers"][:4] == ["Season", "Club", "League", "Apps"]
    assert shown["table_context"]["benchmark_headers"] == original["table_context"]["headers"]
    assert case == original  # presentation never mutates the stored benchmark condition


def test_changed_values_withhold_only_unverified_column() -> None:
    source = verified_mammotab_headers("1IPWJH3B")
    assert source["verified"] is True
    assert source["equal_cell_fraction"] == 0.938
    assert source["headers"][0:2] == ["Season", "Club"]
    assert source["column_equal_fractions"][2] == 0.5
    assert source["headers"][2] == ""


def test_missing_source_does_not_turn_benchmark_tokens_into_genuine_headers() -> None:
    case = {
        "table_id": "mammotab25:missing-table",
        "column_index": 0,
        "column_context": {"header": "col0"},
        "table_context": {"headers": ["col0"]},
    }
    shown = enrich_review_case(case)
    assert shown["column_context"]["header"] == ""
    assert shown["table_context"]["headers"] == [""]
    assert shown["table_context"]["source_header_provenance"]["verified"] is False
