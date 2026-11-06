import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ComponentProps } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { bridgedCases, mockPlannerApi, plans, renderGoverned } from "../../test/referencePlanFixtures";
import { PetalGraphView } from "./PetalGraphView";
import { initialView4Mode } from "./petalGraph";

// ── PetalGraphView mode tests ──────────────────────────────────────────────────────────────
// The boundary field and panel are covered by their own tests; here they are stand-ins, so the test
// checks only which one View 4 shows and that the panel stays.
vi.mock("./BoundaryField", () => ({
  BoundaryInspectionView: () => <div data-testid="boundary-inspection-stub" />,
  RepairBoundaryView: () => <div data-testid="repair-boundary-stub" />,
}));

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

  it("opens a planner region in Consequences and keeps legacy boundary controls out of normal mode", async () => {
    mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview);
    const onDecide = vi.fn();
    renderGoverned(<PetalGraphView {...props(onDecide)} />, "wall-street", "aida:1008:0");
    const user = userEvent.setup();
    expect(await screen.findByTestId("consequence-overlay")).toBeInTheDocument();
    expect(screen.queryByTestId("view4-mode-boundary")).toBeNull();
    expect(screen.queryByTestId("boundary-inspection-stub")).toBeNull();
    expect(screen.queryByTestId("repair-boundary-stub")).toBeNull();
    await screen.findAllByTestId(/^overlay-case-/);
    for (const glyph of screen.getAllByTestId(/^overlay-case-/)) await user.click(glyph);
    expect(onDecide).not.toHaveBeenCalled();
    expect(screen.queryByTestId("view4-mode-boundary")).toBeNull();
    expect(screen.getByTestId("consequence-overlay")).toBeInTheDocument();
  });

  it("keeps the legacy boundary functional when explicitly opened", async () => {
    mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview);
    window.history.replaceState({}, "", "?view4=boundary");
    renderGoverned(<PetalGraphView {...props()} />, "wall-street", "aida:1008:0");
    expect(screen.getByTestId("boundary-inspection-stub")).toBeInTheDocument();
    expect(screen.getByTestId("repair-boundary-stub")).toBeInTheDocument();
    await userEvent.click(screen.getByTestId("view4-mode-consequences"));
    expect(await screen.findByTestId("consequence-overlay")).toBeInTheDocument();
  });

  it("opens the legacy boundary only when asked to", () => {
    expect(initialView4Mode("?plan=osce")).toBe("consequences");
    expect(initialView4Mode("?plan=osce&view4=boundary")).toBe("boundary");
  });
});
