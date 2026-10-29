import type { AnnotationCase } from "../types";

export type RecordRelationship = {
  caseId: string;
  sameMention: boolean;
  sameEntity: boolean;
  sameTable: boolean;
  sharedFields: string[];
};

export function normalizedRecordValue(value: unknown) {
  if (value === null || value === undefined) return "";
  const text = typeof value === "object" ? JSON.stringify(value) : String(value);
  return text.trim().toLocaleLowerCase().replace(/\s+/g, " ");
}

export function recordHeaders(item: AnnotationCase) {
  const values = Array.isArray(item.row_context.values) ? item.row_context.values : [];
  const saved = Array.isArray(item.table_context.headers) ? item.table_context.headers : [];
  return values.map((_, index) => {
    const header = saved[index];
    return header === null || header === undefined || header === "" ? `Column ${index + 1} · header unavailable` : String(header);
  });
}

export function recordValuesByHeader(item: AnnotationCase) {
  const headers = recordHeaders(item);
  const values = Array.isArray(item.row_context.values) ? item.row_context.values : [];
  const result = new Map<string, unknown>();
  headers.forEach((header, index) => {
    const key = normalizedRecordValue(header);
    if (key && !key.includes("header unavailable") && !/^col(?:umn)?\d+$/.test(key) && !result.has(key)) result.set(key, values[index]);
  });
  return result;
}

function entityId(item: AnnotationCase) {
  return normalizedRecordValue(item.current_predicted_entity?.uri ?? item.current_predicted_entity?.entity_id);
}

export function compareRecords(focus: AnnotationCase, candidate: AnnotationCase): RecordRelationship {
  const focusValues = recordValuesByHeader(focus);
  const candidateValues = recordValuesByHeader(candidate);
  const targetHeader = normalizedRecordValue(recordHeaders(focus)[focus.column_index]);
  const sharedFields = [...focusValues].flatMap(([header, value]) => {
    if (header === targetHeader || !candidateValues.has(header)) return [];
    const left = normalizedRecordValue(value);
    const right = normalizedRecordValue(candidateValues.get(header));
    return left && right && left === right ? [header] : [];
  });
  const focusEntity = entityId(focus);
  const candidateEntity = entityId(candidate);
  return {
    caseId: candidate.annotation_id,
    sameMention: normalizedRecordValue(focus.surface_value) === normalizedRecordValue(candidate.surface_value),
    sameEntity: Boolean(focusEntity && candidateEntity && focusEntity === candidateEntity),
    sameTable: focus.table_id === candidate.table_id,
    sharedFields,
  };
}

/** Rows of the same mention from other tables that View 2 shows for every cell. */
export const RELATED_ROWS = 8;

export function rankRelatedRecords(focus: AnnotationCase, candidates: AnnotationCase[]) {
  return candidates
    .filter((candidate) => candidate.annotation_id !== focus.annotation_id)
    .map((candidate) => ({ candidate, relationship: compareRecords(focus, candidate) }))
    .sort((left, right) =>
      right.relationship.sharedFields.length - left.relationship.sharedFields.length
      || Number(right.relationship.sameEntity) - Number(left.relationship.sameEntity)
      || Number(right.relationship.sameMention) - Number(left.relationship.sameMention)
      || Number(left.relationship.sameTable) - Number(right.relationship.sameTable)
      || left.candidate.annotation_id.localeCompare(right.candidate.annotation_id));
}
