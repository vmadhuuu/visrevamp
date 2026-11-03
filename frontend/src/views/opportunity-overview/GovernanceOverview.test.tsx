import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useEffect } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppBar } from "../../app/AppBar";
import { useGovernance } from "../../governance/context";
import { referencePlanApi } from "../../services/referencePlanApi";
import { caseSummaries, dataset, mockPlannerApi, plans, renderGoverned } from "../../test/referencePlanFixtures";
import type { RealDatasetSummary } from "../../types";
import { GovernanceOverview } from "./GovernanceOverview";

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
    expect(screen.getByTestId("dataset-strip")).toHaveTextContent(`${dataset.cases.length} precomputed items`);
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

describe("Dataset menu", () => {
  const table = (key: RealDatasetSummary["key"], name: string, available = true) =>
    ({ key, name, available, unavailable_reason: available ? null : "not ingested", scope_label: "", dataset_id: key, table_count: 1, annotation_case_count: 1,
      annotation_types: ["CEA"], prediction_source: "model", provenance: {} }) as unknown as RealDatasetSummary;

  it("lists real datasets, table and text, with the active one selected and unavailable ones disabled", async () => {
    const onText = vi.fn();
    render(<AppBar showDatasetSelector datasets={[table("mammotab25", "MAmmoTab25"), table("biodivtab", "BioDivTab", false)]} datasetKey="mammotab25"
      onDatasetChange={vi.fn()} textDatasets={[dataset]} activeTextDataset={dataset.id} onTextDatasetChange={onText}
      reviewMention="" taskTitle="" undoDisabled onUndo={vi.fn()} revertDisabled onRevert={vi.fn()} historyDisabled onOpenHistory={vi.fn()} />);
    const user = userEvent.setup();
    expect(screen.getByRole("combobox")).toHaveTextContent(`${dataset.name} · dev`);
    await user.click(screen.getByRole("combobox"));
    const list = screen.getByRole("listbox");
    expect(within(list).getByText("Table datasets")).toBeInTheDocument();
    expect(within(list).getByText("Text datasets · prototype")).toBeInTheDocument();
    expect(within(list).getByRole("option", { name: /BioDivTab · unavailable/ })).toHaveAttribute("aria-disabled", "true");
    expect(within(list).queryByText(/population/i)).toBeNull();
    await user.click(within(list).getByRole("option", { name: /MAmmoTab25/ }));
    await user.click(screen.getByRole("combobox"));
    await user.click(within(screen.getByRole("listbox")).getByRole("option", { name: `${dataset.name} · dev` }));
    expect(onText).not.toHaveBeenCalled(); // already active: nothing to switch
  });
});
