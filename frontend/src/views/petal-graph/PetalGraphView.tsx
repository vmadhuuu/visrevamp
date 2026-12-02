import { useState, type ComponentProps } from "react";
import { Sparkles, X } from "lucide-react";
import { StepTag } from "../../components/common";
import { activeArtifacts, artifactState } from "../../governance/activeArtifact";
import { useGovernance } from "../../governance/context";
import { ui } from "../../governance/ui";
import { cx, panelSurface, viewCard } from "../../styles/boundaryUi";
import { BoundaryInspectionView, RepairBoundaryView } from "./BoundaryField";
import { ConsequenceOverlay } from "./consequence/ConsequenceOverlay";
import { initialView4Mode, type View4Mode, type BoundaryClue } from "./petalGraph";

// ── PetalGraphView.tsx ────────────────────────────────────────────────────────────────────────
/**
 * View 4 · Petal / Graph Visualization: the radial evidence field (petals = contexts, rings = the
 * backend proposal, cores = human decisions) over the boundary teaching and authorization panel.
 * Layout math lives in ./layout and ./evidence-field; inference and propagation in the backend.
 *
 * A bridged reference-planner region (text or table) opens in Consequences, which draws the governed
 * planner's outcomes on the same radial geometry (./consequence). The HarmonyGNN Boundary mode and
 * its teaching panel are kept unchanged as a legacy capability ("Legacy boundary"); the panel is
 * shown only in that mode, where its controls apply.
 */
export function PetalGraphView({
  proposalDelta,
  onFilter,
  onInspectLinks,
  clue,
  inspection,
  boundary,
}: {
  proposalDelta: ProposalDelta | null;
  onFilter: (key: string, label: string, ids: string[]) => void;
  onInspectLinks: () => void;
  clue: Omit<ComponentProps<typeof BoundaryClueBar>, "onFilter"> | null;
  inspection: ComponentProps<typeof BoundaryInspectionView>;
  boundary: ComponentProps<typeof RepairBoundaryView>;
}) {
  const governance = useGovernance();
  const [mode, setMode] = useState<View4Mode>(() => initialView4Mode(typeof window === "undefined" ? "" : window.location.search));
  const consequences = Boolean(governance) && mode === "consequences";
  // The heading names the artifact the field, inspector and dock all show (governance/activeArtifact.ts).
  const state = governance ? artifactState(activeArtifacts(governance).primary, governance) : null;
  return (
    <section data-testid="repair-scope-region" data-view4-mode={consequences ? "consequences" : "boundary"} className={cx(panelSurface, viewCard, "grid min-h-0 grid-cols-[minmax(0,1fr)]", "grid-rows-[auto_minmax(0,1fr)_auto]")}>
      <header className={cx("flex flex-wrap items-center justify-between gap-x-2 gap-y-1 px-3 py-2", ui.viewStrip)}>
        <div className="min-w-0"><h2 className={cx("m-0 text-[14.5px] font-semibold text-slate-900", ui.viewFont)}><span className="mr-1.5 inline-grid h-5 w-5 place-items-center rounded-full bg-[#1f5fb0] text-[10px] text-white">4</span>{consequences ? "Consequences" : "Repair Boundary"}{consequences && state
          ? <span data-testid="view4-state" data-tone={state.tone} title={state.help} hidden={state.tone === "whatif"} className={cx("ml-2 rounded px-1.5 py-px align-middle text-[11px] font-semibold",
            state.tone === "whatif" ? "bg-amber-50 text-[#7c3d06]" : state.tone === "authorized" ? "bg-[#e3f4f1] text-[#0f6b5f]" : state.tone === "proposed" ? "bg-sky-50 text-[#155d8d]" : "bg-white/70 text-slate-600")}>{state.label}</span>
          : <StepTag>Preview</StepTag>}</h2>{proposalDelta && !consequences && <ProposalDeltaBar delta={proposalDelta} onFilter={onFilter} onInspect={onInspectLinks} />}</div>
        {governance && (
          <div role="tablist" aria-label="View 4 mode" className={consequences ? "sr-only" : "inline-flex overflow-hidden rounded border border-slate-300 text-[10px]"}>
            {consequences
              ? <span role="tab" aria-selected="true" data-testid="view4-mode-consequences" title="The planner's consequences of the human decisions" className="sr-only">Consequences</span>
              : <button type="button" role="tab" aria-selected="false" data-testid="view4-mode-consequences" onClick={() => setMode("consequences")} title="Return to governed consequences" className="bg-white px-2 py-0.5 text-slate-700">← Consequences</button>}
          </div>
        )}
        {clue && !consequences && <BoundaryClueBar {...clue} onFilter={onFilter} />}
      </header>
      {consequences ? (
        <ConsequenceOverlay cases={inspection.cases} selectedCaseId={inspection.selectedCaseId} onCaseSelect={inspection.onCaseSelect}
          onGroupSelect={inspection.onGroupSelect} onHoverCase={inspection.onHoverCase} />
      ) : (
        <BoundaryInspectionView {...inspection} />
      )}
      {/* The teaching / authorization panel belongs to the machine boundary (Boundary mode); hidden, not unmounted from Boundary mode. */}
      {!consequences && <div data-testid="repair-boundary-panel" className="max-h-[210px] min-h-0 overflow-auto border-t border-slate-200">
        <RepairBoundaryView {...boundary} />
      </div>}
    </section>
  );
}

