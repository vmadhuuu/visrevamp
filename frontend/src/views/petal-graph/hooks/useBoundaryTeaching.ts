import { useMutation } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { api } from "../../../services/api";
import type { BoundaryInference, TeachNextResponse, TeachingPreviewResponse } from "../../../types";

type Alternative = "supporting" | "counterexample";
type Input = {
  inference: BoundaryInference | null;
  proposalId: string | null;
  signature: string;
  includedIds: string[];
  excludedIds: string[];
  deferredIds: string[];
  disabled: boolean;
  onCaseSelect: (caseId: string) => void;
};

/** Request metadata is local; selected case and real teaching/authorization remain page-owned. */
export function useBoundaryTeaching(input: Input) {
  const key = JSON.stringify([input.signature, input.proposalId, input.inference?.result_key, input.disabled]);
  const queryKey = JSON.stringify([key, input.includedIds, input.excludedIds, input.deferredIds]);
  const currentKey = useRef(key);
  currentKey.current = key;
  const currentQueryKey = useRef(queryKey);
  currentQueryKey.current = queryKey;
  const generation = useRef(0);
  const [queryRecord, setQueryRecord] = useState<{ key: string; result: TeachNextResponse } | null>(null);
  const [previewRecord, setPreviewRecord] = useState<{ key: string; result: TeachingPreviewResponse } | null>(null);
  const [highlight, setHighlight] = useState<{ key: string; alternative: Alternative } | null>(null);
  const previewMutation = useMutation({
    mutationFn: async (variables: { key: string; generation: number; proposalId: string; caseId: string; baseKey: string; graphKey: string }) => {
      const result = await api.previewBoundaryTeaching({ proposal_id: variables.proposalId, case_id: variables.caseId });
      if (result.base_result_key !== variables.baseKey || result.graph_key !== variables.graphKey || result.case_id !== variables.caseId) throw new Error("Preview evidence changed. Refresh the boundary proposal.");
      return { variables, result };
    },
    onSuccess: ({ variables, result }) => {
      if (variables.key === currentKey.current && variables.generation === generation.current) setPreviewRecord({ key: variables.key, result });
    },
  });
  const queryMutation = useMutation({
    mutationFn: async (variables: { key: string; queryKey: string; generation: number; proposalId: string; baseKey: string; graphKey: string; includedIds: string[]; excludedIds: string[]; deferredIds: string[] }) => {
      const result = await api.teachNext({ proposal_id: variables.proposalId, explicitly_included_ids: variables.includedIds, explicitly_excluded_ids: variables.excludedIds, deferred_ids: variables.deferredIds });
      if (result.base_result_key !== variables.baseKey || result.graph_key !== variables.graphKey) throw new Error("Teaching evidence changed. Refresh the boundary proposal.");
      return { variables, result };
    },
    onSuccess: ({ variables, result }) => {
      if (variables.key !== currentKey.current || variables.queryKey !== currentQueryKey.current || variables.generation !== generation.current) return;
      setQueryRecord({ key: variables.key, result });
      setPreviewRecord(null);
      setHighlight(null);
      if (result.recommendation) {
        input.onCaseSelect(result.recommendation.case_id);
        previewMutation.mutate({ ...variables, caseId: result.recommendation.case_id });
      }
    },
  });
  const query = queryRecord?.key === key ? queryRecord.result : null;
  const preview = previewRecord?.key === key && previewRecord.result.case_id === query?.recommendation?.case_id ? previewRecord.result : null;
  const alternative = highlight?.key === key ? highlight.alternative : null;
  const pending = queryMutation.isPending && queryMutation.variables?.queryKey === queryKey;
  const previewPending = previewMutation.isPending && previewMutation.variables?.key === key;
  return {
    query, preview, alternative, pending, previewPending,
    error: queryMutation.variables?.queryKey === queryKey ? queryMutation.error : null,
    previewError: previewMutation.variables?.key === key ? previewMutation.error : null,
    canRequest: Boolean(!input.disabled && input.inference && input.proposalId && !pending && !previewPending),
    request: () => {
      if (input.disabled || !input.inference || !input.proposalId) return;
      setQueryRecord(null); setPreviewRecord(null); setHighlight(null);
      queryMutation.mutate({ key, queryKey, generation: ++generation.current, proposalId: input.proposalId, baseKey: input.inference.result_key, graphKey: input.inference.graph_key, includedIds: input.includedIds, excludedIds: input.excludedIds, deferredIds: input.deferredIds });
    },
    showAlternative: (value: Alternative | null) => setHighlight(value ? { key, alternative: value } : null),
    closePreview: () => {
      if (!preview) return;
      generation.current += 1;
      setQueryRecord(null); setPreviewRecord(null); setHighlight(null);
      queryMutation.reset(); previewMutation.reset();
    },
    canTeach: (caseId: string) => query?.recommendation?.case_id !== caseId || Boolean(preview),
    retryPreview: () => {
      if (!query?.recommendation || !input.proposalId || !input.inference) return;
      previewMutation.mutate({ key, generation: generation.current, proposalId: input.proposalId, caseId: query.recommendation.case_id, baseKey: input.inference.result_key, graphKey: input.inference.graph_key });
    },
  };
}

export type BoundaryTeachingController = ReturnType<typeof useBoundaryTeaching>;
