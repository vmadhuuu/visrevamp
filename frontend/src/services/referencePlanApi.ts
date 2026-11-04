/**
 * Client for the reference-aware repair planner (/api/reference-plans). Previews are read-only;
 * decisions change only through the version-checked create / revise / revert / retract calls
 * (a stale `expected_version` fails with ApiError status 409).
 */
import type {
  ContextMap,
  DecisionDraft,
  DecisionVersion,
  PlanCase,
  PlanCaseSummary,
  PlanDataset,
  PlanPreviewRequest,
  ReferenceDecision,
  RepairPlan,
  RiskRegion,
  VerificationResult,
} from "../types";
import { request } from "./api";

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
};
