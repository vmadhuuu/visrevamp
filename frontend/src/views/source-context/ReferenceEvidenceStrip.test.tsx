import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { mockPlannerApi, plans, renderGoverned } from "../../test/referencePlanFixtures";
import { ReferenceEvidenceStrip } from "./ReferenceEvidenceStrip";

afterEach(() => vi.restoreAllMocks());

describe("View 2 reference evidence (Wall Street)", () => {
  it("shows the source sentence and which references disagree with the working annotation", async () => {
    mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview);
    renderGoverned(<ReferenceEvidenceStrip />, "wall-street", "aida:1008:0");
    expect(await screen.findByTestId("reference-source-sentence")).toHaveTextContent("Twilight zone for Wall Street");
    expect(screen.getByTestId("reference-label-aida")).toHaveTextContent("working annotation");
    expect(screen.getByTestId("reference-label-aida")).toHaveTextContent("New York Stock Exchange (Q13677)");
    expect(screen.getByTestId("reference-label-cleanconll")).toHaveAttribute("data-disagrees", "true");
    expect(screen.getByTestId("reference-label-prior_linker")).not.toHaveAttribute("data-disagrees");
    expect(screen.getByTestId("reference-label-refined")).toHaveTextContent("AI prediction");
  });

  it("lists the same text across the case, where CleanCoNLL gives two different targets", async () => {
    mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview);
    const onSelect = vi.fn();
    renderGoverned(<ReferenceEvidenceStrip />, "wall-street", "aida:1008:0", onSelect);
    const table = await screen.findByRole("table", { name: "The same text, grouped by context" });
    const rows = within(table).getAllByTestId(/^reference-occurrence-/) as HTMLTableRowElement[];
    expect(rows).toHaveLength(10);
    const cleanTargets = new Set(rows.map((row) => row.cells[2].textContent));
    expect(cleanTargets).toEqual(new Set(["Wall Street (Q11690)", "New York Stock Exchange (Q13677)"]));
    await waitFor(() => expect(screen.getByTestId("selected-plan-status")).toHaveAttribute("data-status", "retained"));
    await userEvent.click(within(screen.getByTestId("reference-occurrence-aida:1031:23")).getByRole("button"));
    expect(onSelect).toHaveBeenCalledWith("aida:1031:23");
  });
});
