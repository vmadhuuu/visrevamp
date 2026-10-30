/**
 * The two reference-planner cases (backend fixtures: AIDA CoNLL dev mentions with recorded AIDA,
 * CleanCoNLL, ReFinED and prior-linker labels) and real planner outputs for them
 * (referencePlans.json, recorded by backend/scripts/record_reference_plan_test_plans.py).
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactNode } from "react";
import { vi } from "vitest";
import osceCase from "../../../backend/app/reference_planner/fixtures/osce.json";
import wallStreetCase from "../../../backend/app/reference_planner/fixtures/wall-street.json";
import { GovernanceProvider } from "../governance/GovernanceContext";
import { referencePlanApi } from "../services/referencePlanApi";
import type { AnnotationCase, DecisionDraft, PlanCase, ReferenceDecision, RepairPlan } from "../types";
import recorded from "./referencePlans.json";

export const cases = { osce: osceCase as unknown as PlanCase, "wall-street": wallStreetCase as unknown as PlanCase };
export const plans = recorded as unknown as Record<
  "wallStreetSaved" | "wallStreetCleanconllPreview" | "osceSavedCleanconll" | "osceNilPolicyConflictPreview", RepairPlan>;

export function savedDecision(draft: DecisionDraft, overrides: Partial<ReferenceDecision> = {}): ReferenceDecision {
  return { ...draft, id: "dec_test", version: 1, status: "active", created_at: "2026-10-30T00:00:00Z", ...overrides } as ReferenceDecision;
}

/** Mocks the planner API: `saved` for previews without drafts, `preview` for previews with one. */
export function mockPlannerApi(caseId: keyof typeof cases, saved: RepairPlan, preview: RepairPlan, decisions: ReferenceDecision[] = []) {
  return {
    case: vi.spyOn(referencePlanApi, "case").mockResolvedValue(cases[caseId]),
    decisions: vi.spyOn(referencePlanApi, "decisions").mockResolvedValue(decisions),
    preview: vi.spyOn(referencePlanApi, "preview").mockImplementation(async (_id, body) => (body.draft_decisions.length ? preview : saved)),
    create: vi.spyOn(referencePlanApi, "createDecision").mockImplementation(async (_id, draft) => savedDecision(draft)),
    revert: vi.spyOn(referencePlanApi, "revertDecision"),
    retract: vi.spyOn(referencePlanApi, "retractDecision"),
    versions: vi.spyOn(referencePlanApi, "versions").mockResolvedValue([]),
  };
}

export const selectedCaseFor = (occurrenceId: string) =>
  ({ annotation_id: `reference-plan:${occurrenceId}`, dataset_metadata: { occurrence_id: occurrenceId } }) as unknown as AnnotationCase;

export function renderGoverned(ui: ReactNode, caseId: keyof typeof cases, occurrenceId: string, onSelect = vi.fn()) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <GovernanceProvider caseId={caseId} selectedCase={selectedCaseFor(occurrenceId)} onSelectOccurrence={onSelect}>{ui}</GovernanceProvider>
    </QueryClientProvider>,
  );
}
