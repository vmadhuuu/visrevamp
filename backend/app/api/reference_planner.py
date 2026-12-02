"""HTTP API of the reference-aware repair planner (prefix /api/reference-plans).

Reads and previews never write. Decisions are written only through the explicit create / revise /
revert / retract endpoints, each version-checked. Nothing here applies a repair to annotations.
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.reference_planner.assist import assist
from app.reference_planner.cases import (
    case_ids,
    dataset_of,
    load_case,
    load_datasets,
    provider_policy,
)
from app.reference_planner.compiler import available as compiler_available
from app.reference_planner.compiler import propose as propose_interpretation
from app.reference_planner.compiler import provider_client
from app.reference_planner.context_map import load_context_map
from app.reference_planner.context_similarity import neighbours as case_neighbours
from app.reference_planner.context_similarity import usages as case_usages
from app.reference_planner.contextual import provider_for
from app.reference_planner.conventions import (
    authorize_convention,
    convention_history,
    create_convention,
    current_conventions,
    get_convention,
    retract_convention,
    revert_convention,
    revise_convention,
)
from app.reference_planner.display import display_case
from app.reference_planner.examples import (
    Example,
    ScopeDraft,
    check_examples,
    example_prompt,
    scope_report,
    suggest_scope,
)
from app.reference_planner.experimental.verification import verification_questions
from app.reference_planner.intent import FIDELITY_VERSION
from app.reference_planner.intent import apply as apply_intent
from app.reference_planner.intent import fidelity as check_fidelity
from app.reference_planner.intent import recover as recover_intent
from app.reference_planner.interpretation import InterpretationBody
from app.reference_planner.interpretations import (
    CompilationView,
    Interpretation,
    Proposer,
    approve_interpretation,
    authorize_from_examples,
    compile_interpretation,
    convention_text,
    create_interpretation,
    get_compilation,
    get_interpretation,
    interpretation_history,
    interpretations_of,
    latest_compilation,
    preview_draft,
    proposer_for,
    reject_interpretation,
    remember_suggestion,
    revert_interpretation,
    revise_interpretation,
)
from app.reference_planner.kg import KGUnavailable, compile_kg, search_entities
from app.reference_planner.ledger import (
    DecisionConflictError,
    DecisionNotFoundError,
    create_decision,
    current_decisions,
    decision_history,
    retract_decision,
    revert_decision,
    revise_decision,
)
from app.reference_planner.planner import PlanningError, plan
from app.reference_planner.refinement import (
    Challenge,
    ChallengeRequest,
    ProposedAction,
    agent_revision,
    challenges_of,
    create_challenge,
    draft_action,
    get_challenge,
    reassess_target,
    resolve_challenge,
    suggestions,
    what_if,
)
from app.reference_planner.region_bridge import BridgeDriftError, ensure_region
from app.reference_planner.schemas import (
    Case,
    Convention,
    ConventionDraft,
    Decision,
    DecisionDraft,
    Plan,
)
from app.repair_boundaries.service import risk_region_dict

router = APIRouter(prefix="/api/reference-plans", tags=["reference planner"])


class PreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    draft_decisions: list[DecisionDraft] = Field(default_factory=list, max_length=50)
    include_saved: bool = True
    """Ignore these saved decisions in the preview (to see the plan without them)."""
    without_saved_ids: list[str] = Field(default_factory=list, max_length=500)


class VerificationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    draft: DecisionDraft
    """The occurrence View 3's draft was authored on: scope alternatives are anchored on it."""
    anchor_id: str = Field(min_length=1, max_length=500)
    without_saved_ids: list[str] = Field(default_factory=list, max_length=500)


class RevisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)
    decision: DecisionDraft
    reason: str = Field(min_length=1, max_length=2000)


class ConventionRevision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)
    convention: ConventionDraft
    reason: str = Field(min_length=1, max_length=2000)


class InterpretationRevision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)
    body: InterpretationBody
    reason: str = Field(min_length=1, max_length=2000)
    challenge_ids: list[str] = Field(default_factory=list, max_length=50)
    # The server's id of the agent revision this body came from, if any (provenance only).
    suggestion_id: str | None = Field(default=None, max_length=100)


class WhatIfRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: InterpretationBody | None = None
    decisions: list[DecisionDraft] = Field(default_factory=list, max_length=50)
    compilation_id: str | None = Field(default=None, max_length=200)
    # Re-evaluate stale contextual judgments with the provider when the candidate changes a requirement (explicit).
    contextual: bool | None = None
    # The challenge this fix answers: the preview then reports whether it produces the reviewer's expected outcome (decision 309).
    challenge_id: str | None = Field(default=None, max_length=200)


class AgentRevisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    contextual: bool | None = None


class ChallengeAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)
    action: ProposedAction
    preview: dict[str, Any] | None = None
    actor: str = Field(default="reviewer", min_length=1, max_length=200)


class ChallengeResolution(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)
    status: Literal["authorized", "withdrawn"]
    reference: str = Field(min_length=1, max_length=500)
    actor: str = Field(default="reviewer", min_length=1, max_length=200)


class ExamplesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    examples: list[Example] = Field(max_length=500)


class SuggestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    convention: ConventionDraft
    examples: list[Example] = Field(default_factory=list, max_length=500)


class DraftConventionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    convention: ConventionDraft
    body: InterpretationBody
    examples: list[Example] = Field(default_factory=list, max_length=500)
    contextual: bool | None = None


class AuthorizeDraftRequest(DraftConventionRequest):
    reason: str = Field(min_length=1, max_length=2000)
    actor: str = Field(default="reviewer", min_length=1, max_length=200)
    # The server's id of the agent suggestion this body started from, if any (provenance only).
    suggestion_id: str | None = Field(default=None, max_length=100)


class ActorRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    actor: str = Field(default="reviewer", min_length=1, max_length=200)


class CompileRequest(ActorRequest):
    # Contextual inference on the in-scope occurrences: None runs it when a provider is available and the
    # dataset's licensing allows; False is the script-only pipeline; True demands it (reported when unavailable).
    contextual: bool | None = None


class VersionedAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)
    actor: str = Field(default="reviewer", min_length=1, max_length=200)
    reason: str = Field(min_length=1, max_length=2000)


def _case(case_id: str) -> Case:
    try:
        return load_case(case_id)
    except KeyError as exc:
        raise HTTPException(404, f"Unknown reference-planner case {case_id!r}") from exc


def _errors(fn, *args):
    try:
        return fn(*args)
    except DecisionNotFoundError as exc:
        raise HTTPException(404, f"Decision not found: {exc}") from exc
    except DecisionConflictError as exc:
        raise HTTPException(409, str(exc)) from exc
    except PlanningError as exc:
        raise HTTPException(422, str(exc)) from exc


def _disputed_occurrence(c, o) -> bool:
    """Some reference or AI prediction disagrees with the working annotation."""
    current = c.current(o).key()
    return any(label.key() != current for label in o.references.values()) or any(p.label.key() != current for p in o.predictions)


def _disputed(c) -> int:
    return sum(_disputed_occurrence(c, o) for o in c.occurrences)


@router.get("/datasets")
def list_datasets() -> list[dict[str, Any]]:
    """The corpora the example cases come from, with their annotation versions and AI sources."""
    return load_datasets()


@router.get("/datasets/{dataset_id}/context-map")
def context_map(dataset_id: str) -> dict[str, Any]:
    """View 1's label-blind context map (MiniLM + UMAP over mention text), precomputed offline by
    scripts/build_text_context_maps.py. Reading it never runs a model."""
    if dataset_id not in {d["id"] for d in load_datasets()}:
        raise HTTPException(404, f"Unknown dataset {dataset_id!r}")
    payload = load_context_map(dataset_id)
    if not payload:
        return {"dataset_id": dataset_id, "available": False, "reason": "Not built yet: run scripts/build_text_context_maps.py"}
    # Evidence is drawn ON the map (never used to place it): per review mention, its item, whether
    # any source disagrees with the annotation under review, whether annotators split, and how many
    # distinct targets are proposed.
    position = {i: (x, y) for i, x, y in zip(payload["review"]["ids"], payload["review"]["xs"], payload["review"]["ys"], strict=True)}
    points = []
    manifest = next(d for d in load_datasets() if d["id"] == dataset_id)
    for case_id in manifest["cases"]:
        c = load_case(case_id)
        for o in c.occurrences:
            if o.id not in position:
                continue
            current = c.current(o).key()
            proposed = {current, *(label.key() for label in o.references.values()), *(p.label.key() for p in o.predictions),
                        *(vote.label.key() for vote in (o.panel.votes if o.panel else []))}
            points.append({"id": o.id, "case_id": case_id, "x": position[o.id][0], "y": position[o.id][1],
                           "disputed": _disputed_occurrence(c, o),
                           "split": o.panel.disagreement if o.panel and o.panel.disagreement != "none" else None,
                           "targets": len(proposed)})
    return {**{k: v for k, v in payload.items() if k != "review"}, "available": True, "review": points}


