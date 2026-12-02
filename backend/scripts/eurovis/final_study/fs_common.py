"""Shared helpers of the final study (evaluation/eurovis/final-study). No gold is read here."""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[2]
ROOT = BACKEND.parent
STUDY = ROOT / "evaluation" / "eurovis" / "final-study"
RECORDINGS = STUDY / "recordings"
RAW = STUDY / "raw"
SUMMARY = STUDY / "summary"
PROTOCOL = json.loads((STUDY / "protocol.json").read_text())
sys.path[:0] = [str(BACKEND), str(HERE.parent)]


def selection() -> dict:
    return json.loads((STUDY / "case_selection.json").read_text())


def cases() -> list[str]:
    return [row["case"] for row in selection()["cases"]]


def modality(case_id: str) -> str:
    return "table" if case_id.startswith("mammotab-") else "text"


def surface_key(case_id: str) -> str:
    return case_id.removeprefix("reddit-el-").removeprefix("mammotab-")


def template_of(case_id: str) -> str:
    if modality(case_id) == "table":
        return "table"
    return "pronoun" if surface_key(case_id) in PROTOCOL["population"]["pronoun_cases"] else "noun"


def inputs_of(case_id: str, surface: str) -> dict[str, str]:
    """The template's per-case inputs: the surface (as the builder titled the case) and, for nouns, the general concept."""
    inputs = {"surface": surface}
    if template_of(case_id) == "noun":
        qid, label = PROTOCOL["population"]["case_inputs_noun_concepts"][surface_key(case_id)]
        inputs |= {"concept_qid": qid, "concept_label": label}
    return inputs


def convention_for(case_id: str, surface: str) -> dict[str, str]:
    template = PROTOCOL["convention_templates"][template_of(case_id)]
    inputs = inputs_of(case_id, surface)
    return {k: template[k].format(**inputs) for k in ("statement", "applies_when", "granularity", "authority", "exceptions")}


def case_surface(case) -> str:
    """The surface the case is about: its title without the quotation marks the builders add."""
    return case.title.strip("“”\"")


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True, default=str) + "\n" for r in rows), encoding="utf-8")


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
