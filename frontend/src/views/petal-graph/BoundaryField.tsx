import { Tooltip, Button, CircularProgress, IconButton, Dialog, DialogContent } from "@mui/material";
import { useEffect, useMemo, useState, useId, useRef } from "react";
import { ChevronRight, CircleCheck, CircleAlert, Info, RefreshCw, RotateCcw, CircleMinus, ThumbsDown, ThumbsUp, X } from "lucide-react";
import { arc, brush, line, pointer, select, zoom, zoomIdentity, type ZoomBehavior, type ZoomTransform } from "d3";
import type { AnnotationCase, BoundaryCorrection, BoundaryInference, BoundaryMembershipDecision, BoundaryTeachingWitness, BoundaryProposal, BoundaryProposalSuggestion, BoundaryTeachingLabel, ProvisionalPattern, RepairBoundary, BoundaryInferenceNode } from "../../types";
import { type WorkingBoundary, caseBoundaryState, type CaseBoundaryState } from "../../state/boundaryState";
import { proposalLabel, witnessContext } from "../../features/repair-boundary/boundarySpectrum";
import { cx, labelText, panelSurface, emphasisText, microLabel } from "../../styles/boundaryUi";
import { contextRows, proposalColor, proposalWord, patternEvidenceLabels, type BoundaryTeachingController, occurrenceHexPolygon, connectionGates, contextLean, fieldMode, harmonyGates, columnOutliers, leanFill, leanInk, leanText, neighbourhoodAgreement, pathDistance, witnessEdges, type ContextRow, INK, humanWord, humanFill, AGREEMENT, DIFFERS, LEAN_LEGEND_W, suggestions, rowValues, fmt, clip, INK_2, MUTED, GRID, AXIS, SURFACE, LEAN_LEGEND_BESIDE, NAME_LINE, BADGE_GAP, type Placed, type Card, type Region, type LabelLayout, computeFieldLayout, layoutGroupLabels, contextRegions, GATE_RING } from "./petalGraph";
import { humanColor, undecidedStroke, ink, selection, direction, divergingLean, evidencePath, hoverFocus, attention } from "../../styles/semanticColors";
import { BoundaryViewHeader } from "../../components/common";
import { useMotion } from "../../hooks/useMotion";
import { useSvgSize } from "../../hooks/useSvgSize";

// ── BoundaryInspectionView.tsx ────────────────────────────────────────────────────────────────
const authorization = {
  included: {
    glyph: "✓",
    label: "Include",
    className: "bg-[#1c5cab] text-white border-[#134682] font-black",
  },
  excluded: {
    glyph: "×",
    label: "Exclude",
    className: "bg-[#14532d] text-white border-[#0b3a1f] font-black",
  },
  deferred: {
    glyph: "Ⅱ",
    label: "Defer",
    className: "bg-slate-500 text-white border-slate-700 font-black",
  },
  undecided: {
    glyph: "·",
    label: "Undecided",
    className: "bg-white text-slate-500 border-slate-300",
  },
};
// One identity per entity, whether it arrives as a Wikidata URI or a bare ID ("Q1" ≡ ".../entity/Q1").
const entityIdentity = (entity?: Record<string, unknown> | null) => {
  const raw = String(entity?.uri ?? entity?.entity_id ?? "").trim();
  const match = raw.match(/wikidata\.org\/entity\/(Q\d+)$/i);
  return (match ? match[1] : raw).toUpperCase();
};

/**
 * Splits the machine's Change proposals by what they would do to the data: cells linked to
 * something other than the target would be relinked; cells already on it would only be verified.
 */
function changeComposition(
  inference: BoundaryInference,
  correction: BoundaryCorrection,
  caseById: Map<string, AnnotationCase>,
) {
  const target = correction.decision === "nil" ? "NIL" : entityIdentity(correction.proposed_entity);
  const relinkIds: string[] = [], verifyIds: string[] = [];
  for (const node of inference.nodes) {
    if (node.suggestion !== "likely_include") continue;
    const current = entityIdentity(caseById.get(node.case_id)?.current_predicted_entity as Record<string, unknown> | null | undefined) || "NIL";
    (current === target ? verifyIds : relinkIds).push(node.case_id);
  }
  return { relink: relinkIds.length, verify: verifyIds.length, relinkIds, verifyIds, targetLabel: correction.decision === "nil" ? "NIL" : entityName(correction.proposed_entity) };
}

const entityName = (entity?: Record<string, unknown> | null) =>
  String(entity?.label || entity?.entity_id || entity?.uri || "NIL / unknown");

type Props = {
  correction: BoundaryCorrection | null;
  /** The cell whose explicit correction defines the repair (its supporting example is marked). */
  seedId?: string | null;
  /** The correction is the untouched opening preview of the case's current entity. */
  openingPreview?: boolean;
  inference: BoundaryInference | null;
  pending: boolean;
  working: WorkingBoundary;
  cases: AnnotationCase[];
  selectedCaseId: string | null;
  selectedIds: Set<string>;
  onCaseSelect: (caseId: string) => void;
  onGroupSelect?: (key: string, label: string, ids: string[]) => void;
  error?: unknown;
  mapLocationAvailable?: boolean;
  previewChangedIds?: Set<string>;
  /** Drop the panel surface and header when this view is merged with the boundary dial into View 5. */
  embedded?: boolean;
  /** Explicit human decisions from the field's selection card (same path as the action bar). */
  onDecide?: (ids: string[], membership: BoundaryMembershipDecision) => void;
  decisionsDisabled?: boolean;
  /** The selection filter set by brushing, a context, a gate or the decision flow. */
  activeFilterLabel?: string | null;
  onClearFilter?: () => void;
  /** A click on empty space in the field releases a group selection (here and in View 6). */
  onClearSelection?: () => void;
  /** Occurrences emphasised from the decision threads (View 6), traced in the field. */
  highlightIds?: Set<string> | null;
  /** Reports the occurrence hovered in the field, so View 6 can focus its thread. */
  onHoverCase?: (id: string | null) => void;
};

