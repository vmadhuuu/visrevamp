"""EXPERIMENTAL: decision-sensitive human verification.

Given a proposed repair plan (the saved decisions plus View 3's draft), find a few questions whose
possible answers lead to materially different downstream repair outcomes, so that a limited amount
of human effort goes where it changes the most. Deterministic and explainable:

1. Candidate questions, each with two or three answers, and every answer an amendment View 3's
   form can express (so View 3 stays the only place decisions are authored):
   - scope: "how far does this intent reach?" Each alternative scope anchored on the mention the
     draft was authored on (this mention, its document/table, its value of a context feature,
     every mention of the text), against the draft's own scope;
   - exception: "does the change hold in this group?" Keep the current link for the draft's
     changed mentions in one container or feature group (the rest still change);
   - conflict: "should the draft yield to the saved decision it conflicts with?" Exceptions for the
     mentions where they conflict.
2. Counterfactual planning: every answer is planned in full; an answer's effect is the number of
   outcomes (status and proposed label) that differ from the proposed plan. A question's
   divergence is the largest such difference among its answers: how much the answer matters.
3. Ranking: a question is worth asking when its answer splits the decision's effect along a line the
   evidence draws. score = balance x (coherence + contrast + dispute), where, for the mentions an
   answer affects (A) against the draft's other changed mentions (R):
   - balance = min(|A|, max(|R|, 1)): splitting the effect matters more than undoing all of it
     ("only this mention?" against a 40-mention decision is one balanced mention, not 39);
   - coherence = the share of A that has A's most frequent current link;
   - contrast = 0.5 when A's most frequent current link differs from R's (a heterogeneous
     population: the AI already links these differently);
   - dispute = the share of A that a reviewer-visible source labels differently from the outcome.
   All observable; never gold, never a correctness estimate.

Answers are suggestions for the human to choose; choosing one only edits View 3's draft, which is
then previewed like any other edit. Nothing is saved or applied here.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from ..planner import plan
from ..schemas import Case, Condition, Decision, DecisionDraft, Occurrence, Outcome, Plan, Scope

DRAFT_ID = "draft-1"  # as the preview endpoint names a single draft
MIN_FEATURE_VALUES, MAX_FEATURE_VALUES = 2, 12  # as View 3's context groupings (governance/model.ts)
JUSTIFICATION = "(to be written by the reviewer)"


@dataclass
class Answer:
    id: str
    label: str
    amendment: dict[str, Any] | None  # None: keep the draft as it is
    draft: DecisionDraft
    plan: Plan | None = None
    changes: list[str] = field(default_factory=list)


@dataclass
class Question:
    id: str
    kind: str
    prompt: str
    reasons: list[str]
    examples: list[str]
    answers: list[Answer]
    affected: list[str]
    score: float = 0.0
    divergence: int = 0


def _key(outcome: Outcome) -> tuple[str, str]:
    return outcome.status, outcome.proposed.key() if outcome.proposed is not None else ""


def _decision(draft: DecisionDraft) -> Decision:
    return Decision(**draft.model_dump(), id=DRAFT_ID)


def _features(case: Case) -> list[str]:
    """Context features a View 3 group scope can use: 2-12 values, not one per occurrence."""
    values: dict[str, set[str]] = {}
    for o in case.occurrences:
        for name, value in o.features.items():
            values.setdefault(name, set()).add(value)
    return sorted(name for name, seen in values.items()
                  if MIN_FEATURE_VALUES <= len(seen) <= MAX_FEATURE_VALUES and len(seen) < len(case.occurrences))


def _scope_options(case: Case, anchor: Occurrence) -> list[tuple[str, dict[str, Any], Scope]]:
    """View 3's scope choices for the anchor mention, as (label, form amendment, planner scope)."""
    unit = "table" if case.medium == "table" else "document"
    options = [("only this mention", {"kind": "scope", "scope": "annotation"},
                Scope(kind="annotation", occurrence_ids=[anchor.id])),
               (f"this {unit}", {"kind": "scope", "scope": "document"},
                Scope(kind="document", document_ids=[anchor.document_id], surface=anchor.surface))]
    for name in _features(case):
        if anchor.features.get(name):
            options.append((f"{name.replace('_', ' ')} “{anchor.features[name]}”",
                            {"kind": "scope", "scope": "group", "grouping_key": f"feature:{name}"},
                            Scope(kind="subgroup", surface=anchor.surface,
                                  conditions=[Condition(field="feature", key=name, op="equals", value=anchor.features[name])])))
    options.append((f"every “{anchor.surface}”", {"kind": "scope", "scope": "corpus", "needs_justification": True},
                    Scope(kind="corpus", surface=anchor.surface, justification=JUSTIFICATION)))
    return options


