"""Versioned interpretations of authorized conventions, and their compilations.

An interpretation is pinned to one AUTHORIZED convention version. Who proposed it (the compiler
agent or a reviewer) is recorded; a reviewer's edit is a new version proposed by the reviewer. It
must be approved on its own: approving a convention never approves an interpretation of it.

- proposed: awaiting the reviewer. It can be compiled to preview its proposal and verification.
- approved: the reviewer accepted this exact structured version.
- rejected: the reviewer declined it; undo restores the previous version.
- stale (derived): the convention changed since (a new version, or no longer authorized). A stale
  interpretation can neither be approved nor compiled; it must be re-proposed for the new text.

A compilation stores only what the knowledge graph answered for one interpretation version; its
proposal and verification are recomputed on read (compilation.evaluate over a ReplayKG), so they
always reflect the current saved decisions and never call the network.
"""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    ReferenceCompilation,
    ReferenceConvention,
    ReferenceInterpretation,
    ReferenceInterpretationVersion,
)

from .cases import load_case
from .compilation import Evaluation, OtherConvention, evaluate
from .conventions import STORE as CONVENTIONS
from .conventions import authorize_convention, create_convention
from .examples import Example, ScopeDraft, check_examples, scope_report
from .interpretation import InterpretationBody, grounding, validate_for_case
from .kg import KG, ChainKG, RecordingKG, ReplayKG
from .ledger import DecisionConflictError, DecisionNotFoundError, current_decisions
from .planner import PlanningError
from .schemas import ConventionDraft, Decision
from .versioned import VersionedStore, now

STORE = VersionedStore(ReferenceInterpretation, ReferenceInterpretationVersion, "interpretation_id", "interpretation", "int")


class Proposer(BaseModel):
    kind: Literal["agent", "reviewer"]
    model: str | None = None
    prompt_version: str | None = None
    edited_from: str | None = None


class Interpretation(BaseModel):
    id: str
    case_id: str
    convention_id: str
    convention_version: int
    version: int
    status: Literal["proposed", "approved", "rejected"]
    state: Literal["proposed", "approved", "rejected", "stale"]
    stale_reason: str | None = None
    body: InterpretationBody
    proposed_by: Proposer
    grounding: list[dict[str, Any]]
    # The View 4 challenges this version answers (empty unless it came from a refinement).
    challenges: list[str] = []
    # The examples the reviewer marked when authoring it (Teach by examples): provenance only. They
    # are kept on every later version, so the intent's origin is never lost on edit or undo.
    examples: list[Example] = []
    created_at: Any = None


class CompilationView(Evaluation):
    id: str
    case_id: str
    convention_id: str
    convention_version: int
    interpretation_id: str
    interpretation_version: int
    created_at: Any
    kg_source: str
    # Why the result may not reflect the current human intent (empty when it does).
    stale: list[str]
    interpretation_state: str


def convention_text(payload: dict[str, Any]) -> str:
    """Everything the reviewer wrote, which an interpretation's clauses must quote."""
    return "\n".join(str(payload.get(key) or "") for key in ("statement", "applies_when", "granularity", "authority", "exceptions"))


def _convention_version(db: Session, convention_id: str, version: int) -> Any:
    return CONVENTIONS.version(db, convention_id, version)


def _stale(db: Session, convention_id: str, pinned: int) -> str | None:
    row = CONVENTIONS.row(db, convention_id)
    if row.status != "authorized":
        return f"the convention is {row.status}"
    if row.current_version != pinned:
        return f"the convention changed (now version {row.current_version}; this interprets version {pinned})"
    return None