export function BoundaryInspectionView({
  correction,
  seedId = null,
  openingPreview = false,
  inference: liveInference,
  pending,
  working,
  cases,
  selectedCaseId,
  selectedIds,
  onCaseSelect,
  error,
  mapLocationAvailable = true,
  previewChangedIds,
  onGroupSelect,
  embedded = false,
  onDecide,
  decisionsDisabled = false,
  activeFilterLabel = null,
  onClearFilter,
  highlightIds = null,
  onHoverCase,
  onClearSelection,
}: Props) {
  // Hold the last result on screen (dimmed, inert) while a new one is computed, so an update
  // animates from what the reviewer was looking at instead of flashing to an empty panel. The
  // hold is dropped as soon as there is no repair to show.
  const [held, setHeld] = useState<BoundaryInference | null>(null);
  useEffect(() => {
    if (!correction) setHeld(null);
    else if (liveInference) setHeld(liveInference);
  }, [correction, liveInference]);
  const inference = liveInference ?? (correction ? held : null);
  const stale = !liveInference && Boolean(inference);
  const caseById = useMemo(
    () =>
      new Map(
        [...(inference?.inspection_cases ?? []), ...cases].map((item) => [
          item.annotation_id,
          item,
        ]),
      ),
    [cases, inference],
  );
  const rows = useMemo(
    () => (inference ? contextRows(inference.nodes, caseById) : []),
    [inference, caseById],
  );
  const composition = useMemo(
    () => (inference && correction ? changeComposition(inference, correction, caseById) : null),
    [inference, correction, caseById],
  );
  const editableIds = useMemo(
    () => new Set(cases.map((item) => item.annotation_id)),
    [cases],
  );
  const selected = inference?.nodes.find(
    (node) => node.case_id === selectedCaseId,
  );
  const selectedCase = selectedCaseId ? caseById.get(selectedCaseId) : null;
  const selectedState = selectedCaseId
    ? caseBoundaryState(working, selectedCaseId)
    : null;
  const outsideRegion = Boolean(
    selected && !cases.some((item) => item.annotation_id === selected.case_id),
  );

  // Jump to the teaching example at the end of a stored witness path; the path's explanation is
  // in the field's hover card and in this link's tooltip.
  function WitnessLink({
    witness,
    supporting,
  }: {
    witness?: BoundaryTeachingWitness | null;
    supporting: boolean;
  }) {
    // A teaching example's own path leads to itself, so it gets no link.
    if (!witness || !inference?.inspection_version || witness.teaching_case_id === selectedCaseId) return null;
    const teachers = supporting
      ? inference.positive_example_ids
      : inference.counterexample_ids;
    const ordinal = teachers.indexOf(witness.teaching_case_id) + 1;
    const role = supporting ? "supporting example" : "counterexample";
    const steps = Math.max(1, witness.path_case_ids.length - 1);
    return (
      <Tooltip arrow placement="top" title={`This cell is ${steps} ${steps === 1 ? "step" : "steps"} from ${role} ${ordinal} along the evidence path (the line in the field). Click to jump to it. ${witnessContext(witness)}`}>
        <button
          type="button"
          aria-label={`Go to ${role} ${ordinal}`}
          className="shrink-0 font-semibold text-slate-600 underline decoration-slate-300 underline-offset-2 hover:text-slate-900"
          onClick={() => onCaseSelect(witness.teaching_case_id)}
        >
          Go to {supporting ? "example" : "counterexample"} ↗
        </button>
      </Tooltip>
    );
  }

  const repair = correction
    ? openingPreview
      ? `Current entity: ${entityName(correction.proposed_entity)} · choose another in View 4 to compare`
      : correction.decision === "keep"
        ? `Keep ${entityName(correction.proposed_entity)}`
        : `${entityName(correction.current_entity)} → ${correction.decision === "nil" ? "NIL" : entityName(correction.proposed_entity)}`
    : null;

  return (
    <section
      data-testid="boundary-inspection-panel"
      data-inference-key={inference?.result_key}
      className={cx(
        embedded
          ? "min-h-0 min-w-0 overflow-hidden grid-rows-[minmax(0,1fr)]"
          : cx(panelSurface, "grid-rows-[auto_minmax(0,1fr)]"),
        "grid",
      )}
    >
      {!embedded && (
        <BoundaryViewHeader
          compact
          index={5}
          title="Repair Boundary"
          hint="Where should this entity correction apply? Compare row context, inspect uncertain occurrences, then approve separately."
        />
      )}
      {!correction ? (
        <div
          className={cx(labelText, "grid place-items-center p-4 text-center")}
        >
          Choose an intended entity in View 4 to inspect its repair boundary.
        </div>
      ) : (
        <div className="grid min-h-0 grid-rows-[auto_minmax(0,1fr)]">
          <div
            className="flex min-h-[26px] min-w-0 items-center gap-2 border-b border-[#dce6f3] bg-[linear-gradient(90deg,#f1f6fe,#fbfdff_55%,#ffffff)] px-2"
            aria-label="Machine proposal legend"
          >
            <p
              data-testid="spectrum-active-repair"
              title={repair ?? ""}
              className="sr-only"
            >
              {repair}
            </p>
            {activeFilterLabel && (
              <span
                data-testid="active-selection-filter"
                className="flex min-w-0 max-w-[200px] shrink items-center gap-1 rounded-full border border-slate-200 bg-white py-0.5 pl-2 pr-1 text-[9px] font-semibold text-slate-600"
              >
                <span className="truncate" title={activeFilterLabel}>
                  {activeFilterLabel}
                </span>
                {onClearFilter && (
                  <button
                    type="button"
                    aria-label="Clear selection filter"
                    onClick={onClearFilter}
                    className="grid h-3.5 w-3.5 shrink-0 place-items-center rounded-full text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                  >
                    ×
                  </button>
                )}
              </span>
            )}
            {inference &&
              // Keep proposals stay in the field (green rings) and View 6; the header counts only
              // what a reviewer acts on: Change and Review.
              (["likely_include", "unresolved"] as const).map(
                (region) => (
                  <button
                    type="button"
                    key={region}
                    data-testid={`proposal-category-${region}`}
                    aria-label={`Inspect ${proposalLabel(region).toLowerCase()} proposals`}
                    disabled={!inference.counts[region]}
                    onClick={() =>
                      onGroupSelect?.(
                        `proposal-${region}`,
                        `Machine proposal · ${proposalLabel(region)}`,
                        inference.nodes
                          .filter((node) => node.suggestion === region)
                          .map((node) => node.case_id),
                      )
                    }
                    className={cx(
                      "flex shrink-0 items-center justify-center gap-1 px-1 py-1 text-[9px] font-semibold text-slate-600 transition-opacity disabled:opacity-50",
                      stale && "opacity-50",
                    )}
                  >
                    <span
                      aria-hidden="true"
                      className="h-2.5 w-2.5 rounded-full border-2 bg-white"
                      style={{ borderColor: proposalColor[region] }}
                    />
                    {region === "likely_include" ? "Change to target" : "Needs review"}{" "}
                    <strong>{inference.counts[region]}</strong>
                  </button>
                ),
              )}
            {inference && correction && composition && inference.counts.likely_include > 0 && (
              <Tooltip arrow title={`Of the ${inference.counts.likely_include} cells the machine proposes to change, ${composition.relink} link to something other than ${composition.targetLabel} and will change; ${composition.verify} already link to it and are already correct.`}>
                <span data-testid="change-composition" className={cx("flex shrink-0 items-center px-1 text-[9px] text-slate-500 tabular-nums", stale && "opacity-50")}>
                  {/* Each count selects its cells, so the reviewer sees exactly which links would change. */}
                  <button type="button" data-testid="change-composition-relink" disabled={!composition.relink} aria-label={`Select the ${composition.relink} cells that will change`}
                    onClick={() => onGroupSelect?.("compose-relink", `Will change · ${composition.relink}`, composition.relinkIds)}
                    className="rounded px-0.5 hover:bg-slate-100 hover:text-slate-800 disabled:opacity-60 disabled:hover:bg-transparent">
                    will change <strong className="text-slate-700">{composition.relink}</strong>
                  </button>
                  <span aria-hidden="true">·</span>
                  <button type="button" data-testid="change-composition-verify" disabled={!composition.verify} aria-label={`Select the ${composition.verify} cells that are already correct`}
                    onClick={() => onGroupSelect?.("compose-verify", `Already correct · ${composition.verify}`, composition.verifyIds)}
                    className="rounded px-0.5 hover:bg-slate-100 hover:text-slate-800 disabled:opacity-60 disabled:hover:bg-transparent">
                    already correct <strong className="text-slate-700">{composition.verify}</strong>
                  </button>
                </span>
              </Tooltip>
            )}
            {inference && (
              <span data-testid="shared-inference-counts" className="sr-only">
                Likely include {inference.counts.likely_include} · Likely
                exclude {inference.counts.likely_exclude} · Unresolved{" "}
                {inference.counts.unresolved}
              </span>
            )}
          </div>
          {!inference ? (
            <div
              role="status"
              className={cx(
                labelText,
                "grid place-items-center p-4 text-center",
              )}
            >
              {error
                ? "Boundary evidence could not be loaded. Retry from the action bar."
                : pending
                  ? "Updating boundary evidence…"
                  : "Waiting for boundary evidence…"}
            </div>
          ) : (
            <div
              data-testid="boundary-visuals"
              data-stale={stale}
              aria-busy={stale}
              {...(stale ? { inert: "" } : {})}
              className={cx(
                "relative grid min-h-0 grid-rows-[minmax(0,1fr)_auto] transition-opacity duration-300",
                stale && "opacity-[.55]",
              )}
            >
              {stale && (
                <div
                  role="status"
                  className="pointer-events-none absolute left-1/2 top-2 z-40 -translate-x-1/2 rounded-full border border-[#dce6f3] bg-white/95 px-3 py-1 text-[10px] font-semibold text-[#52514e] shadow-[0_4px_14px_rgba(15,23,42,.10)]"
                >
                  {error
                    ? "Boundary evidence could not be refreshed. Retry from the action bar."
                    : "Updating boundary evidence…"}
                </div>
              )}
              <EvidenceField
                inference={inference}
                cases={caseById}
                rows={rows}
                working={working}
                selectedCaseId={selectedCaseId}
                selectedIds={selectedIds}
                onCaseSelect={onCaseSelect}
                onGroupSelect={onGroupSelect}
                previewChangedIds={previewChangedIds}
                highlightIds={highlightIds}
                onDecide={onDecide}
                decisionsDisabled={decisionsDisabled || stale}
                editableIds={editableIds}
                onHoverCase={onHoverCase}
                onClearSelection={onClearSelection}
                seedId={seedId}
              />
              <div
                data-testid="spectrum-case-details"
                aria-live="polite"
                className="flex min-w-0 items-baseline gap-2 border-t border-slate-200 px-2 py-1 text-[9.5px] leading-snug text-slate-500"
              >
                {selected ? (
                  <>
                    <p className="m-0 truncate font-semibold text-slate-800" title={selectedCase?.table_id}>
                      {selectedCase?.surface_value ?? selected.case_id}
                      {selectedCase ? ` · row ${selectedCase.row_index}` : ""}
                    </p>
                    <span className="inline-flex shrink-0 items-center gap-1" title={selected.reason}>
                      <span aria-hidden="true" className="h-2 w-2 rounded-full border-[1.5px] bg-white" style={{ borderColor: proposalColor[selected.suggestion] }} />
                      <span className="text-slate-400">Machine:</span>
                      <span className="font-semibold text-slate-700">{proposalWord[selected.suggestion]}</span>
                    </span>
                    <span className="inline-flex shrink-0 items-center gap-1">
                      <span className="text-slate-400">You:</span>
                      <span aria-hidden="true" className="h-2 w-2 rounded-full" style={selectedState && selectedState.membership !== "undecided" ? { background: humanColor[selectedState.membership] } : { border: `1px solid ${undecidedStroke}` }} />
                      {selectedState ? authorization[selectedState.membership].label : "Undecided"}
                    </span>
                    {selected.teaching_role !== "none" && <span data-testid="selected-teaching-role" className="shrink-0 rounded-full border border-slate-300 bg-white px-1.5 text-[8.5px] font-semibold text-slate-600">{selected.teaching_role === "supporting" ? (selected.case_id === seedId ? "Seed · supporting example from your correction □" : "Your supporting example □") : "Your counterexample ◇"}</span>}
                    {inference.inspection_version && <>
                      <WitnessLink witness={selected.supporting_witness} supporting />
                      <WitnessLink witness={selected.counterexample_witness} supporting={false} />
                    </>}
                    {outsideRegion && <span className="shrink-0 rounded-full bg-slate-100 px-1.5 text-[8.5px]" title="Inspection only: outside this review region">view only<span className="sr-only">. Inspection only: outside this review region.</span></span>}
                    {!mapLocationAvailable && <span className="shrink-0 rounded-full bg-slate-100 px-1.5 text-[8.5px]" title="No stored map location for this case">no map point<span className="sr-only">. No stored map location for this case.</span></span>}
                  </>
                ) : (
                  <p className="m-0">
                    Select a case to trace its evidence. Suggestions can miss
                    exceptions.
                  </p>
                )}
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

// ── RepairBoundaryView.tsx ────────────────────────────────────────────────────────────────────
type BoundaryCounts = {
  included: number;
  excluded: number;
  deferred: number;
  undecided: number;
  positiveExamples: number;
  counterexamples: number;
};

type RepairBoundaryViewProps = {
  boundaryTeaching?: BoundaryTeachingController;
  repairReady: boolean;
  notice: string;
  saveError: string;
  historical: RepairBoundary | null;
  staleConflict: boolean;
  onDismissHistorical: () => void;
  onReloadStale: () => void;
  readinessReason?: string;
  correctionSummary: string | null;
  working: WorkingBoundary;
  displayWorking: WorkingBoundary;
  focusedPattern?: ProvisionalPattern;
  focusedPatternTableCount: number;
  selectedIds: Set<string>;
  selectedCounts: BoundaryCounts;
  changeCases: (
    ids: string[],
    membership: BoundaryMembershipDecision,
    source?: string,
  ) => void;
  selectedCase: AnnotationCase | null;
  selectedState: CaseBoundaryState | null;
  teachCase: (caseId: string, label: BoundaryTeachingLabel) => void;
  proposalByCase: Map<string, BoundaryProposalSuggestion>;
  acceptSuggestions: (caseIds: string[]) => void;
  /** Selects a case, e.g. the next one to review. */
  onReviewCase?: (caseId: string) => void;
  proposalPending: boolean;
  proposalError: unknown;
  onProposeScope: () => void;
  proposal: BoundaryProposal | null;
  inference: BoundaryInference | null;
  cases: AnnotationCase[];
  /** Omit this view's own header when it is merged into View 5. */
  embedded?: boolean;
};

const compactIconButton = "!h-9 !w-9 !p-1.5";

export function RepairBoundaryView({
  boundaryTeaching,
  repairReady,
  notice,
  saveError,
  historical,
  staleConflict,
  onDismissHistorical,
  onReloadStale,
  readinessReason,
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
  onReviewCase,
  proposalPending,
  proposalError,
  onProposeScope,
  proposal,
  inference,
  cases,
  embedded = false,
}: RepairBoundaryViewProps) {
  const selectionOutsideRegion = Boolean(selectedCase && !cases.some(item => item.annotation_id === selectedCase.annotation_id));
  const scopeReadOnly = Boolean(historical) || !repairReady || !displayWorking.proposed_correction;
  const readOnly = scopeReadOnly || selectionOutsideRegion;
  const [acceptancePreview, setAcceptancePreview] = useState<{ ids: string[]; signature: string; insideOnly?: boolean } | null>(null);
  const acceptanceSignature = JSON.stringify([proposal?.id, proposal?.working_state_fingerprint, displayWorking, [...selectedIds].sort()]);
  const previewIds = acceptancePreview?.signature === acceptanceSignature ? acceptancePreview.ids : [];
  const previewSuggestions = previewIds.flatMap((id) => {
    const suggestion = proposalByCase.get(id);
    return suggestion && suggestion.suggestion !== "unresolved" && (!acceptancePreview?.insideOnly || suggestion.suggestion === "likely_include") && caseBoundaryState(displayWorking, id).membership === "undecided" ? [suggestion] : [];
  });
  const previewAcceptance = (ids: string[], insideOnly=false) => {
    if (!scopeReadOnly) setAcceptancePreview({ ids, signature: acceptanceSignature, insideOnly });
  };
  const canPropose = Boolean(
    working.proposed_correction &&
    (working.positive_example_ids.length || working.counterexample_ids.length),
  );
  const selectedContext = focusedPattern
    ? `${focusedPattern.label} · ${focusedPattern.case_ids.length}`
    : selectedCase
      ? `“${selectedCase.surface_value}” · ${selectedIds.size}`
      : `${selectedIds.size} selected`;

  const regionIds = new Set(cases.map((item) => item.annotation_id));
  const reviewQueue = (inference?.nodes ?? [])
    .filter((node) => node.suggestion === "unresolved" && node.teaching_role === "none" && regionIds.has(node.case_id)
      && caseBoundaryState(displayWorking, node.case_id).membership === "undecided")
    .sort((a, b) => b.positive_connection - a.positive_connection || b.include_support - a.include_support || a.case_id.localeCompare(b.case_id))
    .map((node) => node.case_id);
  const currentReview = selectedCase ? reviewQueue.indexOf(selectedCase.annotation_id) : -1;
  const nextReview = reviewQueue.length ? reviewQueue[(currentReview + 1) % reviewQueue.length] : null;

  const approveDisabled = scopeReadOnly || proposalPending || !proposal || !cases.some(item=>caseBoundaryState(displayWorking,item.annotation_id).membership==="undecided"&&proposalByCase.get(item.annotation_id)?.suggestion==="likely_include");
  return (
    <>
      {!embedded && (
        <BoundaryViewHeader
          compact
          index={6}
          title="Boundary Dial"
          hint="Approve resolved proposals, mark an exception, or optionally teach a difficult case. Teaching never authorizes membership."
        />
      )}

      {/* One action bar for the whole View 5: the status of the repair, then every human
          decision grouped by kind. Each control acts only on the current selection (map, brush,
          context row or single case); approval always goes through a confirming preview. */}
      <div data-testid="boundary-action-bar" className={cx("flex min-w-0 items-center gap-x-1.5 border-t border-slate-200 bg-white px-2 py-1", displayWorking.proposed_correction ? "flex-nowrap overflow-hidden" : "flex-wrap")}>
      {/* With a repair active the name is already above the chart, so the status line folds
          into the end of the single action row; otherwise it explains what is missing. */}
      <div className={cx("flex min-h-[24px] items-center gap-1.5 overflow-hidden", displayWorking.proposed_correction ? "order-last ml-auto min-w-0 shrink" : "w-full")}>
        <div className={displayWorking.proposed_correction ? "sr-only" : "min-w-0 flex-1"}>
          {!repairReady ? (
            <>
              <p className={cx(microLabel, "m-0")}>Not repair-ready</p>
              <p className={cx(labelText, "m-0 truncate")}>
                {readinessReason ?? "More entity evidence is required."}
              </p>
            </>
          ) : displayWorking.proposed_correction ? (
            <>
              <p
                data-testid="concrete-correction"
                className="m-0 truncate text-[10px] font-extrabold text-slate-800"
              >
                {correctionSummary}
              </p>
            </>
          ) : (
            <>
              <p className={cx(emphasisText, "m-0")}>
                Choose the intended entity first
              </p>
              <p className={cx(labelText, "m-0 truncate")}>
                View 4 establishes the action.
              </p>
            </>
          )}
        </div>
        {displayWorking.proposed_correction && (
          <Tooltip disableInteractive title={selectedContext} arrow>
            <span className="shrink-0 rounded-full border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[7.5px] font-bold text-slate-500">
              {selectedIds.size} selected{selectionOutsideRegion ? " · inspection only" : ""}
            </span>
          </Tooltip>
        )}
        {notice && (
          <Tooltip disableInteractive title={notice} arrow>
            <span className="flex max-w-[96px] items-center gap-0.5 truncate text-[7.5px] font-bold text-emerald-700">
              <CircleCheck size={13} />
              <span className="truncate">{notice}</span>
            </span>
          </Tooltip>
        )}
        {saveError && (
          <Tooltip disableInteractive title={saveError} arrow>
            <span className="flex max-w-[96px] items-center gap-0.5 truncate text-[7.5px] font-bold text-rose-700">
              <CircleAlert size={13} />
              {staleConflict ? "Boundary changed elsewhere" : "Save failed"}
            </span>
          </Tooltip>
        )}
        {staleConflict && (
          <Tooltip disableInteractive title="Reload the latest boundary" arrow>
            <IconButton
              aria-label="Reload"
              size="small"
              className={compactIconButton}
              onClick={onReloadStale}
            >
              <RefreshCw size={14} />
            </IconButton>
          </Tooltip>
        )}
        {historical && (
          <Tooltip disableInteractive
            title={`Viewing boundary version ${historical.boundary_version}`}
            arrow
          >
            <Button
              size="small"
              className="!min-w-0 !px-1 !text-[8px]"
              onClick={onDismissHistorical}
            >
              v{historical.boundary_version} · latest
            </Button>
          </Tooltip>
        )}
      </div>

      {displayWorking.proposed_correction ? (
        <div data-testid="repair-boundary-fixed-content" className="flex shrink-0 flex-nowrap items-center gap-x-1 overflow-hidden">
          <Tooltip disableInteractive title="Preview and confirm proposed-change cases that are still undecided" arrow>
            <span>
              <Button size="small" variant="contained" aria-label="Approve Scope" disabled={approveDisabled} disableElevation sx={{ bgcolor: "#1f5fb0", "&:hover": { bgcolor: "#184d8f" } }}
                onClick={() => previewAcceptance(cases.map(item => item.annotation_id), true)}
                className="!min-w-0 !px-2.5 !py-1 !text-[11px] !font-bold !normal-case">Approve Scope</Button>
            </span>
          </Tooltip>
          <span className="mx-1 h-7 w-px bg-slate-200" />
          <div role="group" aria-label="Authorize selected cases" className="flex items-center gap-0.5">
            <Tooltip disableInteractive
              title={
                focusedPattern
                  ? `${focusedPattern.label} · ${focusedPattern.case_ids.length} cases · ${focusedPatternTableCount} tables · ${patternEvidenceLabels(focusedPattern).join(" · ")}`
                  : selectedContext
              }
              arrow
            >
              <span className="flex items-center gap-0.5 text-[9px] font-extrabold uppercase tracking-[.08em] text-slate-400">
                <Info size={13} />
                Decide {selectedIds.size}
              </span>
            </Tooltip>
              <Tooltip disableInteractive title="Explicitly include the map selection" arrow>
                <span>
                  <IconButton
                    aria-label="Include"
                    disabled={!selectedIds.size || readOnly}
                    onClick={() => changeCases([...selectedIds], "included")}
                    className={cx(
                      compactIconButton,
                      selectedCounts.included === selectedIds.size &&
                        selectedIds.size
                        ? "!bg-blue-100 !text-blue-700"
                        : "!text-blue-600",
                    )}
                  >
                    <CircleCheck size={20} />
                  </IconButton>
                </span>
              </Tooltip>
              <Tooltip disableInteractive title="Explicitly exclude the map selection" arrow>
                <span>
                  <IconButton
                    aria-label="Exclude"
                    disabled={!selectedIds.size || readOnly}
                    onClick={() => changeCases([...selectedIds], "excluded")}
                    className={cx(
                      compactIconButton,
                      selectedCounts.excluded === selectedIds.size &&
                        selectedIds.size
                        ? "!bg-rose-100 !text-rose-700"
                        : "!text-rose-600",
                    )}
                  >
                    <CircleMinus size={20} />
                  </IconButton>
                </span>
              </Tooltip>
              <Tooltip disableInteractive title="Reset selection to undecided without changing its teaching roles" arrow>
                <span><IconButton aria-label="Undecided/reset" disabled={!selectedIds.size || readOnly} onClick={() => changeCases([...selectedIds], "undecided")} className={compactIconButton}><RotateCcw size={19} /></IconButton></span>
              </Tooltip>
          </div>
          <span className="mx-1 h-7 w-px bg-slate-200" />
          <div role="group" aria-label="Teach the boundary" className="flex items-center gap-0.5">
            <span className="text-[9px] font-extrabold uppercase tracking-[.08em] text-slate-400">Teach</span>
              <Tooltip disableInteractive
                title="Use the inspected case as a supporting example; authorization stays unchanged"
                arrow
              >
                <span>
                  <IconButton
                    aria-label="Use as supporting example"
                    disabled={!selectedCase || readOnly || Boolean(boundaryTeaching && !boundaryTeaching.canTeach(selectedCase.annotation_id))}
                    onClick={() =>
                      selectedCase &&
                      teachCase(
                        selectedCase.annotation_id,
                        selectedState?.teachingLabel === "positive_example"
                          ? null
                          : "positive_example",
                      )
                    }
                    className={cx(
                      compactIconButton,
                      selectedState?.teachingLabel === "positive_example"
                        ? "!bg-blue-100 !text-blue-700"
                        : "!text-blue-600",
                    )}
                  >
                    <ThumbsUp size={20} />
                  </IconButton>
                </span>
              </Tooltip>
              <Tooltip disableInteractive
                title="Use the inspected case as a counterexample; authorization stays unchanged"
                arrow
              >
                <span>
                  <IconButton
                    aria-label="Use as counterexample"
                    disabled={!selectedCase || readOnly || Boolean(boundaryTeaching && !boundaryTeaching.canTeach(selectedCase.annotation_id))}
                    onClick={() =>
                      selectedCase &&
                      teachCase(
                        selectedCase.annotation_id,
                        selectedState?.teachingLabel === "counterexample"
                          ? null
                          : "counterexample",
                      )
                    }
                    className={cx(
                      compactIconButton,
                      selectedState?.teachingLabel === "counterexample"
                        ? "!bg-amber-100 !text-amber-700"
                        : "!text-amber-700",
                    )}
                  >
                    <ThumbsDown size={20} />
                  </IconButton>
                </span>
              </Tooltip>
          </div>
          <span className="mx-1 h-7 w-px bg-slate-200" />
          <div role="group" aria-label="Review aids" className="flex items-center gap-0.5">
            <Tooltip disableInteractive title={nextReview ? "Jump to the next undecided Review case closest to passing the gate: the most useful one to inspect or teach next" : "No undecided Review cases left"} arrow>
              <span>
                <Button size="small" variant="text" aria-label="Next to review" disabled={!nextReview || !onReviewCase} onClick={() => nextReview && onReviewCase?.(nextReview)}
                  className="!min-w-0 !px-1.5 !py-0.5 !text-[11px] !font-bold !normal-case !text-violet-700" endIcon={<ChevronRight size={13} />}>
                  Next to review{reviewQueue.length ? ` · ${reviewQueue.length}` : ""}
                </Button>
              </span>
            </Tooltip>
            {Boolean(proposalError) && (
              <Tooltip disableInteractive title={`Proposal failed: ${String(proposalError)}. Retry.`} arrow>
                <span>
                  <IconButton aria-label="Retry proposal" disabled={readOnly || !canPropose || proposalPending} onClick={onProposeScope} className="!h-7 !w-7 !p-1 !text-rose-600">
                    {proposalPending ? <CircularProgress size={13} /> : <CircleAlert size={14} />}
                  </IconButton>
                </span>
              </Tooltip>
            )}
          </div>
          <div className="relative min-w-0">
            <div data-testid="human-boundary-summary" role="group" aria-label={`Human authorization ${displayWorking.explicitly_included_ids.length} included, ${displayWorking.explicitly_excluded_ids.length} excluded, ${displayWorking.deferred_ids.length} deferred, ${cases.length - displayWorking.explicitly_included_ids.length - displayWorking.explicitly_excluded_ids.length - displayWorking.deferred_ids.length} undecided; teaching ${displayWorking.positive_example_ids.length} supporting, ${displayWorking.counterexample_ids.length} counterexamples`}>
            <span className="sr-only"><span data-testid="human-authorized-included">{displayWorking.explicitly_included_ids.length}</span> included; <span data-testid="human-authorized-excluded">{displayWorking.explicitly_excluded_ids.length}</span> excluded; <span data-testid="human-authorized-deferred">{displayWorking.deferred_ids.length}</span> deferred; <span data-testid="human-authorized-undecided">{cases.length - displayWorking.explicitly_included_ids.length - displayWorking.explicitly_excluded_ids.length - displayWorking.deferred_ids.length}</span> undecided; <span data-testid="teaching-support-count">{displayWorking.positive_example_ids.length}</span> supporting; <span data-testid="teaching-counter-count">{displayWorking.counterexample_ids.length}</span> counterexamples</span>
            <div data-testid="boundary-inference-summary" data-inference-key={inference?.result_key} className="text-[11px] text-slate-600">

              
            </div>
            </div>
            <Dialog open={previewSuggestions.length>0} onClose={()=>setAcceptancePreview(null)} maxWidth="xs" fullWidth>
              <DialogContent><div role="status" aria-label="Preview proposal acceptance">
                {(()=>{
                  // Say what this click adds, what the reviewer already decided, and the total after,
                  // so "63" is never mistaken for the whole boundary.
                  const adding=previewSuggestions.filter(item=>item.suggestion==="likely_include").map(item=>item.case_id);
                  const excluding=previewSuggestions.filter(item=>item.suggestion==="likely_exclude").length;
                  const yours=displayWorking.explicitly_included_ids.length;
                  const after=new Set([...displayWorking.explicitly_included_ids,...adding]).size;
                  return <>
                    <p data-testid="acceptance-title" className="m-0 text-[13px] font-semibold text-slate-800">Accept the machine's {adding.length} Change {adding.length===1?"proposal":"proposals"}{excluding?` and ${excluding} Keep ${excluding===1?"proposal":"proposals"}`:""}?</p>
                    <p data-testid="acceptance-total" className="m-0 mt-1 text-[11px] text-slate-600">{yours?<>You already included <strong>{yours}</strong> yourself. </>:null}After this, <strong>{after} of {cases.length}</strong> cells are included.</p>
                  </>;
                })()}
                <svg viewBox={`0 0 320 ${Math.ceil(previewSuggestions.length/16)*18+12}`} className="my-2 w-full" aria-label="Cases awaiting explicit approval">
                  {previewSuggestions.map((item,i)=><g key={item.case_id}><title>{item.case_id}: proposed {item.suggestion==="likely_include"?"inside":"outside"}; currently undecided</title><OccurrenceHex x={12+(i%16)*19} y={12+Math.floor(i/16)*18} radius={9} state={caseBoundaryState(displayWorking,item.case_id)} fill={item.suggestion==="likely_include"?"#d9ebf6":"#f1f5f9"}/></g>)}
                </svg>
                <p className="text-[11px] text-slate-600">Explicit decisions stay protected. Unresolved cases remain unapproved.{acceptancePreview?.insideOnly&&" Proposed-outside cases also stay untouched."}</p>
                {inference&&inference.population_ids.length>cases.length&&<p className="text-[10px] text-slate-600">Editable review region: {cases.length} of {inference.population_ids.length} cases. Other occurrences remain inspection only.</p>}
                <Button size="small" disabled={scopeReadOnly} onClick={()=>{acceptSuggestions(previewSuggestions.map(item=>item.case_id));setAcceptancePreview(null);}}>Confirm acceptance</Button>
                <Button size="small" color="inherit" onClick={()=>setAcceptancePreview(null)}>Cancel</Button>
              </div></DialogContent>
            </Dialog>
          </div>
        </div>
      ) : null}
      </div>

    </>
  );
}

// ── OccurrenceHex.tsx ─────────────────────────────────────────────────────────────────────────
// Human decision = solid fill in the dark step of its direction; teaching = shape outline in ink.
const humanEncoding = {
  included: { glyph: "✓", label: "Include", fill: humanColor.included, stroke: "#134682", ink: "white" },
  excluded: { glyph: "×", label: "Exclude", fill: humanColor.excluded, stroke: "#7f2725", ink: "white" },
  deferred: { glyph: "Ⅱ", label: "Defer", fill: humanColor.deferred, stroke: "#5f5e59", ink: "white" },
  undecided: { glyph: "·", label: "Undecided", fill: "white", stroke: undecidedStroke, ink: ink.secondary },
};

/** Shared occurrence grammar. Proposal background belongs to the caller, human/teaching stay independent. */
export function OccurrenceHex({ x = 0, y = 0, radius, state, selected, fill }: {
  x?: number; y?: number; radius: number; state: CaseBoundaryState; selected?: boolean; fill?: string;
}) {
  const human = humanEncoding[state.membership];
  return <>
    <polygon className="transition-[fill,stroke] duration-200" points={occurrenceHexPolygon(x, y, radius)} fill={fill ?? human.fill} stroke={selected ? selection : human.stroke} strokeWidth={selected ? 2 : 0.8} vectorEffect="non-scaling-stroke" />
    {radius >= 4 && <text x={x} y={y + radius * .38} textAnchor="middle" fontSize={radius * 1.15} fontWeight="800" fill={fill ? ink.secondary : human.ink} pointerEvents="none">{human.glyph}</text>}
    {state.teachingLabel && <polygon points={state.teachingLabel === "positive_example"
      ? `${x-radius*.8},${y-radius*.8} ${x+radius*.8},${y-radius*.8} ${x+radius*.8},${y+radius*.8} ${x-radius*.8},${y+radius*.8}`
      : `${x},${y-radius*.95} ${x+radius*.95},${y} ${x},${y+radius*.95} ${x-radius*.95},${y}`} fill="none" stroke={ink.secondary} strokeWidth="1" vectorEffect="non-scaling-stroke" pointerEvents="none" />}
  </>;
}

// ── EvidenceField.tsx ─────────────────────────────────────────────────────────────────────────
/**
 * Evidence field: the machine's repair boundary drawn in its own terms. Each teaching example is
 * a pole; every occurrence sits at its true graph path distance from the poles (−ln of its stored
 * connection strength), so the machine's connection gate becomes a visible circle.
 *  · One kind of example → radial field. Radius is the path distance on a square-root scale (the
 *    labelled rings stay exact); contexts are petals, and within a petal occurrences spiral out
 *    from the closest to the farthest. Only the angle is layout.
 *  · Both kinds → bipolar field. Distance to each pole is preserved; above/below the axis only
 *    separates contexts, which are drawn as soft hulls. The two gate circles overlap like a Venn
 *    diagram: occurrences inside both are pulled by both examples.
 * The stored witness paths are drawn as the two evidence trees. The ring is the backend proposal
 * (split into support shares when both kinds of evidence conflict), the core the human decision.
 * Brushing, clicking a context or a gate only selects; decisions stay explicit human actions.
 */
export function EvidenceField({
  inference,
  cases,
  rows,
  working,
  selectedCaseId,
  selectedIds,
  onCaseSelect,
  onGroupSelect,
  previewChangedIds,
  highlightIds,
  onDecide,
  decisionsDisabled = false,
  editableIds,
  onHoverCase,
  onClearSelection,
  seedId = null,
}: {
  inference: BoundaryInference;
  cases: Map<string, AnnotationCase>;
  rows: ContextRow[];
  working: WorkingBoundary;
  selectedCaseId: string | null;
  selectedIds: Set<string>;
  onCaseSelect: (id: string) => void;
  onGroupSelect?: (key: string, label: string, ids: string[]) => void;
  previewChangedIds?: Set<string>;
  highlightIds?: Set<string> | null;
  onDecide?: (ids: string[], membership: BoundaryMembershipDecision) => void;
  decisionsDisabled?: boolean;
  editableIds: Set<string>;
  /** Reports the hovered occurrence so linked views can light it up too. */
  onHoverCase?: (id: string | null) => void;
  /** Releases a group selection when empty space is clicked. */
  onClearSelection?: () => void;
  /** The seed of the current correction; when it teaches, it carries a dashed seed ring. */
  seedId?: string | null;
}) {
  const clipId = useId().replace(/:/g, "");
  const { svgRef, width: measuredWidth, height: measuredHeight } = useSvgSize();
  const width = Math.max(320, measuredWidth);
  const height = Math.max(220, measuredHeight);
  const mode = fieldMode(inference);
  // The layout-tint colour bar sits top right beside the caption when there is room, else it
  // sits below the compact legend.
  const leanBeside = width >= LEAN_LEGEND_BESIDE;
  const legendHeight = leanBeside
    ? 40
    : mode === "untaught"
      ? 55
      : mode === "bipolar"
        ? 100
        : 84;
  const plotHeight = height - legendHeight;
  const brushRef = useRef<SVGGElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const [hovered, setHovered] = useState<{
    id: string;
    x: number;
    y: number;
  } | null>(null);
  const [hoverRow, setHoverRow] = useState<number | null>(null);
  const [card, setCard] = useState<Card | null>(null);
  // Zoom without controls: wheel or pinch zooms at the cursor, double-click on empty space resets.
  // Occurrence glyphs magnify with the zoom so their rings, agreement arcs and cores become
  // readable; layout labels keep their screen size.
  const [view, setView] = useState<ZoomTransform>(zoomIdentity);
  const viewRef = useRef(view);
  viewRef.current = view;
  const zoomRef = useRef<ZoomBehavior<SVGSVGElement, unknown> | null>(null);

  // The caption lives behind an info icon; the top strip only holds that icon, plus the colour bar
  // when it sits beside it.
  const captionHeight = leanBeside && mode !== "untaught" ? 30 : 20;
  const gates = connectionGates(inference);
  const population = inference.nodes.length;
  const radius = Math.max(
    2.6,
    Math.min(
      6.2,
      Math.sqrt(
        (width * plotHeight * 0.085) / (Math.PI * Math.max(1, population)),
      ),
    ),
  );

  const layout = useMemo(
    () => computeFieldLayout({ inference, rows, width, plotHeight, captionHeight, radius, mode, gates }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [
    inference,
    rows,
    width,
    plotHeight,
    captionHeight,
    radius,
    mode,
    gates.change,
    gates.keep,
  ],
  );

  // Motion: occurrences glide from where they are on screen to their new place whenever the
  // inference changes; new ones bloom out from the pole. Poles and gate radii glide too.
  const targetPositions = useMemo(
    () =>
      new Map(
        layout.placed.map((item) => [item.node.case_id, [item.x, item.y]]),
      ),
    [layout],
  );
  const bloomOrigin =
    layout.radialPole ??
    (layout.polePx.supporting && layout.polePx.counter
      ? {
          x: (layout.polePx.supporting.x + layout.polePx.counter.x) / 2,
          y: layout.polePx.supporting.y,
        }
      : (layout.polePx.supporting ??
        layout.polePx.counter ?? { x: width / 2, y: plotHeight / 2 }));
  const nodeMotion = useMotion(targetPositions, () => [
    bloomOrigin.x,
    bloomOrigin.y,
  ]);
  const targetChrome = useMemo(() => {
    const map = new Map<string, number[]>();
    for (const kind of ["supporting", "counter"] as const) {
      const pole = layout.polePx[kind];
      if (pole) map.set(`pole:${kind}`, [pole.x, pole.y]);
      if (layout.gatePx[kind]) map.set(`gate:${kind}`, [layout.gatePx[kind]]);
    }
    return map;
  }, [layout]);
  const chromeMotion = useMotion(targetChrome, (key, to) =>
    key.startsWith("gate") ? [0] : to,
  );
  const shownPole = (kind: "supporting" | "counter") => {
    const value = chromeMotion.values.get(`pole:${kind}`);
    return value ? { x: value[0], y: value[1] } : null;
  };
  const shownGate = (kind: "supporting" | "counter") =>
    chromeMotion.values.get(`gate:${kind}`)?.[0] ?? 0;
  const shownRadialPole = layout.radialPole
    ? ((mode === "counter"
        ? shownPole("counter")
        : mode === "supporting"
          ? shownPole("supporting")
          : null) ?? layout.radialPole)
    : null;
  const shownPlaced = layout.placed.map((item) => {
    const at = nodeMotion.values.get(item.node.case_id);
    return at ? { ...item, x: at[0], y: at[1] } : item;
  });
  const byId = new Map(shownPlaced.map((item) => [item.node.case_id, item]));
  // Each context's tint comes from its own outcomes (see contextLean), linking it to the threads.
  const leans = useMemo(
    () => rows.map((row) => contextLean(row.nodes, mode)),
    [rows, mode],
  );
  // Cells whose link differs from most of their own table column (observed links, no model).
  // Each cell's table family (its petal), the fallback group for columns too small to judge.
  const familyOf = useMemo(
    () =>
      new Map(
        rows.flatMap((row) =>
          row.nodes.map((node) => [node.case_id, row.key] as const),
        ),
      ),
    [rows],
  );
  const outliers = useMemo(
    () =>
      columnOutliers(
        [...cases.values()].filter((item) => familyOf.has(item.annotation_id)),
        familyOf,
      ),
    [cases, familyOf],
  );
  // A suspected error counts as handled once the reviewer has included or excluded it.
  const handled = (id: string) => {
    const membership = caseBoundaryState(working, id).membership;
    return membership === "included" || membership === "excluded";
  };
  const handledCount = [...outliers.keys()].filter(handled).length;
  const edges = useMemo(() => witnessEdges(inference.nodes), [inference]);
  const maxUses = Math.max(1, ...edges.map((edge) => edge.uses));

  // Context regions: petals around a radial pole, smoothed hulls in the bipolar field.
  const regions: Array<Region | null> = contextRegions({
    rows,
    placed: shownPlaced,
    radialPole: shownRadialPole,
    sectors: layout.sectors,
    radius,
    axisY: shownPole("supporting")?.y ?? plotHeight / 2,
  });

  // The brush handler reads the latest regions through a ref, so animation frames never rebind it.
  const regionsRef = useRef(regions);
  regionsRef.current = regions;

  const selectInside = (kind: "supporting" | "counter") => {
    const gate = kind === "supporting" ? gates.change : gates.keep;
    if (gate === null) return [];
    return inference.nodes
      .filter(
        (node) =>
          (kind === "supporting"
            ? node.positive_connection
            : node.negative_connection) >= gate,
      )
      .map((node) => node.case_id);
  };
  const openCard = (
    ids: string[],
    label: string,
    x: number,
    y: number,
    key: string,
  ) => {
    if (!ids.length) return;
    onGroupSelect?.(key, label, ids);
    setCard({
      ids,
      label,
      x: viewRef.current.applyX(x),
      y: viewRef.current.applyY(y),
    });
  };

  // The brush handler is bound once per layout, so it reads the live selection through refs.
  const selectedRef = useRef(selectedIds);
  selectedRef.current = selectedIds;
  const clearRef = useRef(onClearSelection);
  clearRef.current = onClearSelection;

  // One brush overlay: drag selects a rectangle. A plain click first releases a group selection
  // (anywhere that is not an occurrence); otherwise it selects the gate or context under it.
  useEffect(() => {
    const node = brushRef.current;
    if (!node) return;
    const behaviour = brush()
      .extent([
        [0, captionHeight],
        [width, plotHeight],
      ])
      .on("end", (event) => {
        const source = event.sourceEvent as MouseEvent | undefined;
        if (!source) return;
        const toLocal = (event: MouseEvent) => {
          const [x, y] = pointer(event, node);
          return { x, y };
        };
        const selection = event.selection as
          | [[number, number], [number, number]]
          | null;
        if (selection) {
          const [[bx0, by0], [bx1, by1]] = selection;
          const ids = layout.placed
            .filter(
              (item) =>
                item.x >= bx0 &&
                item.x <= bx1 &&
                item.y >= by0 &&
                item.y <= by1,
            )
            .map((item) => item.node.case_id);
          select(node).call(behaviour.move, null);
          openCard(
            ids,
            `Brushed region · ${ids.length} ${ids.length === 1 ? "occurrence" : "occurrences"}`,
            bx1,
            by0,
            `field-brush-${Math.round(bx0)}-${Math.round(by0)}-${Math.round(bx1)}-${Math.round(by1)}`,
          );
          return;
        }
        if (selectedRef.current.size > 1) {
          setCard(null);
          clearRef.current?.();
          return;
        }
        const point = toLocal(source);
        for (const kind of ["supporting", "counter"] as const) {
          const pole = layout.polePx[kind],
            r = layout.gatePx[kind];
          if (!pole || !r) continue;
          if (
            Math.abs(Math.hypot(point.x - pole.x, point.y - pole.y) - r) <= 6
          ) {
            const ids = selectInside(kind);
            openCard(
              ids,
              `Inside the ${kind === "supporting" ? "Change" : "Keep"} gate · ${ids.length}`,
              point.x,
              point.y,
              `field-gate-${kind}`,
            );
            return;
          }
        }
        const region = regionsRef.current.find((item) =>
          item?.contains(point.x, point.y),
        );
        if (region) {
          const row = rows[region.index];
          openCard(
            row.nodes.map((item) => item.case_id),
            `${row.label} · ${clip(row.title, 22)} · ${row.nodes.length}`,
            point.x,
            point.y,
            `context-${row.key}`,
          );
        } else setCard(null);
      });
    const group = select(node);
    group.call(behaviour);
    return () => {
      group.on(".brush", null);
    };
    // Rebind whenever geometry changes; handlers read the latest layout.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [layout, width, plotHeight, height]);

  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    const behaviour = zoom<SVGSVGElement, unknown>()
      .scaleExtent([1, 6])
      .extent([
        [0, captionHeight],
        [width, plotHeight],
      ])
      .translateExtent([
        [0, captionHeight],
        [width, plotHeight],
      ])
      .filter((event) => event.type === "wheel")
      .on("zoom", (event) => {
        setView(event.transform);
        setCard(null);
      });
    zoomRef.current = behaviour;
    const selection = select(svg).call(behaviour);
    selection
      .on("dblclick.zoom", null)
      .on("dblclick.reset", (event: MouseEvent) => {
        if ((event.target as Element | null)?.closest?.("[data-case-id]"))
          return;
        selection.call(behaviour.transform, zoomIdentity);
      });
    // Keep the current zoom valid for a new frame size.
    selection.call(behaviour.transform, viewRef.current);
    return () => {
      selection.on(".zoom", null).on("dblclick.reset", null);
    };
    // svgRef is stable; the frame size is what matters here.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [width, plotHeight, captionHeight]);

  useEffect(() => {
    setCard(null);
  }, [inference.result_key]);
  useEffect(() => {
    if (card && !card.ids.every((id) => selectedIds.has(id))) setCard(null);
  }, [card, selectedIds]);

  const highlightActive = Boolean(highlightIds && highlightIds.size);
  // One emphasised case (a hovered decision thread) is traced like a hovered point: its evidence
  // paths are drawn, and the point itself is drawn bolder and on top of its neighbours.
  const threadFocus =
    highlightIds && highlightIds.size === 1 ? [...highlightIds][0] : null;
  const traced = hovered?.id ?? threadFocus ?? selectedCaseId;
  const tracedNode = traced
    ? inference.nodes.find((node) => node.case_id === traced)
    : undefined;
  const pathPoints = (ids?: string[]) =>
    (ids ?? [])
      .map((id) => byId.get(id))
      .filter((item): item is Placed => Boolean(item))
      .map((item) => [item.x, item.y] as [number, number]);
  const lit = (id: string) => highlightActive && highlightIds!.has(id);
  // A group selection (brush, gate, layout or a View 6 group) marks every member and dims the rest;
  // a hover highlight from the threads takes over while it lasts.
  const groupSelection = !highlightActive && selectedIds.size > 1;
  // The circles the focused case's lines join: every hop of its evidence paths up to the teaching
  // example, and the cases whose own strongest path runs through it. They stay undimmed, with a
  // fainter halo in the colour of the line that joins them.
  const joined = new Map<string, "supporting" | "counter">();
  if (threadFocus) {
    const focusNode = inference.nodes.find(
      (node) => node.case_id === threadFocus,
    );
    for (const [kind, witness] of [
      ["supporting", focusNode?.supporting_witness],
      ["counter", focusNode?.counterexample_witness],
    ] as const) {
      for (const id of witness?.path_case_ids ?? [])
        if (id !== threadFocus && !joined.has(id)) joined.set(id, kind);
    }
    for (const edge of edges) {
      const other: string | null =
        edge.child === threadFocus
          ? edge.parent
          : edge.parent === threadFocus
            ? edge.child
            : null;
      if (other && other !== threadFocus && !joined.has(other))
        joined.set(other, edge.kind);
    }
  }
  const layer = (item: Placed) =>
    item.node.case_id === threadFocus
      ? 2
      : joined.has(item.node.case_id)
        ? 1
        : 0;
  const everyTabbable = population <= 90;
  const firstOfSuggestion = new Set(
    suggestions
      .map(
        (suggestion) =>
          inference.nodes.find((node) => node.suggestion === suggestion)
            ?.case_id,
      )
      .filter(Boolean),
  );
  const inside = {
    supporting: selectInside("supporting").length,
    counter: selectInside("counter").length,
  };
  const referenceLevels = [0.95, 0.9, 0.8, 0.7, 0.6, 0.5].filter(
    (level) =>
      pathDistance(level) <= layout.cap * 1.02 &&
      level !== gates.change &&
      level !== gates.keep,
  );
  const teacherLetter = (kind: "supporting" | "counter") => {
    const teacher = layout.placed.find((item) => item.teacher === kind);
    return teacher && rows[teacher.row] ? rows[teacher.row].letter : undefined;
  };

  const hoveredItem = hovered ? byId.get(hovered.id) : undefined;
  const tooltip = hoveredItem
    ? (() => {
        const node = hoveredItem.node,
          item = cases.get(node.case_id),
          state = caseBoundaryState(working, node.case_id);
        const hops = (witness?: { path_case_ids: string[] } | null) =>
          witness ? witness.path_case_ids.length - 1 : null;
        const mass = node.include_support + node.exclude_support;
        return {
          node,
          item,
          state,
          hopsS: hops(node.supporting_witness),
          hopsC: hops(node.counterexample_witness),
          share:
            mode === "bipolar" && mass > 0 ? node.include_support / mass : null,
        };
      })()
    : null;

  const ringFor = (node: BoundaryInferenceNode, r: number, width = 1) => {
    const mass = node.include_support + node.exclude_support;
    if (
      node.suggestion === "unresolved" &&
      mode === "bipolar" &&
      node.include_support > 0 &&
      node.exclude_support > 0
    ) {
      const share = node.include_support / mass;
      const shape = arc();
      return (
        <>
          <path
            data-testid={`field-share-${node.case_id}`}
            d={
              shape({
                innerRadius: r - width * 0.55,
                outerRadius: r + width * 0.55,
                startAngle: 0,
                endAngle: share * 2 * Math.PI,
              }) ?? ""
            }
            fill={proposalColor.likely_include}
          />
          <path
            d={
              shape({
                innerRadius: r - width * 0.55,
                outerRadius: r + width * 0.55,
                startAngle: share * 2 * Math.PI,
                endAngle: 2 * Math.PI,
              }) ?? ""
            }
            fill={proposalColor.likely_exclude}
          />
        </>
      );
    }
    return (
      <circle
        r={r}
        fill="none"
        stroke={proposalColor[node.suggestion]}
        strokeWidth={width}
      />
    );
  };

  // Inside the ring only the human decision: a plain fill when decided, empty while undecided.
  const glyphCore = (r: number, membership: keyof typeof humanFill) => (
    <circle
      data-core="dot"
      r={Math.max(1.6, r * 0.55)}
      fill={humanFill[membership]}
      stroke={membership === "undecided" ? undecidedStroke : "none"}
      strokeWidth="0.8"
    />
  );

  const cardCounts = card
    ? (() => {
        const nodes = card.ids
          .map((id) => inference.nodes.find((node) => node.case_id === id))
          .filter((node): node is BoundaryInferenceNode => Boolean(node));
        return {
          machine: suggestions.map(
            (suggestion) =>
              nodes.filter((node) => node.suggestion === suggestion).length,
          ),
          editable: card.ids.filter((id) => editableIds.has(id)),
        };
      })()
    : null;

  // With HarmonyGNN the ring is one of two gates; the caption names the other (the learned share,
  // shown on the threads' evidence axis) so the ring is never read as the whole decision.
  const learned = harmonyGates(inference);
  const learnedGate = (kind: "supporting" | "counter") =>
    kind === "supporting"
      ? (learned?.change?.learned_share ?? null)
      : (learned?.keep?.learned_share_at_most ?? null);
  const gateCaption = (kind: "supporting" | "counter") => {
    const gate = kind === "supporting" ? gates.change : gates.keep;
    if (gate === null) return null;
    const share = learnedGate(kind);
    const word = kind === "supporting" ? "Change" : "Keep";
    return share === null
      ? `${word} gate: connection ≥ ${gate} · ${inside[kind]} of ${population} inside`
      : `${word} needs connection ≥ ${gate} (ring, ${inside[kind]} inside) and model similarity score ${kind === "supporting" ? "≥" : "≤"} ${share}`;
  };

  // Group labels: a letter badge (shared with the threads' layout axis), the layout in plain words
  // in the group's colour, and a mini row — one box per column, the reviewed value's column filled
  // — with the counts. Each label fits the room on its side of the chart, stays inside the frame,
  // and is pushed clear of any label it would overlap.
  const labelLayouts = layoutGroupLabels(regions, rows, { width, captionHeight, plotHeight });
  const describeLayout = (row: ContextRow) => {
    const cells = `${row.nodes.length} ${row.nodes.length === 1 ? "cell" : "cells"} from ${row.tables} ${row.tables === 1 ? "table" : "tables"}`;
    if (!row.layout)
      return `${row.title}: ${cells} in layouts too small to show separately.`;
    const column = row.layout.valueColumn;
    const where =
      column === null
        ? ""
        : row.layout.headers
          ? `; the reviewed value is in the “${row.layout.headers[column] ?? `column ${column + 1}`}” column`
          : `; the reviewed value is in column ${column + 1}`;
    const shape = row.layout.headers
      ? " with these columns"
      : row.layout.columns
        ? `, each with ${row.layout.columns} columns`
        : "";
    return `${row.label} · ${row.title}: ${cells}${shape}${where}.${row.example ? ` Example row: ${clip(row.example, 140)}` : ""}`;
  };
  const selectLayout = (row: ContextRow, item: LabelLayout) =>
    openCard(
      row.nodes.map((node) => node.case_id),
      `${row.label} · ${clip(row.title, 22)} · ${row.nodes.length}`,
      item.x0 + item.width,
      item.top,
      `context-${row.key}`,
    );

  // Caption: how to read the field. It sits behind an info icon (top left) rather than on the
  // canvas; a visually hidden copy keeps it available to screen readers.
  const radialKind =
    mode === "counter" ? "counterexample" : "supporting example";
  const letterS = teacherLetter(mode === "counter" ? "counter" : "supporting"),
    letterC = teacherLetter("counter"),
    letterB = teacherLetter("supporting");
  const captionPlain =
    mode === "bipolar"
      ? `Right = supporting example${letterB ? ` (layout ${letterB})` : ""} · left = counterexample${letterC ? ` (layout ${letterC})` : ""} · distance = contextual path distance, uncalibrated`
      : `Centre = ${radialKind}${letterS ? ` (layout ${letterS})` : ""} · distance from centre = contextual path distance, uncalibrated`;
  const gateLines = (
    mode === "bipolar"
      ? (["supporting", "counter"] as const)
      : ([mode === "counter" ? "counter" : "supporting"] as const)
  )
    .map((kind) => ({ kind, text: gateCaption(kind) }))
    .filter(
      (line): line is { kind: "supporting" | "counter"; text: string } =>
        line.text !== null,
    );

  // Petal-colour legend. With one kind of example a cell is proposed Change (or Keep) or left for
  // Review, so the scale runs Review → Change (or Review → Keep); with both it is Keep ↔ Change. Each
  // layout appears as the same letter badge it wears in the field, placed at its own value.
  const leanSpan =
    mode === "bipolar" ? [-1, 1] : mode === "counter" ? [0, -1] : [0, 1];
  const leanEnds =
    mode === "bipolar"
      ? ["Keep", "Change"]
      : mode === "counter"
        ? ["Review", "Keep"]
        : ["Review", "Change"];
  const leanExplain =
    mode === "bipolar"
      ? "Petal colour: each layout's average lean, from Keep (green) through no lean (gold) to Change (blue). Badges mark the layouts."
      : `Petal colour: the share of each layout's cells the machine proposes to ${mode === "counter" ? "keep" : "change"}, from none (gold, all Review) to all (${mode === "counter" ? "green" : "blue"}). Badges mark the layouts.`;

  return (
    <div
      ref={containerRef}
      data-testid="boundary-spectrum"
      data-spectrum-viewport
      data-field-mode={mode}
      className="relative h-full min-h-0 overflow-hidden bg-white"
      aria-label="CEA repair evidence field: each occurrence sits at its contextual path distance from the teaching examples; circles are the machine's connection gates; the ring is the machine proposal and the core the human decision"
    >
      <svg
        ref={svgRef}
        viewBox={`0 0 ${width} ${height}`}
        className="block h-full w-full"
        data-testid="evidence-field"
        aria-label="Evidence field"
      >
        <defs>
          <clipPath id={clipId}>
            <rect
              x="0"
              y={captionHeight - 4}
              width={width}
              height={plotHeight - captionHeight + 4}
            />
          </clipPath>
          {(["supporting", "counter"] as const).map((kind) => {
            const pole = shownPole(kind),
              r = shownGate(kind);
            const color =
              kind === "supporting"
                ? proposalColor.likely_include
                : proposalColor.likely_exclude;
            return pole && r ? (
              <radialGradient
                key={kind}
                id={`${clipId}-glow-${kind}`}
                gradientUnits="userSpaceOnUse"
                cx={pole.x}
                cy={pole.y}
                r={r}
              >
                <stop offset="0" stopColor={color} stopOpacity=".3" />
                <stop offset=".65" stopColor={color} stopOpacity=".14" />
                <stop offset="1" stopColor={color} stopOpacity=".08" />
              </radialGradient>
            ) : null;
          })}
          {(["supporting", "counter"] as const).map((kind) => {
            const pole = shownPole(kind);
            const color =
              kind === "supporting"
                ? proposalColor.likely_include
                : proposalColor.likely_exclude;
            return pole ? (
              <radialGradient
                key={`halo-${kind}`}
                id={`${clipId}-halo-${kind}`}
                gradientUnits="userSpaceOnUse"
                cx={pole.x}
                cy={pole.y}
                r={radius * 5}
              >
                <stop offset="0" stopColor={color} stopOpacity=".32" />
                <stop offset="1" stopColor={color} stopOpacity="0" />
              </radialGradient>
            ) : null;
          })}
          <linearGradient id={`${clipId}-lean`} x1="0" x2="1" y1="0" y2="0">
            {[0, 0.25, 0.5, 0.75, 1].map((t) => (
              <stop
                key={t}
                offset={t}
                stopColor={divergingLean(
                  leanSpan[0] + t * (leanSpan[1] - leanSpan[0]),
                )}
              />
            ))}
          </linearGradient>
          {shownRadialPole && (
            <radialGradient
              id={`${clipId}-surface`}
              gradientUnits="userSpaceOnUse"
              cx={shownRadialPole.x}
              cy={shownRadialPole.y}
              r={Math.max(width, plotHeight) * 0.62}
            >
              <stop offset="0" stopColor="#f4f5fc" />
              <stop offset="1" stopColor="#ffffff" />
            </radialGradient>
          )}
        </defs>
        {shownRadialPole && (
          <rect
            x="0"
            y={captionHeight - 4}
            width={width}
            height={plotHeight - captionHeight + 4}
            fill={`url(#${clipId}-surface)`}
          />
        )}

        <g clipPath={`url(#${clipId})`}>
          <g data-testid="field-zoom" transform={view.toString()}>
            <g data-testid="field-rings" pointerEvents="none">
              {shownRadialPole &&
                referenceLevels.map((level) => {
                  const r = layout.toRadius(pathDistance(level));
                  return (
                    <g key={level}>
                      <circle
                        cx={shownRadialPole.x}
                        cy={shownRadialPole.y}
                        r={r}
                        fill="none"
                        stroke={GRID}
                        strokeWidth="1"
                        vectorEffect="non-scaling-stroke"
                      />
                      <text
                        x={shownRadialPole.x}
                        y={shownRadialPole.y - r + 8}
                        textAnchor="middle"
                        fontSize="7"
                        fill={MUTED}
                      >
                        {level}
                      </text>
                    </g>
                  );
                })}
              {mode === "bipolar" &&
                shownPole("supporting") &&
                shownPole("counter") && (
                  <line
                    x1={0}
                    x2={width}
                    y1={shownPole("supporting")!.y}
                    y2={shownPole("supporting")!.y}
                    stroke={AXIS}
                    strokeWidth="1"
                  />
                )}
              {(["supporting", "counter"] as const).map((kind) => {
                const pole = shownPole(kind),
                  r = shownGate(kind);
                const gate = kind === "supporting" ? gates.change : gates.keep;
                if (!pole || !r || gate === null) return null;
                return (
                  <g key={kind} data-testid={`field-gate-${kind}`}>
                    <circle
                      data-testid={`field-gate-ring-${kind}`}
                      cx={pole.x}
                      cy={pole.y}
                      r={r}
                      fill={`url(#${clipId}-glow-${kind})`}
                      stroke={
                        kind === "supporting"
                          ? direction.change.line
                          : direction.keep.line
                      }
                      strokeOpacity=".5"
                      strokeWidth="1.3"
                      vectorEffect="non-scaling-stroke"
                      style={
                        mode === "bipolar"
                          ? { mixBlendMode: "multiply" }
                          : undefined
                      }
                    />
                    {shownRadialPole && (
                      <text
                        x={pole.x}
                        y={pole.y - r + 8}
                        textAnchor="middle"
                        fontSize="7"
                        fill={MUTED}
                      >
                        {gate} gate
                      </text>
                    )}
                  </g>
                );
              })}
            </g>

            <g data-testid="field-regions">
              {regions.map(
                (region) =>
                  region && (
                    <path
                      key={rows[region.index].key}
                      className="field-fade-in"
                      data-testid="field-context-region"
                      data-lean={leans[region.index].toFixed(2)}
                      d={region.d}
                      transform={region.transform}
                      fill={leanFill(leans[region.index])}
                      fillOpacity={1}
                      stroke={leanInk(leans[region.index])}
                      strokeWidth={hoverRow === region.index ? 1.6 : 1}
                      vectorEffect="non-scaling-stroke"
                    />
                  ),
              )}
            </g>

            <g
              ref={brushRef}
              data-testid="field-brush"
              onMouseMove={(event) => {
                if (!brushRef.current) return;
                const [x, y] = pointer(event.nativeEvent, brushRef.current);
                const region = regions.find((item) => item?.contains(x, y));
                setHoverRow(region ? region.index : null);
              }}
              onMouseLeave={() => setHoverRow(null)}
            />

            <g data-testid="field-edges" pointerEvents="none">
              {edges.map((edge) => {
                const child = byId.get(edge.child),
                  parent = byId.get(edge.parent);
                if (!child || !parent) return null;
                const touches =
                  threadFocus !== null &&
                  (edge.child === threadFocus || edge.parent === threadFocus);
                const dim = highlightActive
                  ? !(lit(edge.child) || lit(edge.parent))
                  : groupSelection &&
                    !(
                      selectedIds.has(edge.child) ||
                      selectedIds.has(edge.parent)
                    );
                return (
                  <line
                    key={edge.key}
                    data-testid="field-edge"
                    data-emphasised={touches || undefined}
                    x1={child.x}
                    y1={child.y}
                    x2={parent.x}
                    y2={parent.y}
                    stroke={
                      touches
                        ? edge.kind === "supporting"
                          ? proposalColor.likely_include
                          : proposalColor.likely_exclude
                        : evidencePath
                    }
                    strokeWidth={
                      0.6 +
                      1.8 * Math.sqrt(edge.uses / maxUses) +
                      (touches ? 0.6 : 0)
                    }
                    strokeOpacity={touches ? 0.6 : dim ? 0.05 : 0.55}
                    strokeLinecap="round"
                    vectorEffect="non-scaling-stroke"
                  />
                );
              })}
              {tracedNode?.supporting_witness && (
                <path
                  data-testid="field-trace-supporting"
                  d={
                    line()(
                      pathPoints(tracedNode.supporting_witness.path_case_ids),
                    ) ?? ""
                  }
                  fill="none"
                  stroke={proposalColor.likely_include}
                  strokeWidth="2"
                  strokeLinejoin="round"
                  strokeLinecap="round"
                  vectorEffect="non-scaling-stroke"
                />
              )}
              {tracedNode?.counterexample_witness && (
                <path
                  data-testid="field-trace-counter"
                  d={
                    line()(
                      pathPoints(
                        tracedNode.counterexample_witness.path_case_ids,
                      ),
                    ) ?? ""
                  }
                  fill="none"
                  stroke={proposalColor.likely_exclude}
                  strokeWidth="2"
                  strokeLinejoin="round"
                  strokeLinecap="round"
                  vectorEffect="non-scaling-stroke"
                />
              )}
            </g>

            <g data-testid="field-poles" pointerEvents="none">
              {(["supporting", "counter"] as const).map((kind) => {
                const pole = shownPole(kind);
                if (!pole) return null;
                const count =
                  kind === "supporting"
                    ? inference.positive_example_ids.length
                    : inference.counterexample_ids.length;
                return (
                  <circle
                    key={kind}
                    cx={pole.x}
                    cy={pole.y}
                    r={radius * (count > 1 ? 5.4 : 4)}
                    fill={`url(#${clipId}-halo-${kind})`}
                  />
                );
              })}
            </g>

            <g data-testid="field-region-labels">
              {labelLayouts.map((item) => {
                const row = rows[item.index];
                const lean = leans[item.index];
                const textX = item.badge + BADGE_GAP;
                const rowY = item.lines.length * NAME_LINE + 1.5;
                return (
                  <g
                    key={row.key}
                    data-testid="field-context-label"
                    transform={`translate(${item.x0} ${item.top})${view.k !== 1 ? ` scale(${1 / view.k})` : ""}`}
                    role="button"
                    tabIndex={0}
                    aria-label={`Select ${row.label.toLowerCase()}: ${row.title}, ${row.nodes.length} ${row.nodes.length === 1 ? "cell" : "cells"}`}
                    className="cursor-pointer outline-none focus-visible:outline-2 focus-visible:outline-sky-500"
                    opacity={highlightActive ? 0.35 : 1}
                    onClick={() => selectLayout(row, item)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" || event.key === " ") {
                        event.preventDefault();
                        selectLayout(row, item);
                      }
                    }}
                  >
                    <title>{describeLayout(row)}</title>
                    <rect
                      x="-2"
                      y="-1.5"
                      width={item.width + 4}
                      height={item.height + 2}
                      fill="transparent"
                    />
                    <rect
                      x="0"
                      y="0.5"
                      width={item.badge}
                      height="11"
                      rx="3"
                      fill={leanFill(lean)}
                      stroke={leanInk(lean)}
                      strokeWidth="1"
                    />
                    <text
                      x={item.badge / 2}
                      y="8.8"
                      textAnchor="middle"
                      fontSize="7.5"
                      fontWeight="800"
                      fill={leanText(lean)}
                    >
                      {row.letter}
                    </text>
                    <text
                      x={textX}
                      y="8.5"
                      fontSize="9"
                      fontWeight="800"
                      fill={leanText(lean)}
                      stroke="#ffffff"
                      strokeWidth="3"
                      strokeLinejoin="round"
                      paintOrder="stroke"
                    >
                      {item.lines.map((text, index) => (
                        <tspan key={index} x={textX} dy={index ? NAME_LINE : 0}>
                          {text}
                        </tspan>
                      ))}
                    </text>
                    {item.shown > 0 && (
                      <g
                        data-testid="field-layout-row"
                        transform={`translate(${textX} ${rowY})`}
                      >
                        <rect
                          x="-1.5"
                          y="-1.5"
                          width={item.rowWidth + 3}
                          height={item.box + 3}
                          rx="1.5"
                          fill="#ffffff"
                          fillOpacity=".9"
                        />
                        {Array.from({ length: item.shown }, (_, column) => {
                          const value = column === row.layout?.valueColumn;
                          return (
                            <rect
                              key={column}
                              data-value-column={value || undefined}
                              x={column * (item.box + 1)}
                              y="0"
                              width={item.box}
                              height={item.box}
                              rx=".8"
                              fill={value ? leanText(lean) : "#ffffff"}
                              stroke={value ? leanText(lean) : "#b8c0c9"}
                              strokeWidth=".7"
                            />
                          );
                        })}
                      </g>
                    )}
                    <text
                      x={textX + (item.rowWidth ? item.rowWidth + 5 : 0)}
                      y={rowY + Math.max(item.box, 5) - 0.5}
                      fontSize="7"
                      fill={MUTED}
                      stroke="#ffffff"
                      strokeWidth="2.5"
                      strokeLinejoin="round"
                      paintOrder="stroke"
                    >
                      {item.counts}
                    </text>
                  </g>
                );
              })}
            </g>

            <g data-testid="field-points">
              {(threadFocus
                ? [...shownPlaced].sort((a, b) => layer(a) - layer(b))
                : shownPlaced
              ).map((item) => {
                const node = item.node,
                  state = caseBoundaryState(working, node.case_id),
                  caseItem = cases.get(node.case_id);
                const teaching =
                  state.teachingLabel === "positive_example"
                    ? "supporting example"
                    : state.teachingLabel === "counterexample"
                      ? "counterexample"
                      : "no teaching role";
                const selected = selectedIds.has(node.case_id);
                const primary = node.case_id === selectedCaseId;
                const r = item.teacher ? radius + 2.5 : radius;
                const order = inference.nodes.indexOf(node);
                const bold = node.case_id === threadFocus;
                const joinedBy = joined.get(node.case_id);
                const joinColour =
                  joinedBy === "counter"
                    ? proposalColor.likely_exclude
                    : proposalColor.likely_include;
                const dimmed = highlightActive
                  ? !lit(node.case_id) && !joinedBy
                  : groupSelection && !selected;
                const tabbable =
                  everyTabbable ||
                  primary ||
                  firstOfSuggestion.has(node.case_id);
                const show = (event: { currentTarget: SVGGElement }) => {
                  const own = event.currentTarget.getBoundingClientRect(),
                    frame = containerRef.current?.getBoundingClientRect();
                  setHovered({
                    id: node.case_id,
                    x: own.left - (frame?.left ?? 0) + own.width / 2,
                    y: own.top - (frame?.top ?? 0),
                  });
                  onHoverCase?.(node.case_id);
                };
                const hide = () => {
                  setHovered(null);
                  onHoverCase?.(null);
                };
                return (
                  <g
                    key={node.case_id}
                    role="button"
                    data-testid={`spectrum-case-${node.case_id}`}
                    data-case-id={node.case_id}
                    data-suggestion={node.suggestion}
                    data-authorization={state.membership}
                    data-teaching={state.teachingLabel ?? "none"}
                    data-seed={node.case_id === seedId || undefined}
                    data-preview-changed={
                      previewChangedIds?.has(node.case_id) ?? false
                    }
                    data-reach={item.reach}
                    data-joined={joinedBy}
                    data-differs={outliers.has(node.case_id) || undefined}
                    data-differs-handled={
                      outliers.has(node.case_id)
                        ? handled(node.case_id)
                        : undefined
                    }
                    aria-label={`Inspect ${caseItem?.surface_value ?? node.case_id}; human ${humanWord[state.membership]}; ${teaching}; machine ${node.suggestion.replaceAll("_", " ")}`}
                    aria-pressed={selected}
                    tabIndex={tabbable ? 0 : -1}
                    transform={`translate(${item.x} ${item.y})`}
                    opacity={
                      (dimmed ? 0.16 : 1) *
                      (nodeMotion.entering.has(node.case_id)
                        ? nodeMotion.progress
                        : 1)
                    }
                    className="cursor-pointer outline-none focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-sky-500"
                    onMouseEnter={show}
                    onFocus={show}
                    onMouseLeave={hide}
                    onBlur={hide}
                    onClick={() => onCaseSelect(node.case_id)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" || event.key === " ") {
                        event.preventDefault();
                        onCaseSelect(node.case_id);
                      }
                      if (
                        event.key === "ArrowRight" ||
                        event.key === "ArrowDown"
                      ) {
                        const next = inference.nodes[order + 1];
                        if (next) onCaseSelect(next.case_id);
                      }
                      if (
                        event.key === "ArrowLeft" ||
                        event.key === "ArrowUp"
                      ) {
                        const previous = inference.nodes[order - 1];
                        if (previous) onCaseSelect(previous.case_id);
                      }
                    }}
                  >
                    <circle
                      r={
                        item.teacher
                          ? Math.max(item.hit ?? 12, r + 2)
                          : (item.hit ?? 12)
                      }
                      fill="transparent"
                    />
                    {selected && (
                      <circle
                        data-testid={`field-selected-${node.case_id}`}
                        r={r + 4.4}
                        fill={selection}
                        fillOpacity=".12"
                        stroke={selection}
                        strokeWidth={primary ? 1.5 : 1}
                        strokeOpacity={primary ? 1 : 0.75}
                      />
                    )}
                    {primary && !selected && (
                      <circle
                        r={r + 4.6}
                        fill="none"
                        stroke={selection}
                        strokeWidth="1.1"
                      />
                    )}
                    {joinedBy && (
                      <circle
                        data-testid={`field-joined-${node.case_id}`}
                        r={r + 3.2}
                        fill={joinColour}
                        fillOpacity=".08"
                        stroke={joinColour}
                        strokeWidth="1"
                        strokeOpacity=".6"
                        pointerEvents="none"
                      />
                    )}
                    {bold && (
                      <circle
                        data-testid={`field-emphasis-${node.case_id}`}
                        r={r + 3.6}
                        fill={hoverFocus}
                        fillOpacity=".1"
                        stroke={hoverFocus}
                        strokeWidth="2.2"
                        pointerEvents="none"
                      />
                    )}
                    <circle r={r + 1.8} fill={SURFACE} />
                    {ringFor(node, r + 0.9, bold ? 2 : 1)}
                    {glyphCore(r, state.membership)}
                    {node.case_id === seedId && state.teachingLabel && (
                      <g data-testid="field-seed-marker" pointerEvents="none">
                        <circle
                          r={r + 3.1}
                          fill="none"
                          stroke={INK}
                          strokeWidth=".9"
                          strokeDasharray="2.2 1.6"
                        />
                        <text
                          x={r + 4.5}
                          y={-r - 2.5}
                          fontSize="7.5"
                          fontWeight="700"
                          fill={INK}
                          stroke="#ffffff"
                          strokeWidth="2.5"
                          strokeLinejoin="round"
                          paintOrder="stroke"
                        >
                          seed
                        </text>
                      </g>
                    )}
                    {previewChangedIds?.has(node.case_id) && (
                      <circle
                        r={r + 3.6}
                        fill="none"
                        stroke={attention}
                        strokeWidth="1.2"
                      />
                    )}
                    {outliers.has(node.case_id) &&
                      (handled(node.case_id) ? (
                        <circle
                          data-testid={`field-differs-${node.case_id}`}
                          cx={r * 0.85}
                          cy={-r * 0.85}
                          r={2.1}
                          fill="#ffffff"
                          stroke={DIFFERS}
                          strokeWidth="1.1"
                          pointerEvents="none"
                        />
                      ) : (
                        <circle
                          data-testid={`field-differs-${node.case_id}`}
                          cx={r * 0.85}
                          cy={-r * 0.85}
                          r={2.3}
                          fill={DIFFERS}
                          stroke="#ffffff"
                          strokeWidth=".9"
                          pointerEvents="none"
                        />
                      ))}
                  </g>
                );
              })}
            </g>
          </g>
        </g>

        <g
          data-testid="field-legend"
          transform={`translate(10 ${plotHeight + 9})`}
          fontSize="11"
          fill={INK_2}
        >
          {/* Change / Review / Keep are keyed by the clickable counts above the field. */}
          {mode === "bipolar" && (
            <g transform={`translate(0 ${leanBeside ? 0 : 51})`}>
              <title>
                Ring colours show the machine's share of Change and Keep
                support.
              </title>
              <path
                d={
                  arc()({
                    innerRadius: 3.3,
                    outerRadius: 5.5,
                    startAngle: 0,
                    endAngle: Math.PI * 1.2,
                  }) ?? ""
                }
                transform="translate(6 0)"
                fill={proposalColor.likely_include}
              />
              <path
                d={
                  arc()({
                    innerRadius: 3.3,
                    outerRadius: 5.5,
                    startAngle: Math.PI * 1.2,
                    endAngle: Math.PI * 2,
                  }) ?? ""
                }
                transform="translate(6 0)"
                fill={proposalColor.likely_exclude}
              />
              <text x="16" y="4">
                Support share
              </text>
            </g>
          )}
          <g
            transform={`translate(${leanBeside && mode === "bipolar" ? 120 : 0} 0)`}
          >
            <title>
              Thicker paths mean more cells rely on the same evidence.
            </title>
            <line
              x1="0"
              x2="14"
              y1="0"
              y2="0"
              stroke={evidencePath}
              strokeWidth="2.5"
            />
            <text x="19" y="4">
              Path width = cells
            </text>
          </g>
          {outliers.size > 0 && (
            <g
              transform={`translate(${leanBeside ? (mode === "bipolar" ? 310 : 190) : 135} 0)`}
            >
              <title>
                {handledCount} of {outliers.size} possible errors handled;
                filled marks still need review, outlined marks are handled.
              </title>
              <circle cx="4" cy="0" r="3.3" fill={DIFFERS} />
              <circle
                cx="14"
                cy="0"
                r="3.3"
                fill="#ffffff"
                stroke={DIFFERS}
                strokeWidth="1.3"
              />
              <text data-testid="field-suspected-legend" x="22" y="4">
                Possible errors · {handledCount}/{outliers.size} handled
              </text>
            </g>
          )}
          <g transform="translate(0 17)">
            <g>
              <title>
                A filled centre is a human decision; an empty centre is undecided.
              </title>
              <circle cx="4" cy="0" r="3.3" fill={humanFill.included} />
              <circle
                cx="14"
                cy="0"
                r="3.3"
                fill="#ffffff"
                stroke={undecidedStroke}
                strokeWidth="1.2"
              />
              <text x="22" y="4">
                Decided / undecided
              </text>
            </g>
            {seedId && inference.positive_example_ids.includes(seedId) && <g transform="translate(155 0)">
              <title>The dashed ring marks the seed: the cell corrected in View 3.</title>
              <circle cx="4" cy="0" r="3.6" fill="none" stroke={INK} strokeWidth=".9" strokeDasharray="2.2 1.6" />
              <text x="12" y="4">Seed</text>
            </g>}
            {(previewChangedIds?.size ?? 0) > 0 && <g data-testid="field-changed-legend" transform="translate(210 0)">
              <title>The outlined ring marks cells whose proposed status changed after the last teaching or scope change.</title>
              <circle cx="5" cy="0" r="2.6" fill="#ffffff" stroke={undecidedStroke} strokeWidth="1" />
              <circle cx="5" cy="0" r="5" fill="none" stroke={attention} strokeWidth="1.2" />
              <text x="14" y="4">Changed status</text>
            </g>}
          </g>
        </g>
        {mode !== "untaught" &&
          <LeanLegend
            x0={leanBeside ? width - 10 - LEAN_LEGEND_W : 10}
            y0={leanBeside ? 6 : plotHeight + (mode === "bipolar" ? 73 : 56)}
            rows={rows}
            leans={leans}
            leanSpan={leanSpan}
            leanEnds={leanEnds}
            leanExplain={leanExplain}
            gradientId={`${clipId}-lean`}
          />}
      </svg>

      {mode !== "untaught" && (
        <>
          <Tooltip
            arrow
            placement="bottom-start"
            title={
              <div className="text-[11px] leading-snug">
                <p className="m-0">{captionPlain}</p>
                {gateLines.map((line) => (
                  <p
                    key={line.kind}
                    className="m-0 mt-1 flex items-center gap-1.5"
                  >
                    <span
                      aria-hidden="true"
                      className="inline-block h-[2px] w-3 shrink-0"
                      style={{
                        background:
                          line.kind === "supporting"
                            ? proposalColor.likely_include
                            : proposalColor.likely_exclude,
                      }}
                    />
                    {line.text}
                  </p>
                ))}
              </div>
            }
          >
            <button
              type="button"
              data-testid="field-caption-info"
              aria-label="How to read the evidence field"
              className="absolute left-2 top-1.5 z-10 grid h-5 w-5 cursor-help place-items-center rounded-full border border-slate-200/80 bg-white/95 text-slate-400 hover:text-slate-600"
            >
              <Info size={13} />
            </button>
          </Tooltip>
          <span data-testid="field-caption" className="sr-only">
            {[captionPlain, ...gateLines.map((line) => line.text)].join(". ")}
          </span>
        </>
      )}

      {tooltip &&
        hovered &&
        (() => {
          // A compact chart, one bar per gate the machine applies: each value on a 0-1 track with a
          // tick at its gate, full colour when it passes and pale when it does not.
          const agreement = neighbourhoodAgreement(tooltip.node, inference);
          type Bar = {
            key: string;
            label: string;
            value: number | null;
            color: string;
            gates: Array<{ at: number; color: string; above: boolean }>;
            text?: string;
          };
          const bars: Bar[] = [
            ...(mode !== "counter"
              ? [
                  {
                    key: "connection-s",
                    label: mode === "bipolar" ? "Link to ✓" : "Connection",
                    value:
                      tooltip.node.positive_connection > 0
                        ? tooltip.node.positive_connection
                        : null,
                    color: proposalColor.likely_include,
                    gates:
                      gates.change !== null
                        ? [{ at: gates.change, color: INK, above: true }]
                        : [],
                    text:
                      tooltip.node.positive_connection > 0
                        ? undefined
                        : "no path",
                  },
                ]
              : []),
            ...(mode !== "supporting"
              ? [
                  {
                    key: "connection-c",
                    label: mode === "bipolar" ? "Link to ✗" : "Connection",
                    value:
                      tooltip.node.negative_connection > 0
                        ? tooltip.node.negative_connection
                        : null,
                    color: proposalColor.likely_exclude,
                    gates:
                      gates.keep !== null
                        ? [{ at: gates.keep, color: INK, above: true }]
                        : [],
                    text:
                      tooltip.node.negative_connection > 0
                        ? undefined
                        : "no path",
                  },
                ]
              : []),
            ...(learned
              ? [
                  {
                    key: "share",
                    label: "Model similarity score",
                    value: tooltip.node.include_support,
                    color: proposalColor.likely_include,
                    gates: [
                      ...(learnedGate("supporting") !== null
                        ? [
                            {
                              at: learnedGate("supporting")!,
                              color: proposalColor.likely_include,
                              above: true,
                            },
                          ]
                        : []),
                      ...(learnedGate("counter") !== null
                        ? [
                            {
                              at: learnedGate("counter")!,
                              color: proposalColor.likely_exclude,
                              above: false,
                            },
                          ]
                        : []),
                    ],
                  },
                ]
              : tooltip.share !== null
                ? [
                    {
                      key: "share",
                      label: "Model similarity score",
                      value: tooltip.share,
                      color: proposalColor.likely_include,
                      gates: [],
                    },
                  ]
                : []),
            ...(agreement.value !== null
              ? [
                  {
                    key: "agreement",
                    label: "Agreement",
                    value: agreement.value,
                    color: AGREEMENT,
                    gates:
                      agreement.gate !== null
                        ? [{ at: agreement.gate, color: INK, above: true }]
                        : [],
                  },
                ]
              : []),
          ];
          const passes = (bar: Bar) =>
            bar.value !== null &&
            bar.gates.every((gate) =>
              gate.above ? bar.value! >= gate.at : true,
            );
          const state = tooltip.state;
          return (
            <div
              role="tooltip"
              data-testid="field-tooltip"
              className="pointer-events-none absolute z-20 w-[196px] rounded-lg border border-black/10 bg-white px-2 py-1.5 text-[9px] leading-tight text-[#52514e] shadow-[0_6px_18px_rgba(15,23,42,.14)]"
              style={{
                left: Math.max(4, Math.min(width - 202, hovered.x - 98)),
                ...(hovered.y > plotHeight / 2
                  ? { bottom: height - hovered.y + 10 }
                  : { top: hovered.y + 24 }),
              }}
            >
              <p className="m-0 flex min-w-0 items-baseline justify-between gap-1.5">
                <span className="truncate text-[10.5px] font-bold text-[#0b0b0b]">
                  {tooltip.item?.surface_value ?? tooltip.node.case_id}
                </span>
                <span className="shrink-0 truncate text-[8.5px] text-slate-400">
                  row {tooltip.item?.row_index ?? "?"}
                  {rowValues(tooltip.item)[0]
                    ? ` · ${rowValues(tooltip.item)[0]}`
                    : ""}
                </span>
              </p>
              {outliers.get(tooltip.node.case_id) &&
                (() => {
                  const odd = outliers.get(tooltip.node.case_id)!;
                  return (
                    <p
                      data-testid="field-tooltip-differs"
                      className="m-0 mt-0.5 text-[8.5px] leading-tight"
                      style={{ color: DIFFERS }}
                    >
                      <b>
                        Suspected error
                        {handled(tooltip.node.case_id) ? " · handled" : ""}:
                      </b>{" "}
                      linked to <b>{odd.label}</b>, but its{" "}
                      {odd.basis === "column" ? "table column" : "table family"}{" "}
                      is mostly <b>{odd.majorityLabel}</b> ({odd.majorityCount}{" "}
                      of {odd.total})
                    </p>
                  );
                })()}
              <div
                className="mt-1 grid gap-[3px]"
                data-testid="field-tooltip-bars"
              >
                {bars.map((bar) => (
                  <div
                    key={bar.key}
                    data-bar={bar.key}
                    data-passes={passes(bar)}
                    className="grid grid-cols-[76px_minmax(0,1fr)_24px] items-center gap-1"
                  >
                    {/* Labels wrap rather than truncate ("Model similarity score"). */}
                    <span className="whitespace-normal leading-tight text-slate-500">
                      {bar.label}
                    </span>
                    <span className="relative h-[6px] rounded-full bg-slate-100">
                      {bar.value !== null && (
                        <span
                          className="absolute inset-y-0 left-0 rounded-full"
                          style={{
                            width: `${Math.max(3, bar.value * 100)}%`,
                            background: bar.color,
                            opacity: passes(bar) ? 1 : 0.4,
                          }}
                        />
                      )}
                      {bar.gates.map((gate) => (
                        <span
                          key={gate.at}
                          className="absolute -inset-y-[2px] w-[1.5px]"
                          style={{
                            left: `calc(${gate.at * 100}% - 0.75px)`,
                            background: gate.color,
                          }}
                        />
                      ))}
                    </span>
                    <span className="text-right font-semibold tabular-nums text-[#0b0b0b]">
                      {bar.value !== null ? fmt(bar.value) : (bar.text ?? "–")}
                    </span>
                  </div>
                ))}
              </div>
              <p className="m-0 mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[8.5px] [&>span]:whitespace-nowrap">
                <span className="inline-flex items-center gap-1">
                  <span
                    aria-hidden="true"
                    className="h-2 w-2 rounded-full border-[1.5px] bg-white"
                    style={{
                      borderColor: proposalColor[tooltip.node.suggestion],
                    }}
                  />
                  <strong className="text-[#0b0b0b]">
                    Machine {proposalWord[tooltip.node.suggestion]}
                  </strong>
                </span>
                <span className="inline-flex items-center gap-1">
                  <span
                    aria-hidden="true"
                    className="h-2 w-2 rounded-full"
                    style={
                      state.membership === "undecided"
                        ? { border: `1px solid ${undecidedStroke}` }
                        : { background: humanFill[state.membership] }
                    }
                  />
                  Human {humanWord[state.membership]}
                  {state.teachingLabel
                    ? ` · ${state.teachingLabel === "positive_example" ? "supporting" : "counter"}`
                    : ""}
                </span>
              </p>
              <span className="sr-only">{tooltip.node.reason}</span>
            </div>
          );
        })()}

      {card && cardCounts && (
        <div
          data-testid="field-selection-card"
          role="dialog"
          aria-label={`Selection: ${card.label}`}
          className="absolute z-30 w-[208px] rounded-lg border border-black/10 bg-white p-2 text-[10px] text-[#52514e] shadow-[0_8px_22px_rgba(15,23,42,.16)]"
          style={{
            left: Math.max(4, Math.min(width - 214, card.x + 8)),
            top: Math.max(4, Math.min(plotHeight - 112, card.y - 8)),
          }}
        >
          <div className="flex items-start justify-between gap-1">
            <p className="m-0 font-bold text-[#0b0b0b]">{card.label}</p>
            <button
              type="button"
              aria-label="Close selection"
              className="leading-none text-slate-400 hover:text-slate-700"
              onClick={() => setCard(null)}
            >
              <X size={14} />
            </button>
          </div>
          <div
            className="mt-1 flex h-[6px] overflow-hidden rounded-full bg-slate-100"
            aria-hidden="true"
          >
            {cardCounts.machine.map((count, index) =>
              count ? (
                <span
                  key={index}
                  className="h-full border-r-2 border-white last:border-r-0"
                  style={{
                    width: `${(count / Math.max(1, card.ids.length)) * 100}%`,
                    background: proposalColor[suggestions[index]],
                  }}
                />
              ) : null,
            )}
          </div>
          <p className="m-0 mt-1">
            Machine: {cardCounts.machine[0]} change · {cardCounts.machine[1]}{" "}
            review · {cardCounts.machine[2]} keep
          </p>
          {cardCounts.editable.length < card.ids.length && (
            <p className="m-0 text-[9px] text-slate-400">
              {card.ids.length - cardCounts.editable.length} outside the
              editable review region stay unchanged
            </p>
          )}
          <div className="mt-1.5 grid grid-cols-2 gap-1">
            {(
              [
                ["included", "Include"],
                ["excluded", "Exclude"],
              ] as const
            ).map(([membership, label]) => (
              <button
                key={membership}
                type="button"
                disabled={
                  decisionsDisabled || !cardCounts.editable.length || !onDecide
                }
                onClick={() => {
                  onDecide?.(cardCounts.editable, membership);
                  setCard(null);
                }}
                className="rounded-md border border-slate-200 px-1 py-0.5 text-[9.5px] font-semibold text-[#0b0b0b] hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
              >
                {label} {cardCounts.editable.length}
              </button>
            ))}
          </div>
          <p className="m-0 mt-1 text-[8.5px] text-slate-400">
            Explicit human decisions. Accepting machine proposals still goes
            through Approve Scope.
          </p>
        </div>
      )}
    </div>
  );
}

// ── LeanLegend.tsx ────────────────────────────────────────────────────────────────────────────
/**
 * Petal-colour legend: the lean colour bar between its two end words, with each layout's letter
 * badge placed at its own value (badges that would overlap are stacked side by side).
 */
export function LeanLegend({
  x0,
  y0,
  rows,
  leans,
  leanSpan,
  leanEnds,
  leanExplain,
  gradientId,
}: {
  x0: number;
  y0: number;
  rows: ContextRow[];
  leans: number[];
  leanSpan: number[];
  leanEnds: string[];
  leanExplain: string;
  /** Id of the lean gradient defined in the field's <defs>. */
  gradientId: string;
}) {
  // "Petals", then the low-end word ("Review" is the longest), then the bar.
  const barX = x0 + 72,
    barW = 92,
    badge = 11;
  const at = (lean: number) =>
    barX +
    Math.max(
      0,
      Math.min(1, (lean - leanSpan[0]) / (leanSpan[1] - leanSpan[0])),
    ) *
      barW;
  const marks: Array<{ x: number; rows: number[] }> = [];
  for (const index of rows
    .map((_, i) => i)
    .sort((a, b) => at(leans[a]) - at(leans[b]) || a - b)) {
    const x = at(leans[index]),
      last = marks[marks.length - 1];
    if (last && x - last.x < badge * (last.rows.length + 1) * 0.6)
      last.rows.push(index);
    else marks.push({ x, rows: [index] });
  }
  return (
    <g
      data-testid="field-lean-legend"
      fontSize="10"
      fill={INK_2}
      pointerEvents="none"
    >
      <title>{leanExplain}</title>
      <text x={x0} y={y0 + 9} fontWeight="700" fill={INK}>
        Petals
      </text>
      <text x={barX - 4} y={y0 + 9} textAnchor="end">
        {leanEnds[0]}
      </text>
      <rect
        x={barX}
        y={y0}
        width={barW}
        height="10"
        rx="2.5"
        fill={`url(#${gradientId})`}
        stroke={GATE_RING}
        strokeWidth=".6"
      />
      <text x={barX + barW + 4} y={y0 + 9}>
        {leanEnds[1]}
      </text>
      {marks.map((mark) => {
        const w = mark.rows.length * (badge + 1) - 1;
        const left = Math.max(
          barX - 4,
          Math.min(barX + barW + 4 - w, mark.x - w / 2),
        );
        return (
          <g key={mark.rows.join("-")} data-testid="field-lean-mark">
            <path d={`M${mark.x},${y0 + 10.5}l-2,2.5h4z`} fill={INK_2} />
            {mark.rows.map((index, k) => (
              <g
                key={index}
                transform={`translate(${left + k * (badge + 1)} ${y0 + 14})`}
              >
                <rect
                  width={badge}
                  height={badge}
                  rx="2"
                  fill={leanFill(leans[index])}
                  stroke={leanInk(leans[index])}
                  strokeWidth=".8"
                />
                <text
                  x={badge / 2}
                  y="8.5"
                  textAnchor="middle"
                  fontSize="8"
                  fontWeight="800"
                  fill={leanText(leans[index])}
                >
                  {rows[index].letter}
                </text>
              </g>
            ))}
          </g>
        );
      })}
    </g>
  );
}
