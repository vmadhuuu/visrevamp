import { type ComponentProps, useEffect, useMemo, useRef, useState, type ReactNode, Fragment, useLayoutEffect } from "react";
import { Tooltip, Chip } from "@mui/material";
import { Bot, CircleDashed, Info, UserRound, UsersRound, ChevronLeft, ChevronRight, FileText, X } from "lucide-react";
import { interpolateLab, hierarchy, tree as d3tree } from "d3";
import { useGovernance } from "../../governance/context";
import { mediumOf } from "../../governance/medium";
import { cx, panelSurface, viewCard, scrollThin, bodyText, labelText as labelTextTableContextView } from "../../styles/boundaryUi";
import { ui } from "../../governance/ui";
import { ConventionCard, Summary } from "../../components/common";
import { activeArtifacts } from "../../governance/activeArtifact";
import { matrixUseful, compareSource, panelSupport, sourceMatrix, type MatrixCell, type PanelCell } from "../../governance/inspection";
import { groupingByKey, groupingOptions, sourceRoles, evidenceRows, type SourceRole, groupOf, currentLabel, type Grouping } from "../../governance/model";
import { useSourceNames, entityName, roleName } from "../../governance/vocabulary";
import { CandidateBars } from "./CandidateBars";
import { UsageMap } from "./UsageMap";
import type { PlanOccurrence, PlanCase, PlanLabel, PlanOutcome, AnnotationCase } from "../../types";
import { targetLegend, type OverlayTarget } from "../petal-graph/consequence/consequenceModel";
import { segment } from "./sourceContext";
import { labelKey, labelText } from "../../governance/decisionForm";
import { OUTCOME } from "../../governance/outcomeStatus";
import { documentExcerpt, interpretationTargets, sentenceAround, type ExcerptMention, phraseTree, type PhraseNode } from "../../governance/textModel";
import { normalizedRecordValue, RELATED_ROWS, rankRelatedRecords, recordHeaders, recordValuesByHeader, type RecordRelationship } from "../../lib/recordComparison";

// ── SourceContextExplorer.tsx ─────────────────────────────────────────────────────────────────
/**
 * View 2 · Source Context Explorer: the selected occurrence in its source.
 * - Tables (ordinary regions): the source table, neighbour rows and the same mention in other tables.
 * - Text (governed text cases): a document reader with the sentence, the highlighted mention and
 *   source metadata, then what each source says and the same text across contexts
 *   (ReferenceEvidenceStrip). Text is not forced into a synthetic table.
 * - Governed table cases: the same annotation evidence and provenance (ReferenceEvidenceStrip, its
 *   cell tab), above the real source table with its verified headers (TableContextView).
 */
export function SourceContextExplorer({
  selectedCaseId,
  filter,
  onStepFilter,
  onClearFilter,
  ...table
}: {
  selectedCaseId: string | null;
  /** The active View 4 group filter, if it holds any cells. */
  filter: { label: string; count: number; position: number } | null;
  onStepFilter: (delta: number) => void;
  onClearFilter: () => void;
} & ComponentProps<typeof TableContextView>) {
  const governance = useGovernance();
  // Text for a governed text case; the table renderer for table cases and ordinary (table) regions.
  const text = Boolean(governance?.caseData) && mediumOf(governance!.caseData) === "text";
  // A governed case still loading: wait for it rather than flash the table renderer.
  const loading = Boolean(governance && !governance.caseData);
  // The shared highlight (a heatmap cell, phrase, pattern or petal) is stepped through from the header,
  // which stays in view while the reader scrolls to each mention.
  const highlight = governance?.highlight;
  const highlightPosition = highlight && governance?.selectedOccurrenceId ? highlight.ids.indexOf(governance.selectedOccurrenceId) : -1;
  const stepHighlight = (delta: number) => {
    if (!highlight?.ids.length) return;
    const from = highlightPosition < 0 ? (delta > 0 ? -1 : 0) : highlightPosition;
    governance!.selectOccurrence(highlight.ids[(from + delta + highlight.ids.length) % highlight.ids.length]);
  };
  return (
    <section data-testid="source-diagnosis" data-source-kind={text ? "text" : "table"} data-selected-case-id={selectedCaseId ?? undefined} className={cx(panelSurface, viewCard, "grid min-h-0 grid-cols-[minmax(0,1fr)]", governance && !text ? "grid-rows-[auto_minmax(0,1fr)_minmax(0,1fr)]" : "grid-rows-[auto_minmax(0,1fr)]")}>
      <header className={cx(ui.viewHeader, "min-w-0")}><h2 className={cx(ui.viewTitle, "shrink-0")}><span className={ui.viewNumber}>2</span>{text ? "Document Context" : "Table Context"}</h2>
        {filter ? <FilterStepper label={filter.label} count={filter.count} position={filter.position} onStep={onStepFilter} onClear={onClearFilter} />
          : text && highlight && highlight.ids.length > 1 && <FilterStepper label={highlight.label} count={highlight.ids.length} position={highlightPosition}
            onStep={stepHighlight} onClear={() => governance!.setHighlight(null)} noun="highlighted mention" testId="highlight-stepper" />}
      </header>
      {governance && <ReferenceEvidenceStrip />}
      {!text && !loading && <TableContextView key={table.item?.annotation_id} {...table} />}
    </section>
  );
}

// ── ReferenceEvidenceStrip.tsx ────────────────────────────────────────────────────────────────
type Tab = "document" | "tree" | "usages" | "sources";

/**
 * View 2 for a governed text region, as three tabs that each fill the view:
 * - Document: close reading. The selected mention in its real text, then one compact comparison of
 *   what each source (and an annotator panel's counts) says about it; model details on demand.
 *   Exploring the item's other mentions is the other two tabs' job.
 * - Phrase tree: a word tree of the literal words after (or before) every mention of the item.
 * - Usages: a context clustergram (tree over label-blind order, entity strip, word streams, bars) filling the panel (UsageMap.tsx, decision 300).
 * - Sources: every source against every mention (agrees, another entity, NIL, no label; an
 *   annotator panel as aggregate counts), grouped by the shared context grouping.
 * A table case has no running text: its first tab ("Cell") is the same comparison for the selected
 * cell, with where the cell sits; the real table is rendered below it (SourceContextExplorer).
 * The Document / Cell tab also shows the population's recorded annotation conventions (View 3 A),
 * compact and read-only, so the source is read against the stated intent.
 * Read-only: decisions are made in View 3. Selection, grouping and highlights are shared with
 * Views 1, 3 and 4; the highlight is stepped through from View 2's header on any tab. Works with
 * no, one or several human references and with annotator panels.
 */