def _view(db: Session, row: ReferenceInterpretation, version: ReferenceInterpretationVersion) -> Interpretation:
    payload = version.payload
    stale = _stale(db, row.convention_id, payload["convention_version"])
    body = InterpretationBody.model_validate(payload["body"])
    text = convention_text(_convention_version(db, row.convention_id, payload["convention_version"]).payload)
    return Interpretation(id=row.id, case_id=row.case_id, convention_id=row.convention_id, convention_version=payload["convention_version"],
                          version=version.version, status=version.status, state="stale" if stale and version.status != "rejected" else version.status,
                          stale_reason=stale, body=body, proposed_by=Proposer.model_validate(payload["proposed_by"]),
                          grounding=grounding(body, text), challenges=payload.get("challenges", []),
                          examples=[Example.model_validate(e) for e in payload.get("examples", [])], created_at=version.created_at)


class InvalidInterpretationError(PlanningError):
    """The interpretation reads a field the case cannot have (rejected before it is stored; HTTP 422)."""


def _validated(case_id: str, body: InterpretationBody, examples: list[Example] | tuple[Example, ...] = ()) -> None:
    case = load_case(case_id)
    if errors := validate_for_case(body, case) + check_examples(list(examples), case):
        raise InvalidInterpretationError("Unsupported interpretation: " + "; ".join(errors))


def _authorized(db: Session, convention_id: str) -> ReferenceConvention:
    row = CONVENTIONS.row(db, convention_id)
    if row.status != "authorized":
        raise DecisionConflictError(f"Convention {convention_id} is {row.status}; only an authorized convention can be interpreted")
    return row


def create_interpretation(db: Session, convention_id: str, body: InterpretationBody, proposer: Proposer, actor: str,
                          examples: list[Example] | None = None) -> Interpretation:
    convention = _authorized(db, convention_id)
    _validated(convention.case_id, body, examples or [])
    payload = {"body": body.model_dump(mode="json"), "convention_version": convention.current_version, "proposed_by": proposer.model_dump(),
               "examples": [e.model_dump(mode="json") for e in examples or []]}
    row, item = STORE.create(db, payload=payload, status="proposed", actor=actor, reason=f"proposed by {proposer.kind}",
                             case_id=convention.case_id, convention_id=convention_id)
    return _view(db, row, item)


def revise_interpretation(db: Session, interpretation_id: str, expected_version: int, body: InterpretationBody, actor: str, reason: str,
                          challenge_ids: list[str] | None = None, suggestion_id: str | None = None) -> Interpretation:
    """A new version, proposed (never approved here), pinned to the current convention version.
    `challenge_ids` names the View 4 challenges it answers (authorized on approval). With the id of an
    agent revision this server suggested, it is the agent's when unchanged, else the reviewer's edit of it."""
    row = STORE.row(db, interpretation_id)
    convention = _authorized(db, row.convention_id)
    _validated(row.case_id, body)
    before = STORE.current(db, row).payload
    previous = before["proposed_by"]
    proposer = proposer_for(row.case_id, body, suggestion_id) if suggestion_id else Proposer(kind="reviewer")
    if proposer.kind == "reviewer" and not proposer.edited_from:
        proposer = Proposer(kind="reviewer", edited_from=previous["kind"] if previous["kind"] == "agent" else previous.get("edited_from"))
    payload = {"body": body.model_dump(mode="json"), "convention_version": convention.current_version, "proposed_by": proposer.model_dump(),
               "challenges": list(challenge_ids or []), "examples": before.get("examples", [])}
    item = STORE.append(db, row, payload=payload, status="proposed", action="revised", actor=actor, reason=reason, expected_version=expected_version)
    return _view(db, row, item)


def approve_interpretation(db: Session, interpretation_id: str, expected_version: int, actor: str, reason: str) -> Interpretation:
    row = STORE.row(db, interpretation_id)
    stale = _stale(db, row.convention_id, STORE.current(db, row).payload["convention_version"])
    if stale:
        raise DecisionConflictError(f"Cannot approve a stale interpretation: {stale}")
    row, item = STORE.transition(db, interpretation_id, expected_version, status="approved", action="approved",
                                 actor=actor, reason=reason, allowed_from={"proposed"})
    if challenges := item.payload.get("challenges"):
        from .refinement import authorize_from_interpretation  # refinement builds on this module

        authorize_from_interpretation(db, challenges, f"interpretation {row.id} v{item.version}")
    return _view(db, row, item)


