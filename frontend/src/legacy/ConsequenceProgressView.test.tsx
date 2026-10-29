import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { BoundaryCorrection, ConsequenceProjection } from "../types";
import { boundaryInferenceFixture } from "../test/boundaryInferenceFixture";
import { emptyWorkingBoundary } from "../state/boundaryState";
import { ConsequenceProgressView } from "./ConsequenceProgressView";
import { consequenceColor } from "../styles/semanticColors";
import { boundaryDevelopmentRegion } from "../test/developmentFixture";

const projection: ConsequenceProjection = {
  would_change: { value: 4, basis: "computed" },
  exceptions: { value: 1, basis: "computed" },
  explicitly_deferred: { value: 1, basis: "computed" },
  unreviewed: { value: 2, basis: "computed" },
  unchanged: { value: 2, basis: "computed" },
  divergent_label: { value: 3, basis: "computed" },
  nil_mismatch: { value: 1, basis: "computed" },
  annotator_disagree: { value: 2, basis: "computed" },
  similarity_spread: {
    minimum: { value: 0.2, basis: "computed" },
    median: { value: 0.6, basis: "computed" },
    maximum: { value: 1, basis: "computed" },
  },
  trusted_coverage_current: {
    count: { value: 2, basis: "computed" },
    fraction: { value: 0.2, basis: "computed" },
  },
  trusted_coverage_projected: {
    count: { value: 5, basis: "computed" },
    fraction: { value: 0.5, basis: "computed" },
  },
  trusted_coverage_corpus_current: {
    count: { value: 2, basis: "computed" },
    fraction: { value: 0.02, basis: "computed" },
  },
  trusted_coverage_corpus_projected: {
    count: { value: 5, basis: "computed" },
    fraction: { value: 0.05, basis: "computed" },
  },
  verification_calls: { value: 2, basis: "computed" },
  compute_cost: { value: 2, basis: "computed" },
  computation_cost_method: "One verify call per proposal.",
  population: {
    count: { value: 10, basis: "computed" },
    definition: "Test population",
  },
  would_change_annotation_ids: ["a", "b", "c", "d"],
  unchanged_annotation_ids: ["e", "f"],
  exception_annotation_ids: ["g"],
  explicitly_deferred_annotation_ids: ["h"],
  unreviewed_annotation_ids: ["i", "j"],
  divergent_label_annotation_ids: ["b", "c", "d"],
  nil_mismatch_annotation_ids: ["d"],
  annotator_disagree_annotation_ids: ["a", "b"],
};

