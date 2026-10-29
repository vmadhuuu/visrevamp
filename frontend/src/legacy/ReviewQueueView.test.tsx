import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { RepairOpportunity } from "../types";
import { ReviewQueueView } from "./ReviewQueueView";

function task(id: string, overrides: Partial<RepairOpportunity> = {}): RepairOpportunity {
  return {
    id, source_risk_region_id: `region-${id}`, dataset_id: "test", title: "Review fixture",
    problem_statement: "Review stored evidence", proposed_repair_action: "Inspect", assessment_prompt: "Inspect",
    readiness: "repair_ready", readiness_reasons: [], evidence_summary: {}, metadata: {},
    case_count: 24, table_count: 6, annotation_types: ["CEA"], pattern_count: 3, review_priority: 0.8,
    review_task_id: id, surface_mention: "Mercury", review_type: "Conflicting Recurring Link",
    case_ids: [], table_ids: [], occurrence_count: 24, context_group_count: 3, priority_score: 0.8,
    priority_components: { recurrence: 0.8 }, why_surfaced: "Stored occurrences link to two distinct entities.",
    created_at: "2026-01-01", updated_at: "2026-01-01",
    review_evidence: {
      total_count: 24, observed_count: 24,
      current_links: [{ id: "Q1", label: "Mercury planet", count: 18 }, { id: "Q2", label: "Mercury element", count: 6 }],
      candidates: [{ id: "Q2", label: "Mercury element" }, { id: "Q1", label: "Mercury planet" }],
      nil_count: 0, missing_prediction_count: 0, no_candidate_count: 0,
    },
    ...overrides,
  };
}

