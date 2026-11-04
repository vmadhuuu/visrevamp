import { Tooltip } from "@mui/material";
import { ChevronLeft, ChevronRight, FileText } from "lucide-react";
import { Fragment, useEffect, useMemo, useRef, type ReactNode } from "react";
import { evidenceRows, groupingByKey, groupOf } from "../../governance/model";
import { OUTCOME } from "../../governance/outcomeStatus";
import { documentExcerpt, interpretationTargets, sentenceAround, type ExcerptMention } from "../../governance/textModel";
import { ui } from "../../governance/ui";
import { entityName } from "../../governance/vocabulary";
import { cx, scrollThin } from "../../styles/boundaryUi";
import type { PlanCase, PlanOccurrence, PlanOutcome } from "../../types";

export function StatusChip({ outcome, testId }: { outcome?: PlanOutcome; testId?: string }) {
  if (!outcome) return <span className="text-[12px] text-slate-400">—</span>;
  const style = OUTCOME[outcome.status];
  return <Tooltip title={`${style.help} ${outcome.reason}`} arrow>
    <span data-testid={testId ?? `plan-status-${outcome.occurrence_id}`} data-status={outcome.status}
      className="inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[12px] font-medium"
      style={{ color: style.color, background: `${style.color}12` }}>
      <span className="h-1.5 w-1.5 rounded-full" style={{ background: style.color }} aria-hidden="true" />{style.label}
    </span>
  </Tooltip>;
}

type Props = {
  caseData: PlanCase;
  occurrence: PlanOccurrence;
  outcomes: Map<string, PlanOutcome>;
  groupingKey: string;
  /** Mentions highlighted from another view or tab, marked where they appear in this text. */
  highlighted?: Set<string>;
  onSelect: (occurrenceId: string) => void;
};

/**
 * Close reading: preserve exactly the source text in the case. The warm paper background and
 * editorial type distinguish source material from application controls. We do not add an ellipsis
 * or a "more document" affordance when only a source excerpt is available: all available excerpt
 * windows are displayed, with explicit separators for gaps that the dataset does not contain.
 */
