"""Research-validity audit of the script-only versus contextual pipelines (offline, deterministic).

For each validation case, both pipelines are evaluated on the SAME convention text, the SAME reading, the SAME
pinned Wikidata snapshot (tests/fixtures/kg/<case>.json) and, for the contextual pipeline, the recorded model
answers (tests/fixtures/contextual/<case>.json); nothing reaches the network or a model. Every in-population
occurrence gets exactly one outcome class, so the counts of each pipeline sum to the population.

The withheld gold is read only here, after both pipelines ran, and only to report agreement: the held-out
benchmark reference (a majority label) is kept apart from a single annotator's vote, which is not gold.

`--live-described` additionally evaluates the earlier DESCRIBED reading of Reddit "people" (decision 279: the
target as "P31 = people", which the compiler produced before a target could be named) against live Wikidata,
records the answer into the case's KG fixture, and reports it with the rest (the 0-repair baseline).

Run: .venv/bin/python -I scripts/contextual_audit.py [--live-described]
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.evaluation.reference_gold import load_gold  # noqa: E402
from app.reference_planner import contextual  # noqa: E402
from app.reference_planner.cases import load_case  # noqa: E402
from app.reference_planner.compilation import evaluate  # noqa: E402
from app.reference_planner.contextual import ReplayProvider  # noqa: E402
from app.reference_planner.interpretation import InterpretationBody  # noqa: E402
from app.reference_planner.interpretations import contextual_stage, convention_text  # noqa: E402
from app.reference_planner.kg import RecordingKG, ReplayKG, WikidataKG, merge_snapshot  # noqa: E402

FIXTURES = BACKEND / "tests" / "fixtures"
OUT = BACKEND.parent / "docs" / "reference-planner" / "contextual-audit.json"
CASES = ["reddit-el-he", "reddit-el-money", "reddit-el-people", "biodivtab-actinobacteria"]
CLASSES = ["out_of_scope", "proposed_repair", "already_target", "context_does_not_apply", "needs_review",
           "abstain_context_uncertain", "abstain_no_candidate_selected", "abstain_no_target_resolved",
           "obligation_failed_or_indeterminate", "human_governed", "other"]
DESCRIBED_PEOPLE = {"description": "people, described by its type", "entity": None, "instance_of": [],
                    "constraints": [{"properties": ["P31"], "compare": "entity", "clause": "",
                                     "value": {"source": "literal", "entity": {"id": "Q2472587", "label": "people"}}}], "clause": ""}


def reading(case_id: str) -> tuple[dict, InterpretationBody]:
    path = FIXTURES / "conventions" / "contextual" / f"{case_id}.json"
    if not path.is_file():
        path = FIXTURES / "conventions" / f"{case_id}.json"
    spec = json.loads(path.read_text())
    return spec["convention"], InterpretationBody.model_validate(spec["interpretation"])


def classify(a) -> str:
    """One class per occurrence, from the planner's assessment (mutually exclusive, in this order)."""
    status, reasons = a.eligibility.status, " ".join(a.eligibility.reasons)
    if a.applicability.status == "out_of_scope":
        return "out_of_scope"
    if status == "eligible":
        return "proposed_repair"
    if status == "no_change":
        return "already_target"
    if status == "not_applicable":
        return "context_does_not_apply"
    if status == "needs_review":
        return "needs_review"
    if "human decision" in reasons or "exception to" in reasons:
        return "human_governed"
    if "uncertain in context" in reasons:
        return "abstain_context_uncertain"
    if "abstains in context" in reasons:
        return "abstain_no_candidate_selected"
    if "no target established" in reasons:
        return "abstain_no_target_resolved"
    if "obligation" in reasons:
        return "obligation_failed_or_indeterminate"
    return "other"


def inside_word(o) -> bool:
    """The span is part of a longer word in the source (a span-alignment artifact): the text right before or after it is a letter."""
    return bool(re.search(r"[A-Za-z]$", o.context.get("left", ""))) or bool(re.match(r"[A-Za-z]", o.context.get("right", "")))


def against_gold(case, results: dict[str, str], proposals: dict[str, str | None]) -> dict:
    """Post-hoc only. Held-out reference = the dataset's majority label; a lone annotator's vote is reported apart."""
    try:
        gold = load_gold(case.id)
    except KeyError:
        return {"note": "no withheld gold for this case"}
    out = {"held_out_reference": Counter(), "single_vote": Counter(), "no_label": 0, "rows": []}
    for o in case.occurrences:
        refs = gold["labels"].get(o.id, {})
        majority = next(iter(refs.values())).key() if refs else None
        panel = gold["panels"].get(o.id)
        vote = max(panel.votes, key=lambda v: v.annotators) if panel else None
        outcome, proposal = results[o.id], proposals.get(o.id)
        row = {"id": o.id, "outcome": outcome, "proposal": proposal, "current": case.current(o).key(), "majority": majority,
               "top_vote": vote.label.key() if vote else None, "top_vote_annotators": vote.annotators if vote else 0,
               "panel_size": panel.size if panel else 0, "span_inside_word": inside_word(o)}
        if majority is not None:
            bucket = out["held_out_reference"]
            final = proposal if outcome == "proposed_repair" else case.current(o).key()
            bucket[f"{outcome}: final {'agrees' if final == majority else 'disagrees'}"] += 1
        elif vote is not None:
            final = proposal if outcome == "proposed_repair" else None
            if final is not None:
                out["single_vote"][f"proposal {'agrees' if final == vote.label.key() else 'disagrees'} with a {vote.annotators}-of-{panel.size} vote"] += 1
        else:
            out["no_label"] += 1
        out["rows"].append(row)
    out["held_out_reference"] = dict(out["held_out_reference"])
    out["single_vote"] = dict(out["single_vote"])
    return out


