import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../../services/api";
import type { AnnotationCase } from "../../types";
import { EntityDiagnosisView } from "./EntityDiagnosisView";

const current = { entity_id: "Q25326", uri: "https://www.wikidata.org/wiki/Q25326", label: "Mollusca", description: "phylum of animals", kg_source: "Wikidata", aliases: [], types: ["taxon"], evidence: {} };
const alternative = { entity_id: "Q130914", uri: "https://www.wikidata.org/wiki/Q130914", label: "Actinobacteria", description: "phylum of bacteria", kg_source: "Wikidata", aliases: [], types: ["taxon"], evidence: {} };
const item: AnnotationCase = {
  annotation_id: "bio-cell-1", dataset_id: "biodivtab", table_id: "biodivtab:T1", row_index: 3, column_index: 1,
  surface_value: "Actinobacteria", current_predicted_entity: current, candidate_entities: [current, alternative],
  row_context: { values: ["Bacteria", "Actinobacteria", "2019"] }, column_context: { header: "phylum" }, table_context: { headers: ["kingdom", "phylum", "year"] },
  risk_signals: {}, related_case_ids: [], region_ids: [], review_status: "unreviewed", dataset_metadata: {},
};

function renderView(onCorrection = vi.fn(), candidates = item.candidate_entities, onSourceFocus = vi.fn()) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  const view = (next: AnnotationCase) => <QueryClientProvider client={client}><EntityDiagnosisView item={next} correction={null} readOnly={false} onCorrection={onCorrection} onSourceFocus={onSourceFocus} /></QueryClientProvider>;
  const { rerender } = render(view({ ...item, candidate_entities: candidates }));
  return { onCorrection, onSourceFocus, show: (next: AnnotationCase) => rerender(view(next)) };
}

const workspace = { summary_status: { headline: "Bacteria or mollusc?", sufficiency: "narrows" as const, remaining: 1, total: 2, readiness: "narrowed" as const, excluded_by_fact: 1, excluded_by_interpretation: 0, records: 2, lookups: 0 },
  evidence_used: [{ id: "e0", kind: "row_fact" as const, label: "kingdom", value: "Bacteria", detail: "the kingdom of this taxon", columns: [0] }],
  candidate_effect: [], next_step: { kind: "inspect_cells" as const, label: "Inspect the cited cells", columns: [0, 1] }, challengeable_claim: "The kingdom cell decides the phylum." };
const question = (headline = "Bacteria or mollusc?") => ({ id: "check-1", headline, why: "The kingdom differs.", kind: "existing_evidence" as const, verification: "in_table" as const,
  source_facts: [{ column: 0, relevance: "the kingdom of this taxon" }], source_indices: [0], relation: "kingdom of", relation_subject: 0, candidate_ids: ["Q25326", "Q130914"],
  missing_information: null, inspection: { kind: "row_cells" as const, target: "the kingdom cell" }, candidate_clues: [],
  workspace: { ...workspace, summary_status: { ...workspace.summary_status, headline } } });
const answer = (headline?: string) => ({ annotation_id: item.annotation_id, evidence_version: "v1", mode: "ai" as const, questions: [question(headline)], rejected: 0 });

afterEach(() => vi.restoreAllMocks());

