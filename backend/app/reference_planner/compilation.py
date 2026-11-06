"""Compile an interpretation into a repair proposal, and assess every occurrence on separate axes.

Per occurrence the assessment keeps six things apart (none implies another):
1. applicability: in_scope | out_of_scope | indeterminate (a predicate's field is missing).
2. obligations: explicit, clause-level checks of the assessed label: a target was established, its
   type, each property constraint, on the entity's OWN Wikidata statements. passed | failed |
   indeterminate. Passing them is NOT semantic correctness.
3. evidence: sufficient | insufficient | contradictory, with provenance (the context fields read,
   the recorded KG statements and retrieval, and reviewer-visible human references, which can
   corroborate or contradict a proposal; AI sources are listed but never decide).
4. conflicts: with saved human decisions, approved exceptions, other authorized conventions.
5. semantic adjudication: never performed here (status not_performed); see eligibility.
6. eligibility for the proposed plan: eligible | needs_review | no_change | not_eligible |
   not_applicable, with every reason.

Precedence (docs/decisions.md 257). A compiled proposal is a draft; a saved human decision is an
authorized instruction. Using the planner's exact scope membership of the SAVED decisions:
- an occurrence any saved decision covers, excepts or stops is human-governed: the proposal is not
  eligible there, and the human decision's outcome stays (agreement is reported as no_change);
- saved decisions that conflict with each other stay an unresolved conflict; nothing is ordered;
- another authorized convention (approved interpretation) that applies to the same occurrence with
  a different or unknown target is an unresolved conflict; with the same target it is consistent.
Only eligible proposals become planner drafts (annotation scope, citing the convention). The preview
plans saved decisions plus those drafts and CHECKS that no other occurrence's outcome differs from
the saved plan (`precedence.preserved`). Nothing is saved, and no annotation changes.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, Field

from .interpretation import InterpretationBody, entity_refs, grounding, resolve, scope_of
from .kg import KG, KGUnavailable, year_of
from .planner import plan
from .schemas import Case, Decision, DecisionDraft, Label, Occurrence, Outcome, Plan, Scope

ObligationStatus = Literal["passed", "failed", "indeterminate"]
SEMANTIC_NOTE = ("No independent semantic adjudication was performed. Passing the encoded obligations does not establish "
                 "that the link is correct; a human reviewer decides that.")


class Applicability(BaseModel):
    status: Literal["in_scope", "out_of_scope", "indeterminate"]
    reasons: list[str] = Field(default_factory=list)


class Obligation(BaseModel):
    kind: Literal["target", "type", "constraint"]
    status: ObligationStatus
    clause: str = ""
    detail: str
    basis: Literal["context", "kg"]


class EvidenceItem(BaseModel):
    kind: Literal["context", "kg_statements", "kg_retrieval", "human_reference", "ai_source"]
    source: str
    detail: str
    stance: Literal["supports", "contradicts", "neutral", "missing"] = "neutral"


class Evidence(BaseModel):
    status: Literal["sufficient", "insufficient", "contradictory", "not_applicable"]
    items: list[EvidenceItem] = Field(default_factory=list)


class Conflict(BaseModel):
    kind: Literal["human_decision", "approved_exception", "human_conflict", "convention_overlap"]
    ids: list[str]
    detail: str
    resolution: Literal["human_decision_prevails", "unresolved", "consistent"]


class Semantic(BaseModel):
    status: Literal["not_performed"] = "not_performed"
    note: str = SEMANTIC_NOTE


class Eligibility(BaseModel):
    status: Literal["eligible", "needs_review", "no_change", "not_eligible", "not_applicable"]
    reasons: list[str] = Field(default_factory=list)


class Assessment(BaseModel):
    occurrence_id: str
    applicability: Applicability
    current: Label
    proposal: Label | None = None
    proposal_reason: str = ""
    retrieved: bool = False
    found: list[dict[str, str]] = Field(default_factory=list)
    # Which label the obligations were checked on: the proposal, the label a human decision keeps, or the current one.
    assessed: Literal["proposal", "human_decision", "current", "none"]
    assessed_label: Label | None = None
    obligations: list[Obligation] = Field(default_factory=list)
    obligations_status: Literal["passed", "failed", "indeterminate", "not_applicable"]
    evidence: Evidence
    conflicts: list[Conflict] = Field(default_factory=list)
    semantic: Semantic = Field(default_factory=Semantic)
    eligibility: Eligibility
    planner_status: str
    resulting: Label | None = None


class Evaluation(BaseModel):
    grounding: list[dict[str, Any]]
    entity_checks: list[dict[str, Any]]
    drafts: list[DecisionDraft]
    plan: Plan
    assessments: list[Assessment]
    precedence: dict[str, Any]
    summary: dict[str, Any]
    # Occurrences whose assessment needed a KG answer the KG could not give (a replay that did not
    # record it, or an unavailable service). Their results are not evidence of anything.
    kg_gaps: list[str] = Field(default_factory=list)


@dataclass
class OtherConvention:
    """Another authorized convention of the case with an approved interpretation; `kg` replays its
    latest compilation (None when it was never compiled, so its target is unknown)."""

    id: str
    body: InterpretationBody
    kg: KG | None


def _properties(body: InterpretationBody) -> list[str]:
    return sorted({"P31", *(p for c in body.target.constraints for p in c.properties)})


def _key(label: Label | None) -> str | None:
    return label.key() if label else None


def _label(entity_id: str, facts: dict[str, Any]) -> Label:
    known = facts.get(entity_id) or {}
    return Label(kind="entity", id=entity_id, title=(known.get("label") or entity_id)[:200],
                 description=(known.get("description") or None) and known["description"][:2000])


def _resulting(outcome: Outcome) -> Label | None:
    return outcome.proposed if outcome.status == "changed" else outcome.current if outcome.status in ("retained", "blocked") else None


def _initial_candidates(occurrence: Occurrence) -> set[str]:
    ids = {label.id for label in occurrence.references.values() if label.id}
    for prediction in occurrence.predictions:
        if prediction.label.id:
            ids.add(prediction.label.id)
        ids |= {(c.get("label") or {}).get("id") for c in prediction.candidates if (c.get("label") or {}).get("id")}
    return ids


def _target(body: InterpretationBody, values: list[tuple[Any, str]], current: Label, kg: KG) -> tuple[str | None, str, list[str]]:
    """The entity the target rule resolves to (exactly one KG match; the current link when it matches),
    or None with the reason (a missing value, no match, several matches, the KG unavailable)."""
    missing = [origin for value, origin in values if value is None]
    if missing:
        return None, "; ".join(missing), []
    resolved = [(c.properties, c.compare, value) for c, (value, _) in zip(body.target.constraints, values, strict=True)]
    try:
        found = kg.select([ref.id for ref in body.target.instance_of], resolved)
    except KGUnavailable as exc:
        return None, f"knowledge graph unavailable: {exc}", []
    if current.id in found:
        return current.id, "the current link satisfies the target rule", found
    if len(found) == 1:
        return found[0], "the only entity satisfying the target rule", found
    return None, ("no entity in the knowledge graph satisfies the target rule" if not found
                  else f"{len(found)} entities satisfy the target rule; none is chosen"), found


def _check(body: InterpretationBody, label: Label | None, values: list[tuple[Any, str]], facts: dict[str, Any]) -> list[Obligation]:
    """Clause-level obligations of a label, on the label's own statements."""
    if label is None:
        return []
    if label.kind != "entity" or not label.id:
        return [Obligation(kind="type", status="failed", basis="kg", clause=body.target.clause,
                           detail=f"the label is {label.kind.upper()}, but the convention's target is an entity")]
    own = facts.get(label.id)
    if own is None:
        return [Obligation(kind="type", status="indeterminate", basis="kg", clause=body.target.clause,
                           detail=f"no recorded statements for {label.id}")]
    claims: dict[str, list[str]] = own.get("claims", {})
    name = own.get("label") or label.id
    out: list[Obligation] = []
    if body.target.instance_of:
        wanted = {ref.id for ref in body.target.instance_of}
        types = set(claims.get("P31", []))
        status: ObligationStatus = "passed" if types & wanted else "failed" if types else "indeterminate"
        out.append(Obligation(kind="type", status=status, basis="kg", clause=body.target.clause,
                              detail=f"{name} is instance of {', '.join(sorted(types)) or 'nothing recorded'}; required one of "
                                     + ", ".join(f"{ref.label} ({ref.id})" for ref in body.target.instance_of)))
    for constraint, (value, origin) in zip(body.target.constraints, values, strict=True):
        props = "/".join(constraint.properties)
        have = [v for p in constraint.properties for v in claims.get(p, [])]
        if value is None:
            out.append(Obligation(kind="constraint", status="indeterminate", basis="context", clause=constraint.clause,
                                  detail=f"{props}: the required value cannot be established ({origin})"))
        elif not have:
            out.append(Obligation(kind="constraint", status="indeterminate", basis="kg", clause=constraint.clause,
                                  detail=f"{name} has no {props} statement; required {origin}"))
        else:
            if constraint.compare == "entity":
                ok, shown = value in have, have
            elif constraint.compare == "text":
                ok, shown = str(value).casefold() in {v.casefold() for v in have}, have
            else:
                ok, shown = value in {year_of(v) for v in have}, sorted({str(year_of(v)) for v in have})
            out.append(Obligation(kind="constraint", status="passed" if ok else "failed", basis="kg", clause=constraint.clause,
                                  detail=f"{name} {props} = {', '.join(map(str, shown[:4]))}; required {origin}"))
    return out


