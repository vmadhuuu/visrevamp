import type { ProvisionalPattern } from "../../../types";

export function patternEvidenceLabels(pattern: ProvisionalPattern): string[] {
  const stored = pattern.grouping_evidence.why_grouped;
  if (Array.isArray(stored)) return stored.filter((item): item is string => typeof item === "string");
  const labels: string[] = [];
  if (pattern.grouping_evidence.common_header) labels.push("Similar table/column context");
  if (pattern.grouping_evidence.shared_normalized_target) labels.push("Recurring surface values");
  const components = pattern.grouping_evidence.average_similarity_components;
  if (components && typeof components === "object") {
    const values = components as Record<string, unknown>;
    if (Number(values.candidate ?? 0) > 0) labels.push("Shared candidate evidence");
    if (Number(values.structural ?? 0) >= 0.5) labels.push("Structural similarity");
    if (Number(values.semantic ?? 0) >= 0.25) labels.push("Similar semantic context");
  }
  if (typeof pattern.grouping_evidence.signal === "string") labels.push(pattern.grouping_evidence.signal);
  return labels.length ? labels : ["Mixed or weak grouping evidence"];
}
