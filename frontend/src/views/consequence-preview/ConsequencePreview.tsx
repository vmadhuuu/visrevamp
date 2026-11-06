import { type ComponentProps, type ReactNode, useEffect, useRef, useState, useMemo } from "react";
import { X, Compass } from "lucide-react";
import { Tooltip } from "@mui/material";
import { cx, panelSurface, viewCard, scrollThin } from "../../styles/boundaryUi";
import { useGovernance } from "../../governance/context";
import { activeArtifacts, savedArtifact, type Artifact } from "../../governance/activeArtifact";
import { labelText } from "../../governance/decisionForm";
import { groupingByKey, groupOf } from "../../governance/model";
import { OUTCOME, OUTCOME_ORDER } from "../../governance/outcomeStatus";
import type { OutcomeStatus, RepairPlan, AnnotationCase, BoundaryCorrection, ConsequenceProjection } from "../../types";
import { impactSegments, type ImpactOutcome as Outcome, percent, type ImpactOutcome } from "./previewModel";

// ── ConsequencePreviewPanel.tsx ───────────────────────────────────────────────────────────────
/**
 * Consequence Preview Panel: the Repair Impact bar (what the current scope would change, nothing
 * executed) and its before → after drawer of source cells. Projections come from the backend via
 * useConsequencePreview; this component only presents them.
 */
export function ConsequencePreviewPanel({
  taught,
  saveDisabled,
  saving,
  onSave,
  expanded,
  onToggle,
  onClose,
  drawerMounted,
  impact,
  diff,
  switcher = null,
}: {
  /** In a governed region: the switch between this (machine boundary) and the governance plan. */
  switcher?: ReactNode;
  /** The projection is the reviewer's own scope (true) or the machine proposal's (false). */
  taught: boolean;
  saveDisabled: boolean;
  saving: boolean;
  onSave: () => void;
  expanded: boolean;
  onToggle: () => void;
  onClose: () => void;
  drawerMounted: boolean;
  impact: ComponentProps<typeof RepairImpactBar>;
  diff: ComponentProps<typeof ConsequenceDiffView>;
}) {
  return (
    <>
      <section data-testid="consequence-diff-panel" aria-label="Repair impact" className={cx(panelSurface, viewCard, "relative z-20 grid min-h-0 grid-cols-[minmax(0,1fr)] grid-rows-[auto_minmax(0,1fr)] gap-1 px-3 py-1.5")}>
        <header className="flex min-w-0 items-center justify-between gap-3">
          <div className="flex min-w-0 items-baseline gap-2">{switcher}<h2 className="m-0 shrink-0 text-[13px] font-semibold text-slate-900">Repair Impact</h2><span className="truncate text-[10px] text-slate-500">{taught ? "Your reviewed scope · nothing executed" : "If the machine proposal were approved · none authorized"}</span></div>
          <div className="flex shrink-0 items-center gap-2">
            <button type="button" aria-label="Save boundary version" disabled={saveDisabled} onClick={onSave} className="rounded border border-slate-300 px-2 py-0.5 text-[10px] font-semibold text-slate-700 disabled:opacity-40">{saving ? "Saving…" : "Save boundary"}</button>
            <button type="button" aria-expanded={expanded} aria-controls="consequence-drawer" onClick={onToggle} className="rounded border border-[#a6cce4] bg-[#edf6fc] px-2 py-0.5 text-[10px] font-semibold text-[#176ca6]">{expanded ? "Collapse" : "Inspect consequences"}</button>
          </div>
        </header>
        <RepairImpactBar {...impact} />
      </section>

      {/* The before/after drawer overlays the lower part of View 4 instead of taking a grid row,
          so opening it never resizes the radial field: its geometry, zoom, pan and selection are
          untouched. Opening and closing only toggle presentation; no inference is requested. */}
      <section id="consequence-drawer" data-testid="consequence-drawer" data-open={expanded} aria-label="Source-level consequences" aria-hidden={!expanded}
        {...(!expanded ? { inert: "" } : {})}
        onKeyDown={event => { if (event.key === "Escape") onClose(); }}
        className={cx(panelSurface, "!rounded-md absolute inset-x-0 bottom-[92px] z-10 grid h-[min(50%,380px)] grid-rows-[auto_minmax(0,1fr)] !shadow-[0_-10px_28px_-12px_rgba(15,23,42,.28)] transition-[transform,opacity,visibility] duration-[240ms] ease-out motion-reduce:transition-none",
          expanded ? "visible translate-y-0 opacity-100" : "pointer-events-none invisible translate-y-3 opacity-0")}>
        <header className="flex items-center justify-between gap-2 border-b border-slate-200 px-3 py-1">
          <h3 className="m-0 text-[11px] font-semibold text-slate-800">Before → after · source cells</h3>
          <button type="button" aria-label="Close consequences" onClick={onClose} className="grid h-5 w-5 place-items-center rounded text-slate-500 hover:bg-slate-100"><X size={14} /></button>
        </header>
        {drawerMounted && <ConsequenceDiffView {...diff} />}
      </section>
    </>
  );
}

