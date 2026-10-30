import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../../services/api";
import type { AnnotationCase, EvidenceQuestion, EvidenceQuestionResponse, LensWorkspace, LinkedCellContext } from "../../types";
import { AiEvidenceDetective } from "./AiEvidenceDetective";
import { partitionCandidates } from "./logic/entityPartition";

const entity = (id: string, label: string, description: string) => ({ entity_id: id, label, description, aliases: [], types: [], evidence: {}, kg_source: "Wikidata" });
const j2: AnnotationCase = { annotation_id: "recorded:J2", dataset_id: "recorded", table_id: "recorded", row_index: 3, column_index: 2, surface_value: "J2 League",
  current_predicted_entity: entity("Q1", "J2 League", "football league"),
  candidate_entities: [entity("Q1", "J2 League", "football league"), entity("Q21", "2021 J2 League", "23rd season"), entity("Q18", "2018 J2 League", "20th season"), entity("Qn", "J2", "a node package")],
  row_context: { values: ["2001", "Ventforet Kofu", "J2 League"] }, column_context: {}, table_context: { headers: ["Season", "Club", ""] },
  risk_signals: {}, related_case_ids: [], region_ids: [], review_status: "flagged", dataset_metadata: {} };

const end = (overrides: Partial<NonNullable<LensWorkspace["relationships"]>[number]["left"]>) => ({ source: "row_cell" as const, label: "", value: "", column: null, entity_id: null, entity_label: "", ...overrides });
const effect = (overrides: Partial<LensWorkspace["candidate_effect"][number]>): LensWorkspace["candidate_effect"][number] => ({
  candidate_id: "x", label: "x", group: "plausible", status: "unresolved", chip: "", reason: "", evidence_ids: [], before: null, current: false, basis: "none", rule: "", relation_ids: [], ...overrides });
const workspace = (overrides: Partial<LensWorkspace> = {}): LensWorkspace => ({
  summary_status: { headline: "League or 2001 season?", sufficiency: "narrows", remaining: 2, total: 5, excluded_by_fact: 2, excluded_by_interpretation: 1, readiness: "narrowed", records: 4, lookups: 1 },
  evidence_used: [],
  candidate_effect: [
    effect({ candidate_id: "Q1", label: "J2 League", status: "supported", reason: "names the league", current: true, basis: "fact", rule: "Name check: match", relation_ids: ["r2"] }),
    effect({ candidate_id: "Q2001", label: "2001 J. League Division 2", group: "search_suggested", status: "supported", reason: "season dated 2001", basis: "fact", rule: "row 2001 = point in time 2001", relation_ids: ["r1"] }),
    effect({ candidate_id: "Q21", label: "2021 J2 League", group: "ruled_out", status: "contradicted", reason: "2021 season", basis: "fact", rule: "row 2001 ≠ point in time 2021", relation_ids: ["r0"] }),
    effect({ candidate_id: "Q18", label: "2018 J2 League", group: "ruled_out", status: "contradicted", reason: "2018 season", basis: "fact", rule: "row 2001 ≠ point in time 2018", relation_ids: ["r0"] }),
    effect({ candidate_id: "Qn", label: "J2", group: "ruled_out", status: "contradicted", reason: "a software package is not a league", basis: "interpretation", relation_ids: ["r3"] }),
  ],
  next_step: { kind: "compare_remaining", label: "Compare the 2 remaining", columns: [] },
  challengeable_claim: "Column 3 names the competition, not one season of it.",
  relationships: [
    { id: "r0", comparator: "differs", left: end({ label: "Season", value: "2001", column: 0 }), right: end({ source: "wikidata", label: "point in time" }),
      members: [{ candidate_id: "Q21", label: "2021 J2 League", value: "2021", status: "contradicted" }, { candidate_id: "Q18", label: "2018 J2 League", value: "2018", status: "contradicted" }] },
    { id: "r1", comparator: "equal", left: end({ label: "Season", value: "2001", column: 0 }), right: end({ source: "wikidata", label: "point in time" }),
      members: [{ candidate_id: "Q2001", label: "2001 J. League Division 2", value: "2001", status: "supported" }] },
    { id: "r2", comparator: "check_match", left: end({ source: "existing_check", label: "Name check", value: "J2 League" }), right: end({ source: "existing_check", label: "Name" }),
      members: [{ candidate_id: "Q1", label: "J2 League", value: "match", status: "supported" }] },
    { id: "r3", comparator: "reading", left: end({ label: "Column 3", value: "J2 League", column: 2 }), right: end({ source: "candidate_record", label: "description" }),
      members: [{ candidate_id: "Qn", label: "J2", value: "a node package", status: "contradicted" }] },
  ],
  ...overrides,
});
const question = (ws: LensWorkspace): EvidenceQuestion => ({ id: "check-1", headline: ws.summary_status.headline, why: "The row's season decides.", kind: "existing_evidence",
  source_facts: [{ column: 0, relevance: "the season" }], source_indices: [0], relation: "season of", relation_subject: 2, candidate_ids: ["Q1", "Q2001"], candidate_clues: [],
  missing_information: null, inspection: { kind: "remaining_candidates", target: "remaining" }, verification: "ready_to_decide", sufficiency: ws.summary_status.sufficiency,
  found_candidates: [{ id: "Q2001", label: "2001 J. League Division 2", description: "football league season", properties: {}, source: "Wikidata (live)" }], workspace: ws });

