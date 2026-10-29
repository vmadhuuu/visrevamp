"""Offline Phase 2 tests. Run: ../../backend/.venv/bin/pytest -q tests -p no:cacheprovider"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT.parent / "general_entity_link_repair" / "src"))

from policy import Policy, PolicyStore  # noqa: E402

SCHEMA = json.loads((ROOT / "policy_schema.json").read_text())


def _policy(**kw) -> Policy:
    base = dict(policy_id="p-test", version=1, category="metonymy", statement="A test rule statement.", applicable_context=["sports"],
                conflict_resolution="keep current link", source="explicit", approval_state="draft",
                provenance={"created_at": "2026-10-27T00:00:00Z", "author": "test"})
    return Policy(**(base | kw))


def test_pydantic_model_matches_json_schema():
    assert set(Policy.model_fields) == set(SCHEMA["properties"])
    required = {n for n, f in Policy.model_fields.items() if f.is_required()}
    assert required <= set(SCHEMA["required"])
    for field in ("category", "source", "approval_state"):
        enum = SCHEMA["properties"][field]["enum"]
        assert set(Policy.model_fields[field].annotation.__args__) == set(enum)


def test_policy_versions_are_immutable(tmp_path):
    store = PolicyStore(tmp_path)
    p = _policy()
    store.save(p)
    store.save(p)  # identical re-save is fine
    with pytest.raises(FileExistsError):
        store.save(p.model_copy(update={"statement": "A different statement."}))
    q = p.revise(author="tester", note="clarify", statement="A clarified rule statement.")
    store.save(q)
    assert store.latest("p-test").version == 2 and store.latest("p-test").provenance.parent_version == 1


def test_policy_can_span_many_populations_and_targets():
    p = _policy().with_consequences(["aida:1:1", "aida:2:5", "aida:9:0"], {"populations_affected": 3, "occurrences_changed": 3})
    assert len(p.affected_occurrence_ids) == 3 and p.consequence_summary.populations_affected == 3
    assert "{" not in _policy(statement="Use {braces} safely here.").prompt_text()


def test_frozen_policies_validate():
    for d in ("explicit_v2", "inferred_v2", "unresolved_v2"):
        if (ROOT / "policies" / d).exists():
            for p in PolicyStore(ROOT / "policies" / d).all_latest():
                assert p.provenance.author


def test_condition_prompts_share_base_verbatim():
    base = (ROOT.parent / "general_entity_link_repair" / "prompts" / "repair_v1.txt").read_text().rstrip()
    for c in "ABCDEX":
        path = ROOT / "prompts" / f"repair_{c}_v1.txt"
        if path.exists():
            assert path.read_text().startswith(base)


def test_no_evaluation_surface_leaks_into_prompts():
    pops_path = ROOT / "outputs" / "eval" / "populations.json"
    if not pops_path.exists():
        pytest.skip("evaluation populations not selected")
    keys = [p["population_key"] for p in json.loads(pops_path.read_text())["populations"]]
    allowed = {"yugoslavia"}  # only historical-state evidence in train; flagged as a seen surface
    for c in "ABCDE":
        text = (ROOT / "prompts" / f"repair_{c}_v1.txt").read_text().lower()
        leaked = {k for k in keys if re.search(r"\b" + re.escape(k) + r"\b", text)} - allowed
        assert not leaked, (c, leaked)


def test_rule_pattern_classifier():
    from build_policies import pattern

    assert pattern("SYDNEY 1996-08-22 [[SYDNEY]] 1996-08-22 text") in ("dateline", "other")
    assert pattern("[[NEW YORK]] 1996-08-23 Results") == "dateline"
    assert pattern("Sven Teutenberg ( [[Germany]] ) U.S. Postal") == "parenthetical"
    assert pattern("[[Austria]] beat Scotland 4-0") == "match"
    assert pattern("Scores : [[Pakistan]] 225-5 innings closed") == "score"
    assert pattern("former [[Italian]] international Carlo Ancelotti") == "affiliation"
