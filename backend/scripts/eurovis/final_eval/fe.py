"""Final evaluation (evaluation/eurovis/final-eval): run a final-study script UNCHANGED against the final-evaluation paths.

    cd backend
    .venv/bin/python -I scripts/eurovis/final_eval/fe.py freeze-conventions     # once, after the author sets the policy
    REFERENCE_PROVIDER_AUTHORIZED_DATASETS=mewsli9-en-eval \
        .venv/bin/python -I scripts/eurovis/final_eval/fe.py infer_fs.py        # LIVE once: P1 reading + B2 contextual compile, recorded

It rebinds fs_common's study paths, protocol and case list to final-eval before the script imports them (as E-1's ext.py
does). The conventions are the author's finalized ones (conventions.json, status FINAL), never a template default; nothing
runs while they are a draft. Same code, model, prompts and recording rules as the final study.
"""

from __future__ import annotations

import json
import runpy
import sys
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
FS = HERE.parent / "final_study"
sys.path[:0] = [str(FS), str(HERE.parent), str(HERE.parents[2])]

import fs_common  # noqa: E402

STUDY = fs_common.ROOT / "evaluation" / "eurovis" / "final-eval"
CASES = ["mewsli9-en-governor-eval", "mammotab-liberal-eval"]
fs_common.STUDY = STUDY
fs_common.RECORDINGS = STUDY / "recordings"
fs_common.RAW = STUDY / "raw"
fs_common.SUMMARY = STUDY / "summary"
fs_common.PROTOCOL = json.loads((STUDY / "protocol.json").read_text())
fs_common.cases = lambda: list(CASES)
fs_common.selection = lambda: {"cases": [{"case": c} for c in CASES]}
# The two templates by name; neither is the final study's "noun", so replay_fs computes no fixed-target B1 (not in this protocol).
fs_common.template_of = lambda case_id: "table" if case_id.startswith("mammotab-") else "news-noun"


def freeze_conventions() -> dict:
    """conventions_draft.json (after the author's edits) -> conventions.json in the shape infer_fs reads, status FINAL.
    Refuses while the draft still says DRAFT, or when conventions.json already exists (it is frozen once)."""
    draft = json.loads((STUDY / "conventions_draft.json").read_text())
    target = STUDY / "conventions.json"
    if target.is_file():
        raise SystemExit(f"{target} is already frozen")
    if draft["_status"].startswith("DRAFT"):
        raise SystemExit("conventions_draft.json is still a DRAFT: the author sets the policy (statement and decision points) first, "
                         "then changes _status to start with FINAL")
    unanswered = {c: [k for k, v in d.get("decision_points", {}).items() if not str(v).startswith("ANSWER:")] for c, d in draft.items() if c in CASES}
    if any(unanswered.values()):
        raise SystemExit(f"decision points without the author's 'ANSWER: ...': {unanswered}")
    grain = {"mewsli9-en-governor-eval": ("the word governor", "the entity referred to; the general concept only for the general sense",
                                          "interjections, forms of address and idioms"),
             "mammotab-liberal-eval": ("cells whose value is Liberal", "the specific entity the row describes",
                                       "cells whose table does not establish the entity")}
    out = {}
    for case_id in CASES:
        d = draft[case_id]
        applies, granularity, exceptions = grain[case_id]
        out[case_id] = {"template": d["template"], "inputs": d["inputs"], "decision_points": d["decision_points"],
                        "convention": {"statement": d["statement"], "applies_when": applies, "granularity": granularity, "authority": "",
                                       "exceptions": exceptions}}
    target.write_text(json.dumps({"_note": "The first author's finalized conventions; frozen before any final-evaluation inference.",
                                  "_status": draft["_status"], "frozen_at": datetime.now(UTC).isoformat(timespec="seconds"), "cases": out},
                                 indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"frozen": str(target), "cases": list(out)}


for d in (fs_common.RECORDINGS, fs_common.RAW, fs_common.SUMMARY):
    d.mkdir(parents=True, exist_ok=True)

if __name__ == "__main__":
    if sys.argv[1:2] == ["freeze-conventions"]:
        print(json.dumps(freeze_conventions(), indent=1))
        raise SystemExit(0)
    if not (STUDY / "conventions.json").is_file():
        raise SystemExit("conventions.json does not exist: run `fe.py freeze-conventions` after the author sets the policy")
    if not fs_common.PROTOCOL.get("frozen_at"):
        raise SystemExit("protocol.json is not frozen: run `experiment.py freeze` first")
    script = FS / sys.argv[1]
    sys.argv = [str(script), *sys.argv[2:]]
    runpy.run_path(str(script), run_name="__main__")
