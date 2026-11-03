import { useEffect, useRef, useState } from "react";
import { Tooltip } from "@mui/material";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { labelKey, labelText } from "../../governance/decisionForm";
import { useGovernance } from "../../governance/context";
import { candidateLabels, currentLabel, evidenceRows, groupingByKey, groupingOptions, groupOf, interpretations, sourceRoles } from "../../governance/model";
import { OUTCOME } from "../../governance/outcomeStatus";
import { ui } from "../../governance/ui";
import { entityName, roleName, useSourceNames } from "../../governance/vocabulary";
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

/** Anonymous annotator evidence, as the dataset publishes it (counts, never who chose what), split
 *  into the separate questions it answers: is this a mention, which entity, which span. */
function PanelEvidence({ panel }: { panel: AnnotatorPanel }) {
  const entities = new Map<string, { label: PlanLabel; annotators: number }>();
  const spans = new Map<string, number>();
  for (const vote of panel.votes) {
    const entry = entities.get(labelKey(vote.label)) ?? { label: vote.label, annotators: 0 };
    entry.annotators += vote.annotators;
    entities.set(labelKey(vote.label), entry);
    spans.set(vote.surface, (spans.get(vote.surface) ?? 0) + vote.annotators);
  }
  const unmarked = panel.size - panel.marked_by;
  const entityList = [...entities.values()].sort((a, b) => b.annotators - a.annotators);
  return (
    <div data-testid="annotator-panel" data-disagreement={panel.disagreement} className="mt-2 border-t border-slate-200 pt-2">
      <p className={cx("m-0", ui.label)}>{panel.size} annotators <span className="font-normal text-slate-500">(anonymous)</span></p>
      <dl className="m-0 mt-1 grid grid-cols-[minmax(0,8.5rem)_minmax(0,1fr)] gap-x-3 gap-y-1">
        <dt className="text-slate-500">Is this a mention?</dt>
        <dd data-testid="annotator-detection" data-unmarked={unmarked} className="m-0">
          {panel.marked_by} of {panel.size} marked it{unmarked > 0 && <span className={ui.differs}>; {unmarked} marked nothing here</span>}
        </dd>
        <dt className="text-slate-500">Which entity?</dt>
        <dd data-testid="annotator-entity" className="m-0">
          <ul className="m-0 list-none p-0">{entityList.map((item) => (
            <li key={labelKey(item.label)} data-testid="annotator-vote" title={labelText(item.label)}>
              <span className="tabular-nums text-slate-500">{item.annotators} of {panel.size}: </span>{entityName(item.label)}
            </li>))}</ul>
        </dd>
        {spans.size > 1 && <>
          <dt className="text-slate-500">Which words?</dt>
          <dd data-testid="annotator-span" className="m-0">{[...spans.entries()].map(([text, n]) => <span key={text} className="mr-2 inline-block"><span className="tabular-nums text-slate-500">{n} of {panel.size}: </span>“{text}”</span>)}</dd>
        </>}
      </dl>
      {unmarked > 0 && <p data-testid="nil-vs-mention-note" className={cx("m-0 mt-1.5", ui.meta)}>
        Marking nothing means “not a mention”. That is different from NIL, which is a mention with no matching entity. This review can relink a mention or mark it NIL; it cannot remove a mention.
      </p>}
      <p className={cx("m-0 mt-1", ui.meta)}>Counts only: the dataset does not say which annotator chose what.</p>
    </div>
  );
}

/** What a plan does to the selected mention, in words (the planner's own reason is on hover). */
const EFFECT: Record<PlanOutcome["status"], (outcome: PlanOutcome) => string> = {
  changed: (outcome) => `would change this mention to ${entityName(outcome.proposed)}.`,
  retained: () => "keep this annotation.",
  blocked: () => "would change it, but another decision stops that here.",
  conflicting: () => "conflict here, so nothing is chosen.",
  unresolved: () => "leave this mention unresolved.",
};

/** A short excerpt around a mention, for the list of related mentions. */
function Excerpt({ left, surface, right }: { left?: string; surface: string; right?: string }) {
  return <span className="text-slate-600">…{(left ?? "").slice(-26)}<strong className="font-semibold text-slate-900">{surface}</strong>{(right ?? "").slice(0, 26)}…</span>;
}

/**
 * View 2 for a governed text region. The source document is the focus: the selected mention in its
 * surrounding text, with secondary metadata and previous / next mention in the document. Under it,
 * a compact comparison: the annotation under review, any AI suggestions and any human references,
 * by role first and name second; zero, one or several references read naturally. An annotator
 * panel answers "is this a mention?" separately from "which entity?". More evidence and the same
 * text elsewhere (grouped by context) open on demand. Read-only: decisions are made in View 3.
 */
