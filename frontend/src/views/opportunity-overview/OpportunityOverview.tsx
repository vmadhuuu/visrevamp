import type { ComponentProps } from "react";
import { useGovernance } from "../../governance/context";
import { cx, panelSurface } from "../../styles/boundaryUi";
import { GovernanceOverview } from "./GovernanceOverview";
import { OpportunityExplorer } from "./OpportunityExplorer";

/**
 * View 1 · Repair Opportunity Overview: the review queue (recommended and explored tasks) with the
 * dataset's mention hexmap. Selecting a task opens it in Views 2–4.
 *
 * In a governed region (a planner case) the queue is replaced by the governance overview:
 * populations ranked by disputed mentions, and the recurring disagreement patterns of the open one.
 */
export function OpportunityOverview(props: ComponentProps<typeof OpportunityExplorer>) {
  const governance = useGovernance();
  return (
    <aside className={cx(panelSurface, "!rounded-md !shadow-none flex min-h-0 min-w-0 flex-col")}>
      {governance ? <GovernanceOverview /> : <OpportunityExplorer {...props} />}
    </aside>
  );
}
