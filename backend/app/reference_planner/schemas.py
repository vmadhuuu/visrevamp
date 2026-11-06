"""Contracts of the reference-aware repair planner (mirrored in frontend/src/types/referencePlan.ts).

Vocabulary
- Occurrence: one annotated mention in its source context, with whatever evidence the dataset
  has: AI predictions with candidates and provenance (at least the working source's), optional
  human references, and an optional anonymous annotator panel. No dataset needs a second
  reference; none is invented when it has none.
- Working annotation (`current` everywhere in this package): the label under repair, read from the
  source named by the case's `working_reference`. That source may be a human reference (the AIDA
  fixtures repair the AIDA annotation) or an AI prediction source (an AI annotation run under
  repair, with or without references). Every other source is evidence that may dispute it.
  (The table workspace calls the label under repair `current_predicted_entity` because there it
  comes from an AI annotation run; see TECHNICAL_DESIGN.md, "What current means".)
- Decision: a human authority decision with an explicit scope. Kinds:
  select_reference (adopt one source's labels: a reference, or an AI prediction source when a
  dataset has no second reference), nil_policy (how link-vs-NIL disputes are
  settled), explicit_label (a specific target, which may be a missing KB target), confirm_current
  (a counterexample: the working label is right here), defer (decide later), forbid_label (a
  standing constraint: a label may not be assigned in this scope, e.g. an incompatible context).
- Plan: the deterministic consequence of the active decisions for every occurrence; computing it
  never commits anything.
- Convention: a human-written annotation convention (guideline) for a case: what the reviewer
  intends, where it applies, at which granularity, on whose authority, with which exceptions. It is
  recorded text with its own versioned ledger (conventions.py); the planner never reads it and
  nothing compiles it. A decision may cite an AUTHORIZED convention it implements
  (`convention_id`); a convention is "referenced" when an active saved decision cites it. Citation is
  not compilation: an interpretation (interpretation.py) states structurally what the convention
  means, and a compilation (compilation.py) resolves and independently verifies it.

Optional fields added after the first fixtures are left out of serialisation when empty, so the
digests of cases bridged earlier (region_bridge.case_digest) do not change.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# Request size limits: decisions arrive from clients; bound every free-text field and list.
TEXT = 2000
NAME = 200
IDS = 500


class Label(Strict):
    """An annotation target. `missing` names a target the KB lacks without inventing an entity id."""

    kind: Literal["entity", "nil", "missing"]
    id: str | None = Field(default=None, max_length=NAME)
    title: str | None = Field(default=None, max_length=NAME)
    description: str | None = Field(default=None, max_length=TEXT)

    @model_validator(mode="after")
    def _shape(self) -> Label:
        if self.kind == "entity" and not self.id:
            raise ValueError("an entity label needs a KB id")
        if self.kind != "entity" and self.id:
            raise ValueError(f"a {self.kind} label must not carry a KB id")
        if self.kind == "missing" and not (self.description or self.title):
            raise ValueError("a missing target must be described")
        return self

    def key(self) -> str:
        return f"entity:{self.id}" if self.kind == "entity" else f"{self.kind}:{(self.description or self.title or '').strip().lower()}"


class Prediction(Strict):
    source: str
    label: Label
    score: float | None = None
    margin: float | None = None
    candidates: list[dict] = Field(default_factory=list)
    provenance: dict = Field(default_factory=dict)


class AnnotatorVote(Strict):
    """How many anonymous annotators marked `surface` (at `start`..`end` in the source text) with `label`."""

    label: Label
    annotators: int = Field(ge=1)
    surface: str
    start: int | None = None
    end: int | None = None


class AnnotatorPanel(Strict):
    """Anonymous multi-annotator evidence for one mention, as a dataset publishes it: who chose what is
    unknown, only how many did. `disagreement` describes the split, never which side is right:
    none (all `size` annotators marked the same span with the same entity), entity (same span,
    different entities), boundary (overlapping spans of different extent), detection (fewer than
    `size` annotators marked any span here), or mixed (more than one of these)."""

    size: int = Field(ge=1)
    votes: list[AnnotatorVote] = Field(min_length=1)
    marked_by: int = Field(ge=0)
    disagreement: Literal["none", "entity", "boundary", "detection", "mixed"]


class TableCell(Strict):
    """Where a table occurrence sits in its real source table, as the native renderer needs it.

    `headers` are the source's own headers (empty where the source does not verify one; never an
    anonymised "colN"); `rows` is a window of the table's rows, the occurrence's own row at
    `target_row_offset`. `provenance` says where the headers and caption come from."""

    table_id: str
    row_index: int = Field(ge=0)
    column_index: int = Field(ge=0)
    headers: list[str]
    caption: str = ""
    rows: list[list[str]] = Field(min_length=1)
    target_row_offset: int = Field(ge=0)
    provenance: dict = Field(default_factory=dict)

    @model_validator(mode="after")
    def _shape(self) -> TableCell:
        if self.target_row_offset >= len(self.rows):
            raise ValueError("target_row_offset is outside the row window")
        if any(len(row) != len(self.headers) for row in self.rows) or self.column_index >= len(self.headers):
            raise ValueError("every row must have one value per header, and the cell's column must exist")
        return self


class Occurrence(Strict):
    """One existing entity link under review. Text occurrences carry `context.left/right`; table
    occurrences carry their `cell` (sources.py reads either; the planner never looks)."""

    id: str
    document_id: str
    document_title: str = ""
    surface: str
    context: dict[str, str] = Field(default_factory=dict)
    features: dict[str, str] = Field(default_factory=dict)
    # Optional: a dataset may have no human reference at all; a reference may skip some mentions.
    references: dict[str, Label] = Field(default_factory=dict)
    predictions: list[Prediction] = Field(default_factory=list)
    panel: AnnotatorPanel | None = Field(default=None, exclude_if=lambda value: value is None)
    cell: TableCell | None = Field(default=None, exclude_if=lambda value: value is None)


class ReferenceUsage(Strict):
    reference: str
    entity_id: str
    title: str
    counted_over: str
    linked_mentions: int


class Case(Strict):
    """A population of occurrences under review. `working_reference` names the source of the labels
    under repair: one of `references`, or an AI prediction source. `references` describes the human
    reference sources the case has, which may be none."""

    id: str
    title: str
    description: str = ""
    # The source container of every occurrence (sources.py): "text" (documents) or "table" (cells).
    medium: Literal["text", "table"] = Field(default="text", exclude_if=lambda value: value == "text")
    working_reference: str
    references: dict[str, str]
    occurrences: list[Occurrence]
    reference_usage: list[ReferenceUsage] = Field(default_factory=list)
    provenance: dict = Field(default_factory=dict)

    @model_validator(mode="after")
    def _working_labels(self) -> Case:
        missing = [o.id for o in self.occurrences if self._working(o) is None]
        if missing:
            raise ValueError(f"occurrences without a working ({self.working_reference}) label: {missing}")
        wrong = [o.id for o in self.occurrences if (o.cell is not None) != (self.medium == "table")]
        if wrong:
            raise ValueError(f"a {self.medium} case's occurrences must {'' if self.medium == 'table' else 'not '}carry a table cell: {wrong}")
        return self

    def _working(self, occurrence: Occurrence) -> Label | None:
        if self.working_reference in occurrence.references:
            return occurrence.references[self.working_reference]
        return next((p.label for p in occurrence.predictions if p.source == self.working_reference), None)

    def current(self, occurrence: Occurrence) -> Label:
        label = self._working(occurrence)
        assert label is not None  # guaranteed by _working_labels
        return label


class Condition(Strict):
    """One test on an occurrence. `feature` reads `Occurrence.features[key]`, so any label-free
    grouping a dataset provides (a desk, a table layout, a section) can bound a scope."""

    field: Literal["context", "document_title", "surface", "ner", "feature"]
    key: str | None = Field(default=None, max_length=NAME)
    op: Literal["contains", "not_contains", "equals"]
    value: str = Field(min_length=1, max_length=NAME)

    @model_validator(mode="after")
    def _shape(self) -> Condition:
        if (self.field == "feature") != bool(self.key):
            raise ValueError("a feature condition needs the feature key, and only a feature condition takes one")
        return self


class Scope(Strict):
    """Where a decision applies. Precedence: annotation > document > subgroup = similar > corpus.

    Every scope except `annotation` is limited to `surface` (normalised) unless `cross_surface`;
    `corpus` and `cross_surface` both require a written justification.
    """

    kind: Literal["annotation", "document", "subgroup", "similar", "corpus"]
    occurrence_ids: list[str] = Field(default_factory=list, max_length=IDS)
    document_ids: list[str] = Field(default_factory=list, max_length=IDS)
    conditions: list[Condition] = Field(default_factory=list, max_length=20)
    positive_ids: list[str] = Field(default_factory=list, max_length=IDS)
    counterexample_ids: list[str] = Field(default_factory=list, max_length=IDS)
    threshold: float = Field(default=0.2, ge=0.0, le=1.0)
    surface: str | None = Field(default=None, max_length=NAME)
    cross_surface: bool = False
    justification: str | None = Field(default=None, max_length=TEXT)

    @model_validator(mode="after")
    def _shape(self) -> Scope:
        need = {"annotation": self.occurrence_ids, "document": self.document_ids,
                "subgroup": self.conditions, "similar": self.positive_ids}
        if self.kind in need and not need[self.kind]:
            raise ValueError(f"a {self.kind} scope needs its members or conditions")
        if self.kind != "annotation" and not self.surface and not self.cross_surface:
            raise ValueError("non-annotation scopes must name a surface or set cross_surface")
        if (self.kind == "corpus" or self.cross_surface) and not (self.justification or "").strip():
            raise ValueError("corpus-wide or cross-surface scope requires a justification")
        if set(self.positive_ids) & set(self.counterexample_ids):
            raise ValueError("an occurrence cannot be both a positive seed and a counterexample")
        return self


DecisionKind = Literal["select_reference", "nil_policy", "explicit_label", "confirm_current", "defer", "forbid_label"]
NilPolicy = Literal["keep_nil", "link_from_sources"]


class DecisionDraft(Strict):
    """What a reviewer submits. The ledger adds id, version, status and timestamps."""

    kind: DecisionKind
    scope: Scope
    reference: str | None = Field(default=None, max_length=NAME)
    nil_policy: NilPolicy | None = None
    sources: list[str] = Field(default_factory=list, max_length=20)
    label: Label | None = None
    exclude_ids: list[str] = Field(default_factory=list, max_length=IDS)
    rationale: str = Field(min_length=1, max_length=TEXT)
    # Self-asserted: there is no authentication yet (as in the rest of the app).
    actor: str = Field(default="reviewer", min_length=1, max_length=NAME)
    # The authorized convention this decision implements, if any. Provenance only: the planner never
    # reads it (left out when empty, so earlier decisions and plan fingerprints are unchanged).
    convention_id: str | None = Field(default=None, max_length=NAME, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def _shape(self) -> DecisionDraft:
        if self.kind == "select_reference" and not self.reference:
            raise ValueError("select_reference needs a reference")
        if self.kind == "nil_policy":
            if not self.nil_policy:
                raise ValueError("nil_policy needs a policy")
            if self.nil_policy == "link_from_sources" and not self.sources:
                raise ValueError("link_from_sources needs ordered sources (references or prediction sources)")
        if self.kind in ("explicit_label", "forbid_label") and self.label is None:
            raise ValueError(f"{self.kind} needs a label")
        if self.kind not in ("explicit_label", "forbid_label") and self.label is not None:
            raise ValueError("only explicit_label and forbid_label carry a label")
        if self.kind == "forbid_label" and self.label is not None and self.label.kind == "missing":
            raise ValueError("forbid_label applies to entity or NIL labels")
        return self


class Decision(DecisionDraft):
    id: str = Field(max_length=NAME)
    version: int = 1
    status: Literal["active", "retracted"] = "active"
    created_at: datetime | None = None


OutcomeStatus = Literal["changed", "retained", "blocked", "conflicting", "unresolved"]


class Blocked(Strict):
    decision_id: str
    would_assign: Label
    by: Literal["exclusion", "counterexample", "more_specific_decision", "constraint", "deferral"]
    detail: str


class Outcome(Strict):
    occurrence_id: str
    status: OutcomeStatus
    current: Label  # the working annotation (case.working_reference), not an AI prediction
    proposed: Label | None = None
    reason: str
    decided_by: list[str] = Field(default_factory=list)
    conflicting: list[dict] = Field(default_factory=list)
    blocked: list[Blocked] = Field(default_factory=list)
    dispute: dict[str, Label] = Field(default_factory=dict)


class Plan(Strict):
    case_id: str
    decisions: dict[str, int]
    counts: dict[OutcomeStatus, int]
    outcomes: list[Outcome]
    # decision id -> how many mentions its scope holds: in (prescribing), excluded, stopped
    reach: dict[str, dict[Literal["in", "excluded", "stopped"], int]] = Field(default_factory=dict)
    # decision id -> the exact occurrence ids behind `reach`: where its scope holds (in), lists an
    # exception (excluded) or is stopped by a counterexample (stopped). Applicability, not effect:
    # an in-scope decision may change nothing (no opinion, agreement, a more specific decision).
    scope_members: dict[str, dict[Literal["in", "excluded", "stopped"], list[str]]] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    fingerprint: str
    committed: Literal[False] = False


ConventionStatus = Literal["draft", "authorized", "retracted"]


class ConventionDraft(Strict):
    """A human-written annotation convention as the reviewer submits it. Free text throughout: nothing
    parses, checks or compiles it into a decision."""

    statement: str = Field(min_length=1, max_length=TEXT)
    applies_when: str = Field(default="", max_length=TEXT)
    granularity: str = Field(default="", max_length=TEXT)
    authority: str = Field(default="", max_length=TEXT)
    exceptions: str = Field(default="", max_length=TEXT)
    actor: str = Field(default="reviewer", min_length=1, max_length=NAME)


class Convention(ConventionDraft):
    id: str = Field(max_length=NAME)
    case_id: str
    version: int = 1
    status: ConventionStatus = "draft"
    created_at: datetime | None = None
    # Derived, not stored: active saved decisions citing this convention. "referenced" means it is
    # authorized and at least one of them exists; it does not mean compiled or verified execution.
    implemented_by: list[str] = Field(default_factory=list)
    state: Literal["draft", "authorized", "referenced", "retracted"] = "draft"
