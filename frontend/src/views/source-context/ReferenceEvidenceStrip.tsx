import { useEffect, useState } from "react";
import { Tooltip } from "@mui/material";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { labelKey, labelText } from "../../governance/decisionForm";
import { useGovernance } from "../../governance/context";
import { candidateLabels, currentLabel, evidenceRows, groupingByKey, groupingOptions, groupOf, interpretations, sourceRoles } from "../../governance/model";
import { OUTCOME } from "../../governance/outcomeStatus";
import type { AnnotatorPanel, PlanLabel, PlanOutcome } from "../../types";
import { cx, scrollThin } from "../../styles/boundaryUi";

function StatusChip({ outcome, testId }: { outcome?: PlanOutcome; testId?: string }) {
  if (!outcome) return <span className="text-[11px] text-slate-400">—</span>;
  const style = OUTCOME[outcome.status];
  return <Tooltip title={`${style.help} ${outcome.reason}`} arrow>
    <span data-testid={testId ?? `plan-status-${outcome.occurrence_id}`} data-status={outcome.status} className="inline-flex shrink-0 items-center gap-1 rounded border px-1 text-[10.5px] font-semibold" style={{ borderColor: style.color, color: style.color }}>
      <span className="h-1.5 w-1.5 rounded-full" style={{ background: style.color }} aria-hidden="true" />{style.label}
    </span>
  </Tooltip>;
}

const KIND_WORD = { working: "under review", reference: "reference", prediction: "AI prediction" } as const;

const SPLIT: Record<AnnotatorPanel["disagreement"], string> = {
  none: "all agree",
  entity: "they chose different entities",
  boundary: "they marked spans of different extent",
  detection: "not all of them marked a mention here",
  mixed: "they differ on the span and the entity",
};

/** Anonymous annotator agreement, as the dataset publishes it: counts, never who chose what. */
function PanelEvidence({ panel, surface }: { panel: AnnotatorPanel; surface: string }) {
  return (
    <div data-testid="annotator-panel" data-disagreement={panel.disagreement} className="mt-1 border-t border-slate-200 pt-1">
      <p className="m-0"><span className="text-slate-500">Annotators: </span>{panel.marked_by} of {panel.size} marked a mention here; {SPLIT[panel.disagreement]}.</p>
      <ul className="m-0 list-none p-0">
        {panel.votes.map((vote, index) => (
          <li key={`${labelKey(vote.label)}|${vote.surface}|${index}`} data-testid="annotator-vote" className="m-0">
            <span className="tabular-nums text-slate-500">{vote.annotators} of {panel.size}: </span>{labelText(vote.label)}
            {vote.surface !== surface && <span className="text-slate-500"> on “{vote.surface}”</span>}
          </li>
        ))}
      </ul>
      <p className="m-0 text-[11px] text-slate-500">Counts only: the dataset does not say which annotator chose what.</p>
    </div>
  );
}
const section = "border-t border-slate-200 py-1.5";
const summaryText = "cursor-pointer select-none text-[12px] font-semibold text-slate-700 hover:text-[#155d8d]";

/**
 * View 2 for a governed text region. The source document is the focus: the selected mention in its
 * surrounding text, with secondary metadata and previous / next mention in the document. Under it,
 * a concise comparison of the annotation under review against the other sources. All sources and AI
 * candidates, and the same text elsewhere (grouped by context), open on demand. Read-only: decisions
 * are made in View 3. One scroll area; works with one AI source and no reference.
 */
