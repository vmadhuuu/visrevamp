import { useMemo, useState } from "react";
import type { AnnotationCase, BoundaryCorrection, ConsequenceProjection } from "../../types";

import { impactSegments, type ImpactOutcome as Outcome } from "./impactSegments";

type Props = {
  cases: AnnotationCase[];
  correction: BoundaryCorrection | null | undefined;
  projection: ConsequenceProjection | null;
  hypothetical: boolean;
  selectedCaseId: string | null;
  onCaseSelect: (caseId: string) => void;
  /** Controlled outcome tab (the impact bar's segments select it). */
  active?: Outcome;
  onActiveChange?: (outcome: Outcome) => void;
};

function entityText(entity?: Record<string, unknown> | null) {
  if (!entity) return "NIL";
  const uri = String(entity.uri || entity.entity_id || "NIL");
  const label = String(entity.label || "");
  const qid = uri.match(/Q\d+$/)?.[0] || uri;
  return label && label !== qid ? `${label} · ${qid}` : qid;
}

export function ConsequenceDiffView({ cases, correction, projection, hypothetical, selectedCaseId, onCaseSelect, active: controlled, onActiveChange }: Props) {
  const [uncontrolled, setUncontrolled] = useState<Outcome>("change");
  const active = controlled ?? uncontrolled;
  const setActive = (outcome: Outcome) => { setUncontrolled(outcome); onActiveChange?.(outcome); };
  // One model for the impact bar and these tabs, so labels and counts always agree.
  const groups = useMemo(() => projection
    ? impactSegments(projection, hypothetical).segments.map(segment => ({ key: segment.key, label: segment.key_label, ids: segment.ids }))
    : [], [projection, hypothetical]);
  const visible = groups.find(group => group.key === active) ?? groups[0];
  const byId = useMemo(() => new Map(cases.map(item => [item.annotation_id, item])), [cases]);

  if (!correction) return <div className="flex h-full items-center justify-center px-3 text-center text-[11px] text-slate-500">Choose an intended entity to preview source-cell consequences.</div>;
  if (!projection) return <div className="flex h-full items-center justify-center px-3 text-center text-[11px] text-slate-500">Select teaching examples to compute a source-backed proposal preview. Machine proposals remain suggestions.</div>;

  return <div className="grid min-h-0 grid-rows-[auto_auto_auto_minmax(0,1fr)] overflow-hidden" data-testid="source-consequence-diff">
    <div className={`border-b border-slate-200 px-2 py-1 text-[9px] font-semibold ${hypothetical ? "bg-amber-50 text-amber-800" : "bg-[#edf7fc] text-[#155d8d]"}`}>{hypothetical ? "If machine proposals were approved · no cells authorized" : "Your current reviewed scope · no repair executed"}</div>
    <div className="flex flex-wrap items-center gap-x-1.5 gap-y-1 border-b border-slate-200 px-2 py-1.5" role="tablist" aria-label="Consequence outcome">
      {groups.map(group => <button key={group.key} role="tab" aria-selected={active === group.key} onClick={() => setActive(group.key)} className={`rounded border px-1.5 py-0.5 text-[9px] font-semibold ${active === group.key ? "border-[#176ca6] bg-[#e3f1fb] text-[#115d8e]" : "border-slate-200 bg-white text-slate-600"}`}>
        {group.label} <span className="tabular-nums">{group.ids.length}</span>
      </button>)}
    </div>
    <div className="flex items-center justify-between border-b border-slate-100 px-2 py-1 text-[9px] text-slate-500"><span>Source cell · current link → {hypothetical ? "proposed" : "reviewed"} outcome</span><span>{visible?.ids.length ?? 0} cells</span></div>
    <div className="min-h-0 overflow-auto" role="tabpanel">
      {visible?.ids.length ? visible.ids.map(id => {
        const item = byId.get(id);
        if (!item) return <div key={id} className="border-b border-slate-100 px-2 py-2 text-[10px] text-slate-500">{id} · source row unavailable in this region</div>;
        const headers = Array.isArray(item.table_context.headers) ? item.table_context.headers : [];
        const values = Array.isArray(item.row_context.values) ? item.row_context.values : [];
        const column = String(item.column_context.header || headers[item.column_index] || `column ${item.column_index + 1} · header unavailable`);
        const current = item.current_predicted_entity as Record<string, unknown> | null | undefined;
        const after = active === "change" || active === "already" ? correction.proposed_entity : current;
        const rowContext = values.map((value, index) => `${String(headers[index] || `column ${index + 1}`)}: ${String(value ?? "")}`).join(" · ");
        const nearby = values.map((value, index) => ({ value, index }))
          .filter(({ index }) => index !== item.column_index && Math.abs(index - item.column_index) <= 2)
          .slice(0, 4)
          .map(({ value, index }) => `${String(headers[index] || `column ${index + 1}`)}: ${String(value ?? "")}`)
          .join(" · ");
        return <button type="button" key={id} onClick={() => onCaseSelect(id)} aria-current={selectedCaseId === id ? "true" : undefined} className={`block w-full border-b border-slate-100 px-2 py-1.5 text-left hover:bg-[#f4f9fd] ${selectedCaseId === id ? "bg-[#eaf4fb]" : ""}`}>
          <span className="block truncate text-[10px] font-semibold text-slate-800"><span className="text-[#155d8d]">{column}</span> · {item.surface_value} <span className="font-normal text-slate-500">· {item.table_id.split(":").pop()} / row {item.row_index}</span></span>
          <span className="block truncate text-[10px] text-slate-500" title={rowContext}>{nearby || rowContext}</span>
          <span className="block truncate text-[10px] text-slate-700"><span className="text-slate-500">Current: {entityText(current)}</span> <span aria-hidden="true">→</span> <strong className={active === "change" ? "text-[#116899]" : "text-slate-700"}>After: {entityText(after)}</strong></span>
        </button>;
      }) : <div className="px-3 py-5 text-center text-[11px] text-slate-500">No cells in this outcome.</div>}
    </div>
  </div>;
}