describe("entity diagnosis: one workspace", () => {
  it("shows the recorded checks at once and asks the lens only after the case settles", async () => {
    let resolve!: (value: ReturnType<typeof answer>) => void;
    const request = vi.spyOn(api, "evidenceQuestions").mockReturnValue(new Promise(done => { resolve = done; }));
    renderView();
    const canvas = screen.getByTestId("candidate-partition");
    expect(within(canvas).getByRole("table", { name: "Competing interpretations" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Investigating");
    expect(screen.getByLabelText("Evidence status")).toHaveTextContent("Recorded checks shown while the AI investigates.");
    expect(screen.getByLabelText("Evidence status").querySelector(".fork-open-icon-loading")).toBeInTheDocument();
    expect(screen.queryByText("Insufficient evidence")).not.toBeInTheDocument();
    expect(request).not.toHaveBeenCalled();
    await waitFor(() => expect(request).toHaveBeenCalledTimes(1));
    // Decisions never wait for the AI.
    expect(screen.getByRole("button", { name: "Keep current" })).toBeEnabled();
    resolve(answer());
    expect(await screen.findByRole("button", { name: "Bacteria or mollusc?" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Question this check" })).toBeInTheDocument();
  });

  it("relates the recorded checks to the candidates before the AI answers", () => {
    vi.spyOn(api, "evidenceQuestions").mockReturnValue(new Promise(() => undefined));
    renderView();
    const fork = screen.getByRole("table", { name: "Competing interpretations" });
    expect(within(fork).getByRole("button", { name: "Name → Actinobacteria: Agrees" })).toBeInTheDocument();
    expect(within(fork).getByRole("button", { name: "Name → Mollusca: No evidence" })).toBeInTheDocument();
  });

  it("inspects a candidate without teaching; the separate action still commits", async () => {
    vi.spyOn(api, "evidenceQuestions").mockReturnValue(new Promise(() => undefined));
    const { onCorrection } = renderView();
    await userEvent.click(screen.getByRole("button", { name: "Actinobacteria, not ruled out · not verified" }));
    expect(onCorrection).not.toHaveBeenCalled();
    expect(screen.getByLabelText("Annotation decision")).toHaveTextContent("phylum of bacteria");
    await userEvent.click(screen.getByRole("button", { name: "Use this entity" }));
    expect(onCorrection).toHaveBeenCalledWith("replace", alternative, "candidate");
  });

  it("keeps a single candidate unconfirmed and Search available", () => {
    vi.spyOn(api, "evidenceQuestions").mockReturnValue(new Promise(() => undefined));
    renderView(vi.fn(), [current]);
    expect(screen.getByText(/One stored candidate; still unverified/)).toHaveTextContent("Checking for alternatives.");
    expect(screen.getByRole("button", { name: "Use this entity" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Search" })).toBeEnabled();
  });

  it("falls back to the recorded checks when the lens fails, and Retry asks again", async () => {
    const request = vi.spyOn(api, "evidenceQuestions").mockRejectedValueOnce(new Error("provider down"));
    renderView();
    expect(await screen.findByRole("button", { name: "Retry" }, { timeout: 3000 })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("AI unavailable");
    expect(screen.queryByText("Insufficient evidence")).not.toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Competing interpretations" })).toBeInTheDocument();
    request.mockResolvedValueOnce(answer());
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByRole("button", { name: "Bacteria or mollusc?" })).toBeInTheDocument();
    expect(request).toHaveBeenCalledTimes(2);
  });

  it("never shows another case's result, and returning to a case reuses its cached result", async () => {
    const request = vi.spyOn(api, "evidenceQuestions").mockImplementation(async body => answer(`Question for ${body.annotation_id}?`));
    const { show } = renderView();
    expect(await screen.findByRole("button", { name: "Question for bio-cell-1?" }, { timeout: 3000 })).toBeInTheDocument();
    const other = { ...item, annotation_id: "bio-cell-2", surface_value: "Mollusca" };
    show(other);
    expect(screen.queryByRole("button", { name: "Question for bio-cell-1?" })).not.toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Question for bio-cell-2?" }, { timeout: 3000 })).toBeInTheDocument();
    show(item);
    expect(await screen.findByRole("button", { name: "Question for bio-cell-1?" })).toBeInTheDocument();
    expect(request).toHaveBeenCalledTimes(2);
  });

  it("does not ask for a case the reviewer only passes through", async () => {
    const request = vi.spyOn(api, "evidenceQuestions").mockReturnValue(new Promise(() => undefined));
    const { show } = renderView();
    show({ ...item, annotation_id: "bio-cell-2" });
    show({ ...item, annotation_id: "bio-cell-3" });
    await waitFor(() => expect(request).toHaveBeenCalledTimes(1));
    expect(request.mock.calls[0][0].annotation_id).toBe("bio-cell-3");
  });
});
