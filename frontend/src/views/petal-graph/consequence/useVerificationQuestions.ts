import { useQuery } from "@tanstack/react-query";
import { useGovernance } from "../../../governance/context";
import { governanceKey } from "../../../governance/useReferenceGovernance";
import { referencePlanApi } from "../../../services/referencePlanApi";

/** EXPERIMENTAL: the verification questions about the draft View 3 previews (VerificationQuestions.tsx). */
export function useVerificationQuestions() {
  const governance = useGovernance();
  const caseId = governance?.caseData?.id ?? "";
  const draft = governance?.previewing ? governance.draft : null;
  const anchor = governance?.draftAnchor ?? null;
  const saved = (governance?.decisions ?? []).map((item) => `${item.id}@${item.version}:${item.status}`).join(",");
  return useQuery({
    queryKey: [...governanceKey(caseId), "experimental-verification", JSON.stringify(draft), anchor, saved],
    queryFn: () => referencePlanApi.verificationQuestions(caseId, draft!, anchor!),
    enabled: Boolean(caseId && draft && anchor),
    staleTime: Infinity,
  });
}
