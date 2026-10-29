import { Check, X } from "lucide-react";
import { Button, Tooltip } from "@mui/material";
import { useEffect, useRef } from "react";
import type { CandidateEvidenceRow } from "../logic/candidateEvidence";
import { cx } from "../../../styles/boundaryUi";
import { selection } from "../../../styles/semanticColors";
import type { RuntimeCandidate, RuntimeEntity } from "../../../types";
import { entityId, entityLabel, ROLE_COLOR, CHECK_INK, LEDGER, AGAINST, type LedgerKey, type MentionConsensus, type ColumnPeers } from "./atlasShared";
import { CandidateTooltip } from "./CandidateTooltip";

/**
 * View 4's candidates as one ranked list with an evidence ledger per candidate (after
 * ValueCharts, Carenini & Loyd 2004): a diverging bar on a shared axis, the same for every kind of
 * entity. Right of the axis, the evidence for the candidate as four stacked segments in a fixed
 * order — name match, context fit (its description and types against the row and table), how
 * many other cells of this mention already link to it, and the linker's stored score. Left of the
 * axis, the evidence against it: the cell's own row contradicting what makes it distinct. A tick
 * marks the net. Under the name the reason is written out ("✗ 2021 ≠ row 2001", "61 of 65 cells
 * link here"). Every candidate appears once, in rank order, with its Keep / Choose action.
 * Label-blind heuristics for comparison, never calibrated confidence.
 */
