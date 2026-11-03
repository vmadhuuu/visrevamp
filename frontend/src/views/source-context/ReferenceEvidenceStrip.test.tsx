import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { cases, mockPlannerApi, plans, renderGoverned, stressPlans } from "../../test/referencePlanFixtures";
import { useGovernance } from "../../governance/context";
import { ReferenceEvidenceStrip } from "./ReferenceEvidenceStrip";

afterEach(() => vi.restoreAllMocks());

const targetRows = () => screen.getAllByTestId("interpretation-target");

describe("View 2: source context (Wall Street, England, Washington)", () => {
  it("reads the mention in its sentence and groups the interpretations by proposed target, with provenance on demand", async () => {
    mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview);
    renderGoverned(<ReferenceEvidenceStrip />, "wall-street", "aida:1008:0");
    const sentence = await screen.findByTestId("reference-source-sentence");
    expect(sentence).toHaveTextContent("Twilight zone for Wall Street");
    expect(within(sentence).getByText("Wall Street", { selector: "mark" })).toBeInTheDocument();
    // Two targets, not four source rows: the one under review first, then the alternative.
    const rows = targetRows();
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveAttribute("data-current", "true");
    expect(screen.getByTestId("evidence-current")).toHaveTextContent("New York Stock Exchange");
    expect(screen.getByTestId("evidence-current")).toHaveAttribute("title", "New York Stock Exchange (Q13677)"); // the id on hover
    expect(rows[0].getAttribute("data-sources")!.split(",").sort()).toEqual(["aida", "prior_linker"]);
    expect(rows[1].getAttribute("data-sources")!.split(",").sort()).toEqual(["cleanconll", "refined"]);
    expect(rows[1]).toHaveTextContent("Wall Street");
    await waitFor(() => expect(rows[1]).toHaveTextContent("CleanCoNLL"));
    expect(screen.getByText("Marks show who chose each entity, not which one is correct.")).toBeInTheDocument();
    // Provenance opens on the card: role, name, model score as a score.
    await userEvent.click(within(rows[1]).getByRole("button"));
    const provenance = within(rows[1]).getByTestId("target-provenance");
    expect(provenance).toHaveTextContent("Human reference: CleanCoNLL");
    expect(provenance).toHaveTextContent(/AI suggestion: ReFinED · model score \d\.\d\d \(not a probability\)/);
    // Advanced provenance stays closed until asked for.
    expect(screen.getByTestId("reference-sources-details")).not.toHaveAttribute("open");
    expect(screen.getByTestId("reference-across-contexts")).not.toHaveAttribute("open");
    expect(screen.getByTestId("reference-label-cleanconll")).toHaveAttribute("data-disagrees", "true");
    expect(screen.getByTestId("reference-label-refined")).toHaveTextContent(/ai suggestion/i);
  });

  it("marks the population's other mentions in the text; hovering is read-only and clicking selects", async () => {
    mockPlannerApi("england", plans.wallStreetSaved, plans.wallStreetSaved);
    const onSelect = vi.fn();
    renderGoverned(<ReferenceEvidenceStrip />, "england", "aida:1054:0", onSelect);
    await screen.findByTestId("document-reader");
    // Joined windows: the other mentions of this document appear in the real text.
    await userEvent.click(screen.getByTestId("reader-expand"));
    const others = screen.getAllByTestId("reader-mention").filter((item) => !item.hasAttribute("data-selected"));
    expect(others.length).toBeGreaterThan(0);
    expect(screen.getByTestId("reader-legend")).toHaveTextContent("sources disagree");
    await userEvent.click(others[0]);
    expect(onSelect).toHaveBeenCalledWith(others[0].getAttribute("data-occurrence"));
  });

  it("names the AI annotation by role and says plainly when there is no human reference", async () => {
    mockPlannerApi("washington", stressPlans.washington.saved, stressPlans.washington.saved);
    renderGoverned(<ReferenceEvidenceStrip />, "washington", cases.washington.occurrences[0].id);
    expect(await screen.findByTestId("evidence-no-reference")).toHaveTextContent("No human reference in this dataset");
    expect(targetRows()[0]).toHaveAttribute("data-current", "true");
    expect(screen.queryByTestId("annotator-panel")).toBeNull();
  });

  it("lists the same text across the case as aligned lines, grouped by context, and selects from them", async () => {
    mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview);
    const onSelect = vi.fn();
    renderGoverned(<ReferenceEvidenceStrip />, "wall-street", "aida:1008:0", onSelect);
    const table = await screen.findByRole("table", { name: "The same text, grouped by context" });
    expect(within(table).getAllByTestId(/^reference-occurrence-/)).toHaveLength(10);
    // CleanCoNLL gives two different targets for the same text: the group headers say where.
    expect(screen.getAllByTestId(/^context-group-differs-cleanconll/).length).toBeGreaterThan(0);
    await waitFor(() => expect(screen.getByTestId("selected-plan-status")).toHaveAttribute("data-status", "retained"));
    await userEvent.click(within(screen.getByTestId("reference-occurrence-aida:1031:23")).getByRole("button"));
    expect(onSelect).toHaveBeenCalledWith("aida:1031:23");
  });

  it("offers a phrase tree for larger populations; a branch highlights its mentions (Views 2 and 4) and opens the first", async () => {
    mockPlannerApi("england", plans.wallStreetSaved, plans.wallStreetSaved);
    const onSelect = vi.fn();
    function Probe() {
      const governance = useGovernance();
      return <span data-testid="probe">{governance?.highlight ? governance.highlight.ids.length : 0}</span>;
    }
    renderGoverned(<><Probe /><ReferenceEvidenceStrip /></>, "england", "aida:1054:0", onSelect);
    await screen.findByTestId("document-reader");
    await userEvent.click(screen.getByTestId("contexts-tree"));
    const nodes = screen.getAllByTestId("phrase-node");
    expect(Number(nodes[0].getAttribute("data-count"))).toBe(cases.england.occurrences.length); // the root holds every mention
    const branch = nodes.find((node, index) => index > 0 && Number(node.getAttribute("data-count")) > 1)!;
    await userEvent.click(branch);
    expect(screen.getByTestId("probe")).toHaveTextContent(branch.getAttribute("data-count")!);
    expect(onSelect).toHaveBeenCalled();
    expect(screen.getByTestId("elsewhere-filter")).toBeInTheDocument();
  });

  it("shows where the item's mentions are: one tick per mention by document, coloured by the entity under review, disagreement dotted", async () => {
    mockPlannerApi("england", plans.wallStreetSaved, plans.wallStreetSaved);
    const onSelect = vi.fn();
    renderGoverned(<ReferenceEvidenceStrip />, "england", "aida:1054:0", onSelect);
    const strip = await screen.findByTestId("mention-strip");
    const ticks = within(strip).getAllByTestId("strip-mention");
    expect(ticks).toHaveLength(cases.england.occurrences.length);
    expect(within(strip).getAllByTestId("strip-document")).toHaveLength(new Set(cases.england.occurrences.map((item) => item.document_id)).size);
    expect(within(strip).getAllByTestId("strip-document").filter((document) => document.hasAttribute("data-current"))).toHaveLength(1);
    expect(ticks.filter((tick) => tick.hasAttribute("data-selected"))).toHaveLength(1);
    expect(ticks.some((tick) => tick.hasAttribute("data-disputed"))).toBe(true);
    const other = ticks.find((tick) => !tick.hasAttribute("data-selected"))!;
    await userEvent.click(other);
    expect(onSelect).toHaveBeenCalled();
  });

  it("sorts the same-text lines on their neighbouring words", async () => {
    mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview);
    renderGoverned(<ReferenceEvidenceStrip />, "wall-street", "aida:1008:0");
    const table = await screen.findByRole("table", { name: "The same text, grouped by context" });
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Sort lines by" }), "after");
    for (const group of within(table).getAllByRole("rowgroup")) {
      const ids = within(group).queryAllByTestId(/^reference-occurrence-/).map((row) => row.getAttribute("data-testid")!.replace("reference-occurrence-", ""));
      const rights = ids.map((id) => (cases["wall-street"].occurrences.find((item) => item.id === id)!.context.right ?? "").trim().toLowerCase());
      expect(rights).toEqual([...rights].sort((a, b) => a.localeCompare(b)));
    }
  });

  it("steps through the document's mentions and, on a highlight from View 1 or 4, opens the same text elsewhere, filtered", async () => {
    mockPlannerApi("england", plans.wallStreetSaved, plans.wallStreetSaved);
    const onSelect = vi.fn();
    function Highlight() {
      const governance = useGovernance();
      return <button type="button" onClick={() => governance?.setHighlight({ label: "a pattern", ids: ["aida:1054:3", "aida:1056:0"] })}>highlight</button>;
    }
    renderGoverned(<><Highlight /><ReferenceEvidenceStrip /></>, "england", "aida:1054:0", onSelect);
    expect(await screen.findByTestId("document-position")).toHaveTextContent(/^1 of \d+ here$/);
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
