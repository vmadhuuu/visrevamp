import { ThemeProvider } from "@mui/material";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { theme } from "../../styles/theme";
import type { AnnotationCase, RuntimeCandidate } from "../../types";
import { EntityCandidatesView } from "./EntityCandidatesView";

function candidate(id: string, label: string, rank: number, score: number): RuntimeCandidate {
  return {
    entity_id: id,
    uri: `https://www.wikidata.org/entity/${id}`,
    label,
    description: `${label} description`,
    kg_source: "Wikidata",
    aliases: [],
    types: [],
    evidence: { retrieval_rank: rank, retrieval_score: score },
  };
}

const candidates = [
  candidate("Q1", "Mercury planet", 1, 0.94),
  candidate("Q2", "Mercury element", 2, 0.82),
  candidate("Q3", "Mercury Records", 3, 0.61),
  candidate("Q4", "Mercury automobile", 4, 0.55),
  candidate("Q5", "Mercury mythology", 5, 0.49),
  candidate("Q6", "Mercury newspaper", 6, 0.42),
  candidate("Q7", "Mercury crater", 7, 0.36),
  candidate("Q8", "Mercury theatre", 8, 0.31),
  candidate("Q9", "Mercury spacecraft", 9, 0.24),
  candidate("Q10", "Mercury radio", 10, 0.18),
];

const item: AnnotationCase = {
  annotation_id: "case-1",
  dataset_id: "dataset-1",
  table_id: "table-1",
  row_index: 0,
  column_index: 0,
  surface_value: "Mercury",
  current_predicted_entity: candidates[0],
  candidate_entities: candidates,
  row_context: { headers: ["name", "class"], values: ["Mercury", "chemical element"] },
  column_context: { header: "name" },
  table_context: { caption: "Scientific entities" },
  risk_signals: { reason_codes: ["candidate_ambiguity"] },
  related_case_ids: [],
  region_ids: [],
  review_status: "flagged",
  dataset_metadata: {},
};

