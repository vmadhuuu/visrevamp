import { Tooltip } from "@mui/material";
import { ChevronDown, ChevronLeft, ChevronRight, ChevronUp } from "lucide-react";
import { Fragment, useMemo, useState, type ReactNode } from "react";
import { labelKey } from "../../governance/decisionForm";
import { evidenceRows, groupingByKey, groupOf } from "../../governance/model";
import { OUTCOME } from "../../governance/outcomeStatus";
import { documentExcerpt, interpretationTargets, sentenceAround, type ExcerptMention } from "../../governance/textModel";
import { ui } from "../../governance/ui";
import { entityName } from "../../governance/vocabulary";
import { cx } from "../../styles/boundaryUi";
import type { PlanCase, PlanOccurrence, PlanOutcome } from "../../types";
import type { OverlayTarget } from "../petal-graph/consequence/consequenceModel";
import { TargetSwatch } from "./marks";
import { MentionStrip } from "./MentionStrip";

export function StatusChip({ outcome, testId }: { outcome?: PlanOutcome; testId?: string }) {
  if (!outcome) return <span className="text-[12px] text-slate-400">—</span>;
  const style = OUTCOME[outcome.status];
  return <Tooltip title={`${style.help} ${outcome.reason}`} arrow>
    <span data-testid={testId ?? `plan-status-${outcome.occurrence_id}`} data-status={outcome.status} className="inline-flex shrink-0 items-center gap-1 rounded-full px-1.5 py-px text-[11.5px] font-semibold" style={{ color: style.color, background: `${style.color}14` }}>
      <span className="h-1.5 w-1.5 rounded-full" style={{ background: style.color }} aria-hidden="true" />{style.label}
    </span>
  </Tooltip>;
}

/** What a plan does to the selected mention, in words (the planner's own reason is on hover). */
const EFFECT: Record<PlanOutcome["status"], (outcome: PlanOutcome) => string> = {
  changed: (outcome) => `would change this mention to ${entityName(outcome.proposed)}.`,
  retained: () => "keep this annotation.",
  blocked: () => "would change it, but another decision stops that here.",
  conflicting: () => "conflict here, so nothing is chosen.",
  unresolved: () => "leave this mention unresolved.",
};

type Props = {
  caseData: PlanCase;
  occurrence: PlanOccurrence;
  outcomes: Map<string, PlanOutcome>;
  legend: Map<string, OverlayTarget>;
  names: (source: string) => string;
  groupingKey: string;
  previewing: boolean;
  /** Mentions emphasised by View 1 or 4 (a map area, pattern or petal). */
  highlighted?: Set<string>;
  onSelect: (occurrenceId: string) => void;
};

/**
 * Close reading (after Jigsaw's document view and NEREx's close-reading view): the real text a
 * case holds for the selected mention's document, at reading size. The sentence holding the
 * mention is read first; the rest of its window is quieter. Every mention of this population in
 * the text is marked: the selected one highlighted, the others underlined (amber when a source
 * disagrees with the annotation under review). Hovering a mention shows its interpretations;
 * clicking selects it everywhere (Views 3 and 4 follow). Windows of the document that overlap are
 * joined; text the dataset does not include is shown as a gap, never filled in.
 */