function renderLens(response: Partial<EvidenceQuestionResponse>, item = j2, linkedCells?: LinkedCellContext) {
  const onFocus = vi.fn(), onInspect = vi.fn();
  const request = vi.spyOn(api, "evidenceQuestions").mockResolvedValue({ annotation_id: item.annotation_id, evidence_version: "v1", mode: "ai", questions: [], rejected: 0, ...response });
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><AiEvidenceDetective item={item} candidates={partitionCandidates(item)} inspectedId={null} linkedCells={linkedCells} onInspect={onInspect} onFocus={onFocus} /></QueryClientProvider>);
  return { onFocus, onInspect, request };
}
// The recorded checks render at once; the AI's workspace replaces them once its headline appears.
const aiReady = (headline = "League or 2001 season?") => screen.findByRole("button", { name: headline }, { timeout: 3000 });

afterEach(() => vi.restoreAllMocks());

describe("Categorical evidence matrix", () => {
  it("keeps the source value at the root and picks meaningful stored contrasts for ABC, Ford and Saint-Maurice", () => {
    const abc = { ...j2, annotation_id: "recorded:ABC", column_index: 4, surface_value: "ABC", row_context: { values: ["1970", "James Brolin", "Dr. Steven Kiley", "Marcus Welby, M.D.", "ABC"] },
      table_context: { headers: ["Year", "Actor", "Role", "Program", "Network"] }, current_predicted_entity: entity("Q169889", "American Broadcasting Company", "American broadcast television network"),
      candidate_entities: [{ ...entity("Q169889", "American Broadcasting Company", "American broadcast television network"), aliases: ["ABC"] }, entity("Q1057802", "ABC", "node js"), { ...entity("Q781365", "Australian Broadcasting Corporation", "national public broadcaster of Australia"), aliases: ["ABC"] }] } satisfies AnnotationCase;
    const ford = { ...j2, annotation_id: "recorded:Ford", column_index: 3, surface_value: "Ford", row_context: { values: ["6", "Mark Martin", "Roush Racing", "Ford", "Valvoline"] },
      table_context: { headers: ["#", "Driver", "Team", "Column 4 · header unavailable", "Sponsor"] }, current_predicted_entity: entity("Q44294", "Ford Motor Company", "American automotive company"),
      candidate_entities: [entity("Q44294", "Ford Motor Company", "American automotive company"), entity("Q11247279", "Ford", "family name"), entity("Q20827633", "Ford", "car brand owned by Ford Motor Company")] } satisfies AnnotationCase;
    const saint = { ...j2, annotation_id: "recorded:Saint", column_index: 2, surface_value: "Saint-Maurice", row_context: { values: ["Georges-Isidore Delisle", "Liberal", "Saint-Maurice"] },
      table_context: { headers: ["Column 1 · header unavailable", "Name", "Party"] }, current_predicted_entity: entity("Q3462963", "Saint-Maurice", "former federal electoral district in Quebec"),
      candidate_entities: [entity("Q3462963", "Saint-Maurice", "former federal electoral district in Quebec"), entity("Q274327", "Saint-Maurice", "commune in Val-de-Marne, France")] } satisfies AnnotationCase;
    for (const [item, contrast] of [[abc, "Australian ABC"], [ford, "car brand"], [saint, "commune"]] as const) {
      const { unmount } = render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><AiEvidenceDetective item={item} candidates={partitionCandidates(item)} inspectedId={null} onInspect={vi.fn()} onFocus={vi.fn()} /></QueryClientProvider>);
      expect(screen.getByRole("table", { name: "Competing interpretations" })).toHaveTextContent(contrast);
      expect(screen.getByLabelText("Source context")).toHaveTextContent(item.surface_value);
      expect(screen.getByRole("group", { name: "Review question" })).toHaveTextContent(`Which entity does “${item.surface_value}” refer to?`);
      unmount();
    }
  });
  it("compares both interpretations on the same evidence dimensions, one glyph per cell", async () => {
    renderLens({ questions: [question(workspace())] });
    await aiReady();
    const prompt = screen.getByRole("group", { name: "AI investigative question" });
    expect(prompt).toHaveTextContent("League or 2001 season?");
    expect(prompt.querySelector(".inv-question-bubble")).not.toContainElement(within(prompt).getByLabelText("AI-drafted question"));
    const strips = screen.getByRole("table", { name: "Competing interpretations" });
    expect(within(strips).getByRole("button", { name: "J2 League, not ruled out · not verified" })).toHaveTextContent("J2 League");
    expect(within(strips).getByRole("button", { name: "2001 J. League Division 2, not ruled out · not verified" })).toHaveTextContent("2001 season");
    expect(within(strips).getAllByRole("columnheader").map(cell => cell.textContent)).toEqual(["Evidence", "J2 League", "2001 season"]);
    expect(within(strips).getAllByRole("rowheader").map(cell => cell.textContent)).toEqual(["Season year", "Name"]);
    expect(within(strips).getByRole("button", { name: "Season year → 2001 J. League Division 2: Agrees" })).toBeInTheDocument();
    // The season says nothing about the league itself: no evidence, not agreement and not a contradiction.
    expect(within(strips).getByRole("button", { name: "Season year → J2 League: No evidence" })).toBeInTheDocument();
    // The recorded name check and the AI's reading of the same cell are one dimension.
    expect(within(strips).getAllByRole("button", { name: /^Name → J2 League/ })).toHaveLength(1);
    expect(screen.queryByRole("tab")).not.toBeInTheDocument();
  });

  it("names dimensions by what they compare and keeps AI readings distinct and inspectable", async () => {
    const item = { ...j2, table_context: { headers: ["Season", "Program", ""] } };
    const ws = workspace({ relationships: [
      { id: "program", comparator: "names_this", left: end({ label: "Program", value: "Ventforet Kofu", column: 1 }), right: end({ source: "related_entity", label: "competition" }),
        members: [{ candidate_id: "Q2001", label: "2001 J. League Division 2", value: "2001 J. League Division 2", status: "supported" }] },
      { id: "name-reading", comparator: "reading", left: end({ label: "Column 3", value: "J2 League", column: 2 }), right: end({ source: "candidate_record", label: "description" }),
        members: [{ candidate_id: "Q1", label: "J2 League", value: "recurring league", status: "unresolved" }] },
    ] });
    renderLens({ questions: [question(ws)] }, item);
    await aiReady();
    const strips = screen.getByRole("table", { name: "Competing interpretations" });
    expect(within(strips).getByRole("button", { name: "Competition → 2001 J. League Division 2: Agrees" })).toBeInTheDocument();
    expect(within(strips).getByRole("button", { name: "Competition → J2 League: No evidence" })).toBeInTheDocument();
    await userEvent.click(within(strips).getByRole("button", { name: "Name → J2 League: AI reading" }));
    expect(screen.getByText("AI interpretation only; no rule verifies this pair")).toBeInTheDocument();
  });

  it("folds the excluded population into one line instead of a branch", async () => {
    renderLens({ questions: [question(workspace())] });
    await aiReady();
    const line = screen.getByRole("button", { name: "3 excluded candidates" });
    expect(line).toHaveTextContent("3 excluded");
    expect(within(screen.getByRole("table", { name: "Competing interpretations" })).queryByText(/excluded/)).not.toBeInTheDocument();
  });

  it("reveals the rule, values and identifiers of a selected finding", async () => {
    const { onFocus } = renderLens({ questions: [question(workspace())] });
    await aiReady();
    await userEvent.click(screen.getByRole("button", { name: "Season year → 2001 J. League Division 2: Agrees" }));
    expect(onFocus).toHaveBeenLastCalledWith([0], ["Q2001"]);
    expect(screen.getByText("Source year matches the candidate's dated property")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Q2001/ })).toHaveAttribute("href", "https://www.wikidata.org/wiki/Q2001");
    await userEvent.click(screen.getByRole("button", { name: "Season year → J2 League: No evidence" }));
    expect(screen.getByText(/Unknown: not agreement, not a contradiction/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Close details" }));
    expect(screen.queryByText(/Unknown: not agreement/)).not.toBeInTheDocument();
  });

  it("states competing interpretations without a verdict, and a dimension highlights its source in View 2", async () => {
    const { onFocus } = renderLens({ questions: [question(workspace())] });
    await aiReady();
    expect(screen.getByLabelText("AI assessment")).toHaveTextContent("Competing interpretations; neither is verified.");
    await userEvent.click(screen.getByRole("button", { name: "Season year" }));
    expect(onFocus).toHaveBeenLastCalledWith([0], ["Q21", "Q18", "Q2001"]);
  });

  it("shows a grounded preference as an advisory assessment and opens its exact evidence", async () => {
    const original = workspace();
    const named = { id: "r1", comparator: "names_this" as const, left: end({ label: "Club", value: "Ventforet Kofu", column: 1 }),
      right: end({ source: "related_entity", label: "competition", entity_id: "Q999", entity_label: "Ventforet Kofu" }),
      members: [{ candidate_id: "Q2001", label: "2001 J. League Division 2", value: "2001 J. League Division 2", status: "supported" as const }] };
    const ws = workspace({ relationships: [original.relationships![0], named, ...original.relationships!.slice(2)],
      assessment: { outcome: "favors", favored_candidate_id: "Q2001", relation_ids: ["r1"], assumption: "The Club cell names a participant in this edition." } });
    const { onFocus, onInspect } = renderLens({ questions: [question(ws)] });
    await aiReady();
    const assessment = screen.getByLabelText("AI assessment");
    expect(within(assessment).getByText("Evidence favors 2001 season", { selector: "strong" })).toBeInTheDocument();
    expect(assessment).toHaveTextContent("Assumption · The Club cell names a participant in this edition.");
    expect(screen.getByLabelText("Better supported by this AI assessment")).toBeInTheDocument();
    await userEvent.click(within(assessment).getByRole("button", { name: "competition" }));
    expect(onFocus).toHaveBeenLastCalledWith([1], ["Q2001"]);
    expect(screen.getByText("The retrieved fact names this candidate")).toBeInTheDocument();
    expect(onInspect).not.toHaveBeenCalled();
  });

  it("does not display an unsupported AI preference", async () => {
    const ws = workspace({ assessment: { outcome: "favors", favored_candidate_id: "Q2001", relation_ids: [], assumption: "" } });
    renderLens({ questions: [question(ws)] });
    await aiReady();
    expect(screen.getByLabelText("AI assessment")).toHaveTextContent("neither is verified");
    expect(screen.queryByText(/Evidence favors/)).not.toBeInTheDocument();
  });

  it("shows View 1's dominant existing link without treating its count as a verdict", async () => {
    const linkedCells = { observed_count: 12, total_count: 12, current_links: [
      { id: "Q1", label: "J2 League", count: 10 }, { id: "Q2001", label: "2001 J. League Division 2", count: 2 },
    ] };
    const { request } = renderLens({ questions: [question(workspace({ assessment: { outcome: "competing", favored_candidate_id: null, relation_ids: [], assumption: "The Season cell dates this row." } }))] }, j2, linkedCells);
    await aiReady();
    expect(screen.getByLabelText("AI assessment")).toHaveTextContent("Competing interpretations");
    expect(request.mock.calls[0][0]).toMatchObject({ linked_cells: { current_links: [
      { id: "Q1", label: "J2 League", count: 10 }, { id: "Q2001", label: "2001 J. League Division 2", count: 2 },
    ] } });
  });

  it("keeps a lone remaining candidate unverified", async () => {
    const ws = workspace();
    const lone = workspace({ candidate_effect: ws.candidate_effect.map(effect => effect.candidate_id === "Q2001" ? { ...effect, group: "ruled_out" as const, status: "contradicted" as const } : effect) });
    renderLens({ questions: [question(lone)] });
    await aiReady();
    expect(screen.getByLabelText("AI assessment")).toHaveTextContent("One candidate remains; still unverified.");
    expect(screen.getByRole("button", { name: "4 excluded candidates" })).toBeInTheDocument();
  });

  it("shows at most three evidence dimensions, the same for both candidates", async () => {
    const ws = workspace();
    const pair = (id: string, comparator: "equal" | "same_name" | "check_match", column: number | null, label: string, member: string) => ({ id, comparator,
      left: end({ source: column === null ? "neighbor_rows" as const : "row_cell" as const, label, value: "x", column }), right: end({ source: "wikidata" as const, label: `p${id}` }),
      members: [{ candidate_id: member, label: member, value: "x", status: "supported" as const }] });
    const wide = workspace({ relationships: [pair("a", "equal", 0, "Season", "Q2001"), pair("b", "same_name", 1, "Club", "Q1"), pair("c", "check_match", 2, "League", "Q1"), pair("d", "equal", null, "Adjacent rows", "Q2001"), ...ws.relationships!.slice(0, 1)] });
    renderLens({ questions: [question(wide)] });
    await aiReady();
    const strips = screen.getByRole("table", { name: "Competing interpretations" });
    expect(within(strips).getAllByRole("columnheader")).toHaveLength(3);
    expect(within(strips).getAllByRole("row")).toHaveLength(4);
  });

  it("lists exclusions on demand, and a disputed exclusion returns to consideration until undone", async () => {
    renderLens({ questions: [question(workspace())] });
    await aiReady();
    await userEvent.click(screen.getByRole("button", { name: "3 excluded candidates" }));
    await userEvent.click(screen.getByRole("button", { name: /2021 J2 League/ }));
    expect(screen.getByText("excluded by a checked fact")).toBeInTheDocument();
    expect(screen.getByText("row 2001 ≠ point in time 2021")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Dispute this exclusion" }));
    expect(screen.getByText("reinstated by you · not verified")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Restore the exclusion" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Undo reinstatements" }));
    expect(screen.getByRole("button", { name: "Dispute this exclusion" })).toBeInTheDocument();
  });

  it("offers a found entity for inspection; the reviewer still decides", async () => {
    const { onInspect } = renderLens({ questions: [question(workspace())] });
    await aiReady();
    await userEvent.click(screen.getByRole("button", { name: "2001 J. League Division 2, not ruled out · not verified" }));
    expect(onInspect).toHaveBeenCalledWith(expect.objectContaining({ entity_id: "Q2001", kg_source: "Wikidata (found by lookup)" }));
  });

  it("challenges the stated claim and asks for a different direction", async () => {
    const ws = workspace();
    const { request } = renderLens({ questions: [question(ws)] });
    await aiReady();
    await userEvent.click(screen.getByRole("button", { name: "Question this check" }));
    expect(screen.getByText(ws.challengeable_claim)).toBeInTheDocument();
    request.mockResolvedValueOnce({ annotation_id: j2.annotation_id, evidence_version: "v2", mode: "ai", rejected: 0, questions: [question(workspace({ summary_status: { ...ws.summary_status, headline: "Recurring league or edition?" } }))] });
    await userEvent.click(screen.getByRole("button", { name: "Not relevant" }));
    expect(await screen.findByRole("button", { name: "Recurring league or edition?" })).toBeInTheDocument();
  });

  it("states abstention without inventing a question", async () => {
    renderLens({ mode: "abstained", rejected: 1 });
    expect(await screen.findByText("No grounded AI question; recorded checks shown.", undefined, { timeout: 3000 })).toBeInTheDocument();
    // The recorded checks stay as the fork; no question is invented and nothing is excluded.
    expect(screen.queryByRole("button", { name: "Question this check" })).not.toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Competing interpretations" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /excluded candidates/ })).not.toBeInTheDocument();
  });

  it("does not present an unavailable AI response as an evidence finding", async () => {
    renderLens({ mode: "unavailable" });
    expect(await screen.findByRole("button", { name: "Retry" }, { timeout: 3000 })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("AI unavailable");
    expect(screen.getByLabelText("Evidence status")).toHaveTextContent("Recorded checks shown.");
  });

  it("shows an intentionally disabled AI as a quiet note, without Retry", async () => {
    for (const reason of ["policy", "not_configured"] as const) {
      renderLens({ mode: "unavailable", unavailable_reason: reason });
      expect(await screen.findByTestId("ai-off-note", {}, { timeout: 3000 })).toHaveTextContent(reason === "policy" ? "not sent to a provider" : "not configured");
      expect(screen.queryByRole("button", { name: "Retry" })).toBeNull();
      expect(screen.getByLabelText("Evidence status")).toHaveTextContent("Recorded checks shown.");
      cleanup();
    }
  });

  it("reports the validated boundary hypothesis for View 4 without showing another panel", async () => {
    const onHypothesis = vi.fn();
    const hypothesis = { column: 0, header: "Season", value: "2001", distinguishes: "season year", candidate_ids: ["Q2001"], why: "This row's Season dates the edition." };
    vi.spyOn(api, "evidenceQuestions").mockResolvedValue({ annotation_id: j2.annotation_id, evidence_version: "v1", mode: "ai", rejected: 0, questions: [{ ...question(workspace()), boundary_hypothesis: hypothesis }] });
    render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><AiEvidenceDetective item={j2} candidates={partitionCandidates(j2)} inspectedId={null} onInspect={vi.fn()} onFocus={vi.fn()} onHypothesis={onHypothesis} /></QueryClientProvider>);
    await aiReady();
    expect(onHypothesis).toHaveBeenLastCalledWith(hypothesis);
    expect(screen.queryByText(/This row's Season dates the edition/)).not.toBeInTheDocument();
  });
});
