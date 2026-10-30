import type { ComponentProps, ReactNode } from "react";
import { X } from "lucide-react";
import { cx, panelSurface } from "../../styles/boundaryUi";
import { ConsequenceDiffView } from "./ConsequenceDiffView";
import { RepairImpactBar } from "./RepairImpactBar";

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
      <section data-testid="consequence-diff-panel" aria-label="Repair impact" className={cx(panelSurface, "!rounded-md !shadow-none relative z-20 grid min-h-0 grid-cols-[minmax(0,1fr)] grid-rows-[auto_minmax(0,1fr)] gap-1 px-3 py-1.5")}>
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
