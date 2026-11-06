import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api } from "../../services/api";
import type { RealDatasetKey, ConsequenceProjection } from "../../types";
import type { WorkingBoundary } from "../../state/boundaryState";
import { consequenceColor, direction } from "../../styles/semanticColors";

// ── useConsequencePreview.ts ──────────────────────────────────────────────────────────────────
/**
 * The two backend consequence projections behind the Repair Impact bar. The backend computes every
 * consequence (app/consequences.py); this hook only decides which projection is requested:
 * - `consequence`: the reviewer's own authorized scope, once anything has been taught or decided;
 * - `machinePreview`: before that, what approving the machine proposal would change.
 */
export function useConsequencePreview({
  datasetKey,
  regionId,
  working,
  regionCaseIds,
  currentAuthorizedIncludeIds,
  currentAuthorizedExcludeIds,
  authorizedIncludeIds,
  authorizedExcludeIds,
  machineProposedIncludeIds,
  machineFlaggedConflictIds,
  proposalId,
  proposalMatchesWorking,
  consequenceTaught,
  historicalVersion,
  sessionStartedAt,
}: {
  datasetKey: RealDatasetKey;
  regionId: string;
  working: WorkingBoundary;
  regionCaseIds: string[] | undefined;
  currentAuthorizedIncludeIds: string[];
  currentAuthorizedExcludeIds: string[];
  authorizedIncludeIds: string[];
  authorizedExcludeIds: string[];
  machineProposedIncludeIds: string[];
  machineFlaggedConflictIds: string[];
  proposalId: string | undefined;
  proposalMatchesWorking: boolean;
  consequenceTaught: boolean;
  historicalVersion: number | null;
  sessionStartedAt: string;
}) {
  const consequence = useQuery({
    queryKey: [
      "consequence-projection",
      datasetKey,
      regionId,
      working.proposed_correction,
      currentAuthorizedIncludeIds,
      currentAuthorizedExcludeIds,
      authorizedIncludeIds,
      authorizedExcludeIds,
      working.deferred_ids,
      working.explicitly_deferred_ids,
      machineProposedIncludeIds,
      machineFlaggedConflictIds,
    ],
    queryFn: () =>
      api.consequenceProjection({
        dataset_key: datasetKey,
        region_id: regionId,
        seed_annotation_id: working.proposed_correction!.target_case_id,
        proposed_correction: working.proposed_correction!,
        current_authorized_include_ids: currentAuthorizedIncludeIds,
        current_authorized_exclude_ids: currentAuthorizedExcludeIds,
        authorized_include_ids: authorizedIncludeIds,
        authorized_exclude_ids: authorizedExcludeIds,
        deferred_ids:
          regionCaseIds?.filter(
            (id) =>
              !authorizedIncludeIds.includes(id) &&
              !authorizedExcludeIds.includes(id),
          ) ?? [],
        explicitly_deferred_ids: working.explicitly_deferred_ids,
        machine_proposed_include_ids: machineProposedIncludeIds,
        machine_flagged_conflict_ids: machineFlaggedConflictIds,
        session_started_at: sessionStartedAt,
      }),
    enabled: Boolean(regionId) && consequenceTaught && !historicalVersion,
    // Keep the last projection on screen (marked as updating) while a teaching or boundary change
    // is recomputed, so the bar transitions instead of blanking.
    placeholderData: keepPreviousData,
    retry: false,
  });
  const previewIncludeIds = [...new Set([...authorizedIncludeIds, ...machineProposedIncludeIds])].filter(
    (id) => !authorizedExcludeIds.includes(id) && !working.deferred_ids.includes(id),
  );
  const machinePreview = useQuery({
    queryKey: ["machine-proposal-consequences", datasetKey, regionId, proposalId, previewIncludeIds, authorizedExcludeIds, working.explicitly_deferred_ids],
    queryFn: () => api.consequenceProjection({
      dataset_key: datasetKey,
      region_id: regionId,
      seed_annotation_id: working.proposed_correction!.target_case_id,
      proposed_correction: working.proposed_correction!,
      current_authorized_include_ids: currentAuthorizedIncludeIds,
      current_authorized_exclude_ids: currentAuthorizedExcludeIds,
      authorized_include_ids: previewIncludeIds,
      authorized_exclude_ids: authorizedExcludeIds,
      deferred_ids: regionCaseIds?.filter(id => !previewIncludeIds.includes(id) && !authorizedExcludeIds.includes(id)) ?? [],
      explicitly_deferred_ids: working.explicitly_deferred_ids,
      machine_proposed_include_ids: machineProposedIncludeIds,
      machine_flagged_conflict_ids: machineFlaggedConflictIds,
      session_started_at: sessionStartedAt,
    }),
    // Also with zero machine proposals: "nothing would change" is itself an impact to show.
    enabled: Boolean(regionId && proposalMatchesWorking && working.proposed_correction) && !consequenceTaught && !historicalVersion,
    placeholderData: keepPreviousData,
    retry: false,
  });
  return { consequence, machinePreview };
}

// ── impactSegments.ts ─────────────────────────────────────────────────────────────────────────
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
