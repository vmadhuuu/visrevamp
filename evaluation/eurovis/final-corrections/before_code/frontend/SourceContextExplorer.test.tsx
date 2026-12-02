import { screen, waitFor, within, render, fireEvent } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ThemeProvider } from "@mui/material";
import { cases, mockPlannerApi, plans, renderGoverned, stressPlans } from "../../test/referencePlanFixtures";
import { useGovernance } from "../../governance/context";
import { ReferenceEvidenceStrip, TableContextView, PhraseTree } from "./SourceContextExplorer";
import { theme } from "../../styles/theme";
import type { AnnotationCase } from "../../types";
import { currentLabel } from "../../governance/model";
import { referencePlanApi } from "../../services/referencePlanApi";

describe("ReferenceEvidenceStrip", () => {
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
});

describe("View 2 · Usages (decision 300)", () => {
  afterEach(() => vi.restoreAllMocks());

  it("a context clustergram: tree over label-blind order, entity strip, word streams and bars; only words written; picks highlight, dots select", async () => {
    mockPlannerApi("england", stressPlans.england.saved, stressPlans.england.saved);
    const ids = cases.england.occurrences.map((o) => o.id);
    const n = ids.length;
    // A caterpillar tree over the order, cut into two contiguous groups.
    const tree = ids.slice(1).map((_, k): [number, number, number] => [k === 0 ? 0 : n + k - 1, k + 1, 0.1 * (k + 1)]);
    vi.spyOn(referencePlanApi, "usages").mockResolvedValue({
      basis: "minilm", encoder: "test", missing: [], order: ids, tree, groups: ids.map((_, i) => (i < 2 ? 0 : 1)),
      words: [{ word: "football", members: ids.slice(0, 3) }, { word: "squad", members: ids.slice(1, 4) }, { word: "parliament", members: ids.slice(-2) }],
    });
    const onSelect = vi.fn();
    renderGoverned(<ReferenceEvidenceStrip />, "england", ids[0], onSelect);
    await userEvent.click(await screen.findByTestId("view2-tab-usages"));
    const map = await screen.findByTestId("usage-clustergram");
    expect(map).toHaveAttribute("data-rows", "3");
    expect(map).toHaveAttribute("data-groups", "2");
    // Visual only: the words are the only text drawn (names and sentences are on hover).
    expect([...map.querySelectorAll("text")].map((node) => node.textContent).sort()).toEqual(["football", "parliament", "squad"]);
    // One strip tick per mention, one tree merge fewer, one dot per mention around a word, a stream per row.
    expect(screen.getByTestId("usage-strip").querySelectorAll("rect")).toHaveLength(n);
    expect(screen.getByTestId("usage-tree").querySelectorAll("[data-testid^='usage-node-']")).toHaveLength(n - 1);
    expect(screen.getByTestId("usage-row-football").querySelectorAll("circle")).toHaveLength(3);
    expect(screen.getByTestId("usage-stream-football").querySelectorAll("path").length).toBeGreaterThan(0);
    // The bar segments of a word count its mentions by current entity.
    const segments = [...screen.getByTestId("usage-row-squad").querySelectorAll("[data-testid^='usage-bar-squad-']")];
    expect(segments.reduce((sum, node) => sum + Number(node.getAttribute("data-count")), 0)).toBe(3);
    fireEvent.click(screen.getByTestId("usage-word-football"));
    expect(await screen.findByTestId("tab-highlight")).toHaveTextContent("Highlighting 3: “football”");
    fireEvent.click(screen.getByTestId("usage-node-0"));
    expect(screen.getByTestId("tab-highlight")).toHaveTextContent("Highlighting 2: 2 similar contexts");
    fireEvent.click(segments[0]);
    expect(screen.getByTestId("tab-highlight")).toHaveTextContent(/“squad” · /);
    fireEvent.pointerEnter(screen.getByTestId(`usage-dot-squad-${ids[2]}`));
    expect(screen.getByTestId("usage-tooltip")).toHaveTextContent(cases.england.occurrences[2].surface);
    fireEvent.click(screen.getByTestId(`usage-dot-squad-${ids[2]}`));
    expect(onSelect).toHaveBeenCalledWith(ids[2]);
  });

  it("Usages V2: a semantic axis from the others' contexts to the selected entity's; words ranked along it; only words written; a word highlights, a dot selects", async () => {
    mockPlannerApi("england", stressPlans.england.saved, stressPlans.england.saved);
    const occurrences = cases.england.occurrences;
    const ids = occurrences.map((o) => o.id);
    const n = ids.length;
    const key = (i: number) => JSON.stringify(currentLabel(cases.england, occurrences[i]));
    // Contexts are alike within the current entities and unlike across them, so nothing crosses the boundary.
    const similarity = ids.map((_, i) => ids.map((_, j) => (i === j ? 1 : key(i) === key(j) ? 0.9 : 0.2)));
    const country = ids.filter((_, i) => key(i) === key(0)), team = ids.filter((_, i) => key(i) !== key(0));
    const tree = ids.slice(1).map((_, k): [number, number, number] => [k === 0 ? 0 : n + k - 1, k + 1, 0.1 * (k + 1)]);
    vi.spyOn(referencePlanApi, "usages").mockResolvedValue({
      basis: "minilm", encoder: "test", missing: [], order: ids, tree, groups: ids.map(() => 0), similarity,
      words: [{ word: "cricket", members: team.slice(0, 3) }, { word: "parliament", members: country.slice(0, 2) }],
    });
    const onSelect = vi.fn();
    renderGoverned(<ReferenceEvidenceStrip />, "england", ids[0], onSelect);
    await userEvent.click(await screen.findByTestId("view2-tab-usages2"));
    const axis = await screen.findByTestId("usage-axis");
    expect(axis).toHaveAttribute("data-mode", "contrast");
    expect(axis).toHaveAttribute("data-exceptions", "0");
    expect(screen.getByTestId("usage-axis-swarm").querySelectorAll("circle")).toHaveLength(n);
    // The selected entity's swarm sits right of every other mention's.
    const at = (id: string) => Number(screen.getByTestId(`usage-axis-dot-${id}`).getAttribute("cx"));
    expect(Math.min(...country.map(at))).toBeGreaterThan(Math.max(...team.map(at)));
    // Words ranked by where their mentions sit: the selected entity's word first; only words are written.
    const rows = [...axis.querySelectorAll("[data-testid^='usage-axis-row-']")].map((row) => row.getAttribute("data-testid")!.slice(15));
    expect(rows).toEqual(["parliament", "cricket"]);
    expect([...axis.querySelectorAll("text")].map((node) => node.textContent)).toEqual(["parliament", "cricket"]);
    fireEvent.click(screen.getByTestId("usage-axis-word-cricket"));
    expect(await screen.findByTestId("tab-highlight")).toHaveTextContent("Highlighting 3: “cricket”");
    fireEvent.pointerEnter(screen.getByTestId(`usage-axis-dot-${ids[1]}`));
    expect(screen.getByTestId("usage-tooltip")).toHaveTextContent(occurrences[1].surface);
    fireEvent.click(screen.getByTestId(`usage-axis-dot-${ids[1]}`));
    expect(onSelect).toHaveBeenCalledWith(ids[1]);
  });

  it("says why when a dataset has no contextual vectors", async () => {
    mockPlannerApi("england", stressPlans.england.saved, stressPlans.england.saved);
    vi.spyOn(referencePlanApi, "usages").mockResolvedValue({ basis: null, reason: "no cached MiniLM vectors for this dataset" });
    renderGoverned(<ReferenceEvidenceStrip />, "england", cases.england.occurrences[0].id);
    await userEvent.click(await screen.findByTestId("view2-tab-usages"));
    expect(await screen.findByTestId("usages-unavailable")).toHaveTextContent("no cached MiniLM vectors for this dataset");
  });
});

