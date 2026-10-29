import type { AnnotationCase } from "../types";

export type EntityHighlightSets = {
  label: string;
  linkedIds: Set<string>;
  candidateIds: Set<string>;
};

function entityKey(entity?: { uri?: string | null; entity_id: string } | null) {
  return entity?.uri || entity?.entity_id || "";
}

// Cases on the map related to the entity inspected in View 4: those whose current link already is
// that entity, and those that merely list it among their cached candidates. The selected case and
// cases without a map position are left out so the counts match what the map actually draws.
export function buildEntityHighlight(
  cases: AnnotationCase[],
  plottedIds: Set<string>,
  selectedCaseId: string | null,
  entity: { id: string; label: string },
): EntityHighlightSets {
  const linkedIds = new Set<string>();
  const candidateIds = new Set<string>();
  for (const item of cases) {
    if (item.annotation_id === selectedCaseId || !plottedIds.has(item.annotation_id)) continue;
    if (entityKey(item.current_predicted_entity) === entity.id) linkedIds.add(item.annotation_id);
    else if (item.candidate_entities.some((candidate) => entityKey(candidate) === entity.id)) candidateIds.add(item.annotation_id);
  }
  return { label: entity.label, linkedIds, candidateIds };
}