describe("entity candidate evidence comparator", () => {
  it("shows horizontally aligned diagnostic evidence and explicit entity decisions", async () => {
    const onCorrection = vi.fn();
    const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <ThemeProvider theme={theme}>
          <EntityCandidatesView
            item={item}
            state={{ membership: "deferred", teachingLabel: null }}
            onCorrection={onCorrection}
          />
        </ThemeProvider>
      </QueryClientProvider>,
    );

    expect(screen.getByTestId("candidate-evidence-comparator")).toBeInTheDocument();
    expect(screen.queryByText("Horizontal evidence comparison")).not.toBeInTheDocument();
    expect(screen.queryByText("Aligned diagnostic signals · not calibrated confidence")).not.toBeInTheDocument();
    expect(screen.queryByText("“Mercury”")).not.toBeInTheDocument();
    expect(screen.getByTestId("candidate-evidence-field")).toHaveAccessibleName(/name fit by row context/i);
    expect(screen.getByTestId("candidate-profile-glyph")).toHaveAccessibleName(/Mercury planet/);
    expect(screen.queryByTestId("candidate-name-bridge")).not.toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Candidate decisions" })).toBeInTheDocument();
    expect(screen.queryByText("Candidate decisions")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Search for another entity" })).toBeInTheDocument();
    expect(screen.getAllByRole("listitem")).toHaveLength(10);
    expect(screen.queryByText("10 available")).not.toBeInTheDocument();
    expect(screen.queryByText("inspect ≠ choose")).not.toBeInTheDocument();
    expect(screen.queryByText("Wikidata")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Choose candidate 2: Mercury element" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Keep current candidate 1: Mercury planet/ })).toBeInTheDocument();
    expect(screen.queryByTestId("candidate-detail-panel")).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Inspect candidate 2: Mercury element" }));
    expect(screen.getByTestId("candidate-profile-glyph")).toHaveAccessibleName(/Mercury element.*STORED 82/);
    expect(onCorrection).not.toHaveBeenCalled();
    await userEvent.hover(screen.getByLabelText("Candidate details for Mercury element"));
    expect(await screen.findByText("Mercury element description")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Choose candidate 2: Mercury element" }));
    expect(onCorrection).toHaveBeenCalledWith("replace", candidates[1], "candidate");
    expect(screen.queryByTestId("candidate-inspector")).not.toBeInTheDocument();
    onCorrection.mockClear();
    await userEvent.click(screen.getByRole("button", { name: "No matching entity (NIL)" }));
    expect(onCorrection).toHaveBeenCalledWith("nil", expect.objectContaining({ uri: "NIL" }), "nil");
    expect(screen.queryByRole("button", { name: "Need more evidence" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Search for another entity" }));
    expect(screen.getByRole("button", { name: "Back to candidates" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Back to candidates" }));
    expect(screen.getByTestId("candidate-evidence-comparator")).toBeInTheDocument();
    expect(screen.getByTestId("entity-candidates")).not.toHaveClass("overflow-y-auto");
  });

  it("shows an explicit empty state — not a blank panel — when retrieval cached no candidates", async () => {
    const onCorrection = vi.fn();
    const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
    const noCandidateItem: AnnotationCase = {
      ...item,
      current_predicted_entity: { entity_id: "Q1", uri: "https://www.wikidata.org/entity/Q1", label: "Mercury planet", kg_source: "Wikidata" },
      candidate_entities: [],
    };
    render(
      <QueryClientProvider client={client}>
        <ThemeProvider theme={theme}>
          <EntityCandidatesView
            item={noCandidateItem}
            state={{ membership: "deferred", teachingLabel: null }}
            onCorrection={onCorrection}
          />
        </ThemeProvider>
      </QueryClientProvider>,
    );

    expect(screen.getByTestId("candidate-evidence-comparator")).toBeInTheDocument();
    expect(screen.getByText("No cached candidates for this mention")).toBeInTheDocument();
    expect(screen.getByText(/Currently linked to/)).toHaveTextContent("Mercury planet");
    expect(screen.queryByRole("list", { name: "Candidate decisions" })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Keep current" }));
    expect(onCorrection).toHaveBeenCalledWith("keep", expect.objectContaining({ uri: "https://www.wikidata.org/entity/Q1" }), "current");

    onCorrection.mockClear();
    await userEvent.click(screen.getByRole("button", { name: "No matching entity (NIL)" }));
    expect(onCorrection).toHaveBeenCalledWith("nil", expect.objectContaining({ uri: "NIL" }), "nil");

    expect(screen.queryByRole("button", { name: "Need more evidence" })).not.toBeInTheDocument();
  });

  it("plots every candidate on the map even past the 10-row decisions list, with a fallback action for the rest", async () => {
    const onCorrection = vi.fn();
    const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
    const manyCandidates = [
      ...candidates,
      candidate("Q11", "Mercury insurance", 11, 0.12),
      candidate("Q12", "Mercury outboard motors", 12, 0.08),
    ];
    const wideItem: AnnotationCase = { ...item, candidate_entities: manyCandidates };
    render(
      <QueryClientProvider client={client}>
        <ThemeProvider theme={theme}>
          <EntityCandidatesView
            item={wideItem}
            state={{ membership: "deferred", teachingLabel: null }}
            onCorrection={onCorrection}
          />
        </ThemeProvider>
      </QueryClientProvider>,
    );

    // The decisions list still caps at 10 rows/buttons...
    expect(screen.getAllByRole("listitem")).toHaveLength(10);
    expect(screen.queryByText("12 available · top 10 here, rest on map")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Choose candidate 12:/ })).not.toBeInTheDocument();
    // ...but the map plots all 12 points, including the ones past that cutoff.
    expect(screen.getByRole("button", { name: "Inspect candidate 12: Mercury outboard motors" })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Inspect candidate 12: Mercury outboard motors" }));
    expect(screen.getByTestId("candidate-profile-glyph")).toHaveAccessibleName(/Mercury outboard motors/);
    // Since that candidate has no row in the decisions list, a fallback action appears next to
    // the focused profile so it can still be acted on.
    const chooseOffList = screen.getByRole("button", { name: "Choose #12" });
    await userEvent.click(chooseOffList);
    expect(onCorrection).toHaveBeenCalledWith("replace", manyCandidates[11], "candidate");
  });
  it("lists every candidate once with its evidence beside it in compact mode, current blue and only a clicked one pink; inspecting never chooses", async () => {
    const onCorrection = vi.fn();
    const onInspect = vi.fn();
    const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <ThemeProvider theme={theme}>
          <EntityCandidatesView compact item={item} state={{ membership: "deferred", teachingLabel: null }} onCorrection={onCorrection} onInspect={onInspect} />
        </ThemeProvider>
      </QueryClientProvider>,
    );

    expect(screen.queryByTestId("candidate-evidence-field")).not.toBeInTheDocument();
    const table = screen.getByTestId("candidate-evidence-table");
    // Opening a cell focuses its own link alone; no alternative is singled out until clicked.
    expect(table).toHaveAccessibleName(/^Evidence: Mercury planet \(current · focused\); row check none;.*retrieval 0\.94; 10 candidates/);
    expect(screen.getByTestId("candidate-evidence-summary")).toHaveTextContent("Row mentions “element” → Mercury element");
    // Each candidate appears once (no second list); colours follow roles.
    expect(screen.getAllByTestId(/^candidate-evidence-row-/)).toHaveLength(10);
    expect(screen.getAllByLabelText(/^Candidate details for /)).toHaveLength(10);
    // Each candidate shows its Wikidata description under its name, wrapped rather than cut off.
    expect(screen.getByTestId("candidate-description-1")).toHaveTextContent("Mercury planet description");
    expect(screen.getByTestId("candidate-description-1")).toHaveClass("whitespace-normal");
    expect(screen.getByTestId("candidate-evidence-row-1")).toHaveAttribute("data-role", "current");
    expect(screen.getByTestId("candidate-evidence-row-2")).toHaveAttribute("data-role", "rest");
    expect(screen.getByTestId("candidate-evidence-row-3")).toHaveAttribute("data-role", "rest");
    // Every candidate gets the same evidence ledger; a higher linker score is a longer segment.
    expect(screen.getAllByTestId(/^candidate-ledger-\d+$/)).toHaveLength(10);
    const length = (rank: number) => Number(screen.getByTestId(`ledger-score-${rank}`).getAttribute("data-width"));
    expect(length(1)).toBeGreaterThan(length(3));

    await userEvent.click(screen.getByLabelText("Candidate details for Mercury Records"));
    expect(onInspect).toHaveBeenCalledWith(candidates[2]);
    expect(table).toHaveAccessibleName(/Mercury planet \(current\) vs Mercury Records \(focused\);.*retrieval 0\.94 vs 0\.61/);
    expect(screen.getByTestId("candidate-evidence-row-3")).toHaveAttribute("data-role", "other");
    expect(onCorrection).not.toHaveBeenCalled();
    // Keep / Choose live in each candidate's own row.
    await userEvent.click(screen.getByRole("button", { name: "Choose candidate 2: Mercury element" }));
    expect(onCorrection).toHaveBeenCalledWith("replace", candidates[1], "candidate");
  });

  it("starts every newly selected cell on its own link, dropping the previous cell's focus", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
    const view = (cell: AnnotationCase) => (
      <QueryClientProvider client={client}>
        <ThemeProvider theme={theme}>
          <EntityCandidatesView compact item={cell} state={{ membership: "undecided", teachingLabel: null }} onCorrection={vi.fn()} />
        </ThemeProvider>
      </QueryClientProvider>
    );
    const { rerender } = render(view(item));
    await userEvent.click(screen.getByLabelText("Candidate details for Mercury Records"));
    expect(screen.getByTestId("candidate-evidence-row-3")).toHaveAttribute("data-role", "other");
    // Clicking another cell (e.g. in View 5) shows that cell's own link, with nothing compared.
    expect(screen.getByTestId("candidate-evidence-row-3")).toHaveAttribute("data-focused", "true");
    rerender(view({ ...item, annotation_id: "another-cell" }));
    expect(screen.getByTestId("candidate-evidence-row-1")).toHaveAttribute("data-role", "current");
    // The newly selected cell's own link carries the same focus outline a click would give.
    expect(screen.getByTestId("candidate-evidence-row-1")).toHaveAttribute("data-focused", "true");
    expect(screen.getByTestId("candidate-evidence-row-3")).not.toHaveAttribute("data-focused");
    expect(screen.getByTestId("candidate-evidence-row-3")).toHaveAttribute("data-role", "rest");
  });

  it("gives an uncached link its own ledger row and outlines NIL in a box", () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
    const view = (cell: AnnotationCase) => (
      <QueryClientProvider client={client}>
        <ThemeProvider theme={theme}>
          <EntityCandidatesView compact item={cell} state={{ membership: "undecided", teachingLabel: null }} onCorrection={vi.fn()} />
        </ThemeProvider>
      </QueryClientProvider>
    );
    const { rerender } = render(view({ ...item, current_predicted_entity: { entity_id: "Q3805121", uri: "http://www.wikidata.org/entity/Q3805121", label: "2003 J. League Division 2", description: "football league season", kg_source: "wikidata" } }));
    // A link the search never returned becomes a full ledger row after the search results: named,
    // described, tagged, focused, and kept like any other current link.
    const outside = screen.getByTestId("candidate-evidence-row-11");
    expect(outside).toHaveAttribute("data-role", "current");
    expect(outside).toHaveAttribute("data-focused", "true");
    expect(screen.getByTestId("candidate-description-11")).toHaveTextContent("football league season");
    expect(screen.getByTestId("candidate-not-in-search-11")).toHaveTextContent("linker's choice, not in search results");
    expect(screen.getByRole("button", { name: "Keep current candidate 11: 2003 J. League Division 2" })).toBeInTheDocument();
    expect(screen.queryByTestId("candidate-current-outside")).not.toBeInTheDocument();
    rerender(view({ ...item, annotation_id: "nil-cell", current_predicted_entity: { entity_id: "NIL", uri: "NIL", label: "NIL", kg_source: "none" } }));
    expect(screen.getByTestId("candidate-current-outside")).toHaveTextContent("NIL · no entity");
    expect(screen.queryByRole("button", { name: /^Keep current link/ })).not.toBeInTheDocument();
    // A cell whose link is a listed candidate has no extra row.
    rerender(view(item));
    expect(screen.queryByTestId("candidate-current-outside")).not.toBeInTheDocument();
  });

  it("shows what the other cells in the same table column are linked to", () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
    const link = (id: string, label: string) => ({ entity_id: id, uri: id, label, kg_source: "wikidata" });
    const cell = (id: string, column: number, entity: ReturnType<typeof link> | null, table = "mlb") => ({ ...item, annotation_id: id, table_id: table, column_index: column, current_predicted_entity: entity });
    const selected = cell("al-2007", 3, link("Q334634", "Los Angeles Dodgers"));
    const mention = [
      selected,
      cell("al-2005", 3, link("Q743309", "Los Angeles Angels")), cell("al-2008", 3, link("Q743309", "Los Angeles Angels")),
      cell("al-2009", 3, link("Q334634", "Los Angeles Dodgers")),
      cell("nl-2004", 6, link("Q334634", "Los Angeles Dodgers")), // other column: not a peer
      cell("concert", 3, link("Q65", "Los Angeles"), "tour"), // other table: not a peer
    ];
    render(
      <QueryClientProvider client={client}>
        <ThemeProvider theme={theme}>
          <EntityCandidatesView compact item={selected} state={{ membership: "undecided", teachingLabel: null }} onCorrection={vi.fn()} mentionCases={mention} />
        </ThemeProvider>
      </QueryClientProvider>,
    );
    expect(screen.getByTestId("candidate-column-peers")).toHaveTextContent("Same column of this table (col3, 3 other cells): Los Angeles Angels 2 · Los Angeles Dodgers 1");
  });

  it("draws one consistent evidence ledger for every candidate: support right of the axis, contradiction left, consensus from other cells", () => {
    const season = (label: string, score: number) => ({ ...candidates[0], entity_id: label, uri: label, label, aliases: [], description: "", evidence: { retrieval_method: "test", retrieval_score: score, cached: true } });
    const league = [season("J2 League", 1), season("2021 J2 League", 0.92), season("2018 J2 League", 0.84)];
    const link = (label: string) => ({ entity_id: label, uri: label, label, kg_source: "wikidata" });
    const row: AnnotationCase = { ...item, surface_value: "J2 League", row_context: { headers: ["season", "club", "league"], values: ["2001", "Ventforet Kofu", "J2 League"] }, current_predicted_entity: link("J2 League"), candidate_entities: league };
    // Four cells of this mention: three link to the league, one to the 2018 season.
    const mention = [row, { ...row, annotation_id: "m2" }, { ...row, annotation_id: "m3" }, { ...row, annotation_id: "m4", current_predicted_entity: link("2018 J2 League") }];
    const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <ThemeProvider theme={theme}>
          <EntityCandidatesView compact item={row} mentionCases={mention} state={{ membership: "deferred", teachingLabel: null }} onCorrection={vi.fn()} />
        </ThemeProvider>
      </QueryClientProvider>,
    );
    // A season the row contradicts carries evidence against it, written out under its name.
    expect(screen.getByTestId("candidate-ledger-2")).toHaveAttribute("data-against", "conflict");
    expect(screen.getByTestId("ledger-against-2")).toBeInTheDocument();
    // The red ledger segment says "contradicted"; no extra text is written under the name.
    expect(screen.getByTestId("ledger-against-2")).toBeInTheDocument();
    expect(screen.getByTestId("candidate-evidence-row-2")).not.toHaveTextContent("≠");
    expect(screen.getByTestId("candidate-ledger-1")).toHaveAttribute("data-against", "none");
    // Consensus: how many cells of this mention already link to each candidate.
    // The consensus count is in the bar's hover text, not written under every name.
    expect(screen.getByTestId("candidate-ledger-1").querySelector("title")?.textContent).toContain("Other cells: 3 of 4 cells");
    expect(screen.getByTestId("candidate-ledger-3").querySelector("title")?.textContent).toContain("Other cells: 1 of 4 cells");
    expect(screen.getByTestId("candidate-evidence-row-1")).not.toHaveTextContent("cells link here");
    expect(Number(screen.getByTestId("ledger-consensus-1").getAttribute("data-width"))).toBeGreaterThan(Number(screen.getByTestId("ledger-consensus-3").getAttribute("data-width")));
    // The net tick lands further right for the uncontradicted, widely used league.
    expect(Number(screen.getByTestId("candidate-ledger-1").getAttribute("data-net"))).toBeGreaterThan(Number(screen.getByTestId("candidate-ledger-2").getAttribute("data-net")));
  });
});
