"""Example-driven convention authoring: an alternative way to write the SAME structured convention.

The reviewer marks real occurrences (a text mention in its passage, a table cell in its row) as
"applies", "does not apply" or "unsure". Nothing here is a second rule engine: examples only help
author the existing structures, a convention text (ConventionDraft) and its InterpretationBody,
which then follow the usual lifecycle (authorize the convention, approve the interpretation,
compile). This module provides:

- `scope_report`: per condition, which occurrences it matches and how the marked examples fare
  (the same `holds` / `scope_of` the compiler and verifier use; read-only, no KG, no provider);
- `suggest_scope`: a DETERMINISTIC suggestion of applies_when / outside_scope / exceptions from the
  examples (label-blind: it reads context fields only, never a link, reference, plan or gold). It is
  a suggestion the reviewer edits; it never authors a target (THEN), which the reviewer or the
  agent must state;
- `Example`: the provenance of each marked example, stored with the interpretation it produced.

A heuristic that separates the examples is not a calibrated confidence and is never shown as one.
"""

from __future__ import annotations

from collections import Counter
from typing import Literal

from pydantic import Field

from .interpretation import (
    CONTROL,
    FIELD_LIMIT,
    OPERAND,
    OccurrenceException,
    Predicate,
    describe,
    holds,
    read_field,
)
from .schemas import NAME, TEXT, Case, Occurrence, Strict

Judgment = Literal["applies", "does_not_apply", "unsure"]
MAX_EXAMPLES = 500


class Example(Strict):
    """One occurrence the reviewer marked, by its stable occurrence id (never a position), with where
    the mark was made (e.g. "View 3 list", "View 4 selection", "View 1 selection")."""

    occurrence_id: str = Field(min_length=1, max_length=NAME)
    judgment: Judgment
    origin: str = Field(default="", max_length=NAME)
    note: str = Field(default="", max_length=TEXT)


class ScopeDraft(Strict):
    """The scope part of an interpretation being authored (it may still lack a target)."""

    applies_when: list[Predicate] = Field(default_factory=list, max_length=12)
    outside_scope: list[Predicate] = Field(default_factory=list, max_length=12)
    exceptions: list[OccurrenceException] = Field(default_factory=list, max_length=200)
    examples: list[Example] = Field(default_factory=list, max_length=MAX_EXAMPLES)


def check_examples(examples: list[Example], case: Case) -> list[str]:
    """Why the examples cannot belong to this case (empty when they can)."""
    known = {o.id for o in case.occurrences}
    errors = [f"examples[{i}]: no occurrence {e.occurrence_id!r} in this case" for i, e in enumerate(examples) if e.occurrence_id not in known]
    repeated = [oid for oid, n in Counter(e.occurrence_id for e in examples).items() if n > 1]
    errors += [f"examples: {oid!r} is marked more than once" for oid in repeated]
    return errors


def _scope(draft: ScopeDraft, occurrence: Occurrence) -> Literal["in", "out", "unknown"]:
    """Exactly interpretation.scope_of's rule, over a draft that may have no target yet."""
    if any(e.occurrence_id == occurrence.id for e in draft.exceptions):
        return "out"
    unknown = False
    for predicate in draft.applies_when:
        result = holds(predicate, occurrence)
        if result is False:
            return "out"
        unknown |= result is None
    if any(holds(p, occurrence) for p in draft.outside_scope):
        return "out"
    return "unknown" if unknown else "in"


def _agreement(judgment: Judgment, scope: str) -> str:
    if judgment == "unsure" or scope == "unknown":
        return "undecided"
    return "agrees" if (scope == "in") == (judgment == "applies") else "disagrees"


def scope_report(case: Case, draft: ScopeDraft) -> dict[str, object]:
    """Per condition: the occurrences it matches (or cannot read) and the examples it keeps or loses;
    overall: the occurrences in scope and each example's agreement. Read-only and deterministic."""
    marked = {e.occurrence_id: e.judgment for e in draft.examples}

    def condition(element: str, predicate: Predicate) -> dict[str, object]:
        results = {o.id: holds(predicate, o) for o in case.occurrences}
        matched = [oid for oid, r in results.items() if r]
        counts = {j: {"match": 0, "miss": 0} for j in ("applies", "does_not_apply", "unsure")}
        for oid, judgment in marked.items():
            if results.get(oid) is not None:
                counts[judgment]["match" if results[oid] else "miss"] += 1
        return {"element": element, "text": describe(predicate), "matches": len(matched), "matched_ids": matched,
                "unreadable": sum(r is None for r in results.values()), "examples": counts}

    scopes = {o.id: _scope(draft, o) for o in case.occurrences}
    examples = [{"occurrence_id": e.occurrence_id, "judgment": e.judgment, "scope": scopes[e.occurrence_id],
                 "agreement": _agreement(e.judgment, scopes[e.occurrence_id])} for e in draft.examples if e.occurrence_id in scopes]
    return {
        "conditions": [condition(f"applies_when[{i}]", p) for i, p in enumerate(draft.applies_when)]
        + [condition(f"outside_scope[{i}]", p) for i, p in enumerate(draft.outside_scope)],
        "exceptions": [e.occurrence_id for e in draft.exceptions],
        "in_scope": [oid for oid, s in scopes.items() if s == "in"],
        "indeterminate": [oid for oid, s in scopes.items() if s == "unknown"],
        "occurrences": len(scopes),
        "examples": examples,
        "agreement": dict(Counter(item["agreement"] for item in examples)),
    }


