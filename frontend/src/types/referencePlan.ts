/**
 * Reference-aware repair planner contracts (backend/app/reference_planner/schemas.py, API
 * /api/reference-plans). The governance UI (src/governance) reads cases through these types and
 * nothing dataset-specific: references are optional, AI predictions may be the only source.
 */

/** An annotation target. `missing` describes a target the KB lacks; it never carries an id. */
export type PlanLabel =
  | { kind: "entity"; id: string; title?: string | null; description?: string | null }
  | { kind: "nil"; id?: null; title?: string | null; description?: string | null }
  | { kind: "missing"; id?: null; title?: string | null; description?: string | null };

export type PlanPrediction = {
  source: string;
  label: PlanLabel;
  score: number | null;
  margin: number | null;
  candidates: Array<{ label: PlanLabel; score: number }>;
  provenance: Record<string, unknown>;
};

/** How many anonymous annotators marked a span with a label (who chose what is not published). */
export type AnnotatorVote = { label: PlanLabel; annotators: number; surface: string; start?: number | null; end?: number | null };

/** Anonymous multi-annotator evidence for one mention; `disagreement` describes the split, not who is right. */
export type AnnotatorPanel = {
  size: number;
  votes: AnnotatorVote[];
  marked_by: number;
  disagreement: "none" | "entity" | "boundary" | "detection" | "mixed";
};

/** Where a table occurrence sits in its real source table (backend schemas.TableCell). */
export type PlanTableCell = {
  table_id: string;
  row_index: number;
  column_index: number;
  /** The source's own headers; empty where the source does not verify one (never "colN"). */
  headers: string[];
  caption: string;
  /** A window of the table's rows; the occurrence's row is at `target_row_offset`. */
  rows: string[][];
  target_row_offset: number;
  provenance: Record<string, unknown>;
};

export type PlanOccurrence = {
  id: string;
  document_id: string;
  document_title: string;
  surface: string;
  context: { left?: string; right?: string };
  features: Record<string, string>;
  /** Labels from each human reference the dataset has (possibly none, possibly not every mention). */
  references: Record<string, PlanLabel>;
  predictions: PlanPrediction[];
  panel?: AnnotatorPanel;
  /** Table occurrences only: the cell in its real table (text occurrences carry `context` instead). */
  cell?: PlanTableCell;
};

export type ReferenceUsage = {
  reference: string;
  entity_id: string;
  title: string;
  counted_over: string;
  linked_mentions: number;
};

export type PlanCase = {
  id: string;
  title: string;
  description: string;
  /** The source container of every occurrence; absent means "text". */
  medium?: "text" | "table";
  working_reference: string;
  references: Record<string, string>;
  occurrences: PlanOccurrence[];
  reference_usage: ReferenceUsage[];
  provenance: Record<string, unknown>;
};

export type PlanCaseSummary = Pick<PlanCase, "id" | "title" | "description" | "working_reference" | "references" | "medium"> & {
  occurrence_count: number;
  document_count: number;
  /** The dataset (corpus) this repair opportunity belongs to. */
  dataset_id?: string | null;
  prediction_sources?: string[];
  /** Mentions where a reference or AI prediction disagrees with the working annotation. */
  disputed_count?: number;
  /** Mentions whose annotator panel was not unanimous (mention, span or entity). */
  annotator_split_count?: number;
  /** The same splits by kind (entity, boundary, detection, mixed). */
  annotator_splits?: Partial<Record<"entity" | "boundary" | "detection" | "mixed", number>>;
  /** Saved, active reference decisions: the item's review status (nothing is applied). */
  decision_count?: number;
  /** Recorded annotation conventions by state (retracted ones are not counted). */
  convention_states?: Partial<Record<Exclude<ConventionState, "retracted">, number>>;
};

/** One review mention on View 1's context map: placed by its text alone; evidence drawn on top. */
export type ContextMapPoint = {
  id: string;
  case_id: string;
  x: number;
  y: number;
  /** Some reference or AI prediction disagrees with the annotation under review. */
  disputed: boolean;
  /** The annotator panel's split, when the dataset has one and it was not unanimous. */
  split: "entity" | "boundary" | "detection" | "mixed" | null;
  /** Distinct targets proposed by all sources (the annotation under review included). */
  targets: number;
};

