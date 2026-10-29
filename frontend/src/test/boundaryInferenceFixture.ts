import type { BoundaryCorrection, BoundaryInference, BoundaryProposalSuggestion } from "../types";

/** Deterministic UI test data, never an inference algorithm or benchmark. */
export function boundaryInferenceFixture(ids: string[], input: {
  repair_action: string;
  proposed_correction?: BoundaryCorrection | null;
  positive_example_ids: string[];
  counterexample_ids: string[];
  contextual_conditions: Record<string, unknown>[];
}, labels: BoundaryProposalSuggestion["suggestion"][] = []): BoundaryInference {
  const positive = input.positive_example_ids;
  const negative = input.counterexample_ids;
  const nodes: BoundaryInference["nodes"] = ids.map((id, index) => {
    const role = positive.includes(id) ? "supporting" : negative.includes(id) ? "counterexample" : "none";
    let suggestion = labels[index] ?? "unresolved";
    if (suggestion === "likely_include" && !positive.length || suggestion === "likely_exclude" && !negative.length) suggestion = "unresolved";
    if (role !== "none") suggestion = role === "supporting" ? "likely_include" : "likely_exclude";
    const include = suggestion === "likely_include" ? 1 : 0;
    const exclude = suggestion === "likely_exclude" ? 1 : 0;
    return { case_id: id, suggestion, teaching_role: role, include_support: include, exclude_support: exclude, support_balance: include - exclude, evidence_mass: include + exclude, positive_connection: include, negative_connection: exclude, eligible: true, reason_code: role === "none" ? "fixture" : "clamped_teaching", reason: "Deterministic UI fixture evidence" };
  });
  return {
    result_key: "shared-graph-result", model_version: "conservative-context-graph-v2",
    graph_key: "phase2-graph", representation_key: "phase2-representation",
    feature_version: "boundary-runtime-multiview-v1", encoder_version: "fixture",
    graph_configuration: { k: 15 }, parameters: { decision: { variant: "support" } }, repair_action: input.repair_action,
    proposed_correction: input.proposed_correction ?? null, population_ids: ids,
    positive_example_ids: positive, counterexample_ids: negative, conditions: input.contextual_conditions,
    evidence_state: positive.length && negative.length ? "two_sided" : positive.length ? "supporting_only" : negative.length ? "counterexample_only" : "no_teaching",
    nodes, counts: { likely_include: nodes.filter(n => n.suggestion === "likely_include").length, likely_exclude: nodes.filter(n => n.suggestion === "likely_exclude").length, unresolved: nodes.filter(n => n.suggestion === "unresolved").length },
    converged: true, iterations: 20, maximum_update: 0, runtime_ms: 2,
  };
}
