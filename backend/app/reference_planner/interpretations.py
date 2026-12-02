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

import re
import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import (
    ReferenceCompilation,
    ReferenceConvention,
    ReferenceInterpretation,
    ReferenceInterpretationVersion,
)

from .cases import load_case
from .compilation import Evaluation, OtherConvention, evaluate, resolve_targets
from .contextual import (
    ContextualInference,
    ContextualResult,
    ContextualRun,
    Provider,
    added_requirements,
    example_prompt,
    provider_for,
    results_from_snapshot,
    seed_cache,
    to_snapshot,
)
from .conventions import STORE as CONVENTIONS
from .conventions import authorize_convention, create_convention
from .examples import Example, ScopeDraft, check_examples, scope_report
from .interpretation import InterpretationBody, grounding, semantic_key, validate_for_case
from .kg import KG, ChainKG, RecordingKG, ReplayKG, merge_snapshot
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
    # The agent's target relations checked against Wikidata (None: not checked, e.g. a reviewer's reading);
    # each relation that does not hold, in plain words and with its technical detail.
    relations_checked: bool | None = None
    unsupported: list[dict[str, str]] = Field(default_factory=list)
    # Relations the agent's first answer got wrong, re-asked once with Wikidata's evidence.
    relations_retried: list[str] = Field(default_factory=list)
    # Set when the dataset's text was withheld from the provider (licensing): only the convention and field names were sent.
    context_withheld: str | None = None
    # The recovered intent map the reading was built from (decision 304): its model, prompt version, and whether it was cached.
    intent: dict[str, Any] | None = None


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
                     body: InterpretationBody | None = None, extra: list[Decision] | tuple[Decision, ...] = (),
                     contextual: dict[str, ContextualResult] | None = None, contextual_run: ContextualRun | None = None) -> Evaluation:
    """An interpretation version's proposal and assessment against the current saved decisions; a
    what-if passes a candidate `body` and reviewer-drafted decisions (`extra`, treated as saved), and
    the contextual results that hold for that body (pinned, or re-evaluated)."""
    payload = version.payload
    convention = _convention_version(db, row.convention_id, payload["convention_version"]).payload
    return evaluate(load_case(row.case_id), row.convention_id, convention_text(convention),
                    body or InterpretationBody.model_validate(payload["body"]), kg, [*current_decisions(db, row.case_id), *extra], _others(db, row),
                    contextual=contextual, contextual_run=contextual_run)


def _evaluate(db: Session, row: ReferenceInterpretation, version: ReferenceInterpretationVersion, kg: KG, snapshot: dict[str, Any] | None = None) -> Evaluation:
    """Recompute offline from a compilation's snapshot, including its pinned contextual results."""
    results, run = results_from_snapshot(snapshot)
    return evaluate_version(db, row, version, kg, contextual=results, contextual_run=run)


# ---- the contextual stage of a compile --------------------------------------------------------------

_QID_NAMED = re.compile(r"\bQ[1-9][0-9]*\b")


def explicit_targets(convention_text_: str, body: InterpretationBody) -> list[str]:
    """Decision 318: entities a contextual target names explicitly (in the authorized convention's words or the reading's
    target clause and description, e.g. "otherwise the general concept worker (Wikidata Q327055)"). They join every
    in-scope occurrence's candidate set, so the convention's own target is always selectable; they are verified and
    selected like any other candidate, never imposed. Empty for a deterministic target (it is resolved directly) and for
    a convention that names no entity."""
    if body.target.entity is not None or get_settings().reference_compat_pre_318:
        return []
    named = [convention_text_, body.target.clause or "", body.target.description or ""]
    return list(dict.fromkeys(m.group(0) for text in named for m in _QID_NAMED.finditer(text)))

def contextual_stage(case_id: str, convention: dict[str, Any], body: InterpretationBody, kg: KG, provider: Provider | None, reason: str,
                     examples: list[Any] | None = None, requested: bool | None = None, feedback: list[dict[str, Any]] | None = None,
                     only: set[str] | None = None) -> tuple[dict[str, ContextualResult], ContextualRun]:
    """Run P2a → retrieval → P2b on the in-scope occurrences (contextual.py) for one compile or preview.
    `requested` True runs it (reported as unavailable when it cannot run); False or None does not: the
    stage is an explicit choice of the caller (View 3 asks for it when the status endpoint says it is
    available for the case), never a side effect of compiling, so no compile reaches the provider
    unasked. With recorded answers configured (REFERENCE_CONTEXTUAL_REPLAY) None also runs it, since a
    replay is deterministic and costs nothing. `only` limits the stage to some occurrence ids."""
    if requested is False or (requested is None and not get_settings().reference_contextual_replay):
        return {}, ContextualRun(status="not_requested", reason="script-only compile: contextual inference was not requested")
    if provider is None:
        return {}, ContextualRun(status="unavailable", reason=reason)
    case = load_case(case_id)
    text = convention_text(convention)
    scopes, _, deterministic = resolve_targets(case, body, kg)
    in_scope = [o for o in case.occurrences if scopes[o.id][0] == "in" and (only is None or o.id in only)]
    stage = ContextualInference(provider, case, text, body, kg, examples=example_prompt(case, examples or []),
                                constraints=[p for c in body.target.constraints for p in c.properties], feedback=feedback)
    explicit = explicit_targets(text, body)
    convention_ids = {oid: ([target] if target else list(dict.fromkeys([*found, *explicit]))) for oid, (target, _, found) in deterministic.items()}
    results = stage.run(in_scope, {o.id: case.current(o) for o in in_scope}, convention_ids)
    return _complete_or_unavailable(results, stage.summary(results), provider)


