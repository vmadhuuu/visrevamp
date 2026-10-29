import { Button, CircularProgress } from "@mui/material";
import { X } from "lucide-react";
import type { BoundaryTeachingController } from "../views/petal-graph/hooks/useBoundaryTeaching";
import type { BoundaryTeachingLabel } from "../types";

export function TeachNextPanel({ teaching, selectedCaseId, readOnly, onTeach, showTrigger=true }: {
  showTrigger?: boolean;
  teaching: BoundaryTeachingController;
  selectedCaseId: string | null;
  readOnly: boolean;
  onTeach: (caseId: string, label: BoundaryTeachingLabel) => void;
}) {
  const recommendation = teaching.query?.recommendation;
  const inspecting = Boolean(recommendation && recommendation.case_id === selectedCaseId);
  return <div data-testid="teach-next-panel" className=" border-b border-slate-200 bg-slate-50/60 px-2 py-1.5 text-[10px] leading-snug text-slate-600">
    {showTrigger&&<div className="flex items-center justify-between gap-2">
      <span>Optional: clarify a difficult boundary.</span>
      <Button size="small" variant="contained" disableElevation disabled={!teaching.canRequest} onClick={teaching.request} className="!min-w-[84px] !shrink-0 !text-[10px]">
        {teaching.pending ? <CircularProgress size={12} /> : "Teach Next"}
      </Button>
    </div>}
    {teaching.error && <p role="alert" className="m-0 mt-1">Could not choose a teaching case. Refresh the boundary evidence and retry.</p>}
    {teaching.query && !recommendation && <p role="status" className="m-0 mt-1">{teaching.query.message}</p>}
    {inspecting && recommendation && <>
      <div className="mt-1 flex items-start justify-between gap-1"><p data-testid="teach-next-reason" className="m-0 font-semibold text-slate-700">{recommendation.reason}.</p>{teaching.preview && <button type="button" aria-label="Close teaching preview" className="shrink-0 px-0.5 text-slate-500" onClick={teaching.closePreview}><X size={13} /></button>}</div>
      {teaching.query?.authorized_fallback && <p className="m-0">No informative undecided case was available. Teaching will preserve this case's authorization.</p>}
      {!teaching.preview && !teaching.previewError && <p role="status" className="m-0 mt-1">Computing both teaching alternatives…</p>}
      {teaching.previewError && <div role="alert">Preview could not be loaded. <button className="underline" onClick={teaching.retryPreview}>Retry preview</button></div>}
      {teaching.preview && <>
        <p className="m-0 mt-1 text-[9px]">Temporary proposal only. Outline marks category changes in View 5; authorization stays unchanged.</p>
        <div className="mt-1 grid grid-cols-2 gap-1">
          {(["supporting", "counterexample"] as const).map(alternative => {
            const outcome = teaching.preview![alternative];
            const supporting = alternative === "supporting";
            return <div key={alternative} data-testid={`teaching-preview-${alternative}`} className="min-w-0 rounded border border-slate-200 bg-white p-1">
              <button type="button" aria-pressed={teaching.alternative === alternative} className="w-full text-left font-semibold underline decoration-dotted" onClick={() => teaching.showAlternative(teaching.alternative === alternative ? null : alternative)}>
                If {supporting ? "supporting example" : "counterexample"}
              </button>
              <p className="m-0 mt-0.5">Move to include {outcome.transition_counts.likely_include} · exclude {outcome.transition_counts.likely_exclude}</p>
              <p className="m-0">Unresolved: {outcome.remaining_unresolved} remain · {outcome.transition_counts.unresolved} move</p>
              <p className="m-0">Changed proposals {outcome.proposals_changed}</p>
              <p className="m-0 text-[8px] text-slate-500">Totals: include {outcome.counts.likely_include} · exclude {outcome.counts.likely_exclude} · unresolved {outcome.counts.unresolved}</p>
              <Button size="small" disabled={readOnly || !teaching.canTeach(recommendation.case_id)} onClick={() => onTeach(recommendation.case_id, supporting ? "positive_example" : "counterexample")} className="!mt-1 !min-w-0 !p-0.5 !text-[9px] !leading-tight">
                Use as {supporting ? "supporting example" : "counterexample"}
              </Button>
            </div>;
          })}
        </div>
      </>}
      <details className="mt-1 text-[9px]"><summary>Query research details</summary><p className="m-0">Heuristic components, not probabilities.</p><pre className="m-0 whitespace-pre-wrap break-all">{JSON.stringify({ query: recommendation, configuration: teaching.query?.configuration, query_ms: teaching.query?.runtime_ms, preview_ms: teaching.preview?.runtime_ms }, null, 2)}</pre></details>
    </>}
  </div>;
}
