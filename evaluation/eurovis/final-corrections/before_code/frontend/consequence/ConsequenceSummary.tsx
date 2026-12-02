import { useState, type ReactNode } from "react";
import { X } from "lucide-react";
import { cx } from "../../../styles/boundaryUi";

// ── ConsequenceSummary.tsx ────────────────────────────────────────────────────────────────────
/**
 * The analytical panel under View 4's field: one Context × Outcome matrix. Rows are the groups of
 * the currently selected grouping (the shared dataset adapter: a metadata feature, the document, or
 * computed context groups when metadata cannot separate the mentions), never folded together;
 * columns are three mutually exclusive outcome classes. Every cell is a set of occurrence ids taken
 * from the planner's occurrence-level A/B outcomes (or a refinement's exact what-if diffs): its
 * shade encodes the count, the count is printed, and a click highlights exactly those occurrences in
 * the field and Views 1–3. Nothing here is a correctness score. Occurrence-level detail is one
 * disclosure away ("Inspect affected mentions").
 */

export type OutcomeColumn = "repair" | "scope" | "unchanged";
const COLUMNS: OutcomeColumn[] = ["repair", "scope", "unchanged"];
export type MatrixRow = { key: string; label: string; cells: Record<OutcomeColumn, string[]> };
export type ColumnStyle = Record<OutcomeColumn, { label: string; color: string; help: string }>;

/** A class of occurrences as the field draws it (used for the icons of affected mentions). */
export type SummaryCategory = { key: string; label: string; color: string; ring: "solid" | "dashed" | "faded"; help: string };

export function CategoryIcon({ category, size = 11 }: { category: Pick<SummaryCategory, "color" | "ring">; size?: number }) {
  const c = size / 2, r = size / 2 - 1.6;
  return <svg width={size} height={size} aria-hidden="true" className="shrink-0">
    {category.ring === "faded"
      ? <circle cx={c} cy={c} r={r} fill="#cbd5e1" fillOpacity=".5" stroke="#94a3b8" strokeOpacity=".6" strokeWidth="1" />
      : <circle cx={c} cy={c} r={r} fill={category.ring === "solid" ? category.color : "#fff"} fillOpacity={category.ring === "solid" ? 0.2 : 1}
        stroke={category.color} strokeWidth="1.6" strokeDasharray={category.ring === "dashed" ? "1.6 1.2" : undefined} />}
  </svg>;
}

/** The shade of a cell: the column's hue at an opacity that grows with the count (relative to the column's largest cell). */
const shade = (count: number, max: number, ceiling = 0.84) => (count ? 0.12 + (ceiling - 0.12) * (count / Math.max(1, max)) : 0);
const hex = (alpha: number) => Math.round(alpha * 255).toString(16).padStart(2, "0");

