/**
 * The governance UI on datasets built by the generic text pipeline (backend fixtures with an AI
 * working source, optional references and optional anonymous annotator panels). Datasets and cases
 * are discovered from the manifests, so nothing here names a dataset, mention or entity.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { referencePlanApi } from "../services/referencePlanApi";
import type { PlanCase, PlanDataset, RepairPlan } from "../types";
import { ReferenceEvidenceStrip } from "../views/source-context/ReferenceEvidenceStrip";
import { DecisionMenu } from "../views/evidence-workbench/AuthorityDecisionPanel";
import { defaultAction, labelKey } from "./decisionForm";
import { GovernanceProvider } from "./GovernanceContext";
import { currentLabel, evidenceRows, sourceRoles } from "./model";

const manifests = Object.values(import.meta.glob("../../../backend/app/reference_planner/fixtures/datasets/*.json", { eager: true, import: "default" })) as PlanDataset[];
const fixtures = import.meta.glob("../../../backend/app/reference_planner/fixtures/*.json", { eager: true, import: "default" }) as Record<string, PlanCase>;
const caseById = new Map(Object.values(fixtures).map((item) => [item.id, item]));
// Datasets whose working annotation is an AI run (the generic pipeline), not a human reference.
const generated = manifests.filter((d) => d.cases.length && caseById.get(d.cases[0])!.working_reference !== undefined
  && !(caseById.get(d.cases[0])!.working_reference in caseById.get(d.cases[0])!.references));

afterEach(() => vi.restoreAllMocks());

function savedPlan(planCase: PlanCase): RepairPlan {
  const outcomes = planCase.occurrences.map((occurrence) => ({ occurrence_id: occurrence.id, status: "retained", current: currentLabel(planCase, occurrence),
    proposed: currentLabel(planCase, occurrence), reason: "no decision applies", decided_by: [], conflicting: [], blocked: [], dispute: {} }));
  return { case_id: planCase.id, decisions: {}, counts: { changed: 0, retained: outcomes.length, blocked: 0, conflicting: 0, unresolved: 0 },
    outcomes, reach: {}, warnings: [], fingerprint: "test", committed: false } as unknown as RepairPlan;
}

function renderCase(planCase: PlanCase, occurrenceId: string) {
  vi.spyOn(referencePlanApi, "case").mockResolvedValue(planCase);
  vi.spyOn(referencePlanApi, "decisions").mockResolvedValue([]);
  vi.spyOn(referencePlanApi, "preview").mockResolvedValue(savedPlan(planCase));
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const selected = { annotation_id: `reference-plan:${occurrenceId}`, dataset_metadata: { occurrence_id: occurrenceId } };
  return render(<QueryClientProvider client={client}>
    <GovernanceProvider caseId={planCase.id} selectedCase={selected as never} onSelectOccurrence={vi.fn()}><DecisionMenu /><ReferenceEvidenceStrip /></GovernanceProvider>
  </QueryClientProvider>);
}

describe("datasets with an AI working annotation", () => {
  it("are integrated: at least one with a single reference and one with an annotator panel", () => {
    expect(generated.some((d) => !d.annotator_panel && d.annotation_versions.filter((v) => v.kind === "reference").length === 1)).toBe(true);
    expect(generated.some((d) => d.annotator_panel)).toBe(true);
  });

  describe.each(generated.map((d) => ({ id: d.id, dataset: d })))("$id", ({ dataset }) => {
    const cases = dataset.cases.map((id) => caseById.get(id)!);

    it("reads the AI run as the label under repair and invents no evidence", () => {
      for (const planCase of cases) {
        const roles = sourceRoles(planCase);
        expect(roles[0]).toMatchObject({ kind: "working", ai: true });
        for (const occurrence of planCase.occurrences) {
          const current = currentLabel(planCase, occurrence);
          expect(current).toEqual(occurrence.predictions.find((p) => p.source === planCase.working_reference)!.label);
          const rows = evidenceRows(planCase, occurrence).filter((row) => row.kind !== "working");
          // Only references that label this mention appear, and they differ exactly when their labels do.
          expect(rows.map((row) => row.source).sort()).toEqual(Object.keys(occurrence.references).sort());
          for (const row of rows) expect(row.differs).toBe(labelKey(row.label) !== labelKey(current));
        }
      }
    });

    it("never opens on a policy decision without two disagreeing human sources", () => {
      for (const planCase of cases)
        for (const occurrence of planCase.occurrences) expect(defaultAction(planCase, occurrence)).toBe("correct");
    });

    it("shows the annotator panel as counts, without naming annotators, only where the dataset has one", async () => {
      const planCase = cases[0];
      const occurrence = planCase.occurrences.find((item) => item.panel && item.panel.disagreement !== "none") ?? planCase.occurrences[0];
      renderCase(planCase, occurrence.id);
      expect(await screen.findByTestId("document-reader")).toBeInTheDocument();
      expect(screen.getByTestId("decision-action-correct")).toHaveAttribute("aria-pressed", "true");
      if (!dataset.annotator_panel) {
        expect(screen.queryByTestId("annotator-panel")).toBeNull();
        return;
      }
      const panel = screen.getByTestId("annotator-panel");
      expect(panel).toHaveAttribute("data-disagreement", occurrence.panel!.disagreement);
      const votes = within(panel).getAllByTestId("annotator-vote");
      expect(votes).toHaveLength(occurrence.panel!.votes.length);
      votes.forEach((vote, index) => expect(vote).toHaveTextContent(`${occurrence.panel!.votes[index].annotators} of ${occurrence.panel!.size}:`));
      expect(panel).toHaveTextContent("does not say which annotator chose what");
    });
  });
});
