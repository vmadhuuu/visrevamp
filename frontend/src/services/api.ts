import type {
  Annotation,
  AnnotationRun,
  AnnotationTask,
  AnnotationCase,
  BoundaryCorrection,
  BoundaryProvenance,
  BoundaryInteractionEvent,
  BoundaryProposal,
  TeachNextResponse,
  TeachingPreviewResponse,
  BoundaryStatus,
  ConsequenceProjection,
  CorpusCorrection,
  EvaluationDrilldownItem,
  CorpusOverview,
  CorpusPrediction,
  CorpusRow,
  CorpusTableDetail,
  CorpusTableSummary,
  Dataset,
  Entity,
  EvidenceChallenge,
  EvidenceQuestionResponse,
  GlobalSemanticMap,
  PropagationRun,
  Provenance,
  RecordProjection,
  RepairBoundary,
  RealDatasetKey,
  RealDatasetSummary,
  RepairOpportunity,
  ReviewExploration,
  RiskRegion,
  RiskRegionSummary,
  TableDetail,
  TableSummary,
} from "../types";

const base = import.meta.env.VITE_API_URL ?? "";

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${base}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({ detail: response.statusText }));
    throw new ApiError(body.detail ?? "Request failed", response.status);
  }
  return response.json() as Promise<T>;
}

