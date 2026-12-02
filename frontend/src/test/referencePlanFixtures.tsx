/**
 * The AIDA reference stress tests (backend fixtures, manifest aida-stress-tests: AIDA CoNLL dev mentions with recorded AIDA,
 * CleanCoNLL, ReFinED and prior-linker labels) and real planner outputs for them
 * (referencePlans.json, recorded by backend/scripts/record_reference_plan_test_plans.py).
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactNode } from "react";
import { vi } from "vitest";
import osceCase from "../../../backend/app/reference_planner/fixtures/osce.json";
import wallStreetCase from "../../../backend/app/reference_planner/fixtures/wall-street.json";
import worldCupCase from "../../../backend/app/reference_planner/fixtures/world-cup.json";
import englandCase from "../../../backend/app/reference_planner/fixtures/england.json";
import washingtonCase from "../../../backend/app/reference_planner/fixtures/washington.json";
import aidaDataset from "../../../backend/app/reference_planner/fixtures/datasets/aida-stress-tests.json";
import { GovernanceProvider } from "../governance/GovernanceContext";
import { currentLabel } from "../governance/model";
import { referencePlanApi } from "../services/referencePlanApi";
import type { AnnotationCase, Convention, DecisionDraft, PlanCase, PlanCaseSummary, PlanDataset, ReferenceDecision, RepairPlan } from "../types";
import recorded from "./referencePlans.json";

export const cases = {
  osce: osceCase as unknown as PlanCase,
  "wall-street": wallStreetCase as unknown as PlanCase,
  "world-cup": worldCupCase as unknown as PlanCase,
  england: englandCase as unknown as PlanCase,
  washington: washingtonCase as unknown as PlanCase,
};

/** Recorded real planner output for the stress cases, built the same way for every case
 * (backend/scripts/record_reference_plan_test_plans.py: saved, adopt a source, per-group AI proposal, one correction). */
export type StressCase = "osce" | "world-cup" | "england" | "washington";
export const stressPlans = (recorded as unknown as { stress: Record<StressCase, Record<"saved" | "adopt" | "byGroup" | "correct", RepairPlan>> }).stress;
export const plans = recorded as unknown as Record<
  "wallStreetSaved" | "wallStreetCleanconllPreview" | "osceSavedCleanconll" | "osceNilPolicyConflictPreview" | "wallStreetConstraintPreview", RepairPlan>;

/** The dataset manifest the backend serves (fixtures/datasets): the cases' corpus and its annotation versions. */
export const dataset = aidaDataset as unknown as PlanDataset;

/** Case summaries as GET /cases returns them (dataset, AI sources, disputed mentions). */
export function caseSummaries(): PlanCaseSummary[] {
  return Object.values(cases).map((item) => {
    const disputed = item.occurrences.filter((o) => {
      const current = JSON.stringify(currentLabel(item, o));
      return Object.values(o.references).some((label) => JSON.stringify(label) !== current) || o.predictions.some((p) => JSON.stringify(p.label) !== current);
    }).length;
    return { id: item.id, title: item.title, description: item.description, working_reference: item.working_reference, references: item.references,
      occurrence_count: item.occurrences.length, document_count: new Set(item.occurrences.map((o) => o.document_id)).size,
      dataset_id: dataset.cases.includes(item.id) ? dataset.id : null, prediction_sources: [...new Set(item.occurrences.flatMap((o) => o.predictions.map((p) => p.source)))].sort(),
      disputed_count: disputed };
  });
}

/** A recorded convention as GET /conventions returns it. */
export function convention(overrides: Partial<Convention> = {}): Convention {
  return { id: "conv_test", case_id: "wall-street", statement: "“Wall Street” names the financial district’s markets, not the street.",
    applies_when: "financial news", granularity: "the markets as an institution", authority: "project guideline §4", exceptions: "",
    actor: "reviewer", version: 1, status: "draft", state: "draft", implemented_by: [], created_at: "2026-11-04T00:00:00Z", ...overrides };
}

export function savedDecision(draft: DecisionDraft, overrides: Partial<ReferenceDecision> = {}): ReferenceDecision {
  return { ...draft, id: "dec_test", version: 1, status: "active", created_at: "2026-10-30T00:00:00Z", ...overrides } as ReferenceDecision;
}

/** Mocks the planner API: `saved` for previews without drafts, `preview` for previews with one. */
export function mockPlannerApi(caseId: keyof typeof cases, saved: RepairPlan, preview: RepairPlan, decisions: ReferenceDecision[] = [], conventions: Convention[] = []) {
  return {
    case: vi.spyOn(referencePlanApi, "case").mockImplementation(async (id) => cases[id as keyof typeof cases] ?? cases[caseId]),
    list: vi.spyOn(referencePlanApi, "cases").mockResolvedValue(caseSummaries()),
    datasets: vi.spyOn(referencePlanApi, "datasets").mockResolvedValue([dataset]),
    decisions: vi.spyOn(referencePlanApi, "decisions").mockResolvedValue(decisions),
    preview: vi.spyOn(referencePlanApi, "preview").mockImplementation(async (_id, body) => (body.draft_decisions.length ? preview : saved)),
    create: vi.spyOn(referencePlanApi, "createDecision").mockImplementation(async (_id, draft) => savedDecision(draft)),
    revert: vi.spyOn(referencePlanApi, "revertDecision"),
    retract: vi.spyOn(referencePlanApi, "retractDecision"),
    versions: vi.spyOn(referencePlanApi, "versions").mockResolvedValue([]),
    conventions: vi.spyOn(referencePlanApi, "conventions").mockResolvedValue(conventions),
    // No context map: View 4 groups by wording when metadata cannot separate the mentions.
    contextMap: vi.spyOn(referencePlanApi, "contextMap").mockResolvedValue({ dataset_id: dataset.id, available: false }),
  };
}

/** Workspace cases as the region bridge builds them: one per occurrence, one table per document. */
export const bridgedCases = (caseId: keyof typeof cases) =>
  cases[caseId].occurrences.map((occurrence, index) => ({
    annotation_id: `reference-plan:${occurrence.id}`, table_id: `reference-plan:${occurrence.document_id}`, row_index: index, column_index: 1,
    surface_value: occurrence.surface, dataset_id: "reference-planner-aida-dev",
    dataset_metadata: { occurrence_id: occurrence.id, reference_plan_case: caseId },
  }) as unknown as AnnotationCase);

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