def reject_interpretation(db: Session, interpretation_id: str, expected_version: int, actor: str, reason: str) -> Interpretation:
    row, item = STORE.transition(db, interpretation_id, expected_version, status="rejected", action="rejected",
                                 actor=actor, reason=reason, allowed_from={"proposed", "approved"})
    return _view(db, row, item)


def revert_interpretation(db: Session, interpretation_id: str, expected_version: int, actor: str, reason: str) -> Interpretation:
    row, item = STORE.revert(db, interpretation_id, expected_version, actor, reason)
    return _view(db, row, item)


def get_interpretation(db: Session, interpretation_id: str) -> Interpretation:
    row = STORE.row(db, interpretation_id)
    return _view(db, row, STORE.current(db, row))


def interpretations_of(db: Session, convention_id: str) -> list[Interpretation]:
    CONVENTIONS.row(db, convention_id)
    return [_view(db, row, STORE.current(db, row)) for row in STORE.rows(db, ReferenceInterpretation.convention_id == convention_id)]


def interpretation_history(db: Session, interpretation_id: str) -> list[dict[str, Any]]:
    return STORE.history(db, interpretation_id, "interpretation")


# ---- compilation ---------------------------------------------------------------------------------

def _others(db: Session, row: ReferenceInterpretation | None, case_id: str | None = None) -> list[OtherConvention]:
    """The case's OTHER authorized conventions with an approved, current interpretation (the latest per
    convention), each replaying its latest compilation of that version (None if never compiled). With
    no row (a draft being authored), every such convention of `case_id` is another."""
    found: dict[str, OtherConvention] = {}
    where = [ReferenceInterpretation.case_id == (row.case_id if row else case_id)]
    if row is not None:
        where.append(ReferenceInterpretation.convention_id != row.convention_id)
    for other in STORE.rows(db, *where):
        version = STORE.current(db, other)
        if version.status != "approved" or _stale(db, other.convention_id, version.payload["convention_version"]):
            continue
        latest = db.scalar(select(ReferenceCompilation).where(ReferenceCompilation.interpretation_id == other.id,
                                                              ReferenceCompilation.interpretation_version == version.version)
                           .order_by(ReferenceCompilation.created_at.desc()).limit(1))
        found[other.convention_id] = OtherConvention(id=other.convention_id, body=InterpretationBody.model_validate(version.payload["body"]),
                                                     kg=ReplayKG(latest.kg_snapshot) if latest else None)
    return list(found.values())


def evaluate_version(db: Session, row: ReferenceInterpretation, version: ReferenceInterpretationVersion, kg: KG,
                     body: InterpretationBody | None = None, extra: list[Decision] | tuple[Decision, ...] = ()) -> Evaluation:
    """An interpretation version's proposal and assessment against the current saved decisions; a
    what-if passes a candidate `body` and reviewer-drafted decisions (`extra`, treated as saved)."""
    payload = version.payload
    convention = _convention_version(db, row.convention_id, payload["convention_version"]).payload
    return evaluate(load_case(row.case_id), row.convention_id, convention_text(convention),
                    body or InterpretationBody.model_validate(payload["body"]), kg, [*current_decisions(db, row.case_id), *extra], _others(db, row))


def _evaluate(db: Session, row: ReferenceInterpretation, version: ReferenceInterpretationVersion, kg: KG) -> Evaluation:
    return evaluate_version(db, row, version, kg)


