"""Run one of the final study's scripts, unchanged, against extension E-1 (evaluation/eurovis/final-study/extension-mewsli9).

    cd backend && REFERENCE_PROVIDER_AUTHORIZED_DATASETS=mewsli9-en \
        .venv/bin/python -I scripts/eurovis/extension_mewsli9/ext.py infer_fs.py [args ...]

It rebinds fs_common's study paths and protocol to the extension's before the script imports them, and adds the
Mewsli-9 case prefix to surface_key. Nothing else differs: same code, model, prompts, templates (with the protocol's one
dataset-specific substitution), conditions and metrics.
"""

from __future__ import annotations

import json
import runpy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FS = HERE.parent / "final_study"
sys.path[:0] = [str(FS), str(HERE.parent), str(HERE.parents[2])]

import fs_common  # noqa: E402

STUDY = fs_common.ROOT / "evaluation" / "eurovis" / "final-study" / "extension-mewsli9"
fs_common.STUDY = STUDY
fs_common.RECORDINGS = STUDY / "recordings"
fs_common.RAW = STUDY / "raw"
fs_common.SUMMARY = STUDY / "summary"
fs_common.PROTOCOL = json.loads((STUDY / "protocol.json").read_text())
_surface_key = fs_common.surface_key
fs_common.surface_key = lambda case_id: _surface_key(case_id).removeprefix("mewsli9-en-")
for d in (fs_common.RECORDINGS, fs_common.RAW, fs_common.SUMMARY):
    d.mkdir(parents=True, exist_ok=True)

if __name__ == "__main__":
    script = FS / sys.argv[1]
    sys.argv = [str(script), *sys.argv[2:]]
    runpy.run_path(str(script), run_name="__main__")