describe("ConsequenceProgressView", () => {
  it("leaves an untaught boundary's strip empty instead of showing zeros", () => {
    render(<ConsequenceProgressView projection={null} loading={false} error={null} taught={false} />);
    expect(screen.queryByText(/Authorize scope to inspect its consequences/i)).not.toBeInTheDocument();
    expect(screen.queryByTestId("scope-composition-bar")).not.toBeInTheDocument();
    expect(screen.queryByText(/Scope composition/)).not.toBeInTheDocument();
  });

  it("shows loading without retaining prior numbers", () => {
    render(<ConsequenceProgressView projection={projection} loading error={null} taught />);
    expect(screen.getByText(/Updating this scope/i)).toBeInTheDocument();
    expect(screen.queryByText(/Scope composition/)).not.toBeInTheDocument();
  });

  it("renders exact composition and evidence with external segment inspection", () => {
    const inspect = vi.fn();
    const { container } = render(<ConsequenceProgressView projection={projection} loading={false} error={null} taught onInspectSegment={inspect} />);
    expect(screen.getByLabelText("Computed scope composition")).toBeInTheDocument();
    // Research details (boundary evidence, verification calls, population) are no longer shown.
    expect(screen.queryByText(/Boundary evidence/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Optional verification/)).not.toBeInTheDocument();
    fireEvent.click(screen.getByLabelText(/Will change: 4 computed annotations/i));
    expect(inspect).toHaveBeenCalledWith("would-change", "Will change", ["a", "b", "c", "d"]);
    expect(container.querySelector("details")).toBeNull();
  });

  it("ends the decision threads in an outcome stage coloured by consequence", () => {
    const inference = boundaryInferenceFixture(["s", "a", "e", "g", "h", "i"], { repair_action: "repair", positive_example_ids: ["s"], counterexample_ids: [], contextual_conditions: [] });
    inference.nodes = inference.nodes.map(node => node.case_id === "s" ? { ...node, teaching_role: "supporting" as const } : { ...node, positive_connection: 0.9 });
    const working = { ...emptyWorkingBoundary([]), positive_example_ids: ["s"], explicitly_included_ids: ["a", "e"], explicitly_excluded_ids: ["g"], deferred_ids: ["h"] };
    render(<ConsequenceProgressView projection={projection} inference={inference} working={working} loading={false} error={null} taught />);
    expect(screen.getByTestId("decision-threads")).toHaveAttribute("data-stages", "5");
    // Each occurrence lands in the outcome the projection gives it.
    expect(screen.getByTestId("threads-outcome-changes")).toHaveAccessibleName("Select Link changes to the target: 1 occurrences");
    expect(screen.getByTestId("threads-outcome-verified")).toHaveAccessibleName("Select Already correct · no change: 1 occurrences");
    expect(screen.getByTestId("threads-outcome-excluded")).toHaveAccessibleName("Select Excluded · current link kept: 1 occurrences");
    expect(screen.getByTestId("threads-outcome-deferred")).toHaveAccessibleName("Select Deferred · no change: 1 occurrences");
    expect(screen.getByTestId("threads-outcome-unauthorized")).toHaveAccessibleName("Select Not decided yet · no change: 1 occurrences");
    expect(screen.getByTestId("threads-outcome-changes").querySelector("rect[height]:not([fill=transparent])")).toHaveAttribute("fill", consequenceColor.repair);
  });
  it("keeps the threads and their outcome stage on screen while a new result is computed", () => {
    const inference = boundaryInferenceFixture(["s", "a", "e", "g", "h", "i"], { repair_action: "repair", positive_example_ids: ["s"], counterexample_ids: [], contextual_conditions: [] });
    inference.nodes = inference.nodes.map(node => node.case_id === "s" ? { ...node, teaching_role: "supporting" as const } : { ...node, positive_connection: 0.9 });
    const working = { ...emptyWorkingBoundary([]), positive_example_ids: ["s"], explicitly_included_ids: ["a", "e"] };
    const view = render(<ConsequenceProgressView projection={projection} inference={inference} working={working} loading={false} error={null} taught />);
    const threads = screen.getByTestId("decision-threads");
    expect(threads).toHaveAttribute("data-stages", "5");
    // Teaching recomputes: the page holds the last result (stale) and the projection reloads.
    view.rerender(<ConsequenceProgressView projection={null} inference={inference} working={working} loading error={null} taught stale />);
    expect(screen.getByTestId("decision-threads")).toBe(threads);
    expect(threads).toHaveAttribute("data-stages", "5");
    expect(screen.getByText("Updating threads…")).toBeInTheDocument();
    expect(screen.queryByText(/Choose an intended entity/)).not.toBeInTheDocument();
    // The strip keeps the last numbers (dimmed, busy) instead of swapping to a one-line message,
    // so its height — and everything below it — stays put.
    expect(screen.getByTestId("impact-strip")).toHaveAttribute("aria-busy", "true");
    expect(screen.getByLabelText(/Will change: 4 computed/)).toBeInTheDocument();
    expect(screen.queryByText("Updating this scope…")).not.toBeInTheDocument();
    expect(screen.queryByText("Research details")).not.toBeInTheDocument();
  });

  it("releases a group selection when empty space in the threads is clicked, but not when a thread is", () => {
    const inference = boundaryInferenceFixture(["s", "a", "e"], { repair_action: "repair", positive_example_ids: ["s"], counterexample_ids: [], contextual_conditions: [] });
    inference.nodes = inference.nodes.map(node => node.case_id === "s" ? { ...node, teaching_role: "supporting" as const } : { ...node, positive_connection: 0.9 });
    const working = { ...emptyWorkingBoundary([]), positive_example_ids: ["s"] };
    const release = vi.fn(), select = vi.fn();
    render(<ConsequenceProgressView projection={null} inference={inference} working={working} loading={false} error={null} taught={false} selectedIds={new Set(["a", "e"])} onClearSelection={release} onCaseSelect={select} />);
    fireEvent.click(screen.getByTestId("thread-hit-a"));
    expect(select).toHaveBeenCalledWith("a");
    expect(release).not.toHaveBeenCalled();
    fireEvent.click(screen.getByTestId("decision-threads").querySelector("svg")!);
    expect(release).toHaveBeenCalledOnce();
  });

  it("shows a visible error and no stale values", () => {
    render(<ConsequenceProgressView projection={projection} loading={false} error={new Error("network failed")} taught />);
    expect(screen.getByText(/network failed/i)).toBeInTheDocument();
    expect(screen.queryByText(/Scope composition/)).not.toBeInTheDocument();
  });
  it("keeps machine abstention separate from the authorized composition and coordinates both categories", () => {
    const inspect = vi.fn();
    const inference = boundaryInferenceFixture(["a", "i"], { repair_action: "repair", positive_example_ids: [], counterexample_ids: [], contextual_conditions: [] });
    render(<ConsequenceProgressView projection={projection} inference={inference} loading={false} error={null} taught onInspectSegment={inspect} />);
    fireEvent.click(screen.getByLabelText(/Already correct: 2 computed/));
    expect(inspect).toHaveBeenLastCalledWith("unchanged", "Already correct", ["e", "f"]);
    fireEvent.click(screen.getByLabelText(/Excluded: 1 computed/));
    expect(inspect).toHaveBeenLastCalledWith("exceptions", "Excluded", ["g"]);
    // The machine's Review count is not repeated here.
    expect(screen.queryByRole("button", { name: /machine-unresolved/ })).not.toBeInTheDocument();
    expect(screen.getByLabelText(/Will change: 4 computed/)).toBeInTheDocument();
  });
  it("saves through its existing callback and exposes no executable Apply action", () => {
    const save = vi.fn();
    render(<ConsequenceProgressView projection={projection} loading={false} error={null} taught onSave={save} saveDisabled={false} />);
    fireEvent.click(screen.getByRole("button", { name: "Save boundary version" }));
    expect(save).toHaveBeenCalledOnce();
    expect(screen.getByRole("button", { name: "Apply Repair" })).toBeDisabled();
  });

  it("lists only the outcomes that occur", () => {
    render(<ConsequenceProgressView projection={{ ...projection, exceptions: { value: 0, basis: "computed" }, exception_annotation_ids: [], explicitly_deferred: { value: 0, basis: "computed" }, explicitly_deferred_annotation_ids: [] }} loading={false} error={null} taught />);
    const bar = screen.getByTestId("scope-composition-bar");
    expect(bar).toHaveTextContent("Will change 4");
    expect(bar).toHaveTextContent("Not decided yet 2");
    expect(bar).not.toHaveTextContent("Excluded");
    expect(bar).not.toHaveTextContent("Deferred");
  });

  it("states the annotation diff, link consistency and verified coverage without gold labels", () => {
    const base = boundaryDevelopmentRegion.cases[0];
    const link = (label: string | null) => label ? { entity_id: `Q-${label}`, uri: `Q-${label}`, label, kg_source: "wikidata" } : null;
    const cases = [["a", null], ["b", null], ["c", "Old"], ["d", "Target"], ["e", "Target"], ["f", "Target"]].map(([id, label]) => ({ ...base, annotation_id: id as string, current_predicted_entity: link(label) }));
    const correction: BoundaryCorrection = { target_case_id: "d", task_type: "CEA", surface_value: "x", decision: "keep", current_entity: link("Target")!, proposed_entity: link("Target")!, selection_source: "candidate" };
    render(<ConsequenceProgressView projection={projection} loading={false} error={null} taught cases={cases} correction={correction} />);
    // a, b are NIL and c is "Old"; d is already the target (its change would be a no-op).
    expect(screen.queryByTestId("impact-diff")).not.toBeInTheDocument();
    fireEvent.click(screen.getByTestId("impact-changes-button"));
    expect(screen.getByTestId("impact-diff")).toHaveTextContent("NIL → Target ×2");
    expect(screen.getByTestId("impact-diff")).toHaveTextContent("Old → Target ×1");
    expect(screen.getByTestId("impact-coverage")).toHaveTextContent("Checked by you 5 of 10");
    expect(screen.getByTestId("impact-outcome")).toHaveTextContent("If applied: all 6 cells link to Target");
  });

});
