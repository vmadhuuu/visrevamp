import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../../../services/api";
import { recordHeaders } from "../../../lib/recordComparison";
import type { AnnotationCase, EvidenceChallenge, LinkedCellContext } from "../../../types";
import { candidateKey, partitionDimensions, type PartitionCandidate } from "./entityPartition";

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
