import { Search } from "lucide-react";
import { Button, IconButton, Tooltip } from "@mui/material";
import type { CandidateEvidenceRow } from "../logic/candidateEvidence";
import { cx } from "../../../styles/boundaryUi";
import type { RuntimeCandidate, RuntimeEntity } from "../../../types";
import { entityId, entityLabel, type MentionConsensus, type ColumnPeers } from "./atlasShared";
import { CandidateTooltip } from "./CandidateTooltip";
import { CandidateEvidenceField } from "./CandidateEvidenceField";
import { ProfileGlyph } from "./ProfileGlyph";
import { CandidateEvidenceTable } from "./CandidateEvidenceTable";

export function CandidateEvidenceAtlas({
  compact = false,
  rows,
  storedLabel,
  focusedId,
  focusExplicit = false,
  columnPeers = null,
  selectedCandidateId,
  currentEntity,
  disabled,
  onFocus,
  onChoose,
  onKeep,
  onNil,
  onSearch,
  consensus = null,
}: {
  compact?: boolean;
  rows: CandidateEvidenceRow[];
  storedLabel: string;
  focusedId: string;
  /** True once the reviewer clicked a candidate on this cell; only then is one compared in pink. */
  focusExplicit?: boolean;
  /** Links of the other cells of this mention in the same table column. */
  columnPeers?: ColumnPeers | null;
  selectedCandidateId: string;
  currentEntity: RuntimeEntity | null;
  disabled: boolean;
  onFocus: (id: string) => void;
  onChoose: (row: CandidateEvidenceRow) => void;
  onKeep: (entity: RuntimeEntity | RuntimeCandidate) => void;
  onNil: () => void;
  onSearch: () => void;
  /** How many cells of this mention already link to each candidate (the ledger's consensus). */
  consensus?: MentionConsensus | null;
}) {
  const focused =
    rows.find((row) => entityId(row) === focusedId) ?? rows[0] ?? null;
  const visibleRankIds = new Set(
    (compact ? rows : rows.slice(0, 10)).map((row) => entityId(row)),
  );
  if (!rows.length) {
    return (
      <div
        data-testid="candidate-evidence-comparator"
        className="grid h-full min-h-0 place-items-center rounded-xl border border-slate-200/80 bg-[linear-gradient(#fff,#fbfcfd)] p-4"
      >
        <div className="max-w-[360px] text-center">
          <p className="m-0 text-[13px] font-extrabold text-slate-700">
            No cached candidates for this mention
          </p>
          <p className="m-0 mt-1.5 text-[11px] leading-snug text-slate-500">
            Candidate retrieval returned nothing to compare here — this
            isn&rsquo;t a display error, there&rsquo;s simply no stored evidence
            to plot. Search for the right entity, assign NIL if none exists, or
            defer for more evidence.
          </p>
          {currentEntity && (
            <p className="m-0 mt-2.5 rounded-md border border-emerald-200 bg-emerald-50/60 px-2 py-1.5 text-[10.5px] text-slate-600">
              Currently linked to{" "}
              <span className="font-bold text-slate-800">
                {currentEntity.label ||
                  currentEntity.uri ||
                  currentEntity.entity_id}
              </span>
              {"description" in currentEntity && currentEntity.description
                ? ` — ${currentEntity.description}`
                : ""}
            </p>
          )}
          <div className="mt-3 grid grid-cols-3 gap-1.5">
            <Button
              size="small"
              variant={currentEntity ? "outlined" : "text"}
              color="inherit"
              disabled={disabled || !currentEntity}
              onClick={() => currentEntity && onKeep(currentEntity)}
              className="!text-[8px]"
            >
              Keep current
            </Button>
            <Button
              size="small"
              variant="outlined"
              color="warning"
              disabled={disabled}
              onClick={onNil}
              className="!text-[8px]"
            >
              No matching entity (NIL)
            </Button>
            <Button
              size="small"
              variant="contained"
              disabled={disabled}
              onClick={onSearch}
              className="!text-[8px]"
            >
              Search
            </Button>
          </div>
        </div>
      </div>
    );
  }
  // Compact View 4: one ranked evidence table (names once, evidence beside them), then the actions.
  if (compact && focused) {
    return (
      <div data-testid="candidate-evidence-comparator" className="grid h-full min-h-0 min-w-0 grid-rows-[auto_minmax(0,1fr)_auto] overflow-hidden bg-white">
        <div className="flex h-7 items-center justify-end px-1">
          <Tooltip title="Search for another entity" arrow>
            <span>
              <IconButton size="small" disabled={disabled} onClick={onSearch} aria-label="Search for another entity" className="!h-6 !w-6 !text-slate-500">
                <Search size={14} />
              </IconButton>
            </span>
          </Tooltip>
        </div>
        <CandidateEvidenceTable rows={rows} focused={focused} focusExplicit={focusExplicit} currentEntity={currentEntity} columnPeers={columnPeers} selectedCandidateId={selectedCandidateId} storedLabel={storedLabel} disabled={disabled} consensus={consensus} onFocus={onFocus} onChoose={onChoose} onKeep={onKeep} />
        <div className="border-t border-slate-200/70 bg-white p-1.5">
          <Button fullWidth size="small" variant="outlined" color="warning" disabled={disabled} onClick={onNil} className="!text-[8px]">No matching entity (NIL)</Button>
        </div>
      </div>
    );
  }
  return (
    <div
      data-testid="candidate-evidence-comparator"
      className={cx(
        "grid h-full min-h-0 overflow-hidden bg-white",
        compact
          ? "grid-cols-1 grid-rows-[auto_minmax(150px,1fr)_auto]"
          : "grid-cols-2 grid-rows-[minmax(0,1fr)_100px_auto]",
      )}
    >
      {!compact && (
        <CandidateEvidenceField
          rows={rows}
          focusedId={focused ? entityId(focused) : ""}
          storedLabel={storedLabel}
          onFocus={onFocus}
        />
      )}
      <div className="contents">
        <section className="grid min-h-0 grid-rows-[auto_minmax(0,1fr)]">
          <div className="flex h-7 items-center justify-end px-1">
            <div className="flex items-center">
              <Tooltip title="Search for another entity" arrow>
                <span>
                  <IconButton
                    size="small"
                    disabled={disabled}
                    onClick={onSearch}
                    aria-label="Search for another entity"
                    className="!h-6 !w-6 !text-slate-500"
                  >
                    <Search size={14} />
                  </IconButton>
                </span>
              </Tooltip>
            </div>
          </div>
          <div
            className={cx(
              "min-h-0 overflow-y-auto [scrollbar-width:thin]",
              compact && "max-h-[340px]",
            )}
            role="list"
            aria-label="Candidate decisions"
          >
            {(compact ? rows : rows.slice(0, 10)).map((row) => {
              const id = entityId(row);
              const focusedRow = focused && id === entityId(focused);
              const selected = selectedCandidateId === id;
              return (
                <div
                  key={id}
                  role="listitem"
                  className={cx(
                    "mb-0.5 grid grid-cols-[minmax(0,1fr)_52px] items-center gap-1 rounded-md border px-1 py-0.5",
                    focusedRow
                      ? "border-[#176ca6]/35 bg-[#edf6fc]"
                      : row.isCurrent
                        ? "border-emerald-200 bg-emerald-50/45"
                        : "border-transparent hover:bg-slate-50",
                  )}
                >
                  <Tooltip
                    arrow
                    placement="left"
                    enterDelay={180}
                    title={
                      <CandidateTooltip row={row} storedLabel={storedLabel} />
                    }
                  >
                    <button
                      type="button"
                      onClick={() => onFocus(id)}
                      className="min-w-0 cursor-help text-left"
                      aria-label={`Candidate details for ${entityLabel(row)}`}
                    >
                      <span className="flex min-w-0 items-center gap-1">
                        <span className="text-[7.5px] font-black text-slate-400">
                          #{row.rank}
                        </span>
                        <span className="truncate text-[8.5px] font-extrabold text-slate-700">
                          {entityLabel(row)}
                        </span>
                      </span>
                      {row.isCurrent && (
                        <span className="block truncate text-[7px] text-slate-400">
                          current
                        </span>
                      )}
                    </button>
                  </Tooltip>
                  <Button
                    size="small"
                    variant={selected ? "contained" : "outlined"}
                    disabled={disabled}
                    className="!min-w-0 !px-1 !text-[7px]"
                    aria-label={
                      row.isCurrent
                        ? `Keep current candidate ${row.rank}: ${entityLabel(row)}`
                        : `Choose candidate ${row.rank}: ${entityLabel(row)}`
                    }
                    onClick={() =>
                      row.isCurrent ? onKeep(row.candidate) : onChoose(row)
                    }
                  >
                    {row.isCurrent ? "Keep" : "Choose"}
                  </Button>
                </div>
              );
            })}
          </div>
        </section>

        <section
          className={cx(
            compact ? "col-span-1" : "col-span-2",
            "grid min-h-0 grid-rows-[auto_minmax(0,1fr)] border-t border-slate-200 bg-slate-50/35 px-1.5",
          )}
        >
          <div className="flex items-center justify-between gap-1 pt-1">
            <p className="m-0 text-[8px] font-extrabold uppercase tracking-[.1em] text-slate-400">
              {compact ? "Compare evidence" : "Focused profile"}
            </p>
            {/* The map plots every candidate now, but the decisions list below still caps at
                10 rows — this is the fallback action for a candidate you spot on the map past
                that cutoff, since it otherwise has no Choose/Keep button to act on it. */}
            {focused && !visibleRankIds.has(entityId(focused)) && (
              <Button
                size="small"
                variant="text"
                disabled={disabled}
                className="!min-w-0 !p-0 !text-[7px]"
                onClick={() =>
                  focused.isCurrent
                    ? onKeep(focused.candidate)
                    : onChoose(focused)
                }
              >
                {focused.isCurrent ? "Keep" : "Choose"} #{focused.rank}
              </Button>
            )}
          </div>
          {focused && <ProfileGlyph row={focused} />}
        </section>

        <div
          className={cx(
            compact ? "col-span-1" : "col-span-2",
            "border-t border-slate-200/70 bg-white p-1.5",
          )}
        >
          <Button
            fullWidth
            size="small"
            variant="outlined"
            color="warning"
            disabled={disabled}
            onClick={onNil}
            className="!text-[8px]"
          >
            No matching entity (NIL)
          </Button>
        </div>
      </div>
    </div>
  );
}

export type { ColumnPeers, MentionConsensus } from "./atlasShared";