def _compilation_view(db: Session, item: ReferenceCompilation, result: Evaluation) -> CompilationView:
    row = STORE.row(db, item.interpretation_id)
    stale: list[str] = []
    if row.current_version != item.interpretation_version:
        stale.append(f"the interpretation changed (now version {row.current_version}; compiled version {item.interpretation_version})")
    if reason := _stale(db, item.convention_id, item.convention_version):
        stale.append(reason)
    state = STORE.version(db, row.id, item.interpretation_version).status
    if state != "approved":
        stale.append(f"the compiled interpretation is {state}, not approved")
    return CompilationView(**result.model_dump(), id=item.id, case_id=item.case_id, convention_id=item.convention_id,
                           convention_version=item.convention_version, interpretation_id=item.interpretation_id,
                           interpretation_version=item.interpretation_version, created_at=item.created_at,
                           kg_source=item.kg_snapshot.get("source", "recorded"), stale=stale, interpretation_state=state)


def compile_interpretation(db: Session, interpretation_id: str, kg: KG, actor: str) -> CompilationView:
    """Resolve and verify the current interpretation version (an explicit action: it may read live
    Wikidata). Stores what the KG answered; writes no decision and changes no annotation."""
    row = STORE.row(db, interpretation_id)
    version = STORE.current(db, row)
    if version.status == "rejected":
        raise DecisionConflictError("A rejected interpretation cannot be compiled")
    if reason := _stale(db, row.convention_id, version.payload["convention_version"]):
        raise DecisionConflictError(f"Cannot compile a stale interpretation: {reason}")
    earlier = db.scalar(select(ReferenceCompilation).where(ReferenceCompilation.interpretation_id == row.id)
                        .order_by(ReferenceCompilation.created_at.desc()).limit(1))
    recording = RecordingKG(ChainKG(ReplayKG(earlier.kg_snapshot), kg) if earlier else kg)
    result = _evaluate(db, row, version, recording)
    item = ReferenceCompilation(id=f"cmp_{uuid.uuid4().hex[:12]}", case_id=row.case_id, interpretation_id=row.id,
                                interpretation_version=version.version, convention_id=row.convention_id,
                                convention_version=version.payload["convention_version"], kg_snapshot=recording.snapshot(),
                                actor=actor, created_at=now())
    db.add(item)
    db.commit()
    return _compilation_view(db, item, result)


def get_compilation(db: Session, compilation_id: str) -> CompilationView:
    """The compilation recomputed offline from its snapshot, against the current saved decisions."""
    item = db.get(ReferenceCompilation, compilation_id)
    if item is None:
        raise DecisionNotFoundError(compilation_id)
    version = STORE.version(db, item.interpretation_id, item.interpretation_version)
    result = _evaluate(db, STORE.row(db, item.interpretation_id), version, ReplayKG(item.kg_snapshot))
    return _compilation_view(db, item, result)


def latest_compilation(db: Session, interpretation_id: str) -> CompilationView | None:
    STORE.row(db, interpretation_id)
    item = db.scalar(select(ReferenceCompilation).where(ReferenceCompilation.interpretation_id == interpretation_id)
                     .order_by(ReferenceCompilation.created_at.desc()).limit(1))
    return get_compilation(db, item.id) if item else None


# ---- authoring from examples (Teach by examples) -------------------------------------------------

DRAFT_STATE = "draft"
# Per case: every KG answer a draft preview has read, so re-previewing a refinement asks only new questions.
_PREVIEW_KG: dict[str, dict[str, Any]] = {}


