import type { AnnotationCase, ProvisionalPattern, RepairBoundary, RiskRegion, SemanticMapPoint } from "../types";

function fixtureCase(
  annotationId: string,
  datasetId: string,
  tableId: string,
  surfaceValue: string,
  predictedLabel: string,
  rowValues: string[],
  riskScore: number,
): AnnotationCase {
  return {
    annotation_id: annotationId,
    dataset_id: datasetId,
    table_id: tableId,
    row_index: 2,
    column_index: 0,
    surface_value: surfaceValue,
    current_predicted_entity: {
      entity_id: `fixture:${annotationId}`,
      label: predictedLabel,
      uri: `https://www.wikidata.org/wiki/fixture:${annotationId}`,
      kg_source: "Wikidata",
    },
    candidate_entities: [
      {
        entity_id: `fixture:${annotationId}`,
        label: predictedLabel,
        uri: `https://www.wikidata.org/wiki/fixture:${annotationId}`,
        kg_source: "Wikidata",
        aliases: [surfaceValue],
        description: "Deterministic boundary-editor fixture candidate",
        types: [],
        evidence: { retrieval_rank: 1, source: "stored-development-fixture" },
      },
    ],
    row_context: { values: rowValues },
    column_context: { header: "entity", position: 0 },
    table_context: { headers: ["entity", "context", "location"] },
    risk_signals: { reason: "existing_frozen_case_pattern", risk_score: riskScore },
    related_case_ids: [],
    region_ids: ["fixture-region"],
    review_status: "flagged",
    dataset_metadata: { fixture: true, annotation_type: "entity linking" },
  };
}

const extraCases = Array.from({ length: 18 }, (_, index) => fixtureCase(
  `fixture-extra-${index + 1}`,
  ["MAmmoTab", "BioDivTab", "Tough Tables"][index % 3],
  `TABLE-${String(index + 10).padStart(3, "0")}`,
  ["Atlas", "Mercury", "Aster", "Springfield", "Triumph", "Pariss"][index % 6],
  ["Atlas organization", "Mercury", "Aster Press", "Springfield", "Triumph Motorcycles", "Paris"][index % 6],
  [["Atlas", "mobility", "Berlin"], ["Mercury", "astronomical object", "—"], ["Aster", "publication", "Boston"]][index % 3],
  0.84 - index * 0.018,
));
const extraIds = extraCases.map((item) => item.annotation_id);
const fixtureCases = [
  fixtureCase("mammo-ourimbah", "MAmmoTab", "SODWNKLB", "Ourimbah United", "Ourimbah United FC", ["Ourimbah United", "2001", "Ourimbah"], 0.91),
  fixtureCase("mammo-ford", "MAmmoTab", "AEWQ2", "Ford", "Ford Motor Company", ["Ford", "manufacturer", "United States"], 0.87),
  fixtureCase("bio-quercus", "BioDivTab", "BIO-041", "Quercus robur", "Quercus robur", ["Quercus robur", "Fagaceae", "Europe"], 0.73),
  fixtureCase("bio-amanita", "BioDivTab", "BIO-052", "Amanita muscaria", "Amanita muscaria", ["Amanita muscaria", "Amanitaceae", "fungus"], 0.68),
  fixtureCase("tough-artur", "Tough Tables", "8QA9EYPI", "Artur Rasi-zadə", "Artur Rasizade", ["Artur Rasi-zadə", "New Azerbaijan Party", "Azerbaijan"], 0.62),
  fixtureCase("tough-weocraft", "Tough Tables", "1C9LFOKN", "Weo-craft", "No entity", ["Weo-craft", "Vermont", "VT"], 0.49),
  ...extraCases,
];

const fixturePatterns: ProvisionalPattern[] = [
  { pattern_id: "fixture-organization-context", region_id: "fixture-region", label: "Organization context", case_ids: ["mammo-ourimbah", "mammo-ford", "tough-artur", ...extraIds.slice(0, 3)], representative_case_ids: ["mammo-ourimbah"], grouping_evidence: { signal: "organization-like row context", common_context_terms: ["organization", "manufacturer", "location"] }, metadata: { provisional: true, authorizes_repair: false }, created_at: "2026-08-16T00:00:00Z", updated_at: "2026-08-16T00:00:00Z" },
  { pattern_id: "fixture-taxonomic-context", region_id: "fixture-region", label: "Taxonomic context", case_ids: ["bio-quercus", "bio-amanita", ...extraIds.slice(3, 7)], representative_case_ids: ["bio-quercus"], grouping_evidence: { signal: "taxonomic column structure", common_context_terms: ["family", "species", "Europe"] }, metadata: { provisional: true, authorizes_repair: false }, created_at: "2026-08-16T00:00:00Z", updated_at: "2026-08-16T00:00:00Z" },
  { pattern_id: "fixture-weak-evidence", region_id: "fixture-region", label: "Sparse context", case_ids: ["tough-weocraft", ...extraIds.slice(7, 12)], representative_case_ids: ["tough-weocraft"], grouping_evidence: { signal: "sparse candidate evidence", common_context_terms: ["name", "location"] }, metadata: { provisional: true, authorizes_repair: false }, created_at: "2026-08-16T00:00:00Z", updated_at: "2026-08-16T00:00:00Z" },
  { pattern_id: "fixture-publication-context", region_id: "fixture-region", label: "Publication context", case_ids: extraIds.slice(12), representative_case_ids: [extraIds[12], extraIds[16]], grouping_evidence: { signal: "publication-like row context", common_context_terms: ["publication", "press", "title"] }, metadata: { provisional: true, authorizes_repair: false }, created_at: "2026-08-16T00:00:00Z", updated_at: "2026-08-16T00:00:00Z" },
];

