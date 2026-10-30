import { useEffect, useRef } from "react";
import { Tooltip } from "@mui/material";
import { labelKey, labelText } from "../../governance/decisionForm";
import { useGovernance } from "../../governance/context";
import { candidateLabels, evidenceRows, groupingByKey, groupingOptions, groupOf, interpretations, sourceRoles } from "../../governance/model";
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

const KIND_WORD = { working: "working annotation", reference: "reference", prediction: "AI prediction" } as const;

/**
 * View 2 for a governed region: the selected mention in its source context; what every source
 * (the working annotation, optional references, AI predictions and their candidates) says about it;
 * and how the same text is interpreted in each context group, with each mention's planned outcome.
 * Read-only: decisions are made in View 3. Works with one AI source and no reference.
 */
export function ReferenceEvidenceStrip() {
  const governance = useGovernance();
  const containerRef = useRef<HTMLDivElement>(null);
  const highlightKey = governance?.highlight?.ids.join("|");
  // A pattern (View 1) or petal (View 4) chosen elsewhere: bring its mentions into view here.
  useEffect(() => {
    if (highlightKey) containerRef.current?.querySelector("[data-highlighted]")?.scrollIntoView?.({ block: "nearest" });
  }, [highlightKey]);
  if (!governance) return null;
  const { caseData, plan, selectedOccurrenceId, selectOccurrence, groupingKey, setGroupingKey, highlight } = governance;
  if (!caseData) return <div className="px-3 py-2 text-[10px] text-slate-500">Loading reference evidence…</div>;
  const occurrence = caseData.occurrences.find((item) => item.id === selectedOccurrenceId);
  if (!occurrence) return null;
  const outcomes = new Map((plan?.outcomes ?? []).map((outcome) => [outcome.occurrence_id, outcome]));
  const working = caseData.working_reference;
  const roles = sourceRoles(caseData);
  const others = roles.filter((role) => role.kind !== "working");
  const rows = evidenceRows(caseData, occurrence);
  const candidates = candidateLabels(occurrence).filter((candidate) => !rows.some((row) => labelKey(row.label) === labelKey(candidate.label)));
  const grouping = groupingByKey(caseData, groupingKey);
  const groups = interpretations(caseData, grouping);
  const lit = new Set(highlight?.ids ?? []);
  const workingRole = roles[0];
  const group = groupOf(grouping, occurrence);
  const inDocument = caseData.occurrences.filter((item) => item.document_id === occurrence.document_id);
  const selectedOutcome = outcomes.get(occurrence.id);
  return (
    <div data-testid="reference-evidence" className="grid min-h-0 grid-rows-[minmax(0,3fr)_minmax(0,2fr)]">
      {/* Two scroll regions: the reader and its sources stay put while the cross-context list scrolls to a highlight. */}
      <div className={cx("min-h-0 overflow-auto px-3 pb-2 pt-2", scrollThin)}>
      <article data-testid="document-reader" aria-label="Source document" className="rounded-md border border-slate-200 bg-white px-3 py-2 shadow-[0_1px_2px_rgba(15,23,42,.04)]">
        <header className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
          <h3 className="m-0 min-w-0 flex-1 truncate text-[11.5px] font-semibold text-slate-800" title={occurrence.document_title}>{occurrence.document_title || occurrence.document_id}</h3>
          <StatusChip outcome={selectedOutcome} testId="selected-plan-status" />
        </header>
        <p className="m-0 text-[9.5px] text-slate-500">{occurrence.document_id} · mention {occurrence.id} · {grouping.label}: {group.label}</p>
        <p data-testid="reference-source-sentence" className="m-0 mt-1.5 text-[12.5px] leading-[1.55] text-slate-700" title={`${occurrence.context.left ?? ""}${occurrence.surface}${occurrence.context.right ?? ""}`}>
          {occurrence.context.left ? <span className="text-slate-500">…{occurrence.context.left}</span> : null}<mark className="rounded-sm bg-[#cfe5f6] px-0.5 font-semibold text-[#0b4a7a]">{occurrence.surface}</mark>{occurrence.context.right ? <span className="text-slate-500">{occurrence.context.right}…</span> : null}
        </p>
        {selectedOutcome && <p className="m-0 mt-1 text-[10px] text-slate-500">{governance.previewing ? "Preview" : "Saved plan"}: {selectedOutcome.reason}</p>}
        {inDocument.length > 1 && <div className="mt-1.5 flex flex-wrap items-center gap-1 text-[9.5px] text-slate-500" aria-label="Other mentions in this document">
          <span>In this document:</span>
          {inDocument.map((item) => <button key={item.id} type="button" aria-current={item.id === occurrence.id || undefined} onClick={() => selectOccurrence(item.id)}
            className={cx("rounded border px-1", item.id === occurrence.id ? "border-[#1f5fb0] bg-[#e5f0f9] font-semibold text-[#155d8d]" : "border-slate-200 hover:border-slate-400")}>{item.id.split(":").pop()}</button>)}
        </div>}
      </article>

      <h3 className="m-0 mt-2.5 text-[9.5px] font-bold uppercase tracking-[.06em] text-slate-500">What the sources say</h3>
      <table className="mt-0.5 w-full border-collapse text-[10px]" aria-label="What each source says about this mention">
        <tbody>
          {rows.map((row) => (
            <tr key={`${row.kind}:${row.source}`} data-testid={`reference-label-${row.source}`} data-kind={row.kind} data-disagrees={row.differs || undefined} className="border-b border-slate-100">
              <th scope="row" className="w-[34%] py-0.5 pr-1 text-left font-semibold text-slate-600">{row.source}<span className="ml-1 font-normal text-slate-400">{row.kind === "working" && row.ai ? "working annotation (AI)" : KIND_WORD[row.kind]}</span></th>
              <td className={cx("py-0.5", row.differs ? "font-semibold text-[#6b5004]" : "text-slate-700")}>{labelText(row.label)}{row.score !== null && <span className="ml-1 text-slate-400">score {row.score.toFixed(2)}</span>}</td>
              <td className="w-[60px] py-0.5 text-right text-[9px] text-slate-400">{row.kind === "working" ? "under review" : row.differs ? "disagrees" : "agrees"}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {candidates.length > 0 && <details data-testid="reference-candidates" className="mt-0.5 text-[9.5px] text-slate-600">
        <summary className="cursor-pointer text-slate-500">{candidates.length} more AI {candidates.length === 1 ? "candidate" : "candidates"} (uncalibrated scores)</summary>
        <ul className="m-0 list-none p-0">{candidates.slice(0, 8).map((candidate) => <li key={labelKey(candidate.label)}>{labelText(candidate.label)} <span className="text-slate-400">{candidate.source} {candidate.score.toFixed(2)}</span></li>)}</ul>
      </details>}

      </div>
      <div ref={containerRef} data-testid="reference-across-contexts" className={cx("min-h-0 overflow-auto border-t border-slate-200 px-3 pb-2", scrollThin)}>
      <div className="sticky top-0 z-10 flex flex-wrap items-center gap-1.5 bg-white pb-0.5 pt-1.5">
        <h3 className="m-0 text-[9.5px] font-bold uppercase tracking-[.06em] text-slate-500">“{occurrence.surface}” across contexts · {caseData.occurrences.length}</h3>
        <label className="ml-auto inline-flex items-center gap-1 text-[9px] text-slate-500">Group by
          <select data-testid="grouping-select" aria-label="Group mentions by" value={grouping.key} onChange={(event) => setGroupingKey(event.target.value)} className="rounded border border-slate-300 px-0.5 text-[9.5px]">
            {groupingOptions(caseData).map((option) => <option key={option.key} value={option.key}>{option.label}</option>)}
          </select>
        </label>
      </div>
      <table className="w-full border-collapse text-[9.5px]" aria-label="The same text, grouped by context">
        <thead><tr className="text-left text-slate-400"><th className="font-semibold">Mention</th><th className="font-semibold">{working}{workingRole.ai ? " (AI)" : ""}</th>{others.map((role) => <th key={role.name} className="font-semibold">{role.name}</th>)}<th className="text-right font-semibold">Plan</th></tr></thead>
        {groups.map((group) => (
          <tbody key={group.value} data-testid={`context-group-${group.value}`} data-highlighted={group.occurrences.some((item) => lit.has(item.id)) || undefined}>
            <tr className="bg-slate-50">
              <th colSpan={3 + others.length} scope="rowgroup" className="py-0.5 text-left font-semibold text-slate-600">
                {group.label} · {group.occurrences.length}
                <span className="ml-1 font-normal text-slate-500">working: {group.working.map((item) => `${labelText(item.label)} ×${item.count}`).join(", ")}</span>
                {group.sources.filter((source) => source.differs > 0).map((source) => <span key={source.source} data-testid={`context-group-differs-${source.source}`} className="ml-1 font-normal text-[#6b5004]">· {source.source} differs ×{source.differs}</span>)}
              </th>
            </tr>
            {group.occurrences.map((item) => {
              const selected = item.id === occurrence.id;
              const evidence = new Map(evidenceRows(caseData, item).map((row) => [row.source, row]));
              return <tr key={item.id} data-testid={`reference-occurrence-${item.id}`} data-highlighted={lit.has(item.id) || undefined} aria-current={selected || undefined}
                className={cx("cursor-pointer border-t border-slate-100 hover:bg-slate-50", selected && "bg-[#f0f7fc]", lit.has(item.id) && !selected && "bg-[#fff7ed]")} onClick={() => selectOccurrence(item.id)}>
                <td className="py-0.5 pr-1"><button type="button" className="text-left font-semibold text-[#155d8d]" onClick={(event) => { event.stopPropagation(); selectOccurrence(item.id); }}>{item.id.split(":").slice(1).join(":")}</button></td>
                <td className="py-0.5 pr-1 text-slate-600">{labelText(item.references[working])}</td>
                {others.map((role) => { const row = evidence.get(role.name); return <td key={role.name} className={cx("py-0.5 pr-1", row?.differs ? "font-semibold text-[#6b5004]" : "text-slate-600")}>{row ? labelText(row.label) : "—"}</td>; })}
                <td className="py-0.5 text-right"><StatusChip outcome={outcomes.get(item.id)} /></td>
              </tr>;
            })}
          </tbody>
        ))}
      </table>
      </div>
    </div>
  );
}