export function CandidateEvidenceTable({
  rows,
  focused,
  focusExplicit,
  currentEntity,
  columnPeers,
  selectedCandidateId,
  storedLabel,
  disabled,
  consensus,
  onFocus,
  onChoose,
  onKeep,
}: {
  rows: CandidateEvidenceRow[];
  focused: CandidateEvidenceRow;
  focusExplicit: boolean;
  currentEntity: RuntimeEntity | null;
  columnPeers: ColumnPeers | null;
  selectedCandidateId: string;
  storedLabel: string;
  disabled: boolean;
  consensus: MentionConsensus | null;
  onFocus: (id: string) => void;
  onChoose: (row: CandidateEvidenceRow) => void;
  onKeep: (entity: RuntimeEntity | RuntimeCandidate) => void;
}) {
  const current = rows.find((row) => row.isCurrent) ?? null;
  // Only a candidate the reviewer clicked is compared (pink). Opening a cell shows its own link
  // alone, so View 4 never singles out an alternative the reviewer did not ask about.
  const compared = focusExplicit && !focused.isCurrent ? focused : null;
  // The focused row wears View 5's selection outline, whether the reviewer arrived by selecting a
  // cell (its own link is focused) or clicked a name here. A cell with no link and no click has
  // no focused row.
  const focusVisible = focusExplicit || focused.isCurrent;
  // A link that is not among the candidates (NIL, or an entity the search never returned) still
  // gets its own focused row, so selecting any cell outlines that cell's link.
  const linkOutsideList = !rows.some((row) => row.isCurrent);
  const currentName = currentEntity ? String(currentEntity.label || currentEntity.entity_id || currentEntity.uri || "") : "";
  const currentIsNil = !currentEntity || /^nil$/i.test(String(currentEntity.entity_id ?? "")) || /^nil$/i.test(currentName);
  const focusedKey = focusVisible ? entityId(focused) : null;
  const rowRefs = useRef(new Map<string, HTMLDivElement>());
  useEffect(() => {
    if (focusedKey) rowRefs.current.get(focusedKey)?.scrollIntoView?.({ block: "nearest" });
  }, [focusedKey]);
  const roleOf = (row: CandidateEvidenceRow) =>
    current && entityId(row) === entityId(current) ? "current" : compared && entityId(row) === entityId(compared) ? "other" : "rest";
  const scored = rows.some((row) => row.score !== null);
  const scoreOf = (row: CandidateEvidenceRow) => (scored ? row.score : rows.length > 1 ? 1 - (row.rank - 1) / (rows.length - 1) : null);
  const usedBy = (row: CandidateEvidenceRow) => consensus?.counts.get(entityId(row)) ?? 0;
  const value = (row: CandidateEvidenceRow, key: LedgerKey) =>
    key === "name" ? row.nameOverlap : key === "context" ? row.contextOverlap ?? 0 : key === "consensus" ? (consensus?.total ? usedBy(row) / consensus.total : 0) : scoreOf(row) ?? 0;
  // Ledger geometry: one shared scale for every row. Each "for" channel adds up to one unit, a
  // contradiction by the row takes one unit away, so the axis sits exactly one unit in and the bar
  // (a 200-unit viewBox, stretched to the row) runs from -1 to +4.
  const LW = 200, UNIT = LW / (LEDGER.length + 1), AXIS = UNIT, SEG = UNIT, CONFLICT = UNIT;
  const scaleTicks = Array.from({ length: LEDGER.length + 2 }, (_, index) => index - 1);
  const matched = rows.filter((row) => row.rowCheck.state === "match");
  const conflicted = rows.find((row) => row.rowCheck.state === "conflict");
  const reason = (row: CandidateEvidenceRow) =>
    row.rowCheck.state === "match" ? `Row mentions “${row.rowCheck.term}”` : "";
  const series = [current, compared].filter((row): row is CandidateEvidenceRow => Boolean(row));
  const accessible = [
    `${compared ? "Compare evidence" : "Evidence"}: ${series.map((row) => `${entityLabel(row)} (${roleOf(row) === "current" ? (compared ? "current" : "current · focused") : "focused"})`).join(" vs ")}`,
    `row check ${series.map((row) => `${row.rowCheck.state}${row.rowCheck.term ? ` ${row.rowCheck.term}` : ""}`).join(" vs ")}`,
    `${scored ? storedLabel.toLowerCase() : "rank"} ${series.map((row) => (scored ? (row.score ?? 0).toFixed(2) : `#${row.rank}`)).join(" vs ")}`,
    `${rows.length} candidates`,
  ].join("; ");
  const template = "minmax(0,1fr) 40px";

  return (
    <div data-testid="candidate-evidence-table" role="list" aria-label={accessible} className="flex min-h-0 min-w-0 flex-col px-1.5">
      {(matched.length > 0 || conflicted) && (
        <p data-testid="candidate-evidence-summary" className="m-0 mb-1 flex min-w-0 items-baseline gap-1 rounded-md bg-slate-100/80 px-1.5 py-[3px] text-[8.5px] leading-tight text-slate-600">
          <span aria-hidden="true" className="shrink-0" style={{ color: CHECK_INK[matched.length ? "match" : "conflict"] }}>{matched.length ? <Check size={12} /> : <X size={12} />}</span>
          {matched.length === 1
            ? <span className="min-w-0 whitespace-normal [overflow-wrap:anywhere]">Row mentions “{matched[0].rowCheck.term}” → <strong className="text-slate-800">{entityLabel(matched[0])}</strong></span>
            : matched.length > 1
              ? <span className="min-w-0 whitespace-normal [overflow-wrap:anywhere]">Row supports {matched.length} candidates</span>
              : <span className="min-w-0 whitespace-normal [overflow-wrap:anywhere]">Row says <strong className="text-slate-800">{conflicted!.rowCheck.rowTerm}</strong> · no candidate named for that year</span>}
        </p>
      )}
      {/* The column's own consensus: in a table where the same text means different things in
          different columns (two teams in an MLB standings row), this is the deciding evidence. */}
      {columnPeers && (
        <p data-testid="candidate-column-peers" className="m-0 mb-1 min-w-0 rounded-md bg-slate-100/80 px-1.5 py-[3px] text-[8.5px] leading-tight text-slate-600">
          <span className="font-semibold text-slate-700">Same column of this table</span> <span className="text-slate-400">(col{columnPeers.column}, {columnPeers.total} other {columnPeers.total === 1 ? "cell" : "cells"})</span>:{" "}
          {columnPeers.links.map((link, index) => (
            <span key={link.key}>{index > 0 && " · "}<strong style={{ color: link.matchesCell ? ROLE_COLOR.current : "#1e293b" }}>{link.label}</strong> {link.count}</span>
          ))}
        </p>
      )}
      {/* Legend, the same for every entity: what each colour adds or takes away, the net tick,
          and the name colours. Then the shared scale every bar is drawn on. */}
      <div data-testid="candidate-ledger-legend" className="grid gap-0.5 border-b border-slate-200 pb-1 text-[7px] leading-tight text-slate-500">
        <div className="flex flex-wrap items-center gap-x-1.5 gap-y-0.5">
          <span className="font-extrabold uppercase tracking-[.06em] text-slate-600">For</span>
          {LEDGER.map((channel) => <span key={channel.key} className="flex items-center gap-0.5"><span className="inline-block h-1.5 w-2.5 rounded-sm" style={{ background: channel.color }} />{channel.short}</span>)}
        </div>
        <div className="flex flex-wrap items-center gap-x-1.5 gap-y-0.5">
          <span className="font-extrabold uppercase tracking-[.06em] text-[#b91c1c]">Against</span>
          <span className="flex items-center gap-0.5"><span className="inline-block h-1.5 w-2.5 rounded-sm" style={{ background: AGAINST }} />row contradicts</span>
          <span className="flex items-center gap-0.5"><span className="inline-block h-2 w-[2px] bg-[#0b0b0b]" />net = for − against</span>
        </div>
        <div className="flex flex-wrap items-center gap-x-1.5">
          <span><strong style={{ color: ROLE_COLOR.current }}>Blue</strong> name = current link</span>
          <span><span aria-hidden="true" className="mr-0.5 inline-block h-2 w-3 rounded-[2px] align-[-1px]" style={{ boxShadow: `inset 0 0 0 1px ${selection}` }} />Outline = the selected cell's link</span>
          <span><strong style={{ color: ROLE_COLOR.other }}>Pink</strong> = compared</span>
        </div>
      </div>
      <div data-testid="candidate-ledger-scale" aria-hidden="true" className="relative mx-1 mb-0.5 mt-1 h-[9px] text-[6.5px] font-bold tabular-nums text-slate-400">
        {scaleTicks.map((tick) => <span key={tick} className="absolute top-0" style={{ left: `${((AXIS + tick * UNIT) / LW) * 100}%`, color: tick === 0 ? "#475569" : undefined, transform: `translateX(${tick === -1 ? "0" : tick === LEDGER.length ? "-100%" : "-50%"})` }}>{tick > 0 ? `+${tick}` : tick === 0 ? "0" : "−1"}</span>)}
      </div>
      <div className="flex min-h-0 flex-1 flex-col overflow-y-auto [scrollbar-width:thin]">
        {linkOutsideList && (
          <div data-testid="candidate-current-outside" data-focused={!focusExplicit || undefined} className="m-0.5 grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-1.5 gap-y-px rounded-md bg-[#2563b8]/[.12] px-1 py-1" style={{ boxShadow: !focusExplicit ? `inset 0 0 0 1px ${selection}` : undefined }}>
            <span className="text-[7px] font-extrabold uppercase tracking-[.06em] text-slate-500">Current link</span>
            {/* A link outside the cached list can still be confirmed; NIL is confirmed with Assign NIL. */}
            {!currentIsNil && currentEntity && <Button size="small" variant="outlined" disabled={disabled} className="!row-span-3 !min-w-0 !px-1 !py-0 !text-[7px]" aria-label={`Keep current link: ${currentName}`} onClick={() => onKeep(currentEntity)}>Keep</Button>}
            <span className="truncate text-[9px] font-bold" style={{ color: ROLE_COLOR.current }}>{currentIsNil ? "NIL · no entity" : currentName}</span>
            <span className="text-[7.5px] leading-tight text-slate-500">{currentIsNil ? "The linker returned no entity for this cell." : "Not among the cached candidates below."}</span>
          </div>
        )}
        {rows.map((row) => {
          const id = entityId(row);
          const role = roleOf(row);
          const color = ROLE_COLOR[role];
          const conflict = row.rowCheck.state === "conflict";
          let cursor = AXIS;
          const segments = LEDGER.map((channel) => { const width = Math.max(0, Math.min(1, value(row, channel.key))) * SEG; const x = cursor; cursor += width; return { ...channel, x, width }; });
          const net = cursor - (conflict ? CONFLICT : 0);
          const others = usedBy(row);
          return (
            <div key={id} ref={(node) => { if (node) rowRefs.current.set(id, node); else rowRefs.current.delete(id); }} role="listitem" data-testid={`candidate-evidence-row-${row.rank}`} data-role={role} data-focused={id === focusedKey || undefined} aria-current={id === focusedKey ? "true" : undefined}
              className={cx("grid flex-[1_0_auto] content-center items-start gap-x-1.5 gap-y-0.5 border-b border-slate-100 px-1 py-1.5", id === focusedKey ? (role === "other" ? "rounded-md bg-[#c93d78]/[.12]" : "rounded-md bg-[#2563b8]/[.12]") : role === "current" ? "bg-[#2563b8]/[.06]" : role === "other" ? "bg-[#c93d78]/[.06]" : "hover:bg-slate-50")}
              style={{ gridTemplateColumns: template, boxShadow: id === focusedKey ? `inset 0 0 0 1px ${selection}` : undefined }}>
              <Tooltip arrow placement="left" enterDelay={180} title={<CandidateTooltip row={row} storedLabel={storedLabel} />}>
                <button type="button" onClick={() => onFocus(id)} className="min-w-0 cursor-help text-left" aria-label={`Candidate details for ${entityLabel(row)}`}>
                  <span className="flex min-w-0 items-baseline gap-1">
                    <span className="shrink-0 text-[7.5px] font-black text-slate-400">#{row.rank}</span>
                    <span className="min-w-0 whitespace-normal text-[8.5px] font-extrabold leading-tight tracking-[-0.01em] [overflow-wrap:anywhere]" style={{ color: role === "rest" ? "#334155" : color }}>{entityLabel(row)}</span>
                  </span>
                  {/* The Wikidata description tells near-identical names apart; it wraps, never truncates. */}
                  {row.candidate.description && <span data-testid={`candidate-description-${row.rank}`} className="mt-px block whitespace-normal text-[7.5px] font-medium leading-tight text-slate-500 [overflow-wrap:anywhere]">{row.candidate.description}</span>}
                  {row.candidate.evidence?.not_in_search === true && <span data-testid={`candidate-not-in-search-${row.rank}`} className="mt-px block text-[7.5px] leading-tight text-slate-500"><em>linker's choice, not in search results</em></span>}
                  {reason(row) && <span className="mt-px block whitespace-normal text-[7.5px] font-semibold leading-tight [overflow-wrap:anywhere]" style={{ color: CHECK_INK[row.rowCheck.state] }}>{reason(row)}</span>}
                </button>
              </Tooltip>
              <svg data-testid={`candidate-ledger-${row.rank}`} data-against={conflict ? "conflict" : "none"} data-net={net.toFixed(1)} viewBox={`0 0 ${LW} 14`} preserveAspectRatio="none" className="col-span-2 row-start-2 block h-[13px] w-full" role="img"
                aria-label={`${entityLabel(row)}: ${LEDGER.map((channel) => `${channel.label} ${value(row, channel.key).toFixed(2)}`).join(", ")}${conflict ? "; contradicted by the row" : ""}`}>
                <title>{[conflict ? `Against: ${reason(row)}` : "No contradiction in the row", ...LEDGER.map((channel) => `${channel.label}: ${channel.key === "consensus" ? `${others} of ${consensus?.total ?? 0} cells` : channel.key === "score" && !scored ? `#${row.rank}` : value(row, channel.key).toFixed(2)}`)].join("\n")}</title>
                <rect x="0" y="2" width={LW} height="10" fill="#f4f6fa" />
                {scaleTicks.filter((tick) => tick > 0 && tick < LEDGER.length).map((tick) => <line key={tick} x1={AXIS + tick * UNIT} x2={AXIS + tick * UNIT} y1="2" y2="12" stroke="#e2e8f0" strokeWidth="1" vectorEffect="non-scaling-stroke" />)}
                {conflict && <rect data-testid={`ledger-against-${row.rank}`} x={AXIS - CONFLICT} y="2" width={CONFLICT} height="10" fill={AGAINST} opacity={role === "rest" ? 0.6 : 0.95} />}
                {segments.map((segment) => segment.width > 0.2 && <rect key={segment.key} data-testid={`ledger-${segment.key}-${row.rank}`} data-width={segment.width.toFixed(2)} x={segment.x} y="2" width={segment.width} height="10" fill={segment.color} opacity={role === "rest" ? 0.6 : 1} />)}
                <line x1={AXIS} x2={AXIS} y1="0" y2="14" stroke="#94a3b8" strokeWidth="1" vectorEffect="non-scaling-stroke" />
                <line x1={net} x2={net} y1="0" y2="14" stroke="#0b0b0b" strokeWidth="2" vectorEffect="non-scaling-stroke" />
              </svg>
              <Button size="small" variant={selectedCandidateId === id ? "contained" : "outlined"} disabled={disabled} className="!col-start-2 !row-start-1 !min-w-0 !px-1 !py-0 !text-[7px]"
                aria-label={row.isCurrent ? `Keep current candidate ${row.rank}: ${entityLabel(row)}` : `Choose candidate ${row.rank}: ${entityLabel(row)}`}
                onClick={() => (row.isCurrent ? onKeep(row.candidate) : onChoose(row))}>
                {row.isCurrent ? "Keep" : "Choose"}
              </Button>
            </div>
          );
        })}
      </div>
    </div>
  );
}