def run(case_id: str, body: InterpretationBody, convention: dict, with_context: bool) -> tuple[dict, dict, object]:
    case = load_case(case_id)
    kg = ReplayKG.from_file(FIXTURES / "kg" / f"{case_id}.json")
    text = convention_text(convention)
    if not with_context:
        result = evaluate(case, "audit", text, body, kg, [])
        run_info = None
    else:
        contextual._CACHE.clear()
        provider = ReplayProvider(FIXTURES / "contextual" / f"{case_id}.json")
        results, run_info = contextual_stage(case_id, convention, body, kg, provider, "", requested=True)
        result = evaluate(case, "audit", text, body, kg, [], contextual=results, contextual_run=run_info)
    classes = {a.occurrence_id: classify(a) for a in result.assessments}
    proposals = {a.occurrence_id: a.proposal.key() if a.proposal else None for a in result.assessments}
    return classes, proposals, (result, run_info)


def live_described() -> None:
    """Record live Wikidata's answer for the earlier described 'people' reading into the case's KG fixture."""
    convention, body = reading("reddit-el-people")
    old = body.model_copy(update={"target": body.target.model_validate(DESCRIBED_PEOPLE)})
    path = FIXTURES / "kg" / "reddit-el-people.json"
    stored = json.loads(path.read_text())
    kg = RecordingKG(WikidataKG())
    evaluate(load_case("reddit-el-people"), "audit", convention_text(convention), old, kg, [])
    legacy = "fetched" not in stored
    merge_snapshot(stored, kg.snapshot())
    if legacy:
        stored.pop("fetched", None)
    path.write_text(json.dumps(stored, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    if "--live-described" in sys.argv:
        live_described()
    report: dict = {"note": "offline replay: identical convention, reading, Wikidata snapshot; recorded model answers; gold read only after inference", "cases": {}}
    for case_id in CASES:
        convention, body = reading(case_id)
        case = load_case(case_id)
        script, script_p, (script_result, _) = run(case_id, body, convention, False)
        ctx, ctx_p, (ctx_result, run_info) = run(case_id, body, convention, True)
        transitions = Counter(f"{script[o]} -> {ctx[o]}" for o in script)
        same_target = sum(1 for o in script if script[o] == ctx[o] == "proposed_repair" and script_p[o] == ctx_p[o])
        entry = {"occurrences": len(case.occurrences), "convention": convention["statement"],
                 "reading_target": body.target.model_dump(mode="json", exclude_none=True),
                 "script_only": {c: n for c, n in Counter(script.values()).items()},
                 "contextual": {c: n for c, n in Counter(ctx.values()).items()},
                 "transitions": dict(transitions), "both_propose_same_target": same_target,
                 "replay": {"unanswered": run_info.unanswered, "kg_gaps": run_info.kg_gaps, "calls_replayed": run_info.calls},
                 "gold_script_only": against_gold(case, script, script_p), "gold_contextual": against_gold(case, ctx, ctx_p)}
        assert sum(entry["script_only"].values()) == sum(entry["contextual"].values()) == len(case.occurrences)
        if case_id == "reddit-el-he":
            entry["span_inside_word"] = [o.id for o in case.occurrences if inside_word(o)]
        if case_id == "reddit-el-people":
            old = body.model_copy(update={"target": body.target.model_validate(DESCRIBED_PEOPLE)})
            try:
                described = evaluate(case, "audit", convention_text(convention), old, ReplayKG.from_file(FIXTURES / "kg" / "reddit-el-people.json"), [])
                entry["earlier_described_reading"] = {"target": DESCRIBED_PEOPLE, "classes": dict(Counter(classify(a) for a in described.assessments)),
                                                      "reasons": dict(Counter(a.proposal_reason for a in described.assessments if a.applicability.status != "out_of_scope"))}
            except Exception as exc:  # not recorded: run with --live-described
                entry["earlier_described_reading"] = {"not_recorded": str(exc)}
        report["cases"][case_id] = entry
        print(f"== {case_id} ({len(case.occurrences)})")
        print("   script-only:", entry["script_only"])
        print("   contextual: ", entry["contextual"], "| replay unanswered", run_info.unanswered, "kg gaps", run_info.kg_gaps)
        print("   transitions:", entry["transitions"])
        print("   held-out reference (script / contextual):", entry["gold_script_only"].get("held_out_reference"), "/", entry["gold_contextual"].get("held_out_reference"))
        print("   single-annotator votes (contextual proposals):", entry["gold_contextual"].get("single_vote"))
        if "earlier_described_reading" in entry:
            print("   earlier described reading:", json.dumps(entry["earlier_described_reading"], ensure_ascii=False)[:400])
        if "span_inside_word" in entry:
            print("   spans inside a longer word:", len(entry["span_inside_word"]))
    OUT.write_text(json.dumps(report, indent=1, ensure_ascii=False, default=str) + "\n")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
