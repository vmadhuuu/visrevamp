import type {
  BoundaryMembershipDecision,
  BoundaryTeachingLabel,
  BoundaryCorrection,
  RepairBoundary,
} from "../types";

export type WorkingBoundary = {
  natural_language_intent: string;
  proposed_correction: BoundaryCorrection | null;
  positive_example_ids: string[];
  counterexample_ids: string[];
  explicitly_included_ids: string[];
  explicitly_excluded_ids: string[];
  deferred_ids: string[];
  explicitly_deferred_ids: string[];
  contextual_conditions: Record<string, unknown>[];
};

export type CaseBoundaryState = {
  membership: BoundaryMembershipDecision;
  teachingLabel: BoundaryTeachingLabel;
};

const unique = (values: string[]) => [...new Set(values)].sort();

export function emptyWorkingBoundary(_caseIds: string[], proposedAction = ""): WorkingBoundary {
  return {
    natural_language_intent: proposedAction,
    proposed_correction: null,
    positive_example_ids: [],
    counterexample_ids: [],
    explicitly_included_ids: [],
    explicitly_excluded_ids: [],
    deferred_ids: [],
    explicitly_deferred_ids: [],
    contextual_conditions: [],
  };
}

export function workingBoundaryFromBoundary(
  caseIds: string[],
  boundary: RepairBoundary,
): { working: WorkingBoundary; contradictions: string[] } {
  const regionIds = new Set(caseIds);
  // Historical v1 snapshots already authorized teaching examples. Preserve their stored
  // authorization on read/revision; never infer it again from their teaching roles.
  const legacy = boundary.state_semantics_version !== 2;
  const included = new Set(legacy ? boundary.membership.included : boundary.explicitly_included_ids);
  const excluded = new Set(legacy ? boundary.membership.excluded : boundary.explicitly_excluded_ids);
  const deferred = new Set(legacy ? boundary.explicitly_deferred_ids ?? [] : boundary.deferred_ids);
  const contradictions = caseIds.filter((id) =>
    Number(included.has(id)) + Number(excluded.has(id)) + Number(deferred.has(id)) > 1
    || (boundary.positive_example_ids.includes(id) && boundary.counterexample_ids.includes(id)),
  );
  const retained = (ids: Iterable<string>) => unique([...ids].filter((id) => regionIds.has(id)));
  return {
    working: {
      natural_language_intent: boundary.natural_language_intent,
      proposed_correction: boundary.proposed_correction ?? null,
      positive_example_ids: retained(boundary.positive_example_ids),
      counterexample_ids: retained(boundary.counterexample_ids),
      explicitly_included_ids: retained(included),
      explicitly_excluded_ids: retained(excluded),
      deferred_ids: retained(deferred),
      explicitly_deferred_ids: retained(deferred),
      contextual_conditions: boundary.contextual_conditions,
    },
    contradictions,
  };
}

export function caseBoundaryState(working: WorkingBoundary, caseId: string): CaseBoundaryState {
  const teachingLabel = working.positive_example_ids.includes(caseId) ? "positive_example"
    : working.counterexample_ids.includes(caseId) ? "counterexample" : null;
  const membership = working.explicitly_included_ids.includes(caseId) ? "included"
    : working.explicitly_excluded_ids.includes(caseId) ? "excluded"
      : working.deferred_ids.includes(caseId) ? "deferred" : "undecided";
  return { membership, teachingLabel };
}

export function changeMembership(
  working: WorkingBoundary, caseIds: string[], membership: BoundaryMembershipDecision,
): WorkingBoundary {
  const changing = new Set(caseIds);
  const keep = (ids: string[]) => ids.filter((id) => !changing.has(id));
  return {
    ...working,
    explicitly_included_ids: unique([...keep(working.explicitly_included_ids), ...(membership === "included" ? caseIds : [])]),
    explicitly_excluded_ids: unique([...keep(working.explicitly_excluded_ids), ...(membership === "excluded" ? caseIds : [])]),
    deferred_ids: unique([...keep(working.deferred_ids), ...(membership === "deferred" ? caseIds : [])]),
    explicitly_deferred_ids: unique([...keep(working.explicitly_deferred_ids), ...(membership === "deferred" ? caseIds : [])]),
  };
}

export function setTeachingLabel(working: WorkingBoundary, caseId: string, label: BoundaryTeachingLabel): WorkingBoundary {
  return {
    ...working,
    positive_example_ids: unique([...working.positive_example_ids.filter((id) => id !== caseId), ...(label === "positive_example" ? [caseId] : [])]),
    counterexample_ids: unique([...working.counterexample_ids.filter((id) => id !== caseId), ...(label === "counterexample" ? [caseId] : [])]),
  };
}

export function boundaryCounts(caseIds: string[], working: WorkingBoundary) {
  const states = caseIds.map((id) => caseBoundaryState(working, id));
  return {
    included: states.filter((state) => state.membership === "included").length,
    excluded: states.filter((state) => state.membership === "excluded").length,
    deferred: states.filter((state) => state.membership === "deferred").length,
    undecided: states.filter((state) => state.membership === "undecided").length,
    positiveExamples: states.filter((state) => state.teachingLabel === "positive_example").length,
    counterexamples: states.filter((state) => state.teachingLabel === "counterexample").length,
  };
}

export function workingBoundaryEquals(left: WorkingBoundary, right: WorkingBoundary) {
  return JSON.stringify(left) === JSON.stringify(right);
}