/** A text dataset's label-blind context map (MiniLM sentence embeddings, UMAP), precomputed offline. */
export type ContextMap = {
  dataset_id: string;
  available: boolean;
  reason?: string;
  encoder_version?: string;
  projection_version?: string;
  corpus_source?: string;
  corpus_count?: number;
  evaluation?: Record<string, number | null>;
  /** Every corpus mention's position (density background), in [0, 1]. */
  corpus?: { xs: number[]; ys: number[] };
  review?: ContextMapPoint[];
};

/** A corpus the planner's cases come from; references and AI sources are versions of it, not datasets. */
export type PlanDataset = {
  id: string;
  name: string;
  modality: "text" | "table";
  task: string;
  /** Sources withheld from review as evaluation gold (named only; their labels never reach the client). */
  evaluation_withheld?: string[];
  split: string;
  status: "integrated" | "prototype";
  status_note: string;
  annotation_versions: Array<{ source: string; kind: "reference" | "prediction"; label: string; description: string }>;
  /** Anonymous annotator panel the dataset publishes, if any. */
  annotator_panel?: { size: number; description: string } | null;
  cases: string[];
};

export type PlanCondition = {
  /** `feature` reads `PlanOccurrence.features[key]`: any label-free grouping a dataset provides. */
  field: "context" | "document_title" | "surface" | "ner" | "feature";
  key?: string;
  op: "contains" | "not_contains" | "equals";
  value: string;
};

/** Precedence: annotation > document > subgroup = similar > corpus. */
export type PlanScope = {
  kind: "annotation" | "document" | "subgroup" | "similar" | "corpus";
  occurrence_ids?: string[];
  document_ids?: string[];
  conditions?: PlanCondition[];
  positive_ids?: string[];
  counterexample_ids?: string[];
  threshold?: number;
  /** Required for every scope except `annotation`, unless `cross_surface`. */
  surface?: string | null;
  cross_surface?: boolean;
  /** Required for `corpus` and `cross_surface`. */
  justification?: string | null;
};

export type DecisionKind =
  | "select_reference"
  | "nil_policy"
  | "explicit_label"
  | "confirm_current"
  | "defer"
  | "forbid_label";

export type DecisionDraft = {
  kind: DecisionKind;
  scope: PlanScope;
  reference?: string | null;
  nil_policy?: "keep_nil" | "link_from_sources" | null;
  sources?: string[];
  label?: PlanLabel | null;
  exclude_ids?: string[];
  rationale: string;
  actor?: string;
  /** The authorized convention this decision implements. Provenance only: the planner never reads it. */
  convention_id?: string | null;
};

export type ReferenceDecision = DecisionDraft & {
  id: string;
  version: number;
  status: "active" | "retracted";
  created_at: string | null;
};

export type DecisionVersion = {
  decision_id: string;
  version: number;
  action: "created" | "revised" | "reverted" | "retracted";
  status: "active" | "retracted";
  actor: string;
  reason: string;
  based_on_version: number | null;
  created_at: string;
  decision: DecisionDraft;
};

/**
 * A human-written annotation convention (backend reference_planner/conventions.py). Recorded text:
 * nothing parses, checks or compiles it, and the planner never reads it.
 */
export type ConventionDraft = {
  statement: string;
  applies_when?: string;
  granularity?: string;
  authority?: string;
  exceptions?: string;
  actor?: string;
};

/**
 * draft: saved text, not authorized. authorized: a reviewer authorized this exact text (an edit
 * returns it to draft). referenced (derived): authorized and cited by an active saved decision;
 * citation only, not compilation or verified execution (see Interpretation and Compilation),
 * which is what the planner executes. retracted: withdrawn; undo restores it.
 */
export type ConventionState = "draft" | "authorized" | "referenced" | "retracted";

export type Convention = Required<Omit<ConventionDraft, "actor">> & {
  id: string;
  case_id: string;
  actor: string;
  version: number;
  status: "draft" | "authorized" | "retracted";
  state: ConventionState;
  /** Active saved decisions citing it. */
  implemented_by: string[];
  created_at: string | null;
};

export type ConventionVersion = {
  convention_id: string;
  version: number;
  action: "created" | "revised" | "authorized" | "reverted" | "retracted";
  status: Convention["status"];
  actor: string;
  reason: string;
  based_on_version: number | null;
  created_at: string;
  convention: ConventionDraft;
};

