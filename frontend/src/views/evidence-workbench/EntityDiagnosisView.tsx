import { StepTag } from "../../components/StepTag";
import { useState } from "react";
import { Info } from "lucide-react";
import { useMutation } from "@tanstack/react-query";
import { api } from "../../services/api";
import type { AnnotationCase, BoundaryCorrection, Entity, LinkedCellContext, RuntimeCandidate, RuntimeEntity, BoundaryHypothesis } from "../../types";
import type { CorrectionSelectionSource } from "./EntityCandidatesView";
import { EntityEvidenceCanvas } from "./EntityEvidenceCanvas";
import { candidateKey } from "./logic/entityPartition";
import "./EntityDiagnosisView.css";

type LinkedEntity = RuntimeEntity | RuntimeCandidate | Entity;
type Props = {
  /** Inside a governed region's View 3 the panel already has a header; omit this one. */
  headerless?: boolean;
  item: AnnotationCase | null;
  correction: BoundaryCorrection | null | undefined;
  readOnly: boolean;
  onCorrection: (decision: "keep" | "replace" | "nil", entity: LinkedEntity, source: CorrectionSelectionSource) => void;
  onSourceFocus?: (indices: number[]) => void;
  /** The detective's coordinated highlight: source cells in View 2 and candidates here. */
  onEvidenceFocus?: (indices: number[], candidateIds: string[]) => void;
  onHypothesis?: (hypothesis: BoundaryHypothesis | null) => void;
  highlightedCandidateIds?: string[];
  linkedCells?: LinkedCellContext;
  seedSupporting?: boolean;
  seedNote?: string | null;
};
const keyOf = (entity: { uri?: string | null; entity_id?: string } | null | undefined) => entity?.uri || entity?.entity_id || "NIL";
const labelOf = (entity: { label?: string | null; text?: string; uri?: string | null; entity_id?: string } | null | undefined) => entity?.label || entity?.text || keyOf(entity).match(/Q\d+$/)?.[0] || keyOf(entity);

