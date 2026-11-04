/**
 * Interaction tests for the review workflow's presentation, run on more than one case so nothing
 * depends on a particular dataset: the document reader for text, the decision
 * state (draft / saved / applied), the consequence dock (plan vs machine boundary, never mixed),
 * petal inspection linked to View 2, and the default context grouping.
 */
import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useEffect, useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { boundaryDevelopmentRegion as developmentRegion } from "../test/developmentFixture";
import {
  bridgedCases,
  cases,
  mockPlannerApi,
  renderGoverned,
  stressPlans,
  type StressCase,
} from "../test/referencePlanFixtures";
import type { DecisionDraft } from "../types";
import { ConsequenceDock } from "../views/consequence-preview/ConsequenceDock";
import { AuthorityDecisionPanel } from "../views/evidence-workbench/AuthorityDecisionPanel";
import { ConsequenceOverlay } from "../views/petal-graph/consequence/ConsequenceOverlay";
import { foldGroups } from "../views/petal-graph/consequence/consequenceLayout";
import { SourceContextExplorer } from "../views/source-context/SourceContextExplorer";
import { useGovernance } from "./context";
import {
  defaultGrouping,
  groupCount,
  groupingOptions,
  MAX_PETALS,
} from "./model";

afterEach(() => vi.restoreAllMocks());

const draftFor = (id: StressCase): DecisionDraft => ({
  kind: "defer",
  scope: { kind: "annotation", occurrence_ids: [cases[id].occurrences[0].id] },
  rationale: "later",
});

function SetDraft({ draft }: { draft: DecisionDraft | null }) {
  const governance = useGovernance();
  useEffect(() => {
    if (governance && draft && !governance.draft) governance.setDraft(draft);
  }, [governance, draft]);
  return null;
}

describe("default context grouping", () => {
  it.each(["osce", "world-cup", "england", "washington"] as const)(
    "opens %s on the finest label-free grouping that fits the field",
    (id) => {
      const planCase = cases[id];
      const chosen = defaultGrouping(planCase);
      const groups = groupCount(planCase, chosen);
      const fitting = groupingOptions(planCase)
        .map((option) => groupCount(planCase, option))
        .filter((count) => count >= 2 && count <= MAX_PETALS);
      if (fitting.length) {
        expect(groups).toBe(Math.max(...fitting));
        expect(groups).toBeGreaterThanOrEqual(2);
      } else expect(chosen.key).toBe("document");
    },
  );

  it("folds groups beyond the field's capacity into one labelled petal", () => {
    const items = Array.from({ length: 22 }, (_, index) => ({
      caseId: `c${index}`,
      occurrenceId: `o${index}`,
      group: `g${index % 11}`,
      groupLabel: `g${index % 11}`,
      distance: 0.5,
    }));
    const folded = foldGroups(items);
    const groups = new Set(folded.map((item) => item.group));
    expect(groups.size).toBe(MAX_PETALS);
    expect(
      folded.find((item) => item.group === "__other__")?.groupLabel,
    ).toMatch(/^\d+ other documents$/);
  });

  it("folds one-mention groups together when there are several, so no petal holds a single mention", () => {
    const items = ["a", "a", "a", "b", "b", "c", "d", "e"].map((group, index) => ({
      caseId: `c${index}`,
      occurrenceId: `o${index}`,
      group,
      groupLabel: group,
      distance: 0.5,
    }));
    const sizes = new Map<string, number>();
    for (const item of foldGroups(items, "Subreddit")) sizes.set(item.groupLabel, (sizes.get(item.groupLabel) ?? 0) + 1);
    expect(Object.fromEntries(sizes)).toEqual({ a: 3, b: 2, "3 other subreddits": 3 });
  });
});

