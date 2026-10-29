import { Alert, Button, CircularProgress, Stack, TextField } from "@mui/material";
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../../services/api";
import type { AnnotationCase, Entity, RuntimeCandidate, RuntimeEntity } from "../../types";
import type { CaseBoundaryState } from "../../state/boundaryState";
import { bodyText, cx, labelText } from "../../styles/boundaryUi";
import { buildCandidateEvidenceModel, type CandidateEvidenceRow } from "./logic/candidateEvidence";
import { buildCandidateSignalModel } from "./logic/candidateSignals";
import { CandidateEvidenceAtlas } from "./candidate-atlas/CandidateEvidenceAtlas";

function entityId(entity: RuntimeEntity | RuntimeCandidate | Entity) {
  return entity.uri || ("entity_id" in entity ? entity.entity_id : "");
}

export type CorrectionSelectionSource = "current" | "candidate" | "search" | "nil";

type Props = {
  compact?: boolean;
  item: AnnotationCase | null;
  state: CaseBoundaryState | null;
  readOnly?: boolean;
  onCorrection: (decision: "keep" | "replace" | "nil", entity: RuntimeEntity | RuntimeCandidate | Entity, source: CorrectionSelectionSource) => void;
  onSearchEvent?: (event: "requested" | "results", resultCount?: number) => void;
  // Reports the candidate the reviewer inspects (clicks its name) or chooses, so Views 2 and 3
  // can highlight related cases. Inspecting never chooses.
  onInspect?: (candidate: RuntimeCandidate) => void;
  /** Every cell of this mention under review, so each candidate can show how many already link to it. */
  mentionCases?: AnnotationCase[];
};