export type OutcomeStatus = "changed" | "retained" | "blocked" | "conflicting" | "unresolved";

export type PlanBlock = {
  decision_id: string;
  would_assign: PlanLabel;
  by: "exclusion" | "counterexample" | "more_specific_decision" | "constraint" | "deferral";
  detail: string;
};

export type PlanOutcome = {
  occurrence_id: string;
  status: OutcomeStatus;
  /** The working annotation under repair (the case's working reference), not an AI prediction. */
  current: PlanLabel;
  proposed: PlanLabel | null;
  reason: string;
  decided_by: string[];
  /** Decisions at the winning level that disagree, or that a constraint of equal or broader scope forbids. */
  conflicting: Array<{ decision_id: string; proposed: PlanLabel | null; reason: string; contradicted_by?: string[] }>;
  blocked: PlanBlock[];
  /** Sources (references and predictions) whose label differs from the current one. */
  dispute: Record<string, PlanLabel>;
};

export type RepairPlan = {
  case_id: string;
  /** Active decision id → version the plan was computed from. */
  decisions: Record<string, number>;
  counts: Record<OutcomeStatus, number>;
  outcomes: PlanOutcome[];
  /** Decision id → mentions its scope holds: prescribing (`in`), excluded, stopped by a counterexample. */
  reach: Record<string, { in: number; excluded: number; stopped: number }>;
  /**
   * Decision id → the exact occurrence ids behind `reach` (applicability: where the decision's scope
   * holds, not what it changed). Absent from planners that predate it; never inferred from outcomes.
   */
  scope_members?: Record<string, { in: string[]; excluded: string[]; stopped: string[] }>;
  warnings: string[];
  fingerprint: string;
  committed: false;
};

export type PlanPreviewRequest = {
  draft_decisions: DecisionDraft[];
  include_saved?: boolean;
  without_saved_ids?: string[];
};

/** EXPERIMENTAL decision-sensitive verification (POST /experimental/cases/{id}/verification-questions). */
export type VerificationAnswer = {
  id: string;
  label: string;
  /** How View 3's form would change; null keeps the draft as it is. */
  amendment: import("../governance/context").DraftAmendment | null;
  /** Occurrences whose outcome differs from the proposed plan under this answer. */
  changes: string[];
  counts: Record<OutcomeStatus, number> | null;
};
export type VerificationQuestion = {
  id: string;
  kind: "scope" | "exception" | "conflict";
  prompt: string;
  reasons: string[];
  /** A mention the answer changes, then a changed mention it leaves alone (contrast). */
  examples: string[];
  divergence: number;
  score: number;
  affected: string[];
  answers: VerificationAnswer[];
};
export type VerificationResult = { experimental: true; anchor_id: string; base_counts: Record<OutcomeStatus, number>; questions: VerificationQuestion[]; considered: number };

/* ---- Convention interpretation and compilation (backend reference_planner/interpretation.py,
 *      compilation.py, interpretations.py). An interpretation is the checkable structure of a
 *      convention; it is proposed (by the compiler agent or a reviewer) and approved on its own. */

export type EntityRef = { id: string; label: string };
export type ContextField = "surface" | "document_title" | "feature" | "context" | "before" | "after" | "row";

/** Declarative operators only (no regular expressions); see backend interpretation.py. */
export type PredicateOp = "in" | "not_in" | "contains" | "not_contains" | "starts_with" | "ends_with" | "has_word" | "not_has_word"
  | "is_year" | "starts_with_date" | "exists" | "not_exists";

export type Predicate = {
  field: ContextField;
  key?: string | null;
  op: PredicateOp;
  values: string[];
  clause: string;
  /** Where the element came from when not the convention text, e.g. "challenge chl_…". */
  origin?: string;
};

/** One occurrence the convention must not govern, by its stable id, with the reviewer's reason. */
export type OccurrenceException = { occurrence_id: string; reason: string; origin?: string };

export type ValueSource = {
  source: "literal" | "current" | "field";
  entity?: EntityRef | null;
  field?: ContextField | null;
  key?: string | null;
  /** entity: mapped from the field's value; year: a year in the field; text: the field's text (e.g. a taxon name). */
  parse: "entity" | "year" | "text";
  map: Array<{ when: string; entity: EntityRef }>;
};

