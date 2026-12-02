"""Focused validation of intent-grounded contextual repair inference on real cases (live model, live Wikidata).

For each scenario (a human sentence on a real population):
1. P1: the compiler agent interprets the sentence (live), with its Wikidata relation check;
2. the SCRIPT-ONLY pipeline: the deterministic compile of that reading (recorded Wikidata answers);
3. the CONTEXTUAL pipeline: the same reading with P2a → verified KG candidates → P2b on the in-scope
   occurrences (live model, answers recorded by dependency key);
4. a post-hoc comparison of both pipelines' proposals with the dataset's WITHHELD gold (offline
   evaluation only: gold never reaches inference, retrieval, selection or refinement).

Writes, per case: the agent's reading (tests/fixtures/conventions/contextual/<case>.json, labelled as
agent output), the recorded Wikidata answers merged into tests/fixtures/kg/<case>.json, the recorded
model answers (tests/fixtures/contextual/<case>.json) so tests and the browser walkthrough replay real
answers offline, and a report (docs/reference-planner/contextual-validation.json and .md).

Run (backend venv, network, OPENAI key): .venv/bin/python -I scripts/contextual_validation.py [case ...]
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.core.config import get_settings  # noqa: E402
from app.evaluation.reference_gold import load_gold  # noqa: E402
from app.reference_planner import compiler  # noqa: E402
from app.reference_planner.cases import load_case  # noqa: E402
from app.reference_planner.compilation import evaluate  # noqa: E402
from app.reference_planner.contextual import OpenAIProvider, RecordingProvider  # noqa: E402
from app.reference_planner.interpretation import InterpretationBody  # noqa: E402
from app.reference_planner.interpretations import contextual_stage, convention_text  # noqa: E402
from app.reference_planner.kg import (  # noqa: E402
    ChainKG,
    RecordingKG,
    ReplayKG,
    WikidataKG,
    merge_snapshot,
)

FIXTURES = BACKEND / "tests" / "fixtures"
DOCS = BACKEND.parent / "docs" / "reference-planner"

# The human sentences (View 3's one sentence), on real populations. Each names the research case it tests.
SCENARIOS: dict[str, dict] = {
    "reddit-el-he": {
        "cases": ["A (context-dependent target)"],
        "convention": {"statement": "A personal pronoun “he” links to the person it refers to in the comment or its thread; when the referent cannot be established, leave it unlinked.",
                       "applies_when": "the pronoun he", "granularity": "the person (a human)", "authority": "", "exceptions": ""}},
    "reddit-el-money": {
        "cases": ["A (context-dependent applicability)", "E (regression of the money scenario)"],
        "convention": {"statement": "“money” links to the United States dollar when it refers to US currency; money in general, the concept, stays as it is.",
                       "applies_when": "a mention of money", "granularity": "the currency, not money in general", "authority": "", "exceptions": "money in general"}},
    "reddit-el-people": {
        "cases": ["D (zero repairs: the actual reason)"],
        "convention": {"statement": "The generic plural “people” links to people (Wikidata Q2472587); a specific people, nation or group is not covered.",
                       "applies_when": "the generic plural people", "granularity": "the generic sense, not a specific people", "authority": "", "exceptions": "a specific people, nation or group"}},
    "biodivtab-actinobacteria": {
        "cases": ["E (regression of a BioDivTab scenario)"],
        "convention": json.loads((FIXTURES / "conventions" / "biodivtab-actinobacteria.json").read_text())["convention"],
        "reviewer_body": json.loads((FIXTURES / "conventions" / "biodivtab-actinobacteria.json").read_text())["interpretation"]},
}


def gold_label(gold: dict, oid: str) -> tuple[str | None, str]:
    """The withheld gold's label key for an occurrence (majority reference when the dataset has one, else the
    panel's single vote), and how it was derived. Offline evaluation only."""
    refs = gold["labels"].get(oid, {})
    if refs:
        return next(iter(refs.values())).key(), "reference"
    panel = gold["panels"].get(oid)
    if panel is not None:
        votes = sorted(panel.votes, key=lambda v: -v.annotators)
        return votes[0].label.key(), f"panel {votes[0].annotators}/{panel.size}"
    return None, "none"