export function ReferenceEvidenceStrip() {
  const governance = useGovernance();
  const [tab, setTab] = useState<Tab>("document");
  const [direction, setDirection] = useState<"after" | "before">("after");
  const names = useSourceNames();
  // A newly selected mention (or a newly opened tab) is read from the top.
  const scroller = useRef<HTMLDivElement>(null);
  const selectedId = governance?.selectedOccurrenceId;
  useEffect(() => { if (scroller.current) scroller.current.scrollTop = 0; }, [selectedId, tab]);
  // "Inspect evidence" from View 4: open the Document tab on the requested occurrence and bring View 2 into view.
  const root = useRef<HTMLDivElement>(null);
  const request = governance?.focusRequest;
  useEffect(() => {
    if (request?.target !== "evidence") return;
    setTab("document");
    root.current?.scrollIntoView?.({ block: "nearest" });
    // After the Document tab renders the requested occurrence: bring its mention (or cell) into view and flash it,
    // so the jump is visible even when View 2 was already showing this source.
    let timer = 0;
    const frame = requestAnimationFrame(() => requestAnimationFrame(() => {
      const target = root.current?.querySelector<HTMLElement>("[data-testid='reader-mention'][data-selected='true'], [data-testid='cell-source']");
      if (!target) return;
      target.scrollIntoView?.({ block: "center", behavior: "smooth" });
      target.classList.remove("source-flash");
      void target.offsetWidth; // restart the animation on a repeated request
      target.classList.add("source-flash");
      target.setAttribute("data-flash", String(request.nonce));
      timer = window.setTimeout(() => target.classList.remove("source-flash"), 1600);
    }));
    return () => { cancelAnimationFrame(frame); window.clearTimeout(timer); };
  }, [request]);
  const caseData = governance?.caseData;
  // View 4's letters and colours, extended (after them) with entities only an annotator panel chose.
  const legend = useMemo(() => (caseData ? targetLegend(caseData, caseData.occurrences.flatMap((item) => item.panel?.votes.map((vote) => vote.label) ?? [])) : new Map()), [caseData]);
  if (!governance) return null;
  const { selectOccurrence, groupingKey, setGroupingKey, highlight, setHighlight, conventions } = governance;
  // The same artifact View 4 and the dock show (a refinement, a draft, the compiled proposal or the saved plan).
  const plan = activeArtifacts(governance).primary.plan;
  if (!caseData) return <div className="px-4 py-3 text-[13px] text-slate-500">Loading the source…</div>;
  const occurrence = caseData.occurrences.find((item) => item.id === selectedId);
  if (!occurrence) return null;
  const outcomes = new Map((plan?.outcomes ?? []).map((outcome) => [outcome.occurrence_id, outcome]));
  const lit = new Set(highlight?.ids ?? []);
  const grouping = groupingByKey(caseData, groupingKey);
  const table = mediumOf(caseData) === "table";
  const tabs: Array<{ id: Tab; label: string; count?: number }> = [
    { id: "document", label: table ? "Cell" : "Document" },
    ...(!table && caseData.occurrences.length >= 2 ? [{ id: "tree" as const, label: "Phrase tree", count: caseData.occurrences.length }] : []),
    ...(!table && caseData.occurrences.length >= 3 ? [{ id: "usages" as const, label: "Usages" }] : []),
    ...(matrixUseful(caseData) ? [{ id: "sources" as const, label: "Sources", count: sourceRoles(caseData).length }] : []),
  ];
  const active = tabs.some((item) => item.id === tab) ? tab : "document";
  // A branch or a source highlights its mentions across views and selects the first.
  const pick = (label: string, ids: string[] | null) => {
    setHighlight(ids ? { label, ids } : null);
    if (ids?.[0]) selectOccurrence(ids[0]);
  };
  const highlightLine = highlight && <p data-testid="tab-highlight" className="m-0 mt-2 text-[12.5px] text-[#155d8d]">
    Highlighting {lit.size}: {highlight.label} <button type="button" className={ui.link} onClick={() => setHighlight(null)}>clear</button>
  </p>;

  return (
    <div ref={root} data-testid="reference-evidence" data-tab={active} data-focus-request={request?.target === "evidence" ? request.nonce : undefined} className="grid min-h-0 min-w-0 grid-cols-[minmax(0,1fr)] grid-rows-[auto_minmax(0,1fr)]">
      <div role="tablist" aria-label="Show in View 2" className="flex gap-5 border-b border-slate-200 px-5">
        {tabs.map((item) => <button key={item.id} type="button" role="tab" id={`view2-tab-${item.id}`} aria-selected={active === item.id} aria-controls="view2-panel"
          data-testid={`view2-tab-${item.id}`} onClick={() => setTab(item.id)}
          className={cx("-mb-px border-b-2 px-0.5 pb-1.5 pt-1 text-[13.5px] font-semibold", ui.focus, active === item.id ? "border-[#1f5fb0] text-slate-900" : "border-transparent text-slate-500 hover:text-slate-800")}>
          {item.label}{item.count !== undefined && <span className="ml-1.5 font-normal tabular-nums text-slate-400">{item.count}</span>}
        </button>)}
      </div>
      <div ref={scroller} id="view2-panel" role="tabpanel" aria-labelledby={`view2-tab-${active}`}
        className={cx("min-h-0 min-w-0 overflow-auto px-5 pb-4", active !== "sources" && "flex flex-col", active === "document" && "pb-2", scrollThin)}>
        {active === "document" && <>
          {table ? <CellSource occurrence={occurrence} />
            : <DocumentReader caseData={caseData} occurrence={occurrence} outcomes={outcomes} groupingKey={groupingKey} highlighted={lit} onSelect={selectOccurrence} />}
          {conventions.some((item) => item.status !== "retracted") && (
            <div data-testid="view2-conventions" className="mt-1.5 grid shrink-0 gap-0.5 rounded-md bg-[#f5f9fd] px-2 py-1">
              {conventions.filter((item) => item.status !== "retracted").map((item) => <ConventionCard key={item.id} convention={item} compact />)}
            </div>
          )}
          {/* The passage scrolls inside its own surface so the comparison stays in view at View 2's fixed height. */}
          <div className={cx("min-h-[5.5rem] shrink overflow-auto", scrollThin)}>
            <AnnotationComparison caseData={caseData} occurrence={occurrence} legend={legend} names={names} />
          </div>
        </>}

        {active === "tree" && <>
          <div className="mt-2 flex flex-wrap items-center gap-2 text-[12.5px] text-slate-600">
            <span role="group" aria-label="Words" className="inline-flex rounded-lg bg-slate-100 p-0.5">
              <button type="button" aria-pressed={direction === "after"} data-testid="tree-after" className={segment(direction === "after")} onClick={() => setDirection("after")}>Words after</button>
              <button type="button" aria-pressed={direction === "before"} data-testid="tree-before" className={segment(direction === "before")} onClick={() => setDirection("before")}>Words before</button>
            </span>
            <span className={ui.meta}>{caseData.occurrences.length} mentions of “{occurrence.surface}”</span>
          </div>
          {highlightLine}
          <div className="mt-2 flex min-h-0 min-w-0 flex-1 flex-col">
            <PhraseTree caseData={caseData} direction={direction} legend={legend} highlighted={lit} onPick={(ids, phrase) => pick(`“${phrase}”`, ids)} fill />
          </div>
          <p data-testid="tree-legend" className={cx("m-0 mt-1.5 flex flex-wrap items-center gap-x-3", ui.meta)}>
            <span>Branches: the literal {direction === "after" ? "next" : "previous"} words; thicker = more mentions</span>
            <span className="inline-flex items-center gap-1"><span aria-hidden="true" className="flex h-[4px] w-5 overflow-hidden rounded-full">{[...legend.values()].filter((target) => target.kind === "entity").slice(0, 2).map((target) => <span key={target.key} className="flex-1" style={{ background: target.color }} />)}</span>entity under review</span>
            <span className="inline-flex items-center gap-1"><span aria-hidden="true" className="h-1.5 w-1.5 rounded-full" style={{ background: ui.disagree }} />sources disagree</span>
            <span>Click a phrase to highlight its mentions</span>
          </p>
        </>}

        {active === "usages" && <>
          {highlightLine}
          <UsageMap caseId={governance.caseId} caseData={caseData} selectedId={occurrence.id} legend={legend} highlighted={lit} onSelect={selectOccurrence}
            onPick={(label, ids) => pick(label, ids)} />
        </>}

        {active === "sources" && <>
          <div className="mt-2 flex flex-wrap items-center gap-2 text-[12.5px] text-slate-600">
            <label className="inline-flex items-center gap-1.5">Group by
              <select data-testid="grouping-select" aria-label="Group mentions by" value={grouping.key} onChange={(event) => setGroupingKey(event.target.value)}
                className="rounded-md border border-slate-200 bg-white px-1.5 py-1 text-[12.5px]">
                {groupingOptions(caseData).map((option) => <option key={option.key} value={option.key}>{option.label}</option>)}
              </select>
            </label>
            <span className={ui.meta}>{caseData.occurrences.length} mentions · {sourceRoles(caseData).length} sources</span>
          </div>
          {highlightLine}
          <p className="mb-1 mt-2 text-[12.5px] leading-relaxed text-slate-600">
            Each <strong>column</strong> is one occurrence; each <strong>row</strong> is an annotation source. Compare it to the current annotation (first row). Select a column to inspect that mention.
          </p>
          <SourceMatrix caseData={caseData} occurrence={occurrence} legend={legend} names={names} grouping={grouping} lit={lit} onPick={pick} onSelect={selectOccurrence} />
        </>}
      </div>
    </div>
  );
}

