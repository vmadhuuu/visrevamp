import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { api } from "../services/api";
import type { AnnotationCase, BoundaryCorrection, Entity, RuntimeCandidate, RuntimeEntity } from "../types";
import { TableContextView } from "../views/source-context/TableContextView";
import { EntityCandidatesView, type CorrectionSelectionSource } from "../views/evidence-workbench/EntityCandidatesView";
import type { CaseBoundaryState } from "../state/boundaryState";

type Props = {
  item: AnnotationCase | null;
  relatedCases: AnnotationCase[];
  mentionCases: AnnotationCase[];
  state: CaseBoundaryState | null;
  correction: BoundaryCorrection | null | undefined;
  readOnly: boolean;
  onRelatedCaseSelect: (id: string) => void;
  onCorrection: (decision: "keep" | "replace" | "nil", entity: RuntimeEntity | RuntimeCandidate | Entity, source: CorrectionSelectionSource) => void;
};

function entityId(entity: { uri?: string | null; entity_id?: string } | null | undefined) { return entity?.uri || entity?.entity_id || "NIL"; }
function entityTitle(entity: { label?: string | null; uri?: string | null; entity_id?: string } | null | undefined) {
  if (!entity) return "NIL · no linked entity";
  const id = entityId(entity).match(/Q\d+$/)?.[0] || entityId(entity);
  return `${entity.label || id} · ${id}`;
}

export function SourceDiagnosisView({ item, relatedCases, mentionCases, state, correction, readOnly, onRelatedCaseSelect, onCorrection }: Props) {
  const [searchTerm, setSearchTerm] = useState("");
  const [showAdvanced, setShowAdvanced] = useState(false);
  const search = useMutation({ mutationFn: (query: string) => api.entities(query) });
  if (!item) return <div className="grid h-full place-items-center p-4 text-xs text-slate-500">Select a source cell to inspect its annotation.</div>;
  const current = item.current_predicted_entity;
  const candidates = item.candidate_entities.filter(candidate => entityId(candidate) !== entityId(current));
  const selectedHeader = String(item.column_context.header || `Column ${item.column_index + 1} · header unavailable`);
  const proposal = correction?.proposed_entity;
  return <section data-testid="source-diagnosis" data-selected-case-id={item.annotation_id} className="grid h-full min-h-0 grid-rows-[auto_minmax(220px,1fr)_minmax(260px,0.9fr)] overflow-hidden bg-white">
    <div className="flex items-center justify-between gap-2 border-b border-slate-200 px-3 py-2"><div className="min-w-0"><h2 className="m-0 text-[13px] font-semibold text-slate-900">Source and entity</h2><p className="m-0 truncate text-[11px] text-slate-600"><strong>{selectedHeader}</strong> · {item.surface_value} · row {item.row_index}</p></div><span className="shrink-0 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-600">{String(item.dataset_metadata.annotation_type || "CEA")}</span></div>
    <TableContextView key={item.annotation_id} item={item} relatedCases={relatedCases} onRelatedCaseSelect={onRelatedCaseSelect} />
    <div className="min-h-0 overflow-auto border-t border-slate-200 bg-[#fbfcfe] p-2.5"><div className="grid gap-1.5 sm:grid-cols-2"><div className="min-w-0 rounded border border-slate-200 bg-white p-2"><span className="block text-[10px] font-semibold uppercase tracking-wide text-slate-500">Current annotation</span><strong className="mt-0.5 block break-words text-[12px] text-slate-900">{entityTitle(current)}</strong>{current?.description && <span className="mt-0.5 block text-[10px] leading-snug text-slate-600">{current.description}</span>}</div><div className="min-w-0 rounded border border-[#a6cce4] bg-[#f0f7fc] p-2"><span className="block text-[10px] font-semibold uppercase tracking-wide text-[#176ca6]">Intended correction · selected cell</span><strong className="mt-0.5 block break-words text-[12px] text-slate-900">{proposal ? entityTitle(proposal) : "Choose an entity below"}</strong><span className="mt-0.5 block text-[10px] text-slate-600">Choosing here does not authorize other cells.</span></div></div>
      <div className="mt-2 flex flex-wrap items-center gap-1.5"><span className="mr-1 text-[11px] font-semibold text-slate-700">Entity choices</span>{current && <button type="button" disabled={readOnly} onClick={() => onCorrection("keep", current, "current")} className="rounded border border-slate-300 bg-white px-2 py-1 text-[10px] font-medium text-slate-700 hover:border-[#176ca6]">Keep current</button>}{candidates.slice(0, 3).map(candidate => <button key={entityId(candidate)} type="button" disabled={readOnly} onClick={() => onCorrection("replace", candidate, "candidate")} title={candidate.description || undefined} className="rounded border border-slate-300 bg-white px-2 py-1 text-[10px] font-medium text-slate-700 hover:border-[#176ca6]">{entityTitle(candidate)}</button>)}<button type="button" disabled={readOnly} onClick={() => onCorrection("nil", { entity_id: "NIL", uri: "NIL", label: "NIL", kg_source: "none" }, "nil")} className="rounded border border-slate-300 bg-white px-2 py-1 text-[10px] font-medium text-slate-700 hover:border-[#176ca6]">NIL</button></div>
      <form className="mt-2 flex gap-1.5" onSubmit={event => { event.preventDefault(); if (searchTerm.trim()) search.mutate(searchTerm.trim()); }}><input aria-label="Search for an entity" value={searchTerm} onChange={event => setSearchTerm(event.target.value)} placeholder={`Search for ${item.surface_value} or an entity ID`} className="min-w-0 flex-1 rounded border border-slate-300 bg-white px-2 py-1 text-[11px] outline-[#176ca6]" /><button type="submit" disabled={!searchTerm.trim() || search.isPending} className="rounded bg-[#176ca6] px-2.5 py-1 text-[10px] font-semibold text-white disabled:opacity-50">Search entities</button></form>
      {search.error && <p role="alert" className="my-1 text-[10px] text-red-700">Entity search failed. Try again.</p>}
      {search.data && <div className="mt-1.5 grid gap-1">{search.data.slice(0, 5).map(entity => <button key={entity.uri} type="button" disabled={readOnly} onClick={() => onCorrection("replace", entity, "search")} className="rounded border border-slate-200 bg-white px-2 py-1 text-left hover:border-[#176ca6]"><strong className="block text-[11px] text-slate-800">{entityTitle(entity)}</strong>{entity.description && <span className="block text-[10px] text-slate-600">{entity.description}</span>}</button>)}{!search.data.length && <span className="text-[10px] text-slate-500">No matching entities found.</span>}</div>}
      <button type="button" onClick={() => setShowAdvanced(value => !value)} aria-expanded={showAdvanced} className="mt-2 text-[10px] font-medium text-[#176ca6] hover:underline">{showAdvanced ? "Hide" : "Show"} detailed candidate evidence</button>
      {showAdvanced && <div className="mt-1 min-h-64 rounded border border-slate-200 bg-white"><EntityCandidatesView compact item={item} state={state} readOnly={readOnly} mentionCases={mentionCases} onCorrection={onCorrection} /></div>}
    </div>
  </section>;
}
