#!/usr/bin/env bash
# Fetch live Wikidata records (labels, descriptions, aliases, P31/P279/P361/P3450/P585/P580) for
# every predicted and reference QID of the trace-covered error cells and the pilot sample, then
# labels for their classes. Evidence for error analysis only; never sent to GRASP.
# Live Wikidata (fetched 2026-10-22), not the SemTab 2025 snapshot GRASP searched.
# Usage (from backend/): ../docs/benchmarks/grasp-header-comparison/scripts/fetch_wikidata.sh
set -euo pipefail
OUT=data/mammotab25/analysis/grasp-header-comparison-v1/wikidata
UA="VisRevamp/0.1 (https://github.com/vmadhuuu; research prototype) curl"
API="https://www.wikidata.org/w/api.php?action=wbgetentities&format=json&languages=en"
mkdir -p "$OUT"

fetch() {  # $1 = id list file, $2 = chunk prefix, $3 = props
  split -l 50 "$1" "$OUT/$2_list_"
  for list in "$OUT"/$2_list_*; do
    target="$OUT/$2_$(shasum "$list" | cut -c1-16).json"
    [[ -s "$target" ]] || curl -sS --retry 5 -A "$UA" "$API&props=$3&ids=$(paste -sd'|' "$list")" -o "$target"
    rm "$list"
  done
}

.venv/bin/python - "$OUT" <<'EOF'
import duckdb, sys
rows = duckdb.connect().execute(
    "SELECT grasp_prediction, gold_qids FROM 'data/mammotab25/analysis/grasp-header-comparison-v1/frame_cells.parquet' "
    "WHERE in_sample OR outcome NOT IN ('correct_linked', 'nil_correct')").fetchall()
ids = {p for p, _ in rows if p.startswith("Q")} | {q for _, g in rows for q in g if q.startswith("Q")}
open(f"{sys.argv[1]}/qids.txt", "w").write("\n".join(sorted(ids)))
print(len(ids), "entities", file=sys.stderr)
EOF
fetch "$OUT/qids.txt" ent "labels|descriptions|claims|aliases"

.venv/bin/python - "$OUT" <<'EOF'
import glob, json, sys
out = sys.argv[1]
def ids(claims, prop):
    return [s["mainsnak"]["datavalue"]["value"].get("id") for s in claims.get(prop, []) if s["mainsnak"].get("datavalue")]
def times(claims, prop):
    return [s["mainsnak"]["datavalue"]["value"].get("time") for s in claims.get(prop, []) if s["mainsnak"].get("datavalue")]
entities = {}
for path in glob.glob(f"{out}/ent_*.json"):
    for qid, e in json.load(open(path)).get("entities", {}).items():
        claims = e.get("claims", {})
        entities[qid] = {
            "label": e.get("labels", {}).get("en", {}).get("value"),
            "description": e.get("descriptions", {}).get("en", {}).get("value"),
            "aliases": [a["value"] for a in e.get("aliases", {}).get("en", [])][:8],
            **{p: ids(claims, p) for p in ("P31", "P279", "P361", "P3450")},
            "P585": times(claims, "P585"), "P580": times(claims, "P580"),
            "missing": "missing" in e, "redirect": e.get("redirects"),
        }
json.dump(entities, open(f"{out}/entities.json", "w"))
classes = sorted({c for v in entities.values() for p in ("P31", "P279", "P361", "P3450") for c in v[p] if c and c not in entities})
open(f"{out}/classes.txt", "w").write("\n".join(classes))
print(len(entities), "records,", sum(v["missing"] for v in entities.values()), "missing,", len(classes), "classes", file=sys.stderr)
EOF
fetch "$OUT/classes.txt" cls "labels"

.venv/bin/python - "$OUT" <<'EOF'
import glob, json, sys
labels = {}
for path in glob.glob(f"{sys.argv[1]}/cls_*.json"):
    for qid, e in json.load(open(path)).get("entities", {}).items():
        labels[qid] = e.get("labels", {}).get("en", {}).get("value")
json.dump(labels, open(f"{sys.argv[1]}/class_labels.json", "w"))
print(len(labels), "class labels", file=sys.stderr)
EOF
