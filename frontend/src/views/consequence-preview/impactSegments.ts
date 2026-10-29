import type { ConsequenceProjection } from "../../types";
import { consequenceColor, direction } from "../../styles/semanticColors";

export type ImpactOutcome = "change" | "already" | "protected" | "deferred" | "unresolved";

export type ImpactSegment = {
  key: ImpactOutcome;
  label: string;
  /** Key label; the full label stays in tooltips and accessible names. */
  key_label: string;
  short: string;
  ids: string[];
  color: string;
  ink: string;
  /** Pale fills get an outline so they never vanish against the panel. */
  outline?: string;
};

/**
 * The five mutually exclusive outcomes of the backend consequence projection, in reading order.
 * The backend partitions the mention population (sim/metrics.compute_consequence_facts rejects
 * overlapping scope categories and derives "unreviewed" as the remainder), so the denominator is the
 * projected population. Should a response ever overlap, a cell is counted once, in its first
 * category, and `overlaps` reports it rather than silently inflating the bar.
 */
export function impactSegments(projection: ConsequenceProjection, hypothetical: boolean) {
  const raw: Array<Omit<ImpactSegment, "ids"> & { ids: string[] }> = [
    { key: "change", label: "Would change", key_label: "Would change", short: "change", ids: projection.would_change_annotation_ids, color: consequenceColor.repair, ink: "#ffffff" },
    { key: "already", label: "Already linked to target", key_label: "Already on target", short: "already", ids: projection.unchanged_annotation_ids, color: direction.change.pale, ink: direction.change.text, outline: direction.change.line },
    { key: "protected", label: "Explicitly protected", key_label: "Protected", short: "protected", ids: projection.exception_annotation_ids, color: consequenceColor.preserve, ink: "#ffffff" },
    { key: "deferred", label: "Deferred", key_label: "Deferred", short: "deferred", ids: projection.explicitly_deferred_annotation_ids, color: consequenceColor.defer, ink: "#ffffff" },
    { key: "unresolved", label: hypothetical ? "Not proposed · not authorized" : "Unresolved · not authorized", key_label: hypothetical ? "Not proposed" : "Unresolved", short: hypothetical ? "not proposed" : "unresolved", ids: projection.unreviewed_annotation_ids, color: consequenceColor.unauthorized, ink: "#52514e", outline: "#cfcec8" },
  ];
  const seen = new Set<string>();
  let overlaps = 0;
  const segments: ImpactSegment[] = raw.map((segment) => {
    const ids: string[] = [];
    for (const id of segment.ids) {
      if (seen.has(id)) { overlaps += 1; continue; }
      seen.add(id);
      ids.push(id);
    }
    return { ...segment, ids };
  });
  const reported = projection.population?.count?.value;
  const total = typeof reported === "number" && reported >= seen.size ? reported : seen.size;
  return { segments, total, overlaps, covered: seen.size };
}

export const percent = (count: number, total: number) =>
  !total ? "0%" : count && count / total < 0.01 ? "<1%" : `${Math.round((100 * count) / total)}%`;