// ── ConsequenceDock.tsx ───────────────────────────────────────────────────────────────────────
type Dock = "plan" | "machine";

/**
 * Consequences of a governed region, one kind at a time so their counts and meanings never mix:
 * - Governance plan: the artifact View 4 shows (a refinement preview, a draft, the compiled proposal or
 *   the saved decisions; governance/activeArtifact.ts), with its version and authorization;
 * - Machine boundary: what the entity correction's propagation would change (Repair Impact).
 * It follows the reviewer's latest action: drafting a governed decision shows the plan; setting an
 * entity correction (Keep / Replace / NIL) shows the machine boundary. Either can be chosen.
 */
export function ConsequenceDock({ renderMachine, correctionKey }: {
  /** The machine-boundary Repair Impact panel, given the switch to place in its header. */
  renderMachine: (switcher: ReactNode) => ReactNode;
  /** Identity of the reviewer's entity correction (null while none, or the untouched opening preview). */
  correctionKey: string | null;
}) {
  const governance = useGovernance();
  const [dock, setDock] = useState<Dock>("plan");
  const draftKey = governance?.draft ? JSON.stringify(governance.draft) : null;
  // A new compiled proposal or refinement preview is shown here too, as in View 4.
  const artifactKey = governance ? `${governance.compiled?.id ?? ""}|${governance.refinement?.challenge.id ?? ""}|${governance.refinement?.preview.complete ?? ""}` : "";
  const seenCorrection = useRef(correctionKey);
  useEffect(() => { if (draftKey) setDock("plan"); }, [draftKey]);
  useEffect(() => { if (artifactKey.replaceAll("|", "")) setDock("plan"); }, [artifactKey]);
  useEffect(() => {
    if (correctionKey && correctionKey !== seenCorrection.current) setDock("machine");
    seenCorrection.current = correctionKey;
  }, [correctionKey]);
  // Normal workflow: "Repair impact" of the artifact View 4 shows. The HarmonyGNN machine boundary is
  // kept for reproducibility behind an Advanced control (same test ids as the former tabs).
  const switcher = dock === "machine"
    ? <span className="inline-flex shrink-0 items-center gap-1.5">
      <button type="button" role="tab" aria-selected={false} data-testid="consequence-dock-plan" onClick={() => setDock("plan")}
        className="rounded border border-slate-300 bg-white px-1.5 py-0.5 text-[11px] font-semibold text-slate-700 hover:bg-slate-50">← Repair impact</button>
      <span className="text-[11px] font-semibold text-slate-500">Legacy machine boundary</span>
    </span>
    : null;
  return (
    <div data-testid="consequence-dock" data-dock={dock} className={cx("grid min-h-0", dock === "machine" && "h-[86px]")}>
      {dock === "plan" ? <PlanConsequencePanel switcher={switcher} /> : renderMachine(switcher)}
    </div>
  );
}