/** The matrix alone (also used inside the challenge workspace, limited to the groups a refinement touches). */
export function OutcomeMatrix({ testId = "outcome-matrix", rows, columns, groupingLabel, groupingKey, onHighlight, activeLabel, totals = true }: {
  testId?: string;
  rows: MatrixRow[];
  columns: ColumnStyle;
  /** The row dimension's name (e.g. "Subreddit", "Document", "Context group"). */
  groupingLabel: string;
  groupingKey?: string;
  onHighlight: (label: string, ids: string[]) => void;
  activeLabel?: string | null;
  totals?: boolean;
}) {
  const max = Object.fromEntries(COLUMNS.map((column) => [column, Math.max(0, ...rows.map((row) => row.cells[column].length))])) as Record<OutcomeColumn, number>;
  const sum = (column: OutcomeColumn) => rows.flatMap((row) => row.cells[column]);
  const press = (label: string) => activeLabel === label;
  const grid = "grid grid-cols-[minmax(0,1fr)_repeat(3,6.6rem)_2.6rem] items-stretch";
  const cell = (row: MatrixRow, column: OutcomeColumn, total: number, foot = false) => {
    const ids = row.cells[column];
    const n = ids.length;
    // Unchanged occurrences recede: a grey with a low ceiling, so the changes carry the colour.
    const alpha = foot ? 0 : shade(n, max[column], column === "unchanged" ? 0.38 : 0.84);
    const label = `${row.label}: ${columns[column].label.toLowerCase()}`;
    const share = total ? Math.round((100 * n) / total) : 0;
    const tip = `${n} of ${total} ${foot ? "occurrences" : `in ${row.label}`} (${share}%) · ${columns[column].label.toLowerCase()}${n ? ". Click to highlight them." : ""}`;
    return <button key={column} type="button" data-testid={foot ? "matrix-total" : "matrix-cell"} data-row={row.key} data-column={column} data-count={n} disabled={!n} aria-pressed={press(label)}
      aria-label={tip} title={tip} onClick={() => onHighlight(label, ids)}
      className={cx("border-l border-slate-200 px-1.5 text-right tabular-nums outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-slate-800 disabled:cursor-default",
        foot ? "font-semibold text-slate-800" : alpha > 0.5 ? "text-white" : "text-slate-900", n > 0 && "cursor-pointer hover:brightness-95", press(label) && "ring-2 ring-inset ring-slate-900")}
      style={{ background: n && !foot ? `${columns[column].color}${hex(alpha)}` : undefined }}>
      {n ? n : <span className="text-slate-300">·</span>}
    </button>;
  };
  const all = COLUMNS.reduce((acc, column) => acc + sum(column).length, 0);
  const allRow: MatrixRow = { key: "all", label: "All groups", cells: { repair: sum("repair"), scope: sum("scope"), unchanged: sum("unchanged") } };
  return (
    <div data-testid={testId} data-grouping={groupingKey} className="min-w-0 text-[12px] leading-[20px]">
      <div className={cx(grid, "sticky top-0 z-[1] border-b border-slate-300 bg-white text-[11px] font-semibold text-slate-600")}>
        <span className="truncate px-1">{groupingLabel}</span>
        {COLUMNS.map((column) => <span key={column} title={columns[column].help} className="flex items-center justify-end gap-1 border-l border-slate-200 px-1.5">
          <span aria-hidden="true" className="inline-block h-2 w-2 shrink-0" style={{ background: columns[column].color }} /><span className="truncate">{columns[column].label}</span></span>)}
        <span className="border-l border-slate-200 px-1 text-right">All</span>
      </div>
      {rows.map((row) => {
        const total = COLUMNS.reduce((acc, column) => acc + row.cells[column].length, 0);
        const ids = COLUMNS.flatMap((column) => row.cells[column]);
        return <div key={row.key} data-testid="matrix-row" data-row={row.key} data-label={row.label} data-total={total} className={cx(grid, "border-b border-slate-100")}>
          <button type="button" className={cx("truncate px-1 text-left text-slate-700 hover:text-slate-950 hover:underline", press(`Group: ${row.label}`) && "font-semibold text-slate-950 underline")}
            title={`${row.label}: ${total} occurrences. Click to highlight them.`} aria-pressed={press(`Group: ${row.label}`)} onClick={() => onHighlight(`Group: ${row.label}`, ids)}>{row.label}</button>
          {COLUMNS.map((column) => cell(row, column, total))}
          <span className="border-l border-slate-200 px-1 text-right tabular-nums text-slate-500">{total}</span>
        </div>;
      })}
      {totals && rows.length > 1 && <div data-testid="matrix-totals" className={cx(grid, "sticky bottom-0 z-[1] border-t border-slate-300 bg-white")}>
        <span className="px-1 text-slate-500">All groups</span>
        {COLUMNS.map((column) => cell(allRow, column, all, true))}
        <span className="border-l border-slate-200 px-1 text-right font-semibold tabular-nums text-slate-800">{all}</span>
      </div>}
    </div>
  );
}

