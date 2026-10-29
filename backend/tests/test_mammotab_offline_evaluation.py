import duckdb

from app.evaluation.mammotab_offline import _simulate


def test_simulated_preview_propagation_preserves_impure_group_counterexample(tmp_path):
    target_path = tmp_path / "targets.parquet"
    with duckdb.connect() as connection:
        connection.execute(
            """
            CREATE TABLE targets AS SELECT * FROM (VALUES
              ('a', 'group-a', 2, 'wrong', 'ENTITY', ['Q1'], 'Q1', 0.9, 12.0, false),
              ('b', 'group-a', 2, 'wrong', 'ENTITY', ['Q2'], 'Q2', 0.9, 12.0, false),
              ('c', 'group-c', 1, 'wrong', 'ENTITY', ['Q3'], 'Q3', 0.2, 20.0, false)
            ) AS t(target_id, group_id, group_size, predicted_entity_uri, label_state,
                   accepted_uris, official_label, model_confidence, impact_priority, correct)
            """
        )
        connection.execute(f"COPY targets TO '{target_path}' (FORMAT PARQUET)")

    result = _simulate(target_path)
    largest = result["policies"]["largest_group_first"]["curve"]

    assert largest[1]["verified_coverage"] == 2 / 3
    assert largest[1]["accuracy"] == 1 / 3
    assert largest[-1]["accuracy"] == 2 / 3
    assert largest[-1]["remaining_errors"] == 1


def test_simulated_rankings_do_not_use_oracle_until_after_selection(tmp_path):
    target_path = tmp_path / "targets.parquet"
    with duckdb.connect() as connection:
        connection.execute(
            """
            CREATE TABLE targets AS SELECT * FROM (VALUES
              ('high-risk-correct', 'g1', 1, 'Q1', 'ENTITY', ['Q1'], 'Q1', 0.1, 50.0, true),
              ('low-risk-wrong', 'g2', 1, 'wrong', 'ENTITY', ['Q2'], 'Q2', 0.9, 1.0, false)
            ) AS t(target_id, group_id, group_size, predicted_entity_uri, label_state,
                   accepted_uris, official_label, model_confidence, impact_priority, correct)
            """
        )
        connection.execute(f"COPY targets TO '{target_path}' (FORMAT PARQUET)")

    result = _simulate(target_path)
    impact_curve = result["policies"]["visrevamp_impact_aware"]["curve"]

    # The GT-aware optimum would select the wrong cell. The saved GT-free priority selects g1.
    assert impact_curve[1]["remaining_errors"] == 1
    assert impact_curve[2]["remaining_errors"] == 0