export type TargetConstraint = { properties: string[]; value: ValueSource; compare: "entity" | "year" | "text"; clause: string };

/** A requirement no deterministic predicate can express, kept for contextual inference to check per occurrence. */
export type SemanticRequirement = {
  text: string; kind: "applicability" | "target" | "exclusion" | "abstention" | "unlink"; clause: string; origin?: string;
  /** Whose requirement it is (decision 305): the convention's words (human), the AI's interpretation (agent, never binding),
   * an AI interpretation the reviewer approved, or an authorized challenge refinement. Absent on older readings. */
  authority?: "human" | "agent" | "approved" | "refinement";
};

export type InterpretationBody = {
  summary: string;
  applies_when: Predicate[];
  outside_scope: Predicate[];
  exceptions?: OccurrenceException[];
  /** `entity`: the convention NAMES its target (proposed as named, verified on its own statements); constraints single it out;
   * `contextual`: the referent is read from each occurrence's own context (chosen among verified KG candidates, or abstains). */
  target: { description: string; entity?: EntityRef | null; instance_of: EntityRef[]; constraints: TargetConstraint[]; contextual?: boolean; clause: string };
  abstain_when: string;
  assumptions: Array<{ text: string; clause: string }>;
  semantic_requirements?: SemanticRequirement[];
};

export type GroundingMark = { element: string; clause: string; grounded: boolean; origin?: string };

export type Interpretation = {
  id: string;
  case_id: string;
  convention_id: string;
  /** The authorized convention version it interprets; another version makes it stale. */
  convention_version: number;
  version: number;
  status: "proposed" | "approved" | "rejected";
  state: "proposed" | "approved" | "rejected" | "stale";
  stale_reason: string | null;
  body: InterpretationBody;
  proposed_by: {
    kind: "agent" | "reviewer"; model?: string | null; prompt_version?: string | null; edited_from?: string | null;
    /** The agent's target relations checked against Wikidata; each that does not hold, in plain words and in detail. */
    relations_checked?: boolean | null; unsupported?: Array<{ element: string; message: string; detail: string }>; relations_retried?: string[];
  };
  grounding: GroundingMark[];
  /** The View 4 challenges this version answers. */
  challenges?: string[];
  /** The examples marked when it was authored (Teach by examples): provenance, kept on every version. */
  examples?: Example[];
  created_at: string | null;
};

/* ---- Teach by examples (backend reference_planner/examples.py) ---- */

export type Judgment = "applies" | "does_not_apply" | "unsure";
/** One marked occurrence, by its stable id, with where the mark was made. */
export type Example = { occurrence_id: string; judgment: Judgment; origin: string; note?: string };
export type ExampleAgreement = { occurrence_id: string; judgment: Judgment; scope: "in" | "out" | "unknown"; agreement: "agrees" | "disagrees" | "undecided" };
export type ScopeCondition = {
  element: string;
  text: string;
  matches: number;
  matched_ids: string[];
  unreadable: number;
  examples: Record<Judgment, { match: number; miss: number }>;
};
export type ScopeReport = {
  conditions: ScopeCondition[];
  exceptions: string[];
  in_scope: string[];
  indeterminate: string[];
  occurrences: number;
  examples: ExampleAgreement[];
  agreement: Partial<Record<ExampleAgreement["agreement"], number>>;
};
export type ScopeSuggestion = { applies_when: Predicate[]; outside_scope: Predicate[]; exceptions: OccurrenceException[]; notes: string[] };
/** The reviewer's intent recovered from their words and this population (backend intent.py, decision 304): the principle,
 * and how it applies to each usage found. Only a `conflict` usage (the literal words go against the evident intent) is
 * asked; its intent requirement is pre-selected and `literal_requirement` is the reviewer's literal wording. */
