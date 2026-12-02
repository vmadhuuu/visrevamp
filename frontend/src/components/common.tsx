import { ChevronRight, ScrollText, Info } from "lucide-react";
import type { ReactNode } from "react";
import { Tooltip, Box, Button, Divider, Drawer, Stack, Typography } from "@mui/material";
import { ui } from "../governance/ui";
import { cx, badgeCircle, emphasisText, bodyText, labelText, microLabel } from "../styles/boundaryUi";
import { CONVENTION_STATE, conventionShort } from "../governance/convention";
import type { Convention, BoundaryProvenance, RepairBoundary } from "../types";

// ── Disclosure.tsx ────────────────────────────────────────────────────────────────────────────
/** The summary row of a <details>: a chevron that turns when open, then the label. The enclosing
 *  <details> needs the `group` class. */
export function Summary({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <summary className={cx(ui.disclosure, ui.focus, className)}>
      <ChevronRight size={15} aria-hidden="true" className="shrink-0 text-slate-400 transition-transform group-open:rotate-90" />
      {children}
    </summary>
  );
}

// ── StepTag.tsx ───────────────────────────────────────────────────────────────────────────────
/** The review step a view serves (Discover, Inspect, Decide, Preview), next to its title. */
export function StepTag({ children }: { children: ReactNode }) {
  return <span data-testid="step-tag" className="ml-1.5 rounded-sm bg-slate-100 px-1 align-[1px] text-[8.5px] font-bold uppercase tracking-[.08em] text-slate-500">{children}</span>;
}

// ── ConventionCard.tsx ────────────────────────────────────────────────────────────────────────
const FIELDS: Array<[keyof Pick<Convention, "applies_when" | "granularity" | "authority" | "exceptions">, string]> = [
  ["applies_when", "Applies when"],
  ["granularity", "Granularity"],
  ["authority", "Authority"],
  ["exceptions", "Exceptions"],
];

/** A convention's state as a small badge; its meaning (what does and does not execute) is the tooltip. */
export function ConventionBadge({ convention }: { convention: Pick<Convention, "state" | "implemented_by"> }) {
  const state = CONVENTION_STATE[convention.state];
  const count = convention.implemented_by.length;
  return (
    <span data-testid="convention-state" data-state={convention.state} title={state.meaning}
      className={cx("inline-flex shrink-0 items-center rounded-full px-1.5 py-px text-[10.5px] font-semibold", state.tone)}>
      {convention.state === "referenced" ? `Referenced by ${count} ${count === 1 ? "decision" : "decisions"}` : state.label}
    </span>
  );
}

/**
 * One annotation convention: the reviewer's statement, where it applies, at which granularity, on
 * whose authority, with which exceptions, and its state. Read-only; View 3 passes its ledger actions
 * as `actions`. `compact` (Views 2 and 4) shows the statement on one line, its state and the rest on
 * hover. The card never claims that the text is compiled, checked or applied.
 */
export function ConventionCard({ convention, compact = false, actions, footer }: {
  convention: Convention;
  compact?: boolean;
  actions?: ReactNode;
  footer?: ReactNode;
}) {
  const details = FIELDS.filter(([key]) => convention[key].trim());
  const summary = details.map(([key, label]) => `${label}: ${convention[key]}`).join("\n");
  if (compact)
    return (
      <p data-testid={`convention-${convention.id}`} data-state={convention.state} title={`${convention.statement}${summary ? `\n${summary}` : ""}`}
        className={cx("m-0 flex min-w-0 items-center gap-1.5 text-[12px] text-slate-600", convention.state === "retracted" && "opacity-60")}>
        <ScrollText size={13} aria-hidden="true" className="shrink-0 text-[#4b6f91]" />
        <span className="min-w-0 truncate">“{conventionShort(convention, 90)}”</span>
        {/* No state badge here: in Views 2 and 4 "Authorized" read as an approved repair. The state is managed (and shown) in
            View 3; here it stays in data-state and the tooltip. */}
      </p>
    );
  return (
    <article data-testid={`convention-${convention.id}`} data-state={convention.state}
      className={cx("rounded-lg border border-[#d9e5ef] bg-white px-2.5 py-2", convention.state === "retracted" && "opacity-60")}>
      <div className="flex items-start gap-2">
        <ScrollText size={14} aria-hidden="true" className="mt-0.5 shrink-0 text-[#4b6f91]" />
        <p data-testid="convention-statement" className="m-0 min-w-0 flex-1 text-[13px] leading-snug text-slate-800">“{convention.statement}”</p>
        <ConventionBadge convention={convention} />
      </div>
      {details.length > 0 && (
        <dl className="m-0 mt-1 grid grid-cols-[auto_minmax(0,1fr)] gap-x-2 pl-[22px] text-[12px] leading-snug">
          {details.map(([key, label]) => (
            <div key={key} className="contents">
              <dt className="text-slate-500">{label}</dt>
              <dd className="m-0 text-slate-700">{convention[key]}</dd>
            </div>
          ))}
        </dl>
      )}
      <div className={cx("mt-1 flex flex-wrap items-center gap-x-2 pl-[22px]", ui.meta, "text-[11.5px]")}>
        <span>{convention.id} · v{convention.version} · by {convention.actor}</span>
        {footer}
        {actions && <span className="ml-auto flex items-center gap-1.5">{actions}</span>}
      </div>
    </article>
  );
}

