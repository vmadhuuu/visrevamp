import { ThemeProvider } from "@mui/material";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { theme } from "../../styles/theme";
import type { AnnotationCase } from "../../types";
import { TableContextView } from "./TableContextView";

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