def score(result, case, gold) -> dict:
    """Proposals and abstentions against the withheld gold (post hoc). Counts, never a calibrated accuracy."""
    out = {"proposed": 0, "proposed_agree": 0, "proposed_disagree": 0, "proposed_unknown": 0, "abstained_in_scope": 0,
           "abstained_where_baseline_wrong": 0, "abstained_where_baseline_right": 0, "no_change": 0, "does_not_apply": 0}
    rows = []
    for a in result.assessments:
        if a.applicability.status == "out_of_scope":
            continue
        key, how = gold_label(gold, a.occurrence_id)
        current = case.current(next(o for o in case.occurrences if o.id == a.occurrence_id)).key()
        row = {"id": a.occurrence_id, "eligibility": a.eligibility.status, "current": current, "proposal": a.proposal.key() if a.proposal else None,
               "gold": key, "gold_from": how, "contextual": a.contextual.status if a.contextual else None,
               "selection": a.contextual.selection if a.contextual else None, "reason": a.eligibility.reasons[0][:160] if a.eligibility.reasons else ""}
        if a.eligibility.status == "eligible":
            out["proposed"] += 1
            if key is None:
                out["proposed_unknown"] += 1
            elif a.proposal and a.proposal.key() == key:
                out["proposed_agree"] += 1
            else:
                out["proposed_disagree"] += 1
        elif a.eligibility.status == "no_change":
            out["no_change"] += 1
        elif a.eligibility.status == "not_applicable":
            out["does_not_apply"] += 1
        else:
            out["abstained_in_scope"] += 1
            if key is not None:
                out["abstained_where_baseline_wrong" if current != key else "abstained_where_baseline_right"] += 1
        rows.append(row)
    return {"counts": out, "rows": rows}


