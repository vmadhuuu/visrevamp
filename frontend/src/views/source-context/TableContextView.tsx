import { Chip, Tooltip } from "@mui/material";
import { useLayoutEffect, useRef } from "react";
import type { AnnotationCase } from "../../types";
import { bodyText, cx, labelText } from "../../styles/boundaryUi";
import {
  normalizedRecordValue,
  RELATED_ROWS,
  rankRelatedRecords,
  recordHeaders,
  recordValuesByHeader,
  type RecordRelationship,
} from "../../lib/recordComparison";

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

type Props = {
  item: AnnotationCase | null;
  highlightedColumns?: number[];
  // The entity inspected or chosen in View 4; related records already linked to it are marked.
  inspectedEntity?: InspectedEntity | null;
  relatedCases?: AnnotationCase[];
  onRelatedCaseSelect?: (caseId: string) => void;
};

export function TableContextView({ item, highlightedColumns = [], relatedCases = [], onRelatedCaseSelect, inspectedEntity = null }: Props) {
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
  if (!item) return <div className={cx("flex h-full items-center justify-center p-4 text-center", labelText)}>Select a case in the map to inspect its source table.</div>;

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