export function EntityDiagnosisView({ headerless = false, item, correction, readOnly, onCorrection, onSourceFocus, onEvidenceFocus, onHypothesis, highlightedCandidateIds = [], linkedCells, seedSupporting = false, seedNote = null }: Props) {
  const [query, setQuery] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [details, setDetails] = useState(false);
  const [selected, setSelected] = useState<{ caseId: string; entity: LinkedEntity; source: CorrectionSelectionSource } | null>(null);
  const search = useMutation({ mutationFn: (term: string) => api.entities(term) });
  if (!item) return <div className="grid h-full place-items-center text-xs text-slate-500">Select a source cell.</div>;
  const current = item.current_predicted_entity;
  // A bridged reference-planner case's label under repair is a reference annotation, not an AI
  // prediction; say which (TECHNICAL_DESIGN.md, "What current means").
  const currentRole = typeof item.dataset_metadata.working_annotation_label === "string" ? item.dataset_metadata.working_annotation_label : "Current";
  const candidates = item.candidate_entities.filter(candidate => keyOf(candidate) !== keyOf(current));
  const proposed = correction?.proposed_entity;
  const proposedKey = proposed ? keyOf(proposed) : null;
  const proposedCandidate = [...item.candidate_entities, ...(search.data ?? [])].find(candidate => keyOf(candidate) === proposedKey);
  const proposedRecord = proposed && (typeof proposed.uri === "string" || typeof proposed.entity_id === "string")
    ? { entity_id: String(proposed.entity_id || proposed.uri), uri: typeof proposed.uri === "string" ? proposed.uri : null,
        label: correction?.selection_source === "search" && typeof proposed.label === "string" ? proposed.label : String(proposed.uri || proposed.entity_id).match(/Q\d+$/)?.[0] || String(proposed.uri || proposed.entity_id),
        description: typeof proposed.description === "string" ? proposed.description : null,
        kg_source: typeof proposed.kg_source === "string" ? proposed.kg_source : "unknown" } satisfies RuntimeEntity
    : null;
  const inspected = selected?.caseId === item.annotation_id ? selected : null;
  const compared = inspected?.entity ?? proposedCandidate ?? proposedRecord ?? candidates.find(candidate => keyOf(candidate) !== "NIL") ?? null;
  const alternative = compared && keyOf(compared) !== keyOf(current) ? compared : null;
  const comparedSource = inspected?.source ?? (proposedCandidate ? "candidate" : proposedRecord ? "search" : "candidate");
  const inspect = (entity: LinkedEntity, source: CorrectionSelectionSource) => {
    setSelected({ caseId: item.annotation_id, entity, source });
    if (source === "search") setSearchOpen(false);
  };
  return <section data-testid="entity-diagnosis" data-selected-case-id={item.annotation_id} className="flex h-full min-h-0 flex-col overflow-hidden bg-white">
    {!headerless && <header className="flex items-center justify-between border-b border-slate-200 px-3 py-2"><h2 className="m-0 text-[13px] font-semibold text-slate-900"><span className="mr-1.5 inline-grid h-5 w-5 place-items-center rounded-full bg-[#1f5fb0] text-[10px] text-white">3</span>Entity Diagnosis<StepTag>Decide</StepTag></h2></header>}
    <div className="min-h-0 flex-1 overflow-auto px-2.5 pb-2 pt-2">
      <EntityEvidenceCanvas key={item.annotation_id} item={item} inspectedId={alternative ? candidateKey({ entity_id: keyOf(alternative) }) : null} highlightedCandidateIds={highlightedCandidateIds} linkedCells={linkedCells}
        onInspect={candidate => { const listed = item.candidate_entities.find(source => keyOf(source) === keyOf(candidate)); inspect(listed ?? candidate, listed ? "candidate" : "search"); }}
        onSourceFocus={indices => onSourceFocus?.(indices)} onEvidenceFocus={(indices, candidateIds) => onEvidenceFocus?.(indices, candidateIds)} onHypothesis={onHypothesis} />
      <div className="diagnosis-decision" aria-label="Annotation decision">
        <div className="diagnosis-compare">
          <span className="diagnosis-role"><i className="diagnosis-dot diagnosis-dot-current" aria-hidden="true" />{currentRole}</span><strong title={current ? `${labelOf(current)} · ${current.description || "no description"}` : undefined}>{current ? labelOf(current) : "No link"}</strong>
          <span className="diagnosis-role"><i className="diagnosis-dot" aria-hidden="true" />{proposed ? "Intended" : "Compare"}</span>{alternative ? <strong title={`${labelOf(alternative)} · ${"description" in alternative && alternative.description ? alternative.description : "no description"}`}>{labelOf(alternative)}{"description" in alternative && alternative.description && <small> · {alternative.description}</small>}</strong> : <span className="diagnosis-none">Select a candidate above</span>}
          {proposed && seedSupporting && <span className="diagnosis-seed" title={seedNote || undefined}>seed supports</span>}
        </div>
        {seedNote && <span data-testid="seed-note" className="sr-only">{seedNote}</span>}
        {proposed && !seedNote && <span data-testid="seed-teaching-status" className="sr-only">{seedSupporting ? 'Seed · supporting example' : 'Seed · not used as an example'}</span>}
        {proposed && <span className="sr-only">Intended: {labelOf(proposed)}</span>}
      <div className="diagnosis-actions"><button type="button" aria-label="Keep current" disabled={readOnly || !current} onClick={() => current && onCorrection("keep", current, "current")}>Keep</button><button type="button" className="diagnosis-use" disabled={readOnly || !alternative} onClick={() => alternative && onCorrection("replace", alternative, comparedSource)}>Use this entity</button><button type="button" aria-label="No matching entity (NIL)" disabled={readOnly} onClick={() => onCorrection("nil", { entity_id: "NIL", uri: "NIL", label: "NIL", kg_source: "none" }, "nil")}>NIL</button><button type="button" aria-expanded={searchOpen} onClick={() => setSearchOpen(value => !value)}>Search</button><button type="button" className="diagnosis-info" aria-label={details ? "Hide provenance" : "Show provenance"} aria-expanded={details} onClick={() => setDetails(value => !value)}><Info size={15} /></button></div>
      </div>
      {searchOpen && <form className="mt-1.5 flex gap-1" onSubmit={event => { event.preventDefault(); if (query.trim()) search.mutate(query.trim()); }}><input aria-label="Search for an entity" value={query} onChange={event => setQuery(event.target.value)} placeholder="Entity name or ID" className="min-w-0 flex-1 border border-slate-300 px-2 py-1 text-[10px]" /><button type="submit" aria-label="Find entities" disabled={!query.trim() || search.isPending} className="bg-[#176ca6] px-2 text-[10px] font-semibold text-white disabled:opacity-40">Find</button></form>}
      {searchOpen && search.error && <p role="alert" className="text-[10px] text-red-700">Entity search failed.</p>}
      {searchOpen && search.data && <div className="mt-1 flex max-h-[54px] flex-wrap gap-1 overflow-auto" aria-label="Entity search results">{search.data.map(entity => <button key={entity.uri} type="button" onClick={() => inspect(entity, 'search')} className="max-w-full truncate rounded border border-slate-200 px-1.5 py-0.5 text-[9.5px] hover:border-[#176ca6]">{labelOf(entity)}</button>)}</div>}
      {details && <div data-testid="entity-provenance" className="mt-1 space-y-0.5 border-t border-slate-200 pt-1 text-[9.5px] text-slate-600"><div>Source: {item.table_id} · row {item.row_index} · column {item.column_index}</div><div>Current: {keyOf(current)} · {current?.kg_source || "source unavailable"}</div>{compared && <div>Alternative: {keyOf(compared)} · {"kg_source" in compared ? compared.kg_source : "source unavailable"}</div>}</div>}
    </div>
  </section>;
}
