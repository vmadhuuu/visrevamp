import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { ApiError } from "../services/api";
import { referencePlanApi } from "../services/referencePlanApi";
import type { Convention, ConventionDraft, DecisionDraft, PlanOutcome, ReferenceDecision, RepairPlan } from "../types";
import { labelKey } from "./decisionForm";

/** How long a draft must stay unchanged before it is previewed. */
export const PREVIEW_DEBOUNCE_MS = 250;

export const governanceKey = (caseId: string) => ["reference-plan", caseId] as const;

/** Occurrences whose outcome the draft would change relative to the saved plan. */
export function planDelta(saved: RepairPlan | undefined, preview: RepairPlan | undefined) {
  if (!saved || !preview) return [];
  const before = new Map(saved.outcomes.map((outcome) => [outcome.occurrence_id, outcome]));
  return preview.outcomes.flatMap((after) => {
    const previous = before.get(after.occurrence_id);
    const same = previous && previous.status === after.status && labelKey(previous.proposed) === labelKey(after.proposed);
    return same ? [] : [{ before: previous as PlanOutcome | undefined, after }];
  });
}

/** A write to the convention ledger; each is a new version (undo appends the previous one). */
export type ConventionWrite =
  | { kind: "create"; draft: ConventionDraft }
  | { kind: "revise"; convention: Convention; draft: ConventionDraft }
  | { kind: "authorize" | "retract" | "undo"; convention: Convention };

const conventionCall = (caseId: string, write: ConventionWrite) => {
  if (write.kind === "create") return referencePlanApi.createConvention(caseId, write.draft);
  const { id, version } = write.convention;
  if (write.kind === "revise") return referencePlanApi.reviseConvention(id, { expected_version: version, convention: write.draft, reason: "edited by reviewer" });
  if (write.kind === "authorize") return referencePlanApi.authorizeConvention(id, { expected_version: version, reason: "authorized by reviewer" });
  if (write.kind === "retract") return referencePlanApi.retractConvention(id, { expected_version: version, reason: "retracted by reviewer" });
  return referencePlanApi.revertConvention(id, { expected_version: version, reason: "undo" });
};

const conventionNotice: Record<ConventionWrite["kind"], (saved: Convention) => string> = {
  create: (c) => `Convention saved as a draft (${c.id}). It is recorded text only: nothing is planned or applied.`,
  revise: (c) => `Convention edited (version ${c.version}). Edited text is a draft again and needs authorizing.`,
  authorize: (c) => `Convention authorized (version ${c.version}). It executes only through saved decisions that cite it.`,
  retract: (c) => `Convention retracted (version ${c.version}). Decisions citing it are unchanged; undo restores it.`,
  undo: (c) => `Undid the last change to ${c.id}; it is now version ${c.version}.`,
};

/**
 * Reference-governance state for one planner case: the saved decisions (a versioned ledger), one
 * draft decision, and the plans of both. Previews never write; only `save`, `undo` and `retract`
 * do, each version-checked (a 409 reloads the ledger and says so). Nothing here touches the
 * entity-correction working boundary, and the boundary workflow never writes here.
 */
export function useReferenceGovernance(caseId: string) {
  const queryClient = useQueryClient();
  const key = governanceKey(caseId);
  const caseData = useQuery({ queryKey: [...key, "case"], queryFn: () => referencePlanApi.case(caseId), staleTime: Infinity });
  const decisions = useQuery({ queryKey: [...key, "decisions"], queryFn: () => referencePlanApi.decisions(caseId) });
  // Annotation conventions: recorded intent with its own ledger. The planner never reads them.
  const conventions = useQuery({ queryKey: [...key, "conventions"], queryFn: () => referencePlanApi.conventions(caseId) });
  const saved = useQuery({
    queryKey: [...key, "preview", "saved"],
    queryFn: () => referencePlanApi.preview(caseId, { draft_decisions: [] }),
  });
  const [draft, setDraft] = useState<DecisionDraft | null>(null);
  const [settledDraft, setSettledDraft] = useState<DecisionDraft | null>(null);
  useEffect(() => {
    const timer = window.setTimeout(() => setSettledDraft(draft), PREVIEW_DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [draft]);
  const draftKey = JSON.stringify(settledDraft);
  const preview = useQuery({
    queryKey: [...key, "preview", draftKey],
    queryFn: () => referencePlanApi.preview(caseId, { draft_decisions: settledDraft ? [settledDraft] : [] }),
    enabled: Boolean(settledDraft),
    placeholderData: keepPreviousData,
    retry: false,
  });
  const [notice, setNotice] = useState("");
  // A save, undo or retract also changes the item's review status in View 1's queue and map.
  const refresh = () => Promise.all([queryClient.invalidateQueries({ queryKey: key }), queryClient.invalidateQueries({ queryKey: ["reference-plan", "cases"] })]);
  const onError = (error: unknown) => {
    if (error instanceof ApiError && error.status === 409) {
      setNotice(`Version conflict: ${error.message}. The ledger was reloaded; nothing was overwritten.`);
      void refresh();
    } else setNotice(String(error instanceof Error ? error.message : error));
  };
  const save = useMutation({
    mutationFn: (next: DecisionDraft) => referencePlanApi.createDecision(caseId, next),
    onSuccess: (decision) => {
      setNotice(`Decision saved as version ${decision.version} (${decision.id}). No annotation has changed.`);
      setDraft(null);
      setSettledDraft(null);
      void refresh();
    },
    onError,
  });
  const undo = useMutation({
    mutationFn: (decision: ReferenceDecision) =>
      referencePlanApi.revertDecision(decision.id, { expected_version: decision.version, reason: "undo" }),
    onSuccess: (decision) => { setNotice(`Undid the last change to ${decision.id}; it is now version ${decision.version}.`); void refresh(); },
    onError,
  });
  const retract = useMutation({
    mutationFn: ({ decision, reason }: { decision: ReferenceDecision; reason: string }) =>
      referencePlanApi.retractDecision(decision.id, { expected_version: decision.version, reason }),
    onSuccess: (decision) => { setNotice(`Retracted ${decision.id} (version ${decision.version}); undo restores it.`); void refresh(); },
    onError,
  });
  const conventionWrite = useMutation({
    mutationFn: (write: ConventionWrite) => conventionCall(caseId, write),
    onSuccess: (convention, write) => { setNotice(conventionNotice[write.kind](convention)); void refresh(); },
    onError,
  });
  const previewCurrent = Boolean(draft && settledDraft && JSON.stringify(draft) === draftKey);
  const shownPlan = draft ? preview.data : saved.data;
  const delta = useMemo(() => (draft && preview.data ? planDelta(saved.data, preview.data) : []), [draft, preview.data, saved.data]);
  return {
    caseId,
    caseData: caseData.data,
    decisions: decisions.data ?? [],
    conventions: conventions.data ?? [],
    conventionWrite,
    savedPlan: saved.data,
    /** The plan shown: the draft's preview while there is a draft, otherwise the saved plan. */
    plan: shownPlan,
    /** True while a draft is being previewed (the plan shown is not saved). */
    previewing: Boolean(draft),
    delta,
    draft,
    setDraft,
    previewPending: Boolean(draft) && (!previewCurrent || preview.isFetching),
    previewError: draft && preview.error ? String(preview.error instanceof Error ? preview.error.message : preview.error) : "",
    save,
    undo,
    retract,
    notice,
    clearNotice: () => setNotice(""),
    loading: caseData.isLoading || saved.isLoading,
    error: caseData.error ?? saved.error ?? decisions.error ?? null,
  };
}

export type ReferenceGovernance = ReturnType<typeof useReferenceGovernance>;
