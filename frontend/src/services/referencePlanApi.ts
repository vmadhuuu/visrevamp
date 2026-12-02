/**
 * Client for the reference-aware repair planner (/api/reference-plans). Previews are read-only;
 * decisions change only through the version-checked create / revise / revert / retract calls
 * (a stale `expected_version` fails with ApiError status 409).
 */
import type {
  AgentSuggestion,
  Challenge,
  ChallengeKind,
  Expectation,
  ChallengeOption,
  ChallengeAssist,
  ChallengeSuggestions,
  Compilation,
  CompilerStatus,
  ContextMap,
  Convention,
  ConventionDraft,
  ConventionVersion,
  DecisionDraft,
  DecisionVersion,
  Example,
  Interpretation,
  InterpretationBody,
  PlanCase,
  PlanCaseSummary,
  PlanDataset,
  PlanPreviewRequest,
  ReferenceDecision,
  RepairPlan,
  ProposedAction,
  RiskRegion,
  ScopeReport,
  ScopeSuggestion,
  VerificationResult,
  WhatIf,
} from "../types";
import { request } from "./api";

export type CaseUsages = {
  basis: "minilm" | null; reason?: string; encoder?: string;
  /** Mentions in the leaf order of the label-blind context tree; the tree's merges ([left, right, height], a leaf is its
   * position in `order`, an inner node is order.length + merge index); each position's group; the context words. */
  order?: string[]; tree?: Array<[number, number, number]>; groups?: number[]; similarity?: number[][];
  words?: Array<{ word: string; members: string[] }>; missing?: string[];
};

const base = "/api/reference-plans";
const json = (method: string, body: unknown): RequestInit => ({ method, body: JSON.stringify(body) });
const id = encodeURIComponent;

