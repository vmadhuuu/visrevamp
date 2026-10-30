import { createContext, useContext } from "react";
import type { AnnotationCase } from "../types";
import type { ReferenceGovernance } from "./useReferenceGovernance";

export type Governance = ReferenceGovernance & {
  /** The planner occurrence of the case selected in the workspace, if it is one. */
  selectedOccurrenceId: string | null;
  selectOccurrence: (occurrenceId: string) => void;
};

export const GovernanceContext = createContext<Governance | null>(null);

/** Reference governance when Views 2 and 3 show a bridged planner region, otherwise null. */
export const useGovernance = () => useContext(GovernanceContext);

/** The planner case a workspace region was bridged from, if any (backend region_bridge.py). */
export const referencePlanCaseOf = (metadata: Record<string, unknown> | undefined) =>
  typeof metadata?.reference_plan_case === "string" ? metadata.reference_plan_case : null;

export const occurrenceIdOf = (item: AnnotationCase | null | undefined) =>
  typeof item?.dataset_metadata?.occurrence_id === "string" ? item.dataset_metadata.occurrence_id : null;