export type UsageKind = {
  id: string;
  name: string;
  description: string;
  occurrence_ids: string[];
  treatment: string;
  basis: "stated" | "inferred" | "conflict";
  clause: string;
  literal_treatment: string;
  quote: string;
  quote_occurrence_id: string;
  requirement: SemanticRequirement;
  literal_requirement: SemanticRequirement | null;
  /** The fidelity check's verdict on this usage (decision 305) and, when it departs from the words, what approving it adds. */
  fidelity?: FidelityVerdict | null;
  approval_requirement?: SemanticRequirement | null;
};
export type FidelityVerdict = { verdict: "consistent" | "redefines_target" | "widens_scope" | "narrows_scope" | "contradicts"; reviewer_words: string; explanation: string };
export type IntentMap = {
  principle: string;
  kinds: UsageKind[];
  principle_requirement: SemanticRequirement;
  principle_fidelity?: FidelityVerdict | null;
  /** Paraphrases in the reading the check flagged, replaced by the reviewer's own words. */
  replaced?: Record<string, FidelityVerdict>;
  fidelity_checked?: boolean;
  read: number;
  total: number;
  unassigned: string[];
  model: string;
  prompt_version: string;
  cached: boolean;
};
export type AgentSuggestion = { suggestion_id: string; body: InterpretationBody; proposed_by: Interpretation["proposed_by"]; intent?: IntentMap | null; intent_note?: string | null; fidelity_note?: string | null };

/* Per occurrence, six separate assessments (backend compilation.py). None implies another: passing the
 * obligations is not semantic correctness, and only "eligible" proposals enter the proposed plan. */
export type ObligationStatus = "passed" | "failed" | "indeterminate";
export type EligibilityStatus = "eligible" | "needs_review" | "no_change" | "not_eligible" | "not_applicable";

export type Obligation = {
  kind: "target" | "identity" | "type" | "constraint" | "unlink";
  status: ObligationStatus;
  clause: string;
  detail: string;
  /** What the check rests on: the occurrence's context, the entity's own KG statements, or the convention's own words (a named entity). */
  basis: "context" | "kg" | "convention";
};

export type EvidenceItem = {
  kind: "context" | "kg_statements" | "kg_retrieval" | "human_reference" | "ai_source" | "contextual";
  source: string;
  detail: string;
  stance: "supports" | "contradicts" | "neutral" | "missing";
};

export type Conflict = {
  kind: "human_decision" | "approved_exception" | "human_conflict" | "convention_overlap";
  ids: string[];
  detail: string;
  resolution: "human_decision_prevails" | "unresolved" | "consistent";
};

/** One occurrence's contextual assessment (backend contextual.py): model-supported evidence, never verification. */
export type ContextualResult = {
  occurrence_id: string;
  status: "applies" | "non_referential" | "does_not_apply" | "uncertain";
  meaning: string;
  /** Exact quotations verified against the source (invented ones were dropped: `unverified_evidence`). */
  evidence: string[];
  unverified_evidence: number;
  target_description: string;
  hints: Partial<Record<"names" | "types" | "attributes" | "relationships", string[]>>;
  uncertainty_reason: string;
  candidates: Array<{ id: string; label: string; description: string; sources: string[]; types: string[] }>;
  retrieval: string[];
  selection: "selected" | "candidate_missing" | "ambiguous" | "not_applicable" | "insufficient_evidence" | "not_run";
  selected: string | null;
  selection_reason: string;
  selection_evidence: string[];
  key: string;
  selection_key: string;
  model: string;
  prompt_versions: Record<string, string>;
  cached: boolean;
  /** Candidate recovery (decision 307): the missing referent's name, how the source grounds it, and the one pass's steps. */
  missing_name?: string;
  missing_name_grounding?: string;
  recovery?: string[];
  recovered?: boolean;
};

/** What a compile's contextual stage did (never a correctness claim). */
export type ContextualRun = {
  status: "run" | "skipped" | "unavailable" | "not_requested";
  reason: string;
  model?: string | null;
  prompt_versions?: Record<string, string>;
  assessed: number;
  calls: number;
  cached: number;
  selected: number;
  kg_gaps?: string[];
};