export function ReferenceEvidenceStrip() {
  const governance = useGovernance();
  const highlightKey = governance?.highlight?.ids.join("|") ?? "";
  // A pattern (View 1) or petal (View 4) chosen elsewhere opens "Same text elsewhere", filtered to it.
  const [elsewhereOpen, setElsewhereOpen] = useState(false);
  const [showAll, setShowAll] = useState(false);
  useEffect(() => { if (highlightKey) { setElsewhereOpen(true); setShowAll(false); } }, [highlightKey]);
  const names = useSourceNames();
  // A newly selected mention is read from the top of its text.
  const scroller = useRef<HTMLDivElement>(null);
  const selectedId = governance?.selectedOccurrenceId;
  useEffect(() => { if (scroller.current) scroller.current.scrollTop = 0; }, [selectedId]);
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
  const order = { working: 0, prediction: 1, reference: 2 } as const;
  const compared = rows.filter((row) => row.kind !== "working").sort((a, b) => order[a.kind] - order[b.kind]);
  const referenceSources = Object.keys(caseData.references).filter((name) => name !== working);
  const unlabelled = referenceSources.filter((name) => !occurrence.references[name]);
  return (
    <div ref={scroller} data-testid="reference-evidence" className={cx("min-h-0 overflow-auto px-4 pb-3 pt-3", scrollThin)}>
      <article data-testid="document-reader" aria-label="Source document">
        <header className="flex items-start gap-2">
          <h3 className="m-0 min-w-0 flex-1 text-[12.5px] font-semibold leading-snug text-slate-800">{occurrence.document_title || occurrence.document_id}</h3>
          <StatusChip outcome={selectedOutcome} testId="selected-plan-status" />
        </header>
        <p data-testid="reference-source-sentence" className="m-0 mt-2 text-[13.5px] leading-[1.65] text-slate-800">
          {occurrence.context.left ? <span className="text-slate-600">…{occurrence.context.left}</span> : null}<mark className="rounded-sm bg-[#cfe5f6] px-0.5 font-semibold text-[#0b4a7a]">{occurrence.surface}</mark>{occurrence.context.right ? <span className="text-slate-600">{occurrence.context.right}…</span> : null}
        </p>
        <div className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11.5px] text-slate-500">
          {grouping.feature && <><span>{grouping.label}: {group.label}</span><span aria-hidden="true">·</span></>}
          <span>{occurrence.document_id}</span>
          {inDocument.length > 1 && <span className="ml-auto inline-flex items-center gap-1" aria-label="Mentions in this document">
            <button type="button" aria-label="Previous mention in this document" disabled={position <= 0} onClick={() => selectOccurrence(inDocument[position - 1].id)}
              className="grid h-6 w-6 place-items-center rounded border border-slate-200 text-slate-600 hover:border-slate-400 disabled:opacity-35"><ChevronLeft size={14} /></button>
            <span data-testid="document-position">mention {position + 1} of {inDocument.length} here</span>
            <button type="button" aria-label="Next mention in this document" disabled={position >= inDocument.length - 1} onClick={() => selectOccurrence(inDocument[position + 1].id)}
              className="grid h-6 w-6 place-items-center rounded border border-slate-200 text-slate-600 hover:border-slate-400 disabled:opacity-35"><ChevronRight size={14} /></button>
          </span>}
        </div>
        {selectedOutcome && selectedOutcome.decided_by.length > 0 && <p data-testid="decision-effect" title={selectedOutcome.reason} className={cx("m-0 mt-1", ui.meta)}>
          {governance.previewing ? "The draft (not saved)" : "Saved decisions"} {EFFECT[selectedOutcome.status](selectedOutcome)}</p>}
      </article>

      <section data-testid="evidence-comparison" aria-label="What the sources say about this mention" className={cx(ui.soft, "mt-3 text-[12.5px] leading-relaxed")}>
        <dl className="m-0 grid grid-cols-[minmax(0,10rem)_minmax(0,1fr)] gap-x-3 gap-y-1">
          {current && <>
            <dt className="text-slate-500">{roleName(current)} <span className="text-[11px]">· {names(current.source)}</span></dt>
            <dd className="m-0"><strong data-testid="evidence-current" title={labelText(current.label)} className="text-slate-900">{entityName(current.label)}</strong></dd>
          </>}
          {compared.map((row) => <div key={row.source} className="contents" data-testid={row.differs ? "evidence-disagree" : "evidence-agree"} data-source={row.source}>
            <dt className="text-slate-500">{roleName(row)} <span className="text-[11px]">· {names(row.source)}</span></dt>
            <dd className="m-0"><strong title={labelText(row.label)} className={row.differs ? ui.differs : "font-normal text-slate-700"}>{entityName(row.label)}</strong>
              <span className="ml-1.5 text-[11px] text-slate-500">{row.differs ? "differs" : "agrees"}</span></dd>
          </div>)}
          {unlabelled.map((name) => <div key={name} className="contents" data-testid="evidence-unlabelled">
            <dt className="text-slate-500">Human reference <span className="text-[11px]">· {names(name)}</span></dt>
            <dd className="m-0 text-slate-500">no label for this mention</dd>
          </div>)}
          {referenceSources.length === 0 && <>
            <dt className="text-slate-500">Human reference</dt>
            <dd data-testid="evidence-no-reference" className="m-0 text-slate-500">none in this dataset{compared.length ? "" : "; corrections can come from the AI's own candidates"}</dd>
          </>}
        </dl>
        {occurrence.panel && <PanelEvidence panel={occurrence.panel} />}
      </section>

      <details data-testid="reference-sources-details" className="mt-3 border-t border-slate-200">
        <summary className={ui.disclosure}>More evidence <span className="font-normal text-slate-500">({rows.length} {rows.length === 1 ? "source" : "sources"}{candidates.length ? ` · ${candidates.length} other AI candidates` : ""})</span></summary>
        <table className="mt-1 w-full border-collapse text-[11.5px]" aria-label="What each source says about this mention">
          <tbody>
            {rows.map((row) => (
              <tr key={`${row.kind}:${row.source}`} data-testid={`reference-label-${row.source}`} data-kind={row.kind} data-disagrees={row.differs || undefined} className="border-b border-slate-100">
                <th scope="row" className="w-[42%] py-1 pr-2 text-left font-semibold text-slate-700">{names(row.source)} <span className="font-normal text-slate-500">{row.kind === "working" ? "under review" : roleName(row).toLowerCase()}</span></th>
                <td className={cx("py-1", row.differs ? "font-semibold text-[#6b5004]" : "text-slate-700")}>{labelText(row.label)}{row.score !== null && <span className="ml-1 text-slate-500">score {row.score.toFixed(2)}</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {candidates.length > 0 && <div data-testid="reference-candidates" className="mt-1.5 text-[11.5px] text-slate-600">
          <p className="m-0 text-slate-500">Other entities the AI considered (scores are the model's own, not probabilities):</p>
          <ul className="m-0 list-none p-0">{candidates.slice(0, 8).map((candidate) => <li key={labelKey(candidate.label)}>{labelText(candidate.label)} <span className="text-slate-500">{names(candidate.source)} {candidate.score.toFixed(2)}</span></li>)}</ul>
        </div>}
      </details>

      <details data-testid="reference-across-contexts" open={elsewhereOpen} onToggle={(event) => setElsewhereOpen((event.target as HTMLDetailsElement).open)} className="border-t border-slate-200">
        <summary className={ui.disclosure}>Same text elsewhere <span className="font-normal text-slate-500">({caseData.occurrences.length} mentions · {groups.length} {grouping.label.toLowerCase()} groups)</span></summary>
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
          <thead><tr className="text-left text-slate-500"><th className="py-0.5 font-semibold">Mention</th><th className="font-semibold">{names(working)}{workingRole.ai ? " (AI)" : ""}</th>{others.map((role) => <th key={role.name} className="font-semibold">{names(role.name)}</th>)}<th className="text-right font-semibold">Outcome</th></tr></thead>
          {groups.map((item) => {
            const shown = item.occurrences.filter((member) => !filtering || lit.has(member.id));
            if (!shown.length) return null;
            return (
              <tbody key={item.value} data-testid={`context-group-${item.value}`} data-highlighted={item.occurrences.some((member) => lit.has(member.id)) || undefined}>
                <tr className="bg-slate-50">
                  <th colSpan={3 + others.length} scope="rowgroup" className="py-1 text-left font-semibold text-slate-700">
                    {item.label} · {item.occurrences.length}
                    <span className="ml-1 font-normal text-slate-500">now: {item.working.map((count) => `${entityName(count.label)} ×${count.count}`).join(", ")}</span>
                    {item.sources.filter((source) => source.differs > 0).map((source) => <span key={source.source} data-testid={`context-group-differs-${source.source}`} className="ml-1 font-normal text-[#6b5004]">· {names(source.source)} differs on {source.differs}</span>)}
                  </th>
                </tr>
                {shown.map((member) => {
                  const selected = member.id === occurrence.id;
                  const evidence = new Map(evidenceRows(caseData, member).map((row) => [row.source, row]));
                  return <tr key={member.id} data-testid={`reference-occurrence-${member.id}`} data-highlighted={lit.has(member.id) || undefined} aria-current={selected || undefined}
                    className={cx("cursor-pointer border-t border-slate-100 hover:bg-slate-50", selected && "bg-[#f0f7fc]", lit.has(member.id) && !selected && "bg-[#fff7ed]")} onClick={() => selectOccurrence(member.id)}>
                    <td className="max-w-[14rem] py-1 pr-1"><button type="button" title={member.id} aria-label={`Open mention ${member.id}`} className="text-left hover:underline" onClick={(event) => { event.stopPropagation(); selectOccurrence(member.id); }}><Excerpt left={member.context.left} surface={member.surface} right={member.context.right} /></button></td>
                    <td className="py-1 pr-1 text-slate-700" title={labelText(currentLabel(caseData, member))}>{entityName(currentLabel(caseData, member))}</td>
                    {others.map((role) => { const row = evidence.get(role.name); return <td key={role.name} title={row ? labelText(row.label) : undefined} className={cx("py-1 pr-1", row?.differs ? "font-semibold text-[#6b5004]" : "text-slate-600")}>{row ? entityName(row.label) : "—"}</td>; })}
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