// ── PlanConsequencePanel.tsx ──────────────────────────────────────────────────────────────────
/** One plan's five outcome counts in a line (the baseline and the saved plan beside the active artifact). */
function CountLine({ artifact, prefix, testId }: { artifact: Artifact; prefix: string; testId: string }) {
  const plan: RepairPlan | undefined = artifact.plan;
  return <p data-testid={testId} data-kind={artifact.kind} className="m-0 truncate text-[9.5px] text-slate-500" title={`${artifact.version} · ${artifact.authorization}`}>
    <b className="text-slate-600">{prefix} {artifact.label}</b> ({artifact.authorization}):{" "}
    {plan ? OUTCOME_ORDER.map((status) => `${OUTCOME[status].label.toLowerCase()} ${plan.counts[status]}`).join(" · ") : "loading…"}
  </p>;
}

const STATE: Record<Artifact["kind"], string> = { draft: "preview", saved: "saved", compiled: "compiled", refinement: "refinement" };

/**
 * The planner's consequences for a governed region: exact counts of changed, retained, blocked,
 * conflicting and unresolved mentions, each with its reason, the decisions involved and the context
 * groups it falls in. It shows the SAME artifact as View 4 (governance/activeArtifact.ts): a
 * refinement preview (with the compiled baseline it is compared with), a View 3 draft preview (with
 * the saved plan), the compiled proposal, or the saved plan; each with its version and
 * authorization, and the saved plan kept on its own line whenever it is not the one shown. It never
 * saves: decisions are saved, undone and retracted in View 3's ledger, as versions.
 */