# ---- deterministic suggestion -------------------------------------------------------------------

def _candidates(case: Case) -> list[tuple[str, str | None]]:
    """The label-free fields a scope condition may read in this case: its features, then the document
    title (text) and the surface. Row columns are offered to the reviewer in the editor, not guessed."""
    keys = sorted({key for o in case.occurrences for key in o.features})
    fields: list[tuple[str, str | None]] = [("feature", key) for key in keys]
    if case.medium != "table":
        fields.append(("document_title", None))
    fields.append(("surface", None))
    return fields


def _value(occurrence: Occurrence, field: str, key: str | None) -> str | None:
    value = read_field(occurrence, field, key)
    if value is None:
        return None
    value = " ".join(value[:FIELD_LIMIT].split())
    return value if value and len(value) <= OPERAND and not CONTROL.search(value) else None


def _membership(case: Case, ids: list[str], field: str, key: str | None) -> dict[str, str] | None:
    """casefolded value → the value as written, over `ids`; None when any of them cannot be read."""
    by_id = {o.id: o for o in case.occurrences}
    found: dict[str, str] = {}
    for oid in ids:
        value = _value(by_id[oid], field, key)
        if value is None:
            return None
        found.setdefault(value.casefold(), value)
    return found


def suggest_scope(case: Case, examples: list[Example]) -> dict[str, object]:
    """A scope that keeps every "applies" example and leaves out the "does not apply" ones, from the
    context fields alone. Prefers ONE condition that separates them with the fewest values; what it
    cannot separate becomes an outside-scope condition, then named exceptions. Each part says why."""
    positive = [e.occurrence_id for e in examples if e.judgment == "applies"]
    negative = [e.occurrence_id for e in examples if e.judgment == "does_not_apply"]
    if not positive:
        return {"applies_when": [], "outside_scope": [], "exceptions": [], "notes": ["Mark at least one occurrence as “applies”."]}
    by_id = {o.id: o for o in case.occurrences}
    notes: list[str] = []
    best: tuple[tuple[int, int, int], Predicate] | None = None
    for field, key in _candidates(case):
        values = _membership(case, positive, field, key)
        if values is None or len(values) > 40:
            continue
        predicate = Predicate(field=field, key=key, op="in", values=sorted(values.values()))  # type: ignore[arg-type]
        kept_negative = sum(bool(holds(predicate, by_id[oid])) for oid in negative)
        covered = sum(bool(holds(predicate, o)) for o in case.occurrences)
        # Fewest negatives kept, then fewest values (the most general shared trait), then widest coverage.
        rank = (kept_negative, len(values), -covered)
        if best is None or rank < best[0]:
            best = (rank, predicate)
    if best is None:
        return {"applies_when": [], "outside_scope": [], "exceptions": [],
                "notes": ["No context field is readable on every “applies” example; write the condition yourself."]}
    applies = best[1]
    notes.append(f"Every “applies” example has {describe(applies)}.")
    remaining = [oid for oid in negative if holds(applies, by_id[oid])]
    outside: list[Predicate] = []
    if remaining:
        positives_ok = None
        for field, key in _candidates(case):
            values = _membership(case, remaining, field, key)
            shared = _membership(case, positive, field, key)
            if values is None or shared is None or set(values) & set(shared) or len(values) > 40:
                continue
            candidate = Predicate(field=field, key=key, op="in", values=sorted(values.values()))  # type: ignore[arg-type]
            if positives_ok is None or len(values) < len(positives_ok.values):
                positives_ok = candidate
        if positives_ok is not None:
            outside.append(positives_ok)
            notes.append(f"The “does not apply” examples it still covered are left out where {describe(positives_ok)}.")
            remaining = [oid for oid in remaining if not holds(positives_ok, by_id[oid])]
    exceptions = [OccurrenceException(occurrence_id=oid, reason="marked “does not apply” as an example", origin="example")
                  for oid in remaining]
    if exceptions:
        notes.append(f"{len(exceptions)} “does not apply” example(s) share every context value with an “applies” example; "
                     "they are named exceptions, not a rule.")
    return {"applies_when": [applies.model_dump(mode="json")], "outside_scope": [p.model_dump(mode="json") for p in outside],
            "exceptions": [e.model_dump(mode="json") for e in exceptions], "notes": notes}


def example_prompt(case: Case, examples: list[Example], limit: int = 24) -> list[dict[str, object]]:
    """The examples as the compiler agent sees them: the judgment and the label-free context only."""
    from .sources import condition_text

    by_id = {o.id: o for o in case.occurrences}
    shown = [e for e in examples if e.judgment != "unsure"][:limit]
    return [{"judgment": e.judgment.replace("_", " "), "surface": by_id[e.occurrence_id].surface,
             "features": by_id[e.occurrence_id].features, "context": condition_text(by_id[e.occurrence_id])[:300]}
            for e in shown if e.occurrence_id in by_id]
