import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { cases, mockPlannerApi, plans, renderGoverned, stressPlans } from "../../test/referencePlanFixtures";
import { useGovernance } from "../../governance/context";
import { ReferenceEvidenceStrip } from "./ReferenceEvidenceStrip";

afterEach(() => vi.restoreAllMocks());

const comparisonRows = () => screen.getAllByTestId("comparison-row");

describe("View 2: source context (Wall Street, England, Washington)", () => {
  it("reads the mention in its passage and compares each source's label in one row, details on demand", async () => {
    mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview);
    renderGoverned(<ReferenceEvidenceStrip />, "wall-street", "aida:1008:0");
    const sentence = await screen.findByTestId("reference-source-sentence");
    expect(sentence).toHaveTextContent("Twilight zone for Wall Street");
    const selectedMark = within(sentence).getByText("Wall Street", { selector: "mark" });
    expect(selectedMark.className).toContain("bg-[#cfe5fc]");
    expect(screen.queryByTestId("reader-expand")).toBeNull();
    // One row per source: the annotation under review first, then the references, then AI suggestions.
    const rows = comparisonRows();
    expect(rows.map((row) => row.getAttribute("data-source"))).toEqual(["aida", "cleanconll", "prior_linker", "refined"]);
    expect(rows.map((row) => row.getAttribute("data-state"))).toEqual(["current", "differs", "agree", "differs"]);
    expect(screen.getByTestId("evidence-current")).toHaveTextContent("New York Stock Exchange");
    expect(screen.getByTestId("evidence-current")).toHaveAttribute("title", "New York Stock Exchange (Q13677)"); // the id on hover only
    expect(rows[1]).toHaveTextContent("Wall Street");
    await waitFor(() => expect(rows[1]).toHaveTextContent("CleanCoNLL"));
    // "current" is said once; no ids, scores or explanations in the default view.
    const list = screen.getByRole("list", { name: "What each source says about this mention" });
    expect(list.textContent!.match(/current/g)).toHaveLength(1);
    expect(list).not.toHaveTextContent(/Q13677|score|not which/);
    await userEvent.hover(screen.getByTestId("comparison-info"));
    expect(await screen.findByText(/not which is correct/)).toBeInTheDocument();
    // Scores, ids and the AI's other candidates stay behind Model details.
    const details = screen.getByTestId("reference-sources-details");
    expect(details).not.toHaveAttribute("open");
    await userEvent.click(within(details).getByText(/^Model details/));
    expect(screen.getByTestId("reference-label-cleanconll")).toHaveAttribute("data-disagrees", "true");
    expect(screen.getByTestId("reference-label-aida")).toHaveTextContent("Q13677");
    expect(screen.getByTestId("reference-label-refined")).toHaveTextContent(/ai suggestion.*score \d\.\d\d/i);
    expect(screen.getByTestId("view2-tab-document")).toHaveAttribute("aria-selected", "true");
  });

  it("marks the population's other mentions in the text; hovering is read-only and clicking selects", async () => {
    mockPlannerApi("england", plans.wallStreetSaved, plans.wallStreetSaved);
    const onSelect = vi.fn();
    renderGoverned(<ReferenceEvidenceStrip />, "england", "aida:1054:0", onSelect);
    await screen.findByTestId("document-reader");
    // All available source windows are visible; there is no misleading clipped excerpt toggle.
    expect(screen.queryByTestId("reader-expand")).toBeNull();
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
    expect(comparisonRows()).toHaveLength(1);
    expect(comparisonRows()[0]).toHaveAttribute("data-current", "true");
    expect(screen.queryByTestId("annotator-panel")).toBeNull();
  });

  it("shows the phrase tree as its own tab; a branch highlights its mentions (Views 2 and 4) and opens the first", async () => {
    mockPlannerApi("england", plans.wallStreetSaved, plans.wallStreetSaved);
    const onSelect = vi.fn();
    function Probe() {
      const governance = useGovernance();
      return <span data-testid="probe">{governance?.highlight ? governance.highlight.ids.length : 0}</span>;
    }
    renderGoverned(<><Probe /><ReferenceEvidenceStrip /></>, "england", "aida:1054:0", onSelect);
    await screen.findByTestId("document-reader");
    await userEvent.click(screen.getByTestId("view2-tab-tree"));
    expect(screen.queryByTestId("document-reader")).toBeNull(); // one tab fills the view
    const nodes = screen.getAllByTestId("phrase-node");
    expect(Number(nodes[0].getAttribute("data-count"))).toBe(cases.england.occurrences.length); // the root holds every mention
    const branch = nodes.find((node, index) => index > 0 && Number(node.getAttribute("data-count")) > 1)!;
    await userEvent.click(branch);
    expect(screen.getByTestId("probe")).toHaveTextContent(branch.getAttribute("data-count")!);
    expect(onSelect).toHaveBeenCalled();
    expect(screen.getByTestId("tab-highlight")).toHaveTextContent(`Highlighting ${branch.getAttribute("data-count")}`);
    expect(screen.queryByTestId("read-in-document")).toBeNull();
    await userEvent.click(screen.getByTestId("view2-tab-document"));
    expect(screen.getByTestId("document-reader")).toBeInTheDocument();
  });
  it("keeps the Document tab to this mention: no cross-mention strip, and a highlight from another view marks its mentions in the text", async () => {
    mockPlannerApi("england", plans.wallStreetSaved, plans.wallStreetSaved);
    const onSelect = vi.fn();
    function Highlight() {
      const governance = useGovernance();
      return <button type="button" onClick={() => governance?.setHighlight({ label: "a pattern", ids: ["aida:1054:3", "aida:1056:0"] })}>highlight</button>;
    }
    renderGoverned(<><Highlight /><ReferenceEvidenceStrip /></>, "england", "aida:1054:0", onSelect);
    expect(await screen.findByTestId("document-position")).toHaveTextContent(/^1 of \d+ here$/);
    expect(screen.queryByTestId("mention-strip")).toBeNull();
    expect(screen.queryByText(/Where else does/)).toBeNull();
    expect(screen.getByRole("button", { name: "Previous mention in this document" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Next mention in this document" }));
    expect(onSelect).toHaveBeenCalledWith("aida:1054:3");
    await userEvent.click(screen.getByRole("button", { name: "highlight" }));
    // Only the highlighted mention in this document is marked here; the other is in another document.
    const lit = screen.getAllByTestId("reader-mention").filter((mark) => mark.hasAttribute("data-highlighted"));
    expect(lit.map((mark) => mark.getAttribute("data-occurrence"))).toEqual(["aida:1054:3"]);
    expect(screen.getByTestId("reader-legend")).toHaveTextContent("highlighted");
    expect(screen.getByTestId("view2-tab-document")).toHaveAttribute("aria-selected", "true");
  });

  it("compares every source on every mention; a column opens it and a source name highlights where it differs", async () => {
    mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview);
    const onSelect = vi.fn();
    renderGoverned(<ReferenceEvidenceStrip />, "wall-street", "aida:1008:0", onSelect);
    await userEvent.click(await screen.findByTestId("view2-tab-sources"));
    const matrix = screen.getByTestId("source-matrix");
    expect(within(matrix).getByTestId("matrix-legend")).toHaveTextContent("same as current link");
    const columns = within(matrix).getAllByTestId("matrix-mention");
    expect(columns).toHaveLength(cases["wall-street"].occurrences.length);
    expect(within(columns[0]).getAllByTestId("matrix-cell").map((cell) => cell.getAttribute("data-state"))[0]).toBe("current");
    expect(within(matrix).getAllByTestId("matrix-cell").some((cell) => cell.getAttribute("data-state") === "differs")).toBe(true);
    expect(screen.queryByTestId("matrix-panel-row")).toBeNull(); // no annotator panel in this dataset
    const other = columns.find((column) => !column.hasAttribute("data-selected"))!;
    await userEvent.click(other);
    expect(onSelect).toHaveBeenCalledWith(other.getAttribute("data-occurrence"));
    await userEvent.click(within(matrix).getByTestId("matrix-source-cleanconll"));
    expect(screen.getByTestId("tab-highlight")).toHaveTextContent("CleanCoNLL differs");
    expect(screen.queryByTestId("read-in-document")).toBeNull();
    await userEvent.click(screen.getByTestId("view2-tab-document"));
    expect(screen.getByTestId("view2-tab-document")).toHaveAttribute("aria-selected", "true");
  });

  it("answers View 4's \"Inspect evidence\": back to the Document tab on the requested mention", async () => {
    mockPlannerApi("england", plans.wallStreetSaved, plans.wallStreetSaved);
    const onSelect = vi.fn();
    function Request() {
      const governance = useGovernance();
      return <button type="button" onClick={() => governance?.requestFocus("evidence", "aida:1054:3")}>inspect</button>;
    }
    renderGoverned(<><Request /><ReferenceEvidenceStrip /></>, "england", "aida:1054:0", onSelect);
    await userEvent.click(await screen.findByTestId("view2-tab-tree"));
    expect(screen.getByTestId("view2-tab-tree")).toHaveAttribute("aria-selected", "true");
    await userEvent.click(screen.getByRole("button", { name: "inspect" }));
    expect(onSelect).toHaveBeenCalledWith("aida:1054:3");
    expect(screen.getByTestId("view2-tab-document")).toHaveAttribute("aria-selected", "true");
    expect(screen.getByTestId("reference-evidence")).toHaveAttribute("data-focus-request", "1");
  });
});