export function PlanConsequencePanel({ switcher = null }: { switcher?: ReactNode }) {
  const governance = useGovernance();
  const [open, setOpen] = useState<OutcomeStatus | null>(null);
  const artifacts = governance ? activeArtifacts(governance) : null;
  if (!governance?.caseData || !artifacts?.primary.plan) return <section data-testid="plan-impact" className={cx(panelSurface, viewCard, "px-2.5 py-1.5 text-[10px]")}>{switcher}<span className="ml-2 text-slate-500">Loading the plan…</span></section>;
  const { caseData, previewPending, selectOccurrence } = governance;
  const { primary, baseline } = artifacts;
  const plan = primary.plan!;
  const saved = savedArtifact(governance);
  // Exploration: no decision and no compiled repair; counts would only say "nothing changes".
  const exploring = primary.kind === "saved" && !governance.decisions.some((decision) => decision.status === "active");
  if (exploring) return <section data-testid="plan-impact" data-state="exploring" className={cx(panelSurface, viewCard, "flex min-h-0 items-center gap-2 px-3 py-2")}>
    <Compass size={16} aria-hidden="true" className="shrink-0 text-slate-500" />
    {switcher}
    <p data-testid="plan-impact-exploring" className="m-0 text-[12.5px] text-slate-600">Exploring current annotations. Preview a decision or compile an approved convention to see proposed effects.</p>
  </section>;
  const grouping = groupingByKey(caseData, governance.groupingKey);
  const occurrence = new Map(caseData.occurrences.map((item) => [item.id, item]));
  const total = plan.outcomes.length || 1;
  const byStatus = (status: OutcomeStatus) => plan.outcomes.filter((outcome) => outcome.status === status);
  const contextsOf = (status: OutcomeStatus) => {
    const counts = new Map<string, number>();
    for (const outcome of byStatus(status)) {
      const item = occurrence.get(outcome.occurrence_id);
      if (item) { const label = groupOf(grouping, item).label; counts.set(label, (counts.get(label) ?? 0) + 1); }
    }
    return [...counts.entries()].sort((a, b) => b[1] - a[1]);
  };
  return (
    <section data-testid="plan-impact" data-state={STATE[primary.kind]} aria-busy={previewPending || undefined} className={cx(panelSurface, viewCard, "px-2.5 py-1.5 text-[10px]")}>
      {/* One line, and two reserved summary lines below: the dock's height never depends on the
          artifact shown, so View 4's field keeps its exact scale across saved, compiled, draft and A/B states. */}
      <div className="flex min-w-0 flex-nowrap items-center gap-x-2 whitespace-nowrap">
        {switcher}
        <h2 className="m-0 shrink-0 text-[13px] font-semibold">Repair impact</h2>
        <span data-testid="plan-impact-state" title={`${primary.label} · ${primary.authorization}`} className={cx("min-w-0 shrink truncate rounded px-1.5 text-[9.5px] font-semibold", primary.authorized ? "bg-slate-100 text-slate-700" : "bg-amber-50 text-[#7c3d06]")}>
          {baseline ? "B · " : ""}{primary.label} · {primary.authorization}{previewPending && primary.kind === "draft" ? " · updating…" : ""}
        </span>
        <span data-testid="plan-impact-version" className="min-w-0 truncate text-[9px] text-slate-400" title={primary.version}>{primary.version} · annotations are unchanged</span>
        <button type="button" data-testid="apply-repairs" disabled aria-disabled="true" className="ml-auto shrink-0 rounded border border-dashed border-slate-300 px-2 py-0.5 text-[10px] font-semibold text-slate-400"
          title="Applying saved decisions to the annotations is not implemented in this prototype. Saving a decision never changes an annotation.">Apply repairs · not available</button>
      </div>
      {/* Fixed height whatever it holds (the bar and counts, or the exploration note): View 4 keeps its scale. */}
      <div className="h-[38px] overflow-hidden">
      {exploring && <p data-testid="plan-impact-exploring" className="m-0 mt-1 text-[12px] text-slate-600">
        No repair proposed yet: View 4 shows the current annotations. Preview a decision in View 3 (B), or compile an approved convention interpretation (View 3 A), to see its impact here.
      </p>}
      <div hidden={exploring} className="mt-1 flex h-3 overflow-hidden rounded" role="img" aria-label="Outcome distribution">
        {OUTCOME_ORDER.map((status) => plan.counts[status] > 0 && <span key={status} style={{ width: `${(plan.counts[status] / total) * 100}%`, background: OUTCOME[status].color }} className="border-r border-white last:border-r-0" />)}
      </div>
      <div hidden={exploring} className="mt-1 flex flex-nowrap gap-1 overflow-hidden" role="group" aria-label="Outcomes">
        {OUTCOME_ORDER.map((status) => (
          <button key={status} type="button" data-testid={`plan-impact-count-${status}`} data-count={plan.counts[status]} aria-expanded={open === status} disabled={plan.counts[status] === 0}
            className={cx("inline-flex items-center gap-1 rounded border px-1 font-semibold disabled:opacity-40", open === status ? "border-slate-700" : "border-slate-200")}
            onClick={() => setOpen(open === status ? null : status)} title={OUTCOME[status].help}>
            <span className="h-1.5 w-1.5 rounded-full" style={{ background: OUTCOME[status].color }} aria-hidden="true" />{OUTCOME[status].label} {plan.counts[status]}
          </button>
        ))}
      </div>
      </div>
      <div className="mt-0.5 grid h-[26px] content-start">
        {baseline && <CountLine artifact={baseline} prefix="A ·" testId="plan-impact-baseline" />}
        {baseline?.kind !== "saved" && primary.kind !== "saved" && <CountLine artifact={saved} prefix="Not shown above:" testId="plan-impact-saved" />}
      </div>
      {open && <div data-testid={`plan-impact-list-${open}`} className={cx("mt-1 max-h-[180px] overflow-auto border-t border-slate-200 pt-1", scrollThin)}>
        <p data-testid={`plan-impact-contexts-${open}`} className="m-0 text-[9.5px] text-slate-500">In: {contextsOf(open).map(([label, count]) => `${label} ×${count}`).join(" · ")}</p>
        <ul className="m-0 list-none space-y-0.5 p-0">
          {byStatus(open).map((outcome) => {
            const item = occurrence.get(outcome.occurrence_id);
            return <li key={outcome.occurrence_id} data-testid={`plan-impact-row-${outcome.occurrence_id}`}>
              <button type="button" className="text-left font-semibold text-[#155d8d]" onClick={() => selectOccurrence(outcome.occurrence_id)}>{outcome.occurrence_id}</button>
              {item && <span className="text-slate-400"> · {groupOf(grouping, item).label}</span>}
              {" "}{labelText(outcome.current)}{outcome.status === "changed" && outcome.proposed ? ` → ${labelText(outcome.proposed)}` : ""}
              <span className="block text-slate-500">{outcome.reason}
                {outcome.decided_by.length > 0 && ` · by ${outcome.decided_by.join(", ")}`}
                {outcome.blocked.length > 0 && ` · blocked: ${outcome.blocked.map((block) => `${block.decision_id} (${block.by.replaceAll("_", " ")})`).join(", ")}`}
                {outcome.conflicting.length > 0 && ` · ${outcome.conflicting.map((item) => `${item.decision_id} wants ${labelText(item.proposed)}`).join(" vs ")}`}
              </span>
            </li>;
          })}
        </ul>
      </div>}
    </section>
  );
}

