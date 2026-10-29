import {
  ChevronRight,
  CircleCheck,
  CircleAlert,
  Info,
  RefreshCw,
  RotateCcw,
  CircleMinus,
  ThumbsDown,
  ThumbsUp,
} from "lucide-react";
import {
  Button,
  CircularProgress,
  IconButton,
  Dialog,
  DialogContent,
  Tooltip,
} from "@mui/material";
import { useState } from "react";
import type {
  AnnotationCase,
  BoundaryMembershipDecision,
  BoundaryInference,
  BoundaryProposal,
  BoundaryProposalSuggestion,
  BoundaryTeachingLabel,
  ProvisionalPattern,
  RepairBoundary,
} from "../../types";
import type {
  CaseBoundaryState,
  WorkingBoundary,
} from "../../state/boundaryState";
import {
  cx,
  emphasisText,
  labelText,
  microLabel,
} from "../../styles/boundaryUi";
import { patternEvidenceLabels } from "./logic/patternEvidence";
import { caseBoundaryState } from "../../state/boundaryState";
import { BoundaryViewHeader } from "../../components/BoundaryViewHeader";
import { OccurrenceHex } from "./OccurrenceHex";
import type { BoundaryTeachingController } from "./hooks/useBoundaryTeaching";

type BoundaryCounts = {
  included: number;
  excluded: number;
  deferred: number;
  undecided: number;
  positiveExamples: number;
  counterexamples: number;
};

type Props = {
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
}: Props) {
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
