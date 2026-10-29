"""Write candidates.csv: every held-out key flagged by a detector, with scores, ranks, support and,
for sampled keys, the review and Method C labels. Source units are listed by id (context lives in
data/units_<dataset>.parquet and the packets)."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fcommon import OUT, ROOT


def main() -> None:
    flags = pd.read_parquet(OUT / "key_flags_heldout.parquet")
    ranks = pd.read_parquet(OUT / "rankings_heldout.parquet")[["dataset", "key", "units", "answers", "minority_units", "min_side_families",
                                                                "composite", "rank_composite", "rank_sql_size"]]
    reviewed = pd.read_csv(ROOT / "verified_cases.csv")[["dataset", "key", "case_id", "claude_category", "claude_present", "c_category", "c_genuine", "tier"]]
    out = flags.merge(ranks, on=["dataset", "key"], how="left").merge(reviewed, on=["dataset", "key"], how="left")
    out["partition"] = "heldout"
    out["verification"] = out.case_id.map(lambda c: "unsampled" if pd.isna(c) else "sampled; human review pending")
    out = out.sort_values(["dataset", "rank_composite"])
    out.to_csv(ROOT / "candidates.csv", index=False)
    print(len(out), "candidate keys;", out.dataset.value_counts().to_dict())


if __name__ == "__main__":
    main()
