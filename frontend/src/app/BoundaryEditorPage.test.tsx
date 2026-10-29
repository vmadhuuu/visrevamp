import { ThemeProvider } from "@mui/material";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { theme } from "../styles/theme";
import { boundaryInferenceFixture } from "../test/boundaryInferenceFixture";
import type { BoundaryInteractionEvent, RepairBoundary } from "../types";
import { BoundaryEditorPage } from "./BoundaryEditorPage";
import { boundaryDevelopmentBoundary, boundaryDevelopmentRegion } from "../test/developmentFixture";

type BoundaryWrite = Pick<RepairBoundary, "natural_language_intent" | "proposed_correction" | "positive_example_ids" | "counterexample_ids" | "explicitly_included_ids" | "explicitly_excluded_ids" | "deferred_ids" | "explicitly_deferred_ids" | "contextual_conditions">;

function toBoundary(body: BoundaryWrite, version: number): RepairBoundary {
  const included = [...new Set(body.explicitly_included_ids)].sort();
  const excluded = [...new Set(body.explicitly_excluded_ids)].sort();
  const deferred = body.deferred_ids;
  const undecided = boundaryDevelopmentRegion.case_ids.filter((id) => !included.includes(id) && !excluded.includes(id) && !deferred.includes(id));
  return { id: "boundary-fixture", source_risk_region_id: boundaryDevelopmentRegion.id, ...body, deferred_ids: deferred, state_semantics_version: 2, membership: { included, excluded, deferred, undecided, ambiguous: [] }, boundary_version: version, created_at: "2026-08-16T00:00:00Z", updated_at: `2026-08-16T00:0${version}:00Z`, status: "draft", provenance_events: [] };
}

function installApi(existing: RepairBoundary | null = null, stale = false, withQuestion = false) {
  let serverBoundary = existing;
  const history = existing ? [structuredClone(existing)] : [];
  const interactions: BoundaryInteractionEvent[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url === `/api/risk-regions/${boundaryDevelopmentRegion.id}`) return Response.json(withQuestion ? { ...boundaryDevelopmentRegion, cases: boundaryDevelopmentRegion.cases.map(item => ({ ...item, candidate_entities: [...item.candidate_entities, { ...item.candidate_entities[0], entity_id: `${item.candidate_entities[0].entity_id}-alt`, uri: `${item.candidate_entities[0].uri}-alt`, label: `${item.candidate_entities[0].label} (namesake)`, description: "Second fixture candidate" }] })) } : boundaryDevelopmentRegion);
    if (url === "/api/evidence-questions" && init?.method === "POST") { const body = JSON.parse(String(init.body)); return Response.json({ annotation_id: body.annotation_id, evidence_version: "fixture-v1", mode: "ai", rejected: 0, questions: withQuestion ? [{ id: "check-1", headline: "Which context?", why: "Inspect the recorded context field.", kind: "existing_evidence", verification: "in_table", source_facts: [{ column: 1, relevance: "the recorded context" }], source_indices: [1], relation: "recorded with", relation_subject: 1, missing_information: null, inspection: { kind: "row_cells", target: "the context cell" }, candidate_clues: [], candidate_ids: body.candidates.slice(0, 2).map((candidate: { id: string }) => candidate.id), workspace: { summary_status: { headline: "Which context?", sufficiency: "not_distinguished", remaining: 2, total: 2, readiness: "not_narrowed", excluded_by_fact: 0, excluded_by_interpretation: 0, records: 0, lookups: 0 }, evidence_used: [{ id: "e0", kind: "row_fact", label: "context", value: "context", detail: "the recorded context", columns: [1] }], candidate_effect: [], next_step: { kind: "inspect_cells", label: "Inspect the cited cells", columns: [1] }, challengeable_claim: "The context cell decides it." } }] : [] }); }
    if (url === "/api/boundary-interaction-events") { const body = JSON.parse(String(init?.body)); interactions.push(body); return Response.json({ ...body, id: `i${interactions.length}`, received_at: body.timestamp }, { status: 201 }); }
    if (url === "/api/boundary-proposals" && init?.method === "POST") {
      const body = JSON.parse(String(init.body));
      return Response.json({ inference: boundaryInferenceFixture(boundaryDevelopmentRegion.case_ids, body), id: "proposal-ui-fixture", region_id: boundaryDevelopmentRegion.id, boundary_id: body.boundary_id, boundary_version: body.boundary_version, working_state_fingerprint: "ui-fixture", repair_action: body.repair_action,
        suggestions: boundaryDevelopmentRegion.case_ids.map((caseId) => ({ case_id: caseId, suggestion: "unresolved", positive_similarity: null, negative_similarity: null, margin: null, reason: "Test fixture: insufficient evidence", similarity_components: {} })),
        generated_from_positive_examples: body.positive_example_ids, generated_from_counterexamples: body.counterexample_ids, conditions_used: body.contextual_conditions, algorithm_version: "test-fixture", parameters: {}, generated_at: "2026-09-17T00:00:00Z" }, { status: 201 });
    }
    if (url.endsWith("/versions")) return Response.json(history);
    if (url.endsWith("/provenance")) return Response.json(history.map((item) => ({ id: `p${item.boundary_version}`, boundary_id: item.id, boundary_version: item.boundary_version, event_type: item.boundary_version === 1 ? "created" : "revised", actor: "fixture-reviewer", timestamp: item.updated_at, before_state: null, after_state: {}, reason: "Fixture event", metadata: {} })));
    if (url === "/api/repair-boundaries" && init?.method === "POST") { serverBoundary = toBoundary(JSON.parse(String(init.body)), 1); history.push(structuredClone(serverBoundary)); return Response.json(serverBoundary, { status: 201 }); }
    if (url.startsWith("/api/repair-boundaries/") && init?.method === "PATCH") {
      if (stale) { serverBoundary = { ...boundaryDevelopmentBoundary, boundary_version: 2, natural_language_intent: "A teammate saved a newer proposed action." }; history.push(structuredClone(serverBoundary)); return Response.json({ detail: "Stale boundary version 1; current version is 2" }, { status: 409 }); }
      const request = JSON.parse(String(init.body)); delete request.expected_version; serverBoundary = toBoundary(request, (serverBoundary?.boundary_version ?? 0) + 1); history.push(structuredClone(serverBoundary)); return Response.json(serverBoundary);
    }
    if (url.startsWith("/api/repair-boundaries/")) return serverBoundary ? Response.json(serverBoundary) : Response.json({ detail: "Not found" }, { status: 404 });
    return Response.json({ detail: "Unhandled" }, { status: 500 });
  });
  vi.stubGlobal("fetch", fetchMock);
  return { history, interactions, fetchMock, get boundary() { return serverBoundary; } };
}

