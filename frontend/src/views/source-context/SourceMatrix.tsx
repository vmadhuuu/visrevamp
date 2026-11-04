import { interpolateLab } from "d3";
import { useMemo } from "react";
import { labelKey, labelText } from "../../governance/decisionForm";
import { sourceMatrix, type MatrixCell, type PanelCell } from "../../governance/inspection";
import { currentLabel, type Grouping } from "../../governance/model";
import { ui } from "../../governance/ui";
import { entityName, roleName } from "../../governance/vocabulary";
import { cx } from "../../styles/boundaryUi";
import type { PlanCase, PlanOccurrence } from "../../types";
import type { OverlayTarget } from "../petal-graph/consequence/consequenceModel";
import { SourceMark } from "./marks";

/** Agreement with the annotation under review is quiet; only a different answer takes a hue. */
const AGREE = "#dde3ea";
const CELL = 16;

type Props = {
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
export function SourceMatrix({ caseData, occurrence, legend, names, grouping, lit, onPick, onSelect }: Props) {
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
