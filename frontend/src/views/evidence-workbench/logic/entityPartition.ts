import type { AnnotationCase, RuntimeCandidate, RuntimeEntity } from "../../../types";
import { buildEntityEvidence, type EvidenceCell, type EvidenceRow } from "./entityEvidence";
import { recordHeaders } from "../../../lib/recordComparison";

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
