import type { ReactNode } from "react";
import type { AnnotationCase } from "../types";
import { GovernanceContext, occurrenceIdOf } from "./context";
import { useReferenceGovernance } from "./useReferenceGovernance";

type ProviderProps = {
  caseId: string;
  selectedCase: AnnotationCase | null;
  onSelectOccurrence: (occurrenceId: string) => void;
  children: ReactNode;
};

/**
 * Reference governance for a bridged planner region. Views 2 and 3 read it with `useGovernance()`
 * and render their governance panels only when it is present, so ordinary regions are unchanged.
 */
export function GovernanceProvider({ caseId, selectedCase, onSelectOccurrence, children }: ProviderProps) {
  const governance = useReferenceGovernance(caseId);
  return (
    <GovernanceContext.Provider value={{ ...governance, selectedOccurrenceId: occurrenceIdOf(selectedCase), selectOccurrence: onSelectOccurrence }}>
      {children}
    </GovernanceContext.Provider>
  );
}

/** Provides governance only for a bridged planner region; any other region renders as before. */
export function GovernanceScope({ caseId, children, ...props }: Omit<ProviderProps, "caseId"> & { caseId: string | null }) {
  return caseId ? <GovernanceProvider caseId={caseId} {...props}>{children}</GovernanceProvider> : <>{children}</>;
}