describe("review queue evidence matrix", () => {
  it("adds the majority link's description under the mention, and nothing when there is none", () => {
    const described = task("described", { review_evidence: { total_count: 5, observed_count: 5, current_links: [{ id: "Q1", label: "J2 League", description: "second level of association football in Japan", count: 5 }], candidates: [], nil_count: 0, missing_prediction_count: 0, no_candidate_count: 0 } });
    const unlinked = task("unlinked", { review_type: "Missing Candidate / NIL", review_evidence: { total_count: 5, observed_count: 5, current_links: [], candidates: [], nil_count: 5, missing_prediction_count: 0, no_candidate_count: 5 } });
    render(<ReviewQueueView opportunities={[described, unlinked]} selectedRegionId="region-none" onSelect={vi.fn()} />);
    expect(screen.getByTestId("mention-gloss-region-described")).toHaveTextContent(/^second level of association football in Japan$/);
    expect(screen.queryByTestId("mention-gloss-region-unlinked")).not.toBeInTheDocument();
  });

  it("shows the same three signals on every row, names the review type, and gives details on demand", async () => {
    const conflict = task("conflict");
    const ambiguous = task("ambiguous", { review_type: "Ambiguous Entity", priority_score: 0.7 });
    render(<ReviewQueueView opportunities={[ambiguous, conflict]} selectedRegionId="region-conflict" onSelect={vi.fn()} />);
    for (const id of ["conflict", "ambiguous"]) {
      const row = screen.getByTestId(`review-task-region-${id}`);
      expect(within(row).getByRole("img", { name: /Assigned entities: 2 entities across 24 linked cells/ })).toBeVisible();
      expect(within(row).getByRole("img", { name: /Candidates from a Wikidata search for this text: 2 found/ })).toBeVisible();
      expect(within(row).getByRole("img", { name: /Spread: 6 source tables\./ })).toBeVisible();
      // No column is framed by review type; the type is named on the title line instead.
      expect(row.querySelector("[data-primary]")).toBeNull();
      expect(row).toHaveTextContent(id === "conflict" ? "Conflict" : "Ambiguous");
      // No description is cached for this fixture's entities, so no line is added.
      expect(within(row).queryByTestId(`mention-gloss-region-${id}`)).not.toBeInTheDocument();
    }
    // The selected card has no "Inspect evidence" panel; the glyphs carry the evidence.
    expect(screen.queryByText("Inspect evidence")).not.toBeInTheDocument();
  });

  it("keeps NIL and gap counts in the details and marks partial records", async () => {
    const missing = task("missing", {
      review_type: "Missing Candidate / NIL",
      review_evidence: { total_count: 24, observed_count: 20, current_links: [], candidates: [], nil_count: 3, no_candidate_count: 20, missing_prediction_count: 17 },
    });
    render(<ReviewQueueView opportunities={[missing]} selectedRegionId="region-missing" onSelect={vi.fn()} />);
    const row = screen.getByTestId("review-task-region-missing");
    expect(within(row).queryByRole("img", { name: /Link and cache status/ })).not.toBeInTheDocument();
    expect(within(row).getByTitle("Evidence available for 20 of 24 cells")).toHaveTextContent("†");

  });

  it("sorts factual columns, preserves priority rank through filters and selects stable identities by keyboard", async () => {
    const onSelect = vi.fn();
    const conflict = task("conflict");
    const ambiguous = task("ambiguous", { review_type: "Ambiguous Entity", priority_score: 0.7, review_evidence: { ...conflict.review_evidence!, candidates: [...conflict.review_evidence!.candidates, {id: "Q3", label: "Newspaper"}] } });
    const blocked = task("blocked", { readiness: "not_repair_ready", priority_score: 1 });
    render(<ReviewQueueView opportunities={[blocked, ambiguous, conflict]} selectedRegionId="region-conflict" onSelect={onSelect} />);
    expect(screen.queryByTestId("review-task-region-blocked")).not.toBeInTheDocument();
    expect(screen.getAllByTestId(/^review-task-/)[0]).toHaveAttribute("data-testid", "review-task-region-conflict");
    await userEvent.click(screen.getByRole("button", { name: "Sort by most candidates" }));
    expect(screen.getAllByTestId(/^review-task-/)[0]).toHaveAttribute("data-testid", "review-task-region-ambiguous");
    await userEvent.click(screen.getByRole("button", { name: "Ambiguous Entity" }));
    expect(screen.getByText("Current task · outside filters")).toBeVisible();
    expect(screen.getByTestId("review-task-region-conflict")).toHaveAttribute("aria-pressed", "true");
    const row = screen.getByTestId("review-task-region-ambiguous");
    expect(within(row).getByLabelText("Priority rank 2")).toBeInTheDocument();
    row.focus();
    await userEvent.keyboard("{Enter}");
    expect(onSelect).toHaveBeenCalledTimes(1);
    expect(onSelect).toHaveBeenCalledWith("region-ambiguous");
    await userEvent.click(screen.getByRole("button", { name: "All review tasks" }));
    await userEvent.click(screen.getByRole("button", { name: "Sort by most tables" }));
    expect(screen.getByRole("button", { name: "Sort by most tables" })).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(screen.getByRole("button", { name: "Missing Candidate or NIL" }));
    expect(screen.getByText("No CEA review tasks match these filters.")).toBeVisible();
  });

  it("renders unknown marks for legacy evidence instead of inventing zero counts", async () => {
    const legacy = task("legacy", { review_evidence: undefined });
    render(<ReviewQueueView opportunities={[legacy]} selectedRegionId="region-legacy" onSelect={vi.fn()} />);
    expect(within(screen.getByTestId("review-task-region-legacy")).getAllByRole("img", {name: /evidence unavailable/})).toHaveLength(2);
    // Spread comes from the task itself, so it is still shown.
    expect(within(screen.getByTestId("review-task-region-legacy")).getByRole("img", { name: /Spread: 6 source tables/ })).toBeVisible();
    expect(screen.queryByText("0 found")).not.toBeInTheDocument();
    expect(screen.queryByText("Mercury planet")).not.toBeInTheDocument();
  });

  it("marks partial records and never invents counts for unavailable evidence", () => {
    const complete = task("complete");
    const partial = task("partial", { review_evidence: { ...complete.review_evidence!, total_count: 30 } });
    const unknown = task("unknown", { review_evidence: undefined });
    render(<ReviewQueueView opportunities={[complete, partial, unknown]} selectedRegionId="" onSelect={vi.fn()} />);
    expect(within(screen.getByTestId("review-task-region-complete")).queryByTitle(/Evidence available for/)).not.toBeInTheDocument();
    const partialRow = screen.getByTestId("review-task-region-partial");
    expect(within(partialRow).getByTitle("Evidence available for 24 of 30 cells")).toBeVisible();
    expect(within(screen.getByTestId("review-task-region-unknown")).queryByText("0 missing")).not.toBeInTheDocument();
  });

  it("counts candidate membership separately from the number of current assignments", async () => {
    const item = task("membership");
    item.review_evidence!.candidates = [
      { id: "Q1", label: "Mercury planet" }, { id: "Q3", label: "Newspaper" }, { id: "Q4", label: "Record label" },
    ];
    render(<ReviewQueueView opportunities={[item]} selectedRegionId="region-membership" onSelect={vi.fn()} />);
    const row = screen.getByTestId("review-task-region-membership");
    expect(within(row).getByText("2 entities")).toBeVisible();
    expect(within(row).getByText("3 found")).toBeVisible();
    expect(within(row).getByRole("img", { name: /1 linked by the annotator, 2 not used/ })).toBeVisible();

  });

  it("keeps cached counts and cap provenance without the visible cap marker or bottom axis", () => {
    const capped = task("capped");
    capped.review_evidence!.candidate_limit = 8;
    render(<ReviewQueueView opportunities={[capped]} selectedRegionId="" onSelect={vi.fn()} />);
    const row = screen.getByTestId("review-task-region-capped");
    expect(within(row).getByRole("img", { name: /2 found.*Loading limit: 8 per mention.*original candidate pool is unknown/ })).toBeVisible();
    expect(row.querySelector('[data-candidate-used="2"]')).toBeInTheDocument();
    expect(row.querySelector('[data-candidate-other="0"]')).toBeInTheDocument();
    expect(row.querySelector("[data-candidate-limit]")).not.toBeInTheDocument();
    const glyph = within(row).getByRole("img", { name: /Candidates from a Wikidata search/ });
    expect(glyph.querySelector("[stroke-dasharray]")).not.toBeInTheDocument();
    expect(glyph).not.toHaveTextContent("entities · cap");
    expect(within(glyph).queryByText("8", { selector: "text" })).not.toBeInTheDocument();
    expect(within(row).queryByText("8 found")).not.toBeInTheDocument();
  });

  it("selects zero, unknown and candidate-cache states independently and resets all discovery filters", async () => {
    const user = userEvent.setup();
    const present = task("present");
    const absent = task("absent", { review_evidence: { ...present.review_evidence!, candidates: [], no_candidate_count: 24 } });
    const unknown = task("unknown", { review_evidence: undefined });
    render(<ReviewQueueView opportunities={[present]} selectedRegionId="" onSelect={vi.fn()} exploration={{ scope: "eligible_mentions", scope_description: "Test pool", tasks: [present, absent, unknown] }} />);
    await user.click(screen.getByRole("button", { name: "Explore" }));
    await user.click(screen.getByRole("button", { name: "Unlinked cells: zero only (2 tasks)" }));
    expect(screen.getByText("2 of 3 tasks match")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Candidate cache none: 1 tasks" }));
    expect(screen.getByText("1 of 3 tasks match")).toBeVisible();
    expect(screen.getByTestId("review-task-region-absent")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Reset ranges" }));
    await user.click(screen.getByRole("button", { name: "Assignments differ: unknown only (1 tasks)" }));
    expect(screen.getByText("1 of 3 tasks match")).toBeVisible();
    expect(screen.getByTestId("review-task-region-unknown")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Reset ranges" }));
    expect(screen.getByText("3 of 3 tasks match")).toBeVisible();
  });
  it("brushes a larger pool with keyboard ranges, pins the current task and restores the curated list", async () => {
    const user = userEvent.setup();
    const curated = task("curated", { occurrence_count: 24 });
    const extra = task("extra", { occurrence_count: 90, priority_score: 0.7 });
    const unknown = task("unknown", { occurrence_count: 50, review_evidence: { ...curated.review_evidence!, current_links: [] } });
    const onSelect = vi.fn();
    render(<ReviewQueueView opportunities={[curated]} selectedRegionId="region-curated" onSelect={onSelect} exploration={{ scope: "eligible_mentions", scope_description: "Test pool", tasks: [curated, extra, unknown] }} />);
    expect(screen.queryByTestId("review-task-region-extra")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Explore" }));
    expect(screen.getByText("3 of 3 tasks match")).toBeVisible();
    const minimum = screen.getByRole("slider", { name: "Occurrences minimum" });
    minimum.focus();
    await user.keyboard("{End}");
    expect(screen.getByText("1 of 3 tasks match")).toBeVisible();
    expect(screen.getByText("Current task · outside filters")).toBeVisible();
    expect(screen.queryByTestId("review-task-region-unknown")).not.toBeInTheDocument();
    expect(screen.getByTestId("review-task-region-extra")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Reset ranges" }));
    const splitMax = screen.getByRole("slider", { name: "Assignments differ maximum" });
    splitMax.focus(); await user.keyboard("{ArrowLeft}");
    expect(screen.getByText("2 of 3 tasks match")).toBeVisible();
    expect(screen.getByText("1 unknown · outside range")).toBeVisible();
    expect(screen.queryByTestId("review-task-region-unknown")).not.toBeInTheDocument();
    await user.click(screen.getByTestId("review-task-region-extra"));
    expect(onSelect).toHaveBeenCalledWith("region-extra");
    await user.click(screen.getByRole("button", { name: "Recommended" }));
    expect(screen.queryByTestId("review-task-region-extra")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Explore" }));
    expect(screen.getByRole("slider", { name: "Assignments differ maximum" })).toHaveAttribute("aria-valuenow", "99");
  });

  it("keeps an explored current task visible without adding it to Recommended", () => {
    const curated = task("curated");
    const extra = task("extra", { occurrence_count: 90 });
    render(<ReviewQueueView opportunities={[curated]} activeOpportunity={extra} selectedRegionId="region-extra" onSelect={vi.fn()} />);
    expect(screen.getByLabelText("1 actionable CEA review tasks")).toBeVisible();
    expect(screen.getByText("Current task · outside curated list")).toBeVisible();
    expect(screen.getByTestId("review-task-region-extra")).toHaveAttribute("aria-pressed", "true");
  });

  it("pins a current task beyond the initial loaded batch without counting it twice", async () => {
    const user = userEvent.setup();
    const tasks = Array.from({ length: 45 }, (_, i) => task(`batch-${i}`, { priority_score: 1 - i / 100 }));
    render(<ReviewQueueView opportunities={[tasks[0]]} activeOpportunity={tasks[44]} selectedRegionId={tasks[44].source_risk_region_id} onSelect={vi.fn()} exploration={{ scope: "eligible_mentions", scope_description: "Test pool", tasks }} />);
    await user.click(screen.getByRole("button", { name: "Explore" }));
    expect(screen.getByText("45 of 45 tasks match")).toBeVisible();
    expect(screen.getByText("Current task · further down the list")).toBeVisible();
    expect(screen.getAllByTestId(`review-task-${tasks[44].source_risk_region_id}`)).toHaveLength(1);
    await user.click(screen.getByRole("button", { name: /Show 40 more/ }));
    expect(screen.queryByText("Current task · further down the list")).not.toBeInTheDocument();
    expect(screen.getAllByTestId(`review-task-${tasks[44].source_risk_region_id}`)).toHaveLength(1);
  });

});
