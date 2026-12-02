"""Final study: the recordings the browser replays (no network unless a P3 answer is missing; see the Playwright config).

    cd backend && .venv/bin/python -I scripts/eurovis/final_study/make_ui_replay.py

recordings/ui-kg: each case's Wikidata snapshot merged with what the API harnesses read live (recordings/api-kg).
recordings/ui-casestudy: each case's P2 answers (recordings/api when the simulation recorded more, else contextual),
plus answers already recorded there by an earlier capture (kept, never overwritten).
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[3])]
from fs_common import RECORDINGS  # noqa: E402

from app.reference_planner.kg import merge_snapshot  # noqa: E402

UI_KG, UI_REPLAY = RECORDINGS / "ui-kg", RECORDINGS / "ui-casestudy"
UI_KG.mkdir(exist_ok=True)
UI_REPLAY.mkdir(exist_ok=True)
for path in sorted((RECORDINGS / "kg").glob("*.json")):
    snapshot = json.loads(path.read_text())
    extra = RECORDINGS / "api-kg" / path.name
    if extra.is_file():
        merge_snapshot(snapshot, json.loads(extra.read_text()))
    (UI_KG / path.name).write_text(json.dumps(snapshot, ensure_ascii=False) + "\n")
for path in sorted((RECORDINGS / "contextual").glob("*.json")):
    source = RECORDINGS / "api" / path.name if (RECORDINGS / "api" / path.name).is_file() else path
    target = UI_REPLAY / path.name
    if target.is_file():  # keep answers an earlier capture recorded (P3), add what the source has
        merged = json.loads(target.read_text())
        for section, value in json.loads(source.read_text()).items():
            if isinstance(value, dict):
                merged.setdefault(section, {})
                for key, answer in value.items():
                    merged[section].setdefault(key, answer)
            else:
                merged.setdefault(section, value)
        target.write_text(json.dumps(merged, indent=1, sort_keys=True, ensure_ascii=False) + "\n")
    else:
        shutil.copy(source, target)
for path in sorted((RECORDINGS / "api").glob("*-refinements.json")) if (RECORDINGS / "api").is_dir() else []:
    if not (UI_REPLAY / path.name).exists():
        shutil.copy(path, UI_REPLAY / path.name)
if (RECORDINGS / "kg-search.json").is_file():  # the case-study reviewer searches, recorded once
    (UI_KG / "search.json").write_text(json.dumps(json.loads((RECORDINGS / "kg-search.json").read_text())["searches"], indent=1, ensure_ascii=False) + "\n")
print({"kg": len(list(UI_KG.glob("*.json"))), "replay": len(list(UI_REPLAY.glob("*.json")))})