def _complete_or_unavailable(results: dict[str, ContextualResult], run: ContextualRun, provider: Provider) -> tuple[dict[str, ContextualResult], ContextualRun]:
    """Under replay, missing recorded answers must not read as abstentions: the stage is then reported as not run
    for this reading, and the deterministic pipeline stands (said in the run's reason, shown in View 3)."""
    if run.unanswered and provider.source == "recorded provider":
        return {}, ContextualRun(status="unavailable", reason=f"no recorded contextual answers for {run.unanswered} occurrence(s) of this reading",
                                 model=run.model, unanswered=run.unanswered)
    return results, run


def incremental_stage(case_id: str, convention: dict[str, Any], body: InterpretationBody, kg: KG, provider: Provider, pinned: dict[str, ContextualResult],
                      added: list[Any], examples: list[Any] | None = None) -> tuple[dict[str, ContextualResult], ContextualRun]:
    """Re-inference for a reading that only adds requirements (contextual.added_requirements): the pinned
    judgments of the occurrences still in scope are kept, and only those that applied are checked against
    what was added."""
    case = load_case(case_id)
    scopes, _, _ = resolve_targets(case, body, kg)
    in_scope = [o for o in case.occurrences if scopes[o.id][0] == "in"]
    keep = {o.id: pinned[o.id] for o in in_scope if o.id in pinned}
    stage = ContextualInference(provider, case, convention_text(convention), body, kg, examples=example_prompt(case, examples or []))
    results = stage.check_added(keep, added, in_scope)
    run = stage.summary(results)
    run.re_inference, run.checked, run.kept = "added_requirement", stage.checked, stage.kept
    run.prompt_versions = {**run.prompt_versions, "check": "contextual-requirement-v1"}
    return _complete_or_unavailable(results, run, provider)


def pinned_state(db: Session, item: ReferenceCompilation) -> tuple[dict[str, ContextualResult], ContextualRun | None, InterpretationBody, list[Any]]:
    """A compilation's pinned contextual results, its run, and the reading and examples they were made under."""
    results, run = results_from_snapshot(item.kg_snapshot)
    payload = STORE.version(db, item.interpretation_id, item.interpretation_version).payload
    return results, run, InterpretationBody.model_validate(payload["body"]), payload.get("examples", [])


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


