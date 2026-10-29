import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { ReviewTaskOverview } from "../../types";
import { OpportunityExplorer } from "./OpportunityExplorer";

const task = (id: string, mention: string, priority: number) => ({ source_risk_region_id: id, surface_mention: mention, review_type: "conflicting_recurring_link",
  occurrence_count: 30, table_count: 4, priority_score: priority }) as unknown as ReviewTaskOverview;

describe("opportunity explorer", () => {
  it("marks a discovered task that is still being opened, so a slow open does not look like a dead click", () => {
    render(<OpportunityExplorer recommended={[]} discovered={[task("r1", "Los Angeles", 2), task("r2", "Paris", 1)]} selectedRegionId="r1" onSelect={vi.fn()} openingRegionId="r2" />);
    const paris = screen.getByRole("button", { name: /Paris/ });
    expect(paris).toHaveAttribute("aria-busy", "true");
    expect(paris).toHaveTextContent("Opening…");
    expect(screen.getByRole("button", { name: /Los Angeles/ })).not.toHaveAttribute("aria-busy");
  });
});
