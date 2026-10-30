import { Tooltip } from "@mui/material";
import { labelKey, labelText } from "../../governance/decisionForm";
import { useGovernance } from "../../governance/context";
import { OUTCOME } from "../../governance/outcomeStatus";
import type { PlanOutcome } from "../../types";
import { cx, scrollThin } from "../../styles/boundaryUi";

function StatusChip({ outcome, testId }: { outcome?: PlanOutcome; testId?: string }) {
  if (!outcome) return <span className="text-[9px] text-slate-400">—</span>;
  const style = OUTCOME[outcome.status];
  return <Tooltip title={`${style.help} ${outcome.reason}`} arrow>
    <span data-testid={testId ?? `plan-status-${outcome.occurrence_id}`} data-status={outcome.status} className="inline-flex shrink-0 items-center gap-1 rounded border px-1 text-[9px] font-semibold" style={{ borderColor: style.color, color: style.color }}>
      <span className="h-1.5 w-1.5 rounded-full" style={{ background: style.color }} aria-hidden="true" />{style.label}
    </span>
  </Tooltip>;
}

/**
 * View 2 for a bridged planner case: the selected mention in its source sentence, what each
 * reference and prediction says about it, and how the same text is labelled elsewhere in the
 * case, with each occurrence's planned outcome. Read-only: decisions are made in View 3.
 */
export function ReferenceEvidenceStrip() {
  const governance = useGovernance();
  if (!governance) return null;
  const { caseData, plan, selectedOccurrenceId, selectOccurrence } = governance;
  if (!caseData) return <div className="px-3 py-2 text-[10px] text-slate-500">Loading reference evidence…</div>;
  const occurrence = caseData.occurrences.find((item) => item.id === selectedOccurrenceId);
  if (!occurrence) return null;
  const outcomes = new Map((plan?.outcomes ?? []).map((outcome) => [outcome.occurrence_id, outcome]));
  const working = caseData.working_reference;
  const current = occurrence.references[working];
  const others = Object.keys(caseData.references).filter((name) => name !== working);
  const rows = [
    ...Object.keys(caseData.references).map((name) => ({ source: name, kind: name === working ? "working annotation" : "reference", label: occurrence.references[name], score: null as number | null })),
    ...occurrence.predictions.map((prediction) => ({ source: prediction.source, kind: "AI prediction", label: prediction.label, score: prediction.score })),
  ];
  return (
    <div data-testid="reference-evidence" className={cx("min-h-0 overflow-auto border-b border-slate-200 px-2.5 py-1.5", scrollThin)}>
      <p className="m-0 text-[9px] font-semibold text-slate-500">{occurrence.document_title || occurrence.document_id} · {occurrence.id}</p>
      <p data-testid="reference-source-sentence" className="m-0 mt-0.5 line-clamp-3 text-[11px] leading-snug text-slate-700" title={`${occurrence.context.left ?? ""}${occurrence.surface}${occurrence.context.right ?? ""}`}>
        …{occurrence.context.left}<mark className="rounded-sm bg-[#cfe5f6] px-0.5 font-bold text-[#0b4a7a]">{occurrence.surface}</mark>{occurrence.context.right}…
      </p>
      <table className="mt-1 w-full border-collapse text-[10px]" aria-label="Labels for this mention">
        <tbody>
          {rows.map((row) => {
            const differs = labelKey(row.label) !== labelKey(current);
            return <tr key={`${row.kind}:${row.source}`} data-testid={`reference-label-${row.source}`} data-disagrees={differs || undefined} className="border-b border-slate-100">
              <th scope="row" className="w-[34%] py-0.5 pr-1 text-left font-semibold text-slate-600">{row.source}<span className="ml-1 font-normal text-slate-400">{row.kind}</span></th>
              <td className={cx("py-0.5", differs ? "font-semibold text-[#6b5004]" : "text-slate-700")}>{labelText(row.label)}{row.score !== null && row.score !== undefined && <span className="ml-1 text-slate-400">score {row.score.toFixed(2)}</span>}</td>
              <td className="w-[60px] py-0.5 text-right text-[9px] text-slate-400">{row.kind === "working annotation" ? "under repair" : differs ? "disagrees" : "agrees"}</td>
            </tr>;
          })}
        </tbody>
      </table>
      <div className="mt-1 flex items-center gap-1.5 text-[10px]"><span className="font-semibold text-slate-600">{governance.previewing ? "Preview (not saved)" : "Saved plan"}</span><StatusChip outcome={outcomes.get(occurrence.id)} testId="selected-plan-status" /><span className="truncate text-slate-500">{outcomes.get(occurrence.id)?.reason}</span></div>
      <p className="m-0 mt-1.5 text-[9px] font-bold text-slate-600">“{occurrence.surface}” in this case · {caseData.occurrences.length} mentions</p>
      <table className="w-full border-collapse text-[9.5px]" aria-label="The same text in this case">
        <thead><tr className="text-left text-slate-400"><th className="font-semibold">Mention</th><th className="font-semibold">{working}</th>{others.map((name) => <th key={name} className="font-semibold">{name}</th>)}<th className="text-right font-semibold">Plan</th></tr></thead>
        <tbody>
          {caseData.occurrences.map((item) => {
            const selected = item.id === occurrence.id;
            return <tr key={item.id} data-testid={`reference-occurrence-${item.id}`} aria-current={selected || undefined} className={cx("cursor-pointer border-t border-slate-100 hover:bg-slate-50", selected && "bg-[#f0f7fc]")} onClick={() => selectOccurrence(item.id)}>
              <td className="py-0.5 pr-1"><button type="button" className="text-left font-semibold text-[#155d8d]" onClick={(event) => { event.stopPropagation(); selectOccurrence(item.id); }}>{item.id.split(":").slice(1).join(":")}</button></td>
              <td className="py-0.5 pr-1 text-slate-600">{labelText(item.references[working])}</td>
              {others.map((name) => <td key={name} className={cx("py-0.5 pr-1", labelKey(item.references[name]) !== labelKey(item.references[working]) ? "font-semibold text-[#6b5004]" : "text-slate-600")}>{labelText(item.references[name])}</td>)}
              <td className="py-0.5 text-right"><StatusChip outcome={outcomes.get(item.id)} /></td>
            </tr>;
          })}
        </tbody>
      </table>
    </div>
  );
}