def _same_scope(a: Scope, b: Scope) -> bool:
    keep = {"kind", "occurrence_ids", "document_ids", "conditions"}
    return a.model_dump(include=keep) == b.model_dump(include=keep)


def _evidence(case: Case, outcomes: dict[str, Outcome], ids: list[str], rest: list[str]) -> tuple[float, list[str]]:
    """coherence + contrast + dispute of the mentions an answer affects (see the module docstring)."""
    by_id = {o.id: o for o in case.occurrences}
    reasons: list[str] = []
    disputed = 0
    for oid in ids:
        o, outcome = by_id[oid], outcomes[oid]
        result = (outcome.proposed or outcome.current).key()
        said = [*(label.key() for name, label in o.references.items()),
                *(p.label.key() for p in o.predictions if p.source != case.working_reference)]
        disputed += any(key != result for key in said)
    if disputed:
        reasons.append(f"{disputed} of {len(ids)} are labelled differently by another source")
    mine = Counter(outcomes[oid].current.key() for oid in ids)
    top, top_count = mine.most_common(1)[0]
    coherence = top_count / len(ids)
    theirs = Counter(outcomes[oid].current.key() for oid in rest)
    contrast = 0.5 if theirs and top != theirs.most_common(1)[0][0] else 0.0
    if contrast:
        current = next(outcomes[oid].current for oid in ids if outcomes[oid].current.key() == top)
        reasons.append(f"{top_count} of {len(ids)} currently link {current.title or current.id or 'NIL'}, "
                       "unlike most of the other changed mentions")
    return coherence + contrast + disputed / len(ids), reasons