def preview_draft(db: Session, case_id: str, convention: ConventionDraft, body: InterpretationBody, examples: list[Example], kg: KG) -> dict[str, Any]:
    """NON-DESTRUCTIVE preview of a convention being authored (not yet authorized): the same
    evaluation a compilation runs, against the current saved decisions. Stores nothing in the
    database (KG answers are cached in memory for re-previews); it may read Wikidata, as an explicit
    action, never during rendering."""
    _validated(case_id, body, examples)
    cached = _PREVIEW_KG.get(case_id)
    recording = RecordingKG(ChainKG(ReplayKG(cached), kg) if cached else kg)
    text = convention_text(convention.model_dump())
    result = evaluate(load_case(case_id), "draft", text, body, recording, current_decisions(db, case_id), _others(db, None, case_id))
    snapshot = recording.snapshot()
    merged = _PREVIEW_KG.setdefault(case_id, {"source": snapshot["source"], "selects": {}, "facts": {}})
    merged["selects"].update(snapshot["selects"])
    merged["facts"].update(snapshot["facts"])
    report = scope_report(load_case(case_id), _scope_of(body, examples))
    return {**result.model_dump(mode="json"), "id": f"preview_{uuid.uuid4().hex[:10]}", "case_id": case_id, "convention_id": "draft",
            "convention_version": 0, "interpretation_id": "", "interpretation_version": 0, "created_at": now().isoformat(),
            "kg_source": recording.source, "interpretation_state": DRAFT_STATE,
            "stale": ["a convention draft from examples: not authorized, nothing saved"], "examples": report["examples"],
            "agreement": report["agreement"]}


def _scope_of(body: InterpretationBody, examples: list[Example]) -> ScopeDraft:
    return ScopeDraft(applies_when=body.applies_when, outside_scope=body.outside_scope, exceptions=body.exceptions, examples=examples)


# Agent suggestions made in this process, so an authorized body can say truthfully whether it is the
# agent's (unchanged apart from the clause wording the builder writes) or the reviewer's edit of it.
_SUGGESTIONS: dict[str, dict[str, Any]] = {}


def _structure(body: InterpretationBody) -> Any:
    """The body without its clause quotes (the builder rewrites those to the text it authorizes)."""
    def strip(value: Any) -> Any:
        if isinstance(value, dict):
            return {k: strip(v) for k, v in value.items() if k != "clause"}
        if isinstance(value, list):
            return [strip(v) for v in value]
        return value
    return strip(body.model_dump(mode="json"))


def remember_suggestion(case_id: str, body: InterpretationBody, proposer: dict[str, Any]) -> str:
    key = f"sug_{uuid.uuid4().hex[:12]}"
    if len(_SUGGESTIONS) > 200:
        _SUGGESTIONS.pop(next(iter(_SUGGESTIONS)))
    _SUGGESTIONS[key] = {"case_id": case_id, "structure": _structure(body), "proposer": proposer}
    return key


def proposer_for(case_id: str, body: InterpretationBody, suggestion_id: str | None) -> Proposer:
    """Who proposed the body being authorized: the agent only when it is the agent's own suggestion
    for this case unchanged in structure; the reviewer's edit of it when changed; else the reviewer.
    A client cannot claim agent authorship: the suggestion must have been made by this server."""
    found = _SUGGESTIONS.get(suggestion_id or "")
    if not found or found["case_id"] != case_id:
        return Proposer(kind="reviewer")
    if found["structure"] == _structure(body):
        return Proposer(**found["proposer"])
    return Proposer(kind="reviewer", edited_from="agent")


def authorize_from_examples(db: Session, case_id: str, convention: ConventionDraft, body: InterpretationBody, examples: list[Example],
                            proposer: Proposer, actor: str, reason: str) -> tuple[Any, Interpretation]:
    """The reviewer's explicit authorization of a convention authored from examples: the text is
    recorded (v1, draft) and authorized (v2) with the reason, and the structured interpretation is
    proposed against that authorized version with the examples as its provenance. Everything is
    validated before the first write, so a rejected body or example leaves nothing behind. The
    interpretation still needs its own approval (InterpretationPanel), as on every other path."""
    _validated(case_id, body, examples)
    created = create_convention(db, case_id, convention)
    authorized = authorize_convention(db, created.id, created.version, actor, reason)
    interpretation = create_interpretation(db, authorized.id, body, proposer, actor, examples)
    return authorized, interpretation