export type Assessment = {
  occurrence_id: string;
  applicability: { status: "in_scope" | "out_of_scope" | "indeterminate"; reasons: string[] };
  current: PlanLabel;
  proposal: PlanLabel | null;
  proposal_reason: string;
  /** The proposed target is not among the occurrence's initial (linker / reference) candidates. */
  retrieved: boolean;
  found: Array<{ id: string; label: string }>;
  /** Which label the obligations were checked on. */
  assessed: "proposal" | "human_decision" | "current" | "none";
  assessed_label: PlanLabel | null;
  obligations: Obligation[];
  obligations_status: ObligationStatus | "not_applicable";
  evidence: { status: "sufficient" | "insufficient" | "contradictory" | "not_applicable"; items: EvidenceItem[] };
  conflicts: Conflict[];
  /** Never performed by the system: passing obligations does not make a link correct. */
  semantic: { status: "not_performed"; note: string };
  eligibility: { status: EligibilityStatus; reasons: string[] };
  planner_status: OutcomeStatus;
  resulting: PlanLabel | null;
  /** The contextual assessment, when the compile ran the stage on this occurrence. */
  contextual?: ContextualResult | null;
  /** What the plan does here (decision 306), and for a contextual abstention its source (decision 307). */
  /** Decision 309: outside_scope (not governed here; the current annotation stays) is distinct from keep and never implies NIL. */
  action?: RepairAction;
  abstention?: string;
};

/** A compilation; a draft preview (Teach by examples) has interpretation_state "draft", no
 * interpretation id, and the examples' agreement with its scope. */
export type Compilation = {
  id: string;
  case_id: string;
  convention_id: string;
  convention_version: number;
  interpretation_id: string;
  interpretation_version: number;
  interpretation_state: string;
  created_at: string;
  kg_source: string;
  /** Why this result may not reflect the current, approved intent (empty when it does). */
  stale: string[];
  grounding: GroundingMark[];
  entity_checks: Array<{ id: string; claimed: string; actual: string | null; ok: boolean }>;
  /** Planner drafts for the ELIGIBLE proposals only. */
  drafts: DecisionDraft[];
  plan: RepairPlan;
  assessments: Assessment[];
  /** Saved human decisions prevail: true when nothing outside the eligible proposals changes. */
  precedence: { preserved: boolean; changed_outside_proposal: string[]; rule: string };
  summary: {
    occurrences: number;
    applicability: Partial<Record<Assessment["applicability"]["status"], number>>;
    obligations: Partial<Record<Assessment["obligations_status"], number>>;
    evidence: Partial<Record<Assessment["evidence"]["status"], number>>;
    eligibility: Partial<Record<EligibilityStatus, number>>;
    conflicts: Partial<Record<Conflict["kind"], number>>;
    by_eligibility: Partial<Record<EligibilityStatus, Partial<Record<Assessment["obligations_status"], number>>>>;
    proposed_changes: number;
    retrieved: number;
    semantic_adjudication: "not_performed";
    ungrounded: number;
    entity_mismatches: number;
    /** Counts of the contextual stage (empty when it did not run). */
    contextual?: Partial<Record<"assessed" | "applies" | "does_not_apply" | "uncertain" | "selected" | "abstained", number>>;
    /** When nothing is proposed: the actual reasons, grouped, with occurrence ids. */
    why_no_repairs?: Array<{ reason: string; count: number; ids: string[] }>;
  };
  contextual?: ContextualRun | null;
  /** Draft previews only: each marked example against the draft's scope. */
  examples?: ExampleAgreement[];
  agreement?: ScopeReport["agreement"];
};

export type CompilerStatus = {
  available: boolean; reason: string; model: string | null;
  /** For a case: whether contextual inference may run on its source text (provider configured, licensing allows). */
  contextual?: { available: boolean; reason: string; model: string | null; source: string | null; licensing_allows: boolean; licensing: string };
};

/* ---- Consequence-driven steering (backend reference_planner/refinement.py) ---- */

export type ChallengeKind = "outside_scope" | "wrong_target" | "insufficient_evidence" | "misread_intent";

/** What the plan does with an occurrence (backend compilation.Assessment.action, decisions 306 and 309). */
export type RepairAction = "keep" | "outside_scope" | "set_entity" | "set_nil" | "withhold";

/** What the reviewer says should happen to a challenged occurrence (decision 309): set an entity (named in `expected`),
 *  set NIL (no link), keep the current annotation, or withhold until the evidence settles it. */
export type ExpectedAction = "set_entity" | "set_nil" | "keep_existing" | "withhold";
export type Expectation = { expected_action: ExpectedAction; expected?: PlanLabel | null };

/** Whether a previewed fix produces what the reviewer expected (backend refinement.expectation_check), per occurrence. */
export type ExpectationCheck = {
  expected_action: ExpectedAction; expected: PlanLabel | null; status: "achieves" | "incomplete" | "not_checked"; summary: string;
  occurrences: Array<{ occurrence_id: string; effective?: PlanLabel; action?: RepairAction | null; achieved: boolean | null; detail: string }>;
};

