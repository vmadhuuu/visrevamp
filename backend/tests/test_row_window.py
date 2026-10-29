from app.real_data.discovery import NEIGHBOR_ROW_SPAN, keyed_row_window, row_window
from app.repair_boundaries.service import row_context_window_only_differs


def test_row_window_takes_two_rows_each_side_and_clips_at_table_edges():
    rows = [[index] for index in range(6)]
    assert NEIGHBOR_ROW_SPAN == 2
    assert row_window(rows, 3) == ([[1], [2], [3], [4], [5]], 2)
    assert row_window(rows, 0) == ([[0], [1], [2]], 0)
    assert row_window(rows, 5) == ([[3], [4], [5]], 2)


def test_keyed_row_window_stops_at_a_missing_row_so_offsets_stay_contiguous():
    row_map = {("t", index): [index] for index in (1, 2, 3, 4)}
    assert keyed_row_window(row_map, "t", 2) == ([[1], [2], [3], [4]], 1)
    del row_map[("t", 3)]
    assert keyed_row_window(row_map, "t", 2) == ([[1], [2]], 1)


def test_only_a_wider_neighbour_window_counts_as_a_safe_difference():
    stored = {"surface_value": "J2 League", "row_context": {"values": ["2001"], "neighboring_rows": [["2000"], ["2001"]], "target_row_offset": 1}}
    wider = {"surface_value": "J2 League", "row_context": {"values": ["2001"], "neighboring_rows": [["1999"], ["2000"], ["2001"]], "target_row_offset": 2}}
    assert row_context_window_only_differs(stored, wider)
    # The case's own row or any other field changing is still a conflict.
    assert not row_context_window_only_differs(stored, {**wider, "row_context": {**wider["row_context"], "values": ["2002"]}})
    assert not row_context_window_only_differs(stored, {**wider, "surface_value": "J1 League"})
    assert not row_context_window_only_differs(stored, stored)