export function DocumentReader({ caseData, occurrence, outcomes, groupingKey, highlighted = new Set(), onSelect }: Props) {
  const segments = useMemo(() => documentExcerpt(caseData, occurrence.document_id), [caseData, occurrence.document_id]);
  const byId = useMemo(() => new Map(caseData.occurrences.map((item) => [item.id, item])), [caseData]);
  const grouping = groupingByKey(caseData, groupingKey);
  const group = groupOf(grouping, occurrence);
  const inDocument = segments.flatMap((segment) => segment.mentions.map((mention) => mention.id));
  const position = inDocument.indexOf(occurrence.id);
  const selectedOutcome = outcomes.get(occurrence.id);
  const home = segments.find((segment) => segment.mentions.some((mention) => mention.id === occurrence.id)) ?? segments[0];
  const me = home?.mentions.find((mention) => mention.id === occurrence.id);
  const focus = me ? sentenceAround(home.text, me.start, me.end) : undefined;
  const others = inDocument.length > 1;
  const lit = inDocument.some((id) => id !== occurrence.id && highlighted.has(id));
  // The passage scrolls on its own; bring the selected mention near the top of it.
  const text = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const mark = text.current?.querySelector<HTMLElement>("[data-selected='true']");
    if (text.current && mark) text.current.scrollTop = Math.max(0, mark.offsetTop - 28);
  }, [occurrence.id]);

  const markedMention = (item: ExcerptMention, text: string) => {
    const member = byId.get(item.id);
    if (!member) return text;
    const selected = item.id === occurrence.id;
    const disputed = evidenceRows(caseData, member).some((row) => row.differs);
    const tip = <span className="block text-[12.5px] leading-snug">
      {interpretationTargets(caseData, member).map((target) => <span key={target.key} className="block">
        {target.current ? "Current: " : "Alternative: "}<strong>{entityName(target.label)}</strong>
        {target.annotators > 0 && ` · ${target.annotators} annotator${target.annotators === 1 ? "" : "s"}`}
      </span>)}
    </span>;
    if (selected) return <Tooltip key={item.id} title={tip} arrow placement="top">
      <mark data-testid="reader-mention" data-selected="true"
        className="rounded-[3px] bg-[#cfe5fc] px-1 py-px font-semibold text-[#0a4478]">{text}</mark>
    </Tooltip>;
    return <Tooltip key={item.id} title={tip} arrow placement="top">
      <span role="button" tabIndex={0} data-testid="reader-mention" data-occurrence={item.id} data-disputed={disputed || undefined} data-highlighted={highlighted.has(item.id) || undefined}
        aria-label={`Select this mention of “${text}”${disputed ? ", sources disagree" : ""}`}
        onClick={() => onSelect(item.id)}
        onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); onSelect(item.id); } }}
        className={cx("cursor-pointer rounded-[3px] px-0.5 transition-colors hover:bg-[#dceafa]", ui.focus,
          disputed ? "bg-amber-100/75 text-amber-900" : "bg-slate-100/90 text-slate-700", highlighted.has(item.id) && "shadow-[inset_0_-2px_0_#c27803]")}>{text}</span>
    </Tooltip>;
  };

  const passage = (text: string, mentions: ExcerptMention[], sentence?: [number, number]) => {
    const parts: ReactNode[] = [];
    const plain = (from: number, to: number) => {
      if (to <= from) return;
      const cuts = sentence ? [from, Math.min(Math.max(sentence[0], from), to), Math.min(Math.max(sentence[1], from), to), to] : [from, to];
      for (let i = 0; i < cuts.length - 1; i += 1) {
        if (cuts[i + 1] <= cuts[i]) continue;
        const inFocus = !sentence || (cuts[i] >= sentence[0] && cuts[i + 1] <= sentence[1]);
        parts.push(<span key={`t${cuts[i]}`} className={inFocus ? "text-slate-800" : "text-slate-600"}>{text.slice(cuts[i], cuts[i + 1])}</span>);
      }
    };
    let cursor = 0;
    for (const item of [...mentions].sort((a, b) => a.start - b.start)) {
      if (item.start < cursor || item.end > text.length) continue;
      plain(cursor, item.start);
      parts.push(markedMention(item, text.slice(item.start, item.end)));
      cursor = item.end;
    }
    plain(cursor, text.length);
    return parts;
  };

  return <article data-testid="document-reader" aria-label="Source document" className="flex min-h-[max(10rem,58%)] shrink flex-col pt-2">
    <header className="flex shrink-0 items-center gap-2">
      <h3 title={occurrence.document_title ? `${occurrence.document_title}\n${occurrence.document_id}` : occurrence.document_id}
        className="m-0 min-w-0 flex-1 truncate text-[14px] font-semibold leading-snug text-slate-900">
        {occurrence.document_title || occurrence.document_id}
      </h3>
      {selectedOutcome && selectedOutcome.decided_by.length > 0 && <StatusChip outcome={selectedOutcome} testId="selected-plan-status" />}
      {others && <span className={cx("inline-flex shrink-0 items-center gap-0.5", ui.meta)} aria-label="Mentions in this document">
        <button type="button" aria-label="Previous mention in this document" disabled={position <= 0}
          onClick={() => onSelect(inDocument[position - 1])}
          className={cx("grid h-7 w-7 place-items-center rounded-md hover:bg-slate-100 disabled:opacity-30", ui.focus)}><ChevronLeft size={16} /></button>
        <span data-testid="document-position" className="tabular-nums">{position + 1} of {inDocument.length} here</span>
        <button type="button" aria-label="Next mention in this document" disabled={position >= inDocument.length - 1}
          onClick={() => onSelect(inDocument[position + 1])}
          className={cx("grid h-7 w-7 place-items-center rounded-md hover:bg-slate-100 disabled:opacity-30", ui.focus)}><ChevronRight size={16} /></button>
      </span>}
    </header>

    <div className="mt-1.5 flex min-h-0 flex-1 flex-col rounded-xl border border-[#e8e2d6] bg-[#fcfbf8] px-4 py-2.5 shadow-[0_2px_10px_rgba(75,65,45,0.035)]">
      <div className="mb-1 flex shrink-0 items-center gap-1.5 text-[11px] font-medium text-slate-500">
        <FileText size={13} aria-hidden="true" className="shrink-0" />
        <span data-testid="reader-context" className="min-w-0 truncate" title={grouping.feature ? `${grouping.label}: ${group.label}` : undefined}>{grouping.feature ? `${grouping.label}: ${group.label}` : "Source text"}</span>
        {others && <span data-testid="reader-legend" className="ml-auto flex shrink-0 items-center gap-2 font-normal">
          <span className="flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-[2px] bg-[#cfe5fc]" />selected</span>
          <span className="flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-[2px] bg-slate-200" />same text</span>
          <span className="flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-[2px] bg-amber-100" />sources disagree</span>
          {lit && <span className="flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-[2px] shadow-[inset_0_-2px_0_#c27803]" />highlighted</span>}
        </span>}
      </div>
      <div ref={text} data-testid="reference-source-sentence" className={cx("relative min-h-0 space-y-3 overflow-auto pr-1 font-[Georgia,Cambria,serif] text-[16px] italic leading-[1.85] tracking-[0.005em]", scrollThin)}>
        {segments.map((segment, index) => <Fragment key={index}>
          {index > 0 && <p data-testid="reader-gap" className="m-0 py-1 text-center font-sans text-[12px] not-italic text-slate-500">Other parts of this document are not in the available excerpts</p>}
          <p className="m-0 whitespace-pre-wrap break-words">{passage(segment.text, segment.mentions, segment === home ? focus : undefined)}</p>
        </Fragment>)}
      </div>
    </div>
  </article>;
}
