"""Revision 1: the recordings the browser captures replay (no network, no model): per R case, its Wikidata snapshot
merged with what the API harness read live (recorded/R/api-kg), and its P2 answers plus any P3 answers
(recorded/R/api). Written to recorded/ui-kg and recorded/ui-replay for playwright.eurovis-r1.config.ts.

    cd backend && .venv/bin/python -I scripts/eurovis/revision1/make_ui_replay.py
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from app.reference_planner.kg import merge_snapshot  # noqa: E402

R = HERE.parents[2].parent / "evaluation" / "eurovis" / "revision1" / "recorded" / "R"
UI_KG, UI_REPLAY = R.parent / "ui-kg", R.parent / "ui-replay"
UI_KG.mkdir(exist_ok=True)
UI_REPLAY.mkdir(exist_ok=True)
for path in sorted((R / "kg").glob("*.json")):
    snapshot = json.loads(path.read_text())
    extra = R / "api-kg" / path.name
    if extra.is_file():
        merge_snapshot(snapshot, json.loads(extra.read_text()))
    (UI_KG / path.name).write_text(json.dumps(snapshot, ensure_ascii=False) + "\n")
for path in sorted((R / "api").glob("*.json")) or sorted((R / "contextual").glob("*.json")):
    shutil.copy(path, UI_REPLAY / path.name)
for path in sorted((R / "contextual").glob("*.json")):
    if not (UI_REPLAY / path.name).exists():
        shutil.copy(path, UI_REPLAY / path.name)
print({"kg": len(list(UI_KG.glob("*.json"))), "replay": len(list(UI_REPLAY.glob("*.json")))})
