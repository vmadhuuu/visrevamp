import type { AnnotationCase, Entity, RuntimeCandidate, RuntimeEntity } from "../../../types";
import { recordHeaders } from "../../../lib/recordComparison";

export type EvidenceEntity = RuntimeEntity | RuntimeCandidate | Entity;
export type EvidenceState = "match" | "conflict" | "unknown";
export type EvidenceSide = "current" | "alternative";
export type EvidenceCell = {
  state: EvidenceState;
  candidateField: string;
  candidateValue: string;
  method: string;
  compactValue?: string;
};
export type EvidenceRow = {
  id: string;
  label: string;
  sourceField: string;
  sourceValue: string;
  centerValue?: string;
  current: EvidenceCell;
  alternative: EvidenceCell;
  priority: "conflict" | "distinct" | "shared" | "unverified";
};
export type EvidenceComparison = {
  visible: EvidenceRow[];
  unverified: EvidenceRow[];
  additional: EvidenceRow[];
  hasDistinction: boolean;
};

const unknownValues = /^(?:undetermined|unknown|unavailable|null|n\/a|—|-)$/i;
const yearField = /^(?:season|year|date|period|time)(?:\s|$)/i;
const idField = /^(?:wikidata\s*)?(?:id|identifier|uri|url)$/i;
const typeField = /^(?:type|kind|class|category|phylum|genus|species)$/i;
const genericHeader = /^(?:col(?:umn)?\s*\d+|Column \d+ · header unavailable)$/i;
const stopWords = new Set(["and", "are", "for", "from", "into", "name", "none", "the", "this", "with", "year", "season", "club", "team", "league", "united"]);
const yearPattern = /\b(?:1[5-9]\d{2}|20\d{2})(?:\s*[-–]\s*(?:\d{2}|(?:1[5-9]|20)\d{2}))?\b/;

