import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ComponentProps } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { bridgedCases, mockPlannerApi, plans, renderGoverned } from "../../test/referencePlanFixtures";
import { PetalGraphView } from "./PetalGraphView";
import { initialView4Mode } from "./view4Mode";

// The boundary field and panel are covered by their own tests; here they are stand-ins, so the test
// checks only which one View 4 shows and that the panel stays.
vi.mock("./BoundaryInspectionView", () => ({ BoundaryInspectionView: () => <div data-testid="boundary-inspection-stub" /> }));
vi.mock("./RepairBoundaryView", () => ({ RepairBoundaryView: () => <div data-testid="repair-boundary-stub" /> }));

afterEach(() => vi.restoreAllMocks());

const props = (onDecide = vi.fn(), onCaseSelect = vi.fn()) => ({
  proposalDelta: null,
  onFilter: vi.fn(),
  onInspectLinks: vi.fn(),
  clue: null,
  inspection: { cases: bridgedCases("wall-street"), selectedCaseId: null, onCaseSelect, onDecide, working: {}, selectedIds: new Set<string>() } as unknown as ComponentProps<typeof PetalGraphView>["inspection"],
  boundary: {} as ComponentProps<typeof PetalGraphView>["boundary"],
});

describe("View 4 modes", () => {
  it("is unchanged for an ordinary region: no mode switch, the boundary field and panel", () => {
    render(<PetalGraphView {...props()} />);
    expect(screen.queryByRole("tablist", { name: "View 4 mode" })).toBeNull();
    expect(screen.getByTestId("boundary-inspection-stub")).toBeInTheDocument();
    expect(screen.getByTestId("repair-boundary-stub")).toBeInTheDocument();
    expect(screen.getByTestId("repair-scope-region")).toHaveAttribute("data-view4-mode", "boundary");
  });

  it("defaults to Boundary for a planner region; Consequences swaps the field, hides the machine-boundary panel and decides nothing", async () => {
    mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview);
    const onDecide = vi.fn();
    renderGoverned(<PetalGraphView {...props(onDecide)} />, "wall-street", "aida:1008:0");
    expect(screen.getByTestId("boundary-inspection-stub")).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByTestId("view4-mode-consequences"));
    expect(await screen.findByTestId("consequence-overlay")).toBeInTheDocument();
    expect(screen.queryByTestId("boundary-inspection-stub")).toBeNull();
    expect(screen.queryByTestId("repair-boundary-stub")).toBeNull();
    await screen.findAllByTestId(/^overlay-case-/);
    for (const glyph of screen.getAllByTestId(/^overlay-case-/)) await user.click(glyph);
    expect(onDecide).not.toHaveBeenCalled();
    await user.click(screen.getByTestId("view4-mode-boundary"));
    expect(screen.getByTestId("boundary-inspection-stub")).toBeInTheDocument();
    expect(screen.getByTestId("repair-boundary-stub")).toBeInTheDocument();
  });

  it("opens in Consequences only when asked to", () => {
    expect(initialView4Mode("?plan=osce")).toBe("boundary");
    expect(initialView4Mode("?plan=osce&view4=consequences")).toBe("consequences");
  });
});