export const api = {
  evidenceQuestions: (body: {
    annotation_id: string; table_id: string; row_index: number; column_index: number;
    surface_value: string; headers: string[]; values: string[]; neighbor_rows?: string[][];
    evidence_checks?: { label: string; source_field: string; source_value: string; outcomes: Record<string, "match" | "conflict" | "unknown"> }[];
    candidates: { id: string; label: string; description: string; aliases: string[]; types: string[] }[];
    current_entity_id?: string | null; table_caption?: string; challenge?: EvidenceChallenge | null;
  }) => request<EvidenceQuestionResponse>("/api/evidence-questions", { method: "POST", body: JSON.stringify(body) }),
  datasets: () => request<Dataset[]>("/api/datasets"),
  realBoundaryDatasets: () =>
    request<RealDatasetSummary[]>("/api/real-boundary-workspace/datasets"),
  realBoundaryRegions: (datasetKey: RealDatasetKey) =>
    request<RiskRegionSummary[]>(
      `/api/real-boundary-workspace/datasets/${encodeURIComponent(datasetKey)}/regions`,
    ),
  realBoundaryOpportunities: (datasetKey: RealDatasetKey) =>
    request<RepairOpportunity[]>(
      `/api/real-boundary-workspace/datasets/${encodeURIComponent(datasetKey)}/opportunities`,
    ),
  reviewExploration: (datasetKey: RealDatasetKey) =>
    request<ReviewExploration>(`/api/real-boundary-workspace/datasets/${encodeURIComponent(datasetKey)}/explore`),
  openExploreTask: (datasetKey: RealDatasetKey, regionId: string) =>
    request<RepairOpportunity>(`/api/real-boundary-workspace/datasets/${encodeURIComponent(datasetKey)}/explore/${encodeURIComponent(regionId)}/open`, { method: "POST" }),
  globalSemanticMap: (datasetKey: RealDatasetKey) =>
    request<GlobalSemanticMap>(
      `/api/real-boundary-workspace/datasets/${encodeURIComponent(datasetKey)}/semantic-map`,
    ),
  repairOpportunity: (opportunityId: string) =>
    request<RepairOpportunity>(
      `/api/repair-opportunities/${encodeURIComponent(opportunityId)}`,
    ),
  riskRegion: (regionId: string) =>
    request<RiskRegion>(`/api/risk-regions/${encodeURIComponent(regionId)}`),
  repairBoundaryForRegion: (regionId: string) =>
    request<RepairBoundary | null>(
      `/api/risk-regions/${encodeURIComponent(regionId)}/repair-boundary`,
    ),
  proposeRepairBoundary: (body: {
    region_id: string;
    seed_annotation_id: string;
    boundary_id?: string | null;
    boundary_version?: number | null;
    repair_action: string;
    proposed_correction?: BoundaryCorrection | null;
    positive_example_ids: string[];
    counterexample_ids: string[];
    contextual_conditions: Record<string, unknown>[];
  }) => request<BoundaryProposal>("/api/boundary-proposals", {
    method: "POST",
    body: JSON.stringify(body),
  }),
  teachNext: (body: { proposal_id: string; explicitly_included_ids: string[]; explicitly_excluded_ids: string[]; deferred_ids: string[] }) =>
    request<TeachNextResponse>("/api/boundary-teaching/next", { method: "POST", body: JSON.stringify(body) }),
  previewBoundaryTeaching: (body: { proposal_id: string; case_id: string }) =>
    request<TeachingPreviewResponse>("/api/boundary-teaching/preview", { method: "POST", body: JSON.stringify(body) }),
  consequenceProjection: (body: {
    dataset_key: RealDatasetKey;
    region_id: string;
    seed_annotation_id: string;
    proposed_correction: BoundaryCorrection;
    current_authorized_include_ids: string[];
    current_authorized_exclude_ids: string[];
    authorized_include_ids: string[];
    authorized_exclude_ids: string[];
    deferred_ids: string[];
    explicitly_deferred_ids: string[];
    machine_proposed_include_ids: string[];
    machine_flagged_conflict_ids: string[];
    session_started_at: string;
  }) => request<ConsequenceProjection>("/api/consequence-projections", {
    method: "POST",
    body: JSON.stringify(body),
  }),
  createRiskRegion: (body: {
    region_id?: string;
    dataset_id: string;
    name: string;
    description?: string;
    cases: AnnotationCase[];
    risk_signals?: Record<string, unknown>;
    related_region_ids?: string[];
    metadata?: Record<string, unknown>;
  }) => request<RiskRegion>("/api/risk-regions", {
    method: "POST",
    body: JSON.stringify(body),
  }),
  repairBoundary: (boundaryId: string) =>
    request<RepairBoundary>(`/api/repair-boundaries/${encodeURIComponent(boundaryId)}`),
  createRepairBoundary: (body: {
    boundary_id?: string;
    source_risk_region_id: string;
    natural_language_intent: string;
    inference_proposal_id?: string | null;
    proposed_correction?: BoundaryCorrection | null;
    positive_example_ids: string[];
    counterexample_ids: string[];
    explicitly_included_ids: string[];
    explicitly_excluded_ids: string[];
    deferred_ids: string[];
    explicitly_deferred_ids: string[];
    contextual_conditions: Record<string, unknown>[];
    actor?: string;
    reason?: string;
  }) => request<RepairBoundary>("/api/repair-boundaries", {
    method: "POST",
    body: JSON.stringify(body),
  }),
  reviseRepairBoundary: (boundaryId: string, body: {
    expected_version: number;
    natural_language_intent: string;
    inference_proposal_id?: string | null;
    proposed_correction?: BoundaryCorrection | null;
    positive_example_ids: string[];
    counterexample_ids: string[];
    explicitly_included_ids: string[];
    explicitly_excluded_ids: string[];
    deferred_ids: string[];
    explicitly_deferred_ids: string[];
    contextual_conditions: Record<string, unknown>[];
    actor?: string;
    reason?: string;
  }) => request<RepairBoundary>(`/api/repair-boundaries/${encodeURIComponent(boundaryId)}`, {
    method: "PATCH",
    body: JSON.stringify(body),
  }),
  transitionRepairBoundary: (
    boundaryId: string,
    body: { expected_version: number; target_status: BoundaryStatus; actor?: string; reason?: string },
  ) => request<RepairBoundary>(
    `/api/repair-boundaries/${encodeURIComponent(boundaryId)}/transitions`,
    { method: "POST", body: JSON.stringify(body) },
  ),
  repairBoundaryVersions: (boundaryId: string) =>
    request<RepairBoundary[]>(
      `/api/repair-boundaries/${encodeURIComponent(boundaryId)}/versions`,
    ),
  repairBoundaryProvenance: (boundaryId: string) =>
    request<BoundaryProvenance[]>(
      `/api/repair-boundaries/${encodeURIComponent(boundaryId)}/provenance`,
    ),
  recordBoundaryInteraction: (body: Omit<BoundaryInteractionEvent, "id" | "received_at">) =>
    request<BoundaryInteractionEvent>("/api/boundary-interaction-events", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  tables: (datasetId: string) => request<TableSummary[]>(`/api/datasets/${datasetId}/tables`),
  table: (tableId: string) => request<TableDetail>(`/api/tables/${tableId}`),
  rows: (tableId: string, offset = 0, limit = 250) =>
    request<{ items: Record<string, unknown>[]; total: number; offset: number; limit: number }>(
      `/api/tables/${tableId}/rows?offset=${offset}&limit=${limit}`,
    ),
  projection: (tableId: string) =>
    request<RecordProjection>(`/api/tables/${tableId}/projection`),
  annotationRuns: (tableId: string) =>
    request<AnnotationRun[]>(`/api/tables/${tableId}/annotation-runs`),
  annotationTasks: (runId: string, tableId: string) =>
    request<AnnotationTask[]>(
      `/api/annotation-runs/${runId}/tasks?table_id=${encodeURIComponent(tableId)}`,
    ),
  annotations: (tableId: string, runId?: string) =>
    request<Annotation[]>(
      `/api/tables/${tableId}/annotations${runId ? `?run_id=${encodeURIComponent(runId)}` : ""}`,
    ),
  entities: (q: string) => request<Entity[]>(`/api/entities/search?q=${encodeURIComponent(q)}`),
  preview: (body: {
    target_annotation_id: string;
    proposed_label: Entity;
    table_version: number;
    modality: string;
    scope: Record<string, unknown>;
  }) =>
    request<PropagationRun>("/api/corrections/preview", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  decide: (runId: string, candidateId: string, decision: string) =>
    request(`/api/propagation-runs/${runId}/candidates/${candidateId}`, {
      method: "PATCH",
      body: JSON.stringify({ decision }),
    }),
  apply: (runId: string, tableVersion: number) =>
    request<{ correction_id: string; table_version: number }>(
      `/api/propagation-runs/${runId}/apply`,
      { method: "POST", body: JSON.stringify({ table_version: tableVersion }) },
    ),
  undo: (correctionId: string) =>
    request(`/api/corrections/${correctionId}/undo`, { method: "POST" }),
  provenance: (tableId: string) =>
    request<Provenance[]>(`/api/tables/${tableId}/provenance`),
  parseIntent: (instruction: string, targetId: string) =>
    request<{
      scope: { conditions: Record<string, unknown>[] };
      requires_confirmation: boolean;
    }>("/api/repair-intents/parse", {
      method: "POST",
      body: JSON.stringify({ instruction, target_annotation_id: targetId }),
    }),
  corpusOverview: (datasetId: string) =>
    request<CorpusOverview>(`/api/datasets/${datasetId}/corpus/overview`),
  corpusEvaluationDrilldown: (
    datasetId: string,
    options: {
      offset?: number;
      limit?: number;
      dimension?: string;
      value?: string;
      groupId?: string;
      tableId?: string;
      columnIndex?: number;
      outcome?: string;
      source?: "luna_ranker" | "adfr_grasp_published" | "disagreement";
    },
  ) => {
    const params = new URLSearchParams({
      offset: String(options.offset ?? 0),
      limit: String(options.limit ?? 50),
    });
    if (options.dimension) params.set("dimension", options.dimension);
    if (options.value !== undefined) params.set("value", options.value);
    if (options.groupId) params.set("group_id", options.groupId);
    if (options.tableId) params.set("table_id", options.tableId);
    if (options.columnIndex !== undefined) params.set("column_index", String(options.columnIndex));
    if (options.outcome) params.set("outcome", options.outcome);
    if (options.source) params.set("source", options.source);
    return request<{ items: EvaluationDrilldownItem[]; total: number; offset: number; limit: number }>(
      `/api/datasets/${datasetId}/corpus/evaluation/drilldown?${params.toString()}`,
    );
  },
  corpusTables: (
    datasetId: string,
    options: { offset: number; limit: number; search?: string; challenge?: string; status?: string; scope?: string },
  ) => {
    const params = new URLSearchParams({
      offset: String(options.offset),
      limit: String(options.limit),
    });
    if (options.search) params.set("search", options.search);
    if (options.challenge) params.set("challenge", options.challenge);
    if (options.status) params.set("status", options.status);
    if (options.scope) params.set("scope", options.scope);
    return request<{ items: CorpusTableSummary[]; total: number; offset: number; limit: number }>(
      `/api/datasets/${datasetId}/corpus/tables?${params.toString()}`,
    );
  },
  corpusTable: (datasetId: string, tableId: string) =>
    request<CorpusTableDetail>(`/api/datasets/${datasetId}/corpus/tables/${tableId}`),
  corpusRows: (datasetId: string, tableId: string, offset = 0, limit = 50) =>
    request<{ items: CorpusRow[]; total: number; offset: number; limit: number }>(
      `/api/datasets/${datasetId}/corpus/tables/${tableId}/rows?offset=${offset}&limit=${limit}`,
    ),
  corpusProjection: (datasetId: string, tableId: string) =>
    request<RecordProjection>(
      `/api/datasets/${datasetId}/corpus/tables/${tableId}/projection`,
    ),
  corpusPredictions: (datasetId: string, tableId: string, source = "luna_ranker") =>
    request<CorpusPrediction[]>(
      `/api/datasets/${datasetId}/corpus/tables/${tableId}/predictions?source=${encodeURIComponent(source)}`,
    ),
  corpusCorrections: (datasetId: string, tableId: string) =>
    request<CorpusCorrection[]>(
      `/api/datasets/${datasetId}/corpus/tables/${tableId}/corrections`,
    ),
  previewCorpusCorrection: (body: {
    dataset_id: string;
    table_id: string;
    target_id: string;
    row_index: number;
    column_index: number;
    prediction_version: number;
    previous_label: Entity;
    proposed_label: Entity;
    evidence: Record<string, unknown>;
    group_id?: string | null;
    propagate?: boolean;
    baseline_source?: "luna_ranker" | "adfr_grasp_published";
  }) => request<CorpusCorrection>("/api/corpus-corrections/preview", {
    method: "POST",
    body: JSON.stringify(body),
  }),
  applyCorpusCorrection: (
    correctionId: string,
    predictionVersion: number,
    confirmPropagation = false,
  ) =>
    request<CorpusCorrection>(`/api/corpus-corrections/${correctionId}/apply`, {
      method: "POST",
      body: JSON.stringify({
        prediction_version: predictionVersion,
        confirm_propagation: confirmPropagation,
      }),
    }),
  undoCorpusCorrection: (correctionId: string) =>
    request<CorpusCorrection>(`/api/corpus-corrections/${correctionId}/undo`, {
      method: "POST",
    }),
};