/** Where a table cell sits: its value, column header, table and caption, with the header's provenance. */
function CellSource({ occurrence }: { occurrence: PlanOccurrence }) {
  const cell = occurrence.cell;
  if (!cell) return null;
  const header = cell.headers[cell.column_index];
  return <div data-testid="cell-source" className="mt-2 grid gap-0.5 text-[12.5px] text-slate-600">
    <p className="m-0 truncate"><b className="text-[15px] text-slate-900">{occurrence.surface}</b> <span>in column <b className="text-slate-800">{header}</b> · row {cell.row_index} · table {cell.table_id}</span></p>
    <p className="m-0 truncate" title={String(cell.provenance.headers ?? "")}>{cell.caption ? <>Caption “{cell.caption}” · </> : "No caption · "}headers from the original table, verified</p>
  </div>;
}

// ── AnnotationComparison.tsx ──────────────────────────────────────────────────────────────────
type Props = { caseData: PlanCase; occurrence: PlanOccurrence; legend: Map<string, OverlayTarget>; names: (source: string) => string };

const ROW = "grid grid-cols-[minmax(0,2fr)_minmax(0,3fr)] items-center gap-3 px-2.5 py-1";

/**
 * One mention's annotations side by side: one row per source (the annotation under review first,
 * then human references, the annotator panel's published counts, then other AI suggestions). An
 * entity is its View 4 swatch and name; the same letter means the same entity. NIL, no label and
 * (for a panel) no mention stay distinct. Definitions sit behind the info button; model scores, KB
 * ids and the AI's other candidates behind "Model details". Read-only.
 */
export function AnnotationComparison({ caseData, occurrence, legend, names }: Props) {
  const roles = sourceRoles(caseData);
  const rows = roles.filter((role) => role.kind !== "prediction").map((role) => ({ role, ...compareSource(caseData, occurrence, role) }));
  const suggestions = roles.filter((role) => role.kind === "prediction").map((role) => ({ role, ...compareSource(caseData, occurrence, role) })).filter((row) => row.label);
  const support = panelSupport(caseData, occurrence);
  const spans = new Map<string, number>();
  for (const vote of occurrence.panel?.votes ?? []) spans.set(vote.surface, (spans.get(vote.surface) ?? 0) + vote.annotators);
  const states = new Set([...rows, ...suggestions].map((row) => row.state));

  const entity = (label: PlanLabel, testId?: string) => <span className="inline-flex min-w-0 items-center gap-2">
    <TargetSwatch target={legend.get(labelKey(label))} size={16} />
    <span data-testid={testId} title={labelText(label)} className="truncate text-[13.5px] font-semibold text-slate-800">{label.kind === "nil" ? "NIL" : entityName(label)}</span>
  </span>;
  const row = (item: { role: SourceRole; state: string; label: PlanLabel | null }) => (
    <li key={item.role.name} data-testid="comparison-row" data-source={item.role.name} data-state={item.state} data-current={item.state === "current" || undefined}
      className={cx(ROW, "rounded-md", item.state === "current" && "bg-[#eef5fc]")}>
      <SourceName icon={item.role.ai ? Bot : UserRound} title={`${roleName(item.role)}: ${names(item.role.name)}${item.role.description ? `\n${item.role.description}` : ""}`}>
        {names(item.role.name)}{item.state === "current" && <span className="ml-1.5 font-normal text-[#1f5fb0]">current</span>}
      </SourceName>
      {item.label ? entity(item.label, item.state === "current" ? "evidence-current" : "comparison-entity")
        : <span data-testid="evidence-unlabelled" className="inline-flex items-center gap-2 text-[13px] text-slate-500"><CircleDashed size={16} aria-hidden="true" className="text-slate-400" />No label</span>}
    </li>
  );

  return (
    <section data-testid="annotation-comparison" aria-label="Annotation comparison" className="mt-2">
      <div className="mb-1 flex items-center gap-1.5">
        <h4 className={cx("m-0", ui.label)}>Annotation comparison</h4>
        <Tooltip arrow placement="top" title={<HowToRead missing={states.has("missing")} nil={states.has("nil") || Boolean(support?.labels.some((entry) => entry.label.kind === "nil"))}
          noMention={Boolean(support?.unmarked)} panel={Boolean(support)} />}>
          <button type="button" data-testid="comparison-info" aria-label="How to read this comparison" className={cx("grid h-6 w-6 place-items-center rounded-full text-slate-400 hover:text-slate-700", ui.focus)}>
            <Info size={15} aria-hidden="true" />
          </button>
        </Tooltip>
      </div>
      <ul aria-label="What each source says about this mention" className="m-0 list-none space-y-0.5 p-0">
        {rows.slice(0, 1).map(row)}
        {rows.slice(1).map(row)}
        {support && <li data-testid="annotator-panel" data-disagreement={occurrence.panel!.disagreement} className={cx(ROW, "items-start")}>
          <SourceName icon={UsersRound} title={`${support.size} anonymous annotators; only their counts per label are published`}>Annotators</SourceName>
          <span className="flex min-w-0 flex-col gap-1">
            {support.labels.map((entry) => <span key={entry.key} data-testid="annotator-vote" data-annotators={entry.annotators} className="inline-flex min-w-0 items-center gap-2">
              <Count n={entry.annotators} size={support.size} color={legend.get(entry.key)?.color} />
              {entity(entry.label)}
            </span>)}
            {support.unmarked > 0 && <span data-testid="annotator-detection" data-unmarked={support.unmarked} className="inline-flex items-center gap-2 text-[13px] text-slate-600">
              <Count n={support.unmarked} size={support.size} hollow />No mention marked
            </span>}
            {spans.size > 1 && <span data-testid="annotator-span" className={ui.meta}>
              Spans differ: {[...spans.entries()].map(([text, n]) => `“${text}” ${n}`).join(" · ")}
            </span>}
          </span>
        </li>}
        {suggestions.map(row)}
      </ul>
      <CandidateBars key={occurrence.id} caseData={caseData} occurrence={occurrence} sourceName={names} />
      <ModelDetails caseData={caseData} occurrence={occurrence} names={names} />
    </section>
  );
}

function SourceName({ icon: Icon, title, muted = false, children }: { icon: typeof Bot; title?: string; muted?: boolean; children: ReactNode }) {
  return <span title={title} className={cx("inline-flex min-w-0 items-center gap-2 text-[13px]", muted ? "text-slate-500" : "font-medium text-slate-700")}>
    <Icon size={15} aria-hidden="true" className="shrink-0 text-slate-400" /><span className="truncate">{children}</span>
  </span>;
}

/** n of `size` as a short bar of cells and "n/size": counts only, never individual annotators. */
function Count({ n, size, color, hollow = false }: { n: number; size: number; color?: string; hollow?: boolean }) {
  return <span role="img" aria-label={`${n} of ${size} annotators`} className="inline-flex shrink-0 items-center gap-1.5">
    <span className="inline-flex gap-[2px]" aria-hidden="true">
      {Array.from({ length: size }, (_, index) => <span key={index} className={cx("h-3 w-1.5 rounded-[1px]", index >= n ? "bg-slate-200" : hollow && "border border-dashed border-slate-500")}
        style={index < n && !hollow ? { background: color ?? "#475569" } : undefined} />)}
    </span>
    <span className="w-7 text-[12px] tabular-nums text-slate-500">{n}/{size}</span>
  </span>;
}

