import type { AnnotationCase, LensRelationship, LensWorkspace } from "../../../types";
import { candidateKey, mostInformativeDimension, partitionDimensions, type PartitionCandidate } from "./entityPartition";

/**
 * View 3's recorded checks in the Enquiry Lens's own shape, so the workspace renders before (or
 * without) the AI. A check's match or conflict is drawn as a connection; it never excludes a
 * candidate. Only the AI's validated findings narrow, and only the reviewer decides.
 */
export function baselineWorkspace(item: AnnotationCase, candidates: PartitionCandidate[]): LensWorkspace {
  const dimensions = partitionDimensions(item, candidates);
  const relationships: LensRelationship[] = dimensions.flatMap(dimension => (["match", "conflict"] as const).flatMap(state => {
    const members = candidates.flatMap(candidate => {
      const cell = dimension.cells.get(candidateKey(candidate));
      return cell?.state === state ? [{ candidate_id: candidateKey(candidate), label: candidate.label ?? candidate.entity_id,
        value: cell.compactValue ?? cell.candidateValue, status: state === "match" ? "supported" as const : "contradicted" as const }] : [];
    });
    if (!members.length) return [];
    const field = [...dimension.cells.values()].find(cell => cell.state === state)?.candidateField || dimension.label;
    return [{ id: `check:${dimension.id}:${state}`, comparator: state === "match" ? "check_match" as const : "check_conflict" as const,
      left: { source: "existing_check" as const, label: `${dimension.label} check`, value: dimension.sourceValue, column: dimension.sourceIndices.find(index => index !== item.column_index) ?? dimension.sourceIndices[0] ?? null, entity_id: null, entity_label: "" },
      right: { source: "existing_check" as const, label: field, value: "", column: null, entity_id: null, entity_label: "" }, members }];
  }));
  const informative = mostInformativeDimension(candidates, dimensions);
  return {
    summary_status: { headline: informative ? `${informative.label} differs` : candidates.length > 1 ? "No check separates them" : candidates.length ? "One stored candidate" : "No stored candidate",
      sufficiency: "not_distinguished", remaining: candidates.length, total: candidates.length, excluded_by_fact: 0, excluded_by_interpretation: 0,
      readiness: candidates.length ? "not_narrowed" : "none_left", records: candidates.length, lookups: 0 },
    evidence_used: [],
    candidate_effect: candidates.map(candidate => {
      const id = candidateKey(candidate);
      return { candidate_id: id, label: candidate.label ?? candidate.entity_id, group: "plausible" as const, status: "unresolved" as const, basis: "none" as const, rule: "",
        relation_ids: relationships.filter(relation => relation.members.some(member => member.candidate_id === id)).map(relation => relation.id),
        chip: "", reason: "Recorded checks only", evidence_ids: [], before: null, current: candidate.isCurrent };
    }),
    next_step: { kind: "compare_remaining", label: `Compare the ${candidates.length}`, columns: [] },
    challengeable_claim: "",
    relationships,
  };
}

/**
 * The AI workspace plus any recorded check on an attribute it did not compare, so deterministic
 * checks stay visible without repeating a comparison the AI already draws.
 */
export function withRecordedChecks(workspace: LensWorkspace, baseline: LensWorkspace): LensWorkspace {
  const relations = workspace.relationships ?? [];
  const cited = new Set(relations.filter(relation => relation.left.source === "existing_check").map(relation => `${relation.left.label}:${relation.comparator}`.toLowerCase()));
  const columns = new Set(relations.flatMap(relation => relation.left.column !== null ? [relation.left.column] : []));
  const missing = (baseline.relationships ?? []).filter(relation => !cited.has(`${relation.left.label}:${relation.comparator}`.toLowerCase()) && !(relation.left.column !== null && columns.has(relation.left.column)));
  return missing.length ? { ...workspace, relationships: [...relations, ...missing] } : workspace;
}
