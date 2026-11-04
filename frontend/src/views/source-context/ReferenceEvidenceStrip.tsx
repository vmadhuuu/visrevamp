import { useEffect, useMemo, useRef, useState } from "react";
import { useGovernance } from "../../governance/context";
import { matrixUseful } from "../../governance/inspection";
import { mediumOf } from "../../governance/medium";
import { groupingByKey, groupingOptions, sourceRoles } from "../../governance/model";
import { ui } from "../../governance/ui";
import { useSourceNames } from "../../governance/vocabulary";
import { cx, scrollThin } from "../../styles/boundaryUi";
import type { PlanOccurrence } from "../../types";
import { targetLegend } from "../petal-graph/consequence/consequenceModel";
import { AnnotationComparison } from "./AnnotationComparison";
import { DocumentReader } from "./DocumentReader";
import { PhraseTree } from "./PhraseTree";
import { segment } from "./segment";
import { SourceMatrix } from "./SourceMatrix";

type Tab = "document" | "tree" | "sources";

/**
 * View 2 for a governed text region, as three tabs that each fill the view:
 * - Document: close reading. The selected mention in its real text, then one compact comparison of
 *   what each source (and an annotator panel's counts) says about it; model details on demand.
 *   Exploring the item's other mentions is the other two tabs' job.
 * - Phrase tree: a word tree of the literal words after (or before) every mention of the item.
 * - Sources: every source against every mention (agrees, another entity, NIL, no label; an
 *   annotator panel as aggregate counts), grouped by the shared context grouping.
 * A table case has no running text: its first tab ("Cell") is the same comparison for the selected
 * cell, with where the cell sits; the real table is rendered below it (SourceContextExplorer).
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
  }, [request]);
  const caseData = governance?.caseData;
  // View 4's letters and colours, extended (after them) with entities only an annotator panel chose.
  const legend = useMemo(() => (caseData ? targetLegend(caseData, caseData.occurrences.flatMap((item) => item.panel?.votes.map((vote) => vote.label) ?? [])) : new Map()), [caseData]);
  if (!governance) return null;
  const { plan, selectOccurrence, groupingKey, setGroupingKey, highlight, setHighlight } = governance;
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
