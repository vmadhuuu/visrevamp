import { useState } from "react";
import { ChevronDown, ChevronUp, X } from "lucide-react";
import type { AnnotationCase } from "../types";
import { recordHeaders } from "../lib/recordComparison";
import { buildEntityEvidence, type EvidenceEntity, type EvidenceCell, type EvidenceRow, type EvidenceSide } from "../views/evidence-workbench/logic/entityEvidence";
import "./EntityEvidenceComparison.css";

type Props = { item: AnnotationCase; current: EvidenceEntity | null; alternative: EvidenceEntity | null };
const labelOf = (entity: EvidenceEntity | null) => entity && "label" in entity && entity.label ? entity.label : entity && "text" in entity ? entity.text : "";
const descriptionOf = (entity: EvidenceEntity | null) => entity && "description" in entity && typeof entity.description === "string" ? entity.description : "";
const genuine = (header: string) => !/^(?:col(?:umn)?\s*\d+|Column \d+ · header unavailable)$/i.test(header);

function Track({ row, side, cell, active, onInspect }: { row: EvidenceRow; side: EvidenceSide; cell: EvidenceCell; active: boolean; onInspect: () => void }) {
  const status = cell.state === "match" ? "literal agreement" : cell.state === "conflict" ? "conflict" : "unverified";
  return <button type="button" className={`diagnosis-track diagnosis-track-${side} diagnosis-track-${cell.state}${row.priority === "shared" ? " diagnosis-track-shared" : ""}`} onClick={onInspect} aria-pressed={active} aria-label={`${row.label}, ${side}: ${status}. Inspect evidence`} title={`${row.sourceField}: ${row.sourceValue} · ${cell.candidateField}: ${cell.candidateValue} · ${cell.method}`}>
    {side === "current" && <span className="diagnosis-track-end">{cell.state === "conflict" && <X size={13} aria-hidden="true" />}</span>}
    <span className="diagnosis-track-line" />
    {side === "alternative" && <span className="diagnosis-track-end">{cell.state === "conflict" && <X size={13} aria-hidden="true" />}</span>}
    {cell.state === "conflict" && cell.compactValue && <span className="diagnosis-track-value">{cell.compactValue}</span>}
  </button>;
}

function EvidenceRowView({ row, itemId, focused, onFocus }: { row: EvidenceRow; itemId: string; focused: { caseId: string; rowId: string; side: EvidenceSide } | null; onFocus: (rowId: string, side: EvidenceSide) => void }) {
  return <div className={`diagnosis-evidence-row diagnosis-evidence-${row.priority}`} data-testid={`evidence-row-${row.id}`}>
    <Track row={row} side="current" cell={row.current} active={focused?.caseId === itemId && focused.rowId === row.id && focused.side === "current"} onInspect={() => onFocus(row.id, "current")} />
    <div className="diagnosis-axis-fact"><span>{row.label}</span>{row.centerValue && <strong title={row.sourceValue}>{row.centerValue}</strong>}</div>
    <Track row={row} side="alternative" cell={row.alternative} active={focused?.caseId === itemId && focused.rowId === row.id && focused.side === "alternative"} onInspect={() => onFocus(row.id, "alternative")} />
  </div>;
}