function renderEditor() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={client}><ThemeProvider theme={theme}><BoundaryEditorPage /></ThemeProvider></QueryClientProvider>);
}

beforeEach(() => window.history.replaceState({}, "", `/boundary-editor?region=${boundaryDevelopmentRegion.id}`));

describe("coordinated repair workspace", () => {
  it("keeps opportunity, source, and graph accessible in one workspace", async () => {
    installApi();
    renderEditor();
    await screen.findByTestId("source-diagnosis");
    await screen.findByTestId("boundary-spectrum");
    expect(screen.queryByTestId("annotation-pattern-matrix")).not.toBeInTheDocument();
    expect(screen.queryByTestId("semantic-context-map")).not.toBeInTheDocument();
    expect(screen.queryByTestId("consequence-progress-panel")).not.toBeInTheDocument();
    expect(screen.getByTestId("source-context-table")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /1 Repair Opportunities/ })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /2 Table Context/ })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /3 Entity Diagnosis/ })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /4 Repair Boundary/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Expand graph|Restore/ })).not.toBeInTheDocument();
    expect(screen.getByTestId("source-context-table")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Inspect consequences" }));
    expect(screen.getByTestId("consequence-diff-panel")).toBeInTheDocument();
    expect(screen.getByTestId("boundary-spectrum")).toBeInTheDocument();
  });

  it("keeps teaching separate from authorization and saves a version", async () => {
    const server = installApi();
    renderEditor();
    await userEvent.click(await screen.findByRole("button", { name: "Keep current" }));
    await screen.findByTestId("boundary-spectrum");
    expect(screen.getByTestId("human-authorized-included")).toHaveTextContent("0");
    // The explicit correction records the seed as its initial supporting example.
    expect(screen.getByTestId("teaching-support-count")).toHaveTextContent("1");
    await userEvent.click(screen.getByRole("button", { name: "Include" }));
    expect(screen.getByTestId("human-authorized-included")).toHaveTextContent("1");
    expect(screen.getByTestId("teaching-support-count")).toHaveTextContent("1");
    await userEvent.click(screen.getByRole("button", { name: "Save boundary version" }));
    await waitFor(() => expect(server.boundary?.membership.included).toHaveLength(1));
    expect(server.boundary?.positive_example_ids).toHaveLength(1);
  });

  it("records the seed's correction as its initial supporting example through the proposal request", async () => {
    const server = installApi();
    renderEditor();
    await userEvent.click(await screen.findByRole("button", { name: "Keep current" }));
    const seedId = screen.getByTestId("entity-diagnosis").getAttribute("data-selected-case-id")!;
    const proposals = () => server.fetchMock.mock.calls
      .filter(([url, init]) => String(url) === "/api/boundary-proposals" && init?.method === "POST")
      .map(([, init]) => JSON.parse(String(init!.body)));
    await waitFor(() => expect(proposals().some((body) => body.positive_example_ids.includes(seedId))).toBe(true));
    const last = proposals().slice(-1)[0]!;
    expect(last.seed_annotation_id).toBe(seedId);
    expect(last.positive_example_ids).toEqual([seedId]);
    expect(last.counterexample_ids).toEqual([]);
    // Teaching never authorizes: nothing is included, excluded or deferred.
    expect(screen.getByTestId("human-authorized-included")).toHaveTextContent("0");
    expect(screen.getByTestId("human-authorized-excluded")).toHaveTextContent("0");
    expect(screen.getByTestId("human-authorized-deferred")).toHaveTextContent("0");
    expect(screen.getByTestId("seed-teaching-status")).toHaveTextContent("Seed · supporting example");
    await waitFor(() => expect(screen.getByTestId(`spectrum-case-${seedId}`)).toHaveAttribute("data-seed", "true"));
    expect(screen.getByTestId(`spectrum-case-${seedId}`)).toHaveAttribute("data-teaching", "positive_example");
    expect(screen.getByTestId("field-seed-marker")).toBeInTheDocument();
    const seedEvents = server.interactions.filter((event) => event.event_type === "positive_example_marked");
    expect(seedEvents).toHaveLength(1);
    expect(seedEvents[0].metadata).toMatchObject({ source: "seed_correction", automatic: true });
  });

  it("does not duplicate the seed judgment or override explicit decisions when the same correction is chosen again", async () => {
    const server = installApi();
    renderEditor();
    await userEvent.click(await screen.findByRole("button", { name: "Keep current" }));
    await screen.findByTestId("boundary-spectrum");
    await userEvent.click(screen.getByRole("button", { name: "Include" }));
    await userEvent.click(screen.getByRole("button", { name: "Keep current" }));
    await userEvent.click(screen.getByRole("button", { name: "Keep current" }));
    expect(screen.getByTestId("teaching-support-count")).toHaveTextContent("1");
    expect(screen.getByTestId("human-authorized-included")).toHaveTextContent("1");
    // A seed the reviewer unmarks stays unmarked when the same correction is chosen again.
    await userEvent.click(screen.getByRole("button", { name: "Use as supporting example" }));
    expect(screen.getByTestId("teaching-support-count")).toHaveTextContent("0");
    await userEvent.click(screen.getByRole("button", { name: "Keep current" }));
    expect(screen.getByTestId("teaching-support-count")).toHaveTextContent("0");
    expect(screen.getByTestId("human-authorized-included")).toHaveTextContent("1");
    expect(server.interactions.filter((event) => event.event_type === "positive_example_marked")).toHaveLength(1);
  });

  it("moves the seed support to a changed correction and can undo the reset decisions", async () => {
    installApi();
    renderEditor();
    await userEvent.click(await screen.findByRole("button", { name: "Keep current" }));
    await screen.findByTestId("boundary-spectrum");
    await userEvent.click(screen.getByRole("button", { name: "Include" }));
    await userEvent.click(screen.getByRole("button", { name: "No matching entity (NIL)" }));
    expect(screen.getByTestId("teaching-support-count")).toHaveTextContent("1");
    expect(screen.getByTestId("human-authorized-included")).toHaveTextContent("0");
    expect(screen.getByTestId("concrete-correction")).toHaveTextContent("NIL");
    await userEvent.click(screen.getByRole("button", { name: "Undo last unsaved decision" }));
    expect(screen.getByTestId("human-authorized-included")).toHaveTextContent("1");
    expect(screen.getByTestId("teaching-support-count")).toHaveTextContent("1");
  });

  it("switches the seed support when another cell's correction is chosen", async () => {
    installApi();
    renderEditor();
    await userEvent.click(await screen.findByRole("button", { name: "Keep current" }));
    const firstSeed = screen.getByTestId("entity-diagnosis").getAttribute("data-selected-case-id")!;
    fireEvent.click(await screen.findByTestId("spectrum-case-tough-artur"));
    expect(screen.getByTestId("seed-note")).toHaveTextContent("Choosing here makes this cell the new seed");
    await userEvent.click(screen.getByRole("button", { name: "Keep current" }));
    expect(screen.getByTestId("teaching-support-count")).toHaveTextContent("1");
    await waitFor(() => expect(screen.getByTestId("spectrum-case-tough-artur")).toHaveAttribute("data-teaching", "positive_example"));
    expect(screen.getByTestId(`spectrum-case-${firstSeed}`)).toHaveAttribute("data-teaching", "none");
  });

  it("opens and closes consequences without requesting inference or changing the boundary", async () => {
    const server = installApi();
    renderEditor();
    await userEvent.click(await screen.findByRole("button", { name: "Keep current" }));
    await screen.findByTestId("boundary-spectrum");
    await waitFor(() => expect(screen.getByTestId("boundary-inspection-panel")).toHaveAttribute("data-inference-key"));
    const proposalCalls = () => server.fetchMock.mock.calls.filter(([url]) => String(url) === "/api/boundary-proposals").length;
    const before = proposalCalls();
    const key = screen.getByTestId("boundary-inspection-panel").getAttribute("data-inference-key");
    const counts = () => ["included", "excluded", "deferred", "undecided"].map((name) => screen.getByTestId(`human-authorized-${name}`).textContent).join("|") + screen.getByTestId("teaching-support-count").textContent;
    const state = counts();
    for (let round = 0; round < 3; round += 1) {
      await userEvent.click(screen.getByRole("button", { name: "Inspect consequences" }));
      expect(screen.getByTestId("consequence-drawer")).toHaveAttribute("data-open", "true");
      await userEvent.click(screen.getByRole("button", { name: "Collapse" }));
      expect(screen.getByTestId("consequence-drawer")).toHaveAttribute("data-open", "false");
    }
    await new Promise((resolve) => setTimeout(resolve, 500));
    expect(proposalCalls()).toBe(before);
    expect(screen.getByTestId("boundary-inspection-panel")).toHaveAttribute("data-inference-key", key!);
    expect(counts()).toBe(state);
  });

  it("keeps proposals free of header conditions and authorizes nothing on its own", async () => {
    const server = installApi();
    renderEditor();
    await userEvent.click(await screen.findByRole("button", { name: "Keep current" }));
    await screen.findByTestId("boundary-spectrum");
    expect(screen.getByTestId("human-authorized-included")).toHaveTextContent("0");
    expect(server.fetchMock.mock.calls.filter(([url, init]) => String(url) === "/api/boundary-proposals" && init?.method === "POST").every(([, init]) => JSON.parse(String(init!.body)).contextual_conditions.length === 0)).toBe(true);
  });

  it("renders candidate partitions in View 3 while preserving provenance", async () => {
    installApi();
    renderEditor();
    await screen.findByTestId("candidate-partition");
    expect(screen.queryByTestId("evidence-comparison")).not.toBeInTheDocument();
    expect(screen.queryByTestId("candidate-evidence-comparator")).not.toBeInTheDocument();
    expect(screen.queryByTestId("candidate-evidence-field")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Source context")).toBeInTheDocument();
    expect(screen.getByTestId("candidate-partition")).toHaveTextContent("One stored candidate; still unverified");
    expect(screen.getByTestId("candidate-partition")).toHaveTextContent("Checking for alternatives");
    expect(screen.getByLabelText("Annotation decision")).toHaveTextContent("Current");
    await userEvent.click(screen.getByRole("button", { name: "Show provenance" }));
    expect(screen.getByTestId("entity-provenance")).toBeInTheDocument();
  });

  it("coordinates a selected graph cell with the source table", async () => {
    installApi();
    renderEditor();
    await screen.findByTestId("boundary-spectrum");
    await userEvent.click(screen.getByRole("button", { name: "Keep current" }));
    const target = await screen.findByTestId("spectrum-case-tough-artur");
    fireEvent.click(target);
    expect(screen.getByTestId("source-diagnosis")).toHaveTextContent("Artur Rasi-zadə");
    expect(screen.getByTestId("table-context")).toHaveTextContent("Artur Rasi-zadə");
  });

  it("starts the Enquiry Lens for the selected case and does not authorize a repair", async () => {
    const server = installApi(null, false, true);
    renderEditor();
    await screen.findByTestId("boundary-spectrum");
    // The workspace is View 3 itself: no activation step, and nothing in View 4.
    expect(within(screen.getByTestId("entity-diagnosis")).getByTestId("ai-evidence-detective")).toBeInTheDocument();
    expect(within(screen.getByTestId("repair-scope-region")).queryByRole("button", { name: "Open AI Evidence Detective" })).not.toBeInTheDocument();
    await userEvent.click(await screen.findByRole("button", { name: "Which context?" }));
    expect(screen.getByTestId("evidence-source-cell-1")).toHaveAttribute("data-evidence-focused", "true");
    expect(screen.queryByRole("tab")).not.toBeInTheDocument();
    expect(server.fetchMock.mock.calls.filter(([url]) => String(url) === "/api/evidence-questions")).toHaveLength(1);
    expect(screen.getByTestId("human-authorized-included")).toHaveTextContent("0");
  });
});
