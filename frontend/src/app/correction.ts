/**
 * Pure helpers for the entity correction a reviewer establishes in View 3 (the seed decision) and
 * the working boundary it starts. No React, no I/O.
 */
import type {
  AnnotationCase,
  BoundaryCorrection,
  Entity,
  RepairOpportunity,
  RuntimeCandidate,
  RuntimeEntity,
} from "../types";
import { emptyWorkingBoundary, type WorkingBoundary } from "../state/boundaryState";
import type { CorrectionSelectionSource } from "../views/evidence-workbench/EntityCandidatesView";

const ACTIONS = [
  "Retrieve additional candidates before reannotation.",
  "Reannotate using additional table context.",
  "Reconsider recurrent cases with inconsistent predictions.",
  "Obtain and inspect additional evidence before deciding.",
  "Reconsider related type/property annotations using shared schema context.",
  "Retrieve additional candidates + reannotate",
  "Verify with stronger model",
  "Assign NIL / no suitable candidate",
] as const;

export const proposedAction = (
  metadata: Record<string, unknown>,
  opportunity?: RepairOpportunity,
) =>
  opportunity?.proposed_repair_action ??
  (typeof metadata.proposed_repair_action === "string"
    ? metadata.proposed_repair_action
    : ACTIONS[0]);
export const sameIds = (left: string[], right: string[]) =>
  [...left].sort().join("|") === [...right].sort().join("|");
const correctionEntity = (
  entity: RuntimeEntity | RuntimeCandidate | Entity,
) => ({
  entity_id: "entity_id" in entity ? entity.entity_id : entity.uri,
  uri: entity.uri,
  label: entity.label || ("text" in entity ? entity.text : null) || entity.uri,
  description: "description" in entity ? entity.description : undefined,
  kg_source: entity.kg_source,
});
export const correctionLabel = (entity?: Record<string, unknown> | null) => {
  const label = String(
    entity?.label || entity?.uri || entity?.entity_id || "No current entity",
  );
  const description =
    typeof entity?.description === "string" ? entity.description.trim() : "";
  return description
    ? `${label} (${description.length > 58 ? `${description.slice(0, 57)}…` : description})`
    : label;
};

const entityIdentity = (entity?: Record<string, unknown> | null) =>
  String(entity?.uri || entity?.entity_id || "NIL");
/** Same seed, same decision and same intended entity; how the entity was found does not matter. */
export const sameCorrectionTarget = (
  left: BoundaryCorrection | null | undefined,
  right: BoundaryCorrection,
) =>
  Boolean(
    left &&
      left.target_case_id === right.target_case_id &&
      left.decision === right.decision &&
      entityIdentity(left.proposed_entity) === entityIdentity(right.proposed_entity),
  );
export const currentEntityOf = (item: AnnotationCase) => {
  const current = item.current_predicted_entity;
  if (!current) return null;
  const currentId = current.uri || current.entity_id;
  return (
    item.candidate_entities.find(
      (candidate) => (candidate.uri || candidate.entity_id) === currentId,
    ) ?? current
  );
};

/** The working boundary a View 4 entity decision establishes for one case. */
export function correctionWorking(
  caseIds: string[],
  item: AnnotationCase,
  decision: "keep" | "replace" | "nil",
  entity: RuntimeEntity | RuntimeCandidate | Entity,
  source: CorrectionSelectionSource,
) {
  const rawTaskType = String(
    item.dataset_metadata.annotation_type ?? "CEA",
  ).toUpperCase();
  const taskType =
    (["CEA", "CTA", "CPA"] as const).find((value) => value === rawTaskType) ??
    "CEA";
  const described = currentEntityOf(item);
  const currentEntity = described ? correctionEntity(described) : null;
  const proposedEntity = correctionEntity(entity);
  const correction: BoundaryCorrection = {
    target_case_id: item.annotation_id,
    task_type: taskType,
    surface_value: item.surface_value,
    decision,
    current_entity: currentEntity,
    proposed_entity: proposedEntity,
    selection_source: source,
  };
  const action =
    decision === "keep"
      ? `Keep “${item.surface_value}” linked to ${correctionLabel(proposedEntity)}.`
      : decision === "nil"
        ? `Assign NIL to “${item.surface_value}”.`
        : `Replace ${correctionLabel(currentEntity)} with ${correctionLabel(proposedEntity)} for “${item.surface_value}”.`;
  // Selecting an entity defines the intended correction. The page then records the seed as its
  // initial supporting example (decision 191); authorization stays a separate, explicit decision.
  const working: WorkingBoundary = {
    ...emptyWorkingBoundary(caseIds, action),
    proposed_correction: correction,
  };
  return { correction, proposedEntity, working };
}
