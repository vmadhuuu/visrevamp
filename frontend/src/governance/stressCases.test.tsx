/**
 * Generality stress tests: the SAME components and interactions on four distinct annotation
 * problems (development cases from AIDA CoNLL dev; none is special-cased in the UI):
 * - osce:       NIL / reference disagreement (two references, two AI sources)
 * - world-cup:  granularity ambiguity (edition vs series)
 * - england:    multi-target interpretation across context groups
 * - washington: ordinary corrections with ONE AI source and NO reference
 * Plans are recorded real planner output, built the same way for every case.
 */
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useEffect } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  bridgedCases,
  cases,
  mockPlannerApi,
  renderGoverned,
  stressPlans,
  type StressCase,
} from "../test/referencePlanFixtures";
import type { DecisionDraft, PlanCase, PlanOccurrence } from "../types";
import { PlanConsequencePanel } from "../views/consequence-preview/ConsequencePreview";
import { AuthorityDecisionPanel } from "../views/evidence-workbench/EvidenceWorkbench";
import { GovernanceOverview } from "../views/opportunity-overview/OpportunityOverview";
import { ConsequenceOverlay } from "../views/petal-graph/consequence/ConsequenceOverlay";
import { overlayItems } from "../views/petal-graph/consequence/consequenceModel";
import { ReferenceEvidenceStrip } from "../views/source-context/SourceContextExplorer";
import { useGovernance } from "./context";
import {
  actionKinds,
  KIND_CHOICE,
  labelKey,
  labelOptions,
} from "./decisionForm";
import {
  currentLabel,
  groupingOptions,
  groupOf,
  humansDisagree,
  interpretations,
  MAX_PETALS,
  problemPatterns,
  sourceRoles,
} from "./model";
import { interpretationTargets } from "./textModel";

afterEach(() => vi.restoreAllMocks());

const STRESS: Array<{ id: StressCase; problem: string }> = [
  { id: "osce", problem: "NIL / reference disagreement" },
  { id: "world-cup", problem: "granularity ambiguity" },
  { id: "england", problem: "multi-target interpretation" },
  {
    id: "washington",
    problem: "ordinary corrections, one AI source, no reference",
  },
];

/** A mention with something to choose between: more than one label option, else the first. */
const pick = (planCase: PlanCase): PlanOccurrence =>
  planCase.occurrences.find(
    (item) => labelOptions(planCase, item).length > 2,
  ) ?? planCase.occurrences[0];

/** Stands in for View 3 in tests that need a draft without the form. */
function Draft({ draft }: { draft: DecisionDraft }) {
  const governance = useGovernance();
  useEffect(() => {
    if (governance && !governance.draft) governance.setDraft(draft);
  }, [governance, draft]);
  return null;
}

const lastDraft = (preview: ReturnType<typeof mockPlannerApi>["preview"]) => {
  const calls = preview.mock.calls.filter(
    ([, body]) => body.draft_decisions.length,
  );
  return calls[calls.length - 1]?.[1].draft_decisions[0];
};

