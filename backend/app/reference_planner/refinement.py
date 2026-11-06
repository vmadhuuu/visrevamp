"""Consequence-driven steering: challenge a compiled outcome, propose a refinement, preview it.

A reviewer selects occurrences in View 4 and CHALLENGES their compiled outcome:
- outside_scope: the convention should not govern them. The refinement is an occurrence exception
  or a declarative scope restriction (an outside_scope predicate) in the STRUCTURED interpretation.
- wrong_target: the convention applies but the target is wrong. The refinement is a reviewer's
  per-occurrence decision (explicit_label), never a convention change; the compiler agent does not
  re-link single occurrences, which the suggestions say.
- insufficient_evidence: the refinement withholds the proposal (a per-occurrence defer decision),
  or leaves the challenge open; missing evidence is never treated as a wrong target.

A challenge keeps its source occurrences, the convention and interpretation versions and the pinned
compilation it was raised on, the original per-occurrence proposals, the reviewer's feedback and the
proposed action (versioned; it is resolved as authorized when the amended interpretation version is
approved or the decision is saved in View 3, or withdrawn).

suggestions(): candidate actions. Scope restrictions are derived only from label-free context the
selected occurrences SHARE (a feature value, a row value, the words just before or after), each
with the exact occurrences it would exclude; a suggestion is never authorized and never inferred
from spatial proximity in View 4.

what_if(): a non-destructive preview. The baseline is the current interpretation version planned
with the saved decisions over a pinned compilation's recorded KG answers; the candidate is the same
with the refined body and/or the drafted decisions (treated as saved, so human precedence holds).
Every per-occurrence difference is computed by compilation.evaluate; when the candidate needs a KG
answer the snapshot does not hold, the preview says it is incomplete instead of guessing. Nothing
is written.
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ReferenceChallenge, ReferenceChallengeVersion, ReferenceCompilation

from .cases import load_case
from .compilation import Assessment, Evaluation
from .interpretation import (
    WORD,
    InterpretationBody,
    OccurrenceException,
    Predicate,
    describe,
    holds,
    read_field,
    validate_for_case,
)
from .interpretations import STORE as INTERPRETATIONS
from .interpretations import InvalidInterpretationError, evaluate_version
from .kg import ReplayKG
from .ledger import DecisionConflictError, DecisionNotFoundError
from .planner import PlanningError
from .schemas import NAME, TEXT, Decision, DecisionDraft, Strict
from .versioned import VersionedStore

STORE = VersionedStore(ReferenceChallenge, ReferenceChallengeVersion, "challenge_id", "challenge", "chl")
Kind = Literal["outside_scope", "wrong_target", "insufficient_evidence"]
SUGGESTIONS = 4


class ChallengeRequest(Strict):
    kind: Kind
    occurrence_ids: list[str] = Field(min_length=1, max_length=200)
    feedback: str = Field(default="", max_length=TEXT)
    compilation_id: str | None = Field(default=None, max_length=NAME)
    actor: str = Field(default="reviewer", min_length=1, max_length=NAME)


class ProposedAction(Strict):
    """The refinement a challenge proposes: an amended structured interpretation, reviewer-drafted
    per-occurrence decisions, or nothing (left unresolved)."""

    kind: Literal["exception", "scope_restriction", "target_correction", "withhold", "unresolved", "agent_revision"]
    description: str = Field(min_length=1, max_length=TEXT)
    body: InterpretationBody | None = None
    # An agent revision: the server's suggestion id, so its authorship can be checked when it is saved.
    suggestion_id: str | None = Field(default=None, max_length=NAME)
    decisions: list[DecisionDraft] = Field(default_factory=list, max_length=50)


class Challenge(BaseModel):
    id: str
    case_id: str
    convention_id: str
    interpretation_id: str
    version: int
    status: Literal["open", "drafted", "authorized", "withdrawn"]
    kind: Kind
    occurrence_ids: list[str]
    feedback: str
    baseline: dict[str, Any]
    original: list[dict[str, Any]]
    action: ProposedAction | None = None
    preview: dict[str, Any] | None = None
    resolution: dict[str, Any] | None = None
    created_at: Any = None


def _view(row: ReferenceChallenge, version: ReferenceChallengeVersion) -> Challenge:
    return Challenge.model_validate({**version.payload, "id": row.id, "case_id": row.case_id, "convention_id": row.convention_id,
                                     "interpretation_id": row.interpretation_id, "version": version.version,
                                     "status": version.status, "created_at": version.created_at})


def _compilation(db: Session, interpretation_id: str, compilation_id: str | None) -> ReferenceCompilation:
    """The pinned baseline: the given compilation of this interpretation, else its latest."""
    query = select(ReferenceCompilation).where(ReferenceCompilation.interpretation_id == interpretation_id)
    if compilation_id:
        query = query.where(ReferenceCompilation.id == compilation_id)
    item = db.scalar(query.order_by(ReferenceCompilation.created_at.desc()).limit(1))
    if item is None:
        raise DecisionConflictError("No compilation to refine: compile the interpretation first")
    return item


def _baseline(db: Session, interpretation_id: str, compilation_id: str | None) -> tuple[Any, Any, ReferenceCompilation, Evaluation]:
    row = INTERPRETATIONS.row(db, interpretation_id)
    version = INTERPRETATIONS.current(db, row)
    item = _compilation(db, interpretation_id, compilation_id)
    return row, version, item, evaluate_version(db, row, version, ReplayKG(item.kg_snapshot))


def _brief(a: Assessment) -> dict[str, Any]:
    return {"occurrence_id": a.occurrence_id, "current": a.current.model_dump(), "proposal": a.proposal.model_dump() if a.proposal else None,
            "eligibility": a.eligibility.status, "applicability": a.applicability.status, "obligations": a.obligations_status}


# ---- challenges ------------------------------------------------------------------------------------

def create_challenge(db: Session, interpretation_id: str, request: ChallengeRequest) -> Challenge:
    row, version, item, baseline = _baseline(db, interpretation_id, request.compilation_id)
    by_id = {a.occurrence_id: a for a in baseline.assessments}
    unknown = [oid for oid in request.occurrence_ids if oid not in by_id]
    if unknown:
        raise DecisionNotFoundError(f"occurrences not in this case: {unknown}")
    payload = {"kind": request.kind, "occurrence_ids": request.occurrence_ids, "feedback": request.feedback,
               "baseline": {"compilation_id": item.id, "interpretation_version": version.version,
                            "convention_version": version.payload["convention_version"]},
               "original": [_brief(by_id[oid]) for oid in request.occurrence_ids], "action": None, "preview": None, "resolution": None}
    challenge_row, challenge_version = STORE.create(db, payload=payload, status="open", actor=request.actor, reason=f"challenged: {request.kind}",
                                                    case_id=row.case_id, convention_id=row.convention_id, interpretation_id=row.id)
    return _view(challenge_row, challenge_version)


def draft_action(db: Session, challenge_id: str, expected_version: int, action: ProposedAction, preview: dict[str, Any] | None, actor: str) -> Challenge:
    """Record the proposed refinement (and the preview it was judged on). A draft is not authorized."""
    row = STORE.row(db, challenge_id)
    if row.status in ("authorized", "withdrawn"):
        raise DecisionConflictError(f"The challenge is {row.status}")
    if action.body is not None:
        _check_body(row.case_id, action.body)
    payload = {**STORE.current(db, row).payload, "action": action.model_dump(mode="json"), "preview": preview}
    item = STORE.append(db, row, payload=payload, status="drafted", action="drafted", actor=actor, reason=action.description[:200],
                        expected_version=expected_version)
    return _view(row, item)


def resolve_challenge(db: Session, challenge_id: str, expected_version: int, status: Literal["authorized", "withdrawn"], reference: str,
                      actor: str) -> Challenge:
    row = STORE.row(db, challenge_id)
    if row.status in ("authorized", "withdrawn"):
        raise DecisionConflictError(f"The challenge is already {row.status}")
    payload = {**STORE.current(db, row).payload, "resolution": {"status": status, "reference": reference}}
    item = STORE.append(db, row, payload=payload, status=status, action=status, actor=actor, reason=reference[:200],
                        expected_version=expected_version)
    return _view(row, item)


def challenges_of(db: Session, case_id: str) -> list[Challenge]:
    return [_view(row, STORE.current(db, row)) for row in STORE.rows(db, ReferenceChallenge.case_id == case_id)]


def get_challenge(db: Session, challenge_id: str) -> Challenge:
    row = STORE.row(db, challenge_id)
    return _view(row, STORE.current(db, row))


def authorize_from_interpretation(db: Session, challenge_ids: list[str], reference: str) -> None:
    """Mark the challenges an approved interpretation version answers as authorized (called on approve)."""
    for challenge_id in challenge_ids:
        row = db.get(ReferenceChallenge, challenge_id)
        if row is not None and row.status in ("open", "drafted"):
            resolve_challenge(db, challenge_id, row.current_version, "authorized", reference, "reviewer")


def _check_body(case_id: str, body: InterpretationBody) -> None:
    if errors := validate_for_case(body, load_case(case_id)):
        raise InvalidInterpretationError("Unsupported refinement: " + "; ".join(errors))


# ---- suggestions -----------------------------------------------------------------------------------

def _shared(values: list[str | None]) -> str | None:
    clean = {(v or "").strip() for v in values}
    return clean.pop() if len(clean) == 1 and next(iter(clean), "") else None


def _edge_words(text: str | None, last: bool) -> str | None:
    words = WORD.findall(text or "")
    return (words[-1] if last else words[0]) if words else None


def suggestions(db: Session, challenge_id: str) -> dict[str, Any]:
    """Candidate refinements for a challenge. Not authorized; each lists the occurrences it affects."""
    challenge = get_challenge(db, challenge_id)
    row, version, item, baseline = _baseline(db, challenge.interpretation_id, challenge.baseline["compilation_id"])
    body = InterpretationBody.model_validate(version.payload["body"])
    case = load_case(row.case_id)
    by_id = {o.id: o for o in case.occurrences}
    selected = [by_id[oid] for oid in challenge.occurrence_ids]
    origin = f"challenge {challenge.id}"
    in_scope = [a.occurrence_id for a in baseline.assessments if a.applicability.status != "out_of_scope"]
    options: list[dict[str, Any]] = []
    if challenge.kind == "outside_scope":
        exception = body.model_copy(deep=True)
        exception.exceptions += [OccurrenceException(occurrence_id=o.id, reason=challenge.feedback or "outside the intended scope", origin=origin)
                                 for o in selected if o.id not in {e.occurrence_id for e in body.exceptions}]
        options.append({"kind": "exception", "description": f"An exception for exactly the {len(selected)} selected occurrence(s)",
                        "body": InterpretationBody.model_validate(exception.model_dump()).model_dump(mode="json"),
                        "affected": [o.id for o in selected], "extra": []})
        candidates: list[Predicate] = []
        for key in sorted({k for o in selected for k in o.features}):
            if value := _shared([o.features.get(key) for o in selected]):
                candidates.append(Predicate(field="feature", key=key, op="in", values=[value], origin=origin))
        if case.medium == "table":
            headers = sorted({h for o in selected if o.cell for i, h in enumerate(o.cell.headers) if h and i != o.cell.column_index})
            for header in headers:
                if value := _shared([read_field(o, "row", header) for o in selected]):
                    candidates.append(Predicate(field="row", key=header, op="in", values=[value], origin=origin))
        if value := _shared([_edge_words(read_field(o, "before"), last=True) for o in selected]):
            candidates.append(Predicate(field="before", op="ends_with", values=[value], origin=origin))
        if value := _shared([_edge_words(read_field(o, "after"), last=False) for o in selected]):
            candidates.append(Predicate(field="after", op="starts_with", values=[value], origin=origin))
        existing = {(p.field, p.key, p.op, tuple(p.values)) for p in body.applies_when + body.outside_scope}
        ranked = []
        for predicate in candidates:
            if (predicate.field, predicate.key, predicate.op, tuple(predicate.values)) in existing:
                continue
            affected = [oid for oid in in_scope if holds(predicate, by_id[oid])]
            if not all(o.id in affected for o in selected) or len(affected) == len(in_scope):
                continue  # must cover the counterexamples, and must not switch the whole convention off
            refined = body.model_copy(deep=True)
            refined.outside_scope.append(predicate)
            ranked.append({"kind": "scope_restriction", "description": f"Outside scope when {describe(predicate)}",
                           "predicate": predicate.model_dump(mode="json"), "body": refined.model_dump(mode="json"),
                           "affected": affected, "extra": [oid for oid in affected if oid not in challenge.occurrence_ids]})
        options += sorted(ranked, key=lambda option: (len(option["extra"]), option["description"]))[:SUGGESTIONS]
    elif challenge.kind == "wrong_target":
        assessed = {a.occurrence_id: a for a in baseline.assessments}
        for o in selected:
            # The proposal and every retrieved match first, then the current link, then linker and reference candidates.
            known: dict[str, dict[str, str]] = {}
            here = assessed[o.id]
            if here.proposal and here.proposal.id:
                known[here.proposal.id] = {"id": here.proposal.id, "title": here.proposal.title or here.proposal.id, "role": "proposal"}
            for found in here.found:
                known.setdefault(found["id"], {"id": found["id"], "title": found["label"], "role": "retrieved"})
            if here.current.id:
                known.setdefault(here.current.id, {"id": here.current.id, "title": here.current.title or here.current.id, "role": "current"})
            for prediction in o.predictions:
                for candidate in [{"label": prediction.label.model_dump()}, *prediction.candidates]:
                    label = candidate.get("label") or {}
                    if label.get("id"):
                        known.setdefault(label["id"], {"id": label["id"], "title": label.get("title") or label["id"], "role": "linker candidate"})
            for label in o.references.values():
                if label.id:
                    known.setdefault(label.id, {"id": label.id, "title": label.title or label.id, "role": "reference"})
            options.append({"kind": "target_correction", "occurrence_id": o.id, "candidates": list(known.values())[:12]})
        options.append({"kind": "unresolved", "description": "Leave it unresolved: withhold the proposal until a target is established"})
    else:
        options.append({"kind": "withhold", "description": f"Withhold the proposal for the {len(selected)} occurrence(s): leave them unresolved",
                        "decisions": [DecisionDraft(kind="defer", scope={"kind": "annotation", "occurrence_ids": [o.id for o in selected]},  # type: ignore[arg-type]
                                                    rationale=f"Insufficient evidence ({origin}): {challenge.feedback or 'withheld'}"[:2000]).model_dump(mode="json")]})
        options.append({"kind": "unresolved", "description": "Keep the challenge open without changing the proposal"})
    return {"challenge_id": challenge.id, "kind": challenge.kind, "options": options,
            "agent": ("The compiler agent interprets conventions; it does not reconsider single occurrences. A reviewer chooses the target."
                      if challenge.kind == "wrong_target" else
                      "Additional evidence retrieval is not available beyond recompiling against the knowledge graph."
                      if challenge.kind == "insufficient_evidence" else
                      "Suggestions come from context the selected occurrences share; none is learned, none is authorized.")}


# ---- an AI revision informed by the challenge (explicit, optional) ---------------------------------

AGENT_KINDS = ("outside_scope", "wrong_target")


def agent_revision(db: Session, challenge_id: str, client: Any = None) -> dict[str, Any]:
    """EXPLICIT action: ask the convention compiler for a revised interpretation that answers this
    challenge. It sees the convention, the current interpretation, the challenged occurrences
    (label-free context, the current link and the proposal the reviewer saw) and the feedback; never
    references, panels or gold. Nothing is stored: the option is previewed with what_if and authorized
    in View 3 like any other refinement. Reviewer exceptions of the current version are kept."""
    from .compiler import propose
    from .interpretations import _convention_version, convention_text, remember_suggestion
    from .sources import condition_text

    challenge = get_challenge(db, challenge_id)
    if challenge.kind not in AGENT_KINDS:
        raise DecisionConflictError("The agent revises a convention's scope or target; insufficient evidence is answered by withholding")
    if challenge.status in ("authorized", "withdrawn"):
        raise DecisionConflictError(f"The challenge is {challenge.status}")
    row, version, _, _ = _baseline(db, challenge.interpretation_id, challenge.baseline["compilation_id"])
    case = load_case(row.case_id)
    by_id = {o.id: o for o in case.occurrences}
    convention = _convention_version(db, row.convention_id, version.payload["convention_version"]).payload
    current = InterpretationBody.model_validate(version.payload["body"])
    challenged = [{"surface": by_id[b["occurrence_id"]].surface, "features": by_id[b["occurrence_id"]].features,
                   "context": condition_text(by_id[b["occurrence_id"]])[:300],
                   "current_link": (b["current"] or {}).get("title") or (b["current"] or {}).get("kind"),
                   "proposed": (b["proposal"] or {}).get("title"), "eligibility": b["eligibility"]} for b in challenge.original]
    revision = {"current_interpretation": current.model_dump(mode="json"),
                "challenge": {"kind": challenge.kind, "feedback": challenge.feedback, "occurrences": challenged}}
    body, proposer = propose(case, convention, convention_text(convention), client=client, revision=revision)
    body = body.model_copy(update={"exceptions": current.exceptions})
    _check_body(row.case_id, body)
    return {"kind": "agent_revision", "description": f"The AI's revised interpretation ({proposer['model']}), answering this challenge",
            "body": body.model_dump(mode="json"), "suggestion_id": remember_suggestion(row.case_id, body, proposer), "proposed_by": proposer}


# ---- what-if preview -------------------------------------------------------------------------------

def _unresolved(a: Assessment) -> set[tuple[str, tuple[str, ...]]]:
    return {(c.kind, tuple(c.ids)) for c in a.conflicts if c.resolution == "unresolved"}


def _changes(before: Assessment, after: Assessment) -> list[str]:
    out: list[str] = []
    eligible_before, eligible_after = before.eligibility.status == "eligible", after.eligibility.status == "eligible"
    if not eligible_before and eligible_after:
        out.append("newly_proposed")
    elif eligible_before and not eligible_after:
        out.append({"needs_review": "needs_review", "not_applicable": "withdrawn_out_of_scope"}.get(after.eligibility.status, "withheld"))
    elif eligible_before and eligible_after and (before.proposal and before.proposal.key()) != (after.proposal and after.proposal.key()):
        out.append("target_changed")
    elif before.eligibility.status != after.eligibility.status:
        out.append("eligibility_changed")
    if before.applicability.status != after.applicability.status:
        out.append("applicability_changed")
    if before.obligations_status != after.obligations_status:
        out.append("obligations_changed")
    new, gone = _unresolved(after) - _unresolved(before), _unresolved(before) - _unresolved(after)
    if new:
        out.append("conflict_new")
    if gone:
        out.append("conflict_resolved")
    if before.planner_status != after.planner_status or (before.resulting and before.resulting.key()) != (after.resulting and after.resulting.key()):
        out.append("outcome_changed")
    return out


def _because(after: Assessment, drafted: set[str]) -> list[str]:
    reasons = list(after.eligibility.reasons)
    reasons += [r for r in after.applicability.reasons if r.startswith(("exception", "outside scope")) and r not in reasons]
    reasons += [f"{c.kind.replace('_', ' ')}: {c.detail}" for c in after.conflicts if set(c.ids) & drafted]
    return reasons


def what_if(db: Session, interpretation_id: str, body: InterpretationBody | None, decisions: list[DecisionDraft],
            compilation_id: str | None) -> dict[str, Any]:
    """Baseline versus candidate over the same pinned compilation; read-only."""
    row, version, item, baseline = _baseline(db, interpretation_id, compilation_id)
    if body is not None:
        _check_body(row.case_id, body)
    drafted = [Decision(**d.model_dump(), id=f"draft-{index + 1}") for index, d in enumerate(decisions)]
    try:
        candidate = evaluate_version(db, row, version, ReplayKG(item.kg_snapshot), body=body, extra=drafted)
    except PlanningError as exc:
        return {"complete": False, "reason": f"The planner rejects the drafted decisions: {exc}"}
    baseline_identity = {"compilation_id": item.id, "interpretation_version": version.version, "convention_version": version.payload["convention_version"],
                         "kg_source": item.kg_snapshot.get("source", "recorded"), "saved_plan": baseline.plan.fingerprint}
    gaps = sorted(set(candidate.kg_gaps) - set(baseline.kg_gaps))
    if gaps:
        return {"complete": False, "baseline": baseline_identity,
                "reason": f"{len(gaps)} occurrence(s) need knowledge-graph answers the pinned compilation did not record "
                          f"({', '.join(gaps[:5])}). Compile the refined interpretation to preview them; nothing was guessed."}
    before = {a.occurrence_id: a for a in baseline.assessments}
    drafted_ids = {d.id for d in drafted}
    diffs = []
    for after in candidate.assessments:
        changes = _changes(before[after.occurrence_id], after)
        if changes:
            b = before[after.occurrence_id]
            diffs.append({"occurrence_id": after.occurrence_id, "changes": changes, "before": _brief(b) | {"planner_status": b.planner_status},
                          "after": _brief(after) | {"planner_status": after.planner_status}, "because": _because(after, drafted_ids)})
    primary = Counter(d["changes"][0] for d in diffs)
    summary = {"occurrences": len(candidate.assessments), "changed": len(diffs), "unchanged": len(candidate.assessments) - len(diffs),
               "by_change": dict(primary),
               "newly_blocked": sum(1 for d in diffs if d["after"]["eligibility"] == "not_eligible" and d["before"]["eligibility"] != "not_eligible"),
               "needs_review": candidate.summary["eligibility"].get("needs_review", 0),
               "proposals_before": baseline.summary["proposed_changes"], "proposals_after": candidate.summary["proposed_changes"],
               "precedence_preserved": candidate.precedence["preserved"]}
    return {"complete": True, "baseline": baseline_identity,
            "candidate": {"body_changed": body is not None, "drafted_decisions": [d.model_dump(mode="json") for d in decisions],
                          "grounding": candidate.grounding, "eligibility": candidate.summary["eligibility"]},
            "baseline_plan": baseline.plan.model_dump(mode="json"), "candidate_plan": candidate.plan.model_dump(mode="json"),
            "diffs": diffs, "summary": summary, "semantic_adjudication": "not_performed"}
