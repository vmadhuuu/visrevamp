/**
 * The governance UI on datasets built by the generic text pipeline (backend fixtures with an AI
 * working source, optional references and optional anonymous annotator panels). Datasets and cases
 * are discovered from the manifests, so nothing here names a dataset, mention or entity.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { referencePlanApi } from "../services/referencePlanApi";
import type { PlanCase, PlanDataset, RepairPlan } from "../types";
import { ReferenceEvidenceStrip } from "../views/source-context/ReferenceEvidenceStrip";
import userEvent from "@testing-library/user-event";
import { AuthorityDecisionPanel } from "../views/evidence-workbench/AuthorityDecisionPanel";
import { defaultAction, labelKey } from "./decisionForm";
import { GovernanceProvider } from "./GovernanceContext";
import { currentLabel, evidenceRows, sourceRoles } from "./model";

const manifests = Object.values(
  import.meta.glob(
    "../../../backend/app/reference_planner/fixtures/datasets/*.json",
    { eager: true, import: "default" },
  ),
) as PlanDataset[];
const fixtures = import.meta.glob(
  "../../../backend/app/reference_planner/fixtures/*.json",
  { eager: true, import: "default" },
) as Record<string, PlanCase>;
const caseById = new Map(
  Object.values(fixtures).map((item) => [item.id, item]),
);
// Datasets whose working annotation is an AI run (the generic pipeline), not a human reference.
const generated = manifests.filter(
  (d) =>
    d.cases.length &&
    caseById.get(d.cases[0])!.working_reference !== undefined &&
    !(
      caseById.get(d.cases[0])!.working_reference in
      caseById.get(d.cases[0])!.references
    ),
);

afterEach(() => vi.restoreAllMocks());

function savedPlan(planCase: PlanCase): RepairPlan {
  const outcomes = planCase.occurrences.map((occurrence) => ({
    occurrence_id: occurrence.id,
    status: "retained",
    current: currentLabel(planCase, occurrence),
    proposed: currentLabel(planCase, occurrence),
    reason: "no decision applies",
    decided_by: [],
    conflicting: [],
    blocked: [],
    dispute: {},
  }));
  return {
    case_id: planCase.id,
    decisions: {},
    counts: {
      changed: 0,
      retained: outcomes.length,
      blocked: 0,
      conflicting: 0,
      unresolved: 0,
    },
    outcomes,
    reach: {},
    warnings: [],
    fingerprint: "test",
    committed: false,
  } as unknown as RepairPlan;
}

function renderCase(planCase: PlanCase, occurrenceId: string) {
  vi.spyOn(referencePlanApi, "case").mockResolvedValue(planCase);
  vi.spyOn(referencePlanApi, "decisions").mockResolvedValue([]);
  vi.spyOn(referencePlanApi, "preview").mockResolvedValue(savedPlan(planCase));
  vi.spyOn(referencePlanApi, "datasets").mockResolvedValue(manifests);
  vi.spyOn(referencePlanApi, "cases").mockResolvedValue(
    manifests.flatMap((d) =>
      d.cases.map((id) => ({
        ...caseById.get(id)!,
        occurrence_count: 0,
        document_count: 0,
        dataset_id: d.id,
      })),
    ),
  );
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const selected = {
    annotation_id: `reference-plan:${occurrenceId}`,
    dataset_metadata: { occurrence_id: occurrenceId },
  };
  return render(
    <QueryClientProvider client={client}>
      <GovernanceProvider
        caseId={planCase.id}
        selectedCase={selected as never}
        onSelectOccurrence={vi.fn()}
      >
        <ReferenceEvidenceStrip />
        <AuthorityDecisionPanel />
      </GovernanceProvider>
    </QueryClientProvider>,
  );
}

describe("datasets with an AI working annotation", () => {
  it("are integrated: text and tables, with their evaluation gold withheld and no reference shown", () => {
    const bare = generated.filter(
      (d) =>
        (d.evaluation_withheld ?? []).length > 0 &&
        !d.annotation_versions.some((v) => v.kind === "reference"),
    );
    expect(new Set(bare.map((d) => d.modality))).toEqual(new Set(["text", "table"]));
    // Withheld gold is never a reviewer-visible source or panel.
    for (const d of bare)
      for (const id of d.cases)
        for (const occurrence of caseById.get(id)!.occurrences) {
          expect(occurrence.references ?? {}).toEqual({});
          expect(occurrence.panel).toBeUndefined();
        }
  });

  describe.each(generated.map((d) => ({ id: d.id, dataset: d })))(
    "$id",
    ({ dataset }) => {
      const cases = dataset.cases.map((id) => caseById.get(id)!);

      it("reads the AI run as the label under repair and invents no evidence", () => {
        for (const planCase of cases) {
          const roles = sourceRoles(planCase);
          expect(roles[0]).toMatchObject({ kind: "working", ai: true });
          for (const occurrence of planCase.occurrences) {
            const current = currentLabel(planCase, occurrence);
            expect(current).toEqual(
              occurrence.predictions.find(
                (p) => p.source === planCase.working_reference,
              )!.label,
            );
            const rows = evidenceRows(planCase, occurrence).filter(
              (row) => row.kind !== "working",
            );
            // Only references that label this mention appear, and they differ exactly when their labels do.
            expect(rows.map((row) => row.source).sort()).toEqual(
              Object.keys(occurrence.references).sort(),
            );
            for (const row of rows)
              expect(row.differs).toBe(
                labelKey(row.label) !== labelKey(current),
              );
          }
        }
      });

      it("never opens on a policy decision without two disagreeing human sources", () => {
        for (const planCase of cases)
          for (const occurrence of planCase.occurrences)
            expect(["keep", "correct"]).toContain(
              defaultAction(planCase, occurrence),
            );
      });

      it("compares by role and name, and shows annotator evidence as separate questions, only where the dataset has it", async () => {
        const planCase = cases[0];
        const occurrence =
          planCase.occurrences.find(
            (item) => item.panel && item.panel.disagreement !== "none",
          ) ?? planCase.occurrences[0];
        renderCase(planCase, occurrence.id);
        // The source in its medium: a document reader for text, the cell's place for a table.
        expect(
          await screen.findByTestId(
            planCase.medium === "table" ? "cell-source" : "document-reader",
          ),
        ).toBeInTheDocument();
        // A split panel or a single reference never raises a policy question by itself.
        expect(
          await screen.findByTestId("governance-controls"),
        ).not.toHaveAttribute("open");
        expect(screen.queryByTestId("policy-question")).toBeNull();
        // The AI annotation is named by role, then by the manifest's name for it.
        const working = dataset.annotation_versions.find(
          (v) => v.source === planCase.working_reference,
        )!;
        const current = screen
          .getAllByTestId("comparison-row")
          .find((row) => row.hasAttribute("data-current"))!;
        expect(current).toHaveAttribute(
          "data-source",
          planCase.working_reference,
        );
        await waitFor(() => expect(current).toHaveTextContent(working.label));
        if (!dataset.annotator_panel) {
          expect(screen.queryByTestId("annotator-panel")).toBeNull();
          return;
        }
        const panel = screen.getByTestId("annotator-panel");
        const votes = occurrence.panel!;
        expect(panel).toHaveAttribute("data-disagreement", votes.disagreement);
        // Published counts only: one count per label chosen, and how many marked no mention here.
        const unmarked = votes.size - votes.marked_by;
        if (unmarked > 0)
          expect(
            within(panel).getByTestId("annotator-detection"),
          ).toHaveTextContent(`${unmarked}/${votes.size}No mention marked`);
        else
          expect(within(panel).queryByTestId("annotator-detection")).toBeNull();
        const entities = new Set(
          votes.votes.map((vote) => labelKey(vote.label)),
        );
        expect(screen.getAllByTestId("annotator-vote")).toHaveLength(
          entities.size,
        );
        screen
          .getAllByTestId("annotator-vote")
          .forEach((vote) =>
            expect(vote.textContent).toMatch(new RegExp(`^\\d/${votes.size}`)),
          );
      });

      it("lets a policy follow the evidence there is, without a second reference", async () => {
        const references = dataset.annotation_versions.filter(
          (v) => v.kind === "reference",
        );
        const planCase = cases[0];
        renderCase(planCase, planCase.occurrences[0].id);
        const user = userEvent.setup();
        await user.click(await screen.findByText("Policy & authority"));
        const kinds = within(
          screen.getByRole("group", { name: "Decision kind" }),
        )
          .getAllByRole("button")
          .map((button) => button.textContent);
        // With nothing but the AI run under review there is no other source to follow.
        if (!references.length) {
          expect(kinds).toEqual(["NIL policy", "Rule out an entity"]);
          return;
        }
        expect(kinds).toEqual([
          "Follow a source",
          "NIL policy",
          "Rule out an entity",
        ]);
        await user.click(
          within(
            screen.getByRole("group", { name: "Decision kind" }),
          ).getByRole("button", { name: "Follow a source" }),
        );
        // The source to follow defaults to the first source other than the one under review.
        const chips = screen.getByRole("radiogroup", {
          name: "Source to follow",
        });
        const chosen = within(chips).getByRole("radio", { checked: true });
        expect(chosen).toHaveAttribute(
          "data-testid",
          `source-chip-${references[0].source}`,
        );
        await waitFor(() =>
          expect(chosen).toHaveTextContent(references[0].label),
        );
        expect(screen.getByTestId("decision-sentence")).toHaveTextContent(
          "Follow",
        );
        await user.type(
          screen.getByLabelText("Rationale"),
          "the reference is the authority here",
        );
        await user.click(screen.getByTestId("preview-reference-decision"));
        await waitFor(() =>
          expect(referencePlanApi.preview).toHaveBeenLastCalledWith(
            planCase.id,
            {
              draft_decisions: [
                expect.objectContaining({
                  kind: "select_reference",
                  reference: references[0].source,
                }),
              ],
            },
          ),
        );
        await waitFor(() =>
          expect(screen.getByTestId("authority-decision-form")).toHaveAttribute(
            "data-stage",
            "previewed",
          ),
        );
        expect(screen.getByTestId("saved-decisions")).not.toHaveAttribute(
          "open",
        ); // history stays out of the way
      });

      it("tells mention-detection disagreement apart from NIL, and says when a mention has no reference label", async () => {
        if (!dataset.annotator_panel) return;
        const found = cases
          .flatMap((planCase) =>
            planCase.occurrences.map((occurrence) => ({
              planCase,
              occurrence,
            })),
          )
          .find(
            ({ occurrence }) =>
              occurrence.panel &&
              occurrence.panel.marked_by < occurrence.panel.size &&
              !Object.keys(occurrence.references).length,
          );
        expect(
          found,
          "a mention only some annotators marked, with no majority label",
        ).toBeTruthy();
        renderCase(found!.planCase, found!.occurrence.id);
        const detection = await screen.findByTestId("annotator-detection");
        expect(detection).toHaveTextContent(
          `${found!.occurrence.panel!.size - found!.occurrence.panel!.marked_by}/${found!.occurrence.panel!.size}No mention marked`,
        );
        expect(screen.getByTestId("evidence-unlabelled")).toHaveTextContent(
          "No label",
        );
        // The NIL / no-mention distinction is a definition on demand, not repeated in the view.
        expect(screen.queryByTestId("nil-vs-mention-note")).toBeNull();
        await userEvent.hover(screen.getByTestId("comparison-info"));
        expect(
          await screen.findByTestId("nil-vs-mention-note"),
        ).toHaveTextContent("NIL is different");
        // View 3: annotators who marked no mention are shown apart from the entity cards, never as NIL support.
        const { size, marked_by } = found!.occurrence.panel!;
        expect(screen.getByTestId("card-no-mention")).toHaveTextContent(
          `${size - marked_by}/${size} did not mark a mention`,
        );
        expect(screen.getByTestId("card-no-mention")).toHaveAttribute(
          "title",
          expect.stringContaining("different from NIL"),
        );
        const nilCard = screen
          .getAllByTestId("entity-card")
          .find((card) => card.getAttribute("data-key") === "nil:");
        const nilVotes = found!.occurrence
          .panel!.votes.filter((vote) => vote.label.kind === "nil")
          .reduce((sum, vote) => sum + vote.annotators, 0);
        if (nilCard)
          expect(
            within(nilCard).queryByTestId("card-annotators")?.textContent ?? "",
          ).toBe(nilVotes ? `${nilVotes}/${size}` : "");
      });
    },
  );
});