def main() -> None:
    only = set(sys.argv[1:])
    settings = get_settings()
    if not settings.openai_api_key:
        raise SystemExit("OPENAI_API_KEY is not set")
    from openai import OpenAI

    client = OpenAI(api_key=settings.openai_api_key, timeout=180, max_retries=1)
    model = settings.convention_compiler_model or settings.openai_validation_model
    report: dict = {"run_at": datetime.now(UTC).isoformat(timespec="seconds"), "model": model, "wikidata": "live", "scenarios": {}}
    (FIXTURES / "contextual").mkdir(exist_ok=True)
    (FIXTURES / "conventions" / "contextual").mkdir(exist_ok=True)
    for case_id, scenario in SCENARIOS.items():
        if only and case_id not in only:
            continue
        case = load_case(case_id)
        text = convention_text(scenario["convention"])
        live = WikidataKG()
        kg_path = FIXTURES / "kg" / f"{case_id}.json"
        earlier = json.loads(kg_path.read_text()) if kg_path.is_file() else None
        kg = RecordingKG(ChainKG(ReplayKG(earlier), live) if earlier else live)
        print(f"== {case_id}: {scenario['convention']['statement']}", flush=True)
        entry: dict = {"cases": scenario["cases"], "convention": scenario["convention"], "occurrences": len(case.occurrences)}
        # 1. P1 (live), unless the scenario keeps a reviewer-authored reading (the BioDivTab regression).
        if "reviewer_body" in scenario:
            body, proposer = InterpretationBody.model_validate(scenario["reviewer_body"]), {"kind": "reviewer"}
        else:
            body, proposer = compiler.propose(case, scenario["convention"], text, client=client, kg=live)
            (FIXTURES / "conventions" / "contextual" / f"{case_id}.json").write_text(json.dumps({
                "_note": f"AGENT-PROPOSED reading ({model}, {report['run_at'][:10]}) of the sentence below, kept as recorded for tests and the browser walkthrough; not reviewer-authored.",
                "case_id": case_id, "convention": scenario["convention"], "interpretation": body.model_dump(mode="json"), "proposed_by": proposer}, indent=1, ensure_ascii=False) + "\n")
        entry["reading"] = body.model_dump(mode="json")
        entry["proposed_by"] = proposer
        print("  P1:", json.dumps({"target": entry["reading"]["target"], "semantic_requirements": entry["reading"].get("semantic_requirements", []),
                                    "unsupported": proposer.get("unsupported")}, ensure_ascii=False)[:600], flush=True)
        # 2. script-only
        plain = evaluate(case, "validation", text, body, kg, [])
        entry["script_only"] = {"summary": {k: plain.summary[k] for k in ("applicability", "eligibility", "proposed_changes", "why_no_repairs")}}
        print("  script-only:", entry["script_only"]["summary"], flush=True)
        # 3. contextual (live model, recorded)
        provider = RecordingProvider(OpenAIProvider(client, model), FIXTURES / "contextual" / f"{case_id}.json")
        results, run = contextual_stage(case_id, scenario["convention"], body, kg, provider, "", requested=True)
        contextual = evaluate(case, "validation", text, body, kg, [], contextual=results, contextual_run=run)
        entry["contextual"] = {"run": run.model_dump(mode="json"),
                               "summary": {k: contextual.summary[k] for k in ("applicability", "eligibility", "proposed_changes", "contextual", "why_no_repairs")},
                               "per_occurrence": {oid: {"status": r.status, "meaning": r.meaning, "evidence": r.evidence, "unverified": r.unverified_evidence,
                                                        "candidates": [f"{c.label} ({c.id}; {'/'.join(c.sources)})" for c in r.candidates],
                                                        "selection": r.selection, "selected": r.selected, "selection_reason": r.selection_reason,
                                                        "selection_evidence": r.selection_evidence, "retrieval": r.retrieval} for oid, r in results.items()}}
        print("  contextual:", entry["contextual"]["summary"], "run:", run.model_dump(mode="json"), flush=True)
        # 4. post hoc, offline: both pipelines against the withheld gold.
        try:
            gold = load_gold(case_id)
            entry["against_withheld_gold"] = {"note": "offline evaluation only; gold never used during inference",
                                              "script_only": score(plain, case, gold), "contextual": score(contextual, case, gold)}
            print("  gold (script-only):", entry["against_withheld_gold"]["script_only"]["counts"])
            print("  gold (contextual): ", entry["against_withheld_gold"]["contextual"]["counts"], flush=True)
        except KeyError:
            entry["against_withheld_gold"] = {"note": "no withheld gold file for this case"}
        # persist the KG answers (merged into the case's recorded fixture)
        snapshot = kg.snapshot()
        merged = earlier or {"source": snapshot["source"], "selects": {}, "searches": {}, "facts": {}, "fetched": {}}
        merge_snapshot(merged, snapshot)
        if earlier is not None and "fetched" not in earlier:  # a legacy snapshot stays legacy: every pinned entity stands for every property
            merged.pop("fetched", None)
        merged["retrieved_at"] = report["run_at"][:10]
        merged.setdefault("recorded_by", "backend/scripts/record_compilation_kg.py; backend/scripts/contextual_validation.py")
        kg_path.write_text(json.dumps(merged, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
        report["scenarios"][case_id] = entry
    DOCS.mkdir(parents=True, exist_ok=True)
    out = DOCS / "contextual-validation.json"
    existing = json.loads(out.read_text()) if out.is_file() else {"scenarios": {}}
    existing.update({k: v for k, v in report.items() if k != "scenarios"})
    existing["scenarios"].update(report["scenarios"])
    out.write_text(json.dumps(existing, indent=1, ensure_ascii=False) + "\n")
    print("wrote", out)
    print(Counter(e["contextual"]["run"]["status"] for e in existing["scenarios"].values()))


if __name__ == "__main__":
    main()