// ── BoundaryClueBar.tsx ───────────────────────────────────────────────────────────────────────
/**
 * A suggested boundary clue from View 3: inspect its groups, teach from them, or scope explicitly.
 * A local clue from one row, not a rule; only the explicit scope toggle constrains anything.
 */
export function BoundaryClueBar({
  clue,
  why,
  scoped,
  scopeDisabled,
  scopeBlocked,
  onFilter,
  onToggleScope,
  onDismiss,
}: {
  clue: BoundaryClue;
  why: string;
  scoped: boolean;
  /** Read-only workspace (historical version or not repair-ready). */
  scopeDisabled: boolean;
  /** A teaching example lies outside the clue's value, so scoping would exclude it. */
  scopeBlocked: boolean;
  onFilter: (key: string, label: string, ids: string[]) => void;
  onToggleScope: () => void;
  onDismiss: () => void;
}) {
  return (
    <div data-testid="boundary-clue" className="flex basis-full flex-wrap items-center gap-x-2 gap-y-0.5 rounded bg-[#f6f2fb] px-2 py-1 text-[10px] text-slate-600">
      <span className="inline-flex items-center gap-1 font-semibold text-[#6e4a96]" title={`${why} A local clue from one row of View 3, not a rule.`}><Sparkles size={12} aria-hidden="true" />Boundary clue</span>
      <span className="font-semibold text-slate-800">{clue.header} {clue.value}</span>
      {clue.comparable ? <>
        {([["same", `same ${clue.header}`, clue.same, "#246ea8"], ["differ", `other ${clue.header}`, clue.differ, "#c07a1c"], ["missing", `no ${clue.header}`, clue.missing, "#a9b8c4"]] as const).map(([key, label, ids, color]) =>
          <button key={key} type="button" disabled={!ids.length} onClick={() => onFilter(`clue-${key}`, `${clue.header} · ${label}`, [...ids])}
            title={key === "differ" && clue.otherValues.length ? clue.otherValues.map((item) => `${item.value} (${item.count})`).join(", ") : undefined}
            className="inline-flex items-center gap-1 rounded px-1 hover:bg-white disabled:opacity-40">
            <i aria-hidden="true" className="h-2 w-2 rounded-full" style={key === "missing" ? { border: `1.5px solid ${color}` } : { background: color }} />{ids.length} {label}
          </button>)}
        <button type="button" aria-pressed={scoped} disabled={scopeDisabled || (!scoped && scopeBlocked)} onClick={onToggleScope}
          title={!scoped && scopeBlocked ? `A teaching example has another ${clue.header}; scoping would exclude it.` : `Explicit scope: only cells whose own ${clue.header} is ${clue.value} can be proposed. Cells without ${clue.header} stay out.`}
          className={`rounded border px-1.5 font-semibold disabled:opacity-40 ${scoped ? "border-[#6e4a96] bg-white text-[#6e4a96]" : "border-[#d9cde8] text-[#6e4a96] hover:bg-white"}`}>{scoped ? `Scoped to ${clue.header} = ${clue.value} ✕` : `Scope to ${clue.header} = ${clue.value}`}</button>
      </> : <span className="text-slate-500">{clue.header || "This field"} is not comparable across tables</span>}
      <button type="button" aria-label="Dismiss boundary clue" onClick={onDismiss} className="ml-auto grid h-4 w-4 place-items-center rounded text-slate-400 hover:text-slate-700"><X size={12} /></button>
    </div>
  );
}

// ── ProposalDeltaBar.tsx ──────────────────────────────────────────────────────────────────────
export type ProposalDelta = { entered: string[]; left: string[]; changed: string[] };

/** How the latest backend proposal moved cells relative to the previous one; each count filters. */
export function ProposalDeltaBar({
  delta,
  onFilter,
  onInspect,
}: {
  delta: ProposalDelta;
  onFilter: (key: string, label: string, ids: string[]) => void;
  onInspect: () => void;
}) {
  return (
    <div className="flex gap-1.5 text-[10px] text-slate-600"><span>Proposal:</span><button type="button" disabled={!delta.entered.length} onClick={() => onFilter("entered", "Newly proposed", delta.entered)} className="font-semibold text-[#176ca6] disabled:text-slate-400">+{delta.entered.length} cells</button><button type="button" disabled={!delta.left.length} onClick={() => onFilter("left", "No longer proposed", delta.left)} className="font-semibold text-amber-700 disabled:text-slate-400">−{delta.left.length} cells</button>{delta.changed.length > 0 && <button type="button" onClick={() => onFilter("changed", "Changed proposed status", delta.changed)} className="text-slate-500 hover:text-[#176ca6]">{delta.changed.length} changed status</button>}<button type="button" onClick={onInspect} className="text-[#176ca6] hover:underline">Inspect links</button></div>
  );
}
