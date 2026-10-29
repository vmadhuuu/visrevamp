/**
 * Pure checks on backend boundary proposals: whether a proposal still describes the reviewer's
 * working boundary, and how a new proposal moved cells relative to the previous one.
 */
import type { BoundaryProposal } from "../types";
import type { WorkingBoundary } from "../state/boundaryState";
import { isFrozenLiveInference } from "../features/repair-boundary/boundarySpectrum";
import type { ProposalDelta } from "../views/petal-graph/ProposalDeltaBar";
import { sameIds } from "./correction";

/** A proposal is shown only while it was generated from exactly the current teaching inputs. */
export function proposalMatchesWorking(
  proposal: BoundaryProposal | null,
  working: WorkingBoundary,
  {
    historicalVersion,
    boundaryId,
    boundaryVersion,
  }: { historicalVersion: number | null; boundaryId: string | null; boundaryVersion: number | null },
): boolean {
  return Boolean(
    !historicalVersion &&
    proposal?.inference &&
    isFrozenLiveInference(proposal.inference) &&
    (proposal.boundary_id ?? null) === boundaryId &&
    (proposal.boundary_version ?? null) === boundaryVersion &&
    sameIds(
      proposal.generated_from_positive_examples,
      working.positive_example_ids,
    ) &&
    sameIds(
      proposal.generated_from_counterexamples,
      working.counterexample_ids,
    ) &&
    proposal.repair_action === working.natural_language_intent.trim() &&
    JSON.stringify(proposal.conditions_used) ===
      JSON.stringify(working.contextual_conditions) &&
    JSON.stringify(proposal.inference.proposed_correction) ===
      JSON.stringify(working.proposed_correction),
  );
}

/** Cells that entered, left, or changed proposed status; null for the first proposal. */
export function proposalDelta(previous: BoundaryProposal | null, next: BoundaryProposal): ProposalDelta | null {
  const before = new Set(previous?.inference?.nodes.filter(node => node.suggestion === "likely_include").map(node => node.case_id) ?? []);
  const after = new Set(next.inference?.nodes.filter(node => node.suggestion === "likely_include").map(node => node.case_id) ?? []);
  // Every cell whose proposed status changed is ringed in the petals until the next change.
  const statusBefore = new Map(previous?.inference?.nodes.map(node => [node.case_id, node.suggestion]) ?? []);
  return previous ? {
    entered: [...after].filter(id => !before.has(id)),
    left: [...before].filter(id => !after.has(id)),
    changed: (next.inference?.nodes ?? []).filter(node => statusBefore.has(node.case_id) && statusBefore.get(node.case_id) !== node.suggestion).map(node => node.case_id),
  } : null;
}
