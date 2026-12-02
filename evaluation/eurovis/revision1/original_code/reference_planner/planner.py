"""Deterministic reference-aware repair planning.

Given a case (occurrences with a working label, competing reference labels and AI predictions)
and the active human decisions, compute for every occurrence what would happen and why:
changed, retained, blocked, conflicting or unresolved. Pure: no database, no network, no model
calls; the same inputs always give the same plan (and fingerprint), whatever order the decisions
are listed in and whatever their ids are. Nothing is committed.

Resolution, per occurrence:
1. Scope membership of every active decision (surface restriction, exclusions, and for `similar`
   scopes the nearest-seed rule with counterexamples as stopping evidence).
2. Each in-scope decision's prescription: a label, unresolved (deferral, missing target, no
   reference label, no source), or no opinion (e.g. a NIL policy on a linked mention).
3. `forbid_label` constraints: the most specific constraint forbidding a prescribed label
   decides. If it is more specific than the prescribing decision it blocks that prescription
   (a context constraint stops a corpus policy). If the prescribing decision is at least as
   specific, the two human decisions contradict each other; the prescription stays a candidate
   at its own level, marked as contradicted.
4. The most specific scope level among the candidates wins (annotation > document > subgroup =
   similar > corpus). Every decision at that level must ask for the same thing (the same label,
   the same missing target, or "unresolved"); otherwise, or if one of them is contradicted by a
   constraint, the outcome is conflicting and nothing is chosen. Less specific decisions that
   would have changed the label are recorded as blocked.
5. A working label that a constraint forbids is never kept silently: unless a decision assigns a
   permitted label, the occurrence is unresolved.

Terminology: `current` is the working annotation under repair (the case's `working_reference`
label), not an AI prediction; predictions and other references are evidence (see
TECHNICAL_DESIGN.md, "What current means").
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, replace

from app.annotations.grouping import normalize_surface

from .schemas import Blocked, Case, Condition, Decision, Label, Occurrence, Outcome, Plan
from .sources import condition_text, context_text

# Bump when resolution semantics change, so fingerprints of earlier previews no longer match.
PLANNER_VERSION = "2"
LEVEL = {"annotation": 4, "document": 3, "subgroup": 2, "similar": 2, "corpus": 1}
STOPWORDS = frozenset(
    "the and for that with from this were was are has have had its not but his her they their said "
    "will would which been into than after over about also more who all one two new".split()
)

Membership = dict[str, dict[str, tuple[str, str]]]  # decision id -> occurrence id -> (status, detail)


class PlanningError(ValueError):
    """A decision refers to something the case does not contain, or its scope reaches nothing."""


@dataclass(frozen=True)
class _Prescription:
    decision: Decision
    level: int
    label: Label | None  # None: leaves the occurrence unresolved without a target
    reason: str
    unresolved: bool = False
    contradicted_by: tuple[str, ...] = ()

    def key(self) -> str:
        """What this decision asks for here; decisions at the winning level must agree on it."""
        return self.label.key() if self.label is not None else "unresolved"


def context_tokens(occurrence: Occurrence) -> frozenset[str]:
    """Content words of the occurrence's context, whatever its medium (sources.context_text)."""
    text = context_text(occurrence).lower()
    return frozenset(t for t in re.findall(r"[a-z0-9]+", text) if len(t) > 2 and t not in STOPWORDS)


def jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    return len(a & b) / len(a | b) if a or b else 0.0