export function EntityCandidatesView({ item, state, compact=false, readOnly = false, onCorrection, onSearchEvent, onInspect, mentionCases }: Props) {
  // Focus and choice belong to the cell they were made on. Selecting another cell (in View 5,
  // the map or the table) starts from that cell's own link instead of the previous cell's focus.
  const [focus, setFocus] = useState<{ caseId: string; id: string } | null>(null);
  const [selection, setSelection] = useState<{ caseId: string; id: string } | null>(null);
  const [searchOpen, setSearchOpen] = useState(false);
  const [query, setQuery] = useState("");
  const search = useMutation({ mutationFn: (value: string) => api.entities(value), onSuccess: (results) => onSearchEvent?.("results", results.length) });

  if (!item || !state) return <div className={cx("flex h-full items-center justify-center p-4 text-center", labelText)}>Select a map case to review its entity choices.</div>;

  const caseId = item.annotation_id;
  const focusedCandidateId = focus?.caseId === caseId ? focus.id : "";
  const selectedCandidateId = selection?.caseId === caseId ? selection.id : "";
  const setFocusedCandidateId = (id: string) => setFocus({ caseId, id });
  const setSelectedCandidateId = (id: string) => setSelection({ caseId, id });
  const current = item.current_predicted_entity;
  // A link the cached search never returned still gets a full ledger row, ranked after the search
  // results (so its retrieval bar is empty) and tagged, so it is judged on the same evidence.
  const currentId = current ? entityId(current) : "";
  // With no cached candidates at all, the existing empty state (current link + Keep) applies.
  const currentListed = !currentId || /^nil$/i.test(currentId) || !item.candidate_entities.length || item.candidate_entities.some((candidate) => entityId(candidate) === currentId);
  const candidates: RuntimeCandidate[] = currentListed || !current ? item.candidate_entities : [
    ...item.candidate_entities,
    { ...current, aliases: [], types: [], description: current.description ?? null, evidence: { retrieval_rank: item.candidate_entities.length + 1, not_in_search: true } },
  ];
  const signalModel = buildCandidateSignalModel(candidates, current);
  const evidenceModel = buildCandidateEvidenceModel(item, signalModel.rows);
  // Mention consensus: how many cells with this same text currently link to each entity.
  const sameMention = (mentionCases ?? []).filter((other) => other.surface_value.trim().toLowerCase() === item.surface_value.trim().toLowerCase());
  const consensusCounts = new Map<string, number>();
  for (const other of sameMention) { const key = other.current_predicted_entity?.uri || other.current_predicted_entity?.entity_id; if (key) consensusCounts.set(key, (consensusCounts.get(key) ?? 0) + 1); }
  const consensus = sameMention.length ? { counts: consensusCounts, total: sameMention.length } : null;
  // The other cells of this mention in the same table and column, grouped by their current link.
  const linkKey = (other: AnnotationCase) => other.current_predicted_entity?.uri || other.current_predicted_entity?.entity_id || "NIL";
  const peers = sameMention.filter((other) => other.annotation_id !== item.annotation_id && other.table_id === item.table_id && other.column_index === item.column_index);
  const peerGroups = new Map<string, { key: string; label: string; count: number; matchesCell: boolean }>();
  for (const other of peers) {
    const key = linkKey(other);
    const group = peerGroups.get(key) ?? { key, label: /^nil$/i.test(key) ? "no link" : String(other.current_predicted_entity?.label || key), count: 0, matchesCell: key === linkKey(item) };
    group.count += 1;
    peerGroups.set(key, group);
  }
  const columnPeers = peers.length ? { column: item.column_index, total: peers.length, links: [...peerGroups.values()].sort((a, b) => b.count - a.count || a.label.localeCompare(b.label)) } : null;
  const nilEntity = { entity_id: "NIL", uri: "NIL", label: "NIL / no matching entity", kg_source: "none" };
  const inspect = (id: string) => {
    setFocusedCandidateId(id);
    const candidate = candidates.find((entity) => entityId(entity) === id);
    if (candidate) onInspect?.(candidate);
  };
  const choose = (row: CandidateEvidenceRow) => { const id = entityId(row.candidate); setFocusedCandidateId(id); setSelectedCandidateId(id); onCorrection("replace", row.candidate, "candidate"); };
  const keep = (entity: RuntimeEntity | RuntimeCandidate) => { const id = entityId(entity); setFocusedCandidateId(id); setSelectedCandidateId(id); onCorrection("keep", entity, "current"); };
  const defaultFocused = evidenceModel.rows.find((row) => row.isCurrent) ?? evidenceModel.rows[0];
  const initialFocusId = focusedCandidateId || (defaultFocused ? entityId(defaultFocused.candidate) : "");

  return (
    <div data-testid="entity-candidates" className="h-full min-h-0 overflow-hidden">
      {searchOpen ? (
        <div className="grid h-full min-h-0 grid-rows-[auto_minmax(0,1fr)] overflow-hidden rounded-xl border border-slate-200 bg-slate-50/70 p-2.5">
          <Stack direction={compact?"column":"row"} spacing={0.75}>
            <TextField size="small" fullWidth label="Entity name" value={query} onChange={(event) => setQuery(event.target.value)} />
            <Button size="small" variant="outlined" disabled={!query.trim() || search.isPending} onClick={() => { onSearchEvent?.("requested"); search.mutate(query.trim()); }}>{search.isPending ? <CircularProgress size={16} /> : "Search"}</Button>
            <Button size="small" color="inherit" onClick={() => setSearchOpen(false)}>Back to candidates</Button>
          </Stack>
          <div className="min-h-0 overflow-y-auto">
            {search.error && <Alert severity="error" className="!mt-1.5 !text-[11px]">{String(search.error)}</Alert>}
            <div className={cx("mt-2 grid content-start gap-1.5",compact?"grid-cols-1":"grid-cols-2")}>{search.data?.slice(0, 6).map((entity) => <button type="button" key={entity.uri} onClick={() => onCorrection("replace", entity, "search")} className={cx("min-w-0 rounded-lg border border-slate-200 bg-white p-2 text-left hover:border-[#176ca6]/40 hover:bg-[#f6faff]", bodyText)}><span className="block whitespace-normal [overflow-wrap:anywhere] font-semibold text-slate-900">{entity.label ?? entity.text}</span>{entity.description && <span className="mt-0.5 block whitespace-normal [overflow-wrap:anywhere] text-[10px] leading-tight text-slate-500">{entity.description}</span>}</button>)}</div>
            {!search.isPending && search.data && !search.data.length && <Alert severity="info" className="!mt-2 !text-[11px]">No matching entity was returned.</Alert>}
          </div>
        </div>
      ) : (
        <CandidateEvidenceAtlas compact={compact} rows={evidenceModel.rows} storedLabel={signalModel.metric?.shortLabel ?? "Stored"} focusedId={initialFocusId} focusExplicit={Boolean(focusedCandidateId)} columnPeers={columnPeers} selectedCandidateId={selectedCandidateId} currentEntity={current ?? null} disabled={readOnly} onFocus={inspect} onChoose={choose} onKeep={keep} onNil={() => onCorrection("nil", nilEntity, "nil")} onSearch={() => { setQuery(item.surface_value); setSearchOpen(true); }} consensus={consensus} />
      )}
    </div>
  );
}
