import { useState, type ComponentProps } from "react";
import { StepTag } from "../../components/StepTag";
import { useGovernance } from "../../governance/context";
import { cx, panelSurface } from "../../styles/boundaryUi";
import { BoundaryClueBar } from "./BoundaryClueBar";
import { BoundaryInspectionView } from "./BoundaryInspectionView";
import { ConsequenceOverlay } from "./consequence/ConsequenceOverlay";
import { ProposalDeltaBar, type ProposalDelta } from "./ProposalDeltaBar";
import { RepairBoundaryView } from "./RepairBoundaryView";
import { initialView4Mode, type View4Mode } from "./view4Mode";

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
  return (
    <section data-testid="repair-scope-region" data-view4-mode={consequences ? "consequences" : "boundary"} className={cx(panelSurface, "!rounded-md !shadow-none grid min-h-0 grid-cols-[minmax(0,1fr)]", "grid-rows-[auto_minmax(0,1fr)_auto]")}>
      <header className="flex flex-wrap items-center justify-between gap-x-2 gap-y-1 border-b border-slate-200 px-3 py-2">
        <div className="min-w-0"><h2 className="m-0 text-[13px] font-semibold"><span className="mr-1.5 inline-grid h-5 w-5 place-items-center rounded-full bg-[#1f5fb0] text-[10px] text-white">4</span>{consequences ? "Consequences" : "Repair Boundary"}<StepTag>Preview</StepTag></h2>{proposalDelta && !consequences && <ProposalDeltaBar delta={proposalDelta} onFilter={onFilter} onInspect={onInspectLinks} />}</div>
        {governance && (
          <div role="tablist" aria-label="View 4 mode" className="inline-flex overflow-hidden rounded border border-slate-300 text-[10px]">
            {(["consequences", "boundary"] as const).map((item) => (
              <button key={item} type="button" role="tab" aria-selected={mode === item} data-testid={`view4-mode-${item}`}
                className={mode === item ? "bg-slate-800 px-2 py-0.5 font-semibold text-white" : "bg-white px-2 py-0.5 text-slate-700"} onClick={() => setMode(item)}>
                {item === "boundary" ? "Legacy boundary" : "Consequences"}
              </button>
            ))}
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
