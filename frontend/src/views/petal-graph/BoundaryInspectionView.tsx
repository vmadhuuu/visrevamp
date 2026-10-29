import { Tooltip } from "@mui/material";
import { useEffect, useMemo, useState } from "react";
import type {
  AnnotationCase,
  BoundaryCorrection,
  BoundaryInference,
  BoundaryMembershipDecision,
  BoundaryTeachingWitness,
} from "../../types";
import type { WorkingBoundary } from "../../state/boundaryState";
import { caseBoundaryState } from "../../state/boundaryState";
import {
  proposalLabel,
  witnessContext,
} from "../../features/repair-boundary/boundarySpectrum";
import {
  cx,
  labelText,
  panelSurface,
} from "../../styles/boundaryUi";
import {
  contextRows,
  proposalColor,
  proposalWord,
} from "./layout/evidenceField";
import { humanColor, undecidedStroke } from "../../styles/semanticColors";
import { EvidenceField } from "./evidence-field/EvidenceField";

import { BoundaryViewHeader } from "../../components/BoundaryViewHeader";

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