def _holds(condition: Condition, occurrence: Occurrence) -> bool:
    value = {
        "context": condition_text(occurrence),
        "document_title": occurrence.document_title,
        "surface": occurrence.surface,
        "ner": occurrence.features.get("ner", ""),
        "feature": occurrence.features.get(condition.key or "", ""),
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
        negatives = sorted(((jaccard(mine, tokens[c]), c) for c in scope.counterexample_ids), key=lambda x: (-x[0], x[1]))
        if negatives and negatives[0][0] >= positive:
            return "stopped", f"nearer counterexample {negatives[0][1]} ({negatives[0][0]:.2f} ≥ {positive:.2f})"
    return "in", ""


def memberships(case: Case, decisions: list[Decision]) -> Membership:
    tokens = {o.id: context_tokens(o) for o in case.occurrences}
    return {d.id: {o.id: _membership(d, o, tokens) for o in case.occurrences} for d in decisions}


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
        label = _source_label(occurrence, decision.reference or "")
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
        if decision.label is None:  # excluded by the schema; kept explicit for type narrowing
            raise PlanningError(f"decision {decision.id} has no label")
        if decision.label.kind == "missing":
            return make(decision.label, "target missing from the KB; needs an entity before it can be applied", True)
        return make(decision.label, "explicit label")
    if decision.kind == "confirm_current":
        return make(current, "confirmed: the working label is right here (counterexample)")
    if decision.kind == "defer":
        return make(None, "deferred by the reviewer", True)
    return None  # forbid_label constrains, it never prescribes


def validate_decisions(case: Case, decisions: list[Decision]) -> None:
    """Reject decisions that name things the case lacks or whose scope would silently reach nothing."""
    ids = {o.id for o in case.occurrences}
    documents = {o.document_id for o in case.occurrences}
    sources = set(case.references) | {p.source for o in case.occurrences for p in o.predictions}
    surfaces = {normalize_surface(o.surface) for o in case.occurrences}
    by_id = {o.id: o for o in case.occurrences}
    for d in decisions:
        scope = d.scope
        unknown = (set(scope.occurrence_ids) | set(scope.positive_ids) | set(scope.counterexample_ids)
                   | set(d.exclude_ids)) - ids
        if unknown:
            raise PlanningError(f"decision {d.id} refers to unknown occurrences {sorted(unknown)}")
        if set(scope.document_ids) - documents:
            raise PlanningError(f"decision {d.id} refers to unknown documents {sorted(set(scope.document_ids) - documents)}")
        if d.kind == "select_reference" and d.reference not in sources:
            raise PlanningError(f"decision {d.id} selects unknown source {d.reference!r}")
        if set(d.sources) - sources:
            raise PlanningError(f"decision {d.id} names unknown sources {sorted(set(d.sources) - sources)}")
        if scope.kind != "annotation" and not scope.cross_surface:
            surface = normalize_surface(scope.surface or "")
            if surface not in surfaces:
                raise PlanningError(f"decision {d.id}: no mention in this case has the surface {scope.surface!r}")
            off = sorted(i for i in [*scope.positive_ids, *scope.counterexample_ids]
                         if normalize_surface(by_id[i].surface) != surface)
            if off:
                raise PlanningError(f"decision {d.id}: seeds {off} are not mentions of {scope.surface!r}")
    for d, reach in zip(decisions, memberships(case, decisions).values(), strict=True):
        if all(status == "out" for status, _ in reach.values()):
            raise PlanningError(f"decision {d.id}: its scope contains no mention of this case")


def _warnings(case: Case, decisions: list[Decision], members: Membership) -> list[str]:
    warnings = []
    for d in decisions:
        reach = members[d.id]
        outside = sorted(i for i in d.exclude_ids if reach[i][0] == "out")
        if outside:
            warnings.append(f"{d.id}: exceptions {outside} are outside its scope and have no effect")
        if reach and all(status != "in" for status, _ in reach.values()):
            warnings.append(f"{d.id}: every mention in its scope is excluded or stopped; it has no effect")
        elif d.kind == "nil_policy" and not any(
                reach[o.id][0] == "in" and case.current(o).kind == "nil" for o in case.occurrences):
            warnings.append(f"{d.id}: no mention in its scope is currently NIL; the NIL policy has no effect")
        if d.kind == "select_reference" and d.scope.kind == "corpus" and d.exclude_ids:
            warnings.append(f"{d.id}: corpus authority with {len(d.exclude_ids)} occurrence-specific exception(s)")
    return warnings


def fingerprint(case: Case, decisions: list[Decision]) -> str:
    """Identifies a plan's inputs: planner semantics, the case content and the decision versions."""
    case_digest = hashlib.sha256(case.model_dump_json().encode()).hexdigest()
    body = json.dumps([PLANNER_VERSION, case.id, case_digest,
                       sorted((d.id, d.version, d.model_dump_json(exclude={"created_at"})) for d in decisions)])
    return hashlib.sha256(body.encode()).hexdigest()[:16]


def plan(case: Case, decisions: list[Decision]) -> Plan:
    active = sorted((d for d in decisions if d.status == "active"), key=lambda d: d.id)
    validate_decisions(case, active)
    members = memberships(case, active)
    prescribing = [d for d in active if d.kind != "forbid_label"]
    forbidding = [d for d in active if d.kind == "forbid_label"]
    outcomes = [_resolve(case, o, prescribing, forbidding, members) for o in case.occurrences]
    counts = {status: 0 for status in ("changed", "retained", "blocked", "conflicting", "unresolved")}
    for outcome in outcomes:
        counts[outcome.status] += 1
    scope_members = {d.id: {s: sorted(oid for oid, (status, _) in members[d.id].items() if status == s)
                            for s in ("in", "excluded", "stopped")} for d in active}
    reach = {d: {s: len(ids) for s, ids in sets.items()} for d, sets in scope_members.items()}
    return Plan(case_id=case.id, decisions={d.id: d.version for d in active}, counts=counts, outcomes=outcomes,
                reach=reach, scope_members=scope_members, warnings=_warnings(case, active, members),
                fingerprint=fingerprint(case, active))


def _resolve(case: Case, occurrence: Occurrence, prescribing: list[Decision], forbidding: list[Decision],
             members: Membership) -> Outcome:
    current = case.current(occurrence)
    dispute = {name: label for name, label in occurrence.references.items() if label.key() != current.key()}
    dispute |= {p.source: p.label for p in occurrence.predictions if p.label.key() != current.key()}
    blocked: list[Blocked] = []
    candidates: list[_Prescription] = []
    forbids = [(d, LEVEL[d.scope.kind]) for d in forbidding if members[d.id][occurrence.id][0] == "in"]

    def forbidding_label(label: Label) -> list[tuple[Decision, int]]:
        """Constraints in force here that forbid `label`, most specific first (then by id)."""
        return sorted(((f, lvl) for f, lvl in forbids if f.label is not None and f.label.key() == label.key()),
                      key=lambda x: (-x[1], x[0].id))

    for decision in prescribing:
        member, detail = members[decision.id][occurrence.id]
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
        constraints = forbidding_label(prescription.label) if prescription.label is not None else []
        if constraints and constraints[0][1] > prescription.level:
            strongest = [f for f, lvl in constraints if lvl == constraints[0][1]]
            blocked.append(Blocked(decision_id=decision.id, would_assign=prescription.label, by="constraint",
                                   detail="; ".join(f"{f.id} ({f.scope.kind}): {f.rationale}" for f in strongest)))
            continue
        if constraints:  # every matching constraint is equally or less specific than this decision
            prescription = replace(prescription, contradicted_by=tuple(sorted(f.id for f, _ in constraints)))
        candidates.append(prescription)

    current_forbidden = forbidding_label(current)

    def keep(reason: str, decided_by: list[str]) -> Outcome:
        if current_forbidden:
            forbid = current_forbidden[0][0]
            return Outcome(occurrence_id=occurrence.id, status="unresolved", current=current, proposed=None,
                           reason=f"the working label is forbidden here by {forbid.id}; choose a permitted label",
                           decided_by=decided_by, blocked=blocked, dispute=dispute)
        changing = [b for b in blocked if b.would_assign.key() != current.key()]
        return Outcome(occurrence_id=occurrence.id, status="blocked" if changing else "retained", current=current,
                       proposed=current, reason=("every decision that would change it is blocked" if changing and not decided_by
                                                 else reason), decided_by=decided_by, blocked=blocked, dispute=dispute)

    if not candidates:
        return keep("no decision applies", [])
    top = max(p.level for p in candidates)
    winners = sorted((p for p in candidates if p.level == top), key=lambda p: p.decision.id)
    decided_by = [p.decision.id for p in winners]
    kinds = {p.decision.kind for p in winners}
    by = "counterexample" if "confirm_current" in kinds else "deferral" if "defer" in kinds else "more_specific_decision"
    for loser in candidates:
        if loser.level < top and loser.label is not None and loser.label.key() != current.key() \
                and loser.key() not in {w.key() for w in winners}:
            blocked.append(Blocked(decision_id=loser.decision.id, would_assign=loser.label, by=by,
                                   detail=f"overridden by {', '.join(decided_by)} ({winners[0].decision.scope.kind})"))

    disagree = len({p.key() for p in winners}) > 1
    contradicted = [p for p in winners if p.contradicted_by]
    if disagree or contradicted:
        reasons = []
        if disagree:
            reasons.append("decisions at the same scope level disagree")
        if contradicted:
            reasons.append("a decision assigns a label that a constraint of the same or a broader scope forbids")
        return Outcome(occurrence_id=occurrence.id, status="conflicting", current=current, proposed=None,
                       reason="; ".join(reasons),
                       conflicting=[{"decision_id": p.decision.id, "proposed": p.label.model_dump() if p.label else None,
                                     "reason": p.reason, **({"contradicted_by": list(p.contradicted_by)}
                                                            if p.contradicted_by else {})}
                                    for p in winners],
                       blocked=blocked, decided_by=decided_by, dispute=dispute)
    winner = winners[0]
    reason = "; ".join(dict.fromkeys(p.reason for p in winners))
    if winner.unresolved or winner.label is None:
        return Outcome(occurrence_id=occurrence.id, status="unresolved", current=current, proposed=winner.label,
                       reason=reason, decided_by=decided_by, blocked=blocked, dispute=dispute)
    if winner.label.key() == current.key():
        return keep(reason, decided_by)
    return Outcome(occurrence_id=occurrence.id, status="changed", current=current, proposed=winner.label,
                   reason=reason, decided_by=decided_by, blocked=blocked, dispute=dispute)