/** The legend: what a shade means (the hues are named in the column headings). */
export function MatrixLegend({ columns }: { columns: ColumnStyle }) {
  return <span data-testid="matrix-legend" className="flex items-center gap-1 text-[11px] text-slate-500" title="Each cell's shade grows with its count, relative to the largest cell in its column; empty cells are blank">
    <span className="mr-0.5">fewer</span>
    {[0.25, 0.55, 0.84].map((alpha) => <span key={alpha} aria-hidden="true" className="inline-block h-2.5 w-2.5" style={{ background: `${columns.repair.color}${hex(alpha)}` }} />)}
    <span className="ml-0.5">more</span><span aria-hidden="true" className="ml-2 inline-block h-2.5 w-2.5 border border-slate-200 bg-white" /><span>none</span>
  </span>;
}

export function ConsequenceSummary({ testId = "consequence-summary", title, meta, onReset, rows, columns, groupingLabel, groupingKey, onHighlight, activeLabel,
  header, actions, inspectorLabel, inspectorCount, inspector, inspectorTestId = "summary-inspector", inspectorOpen = false, empty, body }: {
  testId?: string;
  title: ReactNode;
  meta?: ReactNode;
  /** A scoped summary (a selected petal) can be reset to the whole population. */
  onReset?: () => void;
  rows: MatrixRow[];
  columns: ColumnStyle;
  groupingLabel: string;
  groupingKey?: string;
  onHighlight: (label: string, ids: string[]) => void;
  activeLabel?: string | null;
  /** One line beside the title (e.g. how many occurrences differ between A and B). */
  header?: ReactNode;
  actions?: ReactNode;
  inspectorLabel: string;
  inspectorCount: number;
  inspector: ReactNode;
  inspectorTestId?: string;
  inspectorOpen?: boolean;
  /** Shown instead of the matrix when it would add nothing (nothing proposed). */
  empty?: ReactNode;
  /** A visualization shown in place of the matrix (View 4: the context-to-entity repair flow). */
  body?: ReactNode;
}) {
  const [open, setOpen] = useState(inspectorOpen);
  return (
    <section data-testid={testId} className="grid h-full min-h-0 grid-rows-[auto_minmax(0,1fr)_auto] bg-white">
      <div className="flex min-w-0 items-baseline gap-2 border-b border-slate-200 px-2.5 py-1">
        <b className="min-w-0 truncate text-[12.5px] font-semibold text-slate-900">{title}</b>
        {meta && <span className="min-w-0 truncate text-[11.5px] text-slate-500">{meta}</span>}
        {header}
        <span className="ml-auto flex shrink-0 items-center gap-2">
          {rows.length > 0 && !open && body === undefined && <MatrixLegend columns={columns} />}
          {actions}
          {onReset && <button type="button" aria-label="Show the whole population" title="Show the whole population" data-testid="summary-reset"
            className="grid h-5 w-5 place-items-center text-slate-400 hover:text-slate-800" onClick={onReset}><X size={13} /></button>}
        </span>
      </div>
      {!open && (body !== undefined ? <div className="min-h-0 px-1.5 pb-1 pt-0.5">{body}</div> : <div className="min-h-0 overflow-auto px-2.5">
        {rows.length ? <OutcomeMatrix rows={rows} columns={columns} groupingLabel={groupingLabel} groupingKey={groupingKey} onHighlight={onHighlight} activeLabel={activeLabel} /> : empty}
      </div>)}
      {open && <div className="min-h-0" />}
      {inspectorCount > 0 && <details data-testid={inspectorTestId} open={open} onToggle={(event) => setOpen(event.currentTarget.open)}
        className={cx("min-h-0 border-t border-slate-200 px-2.5 py-1 text-[12.5px]", open && "row-start-2 row-end-4 grid grid-rows-[auto_minmax(0,1fr)] border-t-0")}>
        <summary className="cursor-pointer text-[12px] text-[#155d8d] hover:underline">{open ? "Back to the matrix" : `${inspectorLabel} (${inspectorCount})`}</summary>
        <div className="min-h-0 overflow-auto pt-1">{inspector}</div>
      </details>}
    </section>
  );
}
