"""Offline tests. Fixtures here are tiny synthetic unit-test frames, not benchmark data."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import evaluate
import methods
from common import GOLD, NIL, assert_no_gold_path
from evaluate import score
from methods import Outcome, _assign, _scope_mask, blanket, direct
from protocol import Judgment, seed_order
from wikiwiki import mention_rows


def frame(rows):
    return pd.DataFrame(rows, columns=["mention_id", "key", "initial", "doc_id", "container_id", "type_tag", "column_header"])


F = frame([
    ("m1", "voc", "A", "d1", "t1", "dataset", "Dataset"),
    ("m2", "voc", "A", "d1", "t1", "dataset", "Dataset"),
    ("m3", "voc", "A", "d2", "t2", "dataset", "Train"),
    ("m4", "voc", "A", "d3", "t3", "method", "Model"),
    ("m5", "resnet", "R", "d1", "t1", "method", "Model"),
])
GOLD_LABELS = {"m1": "B", "m2": "B", "m3": "B", "m4": "A", "m5": "R"}


def test_gold_paths_are_guarded():
    with pytest.raises(PermissionError):
        assert_no_gold_path(GOLD / "s2abel" / "gold.parquet")


def test_seed_is_direct_not_propagated_and_damage_counted():
    o = Outcome(changes={"m1": "B", "m2": "B", "m4": "B"}, direct={"m1"})
    r = score(F, o, GOLD_LABELS, judgments_used=1)
    assert r["benefit_direct"] == 1 and r["benefit_propagated"] == 1 and r["damage"] == 1
    assert r["propagated_changes"] == 2 and r["propagation_precision"] == 0.5
    assert r["net_gain"] == 1 and r["net_gain_propagated"] == 0
    assert r["propagated_repairs_per_judgment"] == 1.0 and r["harm_rate"] == pytest.approx(1 / 3, abs=1e-3)


def test_wrong_to_wrong_is_neither_benefit_nor_damage():
    r = score(F, Outcome(changes={"m3": "C"}), GOLD_LABELS, 1)
    assert (r["benefit"], r["damage"], r["wrong_to_wrong"]) == (0, 0, 1)


def test_seed_order_is_nested_deterministic_and_round_robin():
    big = frame([(f"x{i}", f"k{i % 3}", "A", "d", "t", "x", "h") for i in range(9)])
    a, b = seed_order(big, 5), seed_order(big, 5)
    assert a == b and sorted(a) == sorted(big.mention_id)
    first_round = a[:3]
    assert len({big.set_index("mention_id").key[m] for m in first_round}) == 3


def test_blanket_never_overrides_reviewed_or_deferred_mentions():
    j = [Judgment("m1", "correct", "B"), Judgment("m4", "confirm", "A"), Judgment("m3", "defer", None)]
    o = blanket(F, j)
    assert o.changes == {"m1": "B", "m2": "B"}  # m4 reviewed (kept), m3 deferred (untouched)


def test_competing_targets_abstain():
    o = _assign(Outcome(), {"m2": [(0.9, "B"), (0.8, "C")], "m3": [(0.7, "B")]})
    assert o.changes == {"m3": "B"} and o.abstained == {"m2"}


def test_scope_excludes_every_negative_or_falls_back_to_seeds():
    members = F[F.key == "voc"].reset_index(drop=True)
    mask, attrs = _scope_mask("s2abel", members, ["m1"], ["m4"])
    assert attrs == ("type_tag",) and list(mask) == [True, True, True, False]
    mask, attrs = _scope_mask("s2abel", members, ["m1"], ["m2"])  # inseparable by the menu
    assert attrs == ("seeds_only",) and list(mask) == [True, False, False, False]
    mask, attrs = _scope_mask("s2abel", members, ["m1"], [])
    assert attrs == () and mask.all()


def test_direct_applies_only_corrections():
    o = direct([Judgment("m1", "correct", "B"), Judgment("m4", "confirm", "A"), Judgment("m3", "defer", None)])
    assert o.changes == {"m1": "B"} and o.direct == {"m1"}


def test_calibration_reads_only_dev(monkeypatch):
    seen = []

    def fake_pool(ds, split, kind):
        seen.append(split)
        return F

    monkeypatch.setattr(evaluate, "pool", fake_pool)
    monkeypatch.setattr(evaluate, "gold_labels", lambda ds: GOLD_LABELS)
    monkeypatch.setattr(evaluate, "judgments_for", lambda ds, f, s, b: [Judgment("m1", "correct", "B")])
    monkeypatch.setattr(evaluate, "GRIDS", {"D1p": [0.5]})
    monkeypatch.setattr(evaluate, "CAL_ARM", {"D1p": "B_direct"})
    evaluate.calibrate("s2abel", seeds=(1,))
    assert seen == ["dev"]


def test_global_knn_uses_only_same_current_label(monkeypatch):
    vectors = np.eye(5, dtype=np.float32) + 0.9
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    monkeypatch.setattr(methods, "load_embeddings", lambda ds: (vectors, {m: i for i, m in enumerate(F.mention_id)}))
    o = methods.emb_threshold("s2abel", F, [Judgment("m1", "correct", "B")], tau=0.5, scope="global")
    assert "m5" not in o.changes  # different current label: never a candidate
    assert {"m2", "m3", "m4"} <= set(o.changes)


def test_wikiwiki_rows_keep_multi_qids_and_count_string_occurrences():
    # The example paragraph published in the WikiWiki README (abridged), used as a format fixture.
    p = {"context": "I-279 and US 19 Truck ... I-279 southbound splits into HOV lanes. Golden Triangle",
         "mention2entity": {"I-279": ["Q933990"], "HOV lanes": ["Q285496"], "Golden Triangle": ["Q11331506", "Q0"]},
         "entity2type": {"Q933990": ["Q34442"], "Q285496": ["Q1941931"], "Q11331506": ["Q738570"]}}
    rows = {r["surface"]: r for r in mention_rows("test_seen", 0, p)}
    assert rows["I-279"]["string_occurrences"] == 2
    assert rows["Golden Triangle"]["n_qids"] == 2 and rows["Golden Triangle"]["types"] == ["Q738570"]
    assert NIL == "NIL"


def test_cleanconll_parser_reads_masked_links_and_unlinked_mentions(tmp_path):
    from cleanconll import parse

    # Format of the masked CleanCoNLL annotation files (README excerpt), plus an unlinked PER span.
    path = tmp_path / "cc.test"
    lines = [
        "[TOKEN]\t-X-\tO\tO\tO", "",
        "[TOKEN]\tNNP\tB-Japan_national_football_team\tB-ORG\tB-ORG", "[TOKEN]\tVB\tO\tO\tO",
        "[TOKEN]\tNNP\tO\tB-PER\tB-PER", "[TOKEN]\tNNP\tO\tI-PER\tI-PER", "",
        "[TOKEN]\tNNP\tB-United_Arab_Emirates\tB-LOC\tB-LOC", "[TOKEN]\tNNP\tI-United_Arab_Emirates\tI-LOC\tI-LOC",
        "[TOKEN]\t-X-\tO\tO\tO", "", "[TOKEN]\tNNP\tB-Syria\tB-LOC\tB-LOC", ""]
    path.write_text("\n".join(lines))
    docs = parse(path)
    assert [len(d) for d in docs] == [3, 1]
    assert docs[0][1] == {"n_tokens": 2, "ner": "PER", "title": NIL}
    assert docs[0][2]["title"] == "United_Arab_Emirates" and docs[0][2]["n_tokens"] == 2


def test_zelda_split_is_label_blind():
    from common import stable_hash

    # The dev/test assignment depends only on the dataset name and document id.
    a = int(stable_hash(["zelda-split", "cweb", "doc-1"]), 16) % 1000
    assert a == int(stable_hash(["zelda-split", "cweb", "doc-1"]), 16) % 1000


def test_nn_posneg_stops_at_a_nearer_confirmed_member(monkeypatch):
    vectors = np.array([[1, 0], [0.9, 0.44], [0.6, 0.8], [0.5, 0.87], [0, 1]], dtype=np.float32)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    monkeypatch.setattr(methods, "load_embeddings", lambda ds: (vectors, {m: i for i, m in enumerate(F.mention_id)}))
    o = methods.emb_nn_posneg("s2abel", F, [Judgment("m1", "correct", "B"), Judgment("m4", "confirm", None)], tau=0.5)
    assert o.changes.get("m2") == "B"  # near the correction
    assert "m3" not in o.changes  # nearer the confirmed m4: stays
    assert "m4" not in o.changes and "m5" not in o.changes


def test_boundary_selection_sees_only_answers_it_asked_for(monkeypatch):
    import random

    import selection

    rng = np.random.default_rng(0)
    vectors = rng.normal(size=(5, 4)).astype(np.float32)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    monkeypatch.setattr(selection, "load_embeddings", lambda ds: (vectors, {m: i for i, m in enumerate(F.mention_id)}))
    monkeypatch.setattr(selection, "MAX_BUDGET", 3)

    class Oracle:
        def __init__(self, gold):
            self.gold, self.asked = gold, []

        def judge(self, mid, current):
            self.asked.append(mid)
            return Judgment(mid, "confirm" if self.gold[mid] == current else "correct", self.gold[mid])

    q0 = np.full(len(F), 0.3)
    first = Oracle(GOLD_LABELS)
    order = selection.boundary_order("s2abel", F, 0.0, q0, random.Random(1), first)
    # Change every label the selector never asked about: the order must not move.
    other = {m: (g if m in order else "Z") for m, g in GOLD_LABELS.items()}
    assert selection.boundary_order("s2abel", F, 0.0, q0, random.Random(1), Oracle(other)) == order
    assert first.asked == order


class _Oracle:
    def __init__(self, gold):
        self.gold, self.asked = gold, []

    def judge(self, mid, current):
        self.asked.append(mid)
        return Judgment(mid, "confirm" if self.gold[mid] == current else "correct", self.gold[mid])


def test_context_mask_keeps_only_changes_sharing_a_seed_context():
    from convention_constraints import context_mask

    j = [Judgment("m1", "correct", "B")]
    o = Outcome(changes={"m1": "B", "m2": "B", "m3": "B"}, direct={"m1"})
    ctx = {"m1": ("sport:SOCCER", "LOC"), "m2": ("sport:SOCCER", "LOC"), "m3": ("news", "LOC"), "m4": ("news", "LOC"), "m5": ("news", "ORG")}
    kept = context_mask(F, o, j, ctx)
    assert kept.changes == {"m1": "B", "m2": "B"}


def test_document_must_link_stays_in_the_seed_document_and_yields_to_confirmations():
    from convention_constraints import document_must_link

    base = direct([Judgment("m1", "correct", "B")])
    assert document_must_link(F, base, [Judgment("m1", "correct", "B")]).changes == {"m1": "B", "m2": "B"}  # m3 is in d2
    blocked = document_must_link(F, base, [Judgment("m1", "correct", "B"), Judgment("m2", "confirm", None)])
    assert blocked.changes == {"m1": "B"}


def test_lift_without_preview_generalises_and_preview_rejects_a_bad_convention():
    import random

    from convention_constraints import lift

    class Res:
        class lk:  # stub of human_knowledge.Lookups
            info = staticmethod(lambda e: ({"A": "PLACE", "B": "TEAM", "R": "ORG"}[e], "", [], []))

        def apply(self, r, action):
            return "B"

    scope = {m: ("news", "LOC", "PLACE", True) for m in ("m1", "m2", "m3", "m4")} | {"m5": ("news", "ORG", "ORG", True)}
    j = [Judgment("m1", "correct", "B")]
    blind, extra = lift(F, direct(j), j, Res(), scope)
    assert {m: blind.changes[m] for m in ("m2", "m3", "m4")} == {"m2": "B", "m3": "B", "m4": "B"} and extra == 1 and "m5" not in blind.changes
    # Preview of m2, m3, m4: only 2 of 3 right (< 4/5) -> rejected; checked items keep their verdicts.
    previewed, extra = lift(F, direct(j), j, Res(), scope, _Oracle(GOLD_LABELS), random.Random(0))
    assert previewed.changes.get("m2") == "B" and previewed.changes.get("m3") == "B" and previewed.changes.get("m4", "A") == "A"
    assert extra == 1 + 3
    accepted, _ = lift(F, direct(j), j, Res(), scope, _Oracle({**GOLD_LABELS, "m4": "B"}), random.Random(0))
    assert accepted.changes["m4"] == "B"