describe.each(STRESS)("$id ($problem)", ({ id }) => {
  const planCase = cases[id];
  const plans = stressPlans[id];

  it("reads into the general model: optional references, label-free groupings, patterns", () => {
    const roles = sourceRoles(planCase);
    expect(roles[0]).toMatchObject({
      name: planCase.working_reference,
      kind: "working",
    });
    expect(roles.filter((role) => role.kind === "reference").length).toBe(
      Object.keys(planCase.references).length - 1,
    );
    const options = groupingOptions(planCase);
    expect(options[0].key).toBe("document");
    for (const option of options.slice(1)) {
      const values = new Set(
        planCase.occurrences.map((item) => item.features[option.feature!]),
      );
      expect(values.size).toBeGreaterThanOrEqual(2);
      expect(values.size).toBeLessThanOrEqual(12);
    }
    for (const option of options)
      expect(
        interpretations(planCase, option).reduce(
          (sum, group) => sum + group.occurrences.length,
          0,
        ),
      ).toBe(planCase.occurrences.length);
    for (const pattern of problemPatterns(planCase, options[0])) {
      expect(pattern.occurrenceIds.length).toBeGreaterThan(0);
      expect(labelKey(pattern.from)).not.toBe(labelKey(pattern.to));
    }
  });

  it("offers entity cards, scope chips and policies on demand, and previews without writing", async () => {
    const occurrence = pick(planCase);
    const api = mockPlannerApi(id, plans.saved, plans.correct);
    // The shared grouping, as View 4's petal menu (or View 2's Sources tab) sets it.
    function Grouping() {
      const governance = useGovernance();
      return (
        <>
          {groupingOptions(planCase).map((option) => (
            <button
              key={option.key}
              type="button"
              onClick={() => governance?.setGroupingKey(option.key)}
            >
              group by {option.key}
            </button>
          ))}
        </>
      );
    }
    renderGoverned(
      <>
        <Grouping />
        <ReferenceEvidenceStrip />
        <AuthorityDecisionPanel />
      </>,
      id,
      occurrence.id,
    );
    const user = userEvent.setup();
    // Up to three entity cards, the current one first; nothing chosen and no Defer.
    const cards = within(
      await screen.findByRole("radiogroup", { name: "Entity" }),
    ).getAllByTestId("entity-card");
    const targets = interpretationTargets(planCase, occurrence);
    expect(cards.map((card) => card.getAttribute("data-key"))).toEqual(
      targets.slice(0, 3).map((target) => target.key),
    );
    expect(cards[0]).toHaveAttribute("data-current", "true");
    expect(screen.queryByRole("button", { name: "Defer" })).toBeNull();
    // A policy question only where human sources disagree; policies otherwise under one closed control.
    expect(Boolean(screen.queryByTestId("policy-question"))).toBe(
      humansDisagree(planCase, occurrence),
    );
    await user.click(screen.getByText("Policy & authority"));
    expect(
      within(screen.getByRole("group", { name: "Decision kind" }))
        .getAllByRole("button")
        .map((button) => button.textContent),
    ).toEqual(actionKinds("policy", planCase).map((kind) => KIND_CHOICE[kind])); // only what the evidence supports

    // An ordinary correction on this mention, to an entity a source or the AI's candidates offer.
    const current = labelKey(currentLabel(planCase, occurrence));
    let card = cards.find(
      (item) => ![current, "nil:"].includes(item.getAttribute("data-key")!),
    );
    if (!card) {
      await user.click(screen.getByTestId("other-entity"));
      card = within(
        screen.getByRole("radiogroup", { name: "Other entity" }),
      ).getAllByTestId("candidate-card")[0];
    }
    const target = card.getAttribute("data-key")!;
    await user.click(card);
    expect(card).toHaveAttribute("aria-checked", "true");
    expect(screen.getByTestId("scope-choice-annotation")).toHaveAttribute(
      "aria-checked",
      "true",
    );
    await user.type(screen.getByLabelText("Rationale"), "reviewed");
    expect(lastDraft(api.preview)).toBeUndefined(); // nothing is previewed until asked
    await user.click(screen.getByTestId("preview-reference-decision"));
    await waitFor(() =>
      expect(lastDraft(api.preview)).toMatchObject({
        kind: "explicit_label",
        scope: { kind: "annotation", occurrence_ids: [occurrence.id] },
      }),
    );
    expect(labelKey(lastDraft(api.preview)!.label)).toBe(target);

    // A wider scope for the same correction: this mention's context group, if the data offer a grouping feature.
    const feature = groupingOptions(planCase).find((option) => option.feature);
    if (feature) {
      fireEvent.click(
        screen.getByRole("button", { name: `group by ${feature.key}` }),
      );
      await user.click(
        screen.getByRole("radio", {
          name: new RegExp(`^This ${feature.label}:`),
        }),
      );
      await user.click(screen.getByTestId("preview-reference-decision"));
      await waitFor(() =>
        expect(lastDraft(api.preview)?.scope).toMatchObject({
          kind: "subgroup",
          conditions: [
            {
              field: "feature",
              key: feature.feature,
              op: "equals",
              value: occurrence.features[feature.feature!],
            },
          ],
        }),
      );
      expect(lastDraft(api.preview)?.kind).toBe("explicit_label");
    }
    expect(api.create).not.toHaveBeenCalled();
    expect(api.revert).not.toHaveBeenCalled();
    expect(api.retract).not.toHaveBeenCalled();
  });

  it("shows the same consequences in View 4 and the consequence panel, per context group, on stable positions", async () => {
    mockPlannerApi(id, plans.saved, plans.byGroup);
    const draft: DecisionDraft = {
      kind: "defer",
      scope: {
        kind: "annotation",
        occurrence_ids: [planCase.occurrences[0].id],
      },
      rationale: "stand-in",
    };
    const bridged = bridgedCases(id);
    renderGoverned(
      <>
        <Draft draft={draft} />
        <ConsequenceOverlay
          cases={bridged}
          selectedCaseId={bridged[0].annotation_id}
          onCaseSelect={vi.fn()}
        />
        <PlanConsequencePanel />
      </>,
      id,
      planCase.occurrences[0].id,
    );
    await waitFor(() =>
      expect(screen.getByTestId("plan-impact")).toHaveAttribute(
        "data-state",
        "preview",
      ),
    );
    const plan = plans.byGroup;
    for (const status of [
      "changed",
      "retained",
      "blocked",
      "conflicting",
      "unresolved",
    ] as const) {
      // View 4's boundary strip always lists "changed" (zero repairs is an answer) and the other outcomes
      // when they occur; the dock carries all five (for assistive technology).
      if (plan.counts[status] > 0 || status === "changed")
        await waitFor(() =>
          expect(screen.getByTestId(`overlay-count-${status}`)).toHaveAttribute(
            "data-count",
            String(plan.counts[status]),
          ),
        );
      else expect(screen.queryByTestId(`overlay-count-${status}`)).toBeNull();
      expect(screen.getByTestId(`plan-impact-count-${status}`)).toHaveAttribute(
        "data-count",
        String(plan.counts[status]),
      );
    }
    // Petal bands account for every mention's outcome, petal by petal.
    const bandTotal = () =>
      screen
        .getAllByTestId(/^overlay-band-status-/)
        .map((band) =>
          Object.values(
            JSON.parse(band.getAttribute("data-distribution")!) as Record<
              string,
              number
            >,
          ).reduce((a, b) => a + b, 0),
        )
        .reduce((a, b) => a + b, 0);
    expect(bandTotal()).toBe(planCase.occurrences.length);
    // Configurable grouping: petals follow the chosen label-free feature; positions do not depend on A or B.
    for (const option of groupingOptions(planCase)) {
      fireEvent.change(screen.getByTestId("overlay-grouping"), {
        target: { value: option.key },
      });
      const petals = new Set(
        overlayItems(planCase, bridged, (item) => groupOf(option, item), option.label).map((item) => item.group),
      );
      expect(petals.size).toBeLessThanOrEqual(MAX_PETALS);
      await waitFor(() =>
        expect(screen.getAllByTestId(/^overlay-petal-/)).toHaveLength(petals.size),
      ); // one-mention groups and groups beyond MAX_PETALS fold into one petal
      expect(bandTotal()).toBe(planCase.occurrences.length);
      const positions = () =>
        screen
          .getAllByTestId(/^overlay-case-/)
          .map(
            (node) =>
              `${node.getAttribute("data-case-id")}@${node.getAttribute("transform")}`,
          )
          .sort();
      const onB = positions();
      fireEvent.click(screen.getByTestId("overlay-show-A"));
      expect(positions()).toEqual(onB);
      fireEvent.click(screen.getByTestId("overlay-show-B"));
    }
    // Per context group: each petal's inspector lists exactly its occurrences, and its outcome
    // counts add up, petal by petal, to the planner's count shown in View 4 and the dock.
    const status = (["changed", "retained"] as const).find(
      (item) => plan.counts[item] > 0,
    )!;
    let perPetal = 0;
    for (const petal of screen.getAllByTestId(/^overlay-petal-/)) {
      fireEvent.click(petal);
      const inspector = await screen.findByTestId("inspector-petal");
      expect(within(inspector).getByTestId("inspector-group-occurrences").querySelectorAll("li")).toHaveLength(Number(petal.getAttribute("data-count")));
      const chip = within(within(inspector).getByTestId("inspector-petal-outcomes")).queryAllByRole("button")
        .find((button) => button.textContent?.startsWith(status));
      perPetal += chip ? Number(chip.textContent!.replace(/\D+/g, "")) : 0;
    }
    expect(perPetal).toBe(plan.counts[status]);
  });

  it("ranks disagreement patterns in View 1 and highlights their mentions in View 2", async () => {
    mockPlannerApi(id, plans.saved, plans.saved);
    renderGoverned(
      <>
        <GovernanceOverview />
        <ReferenceEvidenceStrip />
      </>,
      id,
      planCase.occurrences[0].id,
    );
    await waitFor(() =>
      expect(screen.getAllByTestId(/^population-/)).toHaveLength(
        Object.keys(cases).length,
      ),
    );
    const patterns = problemPatterns(planCase, groupingOptions(planCase)[0]);
    const shown = screen.queryAllByTestId("disagreement-pattern");
    expect(shown).toHaveLength(Math.min(5, patterns.length)); // the top five; the rest behind "Show all"
    if (patterns.length > 5) {
      fireEvent.click(screen.getByTestId("patterns-toggle"));
      expect(screen.getAllByTestId("disagreement-pattern")).toHaveLength(
        patterns.length,
      );
    }
    if (!patterns.length) return; // one AI source and no reference: nothing disagrees, nothing is invented
    expect(
      screen
        .getAllByTestId("disagreement-pattern")
        .map((item) => Number(item.getAttribute("data-mentions"))),
    ).toEqual(patterns.map((pattern) => pattern.occurrenceIds.length));
    await userEvent.click(within(shown[0]).getByRole("button"));
    await userEvent.click(screen.getByTestId("view2-tab-sources"));
    await waitFor(() =>
      expect(
        screen
          .getAllByTestId("matrix-mention")
          .filter((column) => column.hasAttribute("data-highlighted")),
      ).toHaveLength(patterns[0].occurrenceIds.length),
    );
  });
});