def _obligations_status(applicability: str, obligations: list[Obligation]) -> str:
    if applicability == "out_of_scope":
        return "not_applicable"
    if any(o.status == "failed" for o in obligations):
        return "failed"
    if applicability == "indeterminate" or not obligations or any(o.status == "indeterminate" for o in obligations):
        return "indeterminate"
    return "passed"


def evaluate(case: Case, convention_id: str, convention_text: str, body: InterpretationBody, kg: KG,
             saved: list[Decision], others: list[OtherConvention] | None = None) -> Evaluation:
    """The proposal and its assessment. With a RecordingKG over live Wikidata this is the compile
    step; with a ReplayKG over the compilation's snapshot it recomputes offline."""
    others = others or []
    active = [d for d in saved if d.status == "active"]
    saved_plan = plan(case, active)
    saved_outcomes = {o.occurrence_id: o for o in saved_plan.outcomes}
    props = _properties(body)
    refs = entity_refs(body)
    ref_facts = kg.facts([ref.id for ref in refs], ["P31"])
    entity_checks = [{"id": ref.id, "claimed": ref.label, "actual": (ref_facts.get(ref.id) or {}).get("label"),
                      "ok": (ref_facts.get(ref.id) or {}).get("label", "").casefold() == ref.label.casefold()} for ref in refs]
    kg_source = getattr(kg, "source", "the knowledge graph")

    scopes = {o.id: scope_of(body, o) for o in case.occurrences}
    values = {o.id: [resolve(c.value, o, case.current(o).id) for c in body.target.constraints] for o in case.occurrences}
    targets: dict[str, tuple[str | None, str, list[str]]] = {
        o.id: _target(body, values[o.id], case.current(o), kg) for o in case.occurrences if scopes[o.id][0] == "in"}

    gaps = {oid for oid, (_, reason, _) in targets.items() if reason.startswith("knowledge graph unavailable")}
    ids = {t for t, _, found in targets.values() if t} | {i for _, _, found in targets.values() for i in found}
    ids |= {case.current(o).id for o in case.occurrences if scopes[o.id][0] != "out" and case.current(o).id}
    ids |= {label.id for o in case.occurrences if scopes[o.id][0] != "out" and (label := _resulting(saved_outcomes[o.id])) and label.id}
    facts = kg.facts(sorted(i for i in ids if i), props)
    unrecorded = getattr(kg, "unrecorded", set())

    # Who governs each occurrence among the SAVED decisions (the planner's exact scope membership).
    governs: dict[str, list[str]] = defaultdict(list)
    excepts: dict[str, list[str]] = defaultdict(list)
    for decision_id, members in saved_plan.scope_members.items():
        for occurrence_id in members.get("in", []) + members.get("stopped", []):
            governs[occurrence_id].append(decision_id)
        for occurrence_id in members.get("excluded", []):
            excepts[occurrence_id].append(decision_id)
    citing = {d.id for d in active if d.convention_id == convention_id}

    assessments: list[Assessment] = []
    eligible: dict[str, str] = {}
    for occurrence in case.occurrences:
        oid, current = occurrence.id, case.current(occurrence)
        scope, scope_reasons = scopes[oid]
        applicability = Applicability(status={"in": "in_scope", "out": "out_of_scope", "unknown": "indeterminate"}[scope], reasons=scope_reasons)
        target, target_reason, found = targets.get(oid, (None, "", []))
        proposal = _label(target, facts) if target else None
        saved_outcome = saved_outcomes[oid]
        conflicts: list[Conflict] = []
        if scope != "out":
            if saved_outcome.status == "conflicting":
                conflicts.append(Conflict(kind="human_conflict", resolution="unresolved", ids=[c["decision_id"] for c in saved_outcome.conflicting],
                                          detail="saved human decisions contradict each other here; a human must settle it"))
            for decision_id in excepts.get(oid, []):
                conflicts.append(Conflict(kind="approved_exception", resolution="human_decision_prevails", ids=[decision_id],
                                          detail=(f"an approved exception to {decision_id}, which implements this convention" if decision_id in citing
                                                  else f"an approved exception to saved decision {decision_id}")))
            if governs.get(oid) and saved_outcome.status != "conflicting":
                kept = _resulting(saved_outcome)
                agree = proposal is not None and _key(kept) == _key(proposal)
                conflicts.append(Conflict(kind="human_decision", ids=governs[oid], resolution="consistent" if agree else "human_decision_prevails",
                                          detail=(f"saved decision {', '.join(governs[oid])} already gives the proposed target" if agree
                                                  else f"saved decision {', '.join(governs[oid])} governs it; the proposal does not override it")))
            if scope == "in":
                for other in others:
                    other_scope, _ = scope_of(other.body, occurrence)
                    if other_scope != "in":
                        continue
                    other_values = [resolve(c.value, occurrence, current.id) for c in other.body.target.constraints]
                    other_target = _target(other.body, other_values, current, other.kg)[0] if other.kg else None
                    if other_target is not None and other_target == target:
                        conflicts.append(Conflict(kind="convention_overlap", ids=[other.id], resolution="consistent",
                                                  detail=f"convention {other.id} also applies and resolves to the same target"))
                    else:
                        known = f"resolves to {other_target}" if other_target else "has no established target here (not compiled, or abstains)"
                        conflicts.append(Conflict(kind="convention_overlap", ids=[other.id], resolution="unresolved",
                                                  detail=f"convention {other.id} also applies and {known}; a human must decide which governs"))

        human = any(c.kind in ("human_decision", "approved_exception", "human_conflict") for c in conflicts)
        if scope == "out":
            assessed, assessed_label = "none", None
        elif human:
            assessed, assessed_label = "human_decision", _resulting(saved_outcome)
        elif proposal is not None:
            assessed, assessed_label = "proposal", proposal
        else:
            assessed, assessed_label = "current", current
        obligations: list[Obligation] = []
        if scope != "out":
            if target is None:
                missing_value = any(value is None for value, _ in values[oid])
                obligations.append(Obligation(kind="target", status="indeterminate", basis="context" if missing_value else "kg",
                                              clause=body.target.clause, detail=f"no target established: {target_reason or 'out of scope'}"))
            else:
                obligations.append(Obligation(kind="target", status="passed", basis="kg", clause=body.target.clause,
                                              detail=f"{proposal.title} ({target}): {target_reason}"))  # type: ignore[union-attr]
            obligations += _check(body, assessed_label, values[oid], facts)
        status = _obligations_status(applicability.status, obligations)

        # Evidence and its provenance; only reviewer-visible human references can contradict.
        items = [EvidenceItem(kind="context", source="the occurrence's context", detail=reason) for reason in scope_reasons]
        if scope != "out":
            if found:
                items.append(EvidenceItem(kind="kg_retrieval", source=f"{kg_source}, query service",
                                          detail="matches: " + ", ".join(f"{(facts.get(i) or {}).get('label', i)} ({i})" for i in found)))
            if assessed_label and assessed_label.id:
                items.append(EvidenceItem(kind="kg_statements", source=f"{kg_source}, entity statements",
                                          detail=f"statements of {assessed_label.id}", stance="supports" if assessed_label.id in facts else "missing"))
            for name, label in occurrence.references.items():
                if name == case.working_reference or assessed_label is None:
                    continue
                stance = "supports" if label.key() == assessed_label.key() else "contradicts"
                items.append(EvidenceItem(kind="human_reference", source=f"{name} ({case.references.get(name, 'human reference')})",
                                          detail=f"links {label.title or label.kind} ({label.id or label.kind})", stance=stance))
            for prediction in occurrence.predictions:
                if prediction.source == case.working_reference or assessed_label is None:
                    continue
                items.append(EvidenceItem(kind="ai_source", source=f"{prediction.source} (AI; never decides)",
                                          detail=f"links {prediction.label.title or prediction.label.kind}",
                                          stance="supports" if prediction.label.key() == assessed_label.key() else "contradicts"))
        changes = proposal is not None and proposal.key() != current.key()
        if scope == "out":
            evidence_status = "not_applicable"
        elif assessed == "proposal" and changes and any(i.kind == "human_reference" and i.stance == "contradicts" for i in items):
            evidence_status = "contradictory"
        elif status == "indeterminate" or target is None:
            evidence_status = "insufficient"
        else:
            evidence_status = "sufficient"
        evidence = Evidence(status=evidence_status, items=items)

        # Eligibility: every gate that fails is a reason; none is resolved by ordering.
        reasons: list[str] = []
        if scope == "out":
            eligibility = Eligibility(status="not_applicable", reasons=["the convention does not apply here"])
        else:
            if scope == "unknown":
                reasons.append("applicability cannot be established")
            reasons += [c.detail for c in conflicts if c.resolution != "consistent"]
            if target is None:
                reasons.append(f"no target established: {target_reason}")
            if status == "failed":
                reasons.append("an obligation fails: " + "; ".join(o.detail for o in obligations if o.status == "failed"))
            elif status == "indeterminate" and target is not None:
                reasons.append("an obligation is indeterminate: " + "; ".join(o.detail for o in obligations if o.status == "indeterminate"))
            agreeing_human = any(c.kind == "human_decision" and c.resolution == "consistent" for c in conflicts)
            if reasons:
                eligibility = Eligibility(status="not_eligible", reasons=reasons)
            elif not changes or agreeing_human:
                eligibility = Eligibility(status="no_change", reasons=["the annotation already has the proposed target"
                                                                        if not changes else "a saved decision already gives the proposed target"])
            elif evidence_status == "contradictory":
                eligibility = Eligibility(status="needs_review", reasons=[
                    "a reviewer-visible human reference links another entity: " + "; ".join(
                        f"{i.source}: {i.detail}" for i in items if i.kind == "human_reference" and i.stance == "contradicts")])
            else:
                eligibility = Eligibility(status="eligible", reasons=["in scope, every obligation passes, no human decision or other convention governs it"])
                eligible[oid] = target  # type: ignore[assignment]
        if unrecorded and scope != "out" and ((target and target in unrecorded) or (assessed_label and assessed_label.id in unrecorded)):
            gaps.add(oid)
        assessments.append(Assessment(
            occurrence_id=oid, applicability=applicability, current=current, proposal=proposal, proposal_reason=target_reason,
            retrieved=bool(target) and target not in _initial_candidates(occurrence),
            found=[{"id": i, "label": (facts.get(i) or {}).get("label", i)} for i in found],
            assessed=assessed, assessed_label=assessed_label, obligations=obligations, obligations_status=status,
            evidence=evidence, conflicts=conflicts, eligibility=eligibility, planner_status="", resulting=None))

    # The proposal: eligible occurrences only, one annotation-scope explicit_label per target.
    by_target: dict[str, list[str]] = defaultdict(list)
    for oid, target in eligible.items():
        by_target[target].append(oid)
    cite = f"Compiled from convention {convention_id}"
    drafts = [DecisionDraft(kind="explicit_label", label=_label(target, facts), scope=Scope(kind="annotation", occurrence_ids=members),
                            rationale=f"{cite}: {body.target.description}"[:2000], actor="compiler", convention_id=convention_id)
              for target, members in sorted(by_target.items())]
    compiled = [Decision(**draft.model_dump(), id=f"compiled-{index + 1}") for index, draft in enumerate(drafts)]
    planned = plan(case, active + compiled)

    # Precedence check: outside the eligible proposals, every outcome equals the saved plan's.
    changed_elsewhere = []
    for outcome in planned.outcomes:
        before = saved_outcomes[outcome.occurrence_id]
        if outcome.occurrence_id in eligible:
            ok = outcome.status == "changed" and _key(outcome.proposed) == f"entity:{eligible[outcome.occurrence_id]}"
        else:
            ok = (outcome.status, _key(outcome.proposed), sorted(outcome.decided_by)) == (before.status, _key(before.proposed), sorted(before.decided_by))
        if not ok:
            changed_elsewhere.append(outcome.occurrence_id)
    by_id = {o.occurrence_id: o for o in planned.outcomes}
    for item in assessments:
        item.planner_status = by_id[item.occurrence_id].status
        item.resulting = _resulting(by_id[item.occurrence_id])

    count = lambda values: dict(Counter(values))  # noqa: E731
    cross: dict[str, dict[str, int]] = defaultdict(dict)
    for a in assessments:
        cross[a.eligibility.status][a.obligations_status] = cross[a.eligibility.status].get(a.obligations_status, 0) + 1
    summary = {"occurrences": len(assessments),
               "applicability": count(a.applicability.status for a in assessments),
               "obligations": count(a.obligations_status for a in assessments),
               "evidence": count(a.evidence.status for a in assessments),
               "eligibility": count(a.eligibility.status for a in assessments),
               "conflicts": count(c.kind for a in assessments for c in a.conflicts if c.resolution != "consistent"),
               "by_eligibility": dict(cross),
               "proposed_changes": len(eligible),
               "retrieved": sum(a.retrieved for a in assessments if a.eligibility.status in ("eligible", "needs_review")),
               "semantic_adjudication": "not_performed",
               "ungrounded": sum(not g["grounded"] for g in grounding(body, convention_text)),
               "entity_mismatches": sum(not check["ok"] for check in entity_checks)}
    precedence = {"preserved": not changed_elsewhere, "changed_outside_proposal": changed_elsewhere,
                  "rule": "saved human decisions prevail; only eligible proposals are planned; nothing else may change"}
    return Evaluation(grounding=grounding(body, convention_text), entity_checks=entity_checks, drafts=drafts, plan=planned,
                      assessments=assessments, precedence=precedence, summary=summary, kg_gaps=sorted(gaps))
