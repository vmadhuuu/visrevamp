import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { GlobalSemanticMap, ReviewTaskOverview } from "../../types";
import { MentionHexMap } from "./MentionHexMap";

const task = (id: string, mention: string, type: ReviewTaskOverview["review_type"]) => ({ source_risk_region_id: id, surface_mention: mention, review_type: type,
  occurrence_count: 2, table_count: 1, priority_score: 1 }) as unknown as ReviewTaskOverview;
const point = (id: string, surface: string, x: number, y: number) => ({ case_id: id, x, y, surface_value: surface, table_id: "t", cluster_id: "c", cluster_label: "", cluster_center_x: 0,
  cluster_center_y: 0, context_description: "", common_context_terms: [], is_representative: false, risk_priority: 0 });
const map = { available: true, landscape_points: [{ x: 0.5, y: 0.5, annotation_count: 10, table_count: 1, dominant_cluster_id: "c", cluster_counts: {} }], clusters: [],
  review_case_points: [point("1", "J2 League", 0.1, 0.2), point("2", "J2 League", 0.1, 0.2), point("3", "Netherlands", 0.9, 0.8)] } as unknown as GlobalSemanticMap;
const tasks = [task("r-j2", "J2 League", "Conflicting Recurring Link"), task("r-nl", "Netherlands", "Ambiguous Entity")];

describe("mention hexmap", () => {
  it("keeps only the hexagons holding the selected problem type in colour", () => {
    const { rerender } = render(<MentionHexMap map={map} tasks={tasks} filter="all" selectedRegionId="r-j2" onArea={vi.fn()} activeArea={false} />);
    const hexes = () => [...screen.getByTestId("mention-hexmap").querySelectorAll("path[data-match]")];
    expect(hexes().map(hex => hex.getAttribute("data-match"))).toEqual(["true", "true"]);
    rerender(<MentionHexMap map={map} tasks={tasks} filter="Ambiguous Entity" selectedRegionId="r-j2" onArea={vi.fn()} activeArea={false} />);
    expect(hexes().filter(hex => hex.getAttribute("data-match") === "true")).toHaveLength(1);
    expect(hexes().find(hex => hex.getAttribute("data-match") === "true")?.textContent).toContain("Netherlands");
  });

  it("narrows View 1 to the mentions in a clicked hexagon", () => {
    const onArea = vi.fn();
    render(<MentionHexMap map={map} tasks={tasks} filter="all" selectedRegionId="r-j2" onArea={onArea} activeArea={false} />);
    const j2 = [...screen.getByTestId("mention-hexmap").querySelectorAll("path[data-match]")].find(hex => hex.textContent?.includes("J2 League"))!;
    expect(j2.textContent).toContain("2 cells");
    fireEvent.click(j2);
    expect(onArea).toHaveBeenCalledWith(["r-j2"]);
  });

  it("draws the selected mention's cells as points, and a point opens its cell", () => {
    const onCellSelect = vi.fn();
    render(<MentionHexMap map={map} tasks={tasks} filter="all" selectedRegionId="r-j2" cellIds={["mammotab25:1", "mammotab25:2", "mammotab25:missing"]} selectedCaseId="mammotab25:2" onCellSelect={onCellSelect} onArea={vi.fn()} activeArea={false} />);
    const points = screen.getAllByTestId("hexmap-cell");
    // A cell the map has no position for is not drawn.
    expect(points).toHaveLength(2);
    expect(points.filter(point => point.getAttribute("fill") === "#ffffff")).toHaveLength(1);
    fireEvent.click(points[0]);
    expect(onCellSelect).toHaveBeenCalledWith("mammotab25:1");
  });
});
