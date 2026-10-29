import type { ComponentProps } from "react";
import { cx, panelSurface } from "../../styles/boundaryUi";
import { OpportunityExplorer } from "./OpportunityExplorer";

/**
 * View 1 · Repair Opportunity Overview: the review queue (recommended and explored tasks) with the
 * dataset's mention hexmap. Selecting a task opens it in Views 2–4.
 */
export function OpportunityOverview(props: ComponentProps<typeof OpportunityExplorer>) {
  return (
    <aside className={cx(panelSurface, "!rounded-md !shadow-none flex min-h-0 min-w-0 flex-col")}>
      <OpportunityExplorer {...props} />
    </aside>
  );
}