@router.get("/cases")
def list_cases(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [{"id": c.id, "title": c.title, "description": c.description, "medium": c.medium, "working_reference": c.working_reference,
             "references": c.references, "occurrence_count": len(c.occurrences),
             "document_count": len({o.document_id for o in c.occurrences}), "dataset_id": dataset_of(c.id),
             "prediction_sources": sorted({p.source for o in c.occurrences for p in o.predictions}),
             "disputed_count": _disputed(c),
             "annotator_split_count": sum(1 for o in c.occurrences if o.panel and o.panel.disagreement != "none"),
             "annotator_splits": dict(Counter(o.panel.disagreement for o in c.occurrences
                                              if o.panel and o.panel.disagreement != "none")),
             # Saved, active reference decisions: the item's review status (nothing is applied).
             "decision_count": sum(d.status == "active" for d in current_decisions(db, c.id)),
             # Recorded annotation conventions by state (draft / authorized / executable); none retracted.
             "convention_states": dict(Counter(item.state for item in current_conventions(db, c.id) if item.state != "retracted"))}
            for c in map(load_case, case_ids())]


@router.get("/entity-search")
def entity_search(q: str = Query(min_length=2, max_length=120)) -> dict[str, Any]:
    """EXPLICIT reviewer action: Wikidata items matching `q`, to choose a target no linker offered.
    Read-only; the chosen item is still only a draft until previewed and saved."""
    try:
        return search_entities(q)
    except KGUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc


@router.get("/cases/{case_id}/context-neighbours")
def context_neighbours(case_id: str) -> dict[str, Any]:
    """Each occurrence's most similar occurrences in its case, from the context map's cached label-blind MiniLM
    vectors (verified against the map's corpus; no model runs), or `basis: null` with the reason. Read-only."""
    _case(case_id)
    return case_neighbours(case_id)


@router.get("/cases/{case_id}/usages")
def case_usages_route(case_id: str) -> dict[str, Any]:
    """View 2's "Usages" (decision 300): read-only, label-blind, no model run."""
    _case(case_id)
    return case_usages(case_id)


@router.get("/cases/{case_id}", response_model=Case)
def get_case(case_id: str) -> Case:
    # Display only: bare Wikidata ids get their stored names (app/reference_planner/display.py).
    return display_case(_case(case_id))


@router.post("/cases/{case_id}/region")
def open_case_region(case_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    """The case as an ordinary review region (created once; idempotent). Writes the review
    population only: no repair boundary, no reference decision, no annotation change."""
    try:
        return risk_region_dict(db, ensure_region(db, _case(case_id)))
    except BridgeDriftError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/cases/{case_id}/decisions", response_model=list[Decision])
def list_decisions(case_id: str, db: Session = Depends(get_db)) -> list[Decision]:
    _case(case_id)
    return current_decisions(db, case_id)


@router.get("/cases/{case_id}/plan", response_model=Plan)
def saved_plan(case_id: str, db: Session = Depends(get_db)) -> Plan:
    return _errors(plan, _case(case_id), current_decisions(db, case_id))


@router.post("/cases/{case_id}/preview", response_model=Plan)
def preview_plan(case_id: str, request: PreviewRequest, db: Session = Depends(get_db)) -> Plan:
    """Plan saved decisions plus drafts. Read-only: nothing is stored or applied."""
    case = _case(case_id)
    saved = [d for d in current_decisions(db, case_id) if d.id not in request.without_saved_ids] if request.include_saved else []
    drafts = [Decision(**draft.model_dump(), id=f"draft-{index + 1}") for index, draft in enumerate(request.draft_decisions)]
    return _errors(plan, case, saved + drafts)


@router.post("/experimental/cases/{case_id}/verification-questions")
def experimental_verification_questions(case_id: str, request: VerificationRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    """EXPERIMENTAL (decision-sensitive verification): a few questions whose answers change the most
    downstream outcomes of the draft, each answer planned counterfactually. Read-only: nothing is
    stored or applied; an answer only becomes a decision through View 3's draft."""
    case = _case(case_id)
    if request.anchor_id not in {o.id for o in case.occurrences}:
        raise HTTPException(422, f"Unknown occurrence {request.anchor_id!r}")
    saved = [d for d in current_decisions(db, case_id) if d.id not in request.without_saved_ids]
    return _errors(verification_questions, case, saved, request.draft, request.anchor_id)


@router.post("/cases/{case_id}/decisions", response_model=Decision, status_code=201)
def save_decision(case_id: str, draft: DecisionDraft, db: Session = Depends(get_db)) -> Decision:
    _case(case_id)
    return _errors(create_decision, db, case_id, draft)


@router.patch("/decisions/{decision_id}", response_model=Decision)
def revise(decision_id: str, request: RevisionRequest, db: Session = Depends(get_db)) -> Decision:
    return _errors(revise_decision, db, decision_id, request.expected_version, request.decision, request.reason)


@router.post("/decisions/{decision_id}/revert", response_model=Decision)
def revert(decision_id: str, request: VersionedAction, db: Session = Depends(get_db)) -> Decision:
    return _errors(revert_decision, db, decision_id, request.expected_version, request.actor, request.reason)


@router.post("/decisions/{decision_id}/retract", response_model=Decision)
def retract(decision_id: str, request: VersionedAction, db: Session = Depends(get_db)) -> Decision:
    return _errors(retract_decision, db, decision_id, request.expected_version, request.actor, request.reason)


@router.get("/cases/{case_id}/conventions", response_model=list[Convention])
def list_conventions(case_id: str, db: Session = Depends(get_db)) -> list[Convention]:
    _case(case_id)
    return current_conventions(db, case_id)


@router.post("/cases/{case_id}/conventions", response_model=Convention, status_code=201)
def save_convention(case_id: str, draft: ConventionDraft, db: Session = Depends(get_db)) -> Convention:
    """Record a convention as a draft. Text only: no decision, plan or annotation changes."""
    _case(case_id)
    return _errors(create_convention, db, case_id, draft)


@router.patch("/conventions/{convention_id}", response_model=Convention)
def revise_convention_text(convention_id: str, request: ConventionRevision, db: Session = Depends(get_db)) -> Convention:
    return _errors(revise_convention, db, convention_id, request.expected_version, request.convention, request.reason)


@router.post("/conventions/{convention_id}/authorize", response_model=Convention)
def authorize(convention_id: str, request: VersionedAction, db: Session = Depends(get_db)) -> Convention:
    return _errors(authorize_convention, db, convention_id, request.expected_version, request.actor, request.reason)


@router.post("/conventions/{convention_id}/revert", response_model=Convention)
def revert_convention_change(convention_id: str, request: VersionedAction, db: Session = Depends(get_db)) -> Convention:
    return _errors(revert_convention, db, convention_id, request.expected_version, request.actor, request.reason)


@router.post("/conventions/{convention_id}/retract", response_model=Convention)
def retract_convention_text(convention_id: str, request: VersionedAction, db: Session = Depends(get_db)) -> Convention:
    return _errors(retract_convention, db, convention_id, request.expected_version, request.actor, request.reason)


@router.get("/conventions/{convention_id}/versions")
def convention_versions(convention_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return _errors(convention_history, db, convention_id)


# ---- convention interpretation and compilation --------------------------------------------------

@router.get("/compiler")
def compiler_status(case_id: str | None = Query(default=None, max_length=200)) -> dict[str, Any]:
    """Whether the convention compiler agent can run here (a reviewer can always write an interpretation),
    and, for a case, whether contextual inference may run on its source text (licensing and provider)."""
    ok, reason, model = compiler_available()
    out: dict[str, Any] = {"available": ok, "reason": reason, "model": model}
    if case_id:
        _case(case_id)
        provider, why = provider_for(case_id)
        allowed, policy = provider_policy(case_id)
        out["contextual"] = {"available": provider is not None, "reason": why, "model": provider.model if provider else None,
                             "source": provider.source if provider else None, "licensing_allows": allowed, "licensing": policy}
    return out


@router.get("/conventions/{convention_id}/interpretations", response_model=list[Interpretation])
def list_interpretations(convention_id: str, db: Session = Depends(get_db)) -> list[Interpretation]:
    return _errors(interpretations_of, db, convention_id)


def _relation_kg(case_id: str):
    """The KG that checks an agent's proposed target relations: the one a compile action reads (live
    Wikidata, or recorded answers in tests); None when there is none for this case."""
    try:
        return compile_kg(case_id)
    except (FileNotFoundError, KGUnavailable):
        return None


@router.post("/conventions/{convention_id}/interpretations/propose", response_model=Interpretation, status_code=201)
def agent_interpretation(convention_id: str, request: ActorRequest, db: Session = Depends(get_db)) -> Interpretation:
    """EXPLICIT agent action: the compiler proposes a structured interpretation (stored as proposed)."""
    convention = _errors(get_convention, db, convention_id)
    if convention.status != "authorized":
        raise HTTPException(409, f"Convention {convention_id} is {convention.status}; only an authorized convention can be interpreted")
    try:
        body, proposer = propose_interpretation(_case(convention.case_id), convention.model_dump(), convention_text(convention.model_dump()),
                                                kg=_relation_kg(convention.case_id))
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    except Exception as exc:  # the provider failed or returned an invalid structure
        raise HTTPException(502, f"The compiler failed: {type(exc).__name__}: {str(exc)[:300]}") from exc
    return _errors(create_interpretation, db, convention_id, body, Proposer(**proposer), request.actor)


@router.post("/conventions/{convention_id}/interpretations", response_model=Interpretation, status_code=201)
def reviewer_interpretation(convention_id: str, body: InterpretationBody, db: Session = Depends(get_db)) -> Interpretation:
    """A reviewer-written interpretation (stored as proposed, by the reviewer)."""
    return _errors(create_interpretation, db, convention_id, body, Proposer(kind="reviewer"), "reviewer")


@router.patch("/interpretations/{interpretation_id}", response_model=Interpretation)
def revise_interpretation_body(interpretation_id: str, request: InterpretationRevision, db: Session = Depends(get_db)) -> Interpretation:
    return _errors(revise_interpretation, db, interpretation_id, request.expected_version, request.body, "reviewer", request.reason,
                   request.challenge_ids, request.suggestion_id)


@router.post("/interpretations/{interpretation_id}/approve", response_model=Interpretation)
def approve(interpretation_id: str, request: VersionedAction, db: Session = Depends(get_db)) -> Interpretation:
    return _errors(approve_interpretation, db, interpretation_id, request.expected_version, request.actor, request.reason)


@router.post("/interpretations/{interpretation_id}/reject", response_model=Interpretation)
def reject(interpretation_id: str, request: VersionedAction, db: Session = Depends(get_db)) -> Interpretation:
    return _errors(reject_interpretation, db, interpretation_id, request.expected_version, request.actor, request.reason)


@router.post("/interpretations/{interpretation_id}/revert", response_model=Interpretation)
def revert_interpretation_change(interpretation_id: str, request: VersionedAction, db: Session = Depends(get_db)) -> Interpretation:
    return _errors(revert_interpretation, db, interpretation_id, request.expected_version, request.actor, request.reason)


@router.get("/interpretations/{interpretation_id}/versions")
def interpretation_versions(interpretation_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return _errors(interpretation_history, db, interpretation_id)


@router.post("/interpretations/{interpretation_id}/compile", response_model=CompilationView, status_code=201)
def compile_(interpretation_id: str, request: CompileRequest, db: Session = Depends(get_db)) -> CompilationView:
    """EXPLICIT action: resolve targets (may read live Wikidata), run contextual inference on the in-scope
    occurrences when a provider is available and the dataset's licensing allows (or when requested), store
    what the KG and the model answered, and return the proposal with its verification. Writes no decision
    and changes no annotation."""
    try:
        case_id = _errors(get_interpretation, db, interpretation_id).case_id
        return _errors(compile_interpretation, db, interpretation_id, compile_kg(case_id), request.actor, request.contextual)
    except (KGUnavailable, FileNotFoundError) as exc:
        raise HTTPException(503, str(exc)) from exc
    except Exception as exc:  # the provider failed or returned an invalid structure
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(502, f"Contextual inference failed: {type(exc).__name__}: {str(exc)[:300]}") from exc


@router.get("/interpretations/{interpretation_id}/compilation", response_model=CompilationView | None)
def latest(interpretation_id: str, db: Session = Depends(get_db)) -> CompilationView | None:
    """The latest compilation, recomputed offline against the current saved decisions (read-only)."""
    return _errors(latest_compilation, db, interpretation_id)


@router.get("/compilations/{compilation_id}", response_model=CompilationView)
def compilation(compilation_id: str, db: Session = Depends(get_db)) -> CompilationView:
    return _errors(get_compilation, db, compilation_id)


# ---- Teach by examples: authoring the same structured convention from marked occurrences ------------

def _example_errors(case: Case, examples: list[Example]) -> None:
    if errors := check_examples(examples, case):
        raise HTTPException(422, "; ".join(errors))


@router.post("/cases/{case_id}/examples/scope")
def example_scope(case_id: str, draft: ScopeDraft) -> dict[str, Any]:
    """Read-only: which occurrences each condition matches, and how the marked examples fare."""
    case = _case(case_id)
    _example_errors(case, draft.examples)
    return scope_report(case, draft)


@router.post("/cases/{case_id}/examples/suggest-scope")
def example_scope_suggestion(case_id: str, request: ExamplesRequest) -> dict[str, Any]:
    """Read-only, deterministic: conditions that separate the marked examples (a suggestion to edit)."""
    case = _case(case_id)
    _example_errors(case, request.examples)
    return suggest_scope(case, request.examples)


@router.post("/cases/{case_id}/examples/suggest-convention")
def example_agent_suggestion(case_id: str, request: SuggestionRequest) -> dict[str, Any]:
    """EXPLICIT agent action: the compiler agent suggests an interpretation from the reviewer's text and
    examples. Nothing is stored; 503 when no agent is configured (author it by hand instead)."""
    case = _case(case_id)
    _example_errors(case, request.examples)
    payload = request.convention.model_dump()
    text = convention_text(payload)
    # The reviewer's intent, recovered from their words and the population (decision 304): one bounded call, only
    # when the dataset's text may reach the provider. Its failure never blocks the interpretation; it is reported.
    intent, intent_note = None, None
    allowed, policy = provider_policy(case_id)
    if not allowed:
        intent_note = f"Not recovered: this dataset's text is not sent to a provider ({policy})."
    else:
        try:
            client, model = provider_client()
            intent = recover_intent(case, text, client, model)
        except RuntimeError as exc:
            raise HTTPException(503, str(exc)) from exc
        except Exception as exc:  # the provider failed or returned an invalid structure: interpret from the words alone
            intent_note = f"Not recovered ({type(exc).__name__}); the reading follows your words only."
    try:
        body, proposer = propose_interpretation(case, payload, text, examples=example_prompt(case, request.examples),
                                                kg=_relation_kg(case_id), intent=intent)
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    except Exception as exc:  # the provider failed or returned an invalid structure
        raise HTTPException(502, f"The compiler failed: {type(exc).__name__}: {str(exc)[:300]}") from exc
    fidelity_note = None
    if intent is not None:
        # Decision 320: the agent's statements are checked against the reviewer's words (one bounded call); what departs
        # is withheld or replaced by the words until the reviewer approves it. A failed check leaves every agent
        # statement non-binding guidance, as it is anyway; it never blocks the interpretation.
        try:
            client, model = provider_client()
            intent = check_fidelity(body, intent, text, client, model)
        except Exception as exc:
            fidelity_note = f"Not checked against your words ({type(exc).__name__}); the AI's reading only guides, it never binds."
        body = apply_intent(body, intent, convention_text=text)
        proposer = {**proposer, "intent": {"model": intent.model, "prompt_version": intent.prompt_version, "cached": intent.cached,
                                           "fidelity": {"checked": intent.fidelity_checked, "prompt_version": FIDELITY_VERSION,
                                                        "flagged": sum(1 for k in intent.kinds if k.fidelity and k.fidelity.departs)
                                                                   + int(bool(intent.principle_fidelity and intent.principle_fidelity.departs)) + len(intent.replaced)}}}
    return {"suggestion_id": remember_suggestion(case_id, body, proposer), "body": body.model_dump(mode="json"), "proposed_by": proposer,
            "intent": intent.model_dump(mode="json") if intent is not None else None, "intent_note": intent_note, "fidelity_note": fidelity_note}


@router.post("/cases/{case_id}/convention-drafts/preview")
def draft_preview(case_id: str, request: DraftConventionRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    """NON-DESTRUCTIVE: what a convention being authored would propose and how it is verified, as a
    compilation would. Writes nothing to the database; may read Wikidata (an explicit action)."""
    _case(case_id)
    try:
        return _errors(preview_draft, db, case_id, request.convention, request.body, request.examples, compile_kg(case_id), request.contextual)
    except (KGUnavailable, FileNotFoundError) as exc:
        raise HTTPException(503, str(exc)) from exc
    except Exception as exc:  # the provider failed or returned an invalid structure
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(502, f"Contextual inference failed: {type(exc).__name__}: {str(exc)[:300]}") from exc


@router.post("/cases/{case_id}/convention-drafts/authorize", status_code=201)
def authorize_draft(case_id: str, request: AuthorizeDraftRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    """The reviewer's EXPLICIT authorization: records and authorizes the convention text and proposes its
    interpretation, with the examples as provenance. The interpretation must still be approved."""
    _case(case_id)
    proposer = proposer_for(case_id, request.body, request.suggestion_id)
    convention, interpretation = _errors(authorize_from_examples, db, case_id, request.convention, request.body, request.examples,
                                         proposer, request.actor, request.reason)
    return {"convention": convention.model_dump(mode="json"), "interpretation": interpretation.model_dump(mode="json")}


# ---- consequence-driven steering (View 4 challenges) ------------------------------------------------

@router.post("/interpretations/{interpretation_id}/challenges", response_model=Challenge, status_code=201)
def challenge(interpretation_id: str, request: ChallengeRequest, db: Session = Depends(get_db)) -> Challenge:
    """Record a reviewer's challenge of compiled outcomes, pinned to the compilation it was raised on."""
    return _errors(create_challenge, db, interpretation_id, request)


@router.post("/cases/{case_id}/study-reset")
def study_reset(case_id: str, prepare: bool = Query(False), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Usability-study sessions: delete this case's conventions, interpretations, compilations, challenges and decisions
    with their history, so the next participant starts clean. With prepare=true, then authorize the case's prepared
    convention (its exact text, proposed reading and accepted examples), as View 3's authorization does; the reading
    still awaits approval. Refused unless the server enables it (decision 316)."""
    from app.core.config import get_settings  # noqa: PLC0415
    from app.reference_planner.study import prepared, reset_case  # noqa: PLC0415

    if not get_settings().study_reset_enabled:
        raise HTTPException(403, "Study reset is disabled; start the server with STUDY_RESET_ENABLED=1 for a study session.")
    _case(case_id)
    if prepare:
        try:
            spec = prepared(case_id)
        except KeyError as exc:
            raise HTTPException(404, f"No prepared study convention for {case_id!r}") from exc
    removed = reset_case(db, case_id)
    if not prepare:
        return {"case_id": case_id, "removed": removed, "prepared": None}
    made = authorize_draft(case_id, AuthorizeDraftRequest(**spec, reason="study setup: the prepared convention and accepted examples",
                                                          actor="study setup"), db)
    return {"case_id": case_id, "removed": removed, "prepared": {"convention_id": made["convention"]["id"],
                                                                  "interpretation_id": made["interpretation"]["id"]}}


@router.get("/cases/{case_id}/challenges", response_model=list[Challenge])
def list_challenges(case_id: str, db: Session = Depends(get_db)) -> list[Challenge]:
    _case(case_id)
    return challenges_of(db, case_id)


@router.get("/challenges/{challenge_id}", response_model=Challenge)
def read_challenge(challenge_id: str, db: Session = Depends(get_db)) -> Challenge:
    return _errors(get_challenge, db, challenge_id)


@router.get("/challenges/{challenge_id}/suggestions")
def challenge_suggestions(challenge_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Candidate refinements (never authorized), each with the exact occurrences it affects. Read-only."""
    return _errors(suggestions, db, challenge_id)


@router.post("/challenges/{challenge_id}/agent-revision")
def challenge_agent_revision(challenge_id: str, request: AgentRevisionRequest | None = None, db: Session = Depends(get_db)) -> dict[str, Any]:
    """EXPLICIT agent action (P3): at most one reusable semantic refinement answering this challenge, checked
    against the counterexample, the accepted examples and the exact what-if, or no_generalization. Nothing
    is stored; preview it (what-if) and authorize it in View 3 like any refinement. 503 when no agent is
    configured."""
    try:
        return _errors(agent_revision, db, challenge_id, None, _relation_kg, (request.contextual if request else None))
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:  # the provider failed or returned an invalid structure
        raise HTTPException(502, f"The compiler failed: {type(exc).__name__}: {str(exc)[:300]}") from exc


class AssistRequest(BaseModel):
    peers: bool = True  # also read the other repairs for the same problem (False: only the challenged occurrence)


@router.post("/challenges/{challenge_id}/assist")
def challenge_assist(challenge_id: str, request: AssistRequest | None = None, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Runs when the reviewer challenges a repair (their click): reads the challenged occurrence and its peers for
    them — the entity their note identifies, whether the text supports the note, a contradicted clause of the
    convention, and the peers with the same problem — every answer checked against the candidates, the sources
    and the convention. Read-only; deterministic (candidates and shared-context peers) without a provider."""
    try:
        return _errors(assist, db, challenge_id, None, _relation_kg, request.peers if request else True)
    except HTTPException:
        raise
    except Exception as exc:  # the provider failed or returned an invalid structure
        raise HTTPException(502, f"The AI step failed: {type(exc).__name__}: {str(exc)[:300]}") from exc


@router.post("/challenges/{challenge_id}/reassess-target")
def challenge_reassess_target(challenge_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    """EXPLICIT action for a wrong-target challenge: contextual candidate reassessment of the challenged
    occurrences, with the rejected target excluded and the reviewer's feedback as a constraint. Returns a
    reviewer decision to preview; nothing is stored. 503 when contextual inference is unavailable."""
    try:
        return _errors(reassess_target, db, challenge_id, None, _relation_kg)
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:  # the provider failed or returned an invalid structure
        raise HTTPException(502, f"Contextual reassessment failed: {type(exc).__name__}: {str(exc)[:300]}") from exc


@router.patch("/challenges/{challenge_id}", response_model=Challenge)
def draft_challenge_action(challenge_id: str, request: ChallengeAction, db: Session = Depends(get_db)) -> Challenge:
    return _errors(draft_action, db, challenge_id, request.expected_version, request.action, request.preview, request.actor)


@router.post("/challenges/{challenge_id}/resolve", response_model=Challenge)
def resolve(challenge_id: str, request: ChallengeResolution, db: Session = Depends(get_db)) -> Challenge:
    return _errors(resolve_challenge, db, challenge_id, request.expected_version, request.status, request.reference, request.actor)


@router.post("/interpretations/{interpretation_id}/what-if")
def what_if_preview(interpretation_id: str, request: WhatIfRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    """NON-DESTRUCTIVE preview: the current interpretation version against a refined body and/or
    drafted decisions, over the same pinned compilation. Nothing is stored or applied."""
    try:
        return _errors(what_if, db, interpretation_id, request.body, request.decisions, request.compilation_id, request.contextual, _relation_kg, request.challenge_id)
    except HTTPException:
        raise
    except Exception as exc:  # the provider failed or returned an invalid structure
        raise HTTPException(502, f"Contextual re-evaluation failed: {type(exc).__name__}: {str(exc)[:300]}") from exc


@router.get("/decisions/{decision_id}/versions")
def versions(decision_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return _errors(decision_history, db, decision_id)
