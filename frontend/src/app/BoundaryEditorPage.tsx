import { Alert, Box, CircularProgress, Stack, Typography } from "@mui/material";
import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api, ApiError } from "../services/api";
import { referencePlanApi } from "../services/referencePlanApi";
import { GovernanceScope } from "../governance/GovernanceContext";
import {
  datasetHref,
  governedHref,
  isTableDatasetKey,
  topOpportunity,
} from "./startRoutes";
import { referencePlanCaseOf } from "../governance/context";
import type {
  BoundaryHypothesis,
  BoundaryMembershipDecision,
  BoundaryProposalSuggestion,
  BoundaryTeachingLabel,
  Entity,
  ProvisionalPattern,
  RealDatasetKey,
  RepairBoundary,
  RepairOpportunity,
  RuntimeCandidate,
  RuntimeEntity,
} from "../types";
import { canvasBackground, cx } from "../styles/boundaryUi";
import {
  boundaryCounts,
  caseBoundaryState,
  changeMembership,
  emptyWorkingBoundary,
  setTeachingLabel,
  workingBoundaryEquals,
  workingBoundaryFromBoundary,
  type WorkingBoundary,
} from "../state/boundaryState";
import { hoverStore } from "../state/hoverStore";
import { recordBoundaryInteraction } from "../services/interactionLogger";
import { BoundaryHistoryDrawer } from "../components/BoundaryHistoryDrawer";
import type { CorrectionSelectionSource } from "../views/evidence-workbench/EntityCandidatesView";
import { OpportunityOverview } from "../views/opportunity-overview/OpportunityOverview";
import { SourceContextExplorer } from "../views/source-context/SourceContextExplorer";
import { relatedTableCases as relatedTableCasesFor } from "../views/source-context/relatedRecords";
import { EvidenceWorkbench } from "../views/evidence-workbench/EvidenceWorkbench";
import { PetalGraphView } from "../views/petal-graph/PetalGraphView";
import type { ProposalDelta } from "../views/petal-graph/ProposalDeltaBar";
import { useBoundaryTeaching } from "../views/petal-graph/hooks/useBoundaryTeaching";
import {
  clueCondition,
  evaluateBoundaryClue,
  isClueCondition,
} from "../views/petal-graph/logic/boundaryClue";
import { ConsequencePreviewPanel } from "../views/consequence-preview/ConsequencePreviewPanel";
import { ConsequenceDock } from "../views/consequence-preview/ConsequenceDock";
import { DatasetStrip } from "../views/opportunity-overview/DatasetStrip";
import type { ImpactOutcome } from "../views/consequence-preview/impactSegments";
import { useConsequencePreview } from "../views/consequence-preview/useConsequencePreview";
import { AppBar } from "./AppBar";
import {
  correctionLabel,
  correctionWorking,
  currentEntityOf,
  proposedAction,
  sameCorrectionTarget,
} from "./correction";
import {
  proposalDelta as proposalDeltaOf,
  proposalMatchesWorking as proposalMatches,
} from "./proposalState";

// Temporary: a page load starts from a clean draft instead of reopening the region's last
// saved boundary. Set back to true to restore the previous resume-where-you-left-off behavior.
// An explicit ?boundary=<id> link still opens that boundary either way.
const RESTORE_LATEST_BOUNDARY_ON_LOAD = false;