describe("TableContextView", () => {
  function record(id: string, values: string[], entity: string): AnnotationCase {
    return {
      annotation_id: id, dataset_id: "dataset", table_id: `table-${id}`, row_index: 4, column_index: 0,
      surface_value: values[0], current_predicted_entity: { entity_id: entity, uri: `kg:${entity}`, label: entity, kg_source: "Wikidata" },
      candidate_entities: [], row_context: { values, neighboring_rows: [["Before", "planet", "Solar System"], values, ["After", "planet", "Solar System"]], target_row_offset: 1 },
      column_context: {}, table_context: { headers: ["name", "kind", "place"] }, risk_signals: {}, related_case_ids: [], region_ids: [], review_status: "flagged", dataset_metadata: {},
    };
  }

  describe("compact table context comparison", () => {
    it("highlights the selected source fields without changing neighboring rows", () => {
      const focus = record("focus", ["Mercury", "planet", "Solar System"], "Mercury planet");
      render(<ThemeProvider theme={theme}><TableContextView item={focus} highlightedColumns={[1, 2]} /></ThemeProvider>);
      expect(screen.getByTestId("evidence-source-cell-1")).toHaveAttribute("data-evidence-focused", "true");
      expect(screen.getByTestId("evidence-source-cell-2")).toHaveAttribute("data-evidence-focused", "true");
      expect(screen.getByTestId("selected-source-cell")).not.toHaveAttribute("data-evidence-focused");
    });
    it("combines source neighbors with actionable related records and exact-match fingerprints", async () => {
      const focus = record("focus", ["Mercury", "planet", "Solar System"], "Mercury planet");
      const related = record("related", ["Mercury", "planet", "Solar System"], "Mercury planet");
      const onSelect = vi.fn();
      render(<ThemeProvider theme={theme}><TableContextView item={focus} relatedCases={[related]} onRelatedCaseSelect={onSelect} /></ThemeProvider>);

      expect(screen.getByTestId("table-context")).toHaveTextContent("row 4 · selected");
      expect(screen.getByTestId("table-context")).toHaveTextContent("row 3 · above");
      expect(screen.getByTestId("table-context")).toHaveTextContent("row 5 · below");
      // Rows from other tables sit under their own divider and name their own table and row.
      expect(screen.getByTestId("table-context-section-source")).toHaveTextContent("This table · table-focus");
      expect(screen.getByTestId("table-context-section-related")).toHaveTextContent("Same mention in other tables · 1");
      expect(screen.getByTestId("related-record-related")).toHaveTextContent("Table table-related · row 4");
      expect(screen.getByText("1 in other tables")).toBeInTheDocument();
      await userEvent.click(screen.getByRole("button", { name: /Inspect related record Mercury in table table-related row 4, linked to Mercury planet; same mention · same entity · 2 exact context fields/ }));
      expect(onSelect).toHaveBeenCalledWith("related");
    });

    it("shows two rows above and two below the selected row, in source order", () => {
      const focus = record("focus", ["Mercury", "planet", "Solar System"], "Mercury planet");
      focus.row_index = 10;
      focus.row_context = { values: focus.row_context.values, target_row_offset: 2, neighboring_rows: [["A", "x", "y"], ["B", "x", "y"], ["Mercury", "planet", "Solar System"], ["C", "x", "y"], ["D", "x", "y"]] };
      render(<ThemeProvider theme={theme}><TableContextView item={focus} /></ThemeProvider>);
      const labels = [...screen.getByTestId("source-context-table").querySelectorAll("tbody th[scope=row]")].map((cell) => cell.textContent);
      expect(labels).toEqual([
        "row 8 · abovesame table", "row 9 · abovesame table", "row 10 · selectedLinked to Mercury planet", "row 11 · belowsame table", "row 12 · belowsame table",
      ]);
    });

    it("fills the available width for short tables and retains every stored source column", () => {
      const focus = record("focus", ["Mercury", "planet", "Solar System", "Roman", "0.39", "88", "hot"], "Mercury planet");
      focus.table_context.headers = ["name", "kind", "place", "origin", "orbit", "days", "climate"];
      render(<ThemeProvider theme={theme}><TableContextView item={focus} /></ThemeProvider>);

      const table = screen.getByTestId("source-context-table");
      // The row column fits the fingerprint and its count (7 × 9 + 58 = 121px), then readable 112px columns.
      expect(table).toHaveStyle({ width: "100%", minWidth: "905px" });
      expect(screen.getByRole("columnheader", { name: "climate" })).toBeInTheDocument();
    });

    it("marks related records already linked to the inspected entity, without a change preview", () => {
      const focus = record("focus", ["Mercury", "planet", "Solar System"], "Mercury planet");
      const linked = record("linked", ["Mercury", "element", "Lab"], "Mercury element");
      const other = record("other", ["Mercury", "planet", "Solar System"], "Mercury planet");
      render(<ThemeProvider theme={theme}><TableContextView item={focus} relatedCases={[linked, other]} inspectedEntity={{ id: "kg:Mercury element", label: "Mercury element", chosen: false }} /></ThemeProvider>);

      expect(screen.queryByTestId("entity-change-preview")).not.toBeInTheDocument();
      expect(screen.getByTestId("related-record-linked")).toHaveAttribute("data-entity-linked", "true");
      expect(screen.getByTestId("related-entity-linked-linked")).toHaveAccessibleName("Already linked to Mercury element");
      expect(screen.queryByTestId("related-entity-linked-other")).not.toBeInTheDocument();
    });

    it("aligns tables with generic headers by position around the mention, and says when no other table has it", () => {
      const peru = (id: string, table: string, values: string[], column: number): AnnotationCase => ({ ...record(id, values, "Peru"),
        table_id: table, column_index: column, surface_value: "Peru", table_context: { headers: values.map((_, index) => `col${index}`) } });
      const focus = peru("a", "T1", ["Peru", "Ica", "Río Grande"], 0);
      const { unmount } = render(<ThemeProvider theme={theme}><TableContextView item={focus} relatedCases={[peru("b", "T2", ["Ole Olsen", "Peru", "Indiana"], 1)]} /></ThemeProvider>);
      // The other table's mention sits under this mention's column, its neighbour beside it.
      const row = screen.getByTestId("related-record-b");
      expect([...row.querySelectorAll("td")].map(cell => cell.textContent)).toEqual(["Peru", "Indiana", "—"]);
      expect(screen.getByTestId("table-context-related-exhausted")).toHaveTextContent("No other table in this dataset contains “Peru”.");
      unmount();
      render(<ThemeProvider theme={theme}><TableContextView item={focus} relatedCases={[]} /></ThemeProvider>);
      expect(screen.getByTestId("table-context-related-exhausted")).toHaveTextContent("“Peru” appears in no other table of this dataset.");
    });
  });
});