/** Where a challenged outcome actually fails, and the mechanism it is routed to (backend refinement.diagnose, decision 308). */
export type FailureSource = "semantic_applicability" | "incorrect_target" | "retrieval" | "insufficient_evidence" | "intent_misinterpretation"
  | "execution" | "no_discrepancy";  // decision 318
export type Diagnosis = {
  source: FailureSource | "mixed";
  route: string;
  p3_warranted: boolean;
  occurrences: Array<{ occurrence_id: string; source: FailureSource; route: string; basis: string }>;
  /** Decision 309: the options this diagnosis offers, routed first (e.g. agent_revision, exception, nil_correction, withhold). */
  actions?: string[];
  expected_action?: ExpectedAction | null;
  expected?: PlanLabel | null;
};

/** The refinement a challenge proposes. Drafted by a reviewer; never authorized until View 3. */
export type ProposedAction = {
  kind: "exception" | "scope_restriction" | "target_correction" | "nil_correction" | "withhold" | "unresolved" | "agent_revision" | "contextual_reassessment";
  description: string;
  body?: InterpretationBody | null;
  decisions?: DecisionDraft[];
  /** An AI revision: the server's suggestion id, so the saved version records the agent as its author. */
  suggestion_id?: string | null;
};

export type Challenge = {
  id: string;
  case_id: string;
  convention_id: string;
  interpretation_id: string;
  version: number;
  status: "open" | "drafted" | "authorized" | "withdrawn";
  kind: ChallengeKind;
  occurrence_ids: string[];
  feedback: string;
  /** What the reviewer said should happen (decision 309), recorded with the challenge. */
  expected?: PlanLabel | null;
  expected_action?: ExpectedAction | null;
  /** The pinned compilation and versions the challenge was raised on. */
  baseline: { compilation_id: string; interpretation_version: number; convention_version: number };
  original: Array<{ occurrence_id: string; current: PlanLabel; proposal: PlanLabel | null; eligibility: EligibilityStatus; applicability: string }>;
  action: ProposedAction | null;
  preview: WhatIf["summary"] | null;
  resolution: { status: string; reference: string } | null;
  created_at: string | null;
};

/** P3's check of a reusable refinement against the counterexample, the accepted examples and the exact what-if. */
export type RefinementConstraints = {
  addresses_counterexample: boolean; addressed: string[];
  preserves_positives: boolean; positives: string[]; violated_positives: string[]; negatives: string[];
  ungrounded_new_elements: string[]; executable: boolean; preview_complete: boolean; supported: boolean; reasons: string[];
  expectation?: ExpectationCheck | null;
};

/** The exact occurrence ids a candidate affects, in four separate classes (backend refinement.partition). */
export type Partition = { repair_changes: string[]; scope_only: string[]; unresolved: string[]; unchanged: string[] };

/** One challenged occurrence reassessed in context for a wrong-target challenge (rejected target excluded). */
export type Reassessment = {
  occurrence_id: string; status: "applies" | "non_referential" | "does_not_apply" | "uncertain" | "not_assessed"; meaning?: string; evidence?: string[];
  selection?: ContextualResult["selection"]; selected?: { id: string; label: string; description: string; sources: string[]; types: string[] } | null;
  selection_reason?: string; selection_evidence?: string[]; candidates?: ContextualResult["candidates"]; reason?: string;
};

