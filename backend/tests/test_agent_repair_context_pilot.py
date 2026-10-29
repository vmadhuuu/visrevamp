import inspect
import json

from app.evaluation import agent_repair_context_pilot as pilot


def test_payload_builder_never_reads_reference_labels():
    # Reference labels enter through _gold() only; the payload builder must not call it.
    source = inspect.getsource(pilot.build_payloads)
    assert "_gold" not in source and "ground_truth" not in source and "accepted" not in source
    assert set(pilot.PAYLOAD_FIELDS_C2) - set(pilot.PAYLOAD_FIELDS_C1) == {"source_context"}
    # Sampling strata names are reference-derived and must not be part of any payload section.
    assert "stratum" not in pilot.PAYLOAD_FIELDS_C2


def test_semtab_rule_handles_nil_and_accepted_ids():
    linked = {"nil": False, "accepted": ["Q1", "Q2"]}
    nil = {"nil": True, "accepted": []}
    assert pilot._correct("http://www.wikidata.org/entity/Q2", linked)
    assert not pilot._correct("Q3", linked)
    assert not pilot._correct("NIL", linked)
    assert pilot._correct("NIL", nil)
    assert not pilot._correct("Q1", nil)


def _row(decision, entity=None, validation=None, grasp="Q1"):
    return {"grasp_qid": grasp, "final": {"decision": decision, "entity_id": entity} if decision else None, "validation": validation or {}}


def test_abstain_and_invalid_outputs_keep_the_original_annotation():
    assert pilot.applied_annotation(_row("abstain")) == ("Q1", "abstain")
    assert pilot.applied_annotation(_row(None)) == ("Q1", "error_retained")
    assert pilot.applied_annotation(_row("keep", "Q1")) == ("Q1", "keep")
    assert pilot.applied_annotation(_row("nil")) == ("NIL", "nil")
    valid = {"proposed_qid": "Q9", "exists_in_live_wikidata": True, "returned_by_a_tool": True}
    assert pilot.applied_annotation(_row("replace", "Q9", valid)) == ("Q9", "replace")
    # A QID that does not exist, or that no tool returned, is never applied.
    assert pilot.applied_annotation(_row("replace", "Q9", {**valid, "exists_in_live_wikidata": False}))[1] == "invalid_replace_retained"
    assert pilot.applied_annotation(_row("replace", "Q9", {**valid, "returned_by_a_tool": False}))[1] == "invalid_replace_retained"
    assert pilot.applied_annotation(_row("abstain", grasp=None)) == ("NIL", "abstain")


def test_metrics_count_fixes_breaks_and_change_precision():
    rows = [
        {"grasp_correct": False, "correct_after": True, "final_annotation": "Q2", "grasp_qid": "Q1", "decision": "replace", "applied": "replace", "gold_nil": False},
        {"grasp_correct": True, "correct_after": False, "final_annotation": "NIL", "grasp_qid": "Q1", "decision": "nil", "applied": "nil", "gold_nil": False},
        {"grasp_correct": True, "correct_after": True, "final_annotation": "Q1", "grasp_qid": "Q1", "decision": "abstain", "applied": "abstain", "gold_nil": False},
    ]
    m = pilot._metrics(rows)
    assert (m["fixed"], m["broken"], m["net"], m["proposed_changes"], m["change_precision"]) == (1, 1, 0, 2, 0.5)
    assert m["abstention_rate"] == round(1 / 3, 3)
    assert m["nil"]["nil_assigned_wrongly"] == 1


def test_price_uses_conservative_uncached_rate():
    prices = pilot.CONFIG["prices_per_million_usd"]
    usage = {"input_tokens": 1_000_000, "cached_input_tokens": 0, "output_tokens": 0}
    assert pilot._price(usage) == prices["cache_write_input"]
    assert json.loads(json.dumps(pilot.OUTPUT_SCHEMA))["properties"]["decision"]["enum"] == ["keep", "replace", "nil", "abstain"]
