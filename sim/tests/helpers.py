import numpy as np
import pandas as pd

from sim.loaders.mammotab25 import POLICY_COLUMNS, PolicyView, SimulationDataset


def toy_dataset() -> SimulationDataset:
    rows = []
    for index in range(20):
        mention = "alpha" if index < 8 else "beta" if index < 14 else f"single-{index}"
        rows.append(
            {
                "target_id": f"t{index:02d}", "table_id": f"table-{index % 4}",
                "row_index": index, "column_index": 0, "raw_value": mention,
                "normalized_value": mention, "normalized_header": "name",
                "row_context": f"{mention} shared context", "schema_context": "name | type",
                "predicted_entity_uri": "Q1" if index < 12 else "NIL",
                "luna_predicted_entity_uri": "NIL" if index % 5 == 0 else "Q1",
                "luna_status": "predicted" if index % 4 else "unresolved",
                "system_disagreement": index % 3 == 0, "candidate_count": 2,
                "top1_ranker_score": 0.8 - index / 100, "ranker_margin": 0.3,
                "candidate_score_variance": 0.02, "grasp_group_id": f"g-{mention}",
                "grasp_safe_to_propagate": True, "grasp_context_homogeneity": 0.9,
            }
        )
    observations = PolicyView(pd.DataFrame(rows).loc[:, POLICY_COLUMNS])
    gold = np.asarray(["Q1"] * 6 + ["Q2"] * 2 + ["Q1"] * 4 + ["NIL"] * 8, dtype=object)
    initial = observations["predicted_entity_uri"].to_numpy(object)
    learned = np.linspace(1, 0, 20)
    calibration = {"source": "toy", "arm": "random_first_pass", "sample_size": 4, "correct": 3, "p_strong_correct": 0.75}
    return SimulationDataset("toy", observations, gold, initial, learned, calibration)