def compile_interpretation(db: Session, interpretation_id: str, kg: KG, actor: str, contextual: bool | None = None,
                           provider: tuple[Provider | None, str] | None = None) -> CompilationView:
    """Resolve and verify the current interpretation version (an explicit action: it may read live
    Wikidata and, when a provider is available and the dataset's licensing allows, run contextual
    inference on the in-scope occurrences). Stores what the KG and the model answered, pinned to this
    compilation; writes no decision and changes no annotation."""
    row = STORE.row(db, interpretation_id)
    version = STORE.current(db, row)
    if version.status == "rejected":
        raise DecisionConflictError("A rejected interpretation cannot be compiled")
    if reason := _stale(db, row.convention_id, version.payload["convention_version"]):
        raise DecisionConflictError(f"Cannot compile a stale interpretation: {reason}")
    earlier = db.scalar(select(ReferenceCompilation).where(ReferenceCompilation.interpretation_id == row.id)
                        .order_by(ReferenceCompilation.created_at.desc()).limit(1))
    recording = RecordingKG(ChainKG(ReplayKG(earlier.kg_snapshot), kg) if earlier else kg)
    # Earlier pinned judgments of this interpretation are reusable only where their dependency keys still
    # match (same model, prompts, convention text, semantic reading, context, baseline and examples).
    for item in db.scalars(select(ReferenceCompilation).where(ReferenceCompilation.interpretation_id == row.id)):
        seed_cache((item.kg_snapshot.get("contextual") or {}).get("results"))
    body = InterpretationBody.model_validate(version.payload["body"])
    convention = _convention_version(db, row.convention_id, version.payload["convention_version"]).payload
    found, why = provider if provider is not None else provider_for(row.case_id)
    examples = version.payload.get("examples", [])
    results, run = {}, None
    wants = bool(contextual) or (contextual is None and bool(get_settings().reference_contextual_replay))  # as contextual_stage decides
    if wants and found is not None and earlier is not None:
        # A refinement that only ADDS requirements reuses the pinned judgments and checks only what it added: the
        # same answers the what-if preview showed (cached by key), so the authorized result is the previewed one.
        pinned, pinned_run, pinned_body, pinned_examples = pinned_state(db, earlier)
        added = added_requirements(pinned_body, body) if pinned and pinned_run and pinned_run.status == "run" and pinned_examples == examples else None
        if added:
            results, run = incremental_stage(row.case_id, convention, body, recording, found, pinned, added, examples)
            if run.status != "run":
                run = None
    if run is None:
        results, run = contextual_stage(row.case_id, convention, body, recording, found, why, examples=examples, requested=contextual)
    result = evaluate_version(db, row, version, recording, contextual=results, contextual_run=run)
    item = ReferenceCompilation(id=f"cmp_{uuid.uuid4().hex[:12]}", case_id=row.case_id, interpretation_id=row.id,
                                interpretation_version=version.version, convention_id=row.convention_id,
                                convention_version=version.payload["convention_version"],
                                kg_snapshot={**recording.snapshot(), "contextual": to_snapshot(results, run)},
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
    result = _evaluate(db, STORE.row(db, item.interpretation_id), version, ReplayKG(item.kg_snapshot), item.kg_snapshot)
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


def preview_draft(db: Session, case_id: str, convention: ConventionDraft, body: InterpretationBody, examples: list[Example], kg: KG,
                  contextual: bool | None = None, provider: tuple[Provider | None, str] | None = None) -> dict[str, Any]:
    """NON-DESTRUCTIVE preview of a convention being authored (not yet authorized): the same
    evaluation a compilation runs, against the current saved decisions, including the contextual
    stage when a provider is available (its judgments are cached in memory by dependency key, so the
    later compile of the authorized convention re-asks nothing that is unchanged). Stores nothing in
    the database; it may read Wikidata and call the provider, as an explicit action, never during
    rendering."""
    _validated(case_id, body, examples)
    cached = _PREVIEW_KG.get(case_id)
    recording = RecordingKG(ChainKG(ReplayKG(cached), kg) if cached else kg)
    text = convention_text(convention.model_dump())
    found, why = provider if provider is not None else provider_for(case_id)
    results, run = contextual_stage(case_id, convention.model_dump(), body, recording, found, why, examples=examples, requested=contextual)
    result = evaluate(load_case(case_id), "draft", text, body, recording, current_decisions(db, case_id), _others(db, None, case_id),
                      contextual=results, contextual_run=run)
    snapshot = recording.snapshot()
    merge_snapshot(_PREVIEW_KG.setdefault(case_id, {"source": snapshot["source"], "selects": {}, "searches": {}, "facts": {}, "fetched": {}}), snapshot)
    report = scope_report(load_case(case_id), _scope_of(body, examples))
    return {**result.model_dump(mode="json"), "id": f"preview_{uuid.uuid4().hex[:10]}", "case_id": case_id, "convention_id": "draft",
            "convention_version": 0, "interpretation_id": "", "interpretation_version": 0, "created_at": now().isoformat(),
            "kg_source": recording.source, "interpretation_state": DRAFT_STATE,
            "stale": ["a convention draft from examples: not authorized, nothing saved"], "examples": report["examples"],
            "agreement": report["agreement"]}


def pinned_contextual(db: Session, item: ReferenceCompilation, body: InterpretationBody | None) -> tuple[dict[str, ContextualResult], ContextualRun | None, str]:
    """The compilation's pinned contextual results that still hold for `body`: all of them when the
    body asks the same contextual questions (same semantic key), none when it does not (a changed
    requirement makes every judgment stale; nothing is reused silently). Returns the results, the run
    and why they were or were not reused."""
    results, run = results_from_snapshot(item.kg_snapshot)
    if not results or body is None:
        return results, run, ""
    pinned = InterpretationBody.model_validate(STORE.version(db, item.interpretation_id, item.interpretation_version).payload["body"])
    if semantic_key(pinned) == semantic_key(body):
        return results, run, "the refined reading asks the same contextual questions: pinned judgments reused"
    return {}, None, "the refined reading changes a semantic requirement or the target: pinned contextual judgments are stale and were not reused"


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
