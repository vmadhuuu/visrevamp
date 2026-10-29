import { Tooltip } from "@mui/material";
import { useEffect, useMemo, useRef, useState } from "react";
import type { AnnotationCase, BoundaryInferenceNode } from "../types";
import {
  contextMatrix,
  entityKey,
  neighboringDimensions,
  countFill,
  countInk,
  nilPattern,
  OTHER_KEY,
  rampStops,
  segmentBackground,
  shortLabel,
  type MatrixColumn,
  type MatrixRow,
  type ContextDimension,
} from "./linkRoles";
import { useHoveredCase } from "../state/hoverStore";
import { machineColor } from "../styles/semanticColors";

export type MatrixFilter = { key: string; label: string; ids: string[] };
export type MatrixHeaderScope = { value: string; label: string; ids: string[]; excludesTeaching: boolean };
type Suggestion = BoundaryInferenceNode["suggestion"];

type Props = {
  cases: AnnotationCase[];
  selectedCaseId: string | null;
  /** The cross-view filter currently in effect (matrix cells, rows and columns set it). */
  activeFilterKey?: string | null;
  /** Entity keys of the intended correction, marked on their column. */
  targetEntityKeys?: string[];
  /** The live machine proposal per source cell; each mark carries its Change/Review/Keep split. */
  suggestionByCase?: Map<string, Suggestion> | null;
  onFilter: (filter: MatrixFilter) => void;
  /** Hovering a mark lights its source cells in the radial field. */
  onHoverCells?: (ids: string[] | null) => void;
  headerScopes?: MatrixHeaderScope[];
  onHeaderScope?: (value: string) => void;
};

const MIN_CELL = 22;
const SCROLL_CELL = 26;
const MARGIN_W = 40;
const SUGGESTIONS: Suggestion[] = ["likely_include", "unresolved", "likely_exclude"];
const SUGGESTION_WORD: Record<Suggestion, string> = { likely_include: "Change", unresolved: "Review", likely_exclude: "Keep" };