export const referencePlanApi = {
  cases: () => request<PlanCaseSummary[]>(`${base}/cases`),
  datasets: () => request<PlanDataset[]>(`${base}/datasets`),
  /** View 1's label-blind context map of a text dataset (read from a precomputed file). */
  contextMap: (datasetId: string) => request<ContextMap>(`${base}/datasets/${id(datasetId)}/context-map`),
  case: (caseId: string) => request<PlanCase>(`${base}/cases/${id(caseId)}`),
  /** The case as an ordinary review region, created once (idempotent). Writes only the review
   *  population: never a repair boundary or a reference decision. */
  openRegion: (caseId: string) => request<RiskRegion>(`${base}/cases/${id(caseId)}/region`, { method: "POST" }),
  decisions: (caseId: string) => request<ReferenceDecision[]>(`${base}/cases/${id(caseId)}/decisions`),
  /** The plan of the saved, active decisions. */
  plan: (caseId: string) => request<RepairPlan>(`${base}/cases/${id(caseId)}/plan`),
  /** Saved decisions plus drafts; never stores or applies anything. */
  preview: (caseId: string, body: PlanPreviewRequest) =>
    request<RepairPlan>(`${base}/cases/${id(caseId)}/preview`, json("POST", body)),
  /** EXPERIMENTAL: questions whose answers change the draft's downstream outcomes most; read-only. */
  verificationQuestions: (caseId: string, draft: DecisionDraft, anchorId: string) =>
    request<VerificationResult>(`${base}/experimental/cases/${id(caseId)}/verification-questions`, json("POST", { draft, anchor_id: anchorId })),
  createDecision: (caseId: string, draft: DecisionDraft) =>
    request<ReferenceDecision>(`${base}/cases/${id(caseId)}/decisions`, json("POST", draft)),
  reviseDecision: (decisionId: string, body: { expected_version: number; decision: DecisionDraft; reason: string }) =>
    request<ReferenceDecision>(`${base}/decisions/${id(decisionId)}`, json("PATCH", body)),
  revertDecision: (decisionId: string, body: { expected_version: number; reason: string; actor?: string }) =>
    request<ReferenceDecision>(`${base}/decisions/${id(decisionId)}/revert`, json("POST", body)),
  retractDecision: (decisionId: string, body: { expected_version: number; reason: string; actor?: string }) =>
    request<ReferenceDecision>(`${base}/decisions/${id(decisionId)}/retract`, json("POST", body)),
  versions: (decisionId: string) => request<DecisionVersion[]>(`${base}/decisions/${id(decisionId)}/versions`),
  /** Annotation conventions: recorded text with their own versioned ledger; the planner never reads them. */
  conventions: (caseId: string) => request<Convention[]>(`${base}/cases/${id(caseId)}/conventions`),
  createConvention: (caseId: string, draft: ConventionDraft) =>
    request<Convention>(`${base}/cases/${id(caseId)}/conventions`, json("POST", draft)),
  reviseConvention: (conventionId: string, body: { expected_version: number; convention: ConventionDraft; reason: string }) =>
    request<Convention>(`${base}/conventions/${id(conventionId)}`, json("PATCH", body)),
  authorizeConvention: (conventionId: string, body: { expected_version: number; reason: string; actor?: string }) =>
    request<Convention>(`${base}/conventions/${id(conventionId)}/authorize`, json("POST", body)),
  revertConvention: (conventionId: string, body: { expected_version: number; reason: string; actor?: string }) =>
    request<Convention>(`${base}/conventions/${id(conventionId)}/revert`, json("POST", body)),
  retractConvention: (conventionId: string, body: { expected_version: number; reason: string; actor?: string }) =>
    request<Convention>(`${base}/conventions/${id(conventionId)}/retract`, json("POST", body)),
  conventionVersions: (conventionId: string) => request<ConventionVersion[]>(`${base}/conventions/${id(conventionId)}/versions`),
  /** EXPLICIT reviewer action: Wikidata items matching a query (a target no source offered). Read-only. */
  entitySearch: (query: string) =>
    request<{ source: string; results: Array<{ id: string; label: string; description: string }> }>(`${base}/entity-search?q=${encodeURIComponent(query)}`),
  /** Whether the compiler agent can run (a reviewer can always write an interpretation) and, for a case,
   *  whether contextual inference may run on its source text. */
  compilerStatus: (caseId?: string) => request<CompilerStatus>(`${base}/compiler${caseId ? `?case_id=${id(caseId)}` : ""}`),
  interpretations: (conventionId: string) => request<Interpretation[]>(`${base}/conventions/${id(conventionId)}/interpretations`),
  /** EXPLICIT agent action: the compiler proposes a structured interpretation (stored as proposed). */
  proposeInterpretation: (conventionId: string) =>
    request<Interpretation>(`${base}/conventions/${id(conventionId)}/interpretations/propose`, json("POST", {})),
  writeInterpretation: (conventionId: string, body: InterpretationBody) =>
    request<Interpretation>(`${base}/conventions/${id(conventionId)}/interpretations`, json("POST", body)),
  reviseInterpretation: (interpretationId: string, payload: { expected_version: number; body: InterpretationBody; reason: string; challenge_ids?: string[]; suggestion_id?: string | null }) =>
    request<Interpretation>(`${base}/interpretations/${id(interpretationId)}`, json("PATCH", payload)),
  approveInterpretation: (interpretationId: string, body: { expected_version: number; reason: string }) =>
    request<Interpretation>(`${base}/interpretations/${id(interpretationId)}/approve`, json("POST", body)),
  rejectInterpretation: (interpretationId: string, body: { expected_version: number; reason: string }) =>
    request<Interpretation>(`${base}/interpretations/${id(interpretationId)}/reject`, json("POST", body)),
  revertInterpretation: (interpretationId: string, body: { expected_version: number; reason: string }) =>
    request<Interpretation>(`${base}/interpretations/${id(interpretationId)}/revert`, json("POST", body)),
  /** EXPLICIT action: resolve targets (may read live Wikidata), run contextual inference on the in-scope occurrences
   *  when asked (`contextual`), and verify; writes no decision or annotation. */
  compile: (interpretationId: string, contextual?: boolean) =>
    request<Compilation>(`${base}/interpretations/${id(interpretationId)}/compile`, json("POST", contextual === undefined ? {} : { contextual })),
  /** The latest compilation, recomputed offline against the current saved decisions (read-only). */
  latestCompilation: (interpretationId: string) => request<Compilation | null>(`${base}/interpretations/${id(interpretationId)}/compilation`),
  /** A reviewer's challenge of compiled outcomes, pinned to the compilation it was raised on. */
  challenge: (interpretationId: string, body: { kind: ChallengeKind; occurrence_ids: string[]; feedback: string; compilation_id: string } & Partial<Expectation>) =>
    request<Challenge>(`${base}/interpretations/${id(interpretationId)}/challenges`, json("POST", body)),
  /** EXPLICIT agent action: a revised interpretation answering this challenge (503 without an agent). Nothing is stored. */
  agentRevision: (challengeId: string, contextual?: boolean) =>
    request<ChallengeOption>(`${base}/challenges/${id(challengeId)}/agent-revision`, json("POST", contextual === undefined ? {} : { contextual })),
  /** EXPLICIT action (wrong target): the challenged occurrences reassessed in context, the rejected target excluded. Nothing is stored. */
  reassessTarget: (challengeId: string) => request<ChallengeOption>(`${base}/challenges/${id(challengeId)}/reassess-target`, json("POST", {})),
  /** Each occurrence's most similar occurrences in its case (cached, verified MiniLM context vectors; no model runs), or basis null with the reason. */
  /** View 2's "Usages" (decision 300): context words around the mentions, ordered by label-blind contextual similarity. */
  usages: (caseId: string) => request<CaseUsages>(`${base}/cases/${id(caseId)}/usages`),
  contextNeighbours: (caseId: string) => request<{ basis: "minilm" | null; reason?: string; encoder?: string; k?: number; neighbours?: Record<string, Array<[string, number]>>; missing?: string[] }>(
    `${base}/cases/${id(caseId)}/context-neighbours`),
  /** Run on the reviewer's challenge: the AI's reading of it and of the other repairs (deterministic without a provider). Read-only. */
  assistChallenge: (challengeId: string, options: { peers?: boolean } = {}) => request<ChallengeAssist>(`${base}/challenges/${id(challengeId)}/assist`, json("POST", options)),
  /** Candidate refinements (never authorized), each with the occurrences it affects. Read-only. */
  challengeSuggestions: (challengeId: string) => request<ChallengeSuggestions>(`${base}/challenges/${id(challengeId)}/suggestions`),
  draftChallengeAction: (challengeId: string, body: { expected_version: number; action: ProposedAction; preview: WhatIf["summary"] | null }) =>
    request<Challenge>(`${base}/challenges/${id(challengeId)}`, json("PATCH", body)),
  resolveChallenge: (challengeId: string, body: { expected_version: number; status: "authorized" | "withdrawn"; reference: string }) =>
    request<Challenge>(`${base}/challenges/${id(challengeId)}/resolve`, json("POST", body)),
  /* Teach by examples: the same structured convention, authored from marked occurrences. */
  /** Read-only: what each condition matches and how the marked examples fare. */
  exampleScope: (caseId: string, body: { applies_when: InterpretationBody["applies_when"]; outside_scope: InterpretationBody["outside_scope"]; exceptions: NonNullable<InterpretationBody["exceptions"]>; examples: Example[] }) =>
    request<ScopeReport>(`${base}/cases/${id(caseId)}/examples/scope`, json("POST", body)),
  /** Read-only, deterministic: conditions that separate the marked examples (a suggestion to edit). */
  suggestScope: (caseId: string, examples: Example[]) =>
    request<ScopeSuggestion>(`${base}/cases/${id(caseId)}/examples/suggest-scope`, json("POST", { examples })),
  /** EXPLICIT agent action (503 when no agent is configured); nothing is stored. */
  suggestConvention: (caseId: string, body: { convention: ConventionDraft; examples: Example[] }) =>
    request<AgentSuggestion>(`${base}/cases/${id(caseId)}/examples/suggest-convention`, json("POST", body)),
  /** NON-DESTRUCTIVE: a convention being authored, evaluated like a compilation; nothing is written. */
  previewDraft: (caseId: string, body: { convention: ConventionDraft; body: InterpretationBody; examples: Example[]; contextual?: boolean }) =>
    request<Compilation>(`${base}/cases/${id(caseId)}/convention-drafts/preview`, json("POST", body)),
  /** The reviewer's explicit authorization: the convention (authorized) and its interpretation (proposed). */
  authorizeDraft: (caseId: string, body: { convention: ConventionDraft; body: InterpretationBody; examples: Example[]; reason: string; suggestion_id?: string | null }) =>
    request<{ convention: Convention; interpretation: Interpretation }>(`${base}/cases/${id(caseId)}/convention-drafts/authorize`, json("POST", body)),
  /** NON-DESTRUCTIVE: the current interpretation against a refined body and/or drafted decisions. */
  whatIf: (interpretationId: string, body: { body?: InterpretationBody | null; decisions?: DecisionDraft[]; compilation_id?: string; contextual?: boolean; challenge_id?: string }) =>
    request<WhatIf>(`${base}/interpretations/${id(interpretationId)}/what-if`, json("POST", body)),
};