const labelOf = (entity: EvidenceEntity | null) => entity && "label" in entity && entity.label ? entity.label : entity && "text" in entity ? entity.text : "";
const descriptionOf = (entity: EvidenceEntity | null) => entity && "description" in entity && typeof entity.description === "string" ? entity.description : "";
const aliasesOf = (entity: EvidenceEntity | null) => entity && "aliases" in entity && Array.isArray(entity.aliases) ? entity.aliases : [];
const typesOf = (entity: EvidenceEntity | null) => entity && "types" in entity && Array.isArray(entity.types) ? entity.types : [];
const entityId = (entity: EvidenceEntity | null) => entity && "entity_id" in entity ? entity.entity_id : entity?.uri ?? "";
const normalize = (value: string) => value.normalize("NFKD").replace(/\p{Diacritic}/gu, "").toLocaleLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();
const tokens = (value: string) => new Set(normalize(value).split(/\s+/).filter(word => word.length >= 4 && !stopWords.has(word) && !yearPattern.test(word)));
const yearOf = (value: string) => value.match(yearPattern)?.[0].replace(/\s+/g, "").replace("–", "-") ?? null;
const idOf = (value: string) => value.match(/(?:^|\/)Q\d+$/i)?.[0].replace(/^\//, "").toUpperCase() ?? null;
const unknown = (field: string, value: string, method: string): EvidenceCell => ({ state: "unknown", candidateField: field, candidateValue: value || "Unavailable", method });

function priorityOf(current: EvidenceCell, alternative: EvidenceCell): EvidenceRow["priority"] {
  if (current.state === "conflict" || alternative.state === "conflict") return "conflict";
  if (current.state !== alternative.state && (current.state === "match" || alternative.state === "match")) return "distinct";
  if (current.state === "match" && alternative.state === "match") return "shared";
  return "unverified";
}

function row(id: string, label: string, sourceField: string, sourceValue: string, current: EvidenceCell, alternative: EvidenceCell, centerValue?: string): EvidenceRow {
  return { id, label, sourceField, sourceValue, current, alternative, centerValue, priority: priorityOf(current, alternative) };
}

function nameCell(surface: string, entity: EvidenceEntity | null): EvidenceCell {
  const names = [{ field: "label", value: labelOf(entity) }, ...aliasesOf(entity).map(value => ({ field: "alias", value }))].filter(item => item.value);
  const target = normalize(surface);
  const hit = names.find(({ value }) => {
    const normalized = normalize(value);
    return normalized === target || (target.length >= 4 && ` ${normalized} `.includes(` ${target} `));
  });
  if (hit) return { state: "match", candidateField: hit.field, candidateValue: hit.value, method: "Observed text; exact normalized name or whole-phrase overlap. This does not verify identity." };
  return unknown("label / aliases", names.map(item => item.value).join(" · "), "No literal name agreement established; different wording is not a contradiction.");
}

function yearCell(sourceYear: string, entity: EvidenceEntity | null): EvidenceCell {
  const label = labelOf(entity);
  // Only a leading year in the entity's title is treated as an edition year. Dates in a
  // description can describe something else and must never become temporal evidence here.
  const candidateYear = label.trimStart().match(/^(?:1[5-9]\d{2}|20\d{2})(?:\s*[-–]\s*(?:\d{2}|(?:1[5-9]|20)\d{2}))?\b/)?.[0].replace(/\s+/g, "").replace("–", "-") ?? null;
  if (!candidateYear) return unknown("entity label", label, "No leading edition year in the candidate label; no temporal comparison is available.");
  return {
    state: candidateYear === sourceYear ? "match" : "conflict",
    candidateField: "entity label",
    candidateValue: label,
    compactValue: candidateYear,
    method: "Rule: compare the source's explicit year with a leading year in the candidate title. This is a title check, not a verified KG date.",
  };
}

function typeCell(sourceType: string, entity: EvidenceEntity | null): EvidenceCell {
  const types = typesOf(entity);
  const hit = types.find(type => normalize(type) === normalize(sourceType));
  if (hit) return { state: "match", candidateField: "retrieved type", candidateValue: hit, method: "Observed source header or type value exactly matches a retrieved candidate type." };
  return unknown("retrieved types", types.join(" · "), "No exact type agreement established. Type hierarchies and exclusivity are not inferred.");
}

function idCell(sourceId: string, entity: EvidenceEntity | null): EvidenceCell {
  const raw = entityId(entity);
  const candidateId = idOf(raw);
  if (!candidateId) return unknown("entity ID", raw, "Candidate has no comparable Wikidata Q identifier.");
  return { state: sourceId === candidateId ? "match" : "conflict", candidateField: "entity ID", candidateValue: raw, compactValue: candidateId, method: "Observed Wikidata Q identifiers compared exactly." };
}

function contextCell(sourceValue: string, entity: EvidenceEntity | null): EvidenceCell {
  const sourceTerms = tokens(sourceValue);
  const fields = [{ field: "description", value: descriptionOf(entity) }, ...typesOf(entity).map(value => ({ field: "retrieved type", value }))];
  const hit = fields.flatMap(({ field, value }) => [...tokens(value)].filter(term => sourceTerms.has(term)).map(term => ({ field, value, term })))[0];
  if (hit) return { state: "match", candidateField: hit.field, candidateValue: hit.value, compactValue: hit.term, method: `Rule: the exact word “${hit.term}” appears in both the source value and candidate metadata. This is lexical agreement, not a verified relationship.` };
  return unknown("description / retrieved types", fields.map(item => item.value).filter(Boolean).join(" · "), "No source word found in comparable candidate metadata; this is not a mismatch.");
}

function columnCell(header: string, entity: EvidenceEntity | null): EvidenceCell {
  const sourceTerms = new Set(normalize(header).split(/\s+/).filter(term => term.length >= 4 && !["name", "value", "entity", "column"].includes(term)));
  const fields = [{ field: "entity label", value: labelOf(entity) }, { field: "description", value: descriptionOf(entity) }, ...typesOf(entity).map(value => ({ field: "retrieved type", value }))];
  const hit = fields.flatMap(({ field, value }) => [...new Set(normalize(value).split(/\s+/))].filter(term => sourceTerms.has(term)).map(term => ({ field, value, term })))[0];
  if (hit) return { state: "match", candidateField: hit.field, candidateValue: hit.value, compactValue: hit.term, method: `Rule: the source column word “${hit.term}” appears literally in candidate metadata. This is a column cue, not proof of entity type or identity.` };
  return unknown("label / description / retrieved types", fields.map(item => item.value).filter(Boolean).join(" · "), "No literal column cue found in candidate metadata; this is not a mismatch.");
}

export function buildEntityEvidence(item: AnnotationCase, current: EvidenceEntity | null, alternative: EvidenceEntity | null): EvidenceComparison {
  const values = Array.isArray(item.row_context.values) ? item.row_context.values : [];
  const headers = recordHeaders(item);
  const facts = values.map((raw, index) => ({ index, label: headers[index] ?? "", value: String(raw ?? "").trim() }))
    .filter(fact => fact.value && !unknownValues.test(fact.value) && !genericHeader.test(fact.label) && /[\p{L}]/u.test(fact.label) && fact.value.length <= 80 && (!/^\d+(?:\.\d+)?$/.test(fact.value) || yearField.test(fact.label) || idField.test(fact.label)));
  const rows: EvidenceRow[] = [];
  const sourceYearFact = facts.find(fact => yearField.test(fact.label) && yearOf(fact.value)) ?? null;
  if (sourceYearFact) {
    const sourceYear = yearOf(sourceYearFact.value)!;
    rows.push(row("year", sourceYearFact.label, sourceYearFact.label, sourceYearFact.value, yearCell(sourceYear, current), yearCell(sourceYear, alternative), sourceYear));
  }
  const idFact = facts.find(fact => idField.test(fact.label) && idOf(fact.value)) ?? null;
  if (idFact) {
    const sourceId = idOf(idFact.value)!;
    rows.push(row("id", "ID", idFact.label, idFact.value, idCell(sourceId, current), idCell(sourceId, alternative), sourceId));
  }
  const targetHeader = headers[item.column_index] ?? "";
  const explicitType = facts.find(fact => fact.index !== item.column_index && typeField.test(fact.label) && fact.value.length <= 30);
  const sourceType = explicitType?.value ?? (typeField.test(targetHeader) ? targetHeader : null);
  if (sourceType) rows.push(row("type", "Type", explicitType?.label ?? "target column header", sourceType, typeCell(sourceType, current), typeCell(sourceType, alternative), sourceType));
  if (!sourceType && targetHeader && !genericHeader.test(targetHeader) && !yearField.test(targetHeader) && !idField.test(targetHeader) && !` ${normalize(item.surface_value)} `.includes(` ${normalize(targetHeader)} `)) {
    rows.push(row("column", "Header", "target column header", targetHeader, columnCell(targetHeader, current), columnCell(targetHeader, alternative), targetHeader));
  }
  rows.push(row("name", "Name", "source cell", item.surface_value, nameCell(item.surface_value, current), nameCell(item.surface_value, alternative)));
  facts.filter(fact => fact.index !== item.column_index && fact !== sourceYearFact && fact !== idFact && fact !== explicitType && !idField.test(fact.label) && !yearField.test(fact.label) && fact.value.length <= 40)
    .slice(0, 5).forEach(fact => rows.push(row(`context-${fact.index}`, fact.label, fact.label, fact.value, contextCell(fact.value, current), contextCell(fact.value, alternative), fact.value)));

  // Both lanes use the same source facts; presentation order expresses evidence category, not a score.
  const order = { conflict: 0, distinct: 1, shared: 2, unverified: 3 };
  rows.sort((left, right) => order[left.priority] - order[right.priority]);
  const available = rows.filter(evidence => evidence.priority !== "unverified");
  return {
    visible: available.slice(0, 3),
    additional: available.slice(3),
    unverified: rows.filter(evidence => evidence.priority === "unverified"),
    hasDistinction: available.some(evidence => evidence.priority === "conflict" || evidence.priority === "distinct"),
  };
}
