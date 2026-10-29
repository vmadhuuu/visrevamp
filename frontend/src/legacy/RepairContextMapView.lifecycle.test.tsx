import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { GlobalSemanticMap } from "../types";
import { boundaryDevelopmentRegion as region } from "../test/developmentFixture";
import { emptyWorkingBoundary } from "../state/boundaryState";
import { RepairContextMapView } from "./RepairContextMapView";

const map: GlobalSemanticMap = {
  dataset_key: "mammotab25",
  dataset_id: region.dataset_id,
  dataset_name: "UI lifecycle fixture",
  available: true,
  annotation_case_count: region.case_ids.length,
  table_count: 1,
  landscape_points: [{
    x: 0.5, y: 0.5, annotation_count: 1, table_count: 1,
    dominant_cluster_id: region.semantic_map_points[0].cluster_id,
    cluster_counts: { [region.semantic_map_points[0].cluster_id]: 1 },
  }],
  clusters: [],
  review_case_points: region.semantic_map_points,
  metadata: {},
};
// The cached corpus knows other tasks, but not the task just opened in Explore.
const pendingMap: GlobalSemanticMap = {
  ...map,
  review_case_points: [{ ...region.semantic_map_points[0], case_id: "other-task" }],
};
const props = {
  cases: region.cases,
  patterns: region.patterns,
  points: region.semantic_map_points,
  activeSurfaceValue: region.cases[0].surface_value,
  correctionActive: false,
  working: emptyWorkingBoundary(region.case_ids),
  selectedIds: new Set<string>(),
  primarySelectedCaseId: null,
  focusedPatternId: null,
  onCaseSelect: vi.fn(),
  onPatternFocus: vi.fn(),
};

describe("repair-context map coordinate loading", () => {
  let observedElement: Element | undefined;
  let resize: ResizeObserverCallback;

  beforeEach(() => {
    observedElement = undefined;
    vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(360);
    vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(560);
    vi.stubGlobal("ResizeObserver", class {
      constructor(callback: ResizeObserverCallback) { resize = callback; }
      observe(element: Element) { observedElement = element; }
      disconnect() {}
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  const expectLayerSize = (width: number, height: number) => {
    expect(screen.getByTestId("semantic-context-map")).toHaveAttribute("viewBox", `0 0 ${width} ${height}`);
    const canvas = screen.getByTestId("repair-context-field-layer") as HTMLCanvasElement;
    const pixelRatio = Math.max(1, window.devicePixelRatio || 1);
    expect(canvas.width).toBe(Math.round(width * pixelRatio));
    expect(canvas.height).toBe(Math.round(height * pixelRatio));
  };

  it("measures both layers when an explored task receives its coordinates after mounting", () => {
    const { rerender } = render(<RepairContextMapView {...props} globalMap={pendingMap} />);
    expect(screen.getByText(/Semantic coordinates are unavailable/)).toBeInTheDocument();

    rerender(<RepairContextMapView {...props} globalMap={map} />);
    expectLayerSize(360, 560);
    expect(observedElement).toBe(screen.getByTestId("semantic-context-map").parentElement);

    act(() => resize([{
      target: observedElement,
      contentRect: { width: 420, height: 600 },
    } as ResizeObserverEntry], {} as ResizeObserver));
    expectLayerSize(420, 600);
  });

  it("restores sizing and zoom when coordinates disappear and return at the same viewport size", async () => {
    const { rerender } = render(<RepairContextMapView {...props} globalMap={map} />);
    const firstSvg = screen.getByTestId("semantic-context-map");
    const container = firstSvg.parentElement;
    fireEvent.wheel(firstSvg, { deltaY: -100, clientX: 180, clientY: 280 });
    await waitFor(() => expect(firstSvg.firstElementChild).not.toHaveAttribute("transform", "translate(0,0) scale(1)"));
    const previousTransform = firstSvg.firstElementChild!.getAttribute("transform")!;
    rerender(<RepairContextMapView {...props} globalMap={pendingMap} />);
    rerender(<RepairContextMapView {...props} globalMap={map} />);
    expectLayerSize(360, 560);
    const svg = screen.getByTestId("semantic-context-map");
    expect(svg.parentElement).toBe(container);
    expect(svg.firstElementChild).toHaveAttribute("transform", previousTransform);

    fireEvent.wheel(svg, { deltaY: -100, clientX: 180, clientY: 280 });
    await waitFor(() => expect(svg.firstElementChild).not.toHaveAttribute("transform", previousTransform));
  });

  it("marks cases linked to, or listing, the inspected entity without recolouring them", () => {
    const [linked, listed] = region.semantic_map_points.map((point) => point.case_id);
    render(<RepairContextMapView {...props} globalMap={map} entityHighlight={{ label: "Chosen entity", linkedIds: new Set([linked]), candidateIds: new Set([listed]) }} />);

    expect(screen.getByTestId(`entity-linked-ring-${linked}`)).toBeInTheDocument();
    expect(screen.getByTestId(`pattern-case-${linked}`)).toHaveAttribute("data-entity-highlight", "linked");
    expect(screen.getByTestId(`entity-candidate-dot-${listed}`)).toBeInTheDocument();
    expect(screen.getByTestId(`pattern-case-${listed}`)).toHaveAttribute("data-entity-highlight", "candidate");
    const legend = screen.getByTestId("entity-highlight-legend");
    expect(legend).toHaveTextContent("Inspecting");
    expect(screen.getByTestId("entity-highlight-name")).toHaveTextContent("Chosen entity");
    expect(legend).toHaveTextContent("Already linked");
    expect(legend).toHaveTextContent("Listed as candidate");
    expect(legend).not.toHaveTextContent(/\d/);
  });
});
