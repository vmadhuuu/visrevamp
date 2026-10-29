"""Build PRE-REVIEW features per population. No gold, no realized yield among the features."""
import json, sys, time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, "/Users/madhu/Documents/Projects/visrevamp/backend")
sys.path.insert(0, "/Users/madhu/Documents/Projects/visrevamp/backend/scripts")
import numpy as np
import pyarrow.parquet as pq
from scipy.sparse.csgraph import connected_components
from app.annotations.grouping import normalize_surface
from app.boundary_graph.features import runtime_features
from app.boundary_graph.service import prepare_population
from app.core.config import get_settings
from profile_boundary_graph import load_population_cases

SCRATCH = Path("/private/tmp/claude-501/-Users-madhu-Documents-Projects-visrevamp/47ffb780-b9c2-4e69-9439-7cb8176b1089/scratchpad")
root = get_settings().mammotab_data_dir
bench = root / "benchmark/semtab-2025-round-1"

tg = pq.read_table(bench / "targets.parquet",
                   columns=["target_id", "raw_value", "table_id", "column_index",
                            "normalized_header"]).to_pylist()
pr = pq.read_table(root / "external_baselines/adfr_grasp_published/predictions.parquet",
                   columns=["target_id", "predicted_entity_uri", "context_homogeneity",
                            "prediction_agreement", "safe_to_propagate", "group_size",
                            "expected_blast_radius", "safe_member_count",
                            "excluded_member_count", "safety_reasons"]).to_pylist()
P = {r["target_id"]: r for r in pr}
members = defaultdict(list)
for r in tg:
    members[normalize_surface(r["raw_value"])].append(r)

def ent(counter):
    n = sum(counter.values())
    return -sum((c / n) * np.log2(c / n) for c in counter.values()) if n else 0.0

rows = {}
for m, pop in members.items():
    if len(pop) < 5:
        continue
    ids = [r["target_id"] for r in pop]
    uris = [(P[i]["predicted_entity_uri"] or "") for i in ids if i in P]
    pc = Counter(u for u in uris if u)
    ch = [float(P[i]["context_homogeneity"] or 0) for i in ids if i in P]
    pa = [float(P[i]["prediction_agreement"] or 0) for i in ids if i in P]
    sp = [1.0 if str(P[i]["safe_to_propagate"]) == "True" else 0.0 for i in ids if i in P]
    gs = [float(P[i]["group_size"] or 1) for i in ids if i in P]
    br = [float(P[i]["expected_blast_radius"] or 1) for i in ids if i in P]
    ex = [float(P[i]["excluded_member_count"] or 0) for i in ids if i in P]
    reasons = Counter()
    for i in ids:
        if i in P:
            try:
                for x in json.loads(P[i]["safety_reasons"] or "[]"):
                    reasons[x] += 1
            except Exception:
                pass
    rows[m] = {
        "mention": m, "size": len(pop),
        "n_tables": len({r["table_id"] for r in pop}),
        "tables_per_cell": len({r["table_id"] for r in pop}) / len(pop),
        "n_headers": len({(r["normalized_header"] or "") for r in pop}),
        "n_columns": len({(r["table_id"], r["column_index"]) for r in pop}),
        "pred_distinct": len(pc),
        "pred_distinct_ratio": len(pc) / len(pop),
        "pred_entropy": float(ent(pc)),
        "pred_dominant_share": (pc.most_common(1)[0][1] / len(pop)) if pc else 0.0,
        "pred_nil_rate": sum(1 for u in uris if not u) / max(1, len(uris)),
        "ctx_homogeneity_mean": float(np.mean(ch)) if ch else 0.0,
        "ctx_homogeneity_min": float(np.min(ch)) if ch else 0.0,
        "ctx_homogeneity_std": float(np.std(ch)) if ch else 0.0,
        "pred_agreement_mean": float(np.mean(pa)) if pa else 0.0,
        "pred_agreement_min": float(np.min(pa)) if pa else 0.0,
        "safe_to_propagate_rate": float(np.mean(sp)) if sp else 0.0,
        "group_size_mean": float(np.mean(gs)) if gs else 0.0,
        "group_size_max": float(np.max(gs)) if gs else 0.0,
        "blast_radius_mean": float(np.mean(br)) if br else 0.0,
        "excluded_mean": float(np.mean(ex)) if ex else 0.0,
        "reason_numeric": reasons.get("numeric identifier", 0) / len(pop),
        "reason_short": reasons.get("very short mention", 0) / len(pop),
        "reason_dispersion": reasons.get("high context dispersion", 0) / len(pop),
        "mention_len": len(m), "mention_is_numeric": float(m.replace(" ", "").isdigit()),
        "mention_n_tokens": len(m.split()),
    }

print(f"cheap features built for {len(rows)} populations", flush=True)

# ---- graph features (cached graphs where available) ------------------------------------
started, done = time.time(), 0
for m in list(rows):
    try:
        cases = load_population_cases(root, m)
        feats = tuple(runtime_features(c) for c in cases)
        graph, _ = prepare_population(feats)
        adj = graph.adjacency.tocsr()
        n = adj.shape[0]
        ncomp, labels = connected_components(adj, directed=False)
        sizes = Counter(labels.tolist())
        deg = np.asarray((adj > 0).sum(axis=1)).ravel()
        w = adj.data
        rows[m].update({
            "graph_nodes": n, "graph_components": ncomp,
            "graph_largest_comp_frac": max(sizes.values()) / n if n else 0.0,
            "graph_density": float((adj > 0).nnz / max(1, n * (n - 1))),
            "graph_deg_mean": float(deg.mean()) if n else 0.0,
            "graph_deg_min": float(deg.min()) if n else 0.0,
            "graph_w_mean": float(w.mean()) if len(w) else 0.0,
            "graph_w_min": float(w.min()) if len(w) else 0.0,
            "graph_w_std": float(w.std()) if len(w) else 0.0,
            "graph_isolated_frac": float((deg == 0).mean()) if n else 0.0,
        })
    except Exception:
        rows[m].update({k: None for k in ("graph_nodes", "graph_components",
                        "graph_largest_comp_frac", "graph_density", "graph_deg_mean",
                        "graph_deg_min", "graph_w_mean", "graph_w_min", "graph_w_std",
                        "graph_isolated_frac")})
    done += 1
    if done % 400 == 0:
        print(f"  graph features {done}/{len(rows)}  {time.time()-started:.0f}s", flush=True)

(SCRATCH / "selector_features.json").write_text(json.dumps(list(rows.values())))
have = sum(1 for r in rows.values() if r.get("graph_components") is not None)
print(f"graph features available for {have}/{len(rows)} populations")