// ── ConsequenceDiffView.tsx ───────────────────────────────────────────────────────────────────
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

// ── RepairImpactBar.tsx ───────────────────────────────────────────────────────────────────────
type RepairImpactBarProps = {
  projection: ConsequenceProjection | null;
  hypothetical: boolean;
  pending: boolean;
  hasCorrection: boolean;
  active: ImpactOutcome | null;
  expanded: boolean;
  onSegment: (outcome: ImpactOutcome) => void;
  /** Identifies the correction; deltas are only shown between projections of the same one. */
  resetKey?: string;
};

type Counts = Record<ImpactOutcome, number>;

/**
 * Remembers the previous settled projection of the same correction and returns how each outcome
 * moved, so every teaching or boundary change shows its effect on the repair population.
 */
function useOutcomeDelta(projection: ConsequenceProjection | null, hypothetical: boolean, pending: boolean, resetKey: string) {
  const previous = useRef<{ key: string; counts: Counts } | null>(null);
  const [delta, setDelta] = useState<Partial<Counts> | null>(null);
  useEffect(() => {
    if (!projection || pending) return;
    const counts = Object.fromEntries(impactSegments(projection, hypothetical).segments.map((segment) => [segment.key, segment.ids.length])) as Counts;
    const before = previous.current;
    if (before && before.key === resetKey) {
      const moved = Object.fromEntries(Object.entries(counts).map(([key, value]) => [key, value - before.counts[key as ImpactOutcome]]).filter(([, value]) => value !== 0)) as Partial<Counts>;
      if (Object.keys(moved).length) setDelta(moved);
    } else setDelta(null);
    previous.current = { key: resetKey, counts };
  }, [projection, hypothetical, pending, resetKey]);
  return delta;
}

/**
 * One full-width stacked bar of the projected repair population: every cell of the mention
 * population falls in exactly one outcome. Segment length is the share of the population; counts
 * and percentages are direct labels (inside a segment when it is wide enough, always in the key).
 * Clicking a segment or key entry opens the source-backed before/after rows for those cells.
 */
