import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api } from "../../services/api";
import type { RealDatasetKey } from "../../types";
import type { WorkingBoundary } from "../../state/boundaryState";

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