function useElementWidth<T extends HTMLElement>(fallback: number) {
  const ref = useRef<T>(null);
  const [width, setWidth] = useState(fallback);
  useEffect(() => {
    const node = ref.current;
    if (!node) return;
    const update = () => {
      const next = node.getBoundingClientRect().width;
      if (next > 1) setWidth((current) => (Math.abs(current - next) < 1 ? current : next));
    };
    update();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(update);
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  return { ref, width };
}

const plural = (count: number, word: string) => `${count} ${word}${count === 1 ? "" : "s"}`;

/** One box per source column, the target column filled — the same glyph as View 4's layout labels. */
function SchemaGlyph({ schema }: { schema: MatrixRow["schema"] }) {
  if (!schema) return null;
  return <span className="my-1 flex flex-wrap items-center gap-[2px]" aria-hidden="true">
    {schema.headers.slice(0, 14).map((header, index) => <span key={index} className={`h-[7px] w-[7px] rounded-[1.5px] border ${index === schema.column ? "border-white bg-white" : header === "?" ? "border-white/40 bg-transparent" : "border-white/70 bg-white/25"}`} />)}
  </span>;
}

/**
 * Source header × current link heatmap for the selected population (decisions 191–192). Rows are
 * the genuine header of each cell's own column — a missing or bare-number header is named by its
 * nearest genuine neighbour and set in italics. Columns are current links ordered by frequency,
 * keyed by the View 1 link roles. Each mark's shade is the number of source cells (one sequential
 * hue, sqrt scale); the strip beneath it splits those cells by the live machine proposal
 * (Change/Review/Keep), so the matrix shows where the current hypothesis reaches and updates after
 * every teaching change. Marginals give each link's total (top) and each header's link
 * distribution (right). Details are on hover; a click filters every view to those source cells, and
 * hovering an occurrence in the radial field rings the mark that holds it. Links that do not fit
 * the measured width fold into one "other" column; "All links" scrolls instead.
 */
export function ContextAnnotationMatrix({ cases, selectedCaseId, activeFilterKey, targetEntityKeys = [], suggestionByCase = null, onFilter, onHoverCells, headerScopes = [], onHeaderScope }: Props) {
  const { ref, width } = useElementWidth<HTMLDivElement>(240);
  const [showAll, setShowAll] = useState(false);
  const [dimensionKey, setDimensionKey] = useState("target");
  const [pinned, setPinned] = useState<Array<MatrixFilter>>([]);
  const [confirmScope, setConfirmScope] = useState<MatrixHeaderScope | null>(null);
  const dimensions = useMemo<ContextDimension[]>(() => [{ kind: "target" }, { kind: "table" }, ...neighboringDimensions(cases)], [cases]);
  const dimension = dimensions.find((option) => option.kind === dimensionKey || (option.kind === "neighbor" && dimensionKey === `neighbor:${option.header}`)) ?? dimensions[0];
  const hoveredCase = useHoveredCase();
  const labelW = Math.round(Math.max(66, Math.min(132, width * 0.33)));
  // The measured box includes its 6px side padding.
  const cellsW = Math.max(MIN_CELL, width - 12 - labelW - MARGIN_W - 4);
  const fitColumns = Math.max(2, Math.floor(cellsW / MIN_CELL));
  const full = useMemo(() => contextMatrix(cases, Infinity, dimension), [cases, dimension]);
  const folds = full.columns.length > fitColumns;
  const scrolling = folds && showAll;
  const model = useMemo(() => (folds && !showAll ? contextMatrix(cases, fitColumns, dimension) : full), [cases, fitColumns, folds, showAll, full, dimension]);
  const cellW = scrolling ? SCROLL_CELL : Math.max(MIN_CELL, Math.min(56, Math.floor(cellsW / Math.max(1, model.columns.length))));
  const mark = Math.max(12, Math.min(18, cellW - 6));
  const rowH = mark + (suggestionByCase ? 9 : 6);
  const horizontalLabels = cellW >= 50;
  const labelChars = horizontalLabels ? Math.floor(cellW / 5.1) * 2 : 15;
  const maxRow = Math.max(1, ...model.rows.map((row) => row.total));
  const maxColumn = Math.max(1, ...model.columns.map((column) => column.total));
  const targets = new Set(targetEntityKeys);
  const namedByNeighbour = model.rows.some((row) => row.context);
  const activeGroup = useMemo(() => {
    if (!activeFilterKey) return null;
    for (const row of model.rows) {
      const rowItems = [...row.cells.values()].flat();
      if (activeFilterKey === `matrix-row-${row.key}`) return { key: activeFilterKey, label: row.label, ids: rowItems.map((item) => item.annotation_id), row };
      for (const column of model.columns) if (activeFilterKey === `matrix-${row.key}-${column.key}`) {
        const items = row.cells.get(column.key) ?? [];
        return { key: activeFilterKey, label: `${row.label} × ${column.label}`, ids: items.map((item) => item.annotation_id), row: null };
      }
    }
    return null;
  }, [activeFilterKey, model]);
  const scopeForGroup = activeGroup?.row && dimension.kind === "target"
    ? headerScopes.find((option) => option.ids.length === activeGroup.ids.length && option.ids.every((id) => activeGroup.ids.includes(id)))
    : null;
  const confirmedScopeOption = confirmScope && headerScopes.find((option) => option.value === confirmScope.value && !option.excludesTeaching && option.ids.length === confirmScope.ids.length && option.ids.every((id) => confirmScope.ids.includes(id)));
  const pin = () => {
    if (!activeGroup) return;
    const next = { key: activeGroup.key, label: activeGroup.label, ids: activeGroup.ids };
    setPinned((current) => current.length >= 2 ? [current[1], next] : [...current, next]);
  };
  const pinnedSummary = (group: MatrixFilter) => {
    const members = cases.filter((item) => group.ids.includes(item.annotation_id));
    const distribution = full.columns.map((column) => ({
      ...column,
      count: members.filter((item) => column.members.includes(entityKey(item))).length,
    })).filter((entry) => entry.count > 0);
    return { tables: new Set(members.map((item) => item.table_id)).size, distribution };
  };
  const split = (items: AnnotationCase[]) => {
    const counts = new Map<Suggestion, number>();
    for (const item of items) {
      const suggestion = suggestionByCase?.get(item.annotation_id);
      if (suggestion) counts.set(suggestion, (counts.get(suggestion) ?? 0) + 1);
    }
    return counts;
  };

  useEffect(() => { if (!folds) setShowAll(false); }, [folds]);
  useEffect(() => { setPinned([]); setConfirmScope(null); setDimensionKey("target"); }, [cases]);

  if (!cases.length)
    return <p className="m-0 p-3 text-xs text-slate-500">Select an opportunity to compare its source headers and current links.</p>;

  const columnFilter = (column: MatrixColumn) => {
    const ids = model.rows.flatMap((row) => (row.cells.get(column.key) ?? []).map((item) => item.annotation_id));
    onFilter({ key: `matrix-col-${column.key}`, label: `Link · ${shortLabel(column.label, 24)} · ${ids.length}`, ids });
  };
  const rowFilter = (row: MatrixRow) => {
    const ids = [...row.cells.values()].flat().map((item) => item.annotation_id);
    onFilter({ key: `matrix-row-${row.key}`, label: `Header · ${shortLabel(row.label, 24)} · ${ids.length}`, ids });
  };
  const cellFilter = (row: MatrixRow, column: MatrixColumn, items: AnnotationCase[]) =>
    onFilter({ key: `matrix-${row.key}-${column.key}`, label: `${shortLabel(row.label, 14)} × ${shortLabel(column.label, 16)} · ${items.length}`, ids: items.map((item) => item.annotation_id) });
  const hover = (items: AnnotationCase[] | null) => onHoverCells?.(items ? items.map((item) => item.annotation_id) : null);
  const rule = (index: number) => (index ? "border-t border-slate-100" : "border-t border-transparent");

  const grid = { gridTemplateColumns: `${labelW}px repeat(${model.columns.length}, ${cellW}px) ${MARGIN_W}px` };

  return (
    <section data-testid="context-annotation-matrix" data-layout={scrolling ? "scroll" : folds ? "folded" : "fit"} aria-label="Context by current link" className="@container grid min-h-0 min-w-0 grid-cols-[minmax(0,1fr)] grid-rows-[auto_minmax(0,1fr)_auto]">
      <div className="flex items-center gap-1 border-b border-slate-100 px-2 py-1 text-[10px]"><label htmlFor="matrix-context" className="shrink-0 text-slate-500">Group by</label><select id="matrix-context" aria-label="Matrix context dimension" value={dimensionKey} onChange={(event) => { setDimensionKey(event.target.value); setConfirmScope(null); }} className="min-w-0 flex-1 truncate bg-white font-semibold text-slate-700 outline-[#1f5fb0]"><option value="target">Target header</option><option value="table">Source table</option>{dimensions.filter((option): option is Extract<ContextDimension, { kind: "neighbor" }> => option.kind === "neighbor").map((option) => <option key={option.header} value={`neighbor:${option.header}`}>Neighbor · {option.header}</option>)}</select></div>
      <div ref={ref} className="min-h-0 min-w-0 overflow-auto px-1.5 pt-1 [scrollbar-width:thin]" onMouseLeave={() => hover(null)}>
        <div role="grid" aria-rowcount={model.rows.length + 1} className="grid w-max min-w-full" style={grid}>
          {/* Column marginals and keys. The header row stays pinned while rows scroll. */}
          <div role="columnheader" className="sticky left-0 top-0 z-20 flex items-end bg-white pb-1.5 text-[9px] font-semibold uppercase tracking-wide text-slate-400">{dimension.kind === "target" ? "Target header" : dimension.kind === "table" ? "Source table" : dimension.header}</div>
          {model.columns.map((column) => {
            const target = column.members.some((key) => targets.has(key));
            const active = activeFilterKey === `matrix-col-${column.key}`;
            return (
              <Tooltip key={column.key} arrow placement="top" disableInteractive title={<span className="text-[11px]"><b>{column.label}</b>{column.qid ? ` · ${column.qid}` : ""}<br />{plural(column.total, "cell")} ({Math.round((100 * column.total) / model.total)}% of {model.total}){column.members.length > 1 ? <><br />Folded: {column.members.length} less frequent links</> : null}{target ? <><br />Intended link of the current correction</> : null}<br />Click to filter these cells</span>}>
                <button type="button" role="columnheader" data-testid="matrix-column" aria-label={`Filter link ${column.label}: ${plural(column.total, "cell")}`} aria-pressed={active}
                  onClick={() => columnFilter(column)}
                  className={`sticky top-0 z-10 flex flex-col items-center justify-end gap-[3px] bg-white px-[1px] pb-1 outline-none focus-visible:ring-2 focus-visible:ring-[#1f5fb0] ${active ? "bg-[#eef4fb]" : "hover:bg-slate-50"}`}>
                  <span className="flex h-[18px] w-full items-end justify-center" aria-hidden="true">
                    <span className="rounded-t-[2px]" style={{ width: Math.max(4, mark - 6), height: `${Math.max(10, (100 * column.total) / maxColumn)}%`, background: segmentBackground(column.role) }} />
                  </span>
                  <span className={`${horizontalLabels ? "line-clamp-2 text-center leading-[1.15]" : "max-h-[72px] overflow-hidden whitespace-nowrap leading-none [writing-mode:vertical-rl] rotate-180"} text-[9.5px] ${column.key === "NIL" ? "font-semibold text-slate-500" : "font-medium text-slate-700"} ${column.key === OTHER_KEY ? "italic text-slate-500" : ""}`}>
                    {column.key === OTHER_KEY ? `+${column.members.length} other` : shortLabel(column.label, labelChars)}
                  </span>
                  <span aria-hidden="true" className={`h-[3px] w-[70%] rounded-full ${target ? "bg-[#1c5cab]" : "bg-transparent"}`} />
                </button>
              </Tooltip>
            );
          })}
          <div role="columnheader" className="sticky top-0 z-10 flex items-end bg-white pb-1.5 pl-1 text-[9px] font-semibold text-slate-400" title="Each header's cells split by current link">links</div>

          {model.rows.map((row, rowIndex) => {
            const rowActive = activeFilterKey === `matrix-row-${row.key}`;
            const rowItems = [...row.cells.values()].flat();
            const rowHasHover = Boolean(hoveredCase && rowItems.some((item) => item.annotation_id === hoveredCase));
            return (
              <div role="row" key={row.key} className="contents">
                <Tooltip arrow placement="right" disableInteractive title={<span className="block text-[11px] leading-snug"><b>{dimension.kind === "target" ? row.header ?? "Target header unavailable" : dimension.kind === "table" ? `Source table ${row.label}` : `${dimension.header}: ${row.label}`}</b>{dimension.kind === "target" && row.context ? <> · named by its neighbour: {row.context}</> : null}<br />{plural(row.total, "cell")} · source layout:<SchemaGlyph schema={row.schema} /><span className="opacity-80">{row.schema?.headers.map((header, index) => (index === row.schema!.column ? `[${header}]` : header)).join(" · ")}</span><br />Click to inspect these cells</span>}>
                  <button type="button" role="rowheader" data-testid="matrix-row" aria-label={`Filter ${dimension.kind === "target" ? "header" : "context"} ${row.label}: ${plural(row.total, "cell")}`} aria-pressed={rowActive}
                    onClick={() => rowFilter(row)} onMouseEnter={() => hover(rowItems)}
                    style={{ height: rowH }}
                    className={`sticky left-0 z-10 flex min-w-0 items-center gap-1 bg-white pr-1.5 text-left text-[10.5px] outline-none focus-visible:ring-2 focus-visible:ring-[#1f5fb0] ${rule(rowIndex)} ${rowActive ? "bg-[#eef4fb] text-[#174a87]" : "hover:text-[#1f5fb0]"}`}>
                    <span aria-hidden="true" className={`h-[70%] w-[2px] shrink-0 rounded-full ${rowHasHover ? "bg-[#1d1d1f]" : "bg-transparent"}`} />
                    {dimension.kind === "target" ? <>{row.header && <span className={`min-w-0 shrink truncate font-semibold text-slate-800 ${row.context ? "max-w-[45%]" : ""}`}>{row.header}</span>}{row.context && <span className="min-w-0 flex-1 truncate italic text-slate-500">{row.context}</span>}{!row.header && !row.context && <span className="truncate italic text-slate-500">{row.label}</span>}</> : <span className="truncate font-semibold text-slate-800" title={row.label}>{row.label}</span>}
                  </button>
                </Tooltip>
                {model.columns.map((column) => {
                  const items = row.cells.get(column.key) ?? [];
                  const key = `matrix-${row.key}-${column.key}`;
                  if (!items.length)
                    return <span key={column.key} role="gridcell" aria-label={`${row.label}, ${column.label}: no cells`} className={`grid place-items-center ${rule(rowIndex)}`} style={{ height: rowH }}><i className="h-[3px] w-[3px] rounded-full bg-slate-300" /></span>;
                  const fill = countFill(items.length, model.max)!;
                  const active = activeFilterKey === key;
                  const holdsSelected = items.some((item) => item.annotation_id === selectedCaseId);
                  const holdsHovered = Boolean(hoveredCase && items.some((item) => item.annotation_id === hoveredCase));
                  const counts = split(items);
                  const assessed = [...counts.values()].reduce((sum, value) => sum + value, 0);
                  const example = items.find((item) => item.annotation_id === selectedCaseId) ?? items[0];
                  const values = Array.isArray(example.row_context.values) ? example.row_context.values : [];
                  return (
                    <Tooltip key={column.key} arrow placement="top" disableInteractive title={<span className="block max-w-[250px] text-[11px] leading-snug"><b>{row.label}</b> × <b>{column.label}</b>{column.qid ? ` · ${column.qid}` : ""}<br /><b className="tabular-nums">{plural(items.length, "cell")}</b> · {Math.round((100 * items.length) / row.total)}% of this header · {Math.round((100 * items.length) / column.total)}% of this link{assessed ? <><br />Machine proposal: {SUGGESTIONS.filter((suggestion) => counts.get(suggestion)).map((suggestion) => `${SUGGESTION_WORD[suggestion]} ${counts.get(suggestion)}`).join(" · ")}</> : null}<br /><span className="opacity-80">e.g. {example.table_id.split(":").pop()} row {example.row_index}: {values.slice(0, 5).map(String).join(" | ")}</span></span>}>
                      <button type="button" role="gridcell" data-testid="matrix-cell" data-count={items.length} data-hovered={holdsHovered || undefined} aria-pressed={active}
                        aria-label={`${row.label}, ${column.label}: ${plural(items.length, "cell")}. Filter these cells.`}
                        onClick={() => cellFilter(row, column, items)} onMouseEnter={() => hover(items)} onFocus={() => hover(items)} onBlur={() => hover(null)}
                        className={`group grid place-items-center outline-none ${rule(rowIndex)}`} style={{ height: rowH }}>
                        <span className="flex flex-col items-center gap-[2px]">
                          <span className={`grid place-items-center rounded-[3px] text-[9px] font-semibold tabular-nums transition-shadow group-focus-visible:ring-2 group-focus-visible:ring-[#1f5fb0] ${active ? "ring-2 ring-[#0b0b0b] ring-offset-1" : holdsHovered ? "ring-2 ring-[#1d1d1f] ring-offset-[1.5px]" : holdsSelected ? "ring-[1.5px] ring-[#0b0b0b]" : "group-hover:ring-2 group-hover:ring-[#0b0b0b]/40"}`}
                            style={{ width: mark, height: mark, background: column.key === "NIL" ? `repeating-linear-gradient(135deg, rgba(255,255,255,.55) 0 2px, transparent 2px 4px), ${fill}` : fill, color: countInk(items.length, model.max) }}>
                            <span className={active || holdsSelected ? "" : "opacity-0 group-hover:opacity-100 group-focus-visible:opacity-100"}>{items.length}</span>
                          </span>
                          {suggestionByCase && <span data-testid="matrix-proposal-strip" aria-hidden="true" className="flex h-[3px] gap-px overflow-hidden rounded-full bg-slate-200" style={{ width: mark }}>
                            {SUGGESTIONS.map((suggestion) => counts.get(suggestion) ? <span key={suggestion} style={{ flexGrow: counts.get(suggestion), background: machineColor[suggestion] }} /> : null)}
                          </span>}
                        </span>
                      </button>
                    </Tooltip>
                  );
                })}
                <span role="gridcell" aria-label={`${plural(row.total, "cell")} under ${row.label}`} className={`flex items-center gap-1 pl-1 ${rule(rowIndex)}`} style={{ height: rowH }}>
                  <span className="flex h-[6px] gap-px overflow-hidden rounded-r-[2px]" style={{ width: Math.max(3, (22 * row.total) / maxRow) }}>
                    {model.columns.map((column) => { const count = row.cells.get(column.key)?.length ?? 0; return count ? <span key={column.key} style={{ flexGrow: count, background: segmentBackground(column.role) }} /> : null; })}
                  </span>
                  <span className="text-[9px] tabular-nums text-slate-500">{row.total}</span>
                </span>
              </div>
            );
          })}
        </div>
      </div>
      {(activeGroup || pinned.length > 0) && <div className="border-t border-slate-100 px-2 py-1 text-[10px] text-slate-600">
        {activeGroup && <div className="flex items-center gap-1"><span className="min-w-0 flex-1 truncate" title={activeGroup.label}>{activeGroup.label} · {activeGroup.ids.length}</span><button type="button" onClick={pin} className="shrink-0 font-semibold text-[#1f5fb0]">Pin {pinned.length ? "B" : "A"}</button>{scopeForGroup && onHeaderScope && <button type="button" disabled={scopeForGroup.excludesTeaching} title={scopeForGroup.excludesTeaching ? "Would exclude a teaching example" : "This applies to the entire source-header subgroup"} onClick={() => setConfirmScope(scopeForGroup)} className="shrink-0 font-semibold text-[#1f5fb0] disabled:text-slate-400">Use header as scope</button>}</div>}
        {pinned.length > 0 && <div data-testid="matrix-comparison" className="mt-0.5 grid grid-cols-2 gap-1">{pinned.map((group, index) => { const summary = pinnedSummary(group); return <button key={`${index}-${group.key}`} type="button" onClick={() => onFilter(group)} onMouseEnter={() => onHoverCells?.(group.ids)} onMouseLeave={() => onHoverCells?.(null)} className="min-w-0 border-l-2 border-slate-300 pl-1 text-left hover:bg-slate-50"><span className="block truncate" title={group.label}><b>{index ? "B" : "A"}</b> · {group.label}</span><span className="block text-slate-500">{group.ids.length} cells · {summary.tables} tables</span><span role="img" aria-label={summary.distribution.map((entry) => `${entry.label} ${entry.count}`).join(", ")} title={summary.distribution.map((entry) => `${entry.label}: ${entry.count}`).join(" · ")} className="mt-0.5 flex h-[5px] w-full overflow-hidden rounded-[1px] bg-slate-100">{summary.distribution.map((entry) => <span key={entry.key} style={{ width: `${100 * entry.count / group.ids.length}%`, background: segmentBackground(entry.role) }} />)}</span></button>; })}</div>}
        {confirmScope && <div data-testid="matrix-scope-confirm" className="mt-1 flex items-center gap-1 border-t border-slate-100 pt-1"><span className="min-w-0 flex-1 truncate" title={`Apply source-header equals ${confirmScope.value}; this changes the machine proposal, not authorization`}>Scope: {confirmScope.label} · {confirmScope.ids.length} cells</span><button type="button" disabled={!confirmedScopeOption || !onHeaderScope} onClick={() => { if (confirmedScopeOption) onHeaderScope?.(confirmedScopeOption.value); setConfirmScope(null); }} className="font-semibold text-[#1f5fb0] disabled:text-slate-400">Confirm</button><button type="button" onClick={() => setConfirmScope(null)} className="text-slate-500">Cancel</button></div>}
      </div>}
      <footer className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-0.5 border-t border-slate-100 px-2 py-1 text-[9px] text-slate-500">
        <span className="inline-flex shrink-0 items-center gap-1" aria-label={`Mark shade: 1 to ${model.max} cells`}>
          cells 1<span className="h-[7px] w-8 rounded-[2px]" style={{ background: `linear-gradient(90deg, ${rampStops.join(",")})` }} />{model.max}
        </span>
        {suggestionByCase && <span className="inline-flex shrink-0 items-center gap-1" title="Strip under each mark: the live machine proposal for its cells (Change / Review / Keep)">
          <span className="flex h-[3px] w-6 gap-px overflow-hidden rounded-full">{SUGGESTIONS.map((suggestion) => <span key={suggestion} className="flex-1" style={{ background: machineColor[suggestion] }} />)}</span>proposal
        </span>}
        <span className="inline-flex shrink-0 items-center gap-1"><i className="h-[7px] w-2.5 rounded-[1px]" style={{ background: nilPattern }} />NIL</span>
        {targetEntityKeys.length > 0 && <span className="inline-flex shrink-0 items-center gap-1"><i className="h-[3px] w-2.5 rounded-full bg-[#1c5cab]" />target</span>}
        {namedByNeighbour && <span className="truncate italic" title="Italic: the header is missing or uninformative, so the row is named by its nearest genuine neighbouring header">italic = neighbour</span>}
        {folds && (
          <button type="button" data-testid="matrix-show-all" aria-pressed={showAll} onClick={() => setShowAll((value) => !value)}
            className="ml-auto shrink-0 rounded border border-slate-200 px-1.5 py-[1px] font-semibold text-[#1f5fb0] hover:bg-slate-50">
            {showAll ? "Fit width" : `All ${full.columns.length} links`}
          </button>
        )}
      </footer>
    </section>
  );
}
