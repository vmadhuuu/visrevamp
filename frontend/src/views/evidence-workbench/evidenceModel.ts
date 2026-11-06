import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { AnnotationCase, RuntimeCandidate, RuntimeEntity, Entity, EvidenceChallenge, LinkedCellContext, LensRelationship, LensWorkspace } from "../../types";
import { recordHeaders } from "../../lib/recordComparison";
import { api } from "../../services/api";

// ── entityPartition.ts ────────────────────────────────────────────────────────────────────────
export type PartitionCandidate = RuntimeCandidate & { isCurrent: boolean };
export type PartitionDimension = { id: string; label: string; sourceField: string; sourceValue: string; sourceIndices: number[]; method: string; cells: Map<string, EvidenceCell> };
export type PartitionGroup = { key: string; states: EvidenceCell["state"][]; candidates: PartitionCandidate[] };

export function candidateKey(candidate: { uri?: string | null; entity_id: string }) {
  const raw = candidate.entity_id || candidate.uri || "";
  return raw.match(/(?:^|\/)Q\d+$/i)?.[0].replace(/^\//, "").toUpperCase() ?? raw;
}

export function partitionCandidates(item: AnnotationCase): PartitionCandidate[] {
  const current = item.current_predicted_entity;
  const currentKey = current && candidateKey(current);
  const listed = [...new Map(item.candidate_entities.map(candidate => [candidateKey(candidate), { ...candidate, isCurrent: candidateKey(candidate) === currentKey }])).values()];
  if (current && currentKey && !/^nil$/i.test(currentKey) && !listed.some(candidate => candidate.isCurrent)) {
    listed.unshift({ ...current, aliases: [], types: [], evidence: {}, description: current.description ?? null, isCurrent: true });
  }
  return listed;
}

function allRows(item: AnnotationCase, candidate: RuntimeCandidate): EvidenceRow[] {
  const result = buildEntityEvidence(item, candidate, candidate);
  return [...result.visible, ...result.additional, ...result.unverified];
}

function sourceIndices(item: AnnotationCase, row: EvidenceRow): number[] {
  if (row.id === "name" || row.sourceField === "source cell") return [item.column_index];
  if (row.id.startsWith("context-")) return [Number(row.id.slice(8))];
  const headers = recordHeaders(item);
  if (row.sourceField === "target column header") return [item.column_index];
  const index = headers.findIndex(header => String(header).toLowerCase() === row.sourceField.toLowerCase());
  return index >= 0 ? [index] : [];
}

export function partitionDimensions(item: AnnotationCase, candidates: PartitionCandidate[]): PartitionDimension[] {
  if (!candidates.length) return [];
  const rowsByCandidate = new Map(candidates.map(candidate => [candidateKey(candidate), allRows(item, candidate)]));
  const template = rowsByCandidate.get(candidateKey(candidates[0])) ?? [];
  const dimensions: PartitionDimension[] = [];
  for (const row of template) {
    // Word overlap with a column header or an unrelated row value does not establish a
    // semantic relationship; keep it out of partition geometry.
    if (row.id === "column" || row.id.startsWith("context-")) continue;
    if (row.id === "type" && row.sourceField === "target column header" && (item.table_context.source_header_provenance as { verified?: boolean } | undefined)?.verified !== true) continue;
    const cells = new Map<string, EvidenceCell>();
    for (const candidate of candidates) {
      const record = rowsByCandidate.get(candidateKey(candidate))?.find(entry => entry.id === row.id);
      if (record) cells.set(candidateKey(candidate), record.current);
    }
    if (row.id !== "name" && ![...cells.values()].some(cell => cell.state !== "unknown")) continue;
    dimensions.push({ id: row.id, label: row.id === "year" ? "Season" : row.label, sourceField: row.sourceField, sourceValue: row.sourceValue, sourceIndices: sourceIndices(item, row), method: row.current.method, cells });
  }
  const order = (id: string) => id === "name" ? 0 : id === "year" ? 1 : id === "id" ? 2 : id === "type" ? 3 : 4;
  return dimensions.sort((a, b) => order(a.id) - order(b.id));
}

export function candidateGroups(candidates: PartitionCandidate[], dimensions: PartitionDimension[], selectedIds: string[]): PartitionGroup[] {
  if (!selectedIds.length) return [{ key: "all", states: [], candidates }];
  const selected = selectedIds.map(id => dimensions.find(dimension => dimension.id === id)).filter((item): item is PartitionDimension => Boolean(item));
  const groups = new Map<string, PartitionGroup>();
  for (const candidate of candidates) {
    const states = selected.map(dimension => dimension.cells.get(candidateKey(candidate))?.state ?? "unknown");
    const key = states.join("/");
    const group = groups.get(key) ?? { key, states, candidates: [] };
    group.candidates.push(candidate);
    groups.set(key, group);
  }
  const rank = (group: PartitionGroup) => group.states.includes("conflict") ? 0 : group.states.length && group.states.every(state => state === "match") ? 1 : 2;
  return [...groups.values()].sort((a, b) => rank(a) - rank(b));
}

export function dimensionContribution(candidates: PartitionCandidate[], dimensions: PartitionDimension[], selectedIds: string[]): string {
  if (!selectedIds.length) return `${candidates.length} ${candidates.length === 1 ? "candidate" : "candidates"} · choose a source check`;
  const latest = dimensions.find(dimension => dimension.id === selectedIds[selectedIds.length - 1]);
  if (!latest) return "No comparable evidence";
  const before = candidateGroups(candidates, dimensions, selectedIds.slice(0, -1));
  const after = candidateGroups(candidates, dimensions, selectedIds);
  const conflicts = candidates.filter(candidate => latest.cells.get(candidateKey(candidate))?.state === "conflict").length;
  const newSplits = after.length - before.length;
  if (conflicts) return `${conflicts} explicit ${conflicts === 1 ? "conflict" : "conflicts"} · ${Math.max(0, newSplits)} new ${newSplits === 1 ? "split" : "splits"}`;
  if (newSplits > 0) return `${newSplits} new ${newSplits === 1 ? "split" : "splits"} · no candidate excluded`;
  return "Shared or missing evidence · no new split";
}

export function linkedCandidate(candidate: PartitionCandidate): RuntimeEntity { return candidate; }

/**
 * The comparison that best separates the candidates: the most distinct outcomes, explicit
 * conflicts first. Null when no comparison yields more than one outcome (nothing separates them).
 */
export function mostInformativeDimension(candidates: PartitionCandidate[], dimensions: PartitionDimension[]): PartitionDimension | null {
  let best: PartitionDimension | null = null, bestScore = 0;
  for (const dimension of dimensions) {
    const states = candidates.map(candidate => dimension.cells.get(candidateKey(candidate))?.state ?? "unknown");
    const distinct = new Set(states).size;
    if (distinct < 2) continue;
    const score = distinct * 10 + (states.includes("conflict") ? 5 : 0) + (states.includes("match") ? 1 : 0);
    if (score > bestScore) { best = dimension; bestScore = score; }
  }
  return best;
}

/** Where a correction's chosen entity came from (the current link, a candidate, a search, or NIL). */
export type CorrectionSelectionSource = "current" | "candidate" | "search" | "nil";

// ── entityEvidence.ts ─────────────────────────────────────────────────────────────────────────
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

// ── evidenceQuestions.ts ──────────────────────────────────────────────────────────────────────
const MAX_NEIGHBORS = 6;
const asText = (row: unknown) => (Array.isArray(row) ? row.map(value => String(value ?? "")) : []);

/**
 * The exact snapshot the detective reads (also its cache key): the selected row, adjacent rows of
 * the same table, the candidates, and the deterministic checks View 3 already shows, so the model
 * can look beyond them.
 */
export function evidenceQuestionRequest(item: AnnotationCase, candidates: PartitionCandidate[], linkedCells?: LinkedCellContext) {
  const neighbors = Array.isArray(item.row_context.neighboring_rows) ? item.row_context.neighboring_rows : [];
  const offset = typeof item.row_context.target_row_offset === "number" ? item.row_context.target_row_offset : -1;
  return {
    annotation_id: item.annotation_id, table_id: item.table_id, row_index: item.row_index,
    column_index: item.column_index, surface_value: item.surface_value, headers: recordHeaders(item),
    values: asText(item.row_context.values),
    neighbor_rows: neighbors.filter((_, index) => index !== offset).slice(0, MAX_NEIGHBORS).map(asText),
    current_entity_id: item.current_predicted_entity ? candidateKey(item.current_predicted_entity) : null,
    table_caption: typeof item.table_context.caption === "string" ? item.table_context.caption : "",
    candidates: candidates.slice(0, 20).map(candidate => ({ id: candidateKey(candidate), label: candidate.label ?? candidate.entity_id,
      description: candidate.description ?? "", aliases: candidate.aliases ?? [], types: candidate.types ?? [] })),
    evidence_checks: partitionDimensions(item, candidates).slice(0, 8).map(dimension => ({
      label: dimension.label, source_field: dimension.sourceField.slice(0, 120), source_value: dimension.sourceValue.slice(0, 300),
      outcomes: Object.fromEntries([...dimension.cells].slice(0, 20).map(([id, cell]) => [id, cell.state])),
    })),
    linked_cells: linkedCells ? { total_count: linkedCells.total_count, observed_count: linkedCells.observed_count,
      linked_total: linkedCells.current_links.reduce((sum, link) => sum + Math.max(0, link.count), 0),
      current_links: linkedCells.current_links.slice(0, 12).map(link => ({ id: link.id, label: link.label, count: link.count })) } : null,
  };
}

/** How long a case must stay selected before the lens asks the model, so stepping through View 1 does not. */
export const SETTLE_MS = 450;

/**
 * Enquiry Lens questions for the selected case. View 3 starts this on selection: rendering never
 * waits for it (the recorded checks show first), the call starts only once the case has settled,
 * and the result is cached per evidence snapshot, so returning to a case does not ask again. A
 * challenge asks for a different question over the same snapshot; it is the reviewer's opinion,
 * not evidence.
 */
export function useEvidenceQuestions(item: AnnotationCase, candidates: PartitionCandidate[], challenge: EvidenceChallenge | null = null, linkedCells?: LinkedCellContext) {
  const request = { ...evidenceQuestionRequest(item, candidates, linkedCells), challenge };
  const [settled, setSettled] = useState(false);
  useEffect(() => {
    setSettled(false);
    const timer = window.setTimeout(() => setSettled(true), SETTLE_MS);
    return () => window.clearTimeout(timer);
  }, [item.annotation_id]);
  return useQuery({
    queryKey: ["evidence-detective", JSON.stringify(request)], queryFn: () => api.evidenceQuestions(request),
    staleTime: Infinity, gcTime: 30 * 60_000, retry: false, enabled: settled,
  });
}

// ── lensBaseline.ts ───────────────────────────────────────────────────────────────────────────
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

// ── sourceContext.ts ──────────────────────────────────────────────────────────────────────────
/** A column's display name: its header, or its position when the header was not recovered. */
export function headerOf(item: AnnotationCase, index: number) {
  const header = recordHeaders(item)[index];
  return header && !/header unavailable/.test(header) ? header : `Column ${index + 1}`;
}

/** Up to two row values beside the mention: the preferred cells first, else the nearest named cells. */
export function contextCells(item: AnnotationCase, preferred: number[]) {
  const headers = recordHeaders(item);
  const values = Array.isArray(item.row_context.values) ? item.row_context.values.map(value => String(value ?? "").trim()) : [];
  const usable = (index: number) => index !== item.column_index && index >= 0 && index < values.length && values[index] !== "";
  const named = (index: number) => !/header unavailable/.test(headers[index] ?? "");
  const nearest = values.map((_, index) => index).filter(usable).sort((a, b) => Number(named(b)) - Number(named(a)) || Math.abs(a - item.column_index) - Math.abs(b - item.column_index));
  return [...new Set([...preferred.filter(usable), ...nearest])].slice(0, 2).map(index => ({ index, header: headerOf(item, index), value: values[index] }));
}