export function EntityEvidenceComparison({ item, current, alternative }: Props) {
  const [expanded, setExpanded] = useState(false);
  const [focused, setFocused] = useState<{ caseId: string; rowId: string; side: EvidenceSide } | null>(null);
  const [entityDetail, setEntityDetail] = useState<{ caseId: string; side: EvidenceSide } | null>(null);
  const evidence = alternative ? buildEntityEvidence(item, current, alternative) : null;
  const allRows = evidence ? [...evidence.visible, ...evidence.additional, ...evidence.unverified] : [];
  const focusedRow = focused?.caseId === item.annotation_id ? allRows.find(row => row.id === focused.rowId) : null;
  const headers = recordHeaders(item);
  const targetHeader = headers[item.column_index] ?? "";
  const showHeaderInSource = genuine(targetHeader) && !evidence?.visible.some(row => row.id === "column" || (row.id === "type" && row.sourceField === "target column header"));
  const focus = (rowId: string, side: EvidenceSide) => { setEntityDetail(null); setFocused(value => value?.caseId === item.annotation_id && value.rowId === rowId && value.side === side ? null : { caseId: item.annotation_id, rowId, side }); };
  const inspectEntity = (side: EvidenceSide) => { setFocused(null); setEntityDetail(value => value?.caseId === item.annotation_id && value.side === side ? null : { caseId: item.annotation_id, side }); };
  const activeEntityDetail = entityDetail?.caseId === item.annotation_id ? entityDetail.side : null;
  const selectedEntity = activeEntityDetail === "current" ? current : alternative;
  return <div className="diagnosis-visual">
    <div className="diagnosis-source" data-testid="source-row-substitution"><span className="diagnosis-source-kicker">Source{showHeaderInSource ? ` · ${targetHeader}` : ""}</span><strong title={item.surface_value}>{item.surface_value}</strong></div>
    <div className="diagnosis-entities" data-testid="entity-contrast"><button type="button" className="diagnosis-entity-heading" onClick={() => inspectEntity("current")} aria-label="Inspect current entity" title={`${labelOf(current)} · ${descriptionOf(current)}`}><span>Current</span><strong>{current ? labelOf(current) : "NIL"}</strong></button>{alternative ? <button type="button" className="diagnosis-entity-heading" onClick={() => inspectEntity("alternative")} aria-label="Inspect alternative entity" title={`${labelOf(alternative)} · ${descriptionOf(alternative)}`}><span>Alternative</span><strong>{labelOf(alternative)}</strong></button> : <div data-testid="choose-alternative" className="diagnosis-empty-entity">Pick another entity to compare</div>}</div>
    {evidence && <div data-testid="evidence-comparison" className="diagnosis-comparison" aria-label="Source to entity evidence comparison">
      {evidence.visible.map(row => <EvidenceRowView key={row.id} row={row} itemId={item.annotation_id} focused={focused} onFocus={focus} />)}
      {!evidence.hasDistinction && <div className="diagnosis-no-distinction">No distinguishing evidence in available fields</div>}
      {(evidence.unverified.length > 0 || evidence.additional.length > 0) && <button type="button" className="diagnosis-disclosure" aria-expanded={expanded} onClick={() => setExpanded(value => !value)}>{evidence.unverified.length} unverified{evidence.additional.length ? ` · ${evidence.additional.length} more` : ""}{expanded ? <ChevronUp size={13} aria-hidden="true" /> : <ChevronDown size={13} aria-hidden="true" />}</button>}
      {expanded && <div className="diagnosis-more-evidence">{[...evidence.additional, ...evidence.unverified].map(row => <EvidenceRowView key={row.id} row={row} itemId={item.annotation_id} focused={focused} onFocus={focus} />)}</div>}
      {focusedRow && <div role="region" aria-label="Evidence detail" className="diagnosis-detail"><div className="diagnosis-detail-heading"><strong>{focusedRow.label} · {focused!.side === "current" ? "Current" : "Alternative"}</strong><button type="button" onClick={() => setFocused(null)} aria-label="Close evidence detail"><X size={14} /></button></div><div><span>Source</span><strong>{focusedRow.sourceField}: {focusedRow.sourceValue}</strong></div><div><span>Entity</span><strong>{focusedRow[focused!.side].candidateField}: {focusedRow[focused!.side].candidateValue}</strong></div><p>{focusedRow[focused!.side].method}</p></div>}
    </div>}
    {activeEntityDetail && selectedEntity && <div role="region" aria-label="Entity detail" className="diagnosis-detail"><div className="diagnosis-detail-heading"><strong>{activeEntityDetail === "current" ? "Current" : "Alternative"} · {labelOf(selectedEntity)}</strong><button type="button" onClick={() => setEntityDetail(null)} aria-label="Close entity detail"><X size={14} /></button></div><p>{descriptionOf(selectedEntity) || "Description unavailable"}</p>{"types" in selectedEntity && Array.isArray(selectedEntity.types) && selectedEntity.types.length > 0 && <p>Types: {selectedEntity.types.join(" · ")}</p>}{"aliases" in selectedEntity && Array.isArray(selectedEntity.aliases) && selectedEntity.aliases.length > 0 && <p>Aliases: {selectedEntity.aliases.join(" · ")}</p>}</div>}
  </div>;
}
