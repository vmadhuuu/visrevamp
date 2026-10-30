"""Deterministic reference-aware repair planning.

Given a case (occurrences with a working label, competing reference labels and AI predictions)
and the active human decisions, compute for every occurrence what would happen and why:
changed, retained, blocked, conflicting or unresolved. Pure: no database, no network, no model
calls; the same inputs always give the same plan (and fingerprint). Nothing is committed.

Resolution, per occurrence:
1. Scope membership of every active decision (surface restriction, exclusions, and for `similar`
   scopes the nearest-seed rule with counterexamples as stopping evidence).
2. Each in-scope decision's prescription: assign a label, leave unresolved (deferral, missing
   target, no reference label, no source), or no opinion (e.g. a NIL policy on a linked mention).
3. `forbid_label` decisions block prescriptions of that label in their scope when the constraint
   is more specific than the prescribing decision (e.g. a context constraint stops a corpus
   policy). A prescription at least as specific as the constraint contradicts it; that is
   reported as conflicting, never resolved silently. A working label that a constraint forbids
   is never kept silently: unless a decision assigns a permitted label it becomes unresolved.
4. The most specific scope level wins (annotation > document > subgroup = similar > corpus).
   Disagreement among decisions at that level is reported as conflicting. Less specific
   decisions that would have changed the label are recorded as blocked.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass

from app.annotations.grouping import normalize_surface

from .schemas import Blocked, Case, Condition, Decision, Label, Occurrence, Outcome, Plan

LEVEL = {"annotation": 4, "document": 3, "subgroup": 2, "similar": 2, "corpus": 1}
STOPWORDS = frozenset(
    "the and for that with from this were was are has have had its not but his her they their said "
    "will would which been into than after over about also more who all one two new".split()
)


class PlanningError(ValueError):
    """A decision refers to something the case does not contain."""


@dataclass(frozen=True)
class _Prescription:
    decision: Decision
    level: int
    label: Label | None  # None: leaves the occurrence unresolved
    reason: str
    unresolved: bool = False

    def key(self) -> str:
        return f"unresolved:{self.reason}" if self.unresolved and self.label is None else (
            ("unresolved-" if self.unresolved else "") + self.label.key())


def context_tokens(occurrence: Occurrence) -> frozenset[str]:
    text = f"{occurrence.context.get('left', '')} {occurrence.context.get('right', '')}".lower()
    return frozenset(t for t in re.findall(r"[a-z0-9]+", text) if len(t) > 2 and t not in STOPWORDS)


def jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    return len(a & b) / len(a | b) if a or b else 0.0


def _holds(condition: Condition, occurrence: Occurrence) -> bool:
    value = {
        "context": f"{occurrence.context.get('left', '')} {occurrence.surface} {occurrence.context.get('right', '')}",
        "document_title": occurrence.document_title,
        "surface": occurrence.surface,
        "ner": occurrence.features.get("ner", ""),
    }[condition.field].casefold()
    target = condition.value.casefold()
    if condition.op == "equals":
        return value.strip() == target.strip()
    return (target in value) == (condition.op == "contains")


def _membership(decision: Decision, occurrence: Occurrence, tokens: dict[str, frozenset[str]]) -> tuple[str, str]:
    """('in' | 'out' | 'excluded' | 'stopped', detail)."""
    scope = decision.scope
    if scope.kind != "annotation" and not scope.cross_surface:
        if normalize_surface(occurrence.surface) != normalize_surface(scope.surface or ""):
            return "out", "other surface"
    inside = {
        "annotation": lambda: occurrence.id in scope.occurrence_ids,
        "document": lambda: occurrence.document_id in scope.document_ids,
        "subgroup": lambda: all(_holds(c, occurrence) for c in scope.conditions),
        "corpus": lambda: True,
        "similar": lambda: True,
    }[scope.kind]()
    if not inside:
        return "out", "outside scope"
    if occurrence.id in decision.exclude_ids:
        return "excluded", "listed as an exception of this decision"
    if scope.kind == "similar" and occurrence.id not in scope.positive_ids:
        if occurrence.id in scope.counterexample_ids:
            return "stopped", f"is a counterexample of {decision.id}"
        mine = tokens[occurrence.id]
        positive = max(jaccard(mine, tokens[s]) for s in scope.positive_ids)
        if positive < scope.threshold:
            return "out", f"context similarity {positive:.2f} below {scope.threshold:.2f}"
        negatives = [(jaccard(mine, tokens[c]), c) for c in scope.counterexample_ids]
        nearest = max(negatives, default=(-1.0, ""))
        if nearest[0] >= positive:
            return "stopped", f"nearer counterexample {nearest[1]} ({nearest[0]:.2f} ≥ {positive:.2f})"
    return "in", ""


def _source_label(occurrence: Occurrence, source: str) -> Label | None:
    if source in occurrence.references:
        return occurrence.references[source]
    for prediction in occurrence.predictions:
        if prediction.source == source:
            return prediction.label
    return None


def _prescribe(decision: Decision, occurrence: Occurrence, current: Label) -> _Prescription | None:
    level = LEVEL[decision.scope.kind]

    def make(label: Label | None, reason: str, unresolved: bool = False) -> _Prescription:
        return _Prescription(decision, level, label, reason, unresolved)

    if decision.kind == "select_reference":
        label = occurrence.references.get(decision.reference or "")
        if label is None:
            return make(None, f"{decision.reference} has no annotation here", True)
        return make(label, f"authority: {decision.reference}")
    if decision.kind == "nil_policy":
        if current.kind != "nil":
            return None  # the policy only governs mentions that are currently NIL
        if decision.nil_policy == "keep_nil":
            return make(current, "NIL policy: keep NIL (KB snapshot)")
        for source in decision.sources:
            label = _source_label(occurrence, source)
            if label is not None and label.kind == "entity":
                return make(label, f"NIL policy: link the entity given by {source}")
        return make(None, "NIL policy: no listed source provides an entity", True)
    if decision.kind == "explicit_label":
        assert decision.label is not None
        if decision.label.kind == "missing":
            return make(decision.label, "target missing from the KB; needs an entity before it can be applied", True)
        return make(decision.label, "explicit label")
    if decision.kind == "confirm_current":
        return make(current, "confirmed: the working label is right here (counterexample)")
    if decision.kind == "defer":
        return make(None, "deferred by the reviewer", True)
    return None  # forbid_label constrains, it never prescribes


def validate_decisions(case: Case, decisions: list[Decision]) -> None:
    ids = {o.id for o in case.occurrences}
    documents = {o.document_id for o in case.occurrences}
    sources = set(case.references) | {p.source for o in case.occurrences for p in o.predictions}
    for d in decisions:
        unknown = (set(d.scope.occurrence_ids) | set(d.scope.positive_ids) | set(d.scope.counterexample_ids)
                   | set(d.exclude_ids)) - ids
        if unknown:
            raise PlanningError(f"decision {d.id} refers to unknown occurrences {sorted(unknown)}")
        if set(d.scope.document_ids) - documents:
            raise PlanningError(f"decision {d.id} refers to unknown documents {sorted(set(d.scope.document_ids) - documents)}")
        if d.kind == "select_reference" and d.reference not in case.references:
            raise PlanningError(f"decision {d.id} selects unknown reference {d.reference!r}")
        if set(d.sources) - sources:
            raise PlanningError(f"decision {d.id} names unknown sources {sorted(set(d.sources) - sources)}")


def fingerprint(case: Case, decisions: list[Decision]) -> str:
    body = json.dumps([case.id, sorted((d.id, d.version, d.model_dump_json(exclude={"created_at"})) for d in decisions)])
    return hashlib.sha256(body.encode()).hexdigest()[:16]


def plan(case: Case, decisions: list[Decision]) -> Plan:
    active = sorted((d for d in decisions if d.status == "active"), key=lambda d: d.id)
    validate_decisions(case, active)
    tokens = {o.id: context_tokens(o) for o in case.occurrences}
    prescribing = [d for d in active if d.kind != "forbid_label"]
    forbidding = [d for d in active if d.kind == "forbid_label"]
    outcomes: list[Outcome] = []
    warnings: list[str] = []
    for occurrence in case.occurrences:
        outcomes.append(_resolve(case, occurrence, prescribing, forbidding, tokens))
    counts = {status: 0 for status in ("changed", "retained", "blocked", "conflicting", "unresolved")}
    for outcome in outcomes:
        counts[outcome.status] += 1
    for d in active:
        if d.kind == "select_reference" and d.scope.kind == "corpus" and d.exclude_ids:
            warnings.append(f"{d.id}: corpus authority with {len(d.exclude_ids)} occurrence-specific exception(s)")
    return Plan(case_id=case.id, decisions={d.id: d.version for d in active}, counts=counts, outcomes=outcomes,
                warnings=warnings, fingerprint=fingerprint(case, active))


def _resolve(case: Case, occurrence: Occurrence, prescribing: list[Decision], forbidding: list[Decision],
             tokens: dict[str, frozenset[str]]) -> Outcome:
    current = case.current(occurrence)
    dispute = {name: label for name, label in occurrence.references.items() if label.key() != current.key()}
    dispute |= {p.source: p.label for p in occurrence.predictions if p.label.key() != current.key()}
    blocked: list[Blocked] = []
    candidates: list[_Prescription] = []
    forbids = [(d, LEVEL[d.scope.kind]) for d in forbidding if _membership(d, occurrence, tokens)[0] == "in"]
    contradictions: list[dict] = []
    for decision in prescribing:
        member, detail = _membership(decision, occurrence, tokens)
        if member == "out":
            continue
        prescription = _prescribe(decision, occurrence, current)
        if prescription is None:
            continue
        if member in ("excluded", "stopped"):
            if prescription.label is not None and prescription.label.key() != current.key():
                blocked.append(Blocked(decision_id=decision.id, would_assign=prescription.label,
                                       by="exclusion" if member == "excluded" else "counterexample", detail=detail))
            continue
        hit = next(((f, lvl) for f, lvl in forbids if prescription.label is not None
                    and f.label is not None and f.label.key() == prescription.label.key()), None)
        if hit:
            forbid, forbid_level = hit
            if forbid_level > prescription.level:  # a more specific constraint protects this context
                blocked.append(Blocked(decision_id=decision.id, would_assign=prescription.label, by="constraint",
                                       detail=f"{forbid.id}: {forbid.rationale}"))
            else:  # an equally or more specific decision asks for what a constraint forbids
                contradictions.append({"decision_id": decision.id, "proposed": prescription.label.model_dump(),
                                       "contradicted_by": forbid.id})
            continue
        candidates.append(prescription)

    if contradictions:
        return Outcome(occurrence_id=occurrence.id, status="conflicting", current=current, proposed=None,
                       reason="a decision assigns a label that an equally or more specific decision forbids",
                       conflicting=contradictions, blocked=blocked, dispute=dispute)
    # Keeping the working label is never silent when a constraint forbids that label here.
    current_forbidden = next((f for f, _ in forbids if f.label is not None and f.label.key() == current.key()), None)

    def keep(reason: str, decided_by: list[str]) -> Outcome:
        if current_forbidden is not None:
            return Outcome(occurrence_id=occurrence.id, status="unresolved", current=current, proposed=None,
                           reason=f"the working label is forbidden here by {current_forbidden.id}; choose a permitted label",
                           decided_by=decided_by, blocked=blocked, dispute=dispute)
        changing = [b for b in blocked if b.would_assign.key() != current.key()]
        return Outcome(occurrence_id=occurrence.id, status="blocked" if changing else "retained", current=current,
                       proposed=current, reason=("every decision that would change it is blocked" if changing and not decided_by
                                                 else reason), decided_by=decided_by, blocked=blocked, dispute=dispute)

    if not candidates:
        return keep("no decision applies", [])
    top = max(p.level for p in candidates)
    winners = [p for p in candidates if p.level == top]
    if len({p.key() for p in winners}) > 1:
        return Outcome(occurrence_id=occurrence.id, status="conflicting", current=current, proposed=None,
                       reason="decisions at the same scope level disagree",
                       conflicting=[{"decision_id": p.decision.id,
                                     "proposed": p.label.model_dump() if p.label else None, "reason": p.reason}
                                    for p in winners],
                       blocked=blocked, decided_by=[p.decision.id for p in winners], dispute=dispute)
    winner = winners[0]
    by = ("deferral" if winner.decision.kind == "defer" else
          "counterexample" if winner.decision.kind == "confirm_current" else "more_specific_decision")
    for loser in candidates:
        if loser.level < top and loser.label is not None and loser.key() != winner.key() \
                and loser.label.key() != current.key():
            blocked.append(Blocked(decision_id=loser.decision.id, would_assign=loser.label, by=by,
                                   detail=f"overridden by {winner.decision.id} ({winner.decision.scope.kind})"))
    decided_by = [p.decision.id for p in winners]
    if winner.unresolved:
        return Outcome(occurrence_id=occurrence.id, status="unresolved", current=current, proposed=winner.label,
                       reason=winner.reason, decided_by=decided_by, blocked=blocked, dispute=dispute)
    assert winner.label is not None
    if winner.label.key() == current.key():
        return keep(winner.reason, decided_by)
    return Outcome(occurrence_id=occurrence.id, status="changed", current=current, proposed=winner.label,
                   reason=winner.reason, decided_by=decided_by, blocked=blocked, dispute=dispute)
