"""Phase 46: cache per-node features in a space that is CONSISTENT across populations.

The fused five-channel vector cannot be used directly: schema/candidate/prediction/lexical are
per-population vocabularies (3-73 dims, varying), so a shared inductive encoder has no common
input space. The semantic channel is MiniLM, 384-d and identical everywhere.

Conversion (clearly justified, documented in the report):
  f(v) = [ semantic_384(v) || per-channel aggregate similarity of v to its population ]
The aggregates (mean and max similarity to all other cells, per non-semantic channel) preserve
the other four channels' information in a population-invariant form.
"""
import os, sys, pickle, time
from pathlib import Path

import numpy as np

os.environ.setdefault("DATABASE_URL",
                      "sqlite:////Users/madhu/Documents/Projects/visrevamp/backend/data/visrevamp.db")
BACKEND = Path("/Users/madhu/Documents/Projects/visrevamp/backend")
HERE = Path(__file__).parent
sys.path.insert(0, str(BACKEND)); sys.path.insert(0, str(BACKEND / "scripts"))
os.chdir(BACKEND)

from profile_boundary_graph import load_population_cases
from app.boundary_graph.features import runtime_features
from app.boundary_graph.representation import CHANNELS
from app.boundary_graph.service import prepare_population

AUX = [c for c in CHANNELS if c != "semantic"]
cache = pickle.loads((HERE / "phase42_cache.pkl").read_bytes())
print(f"populations to encode: {len(cache)}", flush=True)

out, started, failed = {}, time.time(), 0
for index, (mention, entry) in enumerate(cache.items(), 1):
    try:
        cases = load_population_cases(BACKEND.parent / "backend" / "x", mention) \
            if False else load_population_cases(
                __import__("app.core.config", fromlist=["get_settings"]).get_settings().mammotab_data_dir,
                mention)
        feats = tuple(runtime_features(c) for c in cases)
        graph, _ = prepare_population(feats)
    except Exception:
        failed += 1
        continue
    rep = graph.representation
    ids = [f.case_id for f in feats]
    if ids != entry["ids"]:
        failed += 1
        continue
    semantic = rep.channels["semantic"].toarray().astype(np.float32)
    n = semantic.shape[0]
    aggregates = []
    for name in AUX:
        matrix = rep.channels[name].tocsr()
        similarity = (matrix @ matrix.T).toarray()
        np.fill_diagonal(similarity, 0.0)
        denom = max(n - 1, 1)
        aggregates.append(similarity.sum(axis=1) / denom)
        aggregates.append(similarity.max(axis=1) if n > 1 else np.zeros(n))
    out[mention] = {"semantic": semantic,
                    "aux": np.column_stack(aggregates).astype(np.float32)}
    if index % 200 == 0:
        print(f"  {index}/{len(cache)} · {time.time() - started:.0f}s", flush=True)

print(f"encoded {len(out)} populations; failed {failed}", flush=True)
dims = next(iter(out.values()))
print(f"semantic dim {dims['semantic'].shape[1]}, aux dim {dims['aux'].shape[1]}")
with (HERE / "phase46_nodefeat.pkl").open("wb") as handle:
    pickle.dump(out, handle, protocol=pickle.HIGHEST_PROTOCOL)
print(f"saved phase46_nodefeat.pkl "
      f"({(HERE / 'phase46_nodefeat.pkl').stat().st_size / 1e6:.1f} MB)")