/**
 * View 2's phrase tree on a real population (AIDA "England": 22 different next words, so the root
 * folds branches into "+n more"): expanding shows every hidden branch, collapsing folds them again,
 * entries still select through onPick, and the keyboard works as the mouse does.
 */
describe("PhraseTree", () => {
  const england = cases.england;
  const firstLevel = () => [...document.querySelectorAll("[data-testid='phrase-node'][data-depth='1']")];
  const mentionsOf = (nodes: Element[]) => nodes.reduce((sum, node) => sum + Number(node.getAttribute("data-count")), 0);
  const rootFold = (kind: "expand" | "collapse") => document.querySelector(`[data-testid='phrase-${kind}'][data-of='root']`) as HTMLElement | null;

  describe("View 2 · phrase tree folding", () => {
    it("expands +n more to every hidden branch, keeps them selectable, and collapses again", async () => {
      const onPick = vi.fn();
      // The cricket desk's mentions are highlighted (as a View 1 pattern would do).
      const highlighted = new Set(england.occurrences.filter((o) => o.features.desk === "CRICKET").map((o) => o.id));
      const lit = () => [...document.querySelectorAll("[data-lit]")].map((node) => node.getAttribute("aria-label")).sort();
      render(<PhraseTree caseData={england} direction="after" legend={new Map()} highlighted={highlighted} onPick={onPick} />);
      const more = rootFold("expand")!;
      const hidden = Number(more.getAttribute("data-count"));
      const shown = firstLevel().length;
      const litBefore = lit();
      expect(litBefore.length).toBeGreaterThan(0);
      expect(more).toHaveAttribute("aria-expanded", "false");
      expect(mentionsOf(firstLevel()) + hidden).toBe(england.occurrences.length); // folded, not dropped
      await userEvent.click(more);
      expect(onPick).not.toHaveBeenCalled(); // expanding is not a selection
      expect(rootFold("expand")).toBeNull();
      expect(rootFold("collapse")).toHaveAttribute("aria-expanded", "true");
      expect(firstLevel().length).toBeGreaterThan(shown);
      expect(mentionsOf(firstLevel())).toBe(england.occurrences.length); // every mention now on a visible branch
      await userEvent.click(firstLevel()[firstLevel().length - 1] as HTMLElement);
      expect(onPick).toHaveBeenCalledTimes(1);
      fireEvent.keyDown(rootFold("collapse")!, { key: "Enter" });
      expect(rootFold("expand")).not.toBeNull();
      expect(firstLevel().length).toBe(shown);
      expect(lit()).toEqual(litBefore); // the highlight is kept through expanding and collapsing
    });
  });
});
