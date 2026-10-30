"""Label-free lookups for MAmmoTab25 from ReFinED's local Wikipedia resources (offline, free).

The Track A lookup tables (annotation_repair_feasibility/data/cache/refined/{types,pem}.parquet)
only cover the surfaces and entities of the earlier text corpora. This extracts the same fields
for MAmmoTab25 cell values and for every entity GRASP predicted or the gold accepts, using the same
functions (refined_types.py, imported read-only). The gold entities are looked up only to classify
the relation between the two labels of a disagreement; nothing here feeds a repair method.

Run: ../annotation_repair_feasibility/.venv-refined/bin/python -I src/gf_m25_lookups.py
     -> data/derived/m25_types.parquet, data/derived/m25_pem.parquet
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gf_common import DERIVED, M25_BENCH, M25_GRASP

# gf_common puts annotation_repair_feasibility/src on the path; its modules are imported read-only.
# isort: split
from refined_types import W, _db, _get, coarse, pem_key


def main() -> None:
    t = pq.read_table(M25_BENCH / "targets.parquet", columns=["raw_value"]).to_pandas()
    g = pq.read_table(M25_BENCH / "ground_truth/cea.parquet", columns=["accepted_uris"]).to_pandas()
    p = pq.read_table(M25_GRASP, columns=["predicted_entity_uri"]).to_pandas()
    qids = {u.rsplit("/", 1)[-1] for u in p.predicted_entity_uri if u and u.startswith("http")}
    qids |= {u.rsplit("/", 1)[-1] for us in g.accepted_uris for u in us}
    surfaces = {pem_key(s) for s in t.raw_value if isinstance(s, str)}
    pem_rows = []
    with _db("pem.lmdb").begin() as txn:
        for s in sorted(surfaces):
            cands = (_get(txn, s) or [])[:30]
            pem_rows.append({"key": s, "candidates": json.dumps(cands)})
    class_to_idx = json.loads((W / "class_to_idx.json").read_text())
    idx_to_class = {v: k for k, v in class_to_idx.items()}
    class_to_label = json.loads((W / "class_to_label.json").read_text())
    humans = set((W / "human_qcodes.json").read_text().split())
    mm = np.memmap(W / "qcode_to_class_tns_6269457-138.np", mode="r", dtype=np.int16, shape=(6269457, 138))
    rows = []
    with _db("qcode_to_idx.lmdb").begin() as ti, _db("qcode_to_wiki.lmdb").begin() as tw:
        for q in sorted(qids):
            idx = _get(ti, q)
            raw = [idx_to_class.get(int(x)) for x in mm[idx] if x > 0] if idx is not None else []
            labels = [class_to_label.get(c, c) for c in raw if c]
            sports = sorted({lab[len("<sports,"):-1] for lab in labels if lab.startswith("<sports,")})
            countries = sorted({c[len("<country,"):-1] for c in raw if c and c.startswith("<country,")})
            rows.append({"qid": q, "title": _get(tw, q) or "", "classes": json.dumps(labels), "sports": json.dumps(sports),
                         "country_qids": json.dumps(countries), "coarse": coarse(labels, q in humans), "known": idx is not None})
    DERIVED.mkdir(parents=True, exist_ok=True)
    types = pd.DataFrame(rows)
    types.to_parquet(DERIVED / "m25_types.parquet", index=False)
    pem = pd.DataFrame(pem_rows)
    pem.to_parquet(DERIVED / "m25_pem.parquet", index=False)
    print({"surfaces": len(surfaces), "with_prior": int((pem.candidates != "[]").sum()), "qids": len(types),
           "known_to_refined": int(types.known.sum()), "with_title": int((types.title != "").sum())})


if __name__ == "__main__":
    main()
