import type { ComponentProps } from "react";
import { cx, panelSurface } from "../../styles/boundaryUi";
import { BoundaryClueBar } from "./BoundaryClueBar";
import { BoundaryInspectionView } from "./BoundaryInspectionView";
import { ProposalDeltaBar, type ProposalDelta } from "./ProposalDeltaBar";
import { RepairBoundaryView } from "./RepairBoundaryView";

/**
 * View 4 · Petal / Graph Visualization: the radial evidence field (petals = contexts, rings = the
 * backend proposal, cores = human decisions) over the boundary teaching and authorization panel.
 * Layout math lives in ./layout and ./evidence-field; inference and propagation in the backend.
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
  return (
    <section data-testid="repair-scope-region" className={cx(panelSurface, "!rounded-md !shadow-none grid min-h-0 grid-cols-[minmax(0,1fr)]", "grid-rows-[auto_minmax(0,1fr)_auto]")}>
      <header className="flex flex-wrap items-center justify-between gap-x-2 gap-y-1 border-b border-slate-200 px-3 py-2">
        <div className="min-w-0"><h2 className="m-0 text-[13px] font-semibold"><span className="mr-1.5 inline-grid h-5 w-5 place-items-center rounded-full bg-[#1f5fb0] text-[10px] text-white">4</span>Repair Boundary</h2>{proposalDelta && <ProposalDeltaBar delta={proposalDelta} onFilter={onFilter} onInspect={onInspectLinks} />}</div>
        {clue && <BoundaryClueBar {...clue} onFilter={onFilter} />}
      </header>
      <BoundaryInspectionView {...inspection} />
      <div data-testid="repair-boundary-panel" className="max-h-[210px] min-h-0 overflow-auto border-t border-slate-200">
        <RepairBoundaryView {...boundary} />
      </div>
    </section>
  );
}
