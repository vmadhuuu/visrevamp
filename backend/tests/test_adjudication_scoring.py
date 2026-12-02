"""The adjudication scorer (scripts/eurovis/final_corrections/score_adjudication.py) on a TEMPORARY copy of the reviewer
package filled with obviously synthetic values: it computes agreement, unblinds S2 only through the sealed key, derives
S3 from S1, and reports "complete" only when both reviewers filled everything and every disagreement is resolved. The
real package is never written."""

import csv
import importlib.util
import json
import shutil
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "eurovis" / "final_corrections" / "score_adjudication.py"
PACKAGE = Path(__file__).resolve().parents[2] / "evaluation" / "eurovis" / "final-corrections" / "adjudication-package"
pytestmark = pytest.mark.skipif(not PACKAGE.is_dir(), reason="the reviewer package is not built")


def _load():
    spec = importlib.util.spec_from_file_location("score_adjudication", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


def _fill(path: Path, values) -> None:
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    for index, row in enumerate(rows):
        row.update(values(index, row))
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def test_scoring_needs_both_reviewers_and_every_resolution_and_unblinds_only_through_the_key(tmp_path):
    module = _load()
    copy = tmp_path / "package"
    shutil.copytree(PACKAGE, copy)
    module.PACKAGE, module.OUT = copy, tmp_path / "scores.json"
    assert "reviewer_A" in {p.name for p in copy.iterdir()}
    # SYNTHETIC: reviewer A says every X is correct and every Y incorrect; B agrees except on the first item.
    _fill(copy / "reviewer_A" / "S2_r1_heldout_XY.csv", lambda i, r: {"X_under_convention": "correct", "Y_under_convention": "incorrect", "harmful": "Y"})
    _fill(copy / "reviewer_B" / "S2_r1_heldout_XY.csv", lambda i, r: {"X_under_convention": "incorrect" if i == 0 else "correct", "Y_under_convention": "incorrect", "harmful": "Y"})
    # SYNTHETIC: S1, one item says "no referent" for the occurrence S3 overlaps with.
    overlaps = json.loads((copy / "keys" / "overlaps.json").read_text())["S3_answered_by_S1"]
    s1_item = next(iter(overlaps.values()))["answered_by"].split(":")[1]
    for reviewer in ("reviewer_A", "reviewer_B"):
        _fill(copy / reviewer / "S1_referents_reddit.csv", lambda i, r: {"referent_is_none": "yes"} if r["item"] == s1_item else {})
    module.main()
    report = json.loads(module.OUT.read_text())
    s2 = report["S2_r1_heldout_XY"]
    assert s2["X"]["both_filled"] == 48 and s2["X"]["disagreements"] and s2["X"]["status"] == "in progress"  # one unresolved disagreement
    key = json.loads((copy / "keys" / "KEY_S2_r1_heldout.json").read_text())
    x_is_r = sum(1 for v in key.values() if v["X"] == "R")
    assert report["S2_r1_heldout_XY"]["per_condition"]["reviewer_A"]["R"]["correct"] == x_is_r  # unblinded through the key only
    nil_item = next(k for k, v in overlaps.items() if v["answered_by"].endswith(s1_item))
    assert report["S3_r1_nil"]["per_item"][nil_item]["reviewer_A"] == {"S3": None, "from_S1": "correct", "used": "correct"}
    assert report["adjudication_complete"] is False and report["S5_intent_fidelity"]["status"] == "not started"
    # Resolving the S2 disagreement completes the X judgment (both reviewers filled every row).
    first = s2["X"]["disagreements"][0]
    (copy / "resolution").mkdir()
    header = list(csv.DictReader((copy / "reviewer_A" / "S2_r1_heldout_XY.csv").open(encoding="utf-8")).fieldnames or [])
    with (copy / "resolution" / "S2_r1_heldout_XY.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=header)
        writer.writeheader()
        writer.writerow({**{h: "" for h in header}, "item": first, "X_under_convention": "correct", "Y_under_convention": "incorrect", "harmful": "Y"})
    module.main()
    assert json.loads(module.OUT.read_text())["S2_r1_heldout_XY"]["X"]["status"] == "complete"
    assert not (PACKAGE / "resolution").exists()  # the real package is untouched
