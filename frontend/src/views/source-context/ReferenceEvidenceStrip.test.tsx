import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { mockPlannerApi, plans, renderGoverned } from "../../test/referencePlanFixtures";
import { useGovernance } from "../../governance/context";
import { ReferenceEvidenceStrip } from "./ReferenceEvidenceStrip";

afterEach(() => vi.restoreAllMocks());

describe("View 2 reference evidence (Wall Street)", () => {
  it("shows the source sentence and which references disagree with the working annotation", async () => {
    mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview);
    renderGoverned(<ReferenceEvidenceStrip />, "wall-street", "aida:1008:0");
    expect(await screen.findByTestId("reference-source-sentence")).toHaveTextContent("Twilight zone for Wall Street");
    expect(screen.getByTestId("reference-label-aida")).toHaveTextContent("under review");
    // The concise comparison: the annotation under review, then who disagrees with what, then who agrees.
    expect(screen.getByTestId("evidence-current")).toHaveTextContent("New York Stock Exchange (Q13677)");
    expect(screen.getAllByTestId("evidence-disagree").map((item) => item.textContent)).toEqual(["cleanconll, refined say: Wall Street (Q11690)"]);
    expect(screen.getByTestId("evidence-agree")).toHaveTextContent("Agree: prior_linker");
    // Details stay closed until asked for.
    expect(screen.getByTestId("reference-sources-details")).not.toHaveAttribute("open");
    expect(screen.getByTestId("reference-across-contexts")).not.toHaveAttribute("open");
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

  it("steps through the document's mentions and, on a highlight from View 1 or 4, opens the same text elsewhere, filtered", async () => {
    mockPlannerApi("england", plans.wallStreetSaved, plans.wallStreetSaved);
    const onSelect = vi.fn();
    function Highlight() {
      const governance = useGovernance();
      return <button type="button" onClick={() => governance?.setHighlight({ label: "a pattern", ids: ["aida:1054:3", "aida:1056:0"] })}>highlight</button>;
    }
    renderGoverned(<><Highlight /><ReferenceEvidenceStrip /></>, "england", "aida:1054:0", onSelect);
    expect(await screen.findByTestId("document-position")).toHaveTextContent(/^mention 1 of \d+ here$/);
    expect(screen.getByRole("button", { name: "Previous mention in this document" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Next mention in this document" }));
    expect(onSelect).toHaveBeenCalledWith("aida:1054:3");
    await userEvent.click(screen.getByRole("button", { name: "highlight" }));
    const elsewhere = screen.getByTestId("reference-across-contexts");
    await waitFor(() => expect(elsewhere).toHaveAttribute("open"));
    expect(within(elsewhere).getAllByTestId(/^reference-occurrence-/).map((row) => row.getAttribute("data-testid")))
      .toEqual(["reference-occurrence-aida:1054:3", "reference-occurrence-aida:1056:0"]);
    await userEvent.click(within(screen.getByTestId("elsewhere-filter")).getByRole("button", { name: "show all" }));
    expect(within(elsewhere).getAllByTestId(/^reference-occurrence-/).length).toBe(37);
    await userEvent.click(within(screen.getByTestId("elsewhere-filter")).getByRole("button", { name: "clear" }));
    expect(screen.queryByTestId("elsewhere-filter")).toBeNull();
  });
});
