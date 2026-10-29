"""Evaluate the AI Evidence Detective on recorded cases against the earlier rule-based generator.

Usage: .venv/bin/python scripts/evaluate_evidence_detective.py REQUEST_DIR OUT_DIR [--trials N]

REQUEST_DIR holds request JSON exactly as View 3 builds it (frontend `evidenceQuestionRequest`).
Each case is sent to the live model in fresh trials (the in-process cache is cleared), recording
the validated questions, validator rejections, regeneration and latency. The baseline is the
header-template generator that preceded LLM authoring (removed by decision 201), reproduced here
verbatim in logic so its outputs can be compared. Results are written as JSON plus a Markdown
summary. Nothing here is a benchmark score: it is a behaviour check on a handful of cases.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from app import evidence_questions as detective
from app.evidence_questions import EvidenceQuestionRequest


def _index(headers: list[str], *names: str) -> int | None:
    names = tuple(name.casefold() for name in names)
    return next((i for i, header in enumerate(headers) if header.strip().casefold() in names), None)


def _source(request: EvidenceQuestionRequest, index: int | None) -> str:
    return request.values[index].strip() if index is not None and index < len(request.values) else ""


def rule_based_questions(request: EvidenceQuestionRequest) -> list[dict[str, object]]:
    """The pre-LLM generator: fixed header templates (season, program/network, make, portrayal, constituency, jurisdiction)."""
    if len({candidate.id for candidate in request.candidates}) < 2:
        return []
    headers, target = request.headers, request.column_index
    if target < 0 or target >= len(request.values):
        return []
    out: list[dict[str, object]] = []
    season = _index(headers, "season", "year")
    if season is not None and season != target and _source(request, season)[:4].isdigit():
        years = [candidate.label.lstrip()[:4] for candidate in request.candidates]
        if any(year.isdigit() and year != _source(request, season)[:4] for year in years):
            out.append({"id": "season-convention", "question": f"Does “{request.surface_value}” denote the recurring entity or a specific season?", "source_indices": [season, target]})
    program, network = _index(headers, "program", "programme", "show"), _index(headers, "network", "broadcaster")
    if target == network and program is not None and _source(request, program):
        out.append({"id": "program-network", "question": f"Which candidate broadcaster aired “{_source(request, program)}”?", "source_indices": [program, target]})
    make = _index(headers, "make")
    descriptions = [candidate.description.casefold() for candidate in request.candidates]
    if target == make and any("brand" in d for d in descriptions) and any("company" in d for d in descriptions):
        out.append({"id": "make-convention", "question": f"Does Make “{request.surface_value}” denote a brand or manufacturer in this table?", "source_indices": [make]})
    actor, film, character = _index(headers, "actor"), _index(headers, "motion picture", "film", "movie"), _index(headers, "character")
    if target == character and actor is not None and film is not None and _source(request, actor) and _source(request, film):
        out.append({"id": "portrayal", "question": f"Who is portrayed as “{request.surface_value}” by {_source(request, actor)} in “{_source(request, film)}”?", "source_indices": [actor, film, target]})
    constituency, member = _index(headers, "constituency", "riding", "electoral district"), _index(headers, "member", "representative", "mp")
    if target == constituency and member is not None and _source(request, member):
        out.append({"id": "member-constituency", "question": f"Which constituency did {_source(request, member)} represent in this record?", "source_indices": [member, target]})
    target_header = headers[target].strip().casefold() if target < len(headers) else ""
    if target_header in {"", "party"} and any(term in d for d in descriptions for term in ("commune", "municipality", "electoral district", "parish")) and _source(request, 0):
        out.append({"id": "jurisdiction", "question": f"Which jurisdiction does “{request.surface_value}” in {_source(request, 0)}’s row refer to?", "source_indices": [target]})
    return out[:3]


def beyond_existing(question: detective.EvidenceQuestion, request: EvidenceQuestionRequest) -> bool:
    """True when the question reaches past the deterministic checks View 3 already shows."""
    compared = {check.source_field.casefold() for check in request.evidence_checks} | {check.source_value.casefold() for check in request.evidence_checks}
    cited = {request.headers[fact.column].casefold() for fact in question.source_facts if fact.column < len(request.headers)}
    return bool(question.missing_information) or question.verification == "needs_lookup" or bool(cited - compared)


def describe(question: detective.EvidenceQuestion, request: EvidenceQuestionRequest) -> dict[str, object]:
    return {
        "headline": question.headline, "kind": question.kind, "verification": question.verification,
        "cited_cells": [f"{request.headers[f.column] if f.column < len(request.headers) else f.column} = {request.values[f.column]} ({f.relevance})" for f in question.source_facts],
        "relation": question.relation, "missing_information": question.missing_information,
        "candidate_quotes": [f"{c.candidate_id}: {c.quote}" for c in question.candidate_clues], "compared": len(question.candidate_ids),
        "inspection": f"{question.inspection.kind}: {question.inspection.target}", "why": question.why,
        "beyond_existing_checks": beyond_existing(question, request),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("request_dir", type=Path)
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--trials", type=int, default=2)
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for path in sorted(args.request_dir.glob("*.json")):
        request = EvidenceQuestionRequest(**json.loads(path.read_text()))
        case = {"case": request.surface_value, "annotation_id": request.annotation_id, "candidates": len(request.candidates),
                "existing_checks": [check.label for check in request.evidence_checks], "baseline": rule_based_questions(request), "trials": []}
        for trial in range(args.trials):
            detective._cache.clear()
            started = time.perf_counter()
            response = detective.evidence_questions(request.model_copy(update={"annotation_id": f"{request.annotation_id}#eval{trial}"}))
            case["trials"].append({
                "mode": response.mode, "seconds": round(time.perf_counter() - started, 1), "regenerated": response.regenerated,
                "rejection_reasons": response.rejection_reasons, "questions": [describe(q, request) for q in response.questions],
            })
            print(f"{request.surface_value} trial {trial + 1}: {response.mode} · {len(response.questions)} question(s) · rejected {response.rejected}{' · regenerated' if response.regenerated else ''}")
        results.append(case)
    (args.out_dir / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1))
    lines = ["| Case | Trial | Mode | LLM primary question | Cited cells | Verification · inspect | Beyond existing checks | Rejected / retried | Rule-based baseline |", "|---|---|---|---|---|---|---|---|---|"]
    for case in results:
        baseline = "; ".join(str(q["question"]) for q in case["baseline"]) or "none"
        for number, trial in enumerate(case["trials"], 1):
            primary = trial["questions"][0] if trial["questions"] else None
            lines.append("| " + " | ".join([
                str(case["case"]), str(number), trial["mode"],
                f"{primary['headline']} ({primary['kind']}; relation “{primary['relation']}”)" if primary else "—",
                "<br>".join(primary["cited_cells"]) or (f"missing: {primary['missing_information']}" if primary else "—") if primary else "—",
                f"{primary['verification']} · {primary['inspection']}" if primary else "—",
                ("yes" if primary["beyond_existing_checks"] else "no") if primary else "—",
                f"{len(trial['rejection_reasons'])} / {'yes' if trial['regenerated'] else 'no'}",
                baseline if number == 1 else "″",
            ]).replace("\n", " ") + " |")
    (args.out_dir / "summary.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
