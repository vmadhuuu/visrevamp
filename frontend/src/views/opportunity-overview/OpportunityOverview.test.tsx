import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useEffect } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppBar } from "../../app/AppBar";
import { useGovernance } from "../../governance/context";
import { referencePlanApi } from "../../services/referencePlanApi";
import { caseSummaries, dataset, mockPlannerApi, plans, renderGoverned } from "../../test/referencePlanFixtures";
import type { RealDatasetSummary, ReviewTaskOverview, GlobalSemanticMap } from "../../types";
import { GovernanceOverview, OpportunityExplorer, MentionHexMap } from "./OpportunityOverview";

describe("GovernanceOverview", () => {
  const assign = vi.fn();
  const original = window.location;
  beforeEach(() => {
    assign.mockReset();
    Object.defineProperty(window, "location", { configurable: true, value: { ...original, assign } });
  });
  afterEach(() => {
    Object.defineProperty(window, "location", { configurable: true, value: original });
    vi.restoreAllMocks();
  });

  describe("View 1: the review queue of the active dataset", () => {
    it("shows the dataset in plain words, says the queue is a precomputed subset, then only its items, each with a name, a size and one issue summary", async () => {
      mockPlannerApi("england", plans.wallStreetSaved, plans.wallStreetSaved);
      // An opportunity of another dataset must not appear.
      vi.spyOn(referencePlanApi, "cases").mockResolvedValue([...caseSummaries(), { ...caseSummaries()[0], id: "elsewhere", title: "Another corpus", dataset_id: "other-dataset" }]);
      renderGoverned(<GovernanceOverview />, "england", "aida:1054:0");
      expect(await screen.findByTestId("dataset-strip-name")).toHaveTextContent(dataset.name);
      expect(screen.getByTestId("dataset-strip")).toHaveTextContent("prototype");
      expect(screen.getByTestId("dataset-strip-working")).toHaveTextContent("the AIDA annotation");
      expect(screen.getByTestId("dataset-strip-compared")).toHaveTextContent("human reference: CleanCoNLL · AI models: ReFinED, Prior linker");
      expect(screen.getByTestId("dataset-strip-subset")).toHaveTextContent(`A precomputed selection of ${dataset.cases.length} review items from this dataset, not the whole corpus.`);
      // Source descriptions are on demand, by role first.
      // Metadata does not dominate: one line by default, the rest under "About".
      expect(screen.getByTestId("dataset-strip")).not.toHaveAttribute("open");
      expect(screen.getByTestId("dataset-strip")).toHaveTextContent(`${dataset.cases.length} items`);
      expect(screen.getByTestId("dataset-strip-about")).toHaveTextContent("Human reference: CleanCoNLL");
      const items = await screen.findAllByTestId(/^population-/);
      expect(items.map((item) => item.getAttribute("data-testid")).sort()).toEqual(dataset.cases.map((id) => `population-${id}`).sort());
      const selected = screen.getByTestId("population-england");
      expect(selected).toHaveAttribute("aria-current", "true");
      expect(selected).toHaveTextContent(/Sources disagree on \d+ of \d+/);
      expect(screen.getByTestId("population-washington")).toHaveTextContent("AI links only; nothing to compare with");
    });

    it("keeps details and recurring disagreements behind one expander under the selected item", async () => {
      mockPlannerApi("england", plans.wallStreetSaved, plans.wallStreetSaved);
      renderGoverned(<GovernanceOverview />, "england", "aida:1054:0");
      const details = await screen.findByTestId("opportunity-details");
      expect(details).not.toHaveAttribute("open");
      expect(within(screen.getByTestId("population-osce")).queryByTestId("opportunity-details")).toBeNull();
      fireEvent.click(within(details).getByText(/^Details/));
      expect(details).toHaveAttribute("open");
      expect(within(details).getAllByTestId("disagreement-pattern").length).toBeGreaterThan(0);
    });

    it("searches and sorts, and opens another opportunity by its dataset and id, asking before discarding a draft", async () => {
      mockPlannerApi("england", plans.wallStreetSaved, plans.wallStreetSaved);
      const user = userEvent.setup();
      function WithDraft() {
        const governance = useGovernance();
        useEffect(() => { if (governance && !governance.draft) governance.setDraft({ kind: "defer", scope: { kind: "annotation", occurrence_ids: ["aida:1054:0"] }, rationale: "x" }); }, [governance]);
        return null;
      }
      renderGoverned(<><WithDraft /><GovernanceOverview /></>, "england", "aida:1054:0");
      await screen.findAllByTestId(/^population-/);
      await user.click(screen.getByTestId("queue-search")); // search opens from the header, as in the table queue
      await user.type(screen.getByRole("searchbox", { name: "Search review items" }), "wall");
      expect(screen.getAllByTestId(/^population-/).map((item) => item.getAttribute("data-testid"))).toEqual(["population-wall-street"]);
      await user.clear(screen.getByRole("searchbox", { name: "Search review items" }));
      await user.selectOptions(screen.getByRole("combobox", { name: "Sort review items" }), "name");
      const titles = screen.getAllByTestId(/^population-/).map((item) => item.textContent ?? "");
      expect(titles).toEqual([...titles].sort((a, b) => a.localeCompare(b)));
      const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
      await waitFor(() => expect(screen.getByTestId("population-osce")).toBeInTheDocument());
      await user.click(within(screen.getByTestId("population-osce")).getAllByRole("button")[0]);
      expect(confirm).toHaveBeenCalled();
      expect(assign).not.toHaveBeenCalled();
      confirm.mockReturnValue(true);
      await user.click(within(screen.getByTestId("population-osce")).getAllByRole("button")[0]);
      expect(assign).toHaveBeenCalledWith(`?dataset=${dataset.id}&plan=osce`);
    });
  });

  describe("View 1: the context map above the queue", () => {
    const point = (id: string, caseId: string, x: number, y: number, disputed: boolean, targets = 2) => ({ id, case_id: caseId, x, y, disputed, split: null, targets });
    const map = {
      dataset_id: dataset.id, available: true, corpus_count: 3, corpus_source: "test", evaluation: { trustworthiness_k10: 0.97, shuffled_knn10_overlap: 0.6 },
      corpus: { xs: [0.5, 0.1, 0.9], ys: [0.5, 0.1, 0.9] },
      review: [point("aida:1054:0", "england", 0.5, 0.5, true), point("aida:1054:3", "england", 0.501, 0.501, false), point("o1", "osce", 0.1, 0.1, false, 1), point("w1", "world-cup", 0.9, 0.9, true)],
    };

    it("draws the table map's encoding: blue hexagons by how many review mentions they hold, and the open item's mentions as dots that open in View 2", async () => {
      mockPlannerApi("england", plans.wallStreetSaved, plans.wallStreetSaved);
      vi.spyOn(referencePlanApi, "contextMap").mockResolvedValue(map);
      const onSelect = vi.fn();
      renderGoverned(<GovernanceOverview />, "england", "aida:1054:0", onSelect);
      await screen.findByTestId("context-hexmap");
      const hexes = screen.getAllByTestId("map-hex");
      expect(hexes.map((hex) => Number(hex.getAttribute("data-count"))).sort()).toEqual([1, 1, 2]);
      const open = () => screen.getAllByTestId("map-hex").find((hex) => hex.getAttribute("data-open"))!;
      expect(open()).toHaveAttribute("data-weight", "2");
      // The open item's mentions are individual dots; the one being read is ringed; a dot opens its mention.
      const dots = screen.getAllByTestId("map-mention");
      expect(dots.map((dot) => dot.getAttribute("data-occurrence")).sort()).toEqual(["aida:1054:0", "aida:1054:3"]);
      expect(dots.find((dot) => dot.hasAttribute("data-selected"))).toHaveAttribute("data-occurrence", "aida:1054:0");
      fireEvent.click(dots.find((dot) => !dot.hasAttribute("data-selected"))!);
      expect(onSelect).toHaveBeenCalledWith("aida:1054:3");
      // A problem filter counts only those mentions: one of the two here has a disagreeing source.
      await userEvent.click(within(screen.getByRole("group", { name: "Show" })).getByRole("button", { name: /Sources disagree/ }));
      expect(open()).toHaveAttribute("data-weight", "1");
      expect(screen.getByTestId("map-legend")).toHaveTextContent("disagree");
      expect(screen.getByTestId("map-about")).toHaveTextContent("Labels, references and outcomes are not used to place mentions");
    });

    it("gives each row one number and one bar: length for its mentions, a coloured start for the problem in view, with a legend", async () => {
      mockPlannerApi("england", plans.wallStreetSaved, plans.wallStreetSaved);
      renderGoverned(<GovernanceOverview />, "england", "aida:1054:0");
      const row = await screen.findByTestId("population-england");
      expect(within(row).getByTestId("item-issue-disputed")).toBeInTheDocument();
      expect(within(screen.getByTestId("population-washington")).queryByTestId("item-issue-disputed")).toBeNull(); // nothing to compare with
      expect(screen.getByTestId("queue-legend")).toHaveTextContent(/mentions.*disagree/);
    });

    it("narrows the queue to a clicked hexagon, highlights the open item's mentions there, and clears", async () => {
      mockPlannerApi("england", plans.wallStreetSaved, plans.wallStreetSaved);
      vi.spyOn(referencePlanApi, "contextMap").mockResolvedValue(map);
      function Probe() {
        const governance = useGovernance();
        return <span data-testid="probe">{governance?.highlight?.ids.join(",") ?? ""}</span>;
      }
      renderGoverned(<><Probe /><GovernanceOverview /></>, "england", "aida:1054:0");
      await screen.findByTestId("context-hexmap");
      fireEvent.click(screen.getAllByTestId("map-hex").find((hex) => hex.getAttribute("data-open"))!); // d3-zoom needs a real window for mousedown
      await screen.findByTestId("map-clear-area");
      expect(screen.getAllByTestId(/^population-/).map((item) => item.getAttribute("data-testid"))).toEqual(["population-england"]);
      expect(screen.getByTestId("probe")).toHaveTextContent("aida:1054:0,aida:1054:3");
      await userEvent.click(screen.getByTestId("map-clear-area"));
      expect(screen.getAllByTestId(/^population-/).length).toBe(dataset.cases.length);
      expect(screen.getByTestId("probe")).toHaveTextContent("");
    });

    it("keeps only listed items in colour when the queue is filtered, and marks reviewed items", async () => {
      mockPlannerApi("england", plans.wallStreetSaved, plans.wallStreetSaved);
      vi.spyOn(referencePlanApi, "contextMap").mockResolvedValue(map);
      vi.spyOn(referencePlanApi, "cases").mockResolvedValue(caseSummaries().map((item) => (item.id === "osce" ? { ...item, decision_count: 1 } : item)));
      renderGoverned(<GovernanceOverview />, "england", "aida:1054:0");
      await screen.findByTestId("context-hexmap");
      expect(within(screen.getByTestId("population-osce")).getByTestId("item-reviewed")).toHaveAccessibleName("1 saved decision");
      await userEvent.click(screen.getByTestId("queue-search"));
      await userEvent.type(screen.getByRole("searchbox", { name: "Search review items" }), "osce");
      expect(screen.getAllByTestId("map-hex").map((hex) => hex.getAttribute("data-count"))).toEqual(["1"]);
    });
  });

  describe("Dataset menu", () => {
    const table = (key: RealDatasetSummary["key"], name: string, available = true) =>
      ({ key, name, available, unavailable_reason: available ? null : "not ingested", scope_label: "", dataset_id: key, table_count: 1, annotation_case_count: 1,
        annotation_types: ["CEA"], prediction_source: "model", provenance: {} }) as unknown as RealDatasetSummary;

    // A research text dataset, and the hand-picked AIDA stress tests (`dataset`), a development fixture (decision 302).
    const research = { ...dataset, id: "aida-conll-yago", name: "AIDA CoNLL-YAGO" };
    const mammotabFixture = { ...dataset, id: "mammotab", name: "MAmmoTab", modality: "table" as const, cases: [] };
    const biodivtab = { ...dataset, id: "biodivtab-r3", name: "BioDivTab", split: "SemTab 2021 R3", modality: "table" as const, cases: [] };
    const bar = (activeTextDataset: string | null, onText = vi.fn()) => render(
      <AppBar showDatasetSelector datasets={[table("mammotab25", "MAmmoTab25"), table("biodivtab", "BioDivTab", false)]} datasetKey="mammotab25"
        onDatasetChange={vi.fn()} textDatasets={[research, dataset, mammotabFixture, biodivtab]} activeTextDataset={activeTextDataset} onTextDatasetChange={onText}
        reviewMention="" taskTitle="" undoDisabled onUndo={vi.fn()} revertDisabled onRevert={vi.fn()} historyDisabled onOpenHistory={vi.fn()} />);

    it("groups text and table datasets, hides development fixtures, and disables unavailable ones", async () => {
      const onText = vi.fn();
      bar(research.id, onText);
      const user = userEvent.setup();
      expect(screen.getByRole("combobox")).toHaveTextContent(`${research.name} · dev`);
      await user.click(screen.getByRole("combobox"));
      const list = screen.getByRole("listbox");
      const items = [...list.querySelectorAll("li")].map((li) => li.textContent);
      expect(items.indexOf("Text datasets")).toBeLessThan(items.indexOf(`${research.name} · dev`));
      // BioDivTab, a table dataset of the governed planner, is listed with the table datasets.
      expect(items.indexOf("Table datasets")).toBeLessThan(items.indexOf("BioDivTab · SemTab 2021 R3"));
      expect(items.indexOf("BioDivTab · SemTab 2021 R3")).toBeLessThan(items.indexOf("Legacy table workspace (machine boundary)"));
      expect(within(list).getByRole("option", { name: /^BioDivTab · unavailable/ })).toHaveAttribute("aria-disabled", "true");
      // MAmmoTab / MAmmoTab25 are development fixtures: not offered while another dataset is open.
      expect(within(list).queryByRole("option", { name: /MAmmoTab/ })).toBeNull();
      expect(within(list).queryByRole("option", { name: new RegExp(dataset.name) })).toBeNull();
      expect(within(list).queryByText(/population/i)).toBeNull();
      await user.click(within(list).getByRole("option", { name: `${research.name} · dev` }));
      expect(onText).not.toHaveBeenCalled(); // already active: nothing to switch
    });

    it("names an open development fixture as such, so its route keeps working", async () => {
      bar("mammotab");
      await userEvent.setup().click(screen.getByRole("combobox"));
      const list = screen.getByRole("listbox");
      expect(within(list).getByText("Development fixture (open)")).toBeInTheDocument();
      expect(within(list).getByRole("option", { name: /^MAmmoTab · .* · development fixture$/ })).toHaveAttribute("aria-selected", "true");
      expect(within(list).queryByRole("option", { name: /MAmmoTab25/ })).toBeNull();
    });
  });
});

describe("OpportunityExplorer", () => {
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
});

describe("MentionHexMap", () => {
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
});