describe("no case-specific logic in the governance UI", () => {
  it("contains none of the stress cases' names, surfaces, entities, sources or context values", () => {
    // The governance UI's own source files (not tests), read as text by Vite.
    const sources = import.meta.glob(
      [
        "./*.ts",
        "./*.tsx",
        "../views/evidence-workbench/AuthorityDecisionPanel.tsx",
        "../views/source-context/ReferenceEvidenceStrip.tsx",
        "../views/opportunity-overview/GovernanceOverview.tsx",
        "../views/consequence-preview/PlanConsequencePanel.tsx",
        "../views/petal-graph/consequence/*.ts",
        "../views/petal-graph/consequence/*.tsx",
        "!./**/*.test.ts",
        "!./**/*.test.tsx",
        "!../**/*.test.ts",
        "!../**/*.test.tsx",
      ],
      { query: "?raw", import: "default", eager: true },
    ) as Record<string, string>;
    expect(Object.keys(sources).length).toBeGreaterThan(8);
    const terms = new Set<string>();
    for (const planCase of Object.values(cases)) {
      [
        planCase.id,
        planCase.title,
        ...Object.keys(planCase.references),
      ].forEach((term) => terms.add(term));
      for (const occurrence of planCase.occurrences) {
        terms.add(occurrence.surface);
        Object.values(occurrence.features)
          .filter((value) => value.length >= 4)
          .forEach((value) => terms.add(value));
        for (const label of [
          ...Object.values(occurrence.references),
          ...occurrence.predictions.map((prediction) => prediction.label),
        ])
          if (label.kind === "entity") {
            terms.add(label.id);
            if (label.title) terms.add(label.title);
          }
      }
    }
    const escape = (term: string) =>
      term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const found = Object.entries(sources).flatMap(([file, text]) =>
      [...terms]
        .filter(
          (term) =>
            term.length >= 3 && new RegExp(`\\b${escape(term)}\\b`).test(text),
        )
        .map((term) => `${file}: ${term}`),
    );
    expect(found).toEqual([]);
  });
});