def verification_questions(case: Case, saved: list[Decision], draft: DecisionDraft, anchor_id: str,
                           limit: int = 3) -> dict[str, Any]:
    """The `limit` most decision-sensitive questions about `draft` (see the module docstring)."""
    anchor = next(o for o in case.occurrences if o.id == anchor_id)
    base = plan(case, [*saved, _decision(draft)])
    outcomes = {o.occurrence_id: o for o in base.outcomes}
    changed = [oid for oid, o in outcomes.items() if o.status == "changed" and DRAFT_ID in o.decided_by]
    questions: list[Question] = []

    # Scope: how far does the intent reach?
    options = _scope_options(case, anchor)
    current = next((label for label, _, scope in options if _same_scope(scope, draft.scope)), None)
    keep = Answer("keep", f"Keep: {current}" if current else "Keep the draft's scope", None, draft)
    for label, amendment, scope in options:
        if current == label:
            continue
        alternative = draft.model_copy(update={"scope": scope, "exclude_ids": [i for i in draft.exclude_ids if i != anchor.id]})
        questions.append(Question(
            id=f"scope:{label}", kind="scope", prompt=f"Should this decision apply to {label}?",
            reasons=[], examples=[], affected=[],
            answers=[keep, Answer("widen", f"Yes: {label}", amendment, alternative)]))

    # Exceptions: does the change hold in each group of the changed mentions?
    if len(changed) >= 2:
        groups: dict[tuple[str, str], list[str]] = {}
        by_id = {o.id: o for o in case.occurrences}
        unit = "table" if case.medium == "table" else "document"
        for oid in changed:
            o = by_id[oid]
            groups.setdefault((unit, o.document_title or o.document_id), []).append(oid)
            for name in _features(case):
                if o.features.get(name):
                    groups.setdefault((name.replace("_", " "), o.features[name]), []).append(oid)
        seen: set[tuple[str, ...]] = set()
        for (name, value), ids in sorted(groups.items()):
            if len(ids) == len(changed) or tuple(ids) in seen:
                continue  # all of them: that is not an exception but the whole decision
            seen.add(tuple(ids))
            alternative = draft.model_copy(update={"exclude_ids": sorted({*draft.exclude_ids, *ids})})
            questions.append(Question(
                id=f"exception:{name}:{value}", kind="exception",
                prompt=f"Does the change hold for the {len(ids)} in {name} “{value}”?", reasons=[], examples=[], affected=ids,
                answers=[Answer("holds", "Yes, change them", None, draft),
                         Answer("except", "No, keep their current link", {"kind": "exceptions", "add": ids}, alternative)]))

    # Conflicts with saved decisions: should the draft yield where they meet?
    conflicting = [oid for oid, o in outcomes.items() if o.status == "conflicting" and DRAFT_ID in o.decided_by]
    if conflicting and draft.scope.kind != "annotation":
        others = sorted({d for oid in conflicting for d in outcomes[oid].decided_by if d != DRAFT_ID})
        alternative = draft.model_copy(update={"exclude_ids": sorted({*draft.exclude_ids, *conflicting})})
        questions.append(Question(
            id="conflict", kind="conflict",
            prompt=f"The draft conflicts with saved {', '.join(others)} on {len(conflicting)}. Should the saved decision govern there?",
            reasons=[], examples=[], affected=conflicting,
            answers=[Answer("conflict", "No, leave them in conflict", None, draft),
                     Answer("yield", "Yes, make them exceptions to the draft", {"kind": "exceptions", "add": conflicting}, alternative)]))

    # Counterfactual planning and ranking.
    ranked = []
    for q in questions:
        for answer in q.answers:
            if answer.amendment is None:
                answer.plan, answer.changes = base, []
                continue
            try:
                answer.plan = plan(case, [*saved, _decision(answer.draft)])
            except ValueError:  # e.g. a scope that would reach nothing: not a real alternative
                answer.plan = None
                continue
            after = {o.occurrence_id: o for o in answer.plan.outcomes}
            answer.changes = sorted(oid for oid in outcomes if _key(after[oid]) != _key(outcomes[oid]))
        q.answers = [a for a in q.answers if a.plan is not None]
        q.divergence = max((len(a.changes) for a in q.answers), default=0)
        if len(q.answers) < 2 or q.divergence == 0:
            continue
        affected = sorted({oid for a in q.answers for oid in a.changes})
        rest = [oid for oid in changed if oid not in affected]
        evidence, reasons = _evidence(case, outcomes, affected, rest)
        q.affected, q.score = affected, min(len(affected), max(len(rest), 1)) * evidence
        q.reasons = [f"answering changes {q.divergence} outcome{'s' if q.divergence != 1 else ''}", *reasons]
        # Contrasting examples: one mention the answer changes, and one changed mention it leaves alone.
        q.examples = [affected[0], *([rest[0]] if rest else [])]
        ranked.append(q)
    ranked.sort(key=lambda q: (-q.score, ["conflict", "exception", "scope"].index(q.kind), q.id))
    # Questions that split the same mentions ask the same thing: keep the first.
    distinct, splits = [], set()
    for q in ranked:
        if frozenset(q.affected) not in splits:
            splits.add(frozenset(q.affected))
            distinct.append(q)
    return {
        "experimental": True,
        "anchor_id": anchor.id,
        "base_counts": base.counts,
        "questions": [{
            "id": q.id, "kind": q.kind, "prompt": q.prompt, "reasons": q.reasons, "examples": q.examples,
            "divergence": q.divergence, "score": round(q.score, 3), "affected": q.affected,
            "answers": [{"id": a.id, "label": a.label, "amendment": a.amendment, "changes": a.changes,
                         "counts": a.plan.counts if a.plan else None} for a in q.answers],
        } for q in distinct[:limit]],
        "considered": len(questions),
    }

