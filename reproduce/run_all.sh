#!/usr/bin/env bash
# Full reproduction of the VisRevamp HarmonyGNN corpus result.
#
#   ./run_all.sh [BACKEND_DIR]
#
# TWO interpreters are required and this is not incidental:
#   * step 1 rebuilds the population graphs with VisRevamp's OWN graph construction, so it must
#     run in the backend venv (sklearn, onnxruntime, tokenizers, duckdb, sqlalchemy).
#   * steps 2-3 need PyTorch, which the backend venv deliberately does not carry.
# Using the backend's own code for step 1 is the point: the graphs are identical to production.
#
# Total runtime roughly 50 minutes on CPU.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND="${1:-/Users/madhu/Documents/Projects/visrevamp/backend}"
BACKEND_PY="${BACKEND_PYTHON:-$BACKEND/.venv/bin/python}"
PY="${PYTHON:-$HERE/.venv/bin/python}"

for interpreter in "$BACKEND_PY" "$PY"; do
  if [ ! -x "$interpreter" ]; then
    echo "Missing interpreter: $interpreter"
    echo
    echo "  backend venv : expected at $BACKEND/.venv (the project's own environment)"
    echo "  torch venv   : python3 -m venv $HERE/.venv \\"
    echo "                 && $HERE/.venv/bin/pip install -r $HERE/requirements.txt"
    exit 1
  fi
done

echo "== step 1/3: build population cache with VisRevamp graph construction (~25 min) =="
"$BACKEND_PY" "$HERE/step1_build_cache.py" --backend "$BACKEND"

echo "== step 2/3: train HarmonyGNN, self-supervised, development only (~25 min) =="
"$PY" "$HERE/step2_train_harmony.py"

echo "== step 3/3: apply to all 923 populations and score the corpus (~2 min) =="
"$PY" "$HERE/step3_evaluate.py" --backend "$BACKEND"