export function RepairImpactBar({ projection, hypothetical, pending, hasCorrection, active, expanded, onSegment, resetKey = "" }: RepairImpactBarProps) {
  const delta = useOutcomeDelta(projection, hypothetical, pending, resetKey);
  if (!projection) {
    const message = !hasCorrection
      ? "Choose an intended entity to project its repair population."
      : pending
        ? "Projecting the repair population…"
        : "No cells proposed or decided yet. Teach or decide cells to project consequences.";
    return (
      <div data-testid="impact-bar-empty" role="status" className="grid gap-1">
        <div className={`h-[18px] rounded-[3px] bg-slate-100 ${pending ? "animate-pulse motion-reduce:animate-none" : ""}`} />
        <p className="m-0 truncate text-[10px] text-slate-500">{message}</p>
      </div>
    );
  }
  const { segments, total, overlaps } = impactSegments(projection, hypothetical);
  const present = segments.filter((segment) => segment.ids.length);
  const describe = segments.map((segment) => `${segment.label} ${segment.ids.length} (${percent(segment.ids.length, total)})`).join("; ");
  return (
    <div data-testid="impact-bar" data-total={total} className={`grid gap-1 transition-opacity ${pending ? "opacity-60" : ""}`}>
      <div role="group" aria-label={`Repair population of ${total} cells: ${describe}`} className="flex h-[18px] w-full gap-[2px]">
        {present.map((segment) => {
          const share = segment.ids.length / Math.max(1, total);
          const selected = expanded && active === segment.key;
          return (
            <Tooltip key={segment.key} arrow placement="top" disableInteractive title={<span className="text-[11px]"><b>{segment.label}</b>: {segment.ids.length} of {total} cells ({percent(segment.ids.length, total)})<br />Click to inspect source rows before/after</span>}>
              <button type="button" data-testid={`impact-segment-${segment.key}`} data-count={segment.ids.length} aria-pressed={selected}
                aria-label={`${segment.label}: ${segment.ids.length} of ${total} cells, ${percent(segment.ids.length, total)}. Inspect these cells.`}
                onClick={() => onSegment(segment.key)}
                className={`relative min-w-[6px] overflow-hidden rounded-[3px] text-left outline-none transition-[filter,box-shadow] duration-150 hover:brightness-95 focus-visible:ring-2 focus-visible:ring-[#0b0b0b] motion-reduce:transition-none ${selected ? "ring-2 ring-[#0b0b0b] ring-offset-1" : ""}`}
                style={{ flexGrow: segment.ids.length, flexBasis: 0, background: segment.color, color: segment.ink, boxShadow: segment.outline ? `inset 0 0 0 1px ${segment.outline}` : undefined }}>
                {share >= 0.09 && <span className="absolute inset-0 flex items-center truncate px-1.5 text-[9.5px] font-semibold tabular-nums">{segment.ids.length}<span className="ml-1 font-normal opacity-85">{share >= 0.2 ? segment.short : ""}</span></span>}
              </button>
            </Tooltip>
          );
        })}
      </div>
      {/* With a single outcome the bar already names it, so the key would only repeat it. */}
      {(present.length > 1 || delta || overlaps > 0) && <div className="flex min-w-0 items-center gap-x-3 overflow-hidden text-[10px] text-slate-600" role="list" aria-label="Impact key">
        {/* Only outcomes that are present (or just emptied, to show the change); percentages live in the tooltip. */}
        {segments.filter((segment) => segment.ids.length || delta?.[segment.key]).map((segment) => (
          <button key={segment.key} type="button" role="listitem" data-testid={`impact-key-${segment.key}`} disabled={!segment.ids.length} onClick={() => onSegment(segment.key)}
            title={`${segment.label}: ${segment.ids.length} of ${total} cells (${percent(segment.ids.length, total)})`}
            className={`inline-flex min-w-0 shrink items-center gap-1 rounded px-0.5 hover:bg-slate-50 disabled:text-slate-400 ${expanded && active === segment.key ? "font-semibold text-slate-900" : ""}`}>
            <i aria-hidden="true" className="h-2 w-2 shrink-0 rounded-[2px]" style={{ background: segment.color, boxShadow: segment.outline ? `inset 0 0 0 1px ${segment.outline}` : undefined }} />
            <span className="truncate">{segment.key_label}</span>
            <strong className="shrink-0 tabular-nums text-slate-800">{segment.ids.length}</strong>
            {delta?.[segment.key] ? <span data-testid={`impact-delta-${segment.key}`} title="Change since the previous proposal" className="shrink-0 rounded-sm bg-amber-50 px-0.5 font-semibold tabular-nums text-amber-800">{delta[segment.key]! > 0 ? "+" : "−"}{Math.abs(delta[segment.key]!)}</span> : null}
          </button>
        ))}
        <span className="ml-auto shrink-0 tabular-nums text-slate-400" title={projection.population?.definition}>{total} cells{overlaps ? ` · ${overlaps} overlapping ids ignored` : ""}</span>
      </div>}
    </div>
  );
}