export type ChallengeOption = {
  kind: ProposedAction["kind"] | "no_generalization";
  description?: string;
  /** P3 (agent_revision / no_generalization): why the original reading included the occurrence, and the distinction the refinement draws. */
  why_included?: string;
  distinction?: string;
  rationale?: string;
  constraints?: RefinementConstraints;
  changes?: { outside_scope: string[]; applies_when: string[]; semantic_requirements: string[]; target_changed: boolean };
  preview?: WhatIf;
  partition?: Partition | null;
  /** contextual_reassessment: per challenged occurrence, the model's reassessment; `decisions` carries the resulting target corrections. */
  occurrences?: Reassessment[];
  run?: ContextualRun;
  note?: string;
  body?: InterpretationBody;
  predicate?: Predicate;
  decisions?: DecisionDraft[];
  /** Occurrences the option would take out of scope; `extra` are those beyond the selection. */
  affected?: string[];
  extra?: string[];
  /** A scope restriction: what its condition reads (document metadata, a table-row value, a neighbouring word)
   * and, per affected occurrence, the value it matched in the source. A shared value is a candidate reason only. */
  basis?: "metadata" | "table_row" | "wording";
  evidence?: Array<{ occurrence_id: string; value: string; excerpt: string }>;
  occurrence_id?: string;
  candidates?: Array<{ id: string; title: string; role: string }>;
  /** Decision 309: a routed option (offered by the diagnosis, not only by the concern); a preset entity the reviewer named;
   *  and, for P3, whether its preview produces the reviewer's expected outcome. */
  routed?: boolean;
  route?: string;
  expected?: PlanLabel;
  expectation?: ExpectationCheck | null;
  /** An AI revision ("agent_revision"): its server id and who proposed it. */
  suggestion_id?: string;
  proposed_by?: Interpretation["proposed_by"];
};

export type ChallengeSuggestions = { challenge_id: string; kind: ChallengeKind; options: ChallengeOption[]; agent: string; diagnosis?: Diagnosis };

/** An entity a reviewer (or the AI) may choose for an occurrence: a listed candidate, never a reference label. */
export type AssistEntity = { id: string; title: string };

/**
 * What the AI reads for the reviewer when they challenge a repair (backend reference_planner/assist.py): the entity
 * their note names, whether the text supports the note, a clause of the convention it contradicts, and the other
 * repairs with the same problem (each with a quotation verified in its own source). "rules": no model was used
 * (`why` says why); similar repairs are then those sharing a context feature. Read-only; nothing is authorized.
 */
export type ChallengeAssist = {
  mode: "ai" | "rules";
  why: string;
  model: string | null;
  kind: ChallengeKind;
  fixes: Array<{ occurrence_id: string; entity: AssistEntity | null; reason: string }>;
  support: { status: "supported" | "not_supported" | "unclear"; reason: string; quote: string } | null;
  conflict: { clause: string; reason: string } | null;
  similar: Array<{ occurrence_id: string; reason: string; quote: string; entity: AssistEntity | null }>;
  /** Peers the AI could not establish either way (no verified quotation). */
  unclear: number;
  /** Names the AI searched Wikidata for when no listed entity fitted (their items are in `candidates`, role "search"). */
  searched?: string[];
  /** How many other repairs were read. */
  checked: number;
  /** Per occurrence (challenged and peers): the entities that may be chosen. */
  candidates: Record<string, Array<{ id: string; title: string; role: string; description?: string }>>;
};

export type WhatIfDiff = {
  occurrence_id: string;
  changes: string[];
  before: { eligibility: EligibilityStatus; applicability: string; obligations: string; proposal: PlanLabel | null; current: PlanLabel; planner_status: OutcomeStatus };
  after: WhatIfDiff["before"];
  because: string[];
};

/** A non-destructive preview over a pinned compilation; `complete: false` carries the reason instead of counts. */
export type WhatIf = {
  complete: boolean;
  reason?: string;
  /** Asked with the challenge it answers: whether this fix produces the reviewer's expected outcome (decision 309). */
  expectation?: ExpectationCheck | null;
  baseline?: { compilation_id: string; interpretation_version: number; convention_version: number; kg_source: string; saved_plan: string };
  candidate?: { body_changed: boolean; drafted_decisions: DecisionDraft[]; eligibility: Partial<Record<EligibilityStatus, number>> };
  baseline_plan?: RepairPlan;
  candidate_plan?: RepairPlan;
  diffs?: WhatIfDiff[];
  summary?: {
    occurrences: number; changed: number; unchanged: number; by_change: Record<string, number>;
    newly_blocked: number; needs_review: number; proposals_before: number; proposals_after: number; precedence_preserved: boolean;
  };
  /** The exact ids the candidate affects, by class. */
  partition?: Partition;
  /** Whether the pinned contextual judgments held for the candidate (same semantic key), or why not; or what was re-evaluated. */
  contextual?: { pinned: boolean; reused: boolean; reason: string; re_evaluated?: number; calls?: number; cached?: number; model?: string | null; unavailable?: string };
  semantic_adjudication?: "not_performed";
};