export function BoundaryEditorPage() {
  const queryClient = useQueryClient();
  const params = useMemo(() => new URLSearchParams(window.location.search), []);
  // ?plan=<case> opens a reference-planner case as a review region, outside
  // the dataset queue, like an explicit fixture region (backend reference_planner/region_bridge.py).
  const planCaseId = params.get("plan") ?? "";
  // Dataset-first: ?dataset=<id> names a table dataset or a text dataset; ?plan=<opportunity> one of
  // the text dataset's repair opportunities. A text dataset without an opportunity opens its top one.
  const datasetParam = params.get("dataset");
  const pendingTextDataset = Boolean(
    datasetParam && !isTableDatasetKey(datasetParam) && !planCaseId,
  );
  const initialRegion =
    params.get("region") ?? (planCaseId ? `reference-plan-${planCaseId}` : "");
  const explicitFixture =
    initialRegion.startsWith("synthetic-") ||
    initialRegion === "fixture-region" ||
    Boolean(planCaseId) ||
    pendingTextDataset;
  const [datasetKey, setDatasetKey] = useState<RealDatasetKey>(
    isTableDatasetKey(datasetParam) ? datasetParam : "mammotab25",
  );
  const [regionId, setRegionId] = useState(initialRegion);
  // The workspace temporarily unmounts while loading a region; keep queue exploration intact.
  const [openedOpportunities, setOpenedOpportunities] = useState<
    RepairOpportunity[]
  >([]);
  const queueSelectionRef = useRef(0);
  const [openTaskError, setOpenTaskError] = useState("");
  const [boundaryId, setBoundaryId] = useState(params.get("boundary") ?? "");
  const [forceNewDraft, setForceNewDraft] = useState(false);
  const [working, setWorking] = useState<WorkingBoundary>(() =>
    emptyWorkingBoundary([]),
  );
  const [baseline, setBaseline] = useState<WorkingBoundary>(() =>
    emptyWorkingBoundary([]),
  );
  // View 5 opens on the selected case's current entity (the state Keep in View 4 creates), so the
  // repair boundary is visible before any choice. Until the reviewer acts it is only a preview: it
  // is not recorded as a choice, not undoable, not unsaved, and authorizes nothing. Choosing that
  // same decision explicitly in View 4 adopts it, and from then on it is the reviewer's own.
  const [openingPreview, setOpeningPreview] = useState<WorkingBoundary | null>(
    null,
  );
  const [previewAdopted, setPreviewAdopted] = useState(false);
  const [undoStack, setUndoStack] = useState<WorkingBoundary[]>([]);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(null);
  const [evidenceFocus, setEvidenceFocus] = useState<{
    caseId: string;
    columns: number[];
    candidateIds?: string[];
  } | null>(null);
  const [focusedPatternId, setFocusedPatternId] = useState<string | null>(null);
  const [boundaryFilter, setBoundaryFilter] = useState<{
    key: string;
    label: string;
    ids: Set<string>;
  } | null>(null);
  const [proposal, setProposal] = useState<Awaited<
    ReturnType<typeof api.proposeRepairBoundary>
  > | null>(null);
  const lastProposalRef = useRef<typeof proposal>(null);
  const [proposalDelta, setProposalDelta] = useState<ProposalDelta | null>(
    null,
  );
  // View 3's boundary hypotheses by case, and the clues the reviewer has dismissed.
  const [hypotheses, setHypotheses] = useState<
    Record<string, BoundaryHypothesis | null>
  >({});
  const [dismissedClues, setDismissedClues] = useState<Set<string>>(new Set());
  const proposalGenerationRef = useRef(0);
  const workspaceGenerationRef = useRef(0);
  const workingRef = useRef(working);
  workingRef.current = working;
  const [dismissedProposalIds, setDismissedProposalIds] = useState<Set<string>>(
    new Set(),
  );
  const [historyOpen, setHistoryOpen] = useState(false);
  const [consequencesExpanded, setConsequencesExpanded] = useState(false);
  // The drawer mounts on first use and then stays mounted, so closing can animate.
  const [drawerMounted, setDrawerMounted] = useState(false);
  const [impactOutcome, setImpactOutcome] = useState<ImpactOutcome>("change");
  // Source cells hovered in View 1, lit in the radial field.
  const [historicalVersion, setHistoricalVersion] = useState<number | null>(
    null,
  );
  const [hydratedKey, setHydratedKey] = useState("");
  const [notice, setNotice] = useState("");
  const [saveError, setSaveError] = useState("");
  const [staleConflict, setStaleConflict] = useState(false);
  const openedRegionRef = useRef("");
  const consequenceSessionStartedAt = useRef(new Date().toISOString());

  // Text datasets with reference governance, and their repair opportunities (for the Dataset menu).
  const planCases = useQuery({
    queryKey: ["reference-plan", "cases"],
    queryFn: () => referencePlanApi.cases(),
    staleTime: Infinity,
  });
  const textDatasets = useQuery({
    queryKey: ["reference-plan", "datasets"],
    queryFn: () => referencePlanApi.datasets(),
    staleTime: Infinity,
  });
  const activeTextDataset = planCaseId
    ? (planCases.data?.find((item) => item.id === planCaseId)?.dataset_id ??
      null)
    : pendingTextDataset
      ? datasetParam
      : null;
  useEffect(() => {
    // ?dataset=<text dataset> alone: open its top-priority opportunity; unknown ids say so below.
    if (!pendingTextDataset || !planCases.data) return;
    const top = topOpportunity(planCases.data, datasetParam!);
    if (top) window.location.replace(governedHref(datasetParam!, top.id));
  }, [pendingTextDataset, planCases.data, datasetParam]);
  useEffect(() => {
    // Old ?plan=<opportunity> links gain their dataset, so every link names the dataset it belongs to.
    if (!planCaseId || datasetParam || !activeTextDataset) return;
    const url = new URL(window.location.href);
    url.searchParams.set("dataset", activeTextDataset);
    url.searchParams.set("plan", planCaseId);
    window.history.replaceState(window.history.state, "", url);
  }, [planCaseId, datasetParam, activeTextDataset]);
  // Unsaved governed draft (reported by the governance provider), for the dataset-switch guard.
  const governedDraftRef = useRef(false);
  const datasets = useQuery({
    queryKey: ["real-boundary-datasets"],
    queryFn: api.realBoundaryDatasets,
    // Also in planner mode, where the Dataset menu lets the reviewer leave for a table dataset.
    enabled: !explicitFixture || Boolean(planCaseId),
    retry: false,
  });
  const opportunities = useQuery({
    queryKey: ["real-boundary-opportunities", datasetKey],
    queryFn: () => api.realBoundaryOpportunities(datasetKey),
    enabled: !explicitFixture,
    retry: false,
  });
  // The dataset's semantic map for View 1's compact overview (cached; the overview simply hides without it).
  const semanticMap = useQuery({
    queryKey: ["real-boundary-global-map", datasetKey],
    queryFn: () => api.globalSemanticMap(datasetKey),
    enabled: !explicitFixture,
    staleTime: Infinity,
    retry: false,
  });
  const exploration = useQuery({
    queryKey: ["real-boundary-exploration", datasetKey],
    queryFn: () => api.reviewExploration(datasetKey),
    enabled: !explicitFixture,
    retry: false,
  });
  const availableOpportunities = useMemo(() => {
    const byId = new Map(
      (opportunities.data ?? []).map((task) => [
        task.source_risk_region_id,
        task,
      ]),
    );
    for (const task of openedOpportunities)
      byId.set(task.source_risk_region_id, task);
    return [...byId.values()];
  }, [opportunities.data, openedOpportunities]);
  // A bookmarked explored task must restore its full context, without joining Recommended.
  const unknownRegion =
    !explicitFixture &&
    Boolean(regionId) &&
    Boolean(opportunities.data) &&
    !availableOpportunities.some(
      (task) => task.source_risk_region_id === regionId,
    );
  const restoredTask = useQuery({
    queryKey: ["real-boundary-restored-task", datasetKey, regionId],
    queryFn: () => api.openExploreTask(datasetKey, regionId),
    enabled: unknownRegion,
    retry: false,
  });
  useEffect(() => {
    const task = restoredTask.data;
    if (task && task.source_risk_region_id === regionId) {
      setOpenedOpportunities((tasks) =>
        tasks.some((item) => item.source_risk_region_id === regionId)
          ? tasks
          : [...tasks, task],
      );
      void queryClient.invalidateQueries({
        queryKey: ["real-boundary-global-map", datasetKey],
      });
    }
  }, [restoredTask.data, regionId, datasetKey, queryClient]);
  const selectedOpportunity =
    availableOpportunities.find(
      (item) => item.source_risk_region_id === regionId,
    ) ?? (unknownRegion ? restoredTask.data : undefined);
  const repairReady =
    explicitFixture || selectedOpportunity?.readiness === "repair_ready";

  useEffect(() => {
    if (explicitFixture || !opportunities.data?.length) return;
    if (
      !availableOpportunities.some(
        (item) => item.source_risk_region_id === regionId,
      )
    ) {
      if (unknownRegion && !restoredTask.isError) return;
      const next = (
        opportunities.data.find((item) => item.readiness === "repair_ready") ??
        opportunities.data[0]
      ).source_risk_region_id;
      setRegionId(next);
      const url = new URL(window.location.href);
      url.searchParams.set("dataset", datasetKey);
      url.searchParams.set("region", next);
      url.searchParams.delete("boundary");
      window.history.replaceState({}, "", url);
    }
  }, [
    datasetKey,
    explicitFixture,
    regionId,
    opportunities.data,
    availableOpportunities,
    unknownRegion,
    restoredTask.isError,
  ]);

  const planRegion = useQuery({
    queryKey: ["reference-plan-region", planCaseId],
    queryFn: () => referencePlanApi.openRegion(planCaseId),
    enabled: Boolean(planCaseId),
    staleTime: Infinity,
    retry: false,
  });
  const region = useQuery({
    queryKey: ["risk-region", regionId],
    queryFn: () => api.riskRegion(regionId),
    // Switching mentions keeps the current interface on screen until the next one arrives.
    placeholderData: keepPreviousData,
    enabled:
      Boolean(regionId) &&
      (!planCaseId || planRegion.isSuccess) &&
      (explicitFixture ||
        (Boolean(opportunities.data) &&
          (!unknownRegion || Boolean(restoredTask.data)))),
    retry: false,
  });
  // True while the shown region is the previous mention's, kept on screen during a switch. Nothing
  // derives state from it or acts on it until the selected mention's own data arrives.
  const regionStale = region.isPlaceholderData;
  const pendingSwitchRef = useRef(false);
  const directBoundary = useQuery({
    queryKey: ["repair-boundary", boundaryId],
    queryFn: () => api.repairBoundary(boundaryId),
    enabled: Boolean(boundaryId) && repairReady,
    retry: false,
  });
  const latestBoundary = useQuery({
    queryKey: ["region-repair-boundary", regionId],
    queryFn: () => api.repairBoundaryForRegion(regionId),
    enabled:
      RESTORE_LATEST_BOUNDARY_ON_LOAD &&
      Boolean(regionId) &&
      !boundaryId &&
      !explicitFixture &&
      !forceNewDraft &&
      repairReady,
    retry: false,
  });
  const activeBoundary = directBoundary.data ?? latestBoundary.data ?? null;
  const activeBoundaryId = activeBoundary?.id ?? boundaryId;
  const versions = useQuery({
    queryKey: ["repair-boundary-versions", activeBoundaryId],
    queryFn: () => api.repairBoundaryVersions(activeBoundaryId),
    enabled: Boolean(activeBoundaryId),
    retry: false,
  });
  const provenance = useQuery({
    queryKey: ["repair-boundary-provenance", activeBoundaryId],
    queryFn: () => api.repairBoundaryProvenance(activeBoundaryId),
    enabled: Boolean(activeBoundaryId),
    retry: false,
  });
  const showingOpeningPreview = Boolean(
    openingPreview &&
    !previewAdopted &&
    workingBoundaryEquals(working, openingPreview),
  );
  const dirty =
    !workingBoundaryEquals(working, baseline) && !showingOpeningPreview;
  const interactionContext = {
    regionId,
    boundaryId: activeBoundaryId || undefined,
    boundaryVersion: activeBoundary?.boundary_version,
  };

  const resetTransientState = () => {
    workspaceGenerationRef.current += 1;
    setStaleConflict(false);
    setSelectedIds(new Set());
    setSelectedCaseId(null);
    setFocusedPatternId(null);
    setBoundaryFilter(null);
    setProposal(null);
    lastProposalRef.current = null;
    setProposalDelta(null);
    setDismissedProposalIds(new Set());
    setHistoricalVersion(null);
    setUndoStack([]);
    setNotice("");
    setSaveError("");
    setHydratedKey("");
    setOpeningPreview(null);
    setPreviewAdopted(false);
  };

  const hydrate = (next: RepairBoundary | null, force = false) => {
    if (!region.data || (!force && dirty)) return;
    const parsed = next
      ? workingBoundaryFromBoundary(region.data.case_ids, next)
      : {
          working: emptyWorkingBoundary(
            region.data.case_ids,
            explicitFixture
              ? proposedAction(region.data.metadata, selectedOpportunity)
              : "",
          ),
          contradictions: [],
        };
    setWorking(parsed.working);
    setBaseline(parsed.working);
    resetTransientState();
    setHydratedKey(
      next ? `${next.id}:${next.boundary_version}` : `new:${region.data.id}`,
    );
    setSaveError(
      parsed.contradictions.length
        ? `Contradictory assignments: ${parsed.contradictions.join(", ")}`
        : "",
    );
  };

  // Deferred reset after a mention switch: runs once the new mention's own data has arrived, before
  // the hydration and auto-selection effects below read it.
  useEffect(() => {
    if (!pendingSwitchRef.current || !region.data || regionStale) return;
    pendingSwitchRef.current = false;
    resetTransientState();
    setWorking(emptyWorkingBoundary([]));
    setBaseline(emptyWorkingBoundary([]));
  }, [region.data, regionStale]);

  useEffect(() => {
    if (!region.data || regionStale || pendingSwitchRef.current || !repairReady)
      return;
    const key = activeBoundary
      ? `${activeBoundary.id}:${activeBoundary.boundary_version}`
      : `new:${region.data.id}`;
    if (!hydratedKey || (key !== hydratedKey && !dirty))
      hydrate(activeBoundary);
    // Local unsaved edits intentionally survive cache refreshes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    region.data,
    regionStale,
    activeBoundary,
    hydratedKey,
    dirty,
    repairReady,
  ]);

  useEffect(() => {
    if (
      !region.data ||
      regionStale ||
      openedRegionRef.current === region.data.id
    )
      return;
    openedRegionRef.current = region.data.id;
    recordBoundaryInteraction(interactionContext, "suspicious_region_opened", {
      new_state: { candidate_count: region.data.case_ids.length },
      metadata: {
        dataset_id: region.data.dataset_id,
        opportunity_id: selectedOpportunity?.id,
        repair_ready: repairReady,
      },
    });
    if (selectedOpportunity)
      recordBoundaryInteraction(
        interactionContext,
        "repair_opportunity_opened",
        {
          new_state: {
            opportunity_id: selectedOpportunity.id,
            readiness: selectedOpportunity.readiness,
            repair_action: selectedOpportunity.proposed_repair_action,
          },
          metadata: { dataset_id: region.data.dataset_id },
        },
      );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [region.data, regionStale]);

  useEffect(() => {
    if (
      !region.data ||
      regionStale ||
      selectedCaseId ||
      (repairReady && !hydratedKey)
    )
      return;
    const primaryCaseId =
      typeof region.data.metadata.primary_case_id === "string" &&
      region.data.case_ids.includes(region.data.metadata.primary_case_id)
        ? region.data.metadata.primary_case_id
        : null;
    const first =
      primaryCaseId ??
      region.data.patterns?.[0]?.representative_case_ids?.[0] ??
      region.data.case_ids[0];
    if (first) {
      setSelectedCaseId(first);
      setSelectedIds(new Set([first]));
    }
  }, [hydratedKey, region.data, regionStale, repairReady, selectedCaseId]);

  useEffect(() => {
    if (
      !region.data ||
      regionStale ||
      !repairReady ||
      !hydratedKey ||
      historicalVersion ||
      working.proposed_correction ||
      !selectedCaseId
    )
      return;
    const item = region.data.cases.find(
      (candidate) => candidate.annotation_id === selectedCaseId,
    );
    const current =
      item && region.data.case_ids.includes(item.annotation_id)
        ? currentEntityOf(item)
        : null;
    if (!item || !current) return;
    const preview = correctionWorking(
      region.data.case_ids,
      item,
      "keep",
      current,
      "current",
    ).working;
    setWorking(preview);
    setOpeningPreview(preview);
    setPreviewAdopted(false);
  }, [
    regionStale,
    region.data,
    repairReady,
    hydratedKey,
    historicalVersion,
    working.proposed_correction,
    selectedCaseId,
  ]);

  const commit = (next: WorkingBoundary) => {
    if (workingBoundaryEquals(next, working)) return false;
    setUndoStack((items) => [...items, working]);
    setWorking(next);
    setBoundaryFilter(null);
    setNotice("");
    setSaveError("");
    return true;
  };

  const changeCases = (
    ids: string[],
    membership: BoundaryMembershipDecision,
    source = "manual",
  ) => {
    if (
      !ids.length ||
      historicalVersion ||
      !working.proposed_correction ||
      !repairReady
    )
      return;
    if (ids.some((id) => !region.data?.case_ids.includes(id))) return;
    const previous = Object.fromEntries(
      ids.map((id) => [id, caseBoundaryState(working, id)]),
    );
    const next = changeMembership(working, ids, membership);
    if (!commit(next)) return;
    const after = Object.fromEntries(
      ids.map((id) => [id, caseBoundaryState(next, id)]),
    );
    recordBoundaryInteraction(
      interactionContext,
      ids.length > 1 ? "bulk_membership_changed" : "case_membership_changed",
      {
        case_id: ids.length === 1 ? ids[0] : null,
        previous_state:
          ids.length === 1 ? previous[ids[0]] : { cases: previous },
        new_state: ids.length === 1 ? after[ids[0]] : { cases: after },
        metadata: {
          case_ids: ids,
          source,
          dataset_id: region.data?.dataset_id,
        },
      },
    );
  };

  const teachCase = (caseId: string, label: BoundaryTeachingLabel) => {
    if (historicalVersion || !working.proposed_correction || !repairReady)
      return;
    if (!region.data?.case_ids.includes(caseId)) return;
    if (label && !boundaryTeaching.canTeach(caseId)) return;
    const previous = caseBoundaryState(working, caseId);
    const next = setTeachingLabel(working, caseId, label);
    if (!commit(next)) return;
    const event =
      label === "positive_example"
        ? "positive_example_marked"
        : label === "counterexample"
          ? "counterexample_marked"
          : previous.teachingLabel === "positive_example"
            ? "positive_example_unmarked"
            : "counterexample_unmarked";
    recordBoundaryInteraction(interactionContext, event, {
      case_id: caseId,
      previous_state: previous,
      new_state: caseBoundaryState(next, caseId),
      metadata: { dataset_id: region.data?.dataset_id },
    });
  };

  const save = useMutation({
    onMutate: () => ({ generation: workspaceGenerationRef.current }),
    mutationFn: async () => {
      if (!region.data) throw new Error("Suspicious region is not loaded");
      if (!working.proposed_correction)
        throw new Error("Choose a concrete entity decision first.");
      if (!working.natural_language_intent.trim())
        throw new Error(
          "The concrete correction is missing its action description.",
        );
      const common = {
        ...working,
        inference_proposal_id:
          proposalMatchesWorking &&
          proposal?.inference &&
          (!forceNewDraft || !proposal.boundary_id)
            ? proposal.id
            : null,
        natural_language_intent: working.natural_language_intent.trim(),
        actor: "boundary-editor-user",
        reason: "Saved from the real-data boundary teaching workspace",
      };
      const generation = workspaceGenerationRef.current;
      const submitted = working;
      const saved = await (activeBoundaryId && !forceNewDraft
        ? api.reviseRepairBoundary(activeBoundaryId, {
            expected_version: activeBoundary?.boundary_version ?? 0,
            ...common,
          })
        : api.createRepairBoundary({
            source_risk_region_id: region.data.id,
            ...common,
          }));
      return { saved, generation, submitted };
    },
    onSuccess: async ({ saved, generation, submitted }) => {
      queryClient.setQueryData(["repair-boundary", saved.id], saved);
      if (generation !== workspaceGenerationRef.current) return;
      const editedWhileSaving = !workingBoundaryEquals(
        workingRef.current,
        submitted,
      );
      setBoundaryId(saved.id);
      setForceNewDraft(false);
      const next = workingBoundaryFromBoundary(
        region.data!.case_ids,
        saved,
      ).working;
      if (!editedWhileSaving) {
        setWorking(next);
        setUndoStack([]);
      }
      setBaseline(next);
      setHydratedKey(`${saved.id}:${saved.boundary_version}`);
      setNotice(
        `Scope saved as boundary version ${saved.boundary_version}. ${editedWhileSaving ? "Newer edits remain unsaved. " : ""}No repair was executed.`,
      );
      setSaveError("");
      setStaleConflict(false);
      recordBoundaryInteraction(
        {
          regionId,
          boundaryId: saved.id,
          boundaryVersion: saved.boundary_version,
        },
        "boundary_version_saved",
        {
          new_state: {
            boundary_version: saved.boundary_version,
            repair_executed: false,
          },
          metadata: { dataset_id: region.data?.dataset_id },
        },
      );
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: ["repair-boundary-versions", saved.id],
        }),
        queryClient.invalidateQueries({
          queryKey: ["repair-boundary-provenance", saved.id],
        }),
      ]);
    },
    onError: (error, _variables, context) => {
      if (context?.generation !== workspaceGenerationRef.current) return;
      const stale =
        error instanceof ApiError &&
        error.status === 409 &&
        /stale/i.test(error.message);
      setStaleConflict(stale);
      setSaveError(
        stale
          ? "The boundary changed elsewhere. Your draft is preserved; reload before saving."
          : error instanceof Error
            ? error.message
            : "Could not save boundary.",
      );
    },
  });

  const proposalMutation = useMutation({
    mutationFn: async () => {
      const generation = ++proposalGenerationRef.current;
      const positiveIds = working.positive_example_ids;
      const negativeIds = working.counterexample_ids;
      // Requests for the untouched opening preview are marked, so logs never read them as a choice.
      const openingPreviewRequest = showingOpeningPreview;
      recordBoundaryInteraction(
        interactionContext,
        proposal ? "proposal_regenerated" : "boundary_proposal_requested",
        {
          new_state: { action: working.natural_language_intent },
          metadata: {
            dataset_id: region.data?.dataset_id,
            ...(openingPreviewRequest ? { opening_preview: true } : {}),
          },
        },
      );
      const result = await api.proposeRepairBoundary({
        region_id: regionId,
        seed_annotation_id: working.proposed_correction!.target_case_id,
        boundary_id: forceNewDraft ? null : activeBoundaryId || null,
        boundary_version: forceNewDraft
          ? null
          : (activeBoundary?.boundary_version ?? null),
        repair_action: working.natural_language_intent.trim(),
        proposed_correction: working.proposed_correction,
        positive_example_ids: positiveIds,
        counterexample_ids: negativeIds,
        contextual_conditions: working.contextual_conditions,
      });
      return { result, generation, openingPreviewRequest };
    },
    onSuccess: ({ result: next, generation, openingPreviewRequest }) => {
      if (generation !== proposalGenerationRef.current) return;
      const previous = lastProposalRef.current;
      setProposalDelta(proposalDeltaOf(previous, next));
      lastProposalRef.current = next;
      setProposal(next);
      setDismissedProposalIds(new Set());
      recordBoundaryInteraction(
        interactionContext,
        "boundary_proposal_generated",
        {
          new_state: {
            proposal_id: next.id,
            working_fingerprint: next.working_state_fingerprint,
          },
          metadata: {
            dataset_id: region.data?.dataset_id,
            action: next.repair_action,
            algorithm_version: next.algorithm_version,
            ...(openingPreviewRequest ? { opening_preview: true } : {}),
          },
        },
      );
    },
  });

  const authorizedIncludeIds = useMemo(
    () => working.explicitly_included_ids,
    [working.explicitly_included_ids],
  );
  const authorizedExcludeIds = useMemo(
    () => working.explicitly_excluded_ids,
    [working.explicitly_excluded_ids],
  );
  const proposalInputKey = JSON.stringify({
    boundaryId: forceNewDraft ? null : activeBoundaryId || null,
    boundaryVersion: forceNewDraft
      ? null
      : (activeBoundary?.boundary_version ?? null),
    correction: working.proposed_correction,
    positives: working.positive_example_ids,
    negatives: working.counterexample_ids,
    conditions: working.contextual_conditions,
    action: working.natural_language_intent.trim(),
  });
  useEffect(() => {
    proposalGenerationRef.current += 1;
    setProposal(null);
    setDismissedProposalIds(new Set());
    if (historicalVersion || !regionId || !working.proposed_correction) return;
    const timer = window.setTimeout(() => proposalMutation.mutate(), 400);
    return () => window.clearTimeout(timer);
    // The serialized key is the deliberate debounce boundary for all teaching inputs.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [proposalInputKey, historicalVersion, regionId]);
  const currentAuthorizedIncludeIds = useMemo(
    () => baseline.explicitly_included_ids,
    [baseline.explicitly_included_ids],
  );
  const currentAuthorizedExcludeIds = useMemo(
    () => baseline.explicitly_excluded_ids,
    [baseline.explicitly_excluded_ids],
  );
  const proposalMatchesWorking = proposalMatches(proposal, working, {
    historicalVersion,
    boundaryId: forceNewDraft ? null : activeBoundaryId || null,
    boundaryVersion: forceNewDraft
      ? null
      : (activeBoundary?.boundary_version ?? null),
  });
  const inference = proposalMatchesWorking
    ? (proposal?.inference ?? null)
    : null;
  const inspectionCaseById = useMemo(
    () =>
      new Map(
        (inference?.inspection_cases ?? []).map((item) => [
          item.annotation_id,
          item,
        ]),
      ),
    [inference],
  );
  const boundaryTeaching = useBoundaryTeaching({
    inference,
    proposalId: proposalMatchesWorking ? (proposal?.id ?? null) : null,
    signature: proposalInputKey,
    includedIds: working.explicitly_included_ids,
    excludedIds: working.explicitly_excluded_ids,
    deferredIds: working.deferred_ids,
    disabled: Boolean(historicalVersion) || !repairReady || staleConflict,
    onCaseSelect: (caseId) => {
      setFocusedPatternId(null);
      selectCase(caseId, false);
    },
  });
  const previewChangedIds = useMemo(
    () =>
      new Set(
        boundaryTeaching.preview?.case_id === selectedCaseId &&
          boundaryTeaching.alternative
          ? boundaryTeaching.preview[boundaryTeaching.alternative]
              .changed_case_ids
          : [],
      ),
    [boundaryTeaching.preview, boundaryTeaching.alternative, selectedCaseId],
  );
  const changedRingIds = useMemo(
    () => new Set([...previewChangedIds, ...(proposalDelta?.changed ?? [])]),
    [previewChangedIds, proposalDelta],
  );
  const sharedSuggestions: BoundaryProposalSuggestion[] =
    inference?.nodes.map((node) => ({
      case_id: node.case_id,
      suggestion: node.suggestion,
      margin: node.support_balance,
      reason: node.reason,
      similarity_components: {},
    })) ?? [];
  const machineProposedIncludeIds = proposalMatchesWorking
    ? sharedSuggestions
        .filter(
          (item) =>
            item.suggestion === "likely_include" &&
            !authorizedIncludeIds.includes(item.case_id),
        )
        .map((item) => item.case_id)
    : [];
  const machineFlaggedConflictIds = proposalMatchesWorking
    ? sharedSuggestions
        .filter(
          (item) =>
            item.suggestion === "likely_exclude" &&
            !authorizedExcludeIds.includes(item.case_id),
        )
        .map((item) => item.case_id)
    : [];
  const consequenceTaught = Boolean(
    working.proposed_correction &&
    (authorizedIncludeIds.length ||
      authorizedExcludeIds.length ||
      working.deferred_ids.length),
  );
  const { consequence, machinePreview } = useConsequencePreview({
    datasetKey,
    regionId,
    working,
    regionCaseIds: region.data?.case_ids,
    currentAuthorizedIncludeIds,
    currentAuthorizedExcludeIds,
    authorizedIncludeIds,
    authorizedExcludeIds,
    machineProposedIncludeIds,
    machineFlaggedConflictIds,
    proposalId: proposal?.id,
    proposalMatchesWorking,
    consequenceTaught,
    historicalVersion,
    sessionStartedAt: consequenceSessionStartedAt.current,
  });

  const undo = () => {
    const previous = undoStack[undoStack.length - 1];
    if (!previous) return;
    setWorking(previous);
    setUndoStack((items) => items.slice(0, -1));
    setBoundaryFilter(null);
    recordBoundaryInteraction(interactionContext, "undo", {
      new_state: region.data
        ? boundaryCounts(region.data.case_ids, previous)
        : {},
    });
  };
  const revert = () => {
    if (!dirty) return;
    setWorking(baseline);
    setUndoStack([]);
    setBoundaryFilter(null);
    recordBoundaryInteraction(interactionContext, "working_boundary_reverted", {
      new_state: region.data
        ? boundaryCounts(region.data.case_ids, baseline)
        : {},
    });
  };
  const reloadStaleBoundary = async () => {
    const result = await directBoundary.refetch();
    if (result.data) hydrate(result.data, true);
  };

  const switchDataset = (next: RealDatasetKey) => {
    if (next === datasetKey) return;
    queueSelectionRef.current += 1;
    setOpenedOpportunities([]);
    setOpenTaskError("");
    if (regionId)
      recordBoundaryInteraction(interactionContext, "dataset_selected", {
        previous_state: { dataset: datasetKey },
        new_state: { dataset: next },
      });
    setDatasetKey(next);
    setRegionId("");
    setBoundaryId("");
    setForceNewDraft(false);
    resetTransientState();
    setWorking(emptyWorkingBoundary([]));
    setBaseline(emptyWorkingBoundary([]));
    const url = new URL(window.location.href);
    url.searchParams.set("dataset", next);
    url.searchParams.delete("region");
    url.searchParams.delete("boundary");
    window.history.replaceState({}, "", url);
  };

  const switchRegion = (next: string) => {
    queueSelectionRef.current += 1;
    setOpenTaskError("");
    if (next === regionId) return;
    if (regionId)
      recordBoundaryInteraction(
        interactionContext,
        "suspicious_region_selected",
        {
          previous_state: { region_id: regionId },
          new_state: { region_id: next },
          metadata: { dataset: datasetKey },
        },
      );
    const nextOpportunity = availableOpportunities.find(
      (item) => item.source_risk_region_id === next,
    );
    if (nextOpportunity)
      recordBoundaryInteraction(
        interactionContext,
        "repair_opportunity_selected",
        {
          previous_state: { opportunity_id: selectedOpportunity?.id },
          new_state: {
            opportunity_id: nextOpportunity.id,
            readiness: nextOpportunity.readiness,
          },
          metadata: { dataset: datasetKey },
        },
      );
    setRegionId(next);
    setBoundaryId("");
    setForceNewDraft(false);
    // The previous mention stays on screen until the next one's data arrives; its selection and
    // boundary are cleared then (see the deferred-reset effect), not now.
    pendingSwitchRef.current = true;
    const url = new URL(window.location.href);
    url.searchParams.set("dataset", datasetKey);
    url.searchParams.set("region", next);
    url.searchParams.delete("boundary");
    window.history.replaceState({}, "", url);
  };

  const openExploreTask = useMutation({
    mutationFn: ({
      dataset,
      id,
    }: {
      dataset: RealDatasetKey;
      id: string;
      token: number;
    }) => api.openExploreTask(dataset, id),
    onSuccess: (task, variables) => {
      if (variables.token !== queueSelectionRef.current) return;
      setOpenedOpportunities((tasks) => [
        ...tasks.filter(
          (item) => item.source_risk_region_id !== task.source_risk_region_id,
        ),
        task,
      ]);
      switchRegion(task.source_risk_region_id);
      void queryClient.invalidateQueries({
        queryKey: ["real-boundary-global-map", variables.dataset],
      });
    },
    onError: (error, variables) => {
      if (variables.token === queueSelectionRef.current)
        setOpenTaskError(`Could not open this task. ${String(error)}`);
    },
  });
  const selectQueueTask = (id: string) => {
    if (
      availableOpportunities.some((task) => task.source_risk_region_id === id)
    ) {
      switchRegion(id);
      return;
    }
    const token = ++queueSelectionRef.current;
    setOpenTaskError("");
    openExploreTask.mutate({ dataset: datasetKey, id, token });
  };

  // The Dataset menu, shared by the workspace and its loading / empty / error states, so a reviewer is never
  // stuck in a dataset with nothing to review.
  // Switching datasets discards unsaved work in this one; ask first. Nothing carries over.
  const mayLeave = () =>
    !(dirty || governedDraftRef.current) ||
    window.confirm(
      "You have unsaved work in this dataset (a draft decision or boundary changes). Switch datasets and discard it?",
    );
  const datasetMenu = {
    showDatasetSelector:
      !explicitFixture || Boolean(planCaseId) || pendingTextDataset,
    datasets: datasets.data ?? [],
    datasetKey,
    onDatasetChange: (next: RealDatasetKey) => {
      if (!mayLeave()) return;
      if (planCaseId || pendingTextDataset)
        window.location.assign(datasetHref(next));
      else switchDataset(next);
    },
    textDatasets: textDatasets.data ?? [],
    activeTextDataset,
    onTextDatasetChange: (id: string) => {
      if (id === activeTextDataset || !mayLeave()) return;
      const top = topOpportunity(planCases.data ?? [], id);
      window.location.assign(top ? governedHref(id, top.id) : datasetHref(id));
    },
  };
  const withMenu = (body: ReactNode) => (
    <Box className="grid h-dvh w-full grid-rows-[48px_minmax(0,1fr)] overflow-hidden">
      <AppBar
        {...datasetMenu}
        reviewMention=""
        taskTitle="No review task open"
        undoDisabled
        onUndo={() => undefined}
        revertDisabled
        onRevert={() => undefined}
        historyDisabled
        onOpenHistory={() => undefined}
      />
      {body}
    </Box>
  );
  if (
    pendingTextDataset &&
    planCases.data &&
    !topOpportunity(planCases.data, datasetParam!)
  )
    return withMenu(
      <Box className="flex min-h-0 items-center justify-center">
        <Alert severity="info">
          No dataset or repair opportunity is available as “{datasetParam}”.
          Choose one from the Dataset menu.
        </Alert>
      </Box>,
    );
  if (
    pendingTextDataset ||
    (!explicitFixture && (datasets.isLoading || opportunities.isLoading)) ||
    (unknownRegion && restoredTask.isPending) ||
    planRegion.isLoading ||
    region.isLoading ||
    (repairReady && boundaryId && directBoundary.isLoading) ||
    (repairReady && !explicitFixture && !boundaryId && latestBoundary.isLoading)
  )
    return withMenu(
      <Stack className="min-h-0" alignItems="center" justifyContent="center">
        <CircularProgress />
        <Typography>Loading entity-linking review patterns…</Typography>
      </Stack>,
    );
  if (
    datasets.error ||
    opportunities.error ||
    planRegion.error ||
    region.error ||
    directBoundary.error ||
    latestBoundary.error
  )
    return withMenu(
      <Box className="flex min-h-0 items-center justify-center bg-slate-100 p-8">
        <Alert severity="error">
          Could not open the workspace.{" "}
          {String(
            datasets.error ??
              opportunities.error ??
              planRegion.error ??
              region.error ??
              directBoundary.error ??
              latestBoundary.error,
          )}
        </Alert>
      </Box>,
    );
  if (!region.data)
    return withMenu(
      <Box className="flex min-h-0 items-center justify-center">
        <Alert severity="info">
          No actionable entity-linking review pattern is available for this
          dataset. Choose another from the Dataset menu.
        </Alert>
      </Box>,
    );

  const patterns: ProvisionalPattern[] = region.data.patterns?.length
    ? region.data.patterns
    : [
        {
          pattern_id: `${region.data.id}-ungrouped`,
          region_id: region.data.id,
          label: "Sparse / unclear context",
          case_ids: region.data.case_ids,
          representative_case_ids: region.data.case_ids.slice(0, 1),
          grouping_evidence: {
            status: "mixed_or_weak",
            why_grouped: ["Sparse contextual evidence"],
          },
          metadata: { fallback: true },
          created_at: region.data.created_at,
          updated_at: region.data.updated_at,
        },
      ];
  const historical = historicalVersion
    ? (versions.data?.find(
        (item) => item.boundary_version === historicalVersion,
      ) ?? null)
    : null;
  const displayWorking = historical
    ? workingBoundaryFromBoundary(region.data.case_ids, historical).working
    : working;
  const selectedCase =
    region.data.cases.find((item) => item.annotation_id === selectedCaseId) ??
    inspectionCaseById.get(selectedCaseId ?? "") ??
    null;
  const selectedState = selectedCase
    ? caseBoundaryState(displayWorking, selectedCase.annotation_id)
    : null;
  const selectedPattern = patterns.find((pattern) =>
    pattern.case_ids.includes(selectedCaseId ?? ""),
  );
  const regionCaseIds = new Set(region.data.case_ids);
  const selectedCaseWritable = Boolean(
    selectedCase && regionCaseIds.has(selectedCase.annotation_id),
  );
  const mapCases =
    selectedCase && !selectedCaseWritable
      ? [...region.data.cases, selectedCase]
      : region.data.cases;
  const relatedRecordIds = new Set(
    selectedPattern?.case_ids ?? selectedCase?.related_case_ids ?? [],
  );
  const relatedTableCases = relatedTableCasesFor(
    selectedCase,
    selectedCaseId,
    region.data.cases,
    relatedRecordIds,
  );
  const focusedPattern = patterns.find(
    (pattern) => pattern.pattern_id === focusedPatternId,
  );
  const focusedPatternTableCount = focusedPattern
    ? new Set(
        region.data.cases
          .filter((item) =>
            focusedPattern.case_ids.includes(item.annotation_id),
          )
          .map((item) => item.table_id),
      ).size
    : 0;
  const selectedCounts = boundaryCounts([...selectedIds], displayWorking);
  const reviewMention = String(
    region.data.metadata.surface_value ??
      region.data.cases[0]?.surface_value ??
      "selected mention",
  );
  const visibleSuggestions = sharedSuggestions.filter(
    (item) => !dismissedProposalIds.has(item.case_id),
  );
  const proposalByCase = new Map(
    visibleSuggestions.map((item) => [item.case_id, item]),
  );
  const correctionSummary = displayWorking.proposed_correction
    ? !historical && showingOpeningPreview
      ? `Current entity (preview): ${correctionLabel(displayWorking.proposed_correction.proposed_entity)}`
      : displayWorking.proposed_correction.decision === "keep"
        ? `Keep: ${correctionLabel(displayWorking.proposed_correction.proposed_entity)}`
        : `${correctionLabel(displayWorking.proposed_correction.current_entity)} → ${correctionLabel(displayWorking.proposed_correction.proposed_entity)}`
    : null;

  const selectCase = (caseId: string, additive: boolean) => {
    const item =
      region.data!.cases.find(
        (candidate) => candidate.annotation_id === caseId,
      ) ?? inspectionCaseById.get(caseId);
    if (!item) return;
    setBoundaryFilter(null);
    setSelectedIds((current) => {
      const next = additive ? new Set(current) : new Set<string>();
      if (additive && next.has(caseId)) next.delete(caseId);
      else next.add(caseId);
      if (next.size > 1)
        recordBoundaryInteraction(
          interactionContext,
          "multi_selection_created",
          { new_state: { case_ids: [...next] } },
        );
      return next;
    });
    setSelectedCaseId(caseId);
    recordBoundaryInteraction(interactionContext, "case_selected", {
      case_id: caseId,
    });
    recordBoundaryInteraction(interactionContext, "case_inspected", {
      case_id: caseId,
      new_state: caseBoundaryState(working, caseId),
      metadata: { dataset_id: region.data.dataset_id, table_id: item.table_id },
    });
    if (
      patterns.some((pattern) =>
        pattern.representative_case_ids.includes(caseId),
      )
    )
      recordBoundaryInteraction(
        interactionContext,
        "representative_inspected",
        { case_id: caseId },
      );
  };

  const acceptSuggestions = (caseIds: string[]) => {
    if (
      historicalVersion ||
      !working.proposed_correction ||
      !repairReady ||
      !proposalMatchesWorking
    )
      return;
    const suggestions = caseIds
      .filter(
        (id) =>
          regionCaseIds.has(id) &&
          caseBoundaryState(working, id).membership === "undecided",
      )
      .map((id) => proposalByCase.get(id))
      .filter((item): item is BoundaryProposalSuggestion =>
        Boolean(item && item.suggestion !== "unresolved"),
      );
    if (!suggestions.length) return;
    let next = working;
    for (const suggestion of suggestions)
      next = changeMembership(
        next,
        [suggestion.case_id],
        suggestion.suggestion === "likely_include" ? "included" : "excluded",
      );
    if (!commit(next)) return;
    recordBoundaryInteraction(
      interactionContext,
      suggestions.length > 1
        ? "proposal_bulk_accepted"
        : "proposal_case_accepted",
      {
        case_id: suggestions.length === 1 ? suggestions[0].case_id : null,
        new_state: {
          accepted: suggestions.map((item) => ({
            case_id: item.case_id,
            membership: item.suggestion,
          })),
        },
        metadata: {
          proposal_id: proposal?.id,
          algorithm_version: proposal?.algorithm_version,
          dataset_id: region.data!.dataset_id,
        },
      },
    );
  };

  const filterBoundaryCases = (
    key: string,
    label: string,
    caseIds: string[],
  ) => {
    if (boundaryFilter?.key === key) {
      setBoundaryFilter(null);
      return;
    }
    if (!caseIds.length) return;
    setBoundaryFilter({ key, label, ids: new Set(caseIds) });
    setSelectedIds(new Set(caseIds));
    setSelectedCaseId(caseIds[0]);
    recordBoundaryInteraction(
      interactionContext,
      "boundary_analytics_filter_selected",
      {
        case_id: caseIds.length === 1 ? caseIds[0] : null,
        new_state: { filter_key: key, label, case_ids: caseIds },
        metadata: { dataset_id: region.data.dataset_id },
      },
    );
  };

  // Releasing a graph brush preserves the inspected source cell.
  const releaseSelection = () => {
    if (!boundaryFilter && selectedIds.size <= 1) return;
    setBoundaryFilter(null);
    setSelectedIds(new Set(selectedCaseId ? [selectedCaseId] : []));
  };

  const establishCorrection = (
    decision: "keep" | "replace" | "nil",
    entity: RuntimeEntity | RuntimeCandidate | Entity,
    source: CorrectionSelectionSource,
  ) => {
    if (!selectedCase || historical || !repairReady || !selectedCaseWritable)
      return;
    const seedId = selectedCase.annotation_id;
    const { correction, working: fresh } = correctionWorking(
      region.data!.case_ids,
      selectedCase,
      decision,
      entity,
      source,
    );
    setSelectedIds(new Set([seedId]));
    setBoundaryFilter(null);
    setSaveError("");
    // Re-choosing the correction already in effect is idempotent: teaching (including a seed the
    // reviewer deliberately unmarked), explicit decisions and the proposal all stay as they are.
    if (
      !showingOpeningPreview &&
      sameCorrectionTarget(working.proposed_correction, correction)
    ) {
      recordBoundaryInteraction(
        interactionContext,
        "entity_correction_selected",
        {
          case_id: seedId,
          previous_state: { correction: working.proposed_correction },
          new_state: {
            correction: working.proposed_correction,
            unchanged: true,
          },
          metadata: { dataset_id: region.data!.dataset_id },
        },
      );
      return;
    }
    // The seed's own correction is its first teaching judgment: record it as the initial
    // supporting example through the same teaching state the backend proposal consumes. Nothing
    // is authorized, and no other cell receives a teaching role.
    const next = setTeachingLabel(fresh, seedId, "positive_example");
    if (openingPreview && workingBoundaryEquals(fresh, openingPreview))
      setPreviewAdopted(true);
    const previous = working;
    const cleared =
      previous.proposed_correction && !showingOpeningPreview
        ? new Set(
            [
              ...previous.explicitly_included_ids,
              ...previous.explicitly_excluded_ids,
              ...previous.deferred_ids,
              ...previous.positive_example_ids,
              ...previous.counterexample_ids,
            ].filter(
              (id) => id !== previous.proposed_correction?.target_case_id,
            ),
          ).size
        : 0;
    setUndoStack((items) => [...items, previous]);
    setWorking(next);
    setProposal(null);
    lastProposalRef.current = null;
    setProposalDelta(null);
    setDismissedProposalIds(new Set());
    setNotice(
      cleared
        ? `New correction: ${cleared} ${cleared === 1 ? "decision" : "decisions"} made for the previous correction were reset. Undo restores them.`
        : "",
    );
    recordBoundaryInteraction(
      interactionContext,
      "entity_correction_selected",
      {
        case_id: seedId,
        previous_state: { correction: previous.proposed_correction },
        new_state: {
          correction,
          authorization_reset_to_undecided: true,
          target_included: false,
          seed_supporting_example: true,
        },
        metadata: {
          dataset_id: region.data!.dataset_id,
          cleared_decisions: cleared,
        },
      },
    );
    recordBoundaryInteraction(interactionContext, "positive_example_marked", {
      case_id: seedId,
      previous_state: caseBoundaryState(previous, seedId),
      new_state: caseBoundaryState(next, seedId),
      metadata: {
        dataset_id: region.data!.dataset_id,
        source: "seed_correction",
        automatic: true,
      },
    });
  };

  const filterIds = boundaryFilter ? [...boundaryFilter.ids] : [];
  const filterPosition = selectedCaseId
    ? filterIds.indexOf(selectedCaseId)
    : -1;
  const stepFilter = (delta: number) => {
    if (!filterIds.length) return;
    const next =
      filterIds[
        (Math.max(0, filterPosition) + delta + filterIds.length) %
          filterIds.length
      ];
    setSelectedCaseId(next);
    recordBoundaryInteraction(interactionContext, "case_selected", {
      case_id: next,
      metadata: {
        dataset_id: region.data!.dataset_id,
        filter_key: boundaryFilter?.key,
      },
    });
  };

  const seedId = !showingOpeningPreview
    ? (displayWorking.proposed_correction?.target_case_id ?? null)
    : null;
  const seedCase = seedId
    ? (region.data.cases.find((item) => item.annotation_id === seedId) ?? null)
    : null;
  // The Enquiry Lens' hypothesis for the corrected cell, tested across this population by the cells'
  // own rows. It is a clue to inspect and teach from; only an explicit scope choice constrains anything.
  const hypothesis = seedId ? (hypotheses[seedId] ?? null) : null;
  const clue =
    hypothesis && seedCase
      ? evaluateBoundaryClue(hypothesis, seedCase, region.data.cases)
      : null;
  const clueKey = clue ? `${seedId}:${clue.header}:${clue.value}` : "";
  const scopedByClue = working.contextual_conditions.some((condition) =>
    isClueCondition(condition, clue),
  );
  const teachingIds = [
    ...displayWorking.positive_example_ids,
    ...displayWorking.counterexample_ids,
  ];
  // The backend rejects a scope that leaves out a teaching example, so say so before offering it.
  const clueScopeBlocked =
    !clue || teachingIds.some((id) => !clue.same.includes(id));
  const toggleClueScope = () => {
    if (
      !clue ||
      historicalVersion ||
      !repairReady ||
      !working.proposed_correction
    )
      return;
    const previous = working.contextual_conditions;
    const others = previous.filter((condition) => !isClueCondition(condition));
    const contextual_conditions = scopedByClue
      ? others
      : [...others, clueCondition(clue)];
    if (!commit({ ...working, contextual_conditions })) return;
    recordBoundaryInteraction(interactionContext, "contextual_scope_changed", {
      previous_state: { contextual_conditions: previous },
      new_state: { contextual_conditions },
      metadata: {
        dataset_id: region.data?.dataset_id,
        source: "enquiry_lens_clue",
        header: clue.header,
        value: clue.value,
      },
    });
  };

  const openImpact = (outcome?: ImpactOutcome) => {
    setDrawerMounted(true);
    if (outcome) {
      const same = consequencesExpanded && outcome === impactOutcome;
      setImpactOutcome(outcome);
      setConsequencesExpanded(!same);
    } else setConsequencesExpanded((value) => !value);
  };

  // Reference governance (Views 2 and 3) for a bridged planner region; separate from the boundary.
  const planCase = referencePlanCaseOf(region.data.metadata);
  const selectOccurrence = (occurrenceId: string) => {
    const item = region.data?.cases.find(
      (candidate) => candidate.dataset_metadata.occurrence_id === occurrenceId,
    );
    if (item) selectCase(item.annotation_id, false);
  };

  const impactQuery = consequenceTaught ? consequence : machinePreview;
  const impactProjection =
    displayWorking.proposed_correction && !historical
      ? (impactQuery.data ?? null)
      : null;
  const impactPending =
    impactQuery.isFetching ||
    impactQuery.isPlaceholderData ||
    proposalMutation.isPending;

  // The machine-boundary Repair Impact panel; in a governed region it sits in the consequence dock.
  const machinePanel = (switcher: ReactNode) => (
    <ConsequencePreviewPanel
      switcher={switcher}
      taught={consequenceTaught}
      saveDisabled={
        !dirty ||
        save.isPending ||
        Boolean(historical) ||
        !working.proposed_correction
      }
      saving={save.isPending}
      onSave={() => save.mutate()}
      expanded={consequencesExpanded}
      onToggle={() => openImpact()}
      onClose={() => setConsequencesExpanded(false)}
      drawerMounted={drawerMounted}
      impact={{
        projection: impactProjection,
        hypothetical: !consequenceTaught,
        pending: impactPending,
        resetKey: JSON.stringify([
          regionId,
          displayWorking.proposed_correction?.target_case_id,
          displayWorking.proposed_correction?.decision,
          displayWorking.proposed_correction?.proposed_entity?.uri ??
            displayWorking.proposed_correction?.proposed_entity?.entity_id,
        ]),
        hasCorrection: Boolean(displayWorking.proposed_correction),
        active: impactOutcome,
        expanded: consequencesExpanded,
        onSegment: openImpact,
      }}
      diff={{
        cases: mapCases,
        correction: displayWorking.proposed_correction,
        projection: impactProjection,
        hypothetical: !consequenceTaught,
        selectedCaseId,
        onCaseSelect: (caseId) => selectCase(caseId, false),
        active: impactOutcome,
        onActiveChange: setImpactOutcome,
      }}
    />
  );

  return (
    <Box
      className={cx(
        "grid h-dvh w-full min-w-0 grid-rows-[48px_minmax(0,1fr)] overflow-x-auto overflow-y-hidden text-slate-900",
        canvasBackground,
      )}
    >
      <AppBar
        {...datasetMenu}
        reviewMention={reviewMention}
        taskTitle={selectedOpportunity?.title ?? region.data.name}
        undoDisabled={!undoStack.length || Boolean(historical)}
        onUndo={undo}
        revertDisabled={!dirty || Boolean(historical)}
        onRevert={revert}
        historyDisabled={!activeBoundaryId}
        onOpenHistory={() => setHistoryOpen(true)}
      />

      <main
        data-testid="boundary-editor"
        className={cx(
          // Fractional columns with zero minimums: every view takes its share of the actual
          // window and lays its content out for that width; nothing assumes a large screen.
          "grid min-h-0 min-w-[1180px] grid-cols-[minmax(0,19fr)_minmax(0,33fr)_minmax(0,48fr)] gap-1.5 overflow-hidden p-1.5 text-slate-900",
          "grid-rows-[minmax(0,1fr)]",
          canvasBackground,
        )}
      >
        {/* One governance provider (no DOM) spans Views 1-4, so they share the case, the draft, the grouping and highlights. */}
        <GovernanceScope
          caseId={planCase}
          selectedCase={selectedCase ?? null}
          onSelectOccurrence={selectOccurrence}
          onDraftChange={(has) => {
            governedDraftRef.current = has;
          }}
        >
          <OpportunityOverview
            datasetStrip={(() => {
              const active = datasets.data?.find(
                (item) => item.key === datasetKey,
              );
              return active && !planCase ? (
                <DatasetStrip
                  dataset={{
                    name: active.name,
                    scope: active.scope_label,
                    status: "integrated",
                    working: `AI annotations (${active.prediction_source})`,
                    references: [],
                    ai: [],
                  }}
                />
              ) : null;
            })()}
            recommended={
              explicitFixture && selectedOpportunity
                ? [selectedOpportunity]
                : (opportunities.data ?? [])
            }
            discovered={exploration.data?.tasks ?? []}
            selectedRegionId={regionId}
            selectedTask={selectedOpportunity}
            onSelect={selectQueueTask}
            openingRegionId={
              openExploreTask.isPending
                ? (openExploreTask.variables?.id ?? null)
                : null
            }
            semanticMap={semanticMap.data ?? null}
            selectedCellIds={
              regionStale
                ? []
                : region.data.cases.map((item) => item.annotation_id)
            }
            mapLoading={regionStale || openExploreTask.isPending}
            selectedCaseId={selectedCaseId}
            onCellSelect={(caseId) => selectCase(caseId, false)}
            loading={exploration.isFetching}
            error={
              exploration.error ? String(exploration.error) : openTaskError
            }
          />

          {/* View 2 has one fixed height for every mention (enough for its neighbour rows and eight rows
            from other tables); View 3 takes the rest. Each scrolls internally. */}
          <div
            aria-busy={regionStale || undefined}
            className={cx(
              "grid min-h-0 min-w-0 grid-cols-[minmax(0,1fr)] gap-1.5",
              // A governed text case: View 2 stays at a fixed height regardless of selected tab or content; scroll within its panel.
              planCase
                ? "grid-rows-[minmax(0,48%)_minmax(0,1fr)]"
                : "grid-rows-[min(62%,440px)_minmax(220px,1fr)]",
              regionStale && "pointer-events-none",
            )}
          >
            <SourceContextExplorer
              selectedCaseId={selectedCaseId}
              filter={
                boundaryFilter && filterIds.length > 0
                  ? {
                      label: boundaryFilter.label,
                      count: filterIds.length,
                      position: filterPosition,
                    }
                  : null
              }
              onStepFilter={stepFilter}
              onClearFilter={releaseSelection}
              item={selectedCase}
              highlightedColumns={
                evidenceFocus?.caseId === selectedCaseId
                  ? evidenceFocus.columns
                  : []
              }
              relatedCases={relatedTableCases}
              onRelatedCaseSelect={(caseId) => selectCase(caseId, false)}
            />

            <EvidenceWorkbench
              item={selectedCase}
              correction={
                showingOpeningPreview
                  ? null
                  : displayWorking.proposed_correction
              }
              seedSupporting={Boolean(
                seedId && displayWorking.positive_example_ids.includes(seedId),
              )}
              seedNote={
                seedCase &&
                seedCase.annotation_id !== selectedCase?.annotation_id
                  ? `Seed: ${seedCase.table_id.split(":").pop()} row ${seedCase.row_index}. Choosing here makes this cell the new seed.`
                  : null
              }
              readOnly={
                Boolean(historical) || !repairReady || !selectedCaseWritable
              }
              onCorrection={establishCorrection}
              highlightedCandidateIds={
                evidenceFocus?.caseId === selectedCaseId
                  ? evidenceFocus.candidateIds
                  : []
              }
              linkedCells={
                selectedCase &&
                selectedOpportunity?.case_ids.includes(
                  selectedCase.annotation_id,
                ) &&
                selectedOpportunity.surface_mention.trim().toLowerCase() ===
                  selectedCase.surface_value.trim().toLowerCase()
                  ? selectedOpportunity.review_evidence
                  : undefined
              }
              onSourceFocus={(columns) =>
                selectedCase &&
                setEvidenceFocus({
                  caseId: selectedCase.annotation_id,
                  columns,
                })
              }
              onEvidenceFocus={(columns, candidateIds) =>
                selectedCase &&
                setEvidenceFocus({
                  caseId: selectedCase.annotation_id,
                  columns,
                  candidateIds,
                })
              }
              onHypothesis={(next) =>
                selectedCase &&
                setHypotheses((current) =>
                  JSON.stringify(
                    current[selectedCase.annotation_id] ?? null,
                  ) === JSON.stringify(next)
                    ? current
                    : { ...current, [selectedCase.annotation_id]: next },
                )
              }
            />
          </div>

          <div
            data-testid="repair-column"
            aria-busy={regionStale || undefined}
            className={cx(
              "relative grid min-h-0 min-w-0 grid-cols-[minmax(0,1fr)] gap-1.5",
              planCase
                ? "grid-rows-[minmax(0,1fr)_auto]"
                : "grid-rows-[minmax(0,1fr)_86px]",
              regionStale && "pointer-events-none",
            )}
          >
            <PetalGraphView
              proposalDelta={proposalDelta}
              onFilter={filterBoundaryCases}
              onInspectLinks={() => openImpact("change")}
              clue={
                clue && !dismissedClues.has(clueKey)
                  ? {
                      clue,
                      why: hypothesis?.why ?? "",
                      scoped: scopedByClue,
                      scopeDisabled: Boolean(historical) || !repairReady,
                      scopeBlocked: clueScopeBlocked,
                      onToggleScope: toggleClueScope,
                      onDismiss: () =>
                        setDismissedClues(
                          (current) => new Set([...current, clueKey]),
                        ),
                    }
                  : null
              }
              inspection={{
                embedded: true,
                activeFilterLabel: boundaryFilter?.label ?? null,
                onClearFilter: releaseSelection,
                onClearSelection: releaseSelection,
                onDecide: (ids, membership) =>
                  changeCases(ids, membership, "evidence-field"),
                decisionsDisabled:
                  Boolean(historical) ||
                  !repairReady ||
                  !displayWorking.proposed_correction,
                correction: displayWorking.proposed_correction,
                seedId,
                openingPreview: !historical && showingOpeningPreview,
                inference,
                pending: proposalMutation.isPending,
                error: proposalMutation.error,
                working: displayWorking,
                cases: region.data.cases,
                selectedCaseId,
                selectedIds,
                previewChangedIds: changedRingIds,
                mapLocationAvailable: false,
                onGroupSelect: (key, label, ids) =>
                  filterBoundaryCases(`mosaic-${key}`, label, ids),
                onCaseSelect: (caseId) => {
                  setFocusedPatternId(null);
                  selectCase(caseId, false);
                },
                onHoverCase: hoverStore.set,
              }}
              boundary={{
                boundaryTeaching,
                repairReady,
                notice,
                saveError,
                historical,
                staleConflict,
                onDismissHistorical: () => setHistoricalVersion(null),
                onReloadStale: () => void reloadStaleBoundary(),
                readinessReason: selectedOpportunity?.readiness_reasons[0],
                correctionSummary,
                working,
                displayWorking,
                focusedPattern,
                focusedPatternTableCount,
                selectedIds,
                selectedCounts,
                changeCases,
                selectedCase,
                selectedState,
                teachCase,
                proposalByCase,
                acceptSuggestions,
                onReviewCase: (caseId) => selectCase(caseId, false),
                proposalPending: proposalMutation.isPending,
                proposalError: proposalMutation.error,
                onProposeScope: () => proposalMutation.mutate(),
                proposal: proposalMatchesWorking ? proposal : null,
                inference,
                cases: region.data.cases,
                embedded: true,
              }}
            />

            {planCase ? (
              <ConsequenceDock
                renderMachine={machinePanel}
                correctionKey={
                  showingOpeningPreview || !displayWorking.proposed_correction
                    ? null
                    : JSON.stringify([
                        displayWorking.proposed_correction.target_case_id,
                        displayWorking.proposed_correction.decision,
                        displayWorking.proposed_correction.proposed_entity
                          ?.uri ??
                          displayWorking.proposed_correction.proposed_entity
                            ?.entity_id,
                      ])
                }
              />
            ) : (
              machinePanel(null)
            )}
          </div>
        </GovernanceScope>
      </main>

      <BoundaryHistoryDrawer
        open={historyOpen}
        onClose={() => setHistoryOpen(false)}
        versions={versions.data ?? []}
        provenance={provenance.data ?? []}
        historicalVersion={historicalVersion}
        onSelectVersion={(version) => {
          setHistoricalVersion(version);
          setHistoryOpen(false);
        }}
      />
    </Box>
  );
}