const fixtureAnchors = [[0.23, 0.28], [0.72, 0.27], [0.31, 0.72], [0.74, 0.72]];
const fixtureCaseById = new Map(fixtureCases.map((item) => [item.annotation_id, item]));
const fixtureSemanticMapPoints: SemanticMapPoint[] = fixturePatterns.flatMap((pattern, patternIndex) => {
  const [centerX, centerY] = fixtureAnchors[patternIndex];
  return pattern.case_ids.map((caseId, caseIndex) => {
    const item = fixtureCaseById.get(caseId)!;
    return {
      case_id: caseId,
      x: centerX + ((caseIndex % 3) - 1) * 0.055,
      y: centerY + (Math.floor(caseIndex / 3) - 0.5) * 0.05,
      surface_value: item.surface_value,
      current_entity: item.current_predicted_entity,
      table_id: item.table_id,
      cluster_id: pattern.pattern_id,
      cluster_label: pattern.label.replace(" context", ""),
      cluster_center_x: centerX,
      cluster_center_y: centerY,
      context_description: `${pattern.label}: ${(pattern.grouping_evidence.common_context_terms as string[]).join(" · ")}`,
      common_context_terms: pattern.grouping_evidence.common_context_terms as string[],
      is_representative: pattern.representative_case_ids.includes(caseId),
      risk_priority: Number(item.risk_signals.risk_score ?? 0),
    };
  });
});

export const boundaryDevelopmentRegion: RiskRegion = {
  id: "fixture-region",
  dataset_id: "multi-corpus-development-fixture",
  name: "Ambiguous Context",
  description: "A manageable set prioritized by simple label-blind context and recurrence signals.",
  case_ids: ["mammo-ourimbah", "mammo-ford", "bio-quercus", "bio-amanita", "tough-artur", "tough-weocraft", ...extraIds],
  cases: fixtureCases,
  risk_signals: {
    selector: "existing_frozen_region_fixture",
    context_heterogeneity: "available",
    candidate_evidence: "partial",
  },
  related_region_ids: [],
  metadata: {
    purpose: "boundary-editor interaction testing",
    review_region_category: "Ambiguous Context",
    secondary_categories: ["Inconsistent Recurrence"],
    annotation_type: "entity linking",
    proposed_repair_action: "Rerun entity linking with expanded candidate retrieval and row context.",
  },
  patterns: fixturePatterns,
  semantic_map_points: fixtureSemanticMapPoints,
  created_at: "2026-08-16T00:00:00Z",
  updated_at: "2026-08-16T00:00:00Z",
};

export const boundaryDevelopmentBoundary: RepairBoundary = {
  id: "boundary-fixture",
  source_risk_region_id: boundaryDevelopmentRegion.id,
  natural_language_intent: "Rerun entity linking with expanded candidate retrieval and row context.",
  proposed_correction: {
    target_case_id: "mammo-ourimbah",
    task_type: "CEA",
    surface_value: "Ourimbah United",
    decision: "keep",
    current_entity: {
      entity_id: "fixture:mammo-ourimbah",
      uri: "https://www.wikidata.org/wiki/fixture:mammo-ourimbah",
      label: "Ourimbah United FC",
      kg_source: "Wikidata",
    },
    proposed_entity: {
      entity_id: "fixture:mammo-ourimbah",
      uri: "https://www.wikidata.org/wiki/fixture:mammo-ourimbah",
      label: "Ourimbah United FC",
      kg_source: "Wikidata",
    },
    selection_source: "current",
  },
  positive_example_ids: ["mammo-ourimbah"],
  counterexample_ids: ["bio-quercus"],
  explicitly_included_ids: ["tough-artur"],
  explicitly_excluded_ids: ["bio-amanita"],
  deferred_ids: ["mammo-ford", "tough-weocraft", ...extraIds],
  explicitly_deferred_ids: [],
  membership: {
    included: ["mammo-ourimbah", "tough-artur"],
    excluded: ["bio-amanita", "bio-quercus"],
    deferred: ["mammo-ford", "tough-weocraft", ...extraIds],
    ambiguous: [],
  },
  contextual_conditions: [],
  boundary_version: 1,
  created_at: "2026-08-16T00:00:00Z",
  updated_at: "2026-08-16T00:00:00Z",
  status: "draft",
  provenance_events: [],
};