/** Definitions, shown on demand and only those this mention needs. */
function HowToRead({ missing, nil, noMention, panel }: { missing: boolean; nil: boolean; noMention: boolean; panel: boolean }) {
  return <span className="block max-w-[19rem] space-y-1 text-[12.5px] leading-snug">
    <span className="block">The same letter and colour mean the same entity. Rows show who chose what, not which is correct.</span>
    {(noMention || nil) && <span data-testid="nil-vs-mention-note" className="block">
      {noMention && "No mention marked: those annotators did not select this span as an entity. "}
      NIL is different: the span is a mention, but no knowledge-base entity fits it.</span>}
    {missing && <span className="block">No label: that reference did not annotate this span.</span>}
    {panel && <span className="block">Annotator counts are the dataset's published totals; who chose what is not recorded.</span>}
  </span>;
}

/** Each source's label with its KB id and model score, closed by default (the candidates are plotted above). */
function ModelDetails({ caseData, occurrence, names }: Omit<Props, "legend">) {
  const rows = evidenceRows(caseData, occurrence);
  return <details data-testid="reference-sources-details" className="group">
    <Summary className="py-1.5">Model details</Summary>
    <table className="w-full border-collapse text-[12.5px]" aria-label="Each source's label with its id and model score">
      <tbody>
        {rows.map((row) => (
          <tr key={`${row.kind}:${row.source}`} data-testid={`reference-label-${row.source}`} data-kind={row.kind} data-disagrees={row.differs || undefined}>
            <th scope="row" className="w-[42%] py-0.5 pr-2 text-left align-top font-medium text-slate-700">{names(row.source)} <span className="font-normal text-slate-500">{row.kind === "working" ? "current" : roleName(row).toLowerCase()}</span></th>
            <td className="py-0.5 align-top text-slate-700">{labelText(row.label)}{row.score !== null && <span className="ml-1.5 tabular-nums text-slate-500">score {row.score.toFixed(2)}</span>}</td>
          </tr>
        ))}
      </tbody>
    </table>
    {rows.some((row) => row.score !== null) && <p className={cx("m-0 mt-1.5", ui.meta)}>Scores are the model's own ranking scores, not calibrated probabilities.</p>}
  </details>;
}

// ── DocumentReader.tsx ────────────────────────────────────────────────────────────────────────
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

type DocumentReaderProps = {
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
export function DocumentReader({ caseData, occurrence, outcomes, groupingKey, highlighted = new Set(), onSelect }: DocumentReaderProps) {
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

  // Sized to its text, up to 58% of View 2 (longer passages scroll inside the card): no empty space under a short comment.
  return <article data-testid="document-reader" aria-label="Source document" className="flex max-h-[58%] min-h-0 shrink-0 flex-col pt-2">
    <header className="flex shrink-0 items-start gap-2">
      <h3 title={occurrence.document_title ? `${occurrence.document_title}\n${occurrence.document_id}` : occurrence.document_id}
        className="m-0 min-w-0 flex-1 whitespace-normal break-words text-[14px] font-semibold leading-snug text-slate-900 [overflow-wrap:anywhere]">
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

    <div className="mt-1.5 flex min-h-0 flex-col rounded-xl border border-[#e8e2d6] bg-[#fcfbf8] px-4 py-2.5 shadow-[0_2px_10px_rgba(75,65,45,0.035)]">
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

// ── TableContextView.tsx ──────────────────────────────────────────────────────────────────────
function matrix(value: unknown): unknown[][] {
  return Array.isArray(value) && value.every(Array.isArray) ? value as unknown[][] : [];
}

function text(value: unknown) {
  if (value === null || value === undefined || value === "") return "—";
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}

function entityKey(item: AnnotationCase) {
  return item.current_predicted_entity?.uri || item.current_predicted_entity?.entity_id || "";
}

function entityLabel(item: AnnotationCase) {
  return item.current_predicted_entity?.label ?? item.current_predicted_entity?.entity_id ?? "No stored entity";
}

function relationSummary(relationship: RecordRelationship) {
  const parts = [
    relationship.sameMention ? "same mention" : "",
    relationship.sameEntity ? "same entity" : "",
    relationship.sharedFields.length ? `${relationship.sharedFields.length} exact context ${relationship.sharedFields.length === 1 ? "field" : "fields"}` : "",
  ].filter(Boolean);
  return parts.join(" · ") || "same contextual neighborhood";
}

function MatchFingerprint({ focus, candidate, headers }: { focus: AnnotationCase; candidate: AnnotationCase; headers: string[] }) {
  const focusValues = recordValuesByHeader(focus);
  const candidateValues = recordValuesByHeader(candidate);
  const targetHeader = normalizedRecordValue(recordHeaders(focus)[focus.column_index]);
  return (
    <span className="inline-flex gap-px" aria-hidden="true">
      {headers.map((header, index) => {
        const key = normalizedRecordValue(header);
        const left = normalizedRecordValue(focusValues.get(key));
        const right = normalizedRecordValue(candidateValues.get(key));
        const target = key === targetHeader;
        const available = Boolean(left && right);
        const matched = available && left === right;
        // Real tables repeat headers ("Member · Party · Member · Party"): the position keeps keys unique.
        return <span key={`${index}:${key}`} className={cx("h-2 w-2 rounded-[2px] border", target ? "border-[#176ca6]/30 bg-[#dcecf8]" : !available ? "border-slate-200 bg-[repeating-linear-gradient(135deg,#f8fafc_0_2px,#dfe5eb_2px_3px)]" : matched ? "border-emerald-600/30 bg-emerald-200" : "border-slate-200 bg-white")} />;
      })}
    </span>
  );
}

const FINGERPRINT_HELP = "Fingerprint: one square per column; blue = the mention's column, green = same value as the selected row, hatched = no value. The count is how many values match.";

// A full-width divider that says where the rows below come from.
function SectionRow({ testId, span, title, detail, hint }: { testId: string; span: number; title: string; detail?: string; hint?: string }) {
  const content = <span className="flex min-w-0 items-baseline gap-1.5"><span className="shrink-0 text-[8.5px] font-bold text-slate-600">{title}</span>{detail && <span className="truncate text-[8px] font-medium text-slate-400">{detail}</span>}</span>;
  return <tr data-testid={testId}><th colSpan={span} scope="colgroup" className="border-b border-slate-200 bg-slate-100/80 px-1.5 py-[3px] text-left">{hint ? <Tooltip title={hint} arrow>{content}</Tooltip> : content}</th></tr>;
}

type DisplayRow = {
  id: string;
  kind: "focus" | "neighbor" | "related";
  label: string;
  values: unknown[];
  item?: AnnotationCase;
  relationship?: RecordRelationship;
};

export type InspectedEntity = { id: string; label: string; chosen: boolean };

type TableContextViewProps = {
  item: AnnotationCase | null;
  highlightedColumns?: number[];
  // The entity inspected or chosen in View 4; related records already linked to it are marked.
  inspectedEntity?: InspectedEntity | null;
  relatedCases?: AnnotationCase[];
  onRelatedCaseSelect?: (caseId: string) => void;
};

export function TableContextView({ item, highlightedColumns = [], relatedCases = [], onRelatedCaseSelect, inspectedEntity = null }: TableContextViewProps) {
  const sourceViewport = useRef<HTMLDivElement>(null);
  const selectedCell = useRef<HTMLTableCellElement>(null);
  useLayoutEffect(() => {
    const viewport = sourceViewport.current;
    const cell = selectedCell.current;
    if (!viewport || !cell) return;
    const centerSelected = () => {
      if (!viewport.clientWidth) return;
      const bounds = viewport.getBoundingClientRect();
      const target = cell.getBoundingClientRect();
      if (target.left < bounds.left || target.right > bounds.right) {
        viewport.scrollLeft += target.left - bounds.left - (viewport.clientWidth - target.width) / 2;
      }
    };
    centerSelected();
    const observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(centerSelected);
    observer?.observe(viewport);
    return () => observer?.disconnect();
  }, [item?.annotation_id, item?.column_index]);
  if (!item) return <div className={cx("flex h-full items-center justify-center p-4 text-center", labelTextTableContextView)}>Select a case in the map to inspect its source table.</div>;

  const allHeaders = recordHeaders(item);
  const sourceProvenance = item.table_context.source_header_provenance as Record<string, unknown> | undefined;
  const recovered = sourceProvenance?.verified === true;
  const selectedHeaderVerified = recovered && Boolean((item.table_context.headers as unknown[] | undefined)?.[item.column_index]);
  const visibleIndexes = allHeaders.map((_, index) => index);
  const visibleHeaders = visibleIndexes.map((index) => allHeaders[index]);
  const selectedValues = Array.isArray(item.row_context.values) ? item.row_context.values : [];
  const neighbors = matrix(item.row_context.neighboring_rows);
  const targetOffset = typeof item.row_context.target_row_offset === "number" ? item.row_context.target_row_offset : 0;
  const localRows: DisplayRow[] = neighbors.flatMap((row, index) => index === targetOffset ? [] : [{
    id: `neighbor:${index}`,
    kind: "neighbor" as const,
    label: `row ${item.row_index + index - targetOffset} · ${index < targetOffset ? "above" : "below"}`,
    values: row,
  }]);
  const rankedRelated = rankRelatedRecords(item, relatedCases).slice(0, RELATED_ROWS);
  const relatedRows: DisplayRow[] = rankedRelated.map(({ candidate, relationship }) => {
    const byHeader = recordValuesByHeader(candidate);
    const aligned = allHeaders.map((header) => byHeader.get(normalizedRecordValue(header)));
    // Tables whose headers differ (generic col0/col1, or none) cannot align by name; align by
    // position around the mention instead, so the other table's mention sits under this one.
    const theirs = Array.isArray(candidate.row_context.values) ? candidate.row_context.values : [];
    const byPosition = allHeaders.map((_, index) => theirs[candidate.column_index + index - item.column_index]);
    const filled = (values: unknown[]) => values.filter((value) => normalizedRecordValue(value)).length;
    return {
      id: candidate.annotation_id,
      kind: "related",
      label: entityLabel(candidate),
      values: filled(aligned) >= filled(byPosition) ? aligned : byPosition,
      item: candidate,
      relationship,
    };
  });
  const linkedToInspected = (candidate?: AnnotationCase) =>
    Boolean(inspectedEntity && candidate && entityKey(candidate) === inspectedEntity.id);
  // Source order: the rows above, the selected row, then the rows below (up to two each side).
  const focusRow: DisplayRow = { id: item.annotation_id, kind: "focus", label: `row ${item.row_index} · selected`, values: selectedValues, item };
  const rows: DisplayRow[] = [
    ...localRows.filter((row) => Number(row.id.split(":")[1]) < targetOffset),
    focusRow,
    ...localRows.filter((row) => Number(row.id.split(":")[1]) > targetOffset),
  ];
  const shortTable = (candidate: AnnotationCase) => candidate.table_id.split(":").pop() ?? candidate.table_id;
  const columnCount = visibleHeaders.length + 1;

  // Wide enough for "Table XXXXXXXX · row N", and for the fingerprint (9px per column) plus its
  // "N match" count beside it.
  const recordWidth = Math.max(118, visibleHeaders.length * 9 + 58);
  const renderRow = (row: DisplayRow, rowIndex: number) => {
    const related = row.kind === "related" && row.item && row.relationship;
    const summary = row.relationship ? relationSummary(row.relationship) : row.kind === "focus" ? `Linked to ${entityLabel(item)}` : "same table";
    const rowLinked = row.kind === "related" && linkedToInspected(row.item);
    const matches = row.relationship?.sharedFields.length ?? 0;
    return <tr key={row.id} data-case-id={row.item?.annotation_id} aria-current={row.kind === "focus" ? "true" : undefined} data-testid={row.kind === "related" ? `related-record-${row.id}` : undefined} data-entity-linked={rowLinked || undefined} className={cx(row.kind === "focus" ? "bg-[#f0f7fc]" : rowIndex % 2 ? "bg-white" : "bg-slate-50/55")}>
      <th scope="row" className="border-b border-r border-slate-200 px-1 py-0.5 text-left align-middle">
        {related ? <button type="button" className="block w-full min-w-0 text-left" onClick={() => onRelatedCaseSelect?.(row.item!.annotation_id)} aria-label={`Inspect related record ${row.item!.surface_value} in table ${shortTable(row.item!)} row ${row.item!.row_index}, linked to ${entityLabel(row.item!)}; ${summary}`}>
          <span className="flex min-w-0 items-center gap-1 text-[9px] font-bold text-slate-700">{rowLinked && <Tooltip title={`Already linked to ${inspectedEntity!.label}`} arrow><span data-testid={`related-entity-linked-${row.id}`} aria-label={`Already linked to ${inspectedEntity!.label}`} className="h-2 w-2 shrink-0 rounded-full border-[1.5px] border-violet-600" /></Tooltip>}<span className="truncate">Table {shortTable(row.item!)} · row {row.item!.row_index}</span></span>
          <Tooltip title={`Linked to ${entityLabel(row.item!)} · ${summary}. ${FINGERPRINT_HELP}`} arrow><span className="mt-px flex items-center justify-between gap-1"><MatchFingerprint focus={item} candidate={row.item!} headers={visibleHeaders} /><span className="shrink-0 text-[7.5px] font-semibold text-slate-400">{matches ? `${matches} match` : "context"}</span></span></Tooltip>
        </button> : <><span className={cx("block text-[9px] font-bold", row.kind === "focus" ? "text-[#155d8d]" : "text-slate-500")}>{row.label}</span><span className="block truncate text-[7.5px] font-medium text-slate-400">{summary}</span></>}
      </th>
      {visibleIndexes.map((columnIndex, visibleIndex) => {
        const value = row.values[columnIndex];
        const focusValue = selectedValues[columnIndex];
        const target = columnIndex === item.column_index;
        const exact = row.kind !== "focus" && Boolean(normalizedRecordValue(value)) && normalizedRecordValue(value) === normalizedRecordValue(focusValue);
        const evidenceFocused = row.kind === "focus" && highlightedColumns.includes(columnIndex);
        return <td key={columnIndex} ref={row.kind === "focus" && target ? selectedCell : undefined} data-testid={row.kind === "focus" && target ? "selected-source-cell" : row.kind === "focus" && evidenceFocused ? `evidence-source-cell-${columnIndex}` : undefined} data-evidence-focused={evidenceFocused || undefined} className={cx("whitespace-normal break-words border-b border-r border-slate-200 px-1 py-0.5 align-middle text-[10px] leading-tight tabular-nums [overflow-wrap:anywhere]", row.kind === "focus" && target ? "bg-[#cfe5f6] font-bold text-[#0b4a7a] ring-1 ring-inset ring-[#176ca6]/30" : exact && !target ? "bg-emerald-50 font-semibold text-emerald-900" : target ? "bg-[#f4f8fb] text-slate-700" : "text-slate-600", evidenceFocused && "!bg-[#dceffb] !text-[#155d8d] ring-2 ring-inset ring-[#328dc5]", visibleIndex === visibleIndexes.length - 1 && "border-r-0")} title={text(value).length > 16 ? text(value) : undefined}><span className="block truncate">{text(value)}</span></td>;
      })}
    </tr>;
  };
  return (
    <div data-testid="table-context" data-selected-case-id={item.annotation_id} className="grid h-full min-h-0 min-w-0 grid-cols-[minmax(0,1fr)] grid-rows-[auto_minmax(0,1fr)] overflow-hidden">
      <div className="flex min-w-0 items-center gap-1 border-b border-slate-200/80 px-1.5 py-0.5">
        {/* One plain locator: which source table, and which row of it, the selected cell sits in
            (its column is already highlighted in the header). */}
        <Tooltip title={`${item.table_id} · row ${item.row_index}, column ${item.column_index}`} arrow><Chip data-testid="table-context-locator" size="small" variant="outlined" label={`Table ${item.table_id.split(":").pop()} · row ${item.row_index}`} className="!h-5 !min-w-0 !max-w-[180px] !border-slate-200 !bg-slate-50 !text-[9px] !font-semibold [&_.MuiChip-label]:!truncate" /></Tooltip>
        {sourceProvenance && <Tooltip title={recovered ? `${String(sourceProvenance.source)} · ${Math.round(Number(sourceProvenance.equal_cell_fraction || 0) * 100)}% matching source cells; individual columns checked` : String(sourceProvenance.reason || "Source alignment unavailable")} arrow><span data-testid="source-header-provenance" className={cx("shrink-0 text-[9px] font-semibold", selectedHeaderVerified ? "text-emerald-700" : "text-amber-700")}>{selectedHeaderVerified ? "Original header · verified" : recovered ? "Target header unavailable" : "Headers unavailable"}</span></Tooltip>}
        <Tooltip title="Green cells hold the same value as the selected row. All stored source columns are shown." arrow>
          <span className="ml-auto inline-flex shrink-0 items-center gap-1 text-[8.5px] font-semibold text-slate-400"><span className="h-2 w-2 rounded-sm border border-emerald-600/30 bg-emerald-200" />{relatedRows.length} in other tables</span>
        </Tooltip>
      </div>

      <div ref={sourceViewport} data-testid="source-context-viewport" className="min-h-0 min-w-0 max-h-full w-full self-start overflow-auto p-0.5">
        <table data-testid="source-context-table" style={{ minWidth: recordWidth + visibleHeaders.length * 112, width: "100%" }} className={cx("table-fixed border-separate border-spacing-0 overflow-hidden border border-slate-200", bodyText)}>
          <colgroup><col style={{ width: recordWidth }} />{visibleHeaders.map((header, index) => <col key={`${header}-${index}`} className="w-[112px]" />)}</colgroup>
          <thead><tr>
            <th className="sticky left-0 top-0 z-20 border-b border-r border-slate-200 bg-slate-50 px-1 py-1 text-left text-[9px] font-bold uppercase tracking-[.03em] text-slate-500">Row</th>
            {visibleHeaders.map((header, visibleIndex) => <th key={`${header}-${visibleIndex}`} className={cx("sticky top-0 z-10 whitespace-normal break-words border-b border-r border-slate-200 px-1.5 py-1 text-left text-[10px] font-bold leading-tight", visibleIndexes[visibleIndex] === item.column_index ? "bg-[#dcecf8] text-[#155d8d]" : "bg-slate-50 text-slate-600", highlightedColumns.includes(visibleIndexes[visibleIndex]) && "!bg-[#e0f1fc] !text-[#155d8d] border-b-2 border-b-[#328dc5]")} title={header}><span className="line-clamp-2">{header}</span></th>)}
          </tr></thead>
          <tbody>
            <SectionRow testId="table-context-section-source" span={columnCount} title={`This table · ${shortTable(item)}`} />
            {rows.map((row, rowIndex) => renderRow(row, rowIndex))}
            <SectionRow testId="table-context-section-related" span={columnCount} title={`Same mention in other tables · ${relatedRows.length}`} detail={relatedRows.length ? `other cells reading “${item.surface_value}”, most similar rows first` : undefined} hint={FINGERPRINT_HELP} />
            {relatedRows.map((row, rowIndex) => renderRow(row, rowIndex))}
            {/* Fewer than the usual rows only when the dataset has no more: say so rather than pad. */}
            {relatedRows.length < RELATED_ROWS && <tr data-testid="table-context-related-exhausted"><td colSpan={columnCount} className="border-b border-slate-200 px-1.5 py-1.5 text-[9.5px] text-slate-400">
              {relatedRows.length ? `No other table in this dataset contains “${item.surface_value}”.` : `“${item.surface_value}” appears in no other table of this dataset.`}
            </td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// ── SourceMatrix.tsx ──────────────────────────────────────────────────────────────────────────
/** Agreement with the annotation under review is quiet; only a different answer takes a hue. */
const AGREE = "#dde3ea";
const CELL = 16;

type SourceMatrixProps = {
  caseData: PlanCase;
  occurrence: PlanOccurrence;
  legend: Map<string, OverlayTarget>;
  names: (source: string) => string;
  grouping: Grouping;
  lit: Set<string>;
  onPick: (label: string, ids: string[] | null) => void;
  onSelect: (occurrenceId: string) => void;
};

function cellStyle(cell: MatrixCell, legend: Map<string, OverlayTarget>) {
  if (cell.state === "missing") return { background: "transparent", boxShadow: "inset 0 -1px 0 #e2e8f0" };
  if (cell.state === "agree") return { background: AGREE };
  if (cell.state === "nil" || cell.label?.kind !== "entity") return { background: "#ffffff", boxShadow: "inset 0 0 0 1px #475569" };
  return { background: legend.get(labelKey(cell.label))?.color ?? "#a9a8a1" };
}

const cellText = (cell: MatrixCell) => cell.state === "missing" ? "no label" : cell.state === "agree" ? `agrees (${entityName(cell.label!)})` : labelText(cell.label!);

/** n of a panel's annotators chose the label under review: one neutral hue, light (none) to dark (all). */
const panelShade = (chose: number, size: number) => panelRamp(size ? chose / size : 0);
const panelRamp = interpolateLab("#ffffff", "#334155");

function PanelMark({ cell }: { cell?: PanelCell }) {
  if (!cell) return <span className="block w-full" style={{ height: CELL, boxShadow: "inset 0 -1px 0 #e2e8f0" }} />;
  return <span data-testid="matrix-panel-cell" data-chose={cell.chose} className="block w-full rounded-[1px]"
    style={{ height: CELL, background: panelShade(cell.chose, cell.size), boxShadow: cell.chose === 0 ? "inset 0 0 0 1px #cbd5e1" : undefined }} />;
}

/**
 * Annotation comparison (AnnoXplorer's aligned annotation layers, one band per source): every
 * source as a row, every mention of this item as a column, grouped by the shared context grouping
 * and in text order. Each cell says how that source's label compares with the annotation under
 * review: agrees (quiet grey), another entity (its View 4 colour), NIL (outlined), or no label
 * (empty). A published annotator panel adds one row of aggregate counts: how many of its anonymous
 * annotators chose the label under review. A column opens its mention; a source name highlights
 * the mentions where that source differs. Read-only.
 */
export function SourceMatrix({ caseData, occurrence, legend, names, grouping, lit, onPick, onSelect }: SourceMatrixProps) {
  const { blocks, rows, panel } = useMemo(() => sourceMatrix(caseData, grouping), [caseData, grouping]);
  const panelSize = panel ? Math.max(...[...panel.values()].map((cell) => cell.size)) : 0;
  const dense = caseData.occurrences.length > 60;
  const gap = blocks.length > 30 ? "gap-px" : "gap-[3px]";
  const anyNil = rows.some((row) => row.role.kind !== "working" && [...row.cells.values()].some((cell) => cell.state === "nil"));
  const anyMissing = rows.some((row) => row.missing > 0);

  return <div data-testid="source-matrix" className="mt-2">
    <div data-testid="matrix-legend" className="mb-3 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-lg bg-slate-50 px-3 py-2 text-[12px] text-slate-700">
      <span className="inline-flex items-center gap-1"><span className="h-3 w-3 rounded-[2px]" style={{ background: AGREE }} /> same as current link</span>
      <span className="inline-flex items-center gap-1"><span className="h-3 w-3 rounded-[2px]" style={{ background: [...legend.values()].find((target) => target.kind === "entity")?.color ?? "#6250d6" }} /> entity target (first row / changed answer)</span>
      <span className="inline-flex items-center gap-1"><SourceMark ai={false} size={10} /> human <SourceMark ai size={10} /> AI</span>
      {anyNil && <span className="inline-flex items-center gap-1"><span className="h-3 w-3 rounded-[2px] border border-slate-500 bg-white" /> NIL: mention, no entity</span>}
      {anyMissing && <span className="inline-flex items-center gap-1"><span className="h-3 w-3 border-b border-slate-300 bg-transparent" /> no annotation</span>}
      {panel && <span className="inline-flex items-center gap-1">Annotators choosing current link
        {Array.from({ length: panelSize + 1 }, (_, n) => <span key={n} className="inline-flex items-center gap-0.5"><span className="h-3 w-3 rounded-[1px] border border-slate-300" style={{ background: panelShade(n, panelSize) }} />{n}</span>)}
      </span>}
    </div>
    <div className="mb-2 flex flex-wrap gap-x-3 gap-y-1 text-[11.5px] text-slate-600">
      {[...legend.values()].filter((target) => target.kind === "entity").slice(0, 4).map((target) =>
        <span key={target.key} className="inline-flex max-w-[46%] items-center gap-1" title={target.text}>
          <span className="inline-grid h-4 min-w-4 place-items-center rounded text-[9px] font-semibold text-white" style={{ background: target.color }}>{target.letter}</span>
          <span className="truncate">{target.text}</span>
        </span>)}
    </div>
    <div className="grid grid-cols-[minmax(0,9.5rem)_minmax(0,1fr)] gap-x-2">
      <span />
      <div aria-hidden="true" className={cx("flex", gap)}>
        {blocks.map((block) => <span key={block.value} title={block.label} className="min-w-[3px] truncate border-b border-slate-300 pb-px text-[11px] leading-tight text-slate-500"
          style={{ flexGrow: block.occurrences.length, flexBasis: 0 }}>{block.occurrences.length >= 4 ? block.label : " "}</span>)}
      </div>
      <div className="mt-1 flex flex-col gap-[3px]">
        {rows.map((row) => {
          const label = `${names(row.role.name)} ${row.role.kind === "working" ? "current annotation" : roleName(row.role).toLowerCase()}`;
          return <div key={row.role.name} className="flex items-center gap-1 text-[12px] leading-none text-slate-700" style={{ height: CELL }}>
            <SourceMark ai={row.role.ai} size={8} title={row.role.ai ? "AI source" : "Human source"} />
            {row.differs.length > 0
              ? <button type="button" data-testid={`matrix-source-${row.role.name}`} title={`${label}\nDiffers on ${row.differs.length}${row.missing ? ` · no label on ${row.missing}` : ""}\nClick to highlight where it differs`}
                onClick={() => onPick(`${names(row.role.name)} differs`, row.differs)} className={cx("min-w-0 truncate rounded text-left hover:underline", ui.focus)}>
                {names(row.role.name)} <span className="tabular-nums" style={{ color: ui.disagree }}>≠{row.differs.length}</span></button>
              : <span data-testid={`matrix-source-${row.role.name}`} title={`${label}${row.missing ? `\nNo label on ${row.missing}` : ""}`} className="min-w-0 truncate">
                {names(row.role.name)}{row.role.kind === "working" && <span className="text-slate-400"> · current</span>}</span>}
          </div>;
        })}
        {panel && <div data-testid="matrix-panel-row" className="flex items-center gap-1 text-[12px] leading-none text-slate-700" style={{ height: CELL }}
          title={`Anonymous annotator panel: how many of ${panelSize} chose the label under review (aggregate counts only)`}>
          <span aria-hidden="true" className="inline-block h-2 w-2 rounded-[1px]" style={{ background: panelShade(2, 3) }} />Annotators <span className="text-slate-400">(current link, of {panelSize})</span>
        </div>}
      </div>
      <div role="group" aria-label="Each source's label, per mention" className={cx("mt-1 flex", gap)}>
        {blocks.map((block) => <div key={block.value} data-testid="matrix-block" title={block.label} className={cx("flex min-w-[3px]", dense ? "gap-0" : "gap-px")} style={{ flexGrow: block.occurrences.length, flexBasis: 0 }}>
          {block.occurrences.map((item) => {
            const selected = item.id === occurrence.id;
            const describe = [`${item.document_title || item.document_id}`, `Under review: ${entityName(currentLabel(caseData, item))}`,
              ...rows.filter((row) => row.role.kind !== "working").map((row) => `${names(row.role.name)}: ${cellText(row.cells.get(item.id)!)}`),
              ...(panel?.get(item.id) ? [`Annotators: ${panel.get(item.id)!.chose} of ${panel.get(item.id)!.size} chose it; ${panel.get(item.id)!.marked} marked a mention`] : [])].join("\n");
            return <button key={item.id} type="button" data-testid="matrix-mention" data-occurrence={item.id} data-selected={selected || undefined} data-highlighted={lit.has(item.id) || undefined}
              title={describe} aria-label={`${selected ? "Selected mention" : "Mention"}: ${describe.replace(/\n/g, "; ")}`} onClick={() => onSelect(item.id)}
              className={cx("flex min-w-px flex-1 flex-col gap-[3px] rounded-[2px] hover:opacity-80", ui.focus)}
              style={{ boxShadow: [selected ? "0 0 0 1.5px #0f172a" : "", lit.has(item.id) ? `0 3px 0 ${ui.disagree}` : ""].filter(Boolean).join(", ") || undefined }}>
              {rows.map((row) => {
                const cell = row.cells.get(item.id)!;
                return <span key={row.role.name} data-testid="matrix-cell" data-state={cell.state} className="block w-full rounded-[1px]"
                  style={{ height: CELL, ...(cell.state === "current" ? { background: legend.get(labelKey(cell.label!))?.color ?? "#a9a8a1", boxShadow: cell.label?.kind === "entity" ? undefined : "inset 0 0 0 1px #475569" } : cellStyle(cell, legend)) }} />;
              })}
              {panel && <PanelMark cell={panel.get(item.id)} />}
            </button>;
          })}
        </div>)}
      </div>
    </div>
    <p className="mb-0 mt-2 text-[12px] leading-relaxed text-slate-500">
      Colours identify different entity targets, not correctness. Click a mention column to inspect it; click a source name to highlight where it differs.
    </p>
  </div>;
}

// ── PhraseTree.tsx ────────────────────────────────────────────────────────────────────────────
const COLUMN = 118;
const ROW_PHRASE_TREE = 23;
const WIDTH = 4 * COLUMN + 24;

type PhraseTreeProps = {
  caseData: PlanCase;
  direction: "after" | "before";
  legend: Map<string, OverlayTarget>;
  highlighted: Set<string>;
  onPick: (ids: string[], phrase: string) => void;
  /** Fill the parent's height instead of a fixed maximum. */
  fill?: boolean;
};

/**
 * A word tree (Wattenberg & Viégas 2008) of the words after (or before) every mention of this
 * population, laid out with d3-hierarchy. Branches merge mentions that share their next words;
 * branch width grows with the number of mentions. Under each word, a thin bar shows the share of
 * each current target among those mentions (View 4's hues), and an amber dot marks branches where
 * a source disagrees. Picking a branch highlights its mentions in Views 2 and 4 and opens the first.
 * Nothing is clustered: branches are literal shared words. "+n more" expands to every folded branch
 * in place (the tree scrolls within its box) and "show fewer" folds them again; the highlight and
 * selection are kept. Mouse and keyboard (Enter / Space) alike.
 */
export function PhraseTree({ caseData, direction, legend, highlighted, onPick, fill = false }: PhraseTreeProps) {
  const byId = useMemo(() => new Map(caseData.occurrences.map((item) => [item.id, item])), [caseData]);
  // Nodes whose folded branches are shown in full, per population and direction.
  const [expanded, setExpanded] = useState<{ key: string; ids: Set<string> }>({ key: "", ids: new Set() });
  const treeKey = `${caseData.id}|${direction}`;
  const open = expanded.key === treeKey ? expanded.ids : new Set<string>();
  const toggle = (node: PhraseNode) => {
    const next = new Set(open);
    if (node.toggle === "expand") next.add(node.of!); else next.delete(node.of!);
    setExpanded({ key: treeKey, ids: next });
  };
  const layout = useMemo(() => {
    const root = hierarchy<PhraseNode>(phraseTree(caseData.occurrences, direction, 3, 5, open), (node) => node.children);
    d3tree<PhraseNode>().nodeSize([ROW_PHRASE_TREE, COLUMN])(root);
    const nodes = root.descendants();
    const minX = Math.min(...nodes.map((node) => node.x ?? 0));
    const maxX = Math.max(...nodes.map((node) => node.x ?? 0));
    return { root, nodes, links: root.links(), offset: -minX + ROW_PHRASE_TREE, height: maxX - minX + 2 * ROW_PHRASE_TREE };
  // eslint-disable-next-line react-hooks/exhaustive-deps -- `open` is keyed by treeKey
  }, [caseData, direction, expanded]);
  const total = caseData.occurrences.length;
  // The tree grows both ways from the mention: open it centred on the mention (not again on expanding).
  const box = useRef<HTMLDivElement>(null);
  const centred = useRef("");
  useEffect(() => {
    if (!box.current || centred.current === treeKey) return;
    centred.current = treeKey;
    box.current.scrollTop = (layout.root.x ?? 0) + layout.offset - box.current.clientHeight / 2;
  }, [layout, treeKey]);
  const x = (depth: number) => (direction === "after" ? 12 + depth * COLUMN : WIDTH - 12 - depth * COLUMN);
  const anchor = direction === "after" ? "start" : "end";

  const shares = (ids: string[]) => {
    const counts = new Map<string, number>();
    for (const id of ids) {
      const key = labelKey(currentLabel(caseData, byId.get(id)!));
      counts.set(key, (counts.get(key) ?? 0) + 1);
    }
    return [...counts.entries()].sort((a, b) => b[1] - a[1]);
  };
  const disputed = (ids: string[]) => ids.some((id) => evidenceRows(caseData, byId.get(id)!).some((row) => row.differs));

  return (
    <div ref={box} data-testid="phrase-tree" className={cx("overflow-auto rounded-lg bg-slate-50/60", fill ? "min-h-0 flex-1" : "max-h-[21rem]")}>
      <svg width={WIDTH} height={layout.height} role="group" aria-label={`Words ${direction} the mention`} className="block max-w-none">
        {layout.links.map((link) => {
          const y1 = (link.source.x ?? 0) + layout.offset;
          const y2 = (link.target.x ?? 0) + layout.offset;
          const x1 = x(link.source.depth) + (direction === "after" ? 1 : -1) * Math.min(COLUMN - 34, 8 + link.source.data.word.length * 7.2);
          const x2 = x(link.target.depth) - (direction === "after" ? 4 : -4);
          const mid = (x1 + x2) / 2;
          return <path key={link.target.data.id} d={`M${x1},${y1} C${mid},${y1} ${mid},${y2} ${x2},${y2}`} fill="none" stroke="#cbd5e1"
            strokeWidth={1 + 3 * (link.target.data.occurrenceIds.length / total)} />;
        })}
        {layout.nodes.map((node) => {
          const ids = node.data.occurrenceIds;
          const y = (node.x ?? 0) + layout.offset;
          const left = x(node.depth);
          const lit = ids.length > 0 && ids.every((id) => highlighted.has(id));
          const size = node.depth === 0 ? 15 : 12.5 + 3 * Math.sqrt(ids.length / total);
          const barWidth = Math.min(COLUMN - 30, 10 + node.data.word.length * 6.5);
          let at = direction === "after" ? left : left - barWidth;
          const phrase = phraseOf(node, direction);
          const control = node.data.toggle;
          const act = () => (control ? toggle(node.data) : onPick(ids, phrase));
          return <g key={node.data.id} role="button" tabIndex={0} data-testid={control ? `phrase-${control}` : "phrase-node"} data-count={ids.length} data-depth={node.depth} data-of={node.data.of} data-lit={lit || undefined}
            aria-expanded={control ? control === "collapse" : undefined}
            aria-label={control === "expand" ? `Show the ${node.data.word.replace(/^\+/, "")} folded branches (${ids.length} mentions)` : control === "collapse" ? "Show fewer branches"
              : `${phrase}: ${ids.length} ${ids.length === 1 ? "mention" : "mentions"}${disputed(ids) ? ", sources disagree" : ""}`}
            className="cursor-pointer outline-none [&:focus-visible_text]:underline" onClick={act}
            onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); act(); } }}>
            <title>{control === "expand" ? `Click to show every folded branch (${ids.length} mentions)` : control === "collapse" ? "Click to fold these branches again" : `${phrase} · ${ids.length} ${ids.length === 1 ? "mention" : "mentions"}`}</title>
            {lit && <rect x={direction === "after" ? left - 4 : left - barWidth - 4} y={y - 13} width={barWidth + 8} height={22} rx={4} fill="#e6f0fa" />}
            <text x={left} y={y} textAnchor={anchor} fontSize={size} fontWeight={node.depth === 0 ? 650 : 500}
              fill={control ? "#155d8d" : node.data.folded ? "#64748b" : "#1e293b"} fontStyle={node.data.folded ? "italic" : undefined}
              textDecoration={control ? "underline" : undefined}>{node.data.word}</text>
            {shares(ids).map(([key, count]) => {
              const w = (barWidth * count) / ids.length;
              const rect = <rect key={key} x={at} y={y + 4} width={Math.max(1, w - 1)} height={3} fill={legend.get(key)?.kind === "entity" ? legend.get(key)!.color : "#94a3b8"} />;
              at += w;
              return rect;
            })}
            {disputed(ids) && <circle cx={direction === "after" ? left + barWidth + 5 : left - barWidth - 5} cy={y - 4} r={3} fill={ui.disagree} />}
          </g>;
        })}
      </svg>
    </div>
  );
}

function phraseOf(node: { data: PhraseNode; ancestors: () => Array<{ data: PhraseNode }> }, direction: "after" | "before") {
  const words = node.ancestors().map((item) => item.data.word).reverse();
  return (direction === "after" ? words : words.reverse()).join(" ");
}

// ── FilterStepper.tsx ─────────────────────────────────────────────────────────────────────────
/** Steps through the cells of an active View 4 group filter, or the shared highlight, from View 2's header. */
export function FilterStepper({
  label,
  count,
  position,
  onStep,
  onClear,
  noun = "filtered cell",
  testId = "source-filter-stepper",
}: {
  label: string;
  count: number;
  /** Index of the inspected cell within the filter, or -1. */
  position: number;
  onStep: (delta: number) => void;
  onClear: () => void;
  /** What one step lands on, for the buttons' names. */
  noun?: string;
  testId?: string;
}) {
  return (
    <div data-testid={testId} className="flex min-w-0 items-center gap-0.5 rounded-full border border-slate-200 bg-slate-50 py-0.5 pl-2 pr-0.5 text-[10px] text-slate-600">
      <span className="truncate font-semibold" title={label}>{label}</span>
      <span className="shrink-0 tabular-nums text-slate-500">{position >= 0 ? position + 1 : "–"}/{count}</span>
      <button type="button" aria-label={`Previous ${noun}`} onClick={() => onStep(-1)} disabled={count < 2} className="grid h-4 w-4 place-items-center rounded-full hover:bg-slate-200 disabled:opacity-40"><ChevronLeft size={14} /></button>
      <button type="button" aria-label={`Next ${noun}`} onClick={() => onStep(1)} disabled={count < 2} className="grid h-4 w-4 place-items-center rounded-full hover:bg-slate-200 disabled:opacity-40"><ChevronRight size={14} /></button>
      <button type="button" aria-label={noun === "filtered cell" ? "Clear cell filter" : "Clear highlight"} onClick={onClear} className="grid h-4 w-4 place-items-center rounded-full hover:bg-slate-200"><X size={12} /></button>
    </div>
  );
}

// ── marks.tsx ─────────────────────────────────────────────────────────────────────────────────
/**
 * Small marks shared by Views 2 and 3. Source kind is encoded by shape, never by colour alone:
 * a filled circle for a human source (reference or the human annotation under review), a diamond
 * for an AI source. Target identity reuses View 4's legend (colour + letter), so the same entity
 * looks the same in the text views and in the petal field.
 */
export function SourceMark({ ai, muted = false, size = 10, title }: { ai: boolean; muted?: boolean; size?: number; title?: string }) {
  const fill = muted ? "#cbd5e1" : "#334155";
  return (
    <svg width={size} height={size} viewBox="0 0 10 10" role={title ? "img" : undefined} aria-label={title} aria-hidden={title ? undefined : true} className="inline-block shrink-0">
      {title && <title>{title}</title>}
      {ai ? <rect x="1.8" y="1.8" width="6.4" height="6.4" transform="rotate(45 5 5)" fill={fill} /> : <circle cx="5" cy="5" r="4" fill={fill} />}
    </svg>
  );
}

/** A target's identity: View 4's colour and letter (∅ for NIL). Text never takes the hue. */
export function TargetSwatch({ target, size = 18 }: { target?: OverlayTarget; size?: number }) {
  if (!target) return <span style={{ width: size, height: size }} className="inline-block shrink-0 rounded border border-dashed border-slate-300" aria-hidden="true" />;
  const light = target.kind !== "entity";
  return (
    <span aria-hidden="true" style={{ width: size, height: size, background: target.color, fontSize: size * 0.6 }}
      className={cx("inline-grid shrink-0 place-items-center rounded font-bold leading-none", light ? "border border-slate-400 text-slate-600" : "text-white")}>
      {target.letter}
    </span>
  );
}

/** n of `size` anonymous annotators, as filled pips. */
export function Pips({ n, size, label }: { n: number; size: number; label: string }) {
  return (
    <span role="img" aria-label={label} title={label} className="inline-flex items-center gap-[3px]">
      {Array.from({ length: size }, (_, index) => (
        <span key={index} className={cx("h-2.5 w-1.5 rounded-[1px]", index < n ? "bg-slate-600" : "border border-slate-300 bg-white")} />
      ))}
    </span>
  );
}