describe.each(["england", "washington"] as const)(
  "review workflow presentation (%s)",
  (id) => {
    const planCase = cases[id];
    const plans = stressPlans[id];

    it("reads a text source as a document, not as a synthetic table", async () => {
      mockPlannerApi(id, plans.saved, plans.saved);
      const bridged = bridgedCases(id);
      renderGoverned(
        <SourceContextExplorer
          selectedCaseId={bridged[0].annotation_id}
          filter={null}
          onStepFilter={vi.fn()}
          onClearFilter={vi.fn()}
          item={bridged[0]}
        />,
        id,
        planCase.occurrences[0].id,
      );
      const reader = await screen.findByTestId("document-reader");
      expect(screen.getByTestId("source-diagnosis")).toHaveAttribute(
        "data-source-kind",
        "text",
      );
      expect(
        screen.getByRole("heading", { name: /2 Document Context/ }),
      ).toBeInTheDocument();
      expect(
        within(reader).getByText(planCase.occurrences[0].surface, {
          selector: "mark",
        }),
      ).toBeInTheDocument();
      // The document id is provenance: on hover, not in the reading view.
      expect(
        within(reader).getByRole("heading", { level: 3 }).getAttribute("title"),
      ).toContain(planCase.occurrences[0].document_id);
      expect(screen.queryByTestId("selected-source-cell")).toBeNull();
    });

    it("needs no action to leave an annotation as it is, and never presents saving as applying", async () => {
      mockPlannerApi(id, plans.saved, plans.correct);
      renderGoverned(
        <AuthorityDecisionPanel />,
        id,
        planCase.occurrences[0].id,
      );
      expect(
        await screen.findByTestId("authority-decision-form"),
      ).toHaveAttribute("data-stage", "incomplete");
      expect(screen.getByTestId("preview-reference-decision")).toBeDisabled();
      expect(screen.getByTestId("save-reference-decision")).toBeDisabled();
      expect(screen.getByTestId("decision-status-note")).toHaveAttribute(
        "title",
        expect.stringContaining("never changes an annotation"),
      );
      expect(screen.getByTestId("decision-status-note")).toHaveAttribute(
        "title",
        expect.stringContaining("Applying repairs is not available"),
      );
      expect(screen.queryByText(/^Applied/)).toBeNull();
    });

    it("shows one kind of consequence at a time, following the latest action, with Apply disabled", async () => {
      mockPlannerApi(id, plans.saved, plans.correct);
      const user = userEvent.setup();
      function Harness() {
        const [correction, setCorrection] = useState<string | null>(null);
        const [draft, setDraft] = useState<DecisionDraft | null>(null);
        return (
          <>
            <SetDraft draft={draft} />
            <button type="button" onClick={() => setCorrection("c1")}>
              correct
            </button>
            <button type="button" onClick={() => setDraft(draftFor(id))}>
              draft
            </button>
            <ConsequenceDock
              correctionKey={correction}
              renderMachine={(switcher) => (
                <section data-testid="machine-panel">{switcher}machine</section>
              )}
            />
          </>
        );
      }
      renderGoverned(<Harness />, id, planCase.occurrences[0].id);
      await waitFor(() =>
        expect(screen.getByTestId("consequence-dock")).toHaveAttribute(
          "data-dock",
          "plan",
        ),
      );
      expect(await screen.findByTestId("apply-repairs")).toBeDisabled();
      expect(screen.queryByTestId("machine-panel")).toBeNull();
      await user.click(screen.getByRole("button", { name: "correct" })); // an entity correction: machine boundary
      expect(screen.getByTestId("consequence-dock")).toHaveAttribute(
        "data-dock",
        "machine",
      );
      expect(screen.queryByTestId("plan-impact")).toBeNull();
      await user.click(screen.getByRole("button", { name: "draft" })); // a governed decision: the plan
      await waitFor(() =>
        expect(screen.getByTestId("consequence-dock")).toHaveAttribute(
          "data-dock",
          "plan",
        ),
      );
      await waitFor(() =>
        expect(screen.getByTestId("plan-impact")).toHaveAttribute(
          "data-state",
          "preview",
        ),
      );
      await user.click(screen.getByTestId("consequence-dock-machine")); // and the reviewer can always choose
      expect(screen.getByTestId("machine-panel")).toBeInTheDocument();
    });

    it("inspecting a petal highlights its mentions and selects one (linked to View 2)", async () => {
      mockPlannerApi(id, plans.saved, plans.saved);
      const bridged = bridgedCases(id);
      const onSelect = vi.fn();
      function Probe() {
        const governance = useGovernance();
        return (
          <span data-testid="probe">
            {governance?.highlight
              ? `${governance.highlight.label}|${governance.highlight.ids.length}`
              : ""}
          </span>
        );
      }
      renderGoverned(
        <>
          <ConsequenceOverlay
            cases={bridged}
            selectedCaseId={bridged[0].annotation_id}
            onCaseSelect={vi.fn()}
          />
          <Probe />
        </>,
        id,
        planCase.occurrences[0].id,
        onSelect,
      );
      const petals = await screen.findAllByTestId(/^overlay-petal-/);
      const petal =
        petals.find((item) => !item.hasAttribute("data-focus-only")) ??
        petals[0];
      fireEvent.keyDown(petal, { key: "Enter" });
      await waitFor(() =>
        expect(screen.getByTestId("probe").textContent).toMatch(/\|\d+$/),
      );
      const [label, count] = screen
        .getByTestId("probe")
        .textContent!.split("|");
      expect(label).toMatch(
        new RegExp(`^${defaultGrouping(planCase).label}: `),
      );
      expect(Number(count)).toBeGreaterThan(0);
      expect(onSelect).toHaveBeenCalled();
    });
  },
);

describe("source context for ordinary table regions", () => {
  it("keeps the table renderer when no governed text case is open", () => {
    const item = developmentRegion.cases[0];
    render(
      <SourceContextExplorer
        selectedCaseId={item.annotation_id}
        filter={null}
        onStepFilter={vi.fn()}
        onClearFilter={vi.fn()}
        item={item}
      />,
    );
    expect(screen.getByTestId("source-diagnosis")).toHaveAttribute(
      "data-source-kind",
      "table",
    );
    expect(
      screen.getByRole("heading", { name: /2 Table Context/ }),
    ).toBeInTheDocument();
  });
});