export function DocumentReader({ caseData, occurrence, outcomes, legend, names, groupingKey, previewing, highlighted = new Set(), onSelect }: Props) {
  const [expanded, setExpanded] = useState(false);
  const segments = useMemo(() => documentExcerpt(caseData, occurrence.document_id), [caseData, occurrence.document_id]);
  const byId = useMemo(() => new Map(caseData.occurrences.map((item) => [item.id, item])), [caseData]);
  const grouping = groupingByKey(caseData, groupingKey);
  const group = groupOf(grouping, occurrence);
  const inDocument = segments.flatMap((segment) => segment.mentions.map((mention) => mention.id));
  const position = inDocument.indexOf(occurrence.id);
  const selectedOutcome = outcomes.get(occurrence.id);
  const home = segments.find((segment) => segment.mentions.some((mention) => mention.id === occurrence.id)) ?? segments[0];
  const me = home.mentions.find((mention) => mention.id === occurrence.id)!;
  const windowStart = Math.max(0, me.start - (occurrence.context.left ?? "").length);
  const windowEnd = Math.min(home.text.length, me.end + (occurrence.context.right ?? "").length);
  const focus = sentenceAround(home.text, me.start, me.end);
  const more = segments.length > 1 || windowStart > 0 || windowEnd < home.text.length;
  const others = segments.reduce((sum, segment) => sum + segment.mentions.length, 0) > 1;

  const mention = (item: ExcerptMention, text: string) => {
    const member = byId.get(item.id)!;
    const selected = item.id === occurrence.id;
    const disputed = evidenceRows(caseData, member).some((row) => row.differs);
    const tip = <span className="block text-[12.5px] leading-snug">
      {interpretationTargets(caseData, member).map((target) => <span key={target.key} className="block">
        {target.current ? "Now: " : "Proposed: "}<strong>{entityName(target.label)}</strong>
        {target.sources.length > 0 && ` — ${target.sources.map((source) => names(source.source)).join(", ")}`}
        {target.annotators > 0 && ` · ${target.annotators} annotator${target.annotators === 1 ? "" : "s"}`}
      </span>)}
    </span>;
    if (selected) return <Tooltip key={item.id} title={tip} arrow placement="top">
      <mark data-testid="reader-mention" data-selected="true" className="rounded-sm bg-[#d9e9f8] px-0.5 font-semibold text-[#0b3d6b] shadow-[inset_0_-2px_0_#1f5fb0]">{text}</mark>
    </Tooltip>;
    return <Tooltip key={item.id} title={tip} arrow placement="top">
      <span role="button" tabIndex={0} data-testid="reader-mention" data-occurrence={item.id} data-disputed={disputed || undefined}
        aria-label={`Select this mention of “${text}”${disputed ? ", sources disagree" : ""}`}
        onClick={() => onSelect(item.id)} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); onSelect(item.id); } }}
        className={cx("cursor-pointer rounded-sm underline decoration-2 underline-offset-[5px] hover:bg-slate-100", ui.focus, disputed ? "decoration-dotted" : "decoration-dotted decoration-slate-400")}
        style={disputed ? { textDecorationColor: ui.disagree } : undefined}>{text}</span>
    </Tooltip>;
  };

  /** text[from, to) with this segment's mentions marked and, if given, one sentence in focus. */
  const passage = (text: string, mentions: ExcerptMention[], from: number, to: number, sentence?: [number, number]) => {
    const parts: ReactNode[] = [];
    const plain = (start: number, end: number) => {
      if (end <= start) return;
      const cuts = sentence ? [start, Math.min(Math.max(sentence[0], start), end), Math.min(Math.max(sentence[1], start), end), end] : [start, end];
      for (let i = 0; i < cuts.length - 1; i += 1) {
        if (cuts[i + 1] <= cuts[i]) continue;
        const inFocus = !sentence || (cuts[i] >= sentence[0] && cuts[i + 1] <= sentence[1]);
        parts.push(<span key={`t${cuts[i]}`} className={inFocus ? "text-slate-900" : "text-slate-500"}>{text.slice(cuts[i], cuts[i + 1])}</span>);
      }
    };
    let at = from;
    for (const item of [...mentions].sort((a, b) => a.start - b.start)) {
      if (item.start < from || item.end > to) continue;
      plain(at, item.start);
      parts.push(mention(item, text.slice(item.start, item.end)));
      at = item.end;
    }
    plain(at, to);
    return parts;
  };

  return (
    <article data-testid="document-reader" aria-label="Source document" className="pt-1">
      <header className="flex items-start gap-3">
        <h3 title={occurrence.document_title || occurrence.document_id} className="m-0 line-clamp-1 min-w-0 flex-1 text-[14px] font-semibold leading-snug text-slate-900">{occurrence.document_title || occurrence.document_id}</h3>
        <StatusChip outcome={selectedOutcome} testId="selected-plan-status" />
      </header>
      <div className={cx("mt-0.5 flex flex-wrap items-center gap-x-2", ui.meta)}>
        {grouping.feature && <span>{grouping.label}: {group.label}</span>}
        <span className="text-slate-400">{occurrence.document_id}</span>
        {inDocument.length > 1 && <span className="ml-auto inline-flex items-center gap-0.5" aria-label="Mentions in this document">
          <button type="button" aria-label="Previous mention in this document" disabled={position <= 0} onClick={() => onSelect(inDocument[position - 1])}
            className={cx("grid h-6 w-6 place-items-center rounded-md text-slate-600 hover:bg-slate-100 disabled:opacity-30", ui.focus)}><ChevronLeft size={15} /></button>
          <span data-testid="document-position" className="tabular-nums">{position + 1} of {inDocument.length} here</span>
          <button type="button" aria-label="Next mention in this document" disabled={position >= inDocument.length - 1} onClick={() => onSelect(inDocument[position + 1])}
            className={cx("grid h-6 w-6 place-items-center rounded-md text-slate-600 hover:bg-slate-100 disabled:opacity-30", ui.focus)}><ChevronRight size={15} /></button>
        </span>}
      </div>

      <MentionStrip caseData={caseData} occurrence={occurrence} legend={legend} highlighted={highlighted} onSelect={onSelect} />

      <div className="mt-2 max-w-[68ch]">
        {!expanded && <p data-testid="reference-source-sentence" className={cx("m-0", ui.reading)}>
          {windowStart > 0 || segments[0] !== home ? <span className="text-slate-400">… </span> : null}
          {passage(home.text, home.mentions, windowStart, windowEnd, focus)}
          {windowEnd < home.text.length || segments[segments.length - 1] !== home ? <span className="text-slate-400"> …</span> : null}
        </p>}
        {expanded && <div data-testid="reference-source-sentence" className={cx(ui.reading, "space-y-3")}>
          {segments.map((segment, index) => <Fragment key={index}>
            {index > 0 && <p data-testid="reader-gap" className={cx("m-0 text-center", ui.meta)}>· · · text not included in this dataset · · ·</p>}
            <p className="m-0">{passage(segment.text, segment.mentions, 0, segment.text.length, segment === home ? focus : undefined)}</p>
          </Fragment>)}
        </div>}
      </div>

      <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1">
        {more && <button type="button" data-testid="reader-expand" aria-expanded={expanded} onClick={() => setExpanded(!expanded)} className={cx("inline-flex items-center gap-1 text-[13px]", ui.link, ui.focus)}>
          {expanded ? <ChevronUp size={15} aria-hidden="true" /> : <ChevronDown size={15} aria-hidden="true" />}{expanded ? "Show the sentence" : "More of this document"}
        </button>}
        {others && <span data-testid="reader-legend" className={cx("inline-flex flex-wrap items-center gap-x-3", ui.meta)}>
          <span className="inline-flex items-center gap-1"><span className="inline-block h-3 w-4 rounded-sm bg-[#d9e9f8] shadow-[inset_0_-2px_0_#1f5fb0]" aria-hidden="true" />selected</span>
          <span className="inline-flex items-center gap-1"><span className="inline-block w-4 border-b-2 border-dotted border-slate-400" aria-hidden="true" />same text</span>
          <span className="inline-flex items-center gap-1"><span className="inline-block w-4 border-b-2 border-dotted" style={{ borderColor: ui.disagree }} aria-hidden="true" />sources disagree</span>
        </span>}
      </div>
      {selectedOutcome && selectedOutcome.decided_by.length > 0 && <p data-testid="decision-effect" title={selectedOutcome.reason} className={cx("m-0 mt-1.5 inline-flex items-center gap-1.5", ui.meta)}>
        {selectedOutcome.proposed && <TargetSwatch target={legend.get(labelKey(selectedOutcome.proposed))} size={14} />}
        {previewing ? "The draft (not saved)" : "Saved decisions"} {EFFECT[selectedOutcome.status](selectedOutcome)}
      </p>}
    </article>
  );
}