export function ReferenceEvidenceStrip() {
  const governance = useGovernance();
  const highlightKey = governance?.highlight?.ids.join("|") ?? "";
  // A pattern (View 1) or petal (View 4) chosen elsewhere opens "Same text elsewhere", filtered to it.
  const [elsewhereOpen, setElsewhereOpen] = useState(false);
  const [showAll, setShowAll] = useState(false);
  useEffect(() => { if (highlightKey) { setElsewhereOpen(true); setShowAll(false); } }, [highlightKey]);
  if (!governance) return null;
  const { caseData, plan, selectedOccurrenceId, selectOccurrence, groupingKey, setGroupingKey, highlight, setHighlight } = governance;
  if (!caseData) return <div className="px-3 py-2 text-[12px] text-slate-500">Loading the source…</div>;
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
  const filtering = Boolean(highlight) && !showAll;
  const workingRole = roles[0];
  const group = groupOf(grouping, occurrence);
  const inDocument = caseData.occurrences.filter((item) => item.document_id === occurrence.document_id);
  const position = inDocument.findIndex((item) => item.id === occurrence.id);
  const selectedOutcome = outcomes.get(occurrence.id);
  const current = rows.find((row) => row.kind === "working");
  // Disagreeing sources, grouped by what they propose; the rest agree.
  const proposals = new Map<string, { label: PlanLabel; sources: string[] }>();
  for (const row of rows.filter((item) => item.differs)) {
    const entry = proposals.get(labelKey(row.label)) ?? { label: row.label, sources: [] };
    entry.sources.push(row.source);
    proposals.set(labelKey(row.label), entry);
  }
  const agreeing = rows.filter((row) => row.kind !== "working" && !row.differs).map((row) => row.source);
  return (
    <div data-testid="reference-evidence" className={cx("min-h-0 overflow-auto px-4 pb-3 pt-3", scrollThin)}>
      <article data-testid="document-reader" aria-label="Source document">
        <header className="flex items-start gap-2">
          <h3 className="m-0 min-w-0 flex-1 text-[12.5px] font-semibold leading-snug text-slate-800">{occurrence.document_title || occurrence.document_id}</h3>
          <StatusChip outcome={selectedOutcome} testId="selected-plan-status" />
        </header>
        <p data-testid="reference-source-sentence" className="m-0 mt-2 text-[13.5px] leading-[1.65] text-slate-800">
          {occurrence.context.left ? <span className="text-slate-600">…{occurrence.context.left}</span> : null}<mark className="rounded-sm bg-[#cfe5f6] px-0.5 font-semibold text-[#0b4a7a]">{occurrence.surface}</mark>{occurrence.context.right ? <span className="text-slate-600">{occurrence.context.right}…</span> : null}
        </p>
        <div className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11.5px] text-slate-500">
          <span>{grouping.label}: {group.label}</span>
          <span aria-hidden="true">·</span>
          <span>{occurrence.document_id}</span>
          {inDocument.length > 1 && <span className="ml-auto inline-flex items-center gap-1" aria-label="Mentions in this document">
            <button type="button" aria-label="Previous mention in this document" disabled={position <= 0} onClick={() => selectOccurrence(inDocument[position - 1].id)}
              className="grid h-6 w-6 place-items-center rounded border border-slate-200 text-slate-600 hover:border-slate-400 disabled:opacity-35"><ChevronLeft size={14} /></button>
            <span data-testid="document-position">mention {position + 1} of {inDocument.length} here</span>
            <button type="button" aria-label="Next mention in this document" disabled={position >= inDocument.length - 1} onClick={() => selectOccurrence(inDocument[position + 1].id)}
              className="grid h-6 w-6 place-items-center rounded border border-slate-200 text-slate-600 hover:border-slate-400 disabled:opacity-35"><ChevronRight size={14} /></button>
          </span>}
        </div>
        {selectedOutcome && selectedOutcome.decided_by.length > 0 && <p className="m-0 mt-1 text-[11.5px] text-slate-500">{governance.previewing ? "Draft" : "Saved plan"}: {selectedOutcome.reason}</p>}
      </article>

      <section data-testid="evidence-comparison" aria-label="Interpretations of this mention" className="mt-3 rounded-md bg-slate-50 px-3 py-2 text-[12px] leading-relaxed">
        {current && <p className="m-0"><span className="text-slate-500">Under review ({current.source}{current.ai ? ", AI" : ""}): </span><strong data-testid="evidence-current" className="text-slate-900">{labelText(current.label)}</strong></p>}
        {[...proposals.values()].map((proposal) => (
          <p key={labelKey(proposal.label)} data-testid="evidence-disagree" className="m-0"><span className="text-slate-500">{proposal.sources.join(", ")} {proposal.sources.length === 1 ? "says" : "say"}: </span><strong className="text-[#6b5004]">{labelText(proposal.label)}</strong></p>
        ))}
        {proposals.size === 0 && <p className="m-0 text-slate-500">{others.length ? "No other source disagrees." : "No other source to compare with; corrections can come from the AI's candidates."}</p>}
        {agreeing.length > 0 && <p data-testid="evidence-agree" className="m-0 text-slate-500">Agree: {agreeing.join(", ")}</p>}
        {occurrence.panel && <PanelEvidence panel={occurrence.panel} surface={occurrence.surface} />}
      </section>

      <details data-testid="reference-sources-details" className={cx(section, "mt-3")}>
        <summary className={summaryText}>All sources and AI candidates <span className="font-normal text-slate-500">({rows.length} sources{candidates.length ? ` · ${candidates.length} candidates` : ""})</span></summary>
        <table className="mt-1 w-full border-collapse text-[11.5px]" aria-label="What each source says about this mention">
          <tbody>
            {rows.map((row) => (
              <tr key={`${row.kind}:${row.source}`} data-testid={`reference-label-${row.source}`} data-kind={row.kind} data-disagrees={row.differs || undefined} className="border-b border-slate-100">
                <th scope="row" className="w-[38%] py-1 pr-2 text-left font-semibold text-slate-700">{row.source} <span className="font-normal text-slate-500">{row.kind === "working" && row.ai ? "under review (AI)" : KIND_WORD[row.kind]}</span></th>
                <td className={cx("py-1", row.differs ? "font-semibold text-[#6b5004]" : "text-slate-700")}>{labelText(row.label)}{row.score !== null && <span className="ml-1 text-slate-500">score {row.score.toFixed(2)}</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {candidates.length > 0 && <div data-testid="reference-candidates" className="mt-1.5 text-[11.5px] text-slate-600">
          <p className="m-0 text-slate-500">Further AI candidates (scores are not calibrated):</p>
          <ul className="m-0 list-none p-0">{candidates.slice(0, 8).map((candidate) => <li key={labelKey(candidate.label)}>{labelText(candidate.label)} <span className="text-slate-500">{candidate.source} {candidate.score.toFixed(2)}</span></li>)}</ul>
        </div>}
      </details>

      <details data-testid="reference-across-contexts" open={elsewhereOpen} onToggle={(event) => setElsewhereOpen((event.target as HTMLDetailsElement).open)} className={section}>
        <summary className={summaryText}>Same text elsewhere <span className="font-normal text-slate-500">({caseData.occurrences.length} mentions · {groups.length} {grouping.label.toLowerCase()} groups)</span></summary>
        <div className="mt-1 flex flex-wrap items-center gap-2 text-[11.5px] text-slate-600">
          <label className="inline-flex items-center gap-1">Group by
            <select data-testid="grouping-select" aria-label="Group mentions by" value={grouping.key} onChange={(event) => setGroupingKey(event.target.value)} className="rounded border border-slate-300 px-1 py-0.5 text-[11.5px]">
              {groupingOptions(caseData).map((option) => <option key={option.key} value={option.key}>{option.label}</option>)}
            </select>
          </label>
          {highlight && <span data-testid="elsewhere-filter" className="inline-flex items-center gap-1 text-[#155d8d]">{filtering ? `Showing ${lit.size}: ${highlight.label}` : `Highlighting: ${highlight.label}`}
            <button type="button" className="underline" onClick={() => setShowAll(!showAll)}>{filtering ? "show all" : "only these"}</button>
            <button type="button" className="underline" onClick={() => setHighlight(null)}>clear</button></span>}
        </div>
        <table className="mt-1 w-full border-collapse text-[11.5px]" aria-label="The same text, grouped by context">
          <thead><tr className="text-left text-slate-500"><th className="py-0.5 font-semibold">Mention</th><th className="font-semibold">{working}{workingRole.ai ? " (AI)" : ""}</th>{others.map((role) => <th key={role.name} className="font-semibold">{role.name}</th>)}<th className="text-right font-semibold">Plan</th></tr></thead>
          {groups.map((item) => {
            const shown = item.occurrences.filter((member) => !filtering || lit.has(member.id));
            if (!shown.length) return null;
            return (
              <tbody key={item.value} data-testid={`context-group-${item.value}`} data-highlighted={item.occurrences.some((member) => lit.has(member.id)) || undefined}>
                <tr className="bg-slate-50">
                  <th colSpan={3 + others.length} scope="rowgroup" className="py-1 text-left font-semibold text-slate-700">
                    {item.label} · {item.occurrences.length}
                    <span className="ml-1 font-normal text-slate-500">under review: {item.working.map((count) => `${labelText(count.label)} ×${count.count}`).join(", ")}</span>
                    {item.sources.filter((source) => source.differs > 0).map((source) => <span key={source.source} data-testid={`context-group-differs-${source.source}`} className="ml-1 font-normal text-[#6b5004]">· {source.source} differs ×{source.differs}</span>)}
                  </th>
                </tr>
                {shown.map((member) => {
                  const selected = member.id === occurrence.id;
                  const evidence = new Map(evidenceRows(caseData, member).map((row) => [row.source, row]));
                  return <tr key={member.id} data-testid={`reference-occurrence-${member.id}`} data-highlighted={lit.has(member.id) || undefined} aria-current={selected || undefined}
                    className={cx("cursor-pointer border-t border-slate-100 hover:bg-slate-50", selected && "bg-[#f0f7fc]", lit.has(member.id) && !selected && "bg-[#fff7ed]")} onClick={() => selectOccurrence(member.id)}>
                    <td className="py-1 pr-1"><button type="button" className="text-left font-semibold text-[#155d8d]" onClick={(event) => { event.stopPropagation(); selectOccurrence(member.id); }}>{member.id.split(":").slice(1).join(":")}</button></td>
                    <td className="py-1 pr-1 text-slate-700">{labelText(currentLabel(caseData, member))}</td>
                    {others.map((role) => { const row = evidence.get(role.name); return <td key={role.name} className={cx("py-1 pr-1", row?.differs ? "font-semibold text-[#6b5004]" : "text-slate-600")}>{row ? labelText(row.label) : "—"}</td>; })}
                    <td className="py-1 text-right"><StatusChip outcome={outcomes.get(member.id)} /></td>
                  </tr>;
                })}
              </tbody>
            );
          })}
        </table>
      </details>
    </div>
  );
}