// ── BoundaryViewHeader.tsx ────────────────────────────────────────────────────────────────────
type Props = {
  compact?: boolean;
  index: number;
  title: string;
  hint?: string;
  right?: ReactNode;
};

/**
 * The one identity row every boundary-editor view opens with: a small numbered badge (the same
 * device reused at the Review Queue row level) instead of a text "View N ·" prefix, the view's
 * name at a calm weight, and — instead of a hand-rolled "i" circle — a real info icon when the
 * view needs one. Callers add whatever secondary row (captions, filters, chips) a specific view
 * needs beneath this; this component owns only the consistent top line.
 */
export function BoundaryViewHeader({ index, title, hint, right, compact }: Props) {
  return (
    <header className={cx("flex min-h-0 items-center justify-between gap-2 border-b border-slate-200/80 px-3",compact?"py-1":"py-2.5")}>
      <div className="flex min-w-0 items-center gap-2">
        <span className={badgeCircle}>{index}</span>
        <span className={cx(emphasisText, "truncate")}>{title}</span>
        {hint && (
          <Tooltip title={hint}>
            <Info size={15} className="!shrink-0 !text-slate-400" />
          </Tooltip>
        )}
      </div>
      {right && <div className="flex shrink-0 items-center gap-1.5">{right}</div>}
    </header>
  );
}

// ── BoundaryHistoryDrawer.tsx ─────────────────────────────────────────────────────────────────
type BoundaryHistoryDrawerProps = {
  open: boolean;
  onClose: () => void;
  versions: RepairBoundary[];
  provenance: BoundaryProvenance[];
  historicalVersion: number | null;
  onSelectVersion: (version: number) => void;
};

export function BoundaryHistoryDrawer({ open, onClose, versions, provenance, historicalVersion, onSelectVersion }: BoundaryHistoryDrawerProps) {
  return (
    <Drawer anchor="right" open={open} onClose={onClose}>
      <Box className="w-[380px] bg-[#f4f5f7] p-3">
        <Stack direction="row" justifyContent="space-between" alignItems="center">
          <Typography className={cx(emphasisText, "!text-[15px]")}>Boundary history</Typography>
          <Button onClick={onClose}>Close</Button>
        </Stack>
        <p className={cx(labelText, "m-0")}>Immutable saved versions and provenance</p>
        <Divider className="!my-2.5" />
        <p className={cx(microLabel, "m-0 mb-1.5")}>Versions</p>
        <Stack spacing={0.75}>
          {versions.slice().reverse().map((item) => (
            <Button key={item.boundary_version} variant={historicalVersion === item.boundary_version ? "contained" : "outlined"} color="inherit" onClick={() => onSelectVersion(item.boundary_version)}>
              Version {item.boundary_version} · {item.status}
            </Button>
          ))}
        </Stack>
        <Divider className="!my-3" />
        <p className={cx(microLabel, "m-0 mb-1.5")}>Provenance</p>
        <Stack spacing={0.75}>
          {provenance.slice().reverse().map((event) => (
            <div key={event.id} className="rounded-xl border border-slate-200 bg-white p-2">
              <b className={cx(bodyText, "block font-semibold capitalize text-slate-900")}>{event.event_type.replaceAll("_", " ")} · v{event.boundary_version}</b>
              <p className={cx(labelText, "m-0")}>{event.actor} · {new Date(event.timestamp).toLocaleString()}</p>
              {event.reason && <p className={cx(labelText, "m-0")}>{event.reason}</p>}
            </div>
          ))}
        </Stack>
      </Box>
    </Drawer>
  );
}


/** Why a compiled convention proposes no repair: the backend's grouped reasons (exact occurrence ids), and the next step. */
export function WhyNoRepairs({ reasons, inScope, onHighlight, next, testId = "why-no-repairs" }: {
  reasons: Array<{ reason: string; count: number; ids: string[] }>;
  inScope: number;
  onHighlight?: (label: string, ids: string[]) => void;
  next?: ReactNode;
  testId?: string;
}) {
  if (!reasons.length) return null;
  return (
    <div data-testid={testId} className="grid gap-0.5 text-[12px] text-slate-700">
      <p className="m-0"><b>No repair is proposed</b> for the {inScope} occurrence{inScope === 1 ? "" : "s"} in scope, because:</p>
      <ul className="m-0 list-none p-0">
        {reasons.map((item) => <li key={item.reason} data-testid="why-no-repairs-reason" data-count={item.count} className="flex items-baseline gap-1.5">
          <b className="tabular-nums">{item.count}</b>
          {onHighlight ? <button type="button" className="text-left text-[#155d8d] hover:underline" title="Highlight these occurrences" onClick={() => onHighlight(item.reason, item.ids)}>{item.reason}</button> : <span>{item.reason}</span>}
        </li>)}
      </ul>
      {next && <p className="m-0 text-[11.5px] text-slate-500">{next}</p>}
    </div>
  );
}
