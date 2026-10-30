import { createContext, useContext } from "react";
import type { AnnotationCase } from "../types";
import type { DecisionAction } from "./decisionForm";
import type { ReferenceGovernance } from "./useReferenceGovernance";

export type Governance = ReferenceGovernance & {
  /** The planner occurrence of the case selected in the workspace, if it is one. */
  selectedOccurrenceId: string | null;
  selectOccurrence: (occurrenceId: string) => void;
  /** The context grouping shared by Views 1, 2 and 4 (`document` or `feature:<name>`). */
  groupingKey: string;
  setGroupingKey: (key: string) => void;
  /** The decision action chosen in View 3's menu; null until the reviewer picks one. */
  action: DecisionAction | null;
  setAction: (action: DecisionAction | null) => void;
  /** True while View 3's form holds typed text that is not saved (previewed or not). */
  formDirty: boolean;
  setFormDirty: (dirty: boolean) => void;
  /** Occurrences emphasised across views (e.g. a problem pattern chosen in View 1). */
  highlight: { label: string; ids: string[] } | null;
  setHighlight: (highlight: { label: string; ids: string[] } | null) => void;
};

export const GovernanceContext = createContext<Governance | null>(null);

/** Reference governance when the workspace shows a bridged planner region, otherwise null. */
export const useGovernance = () => useContext(GovernanceContext);

/** The planner case a workspace region was bridged from, if any (backend region_bridge.py). */
export const referencePlanCaseOf = (metadata: Record<string, unknown> | undefined) =>
  typeof metadata?.reference_plan_case === "string" ? metadata.reference_plan_case : null;

export const occurrenceIdOf = (item: AnnotationCase | null | undefined) =>
  typeof item?.dataset_metadata?.occurrence_id === "string" ? item.dataset_metadata.occurrence_id : null;
