import { useEffect, useState, type ReactNode } from "react";
import type { AnnotationCase } from "../types";
import { GovernanceContext, occurrenceIdOf, type AmendRequest, type DraftAmendment, type DraftSource, type FocusRequest, type Governance, type Refinement } from "./context";
import type { DecisionAction } from "./decisionForm";
import { defaultGrouping } from "./model";
import { useReferenceGovernance } from "./useReferenceGovernance";

type ProviderProps = {
  caseId: string;
  selectedCase: AnnotationCase | null;
  onSelectOccurrence: (occurrenceId: string) => void;
  /** Told whether an unsaved draft exists, so leaving the dataset can ask first. */
  onDraftChange?: (hasDraft: boolean) => void;
  children: ReactNode;
};

/**
 * Reference governance for a bridged planner region. Views 1-4 read it with `useGovernance()` and
 * render their governance panels only when it is present, so ordinary regions are unchanged.
 */
export function GovernanceProvider({ caseId, selectedCase, onSelectOccurrence, onDraftChange, children }: ProviderProps) {
  const governance = useReferenceGovernance(caseId);
  const [formDirty, setFormDirty] = useState(false);
  const hasDraft = Boolean(governance.draft) || formDirty;
  useEffect(() => { onDraftChange?.(hasDraft); }, [hasDraft, onDraftChange]);
  // Until the reviewer picks a grouping, the case's own default (the finest one that fits).
  const [chosenGrouping, setGroupingKey] = useState<string | null>(null);
  const groupingKey = chosenGrouping ?? (governance.caseData ? defaultGrouping(governance.caseData).key : "document");
  const [action, setAction] = useState<DecisionAction | null>(null);
  const [highlight, setHighlight] = useState<Governance["highlight"]>(null);
  const [focusRequest, setFocusRequest] = useState<FocusRequest | null>(null);
  const [draftAnchor, setDraftAnchor] = useState<string | null>(null);
  const [amendRequest, setAmendRequest] = useState<AmendRequest | null>(null);
  const [compiled, setCompiled] = useState<Governance["compiled"]>(null);
  const [refinement, setRefinement] = useState<Refinement | null>(null);
  const [draftSource, setDraftSource] = useState<DraftSource | null>(null);
  const requestAmend = (amendment: DraftAmendment, anchor: string) =>
    setAmendRequest((last) => ({ amendment, anchor, nonce: (last?.nonce ?? 0) + 1 }));
  // Select the occurrence, then ask the target view to show it (a fresh nonce repeats a request).
  const requestFocus = (target: FocusRequest["target"], occurrenceId: string) => {
    onSelectOccurrence(occurrenceId);
    setFocusRequest((last) => ({ target, occurrenceId, nonce: (last?.nonce ?? 0) + 1 }));
  };
  return (
    <GovernanceContext.Provider value={{ ...governance, selectedOccurrenceId: occurrenceIdOf(selectedCase), selectOccurrence: onSelectOccurrence,
      groupingKey, setGroupingKey, action, setAction, formDirty, setFormDirty, highlight, setHighlight, focusRequest, requestFocus,
      draftAnchor, setDraftAnchor, amendRequest, requestAmend, compiled, setCompiled, refinement, setRefinement, draftSource, setDraftSource }}>
      {children}
    </GovernanceContext.Provider>
  );
}

/** Provides governance only for a bridged planner region; any other region renders as before. */
export function GovernanceScope({ caseId, children, ...props }: Omit<ProviderProps, "caseId"> & { caseId: string | null }) {
  return caseId ? <GovernanceProvider caseId={caseId} {...props}>{children}</GovernanceProvider> : <>{children}</>;
}
