import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useEffect } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { useGovernance } from "../../../governance/context";
import { bridgedCases, mockPlannerApi, plans, renderGoverned, savedDecision, stressPlans, cases } from "../../../test/referencePlanFixtures";
import type { DecisionDraft, Challenge, Compilation, EligibilityStatus, PlanCase, WhatIf, WhatIfDiff, VerificationResult } from "../../../types";
import { ConsequenceOverlay } from "./ConsequenceOverlay";
import { referencePlanApi } from "../../../services/referencePlanApi";
import recorded from "../../../test/compilationFixture.json";
import { AuthorityDecisionPanel } from "../../evidence-workbench/EvidenceWorkbench";
import { changeKind, refinementMarks, rippleByGroup, conditionPhrase, appliesIn, compareOutcomes, entityDistribution, groupSummary, overlapParts, overlayOutcomes, targetLegend, TARGET_HUES, consequenceLayout, contextDistance, contextSeed, overlayItems, proposedEntityItems, originBands, effectiveTargetKey, clusterCount, contextGroups, type OverlayOutcome, contrastingExamples, nearestContexts, sourceKeys } from "./consequenceModel";
import { groupingOptions, groupOf } from "../../../governance/model";

describe("ConsequenceOverlay", () => {
  afterEach(() => vi.restoreAllMocks());

  const OSCE = { kind: "corpus" as const, surface: "OSCE", justification: "one organisation; one policy" };
  const WALL = { kind: "corpus" as const, surface: "Wall Street", justification: "one expert reference" };
  const linkPolicy: DecisionDraft = { kind: "nil_policy", nil_policy: "link_from_sources", sources: ["refined"], scope: OSCE, rationale: "link what ReFinED links" };
  const savedClean = savedDecision({ kind: "select_reference", reference: "cleanconll", rationale: "CleanCoNLL governs OSCE", scope: OSCE }, { id: "dec_saved" });

  /** Stands in for View 3: puts a draft decision into the shared governance state. */
  function Draft({ draft }: { draft: DecisionDraft | null }) {
    const governance = useGovernance();
    useEffect(() => {
      if (governance && JSON.stringify(governance.draft) !== JSON.stringify(draft)) governance.setDraft(draft);
    }, [governance, draft]);
    return null;
  }

  const transforms = () => Object.fromEntries(screen.getAllByTestId(/^overlay-case-/).map((node) => [node.getAttribute("data-case-id"), node.getAttribute("transform")]));

  function renderOverlay(caseId: "osce" | "wall-street" | "england", draft: DecisionDraft | null, onCaseSelect = vi.fn()) {
    const cases = bridgedCases(caseId);
    const onSelect = vi.fn();
    renderGoverned(<><Draft draft={draft} /><ConsequenceOverlay cases={cases} selectedCaseId={cases[0].annotation_id} onCaseSelect={onCaseSelect} /></>, caseId, cases[0].dataset_metadata.occurrence_id as string, onSelect);
    return { cases, onCaseSelect, onSelect };
  }

  describe("View 4 consequence overlay", () => {
    it("shows conflicts on the field, in the petal and in the A/B list, without writing anything (OSCE)", async () => {
      const api = mockPlannerApi("osce", plans.osceSavedCleanconll, plans.osceNilPolicyConflictPreview, [savedClean]);
      renderOverlay("osce", linkPolicy);
      await waitFor(() => expect(screen.getByTestId("overlay-count-conflicting")).toHaveAttribute("data-count", "3"));
      const conflicts = screen.getAllByTestId(/^overlay-case-/).filter((node) => node.getAttribute("data-status") === "conflicting");
      expect(conflicts).toHaveLength(3);
      for (const node of conflicts) {
        expect(node.querySelector("[data-ring='split']")).not.toBeNull();
        expect(node.getAttribute("data-towards")?.split("|")).toHaveLength(2);
        expect(node).toHaveAttribute("data-differs", "status+target");
      }
      expect(screen.getByTestId("overlay-diffs")).toHaveTextContent(/3 occurrences differ between A/);
      expect(screen.getByTestId("overlay-differ-count")).toHaveTextContent("3");
      expect(screen.getAllByTestId(/^overlay-petal-/).filter((petal) => petal.getAttribute("data-differs") === "3")).toHaveLength(1);
      // Inspection names both decisions and what each wants.
      fireEvent.mouseEnter(conflicts[0]);
      const card = screen.getByTestId("overlay-card");
      expect(within(card).getAllByTestId("overlay-card-conflict").map((line) => line.textContent).join(" ")).toMatch(/dec_saved v1: Adopt cleanconll.*wants NIL.*draft-1 \(unsaved\).*wants Organization for Security and Co-operation in Europe/);
      // Plain words on the card; the technical account (statuses, Q-ids, decisions) stays on hover.
      const diff = within(card).getByTestId("overlay-card-diff");
      expect(diff).toHaveTextContent("A keeps NIL · B has decisions that disagree (NIL or Organization for Security and Co-operation in Europe)");
      expect(diff).toHaveAttribute("title", "A: retained → NIL (dec_saved) · B: conflicting → NIL vs Organization for Security and Co-operation in Europe (Q81299) (dec_saved vs draft-1)");
      // Preview only: the overlay reads plans and never writes.
      expect(api.preview).toHaveBeenCalled();
      expect(api.create).not.toHaveBeenCalled();
      expect(api.revert).not.toHaveBeenCalled();
      expect(api.retract).not.toHaveBeenCalled();
      expect(screen.getByTestId("overlay-preview-only")).toHaveTextContent("nothing is applied");
    });

    it("keeps every position when switching between candidate A and candidate B", async () => {
      mockPlannerApi("osce", plans.osceSavedCleanconll, plans.osceNilPolicyConflictPreview, [savedClean]);
      renderOverlay("osce", linkPolicy);
      await waitFor(() => expect(screen.getByTestId("overlay-count-conflicting")).toHaveAttribute("data-count", "3"));
      const before = transforms();
      const user = userEvent.setup();
      await user.click(screen.getByTestId("overlay-show-A"));
      await waitFor(() => expect(screen.queryByTestId("overlay-count-conflicting")).toBeNull()); // A has none: no chip
      expect(screen.getAllByTestId(/^overlay-case-/).filter((node) => node.getAttribute("data-status") === "changed")).toHaveLength(8);
      expect(transforms()).toEqual(before);
    });

    it("draws exact planner outcome arcs, opens their occurrences, and restores Context coordinates after entity regrouping", async () => {
      const api = mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetConstraintPreview);
      const { onSelect } = renderOverlay("wall-street", { kind: "explicit_label", label: { kind: "entity", id: "Q11690", title: "Wall Street" }, scope: WALL, rationale: "test proposal" });
      await waitFor(() => expect(screen.getByTestId("overlay-count-blocked")).toHaveAttribute("data-count", "4"));
      const context = transforms();
      const arcs = screen.getAllByTestId(/^overlay-arc-/);
      const glyphs = screen.getAllByTestId(/^overlay-case-/);
      for (const status of ["changed", "retained", "blocked", "unresolved"]) {
        const fromArcs = arcs.filter((arc) => arc.getAttribute("data-testid")?.endsWith(`-${status}`)).flatMap((arc) => arc.getAttribute("data-case-ids")?.split("|") ?? []);
        const fromPlanner = glyphs.filter((glyph) => glyph.getAttribute("data-status") === status).map((glyph) => glyph.getAttribute("data-case-id"));
        expect(fromArcs.sort()).toEqual(fromPlanner.sort());
      }
      const changed = arcs.find((arc) => arc.getAttribute("data-testid")?.endsWith("-changed"))!;
      fireEvent.click(changed);
      const exactIds = changed.getAttribute("data-case-ids")!.split("|");
      const inspector = screen.getByTestId("inspector-group-occurrences");
      expect(inspector).toHaveAttribute("open");
      expect([...inspector.querySelectorAll("li")].map((item) => item.getAttribute("data-case-id"))).toEqual(exactIds);
      expect(onSelect).toHaveBeenCalledWith(exactIds[0].replace("reference-plan:", ""));

      fireEvent.click(screen.getByTestId("overlay-layout-entity"));
      expect(screen.getByTestId("consequence-field")).toHaveAttribute("data-layout-mode", "entity");
      expect(Object.keys(transforms()).sort()).toEqual(Object.keys(context).sort());
      expect(transforms()).not.toEqual(context);
      expect(screen.getAllByTestId(/^overlay-petal-/).some((petal) => Number(petal.getAttribute("data-contexts")) > 1)).toBe(true);
      expect(screen.getByTestId("overlay-caption")).toHaveTextContent("Petals: proposed target");
      fireEvent.click(screen.getByTestId("overlay-layout-context"));
      expect(screen.getByTestId("consequence-field")).toHaveAttribute("data-layout-mode", "context");
      expect(transforms()).toEqual(context);
      expect(api.create).not.toHaveBeenCalled();
    });

    it("encodes blocked and unresolved outcomes with the decision that stopped them (Wall Street)", async () => {
      mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetConstraintPreview);
      renderOverlay("wall-street", { kind: "explicit_label", label: { kind: "entity", id: "Q11690", title: "Wall Street" }, scope: WALL, rationale: "naive rule" });
      await waitFor(() => expect(screen.getByTestId("overlay-count-blocked")).toHaveAttribute("data-count", "4"));
      const glyphs = screen.getAllByTestId(/^overlay-case-/);
      const count = (status: string) => glyphs.filter((node) => node.getAttribute("data-status") === status).length;
      expect([count("changed"), count("retained"), count("blocked"), count("unresolved")]).toEqual([3, 1, 4, 2]);
      fireEvent.mouseEnter(screen.getByTestId("overlay-case-reference-plan:aida:1008:3"));
      expect(screen.getByTestId("overlay-card-blocked")).toHaveTextContent("stopped by constraint");
      expect(screen.getByTestId("overlay-legend")).toHaveTextContent("4 held back");
      // Petal lean comes from the planner only: blue where it changes mentions, green where a decision keeps them.
      const leans = screen.getAllByTestId(/^overlay-petal-/).map((petal) => Number(petal.getAttribute("data-lean")));
      expect(leans.some((lean) => lean < 0)).toBe(true); // blocked mentions lean a petal to keep
      // Petal summaries account for every blocked mention.
      const blocked = screen.getAllByTestId(/^overlay-band-status-/).map((band) => JSON.parse(band.getAttribute("data-distribution")!).blocked as number);
      expect(blocked.reduce((a, b) => a + b, 0)).toBe(4);
    });

    it("selects through the shared selection only (links View 2) and pins a draft as candidate A by preview", async () => {
      const api = mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview);
      const draft: DecisionDraft = { kind: "select_reference", reference: "cleanconll", scope: WALL, rationale: "CleanCoNLL" };
      const { onCaseSelect } = renderOverlay("wall-street", draft);
      await waitFor(() => expect(screen.getByTestId("overlay-count-changed")).toHaveAttribute("data-count", "2"));
      const user = userEvent.setup();
      await user.click(screen.getByTestId("overlay-case-reference-plan:aida:1031:23"));
      expect(onCaseSelect).toHaveBeenCalledWith("reference-plan:aida:1031:23");
      expect(screen.getByTestId("occurrence-card")).toHaveAttribute("data-occurrence", "aida:1031:23");
      await user.click(screen.getByTestId("overlay-pin"));
      await waitFor(() => expect(screen.getByTestId("overlay-candidate-a")).toHaveTextContent("Pinned draft: Adopt cleanconll"));
      // A pinned draft and the same live draft agree, so nothing differs.
      await waitFor(() => expect(screen.getByTestId("overlay-differ-count")).toHaveTextContent("0"));
      await user.click(within(screen.getByTestId("challenge-drawer")).getByTestId("drawer-close"));
      expect(screen.getByTestId("challenge-drawer")).toHaveAttribute("data-open", "false");
      expect(screen.getByTestId("overlay-diffs")).toHaveTextContent(/0 occurrences differ.*Nothing would change/);
      expect(api.preview.mock.calls.every(([, body]) => Array.isArray(body.draft_decisions))).toBe(true);
      expect(api.create).not.toHaveBeenCalled();
    });

    it("shows where A and B apply only from the planner's scope membership, apart from conflicts and outcome differences (OSCE)", async () => {
      // The saved CleanCoNLL authority (A) and a corpus NIL policy draft (B) both hold every OSCE mention;
      // the planner reports a conflict on 3 of them. Overlap is not conflict, and applying is not changing.
      const all = plans.osceSavedCleanconll.outcomes.map((outcome) => outcome.occurrence_id);
      const members = (ids: string[]) => ({ in: ids, excluded: [], stopped: [] });
      const saved = { ...plans.osceSavedCleanconll, scope_members: { dec_saved: members(all) } };
      const preview = { ...plans.osceNilPolicyConflictPreview, scope_members: { dec_saved: members(all), "draft-1": members(all) } };
      mockPlannerApi("osce", saved, preview, [savedClean]);
      function Probe() {
        const governance = useGovernance();
        return <span data-testid="probe">{governance?.highlight ? `${governance.highlight.label}:${governance.highlight.ids.length}` : "none"}</span>;
      }
      const cases = bridgedCases("osce");
      renderGoverned(<><Draft draft={linkPolicy} /><Probe /><ConsequenceOverlay cases={cases} selectedCaseId={null} onCaseSelect={vi.fn()} /></>, "osce", cases[0].dataset_metadata.occurrence_id as string);
      await waitFor(() => expect(screen.getByTestId("overlay-count-conflicting")).toHaveAttribute("data-count", "3"));
      const toggle = screen.getByTestId("overlay-applies-toggle");
      expect(toggle).toHaveAttribute("aria-pressed", "false"); // an optional layer, off until asked for
      expect(screen.queryByTestId("overlay-applies")).toBeNull();
      const before = transforms();
      fireEvent.click(toggle);
      expect(screen.getByTestId("overlay-overlap-both")).toHaveAttribute("data-count", "11");
      expect(screen.getByTestId("overlay-overlap-aOnly")).toHaveAttribute("data-count", "0");
      expect(screen.getByTestId("overlay-overlap-neither")).toHaveAttribute("data-count", "0");
      expect(screen.getByTestId("overlay-overlap-conflicts")).toHaveTextContent("of both: 3 in conflict (planner)");
      expect(screen.getByTestId("overlay-applies-region-A")).toHaveAttribute("data-count", "11");
      expect(screen.getByTestId("overlay-applies-region-B")).toHaveAttribute("data-count", "11");
      for (const node of screen.getAllByTestId(/^overlay-case-/)) expect(node).toHaveAttribute("data-applies", "AB");
      // Outcome differences stay their own encoding: only the 3 conflicts differ between A and B.
      expect(screen.getAllByTestId(/^overlay-case-/).filter((node) => node.hasAttribute("data-differs"))).toHaveLength(3);
      expect(transforms()).toEqual(before); // the layer never moves a mention
      fireEvent.click(screen.getByTestId("overlay-overlap-both"));
      expect(screen.getByTestId("probe")).toHaveTextContent("applies to both A and B (View 4):11");
    });

    it("says plainly when the planner reports no scope membership, and does not guess applicability from outcomes", async () => {
      mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview);
      renderOverlay("wall-street", { kind: "select_reference", reference: "cleanconll", scope: WALL, rationale: "CleanCoNLL" });
      await waitFor(() => expect(screen.getByTestId("overlay-count-changed")).toHaveAttribute("data-count", "2"));
      expect(screen.getByTestId("overlay-applies-toggle")).toBeDisabled();
      expect(screen.getByTestId("overlay-applies-unavailable")).toHaveTextContent("no scope membership");
      expect(screen.queryByTestId("overlay-applies")).toBeNull();
      for (const node of screen.getAllByTestId(/^overlay-case-/)) expect(node).not.toHaveAttribute("data-applies");
      expect(screen.getByTestId("overlay-hub")).toHaveAccessibleName(/^B: Draft: Adopt cleanconll.*mentions affected/);
      expect(screen.getByTestId("overlay-show-B")).toHaveAttribute("aria-checked", "true");
      expect(screen.getByTestId("overlay-preview-only")).toHaveTextContent("nothing is applied");
    });

    it("summarizes A/B as a context-to-entity repair flow: exact occurrence accounting, click-to-highlight, scope-only as a note", async () => {
      mockPlannerApi("osce", plans.osceSavedCleanconll, plans.osceNilPolicyConflictPreview, [savedClean]);
      function Probe() {
        const governance = useGovernance();
        return <span data-testid="probe">{governance?.highlight ? `${governance.highlight.label}:${governance.highlight.ids.length}` : "none"}</span>;
      }
      const cases = bridgedCases("osce");
      renderGoverned(<><Draft draft={linkPolicy} /><Probe /><ConsequenceOverlay cases={cases} selectedCaseId={null} onCaseSelect={vi.fn()} /></>, "osce", cases[0].dataset_metadata.occurrence_id as string);
      await waitFor(() => expect(screen.getByTestId("overlay-count-conflicting")).toHaveAttribute("data-count", "3"));
      const flow = screen.getByTestId("repair-flow");
      // Four columns: context → current entity → outcome under the shown plan → resulting entity. Each segment holds
      // every occurrence exactly once; the last one ends at the planner's destination.
      expect(flow).toHaveAttribute("data-columns", "4");
      for (const column of ["0", "1", "2"]) {
        const segment = within(flow).getAllByTestId("flow-ribbon").filter((ribbon) => ribbon.getAttribute("data-column") === column);
        expect(segment.reduce((sum, ribbon) => sum + Number(ribbon.getAttribute("data-count")), 0)).toBe(cases.length);
      }
      const ribbons = within(flow).getAllByTestId("flow-ribbon").filter((ribbon) => ribbon.getAttribute("data-last") === "true");
      // The conflicts' outcome is "Conflict" in the outcome column.
      expect(within(flow).getAllByTestId("flow-node-mid").find((node) => node.getAttribute("data-key") === "outcome:conflicting")).toHaveAttribute("data-count", "3");
      // Every occurrence is in exactly one ribbon; ribbon ids are disjoint and cover the population.
      const ids = ribbons.flatMap((ribbon) => ribbon.getAttribute("data-ids")!.split("|"));
      expect(ids).toHaveLength(cases.length);
      expect(new Set(ids).size).toBe(cases.length);
      expect(ribbons.reduce((sum, ribbon) => sum + Number(ribbon.getAttribute("data-count")), 0)).toBe(cases.length);
      expect(flow).toHaveAttribute("data-total", String(cases.length));
      // The 3 conflicts keep their annotation (no entity change): no saturated ribbon, a scope-only note of 3, flowing to the conflict group.
      expect(ribbons.filter((ribbon) => ribbon.getAttribute("data-changed") === "true")).toHaveLength(0);
      expect(within(flow).getByTestId("flow-scope-note")).toHaveAttribute("data-count", "3");
      const conflicts = ribbons.filter((ribbon) => ribbon.getAttribute("data-target") === "status:conflicting");
      expect(conflicts.reduce((sum, ribbon) => sum + Number(ribbon.getAttribute("data-count")), 0)).toBe(3);
      expect(screen.getByTestId("overlay-diffs")).toHaveTextContent("3 occurrences differ between A and B");
      // Source and target node totals both equal the population.
      const total = (side: string) => within(flow).getAllByTestId(`flow-node-${side}`).reduce((sum, node) => sum + Number(node.getAttribute("data-count")), 0);
      expect([total("source"), total("target")]).toEqual([cases.length, cases.length]);
      // A ribbon highlights exactly its occurrences; again releases; a click on empty flow space clears.
      fireEvent.click(conflicts[0]);
      expect(screen.getByTestId("probe")).toHaveTextContent(new RegExp(`:${conflicts[0].getAttribute("data-count")}$`));
      fireEvent.click(conflicts[0]);
      expect(screen.getByTestId("probe")).toHaveTextContent("none");
      fireEvent.click(within(flow).getByTestId("flow-scope-note"));
      expect(screen.getByTestId("probe")).toHaveTextContent("scope only (View 4):3");
      fireEvent.click(within(flow).getByTestId("flow-background"));
      expect(screen.getByTestId("probe")).toHaveTextContent("none");
      // A → B switches the flow to A's targets: the conflict group disappears, no scope ids are lost.
      fireEvent.click(screen.getByTestId("overlay-show-A"));
      const after = within(screen.getByTestId("repair-flow")).getAllByTestId("flow-ribbon").filter((ribbon) => ribbon.getAttribute("data-last") === "true");
      expect(after.some((ribbon) => ribbon.getAttribute("data-target") === "status:conflicting")).toBe(false);
      expect(after.reduce((sum, ribbon) => sum + Number(ribbon.getAttribute("data-count")), 0)).toBe(cases.length);
      // The occurrence-level list is one disclosure away and lists exactly the affected occurrences.
      expect(screen.getByTestId("summary-inspector")).toHaveTextContent("Inspect affected mentions (3)");
      expect(within(screen.getByTestId("summary-inspector")).getAllByTestId("summary-mention")).toHaveLength(3);
    });

    it("with no decision, shows context groups and current labels only: neutral rings, no outcomes, no exceptions", async () => {
      mockPlannerApi("england", stressPlans.england.saved, stressPlans.england.saved);
      renderOverlay("england", null);
      await waitFor(() => expect(screen.getByTestId("consequence-overlay")).toHaveAttribute("data-structure", "true"));
      expect(screen.getByTestId("overlay-hub")).toHaveAccessibleName(/^Now: /);
      expect(screen.queryByTestId("overlay-exceptions")).toBeNull();
      expect(screen.queryAllByTestId(/^overlay-exception-/)).toHaveLength(0);
      expect(screen.queryAllByTestId(/^overlay-towards-/)).toHaveLength(0);
      expect(screen.getByTestId("boundary-strip")).toHaveTextContent("Nothing proposed yet");
      expect(screen.queryByTestId("overlay-legend")).toBeNull(); // no outcome counts without a plan
      expect(screen.getByTestId("boundary-overview")).toHaveTextContent("Write a convention in View 3");
      // Each petal names its current labels (interpretation mix), never "changed" or "error".
      const labels = screen.getAllByTestId(/^overlay-label-/).filter((label) => !label.getAttribute("data-testid")!.startsWith("overlay-label-differs-")).map((label) => [...label.querySelectorAll("text")].map((text) => text.textContent).pop() ?? "");
      expect(labels.length).toBe(screen.getAllByTestId(/^overlay-petal-/).length);
      for (const text of labels) expect(text).toMatch(/\d+ labels?$/);
      expect(labels.join(" ")).not.toMatch(/affected|change|error|exception/);
      expect(screen.queryByTestId("overlay-applies-toggle")).toBeNull(); // nothing to compare
      // The original field's untaught look: every petal gold (no lean), nothing called a change.
      for (const petal of screen.getAllByTestId(/^overlay-petal-/)) expect(petal).toHaveAttribute("data-lean", "0.00");
    });

    it("focuses a petal across views and releases it on a second click; sends possible exceptions to Views 2–3 without deciding", async () => {
      const api = mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview);
      function Probe() {
        const governance = useGovernance();
        return <span data-testid="probe">{governance?.highlight ? `${governance.highlight.label}:${governance.highlight.ids.length}` : "none"}</span>;
      }
      const cases = bridgedCases("wall-street");
      renderGoverned(<><Probe /><ConsequenceOverlay cases={cases} selectedCaseId={cases[0].annotation_id} onCaseSelect={vi.fn()} /></>, "wall-street", cases[0].dataset_metadata.occurrence_id as string);
      const petal = (await screen.findAllByTestId(/^overlay-petal-/))[0];
      fireEvent.click(petal);
      expect(screen.getByTestId("probe")).toHaveTextContent(/^Document: .*:\d+$/);
      fireEvent.click(petal);
      expect(screen.getByTestId("probe")).toHaveTextContent("none");
      const exceptions = screen.queryByTestId("overlay-exceptions");
      if (exceptions) {
        fireEvent.click(exceptions);
        expect(screen.getByTestId("probe")).toHaveTextContent(/^possible exceptions \(View 4\):\d+$/);
      }
      expect(api.create).not.toHaveBeenCalled();
    });

    it("offers petals by similar context, built from text alone, without moving any mention between A and B", async () => {
      mockPlannerApi("osce", plans.osceSavedCleanconll, plans.osceNilPolicyConflictPreview, [savedClean]);
      renderOverlay("osce", linkPolicy);
      await waitFor(() => expect(screen.getByTestId("overlay-count-conflicting")).toHaveAttribute("data-count", "3"));
      fireEvent.change(screen.getByTestId("overlay-grouping"), { target: { value: "context" } });
      expect(screen.getByTestId("overlay-grouping")).toHaveAttribute("title", expect.stringMatching(/context groups from shared wording.*not evidence of correctness/));
      const petals = screen.getAllByTestId(/^overlay-petal-/).length;
      expect(petals).toBeGreaterThanOrEqual(1);
      const before = transforms();
      fireEvent.click(screen.getByTestId("overlay-show-A"));
      expect(transforms()).toEqual(before);
      expect(screen.getAllByTestId(/^overlay-petal-/)).toHaveLength(petals);
    });

    it("highlights the mentions of an outcome from its count, and releases them on a second click", async () => {
      mockPlannerApi("osce", plans.osceSavedCleanconll, plans.osceNilPolicyConflictPreview, [savedClean]);
      function Probe() {
        const governance = useGovernance();
        return <span data-testid="probe">{governance?.highlight ? `${governance.highlight.label}:${governance.highlight.ids.length}` : "none"}</span>;
      }
      const cases = bridgedCases("osce");
      renderGoverned(<><Draft draft={linkPolicy} /><Probe /><ConsequenceOverlay cases={cases} selectedCaseId={null} onCaseSelect={vi.fn()} /></>, "osce", cases[0].dataset_metadata.occurrence_id as string);
      await waitFor(() => expect(screen.getByTestId("overlay-count-conflicting")).toHaveAttribute("data-count", "3"));
      fireEvent.click(screen.getByTestId("overlay-count-conflicting"));
      expect(screen.getByTestId("probe")).toHaveTextContent("conflicting (View 4):3");
      expect(screen.getByTestId("overlay-count-conflicting")).toHaveAttribute("aria-pressed", "true");
      const lit = screen.getAllByTestId(/^overlay-case-/).filter((node) => node.getAttribute("opacity") === "1");
      expect(lit.every((node) => node.getAttribute("data-status") === "conflicting" || node.getAttribute("aria-pressed") === "true")).toBe(true);
      fireEvent.click(screen.getByTestId("overlay-count-conflicting"));
      expect(screen.getByTestId("probe")).toHaveTextContent("none");
    });

    it("inspects a petal (labels, source disagreements, outcomes) and a mention (context, current → proposed, outcome); its actions only navigate", async () => {
      const api = mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview);
      const draft: DecisionDraft = { kind: "select_reference", reference: "cleanconll", scope: WALL, rationale: "CleanCoNLL" };
      function Probe() {
        const governance = useGovernance();
        return <span data-testid="focus-probe">{governance?.focusRequest ? `${governance.focusRequest.target}:${governance.focusRequest.occurrenceId}` : "none"}</span>;
      }
      const cases = bridgedCases("wall-street");
      renderGoverned(<><Draft draft={draft} /><Probe /><ConsequenceOverlay cases={cases} selectedCaseId={cases[0].annotation_id} onCaseSelect={vi.fn()} /></>, "wall-street", cases[0].dataset_metadata.occurrence_id as string);
      await waitFor(() => expect(screen.getByTestId("overlay-count-changed")).toHaveAttribute("data-count", "2"));
      // A/B opens on its differences, with no tabs to choose between.
      expect(screen.getByTestId("overlay-diffs")).toBeInTheDocument();
      expect(screen.queryAllByRole("tab")).toHaveLength(0);
      fireEvent.click(screen.getAllByTestId(/^overlay-petal-/)[0]);
      const inspector = await screen.findByTestId("inspector-petal");
      expect(within(inspector).getByTestId("inspector-entities").textContent).toMatch(/\d/);
      expect(within(inspector).getByTestId("inspector-disagreements")).toHaveTextContent(/Sources differ/);
      expect(within(inspector).getByTestId("inspector-petal-outcomes")).toBeInTheDocument();
      // A mention: its source context, current link (and proposal), and outcome, at a glance.
      fireEvent.click(screen.getByTestId("overlay-case-reference-plan:aida:1008:0"));
      const card = await screen.findByTestId("occurrence-card");
      expect(card).toHaveAttribute("data-occurrence", "aida:1008:0");
      expect(within(card).queryByTestId("occurrence-context")).toBeNull(); // the passage is View 2's, not repeated in the drawer
      expect(within(card).getByTestId("occurrence-current")).toBeInTheDocument();
      expect(within(card).getByTestId("occurrence-status")).toHaveTextContent(/Changed|Retained|Blocked|Conflict|Unresolved/);
      // Without a compiled convention there is no repair to challenge, and the drawer says why.
      const drawer = screen.getByTestId("challenge-drawer");
      expect(drawer).toHaveAttribute("data-open", "true");
      expect(within(drawer).queryByTestId("challenge-this-repair")).toBeNull();
      expect(within(drawer).getByTestId("challenge-unavailable")).toHaveTextContent("Adopt a convention in View 3");
      fireEvent.click(within(card).getByTestId("inspect-in-view2"));
      expect(screen.getByTestId("focus-probe")).toHaveTextContent("evidence:aida:1008:0");
      expect(api.create).not.toHaveBeenCalled();
      expect(api.revert).not.toHaveBeenCalled();
    });
  });
});

/**
 * View 4's counterexample workflow, through the overlay, on the backend's own compilation of the
 * AIDA England case (src/test/compilationFixture.json). The API is stubbed per test; what the
 * backend computes (suggestions, what-if diffs) is tested in backend tests/test_refinement.py.
 */
describe("Counterexample workflow", () => {
  afterEach(() => vi.restoreAllMocks());

  const compiled = recorded.text.compilation as unknown as Compilation;
  const englandCases = bridgedCases("england");
  const caseOf = (occurrenceId: string) => englandCases.find((item) => item.dataset_metadata.occurrence_id === occurrenceId)!.annotation_id;
  const glyph = (occurrenceId: string) => screen.getByTestId(`overlay-case-${caseOf(occurrenceId)}`);
  const challenge = (kind: Challenge["kind"], ids: string[]): Challenge => ({
    id: "chl_test", case_id: "england", convention_id: "conv_en", interpretation_id: "int_en", version: 1, status: "open", kind,
    occurrence_ids: ids, feedback: "", baseline: { compilation_id: "cmp_en", interpretation_version: 1, convention_version: 2 },
    original: [], action: null, preview: null, resolution: null, created_at: null,
  });
  const label = { kind: "entity" as const, id: "Q21", title: "England" };
  const diff = (id: string, change: string, before: EligibilityStatus, after: EligibilityStatus, applicability = "out_of_scope"): WhatIfDiff => ({
    occurrence_id: id, changes: [change, "applicability_changed"],
    before: { eligibility: before, applicability: "in_scope", obligations: "passed", proposal: null, current: label, planner_status: "retained" },
    after: { eligibility: after, applicability, obligations: "not_applicable", proposal: null, current: label, planner_status: "retained" },
    because: ["outside scope: before ends with the words “in”"],
  });
  const whatIf = (diffs: WhatIfDiff[]): WhatIf => ({ complete: true, baseline: { compilation_id: "cmp_en", interpretation_version: 1, convention_version: 2, kg_source: "recorded", saved_plan: "x" },
    diffs, baseline_plan: compiled.plan, candidate_plan: compiled.plan,
    summary: { occurrences: 37, changed: diffs.length, unchanged: 37 - diffs.length, by_change: {}, newly_blocked: 0, needs_review: 0, proposals_before: 1, proposals_after: 1, precedence_preserved: true } });

  function Compiled() {
    const governance = useGovernance();
    const setCompiled = governance?.setCompiled;
    useEffect(() => { setCompiled?.(compiled); }, [setCompiled]);
    return null;
  }
  function Probe() {
    const governance = useGovernance();
    const r = governance?.refinement;
    return <>
      <output data-testid="refinement-state">{r ? `${r.action.kind} ${r.review}${r.action.suggestion_id ? ` ${r.action.suggestion_id}` : ""}` : "none"}</output>
      <output data-testid="focus-probe">{governance?.focusRequest ? `${governance.focusRequest.target}:${governance.focusRequest.occurrenceId}` : "none"}</output>
    </>;
  }
  function setup() {
    const api = mockPlannerApi("england", compiled.plan, compiled.plan);
    vi.spyOn(referencePlanApi, "compilerStatus").mockResolvedValue({ available: false, reason: "not configured", model: "" });
    renderGoverned(<><Compiled /><Probe /><ConsequenceOverlay cases={englandCases} selectedCaseId={null} onCaseSelect={vi.fn()} /></>, "england", "aida:1113:12");
    return api;
  }
  const transforms = () => Object.fromEntries(screen.getAllByTestId(/^overlay-case-/).map((node) => [node.getAttribute("data-case-id"), node.getAttribute("transform")]));
  const roled = () => screen.getAllByTestId(/^overlay-case-/).filter((node) => node.hasAttribute("data-role")).map((node) => `${node.getAttribute("data-case-id")}=${node.getAttribute("data-role")}`).sort();

  it("one selected occurrence: its context, current → proposed target and repair status; one action challenges it; out-of-scope ones cannot be", async () => {
    setup();
    const user = userEvent.setup();
    await waitFor(() => expect(glyph("aida:1113:12")).toBeInTheDocument());
    await user.click(glyph("aida:1113:12"));
    const card = screen.getByTestId("occurrence-card");
    expect(card).toHaveAttribute("data-occurrence", "aida:1113:12");
    expect(within(card).getByTestId("occurrence-current")).toHaveTextContent("England");
    expect(within(card).getByTestId("occurrence-proposed")).toHaveTextContent(/England (men's national association|national) football team/);
    expect(within(card).getByTestId("occurrence-status")).toHaveAttribute("data-eligibility", "needs_review");
    expect(within(card).getByTestId("occurrence-status")).toHaveTextContent("Needs review");
    const drawer = screen.getByTestId("challenge-drawer");
    expect(drawer).toHaveAttribute("data-open", "true");
    expect(within(drawer).getAllByTestId("challenge-this-repair")).toHaveLength(1);
    // Three concerns, the first chosen; an optional note for the AI.
    expect(within(drawer).getByTestId("concern-outside_scope")).toHaveAttribute("aria-checked", "true");
    expect(within(drawer).getByTestId("concern-wrong_target")).toHaveAttribute("aria-checked", "false");
    expect(within(drawer).getByTestId("challenge-feedback")).toHaveValue("");
    await user.click(within(card).getByTestId("inspect-in-view2"));
    expect(screen.getByTestId("focus-probe")).toHaveTextContent("evidence:aida:1113:12");
    // A dateline mention is outside the convention: nothing to challenge.
    await user.click(glyph("aida:1054:3"));
    expect(within(screen.getByTestId("challenge-drawer")).queryByTestId("challenge-this-repair")).toBeNull();
    expect(screen.getByTestId("challenge-unavailable")).toHaveTextContent("Outside the convention");
    // Escape closes the drawer; the field is whole again.
    fireEvent.keyDown(screen.getByTestId("challenge-drawer"), { key: "Escape" });
    expect(screen.getByTestId("challenge-drawer")).toHaveAttribute("data-open", "false");
  });

  it("several selected: lists exactly them, and challenges only the in-scope ones", async () => {
    setup();
    const created = vi.spyOn(referencePlanApi, "challenge").mockResolvedValue(challenge("outside_scope", ["aida:1113:12"]));
    vi.spyOn(referencePlanApi, "challengeSuggestions").mockResolvedValue({ challenge_id: "chl_test", kind: "outside_scope", agent: "", options: [] });
    await waitFor(() => expect(glyph("aida:1113:12")).toBeInTheDocument());
    fireEvent.click(glyph("aida:1113:12"));
    fireEvent.click(glyph("aida:1054:3"), { shiftKey: true });
    const list = screen.getByTestId("selection-list");
    expect(within(list).getByTestId("selected-aida:1113:12")).toBeInTheDocument();
    expect(within(list).getByTestId("selected-aida:1054:3")).toHaveTextContent("Outside the convention");
    const drawer = screen.getByTestId("challenge-drawer");
    expect(within(drawer).getByTestId("challenge-starter")).toHaveTextContent("Challenge repair"); // only the in-scope one
    fireEvent.change(within(drawer).getByTestId("challenge-feedback"), { target: { value: "  a match report, not the country  " } });
    fireEvent.click(within(drawer).getByTestId("challenge-this-repair"));
    // The reviewer's words are recorded with the challenge (trimmed): the AI reads them when asked for a fix.
    await waitFor(() => expect(created).toHaveBeenCalledWith("int_en", { kind: "outside_scope", occurrence_ids: ["aida:1113:12"], feedback: "a match report, not the country", compilation_id: compiled.id }));
  });

  it("outside scope: one click records the challenge once; A (exact exception) and B (general rule) are previewed without writing, drawn on stable positions from the exact diffs, kept in a history, and handed to View 3", async () => {
    const api = setup();
    const created = vi.spyOn(referencePlanApi, "challenge").mockResolvedValue(challenge("outside_scope", ["aida:1113:12"]));
    const body = { ...recorded.text.interpretation.body, exceptions: [{ occurrence_id: "aida:1113:12", reason: "x", origin: "challenge chl_test" }] };
    const ruleBody = { ...recorded.text.interpretation.body, outside_scope: [{ field: "before", op: "ends_with", values: ["in"], clause: "", origin: "challenge chl_test" }] };
    vi.spyOn(referencePlanApi, "challengeSuggestions").mockResolvedValue({ challenge_id: "chl_test", kind: "outside_scope", agent: "",
      options: [{ kind: "exception", description: "An exception for exactly the 1 selected occurrence(s)", body: body as never, affected: ["aida:1113:12"], extra: [] },
        { kind: "scope_restriction", description: "Outside scope when the text before ends with the words “in”", body: ruleBody as never, affected: ["aida:1113:12", "aida:1078:4"], extra: ["aida:1078:4"],
          predicate: { field: "before", op: "ends_with", values: ["in"], clause: "" }, basis: "wording",
          evidence: [{ occurrence_id: "aida:1113:12", value: "in", excerpt: "the match in" }, { occurrence_id: "aida:1078:4", value: "in", excerpt: "his debut in" }] },
        { kind: "scope_restriction", description: "Outside scope when desk is one of “SOCCER”", body: ruleBody as never, affected: ["aida:1113:12"], extra: [],
          predicate: { field: "feature", key: "desk", op: "in", values: ["SOCCER"], clause: "" } }] });
    const exceptionPreview = whatIf([diff("aida:1113:12", "eligibility_changed", "needs_review", "not_applicable")]);
    const rulePreview = whatIf([diff("aida:1113:12", "eligibility_changed", "needs_review", "not_applicable"), diff("aida:1078:4", "withdrawn_out_of_scope", "eligible", "not_applicable")]);
    const preview = vi.spyOn(referencePlanApi, "whatIf").mockResolvedValueOnce(exceptionPreview).mockResolvedValueOnce(rulePreview);
    const drafted = vi.spyOn(referencePlanApi, "draftChallengeAction").mockResolvedValue({ ...challenge("outside_scope", ["aida:1113:12"]), version: 2, status: "drafted" });
    const user = userEvent.setup();
    await waitFor(() => expect(glyph("aida:1113:12")).toBeInTheDocument());
    const positions = transforms();
    await user.click(glyph("aida:1113:12"));
    await user.click(screen.getByTestId("challenge-this-repair"));
    expect(created).toHaveBeenCalledTimes(1);
    expect(created).toHaveBeenCalledWith("int_en", { kind: "outside_scope", occurrence_ids: ["aida:1113:12"], feedback: "", compilation_id: compiled.id });
    const flow = await screen.findByTestId("challenge-flow");
    expect(flow).toHaveAttribute("data-kind", "outside_scope");
    // B: the backend's conditions to choose from, with how far each reaches.
    const rule = await within(flow).findByTestId("refinement-option-scope_restriction");
    expect(within(rule).getAllByRole("option").map((option) => option.textContent)).toEqual(["Not when the previous word is “in”", "Not when desk is “SOCCER”"]);
    // A neighbouring word is offered as a candidate condition, never as a reason: it matches spelling, not meaning.
    expect(within(rule).getByTestId("rule-basis")).toHaveAttribute("data-basis", "wording");
    expect(within(rule).getByTestId("rule-basis")).toHaveTextContent("wording match");
    expect(within(rule).getByTestId("rule-basis")).toHaveAttribute("title", expect.stringContaining("It matches spelling, not meaning"));
    expect(within(rule).getByTestId("option-reach")).toHaveTextContent("Reaches 2 · 1 not inspected");
    expect(roled()).toEqual([`${caseOf("aida:1113:12")}=challenged`]);
    // A: the exact exception, previewed (read-only) as B1.
    await user.click(within(flow).getByTestId("preview-exception"));
    expect(preview).toHaveBeenLastCalledWith("int_en", { body, decisions: [], compilation_id: compiled.id, challenge_id: "chl_test" });
    await waitFor(() => expect(screen.getAllByTestId("refinement-history-item")).toHaveLength(1));
    expect(screen.getByTestId("refinement-state")).toHaveTextContent("exception false");
    expect(screen.getByTestId("overlay-show-B")).toHaveAttribute("aria-checked", "true");
    expect(screen.getByTestId("challenge-flow")).toBeInTheDocument(); // the challenge stays in front
    expect(within(screen.getByTestId("challenge-flow")).getByTestId("ripple-local")).toBeInTheDocument();
    expect(roled()).toEqual([`${caseOf("aida:1113:12")}=challenged`]);
    // B: the general rule, previewed as B2; the field marks exactly the backend's diff ids.
    await user.click(within(screen.getByTestId("challenge-flow")).getByTestId("preview-rule"));
    expect(preview).toHaveBeenLastCalledWith("int_en", { body: ruleBody, decisions: [], compilation_id: compiled.id, challenge_id: "chl_test" });
    await waitFor(() => expect(screen.getAllByTestId("refinement-history-item")).toHaveLength(2));
    const b2 = [`${caseOf("aida:1078:4")}=leaves`, `${caseOf("aida:1113:12")}=challenged`].sort();
    expect(roled()).toEqual(b2);
    expect(screen.getByTestId("boundary-challenged")).toHaveAttribute("data-count", "1");
    expect(screen.getByTestId("boundary-leaves")).toHaveAttribute("data-count", "1");
    expect(screen.getByTestId("boundary-unchanged")).toHaveTextContent(`${englandCases.length - 2} unchanged`);
    expect(screen.getByTestId("overlay-ripple")).toHaveAttribute("data-count", "1");
    expect(within(screen.getByTestId("challenge-flow")).getByTestId("ripple-others")).toHaveTextContent("1");
    // Three tiers, as on the field: the withdrawn repair is a repair change (solid); the challenged one was only awaiting
    // review, so leaving the scope changes no annotation (scope only, dashed); the rest are unchanged.
    expect(glyph("aida:1078:4")).toHaveAttribute("data-tier", "repair");
    expect(glyph("aida:1113:12")).toHaveAttribute("data-tier", "scope");
    expect(screen.getByTestId("boundary-tier-repair")).toHaveAttribute("data-count", "1");
    expect(screen.getByTestId("boundary-tier-scope")).toHaveAttribute("data-count", "1");
    expect(screen.getAllByTestId("overlay-ripple-link").map((link) => link.getAttribute("data-tier"))).toEqual(["repair"]);
    // The condition is drawn beside the challenged occurrence, and each other occurrence shows where it matched in its own text.
    expect(screen.getByTestId("overlay-condition")).toHaveTextContent("B · not when the previous word is “in”");
    const ripple = within(screen.getByTestId("challenge-flow"));
    expect(ripple.getByTestId("ripple-tier-repair")).toHaveAttribute("data-count", "1");
    expect(ripple.queryByTestId("ripple-tier-scope")).toBeNull();
    expect(ripple.getByTestId("ripple-condition")).toHaveTextContent("They are reached because the previous word is “in” — a neighbouring word the challenged occurrence shares, not a verified reason.");
    expect(ripple.getByTestId("ripple-occurrence")).toHaveAttribute("data-tier", "repair");
    expect(within(ripple.getByTestId("ripple-occurrence")).getByTestId("evidence-hit")).toHaveTextContent("in");
    expect(transforms()).toEqual(positions); // context positions never move
    // The history restores each exact preview.
    await user.click(screen.getAllByTestId("refinement-history-item")[0]);
    expect(roled()).toEqual([`${caseOf("aida:1113:12")}=challenged`]);
    expect(screen.queryByTestId("boundary-leaves")).toBeNull();
    await user.click(screen.getByTestId("history-original"));
    expect(screen.getByTestId("refinement-state")).toHaveTextContent("none");
    await user.click(screen.getAllByTestId("refinement-history-item")[1]);
    expect(roled()).toEqual(b2);
    expect(transforms()).toEqual(positions);
    // The other affected occurrence explains itself, and the challenge is one click back.
    await user.click(glyph("aida:1078:4"));
    expect(screen.getByTestId("occurrence-role")).toHaveTextContent("Repair change: under B it is no longer repaired");
    expect(screen.getByTestId("occurrence-role")).toHaveAttribute("data-tier", "repair");
    expect(screen.getByTestId("occurrence-matched")).toHaveTextContent("Reached because the previous word is “in” (a neighbouring word)");
    await user.click(screen.getByTestId("back-to-challenge"));
    expect(screen.getByTestId("challenge-flow")).toBeInTheDocument();
    expect(created).toHaveBeenCalledTimes(1); // returning never records a second challenge
    // Hand the shown preview (B2) to View 3: drafted on the challenge, never authorized here.
    await user.click(screen.getByTestId("review-refinement"));
    await waitFor(() => expect(screen.getByTestId("refinement-state")).toHaveTextContent("scope_restriction true"));
    expect(drafted).toHaveBeenCalledWith("chl_test", expect.objectContaining({ expected_version: 1, preview: rulePreview.summary }));
    expect(screen.getByTestId("focus-probe")).toHaveTextContent("decision:aida:1113:12");
    expect(api.create).not.toHaveBeenCalled();
  });

  it("P3 runs on the recorded challenge where a provider may read the text: its one reusable refinement is B, previewed like any refinement, with its suggestion id", async () => {
    setup();
    vi.spyOn(referencePlanApi, "compilerStatus").mockResolvedValue({ available: true, reason: "", model: "test-model" });
    vi.spyOn(referencePlanApi, "challenge").mockResolvedValue(challenge("outside_scope", ["aida:1113:12"]));
    const ruleBody = { ...recorded.text.interpretation.body, outside_scope: [{ field: "feature", key: "desk", op: "in", values: ["SOCCER"], clause: "" }] };
    vi.spyOn(referencePlanApi, "challengeSuggestions").mockResolvedValue({ challenge_id: "chl_test", kind: "outside_scope", agent: "",
      options: [{ kind: "exception", description: "An exception", body: recorded.text.interpretation.body as never, affected: ["aida:1113:12"], extra: [] },
        { kind: "scope_restriction", description: "Outside scope when desk is one of “SOCCER”", body: ruleBody as never, affected: ["aida:1113:12"], extra: [],
          predicate: { field: "feature", key: "desk", op: "in", values: ["SOCCER"], clause: "" } }] });
    const body = { ...recorded.text.interpretation.body, assumptions: [{ text: "A place after “in” is the country.", clause: "" }] };
    const ask = vi.spyOn(referencePlanApi, "agentRevision").mockResolvedValue({ kind: "agent_revision", description: "The AI's revised interpretation (test-model), answering this challenge",
      body: body as never, suggestion_id: "sug_1", proposed_by: { kind: "agent", model: "test-model", prompt_version: "v+revision-v1" } });
    const preview = vi.spyOn(referencePlanApi, "whatIf").mockResolvedValue({ complete: false, reason: "test" });
    const user = userEvent.setup();
    await waitFor(() => expect(glyph("aida:1113:12")).toBeInTheDocument());
    await user.click(glyph("aida:1113:12"));
    await user.click(screen.getByTestId("challenge-this-repair"));
    // Asked once, with the recorded challenge; B is P3's refinement alone (the shared-context condition is not offered beside it).
    expect(await screen.findByTestId("rule-condition")).toHaveTextContent("AI-revised reading");
    expect(ask).toHaveBeenCalledTimes(1);
    expect(ask).toHaveBeenCalledWith("chl_test", undefined);
    expect(screen.queryByTestId("rule-choice")).toBeNull();
    expect(screen.getByTestId("refinement-option-exception")).toBeInTheDocument(); // A, the exact exception, stays
    expect(screen.getByTestId("refinement-option-scope_restriction")).toHaveTextContent("Assumption: A place after “in” is the country.");
    await user.click(screen.getByTestId("preview-rule"));
    expect(preview).toHaveBeenCalledWith("int_en", { body, decisions: [], compilation_id: compiled.id, challenge_id: "chl_test" });
    await waitFor(() => expect(screen.getByTestId("refinement-state")).toHaveTextContent("agent_revision false sug_1"));
    // Back from another occurrence: the same answer, never asked again.
    await user.click(glyph("aida:1078:4"));
    await user.click(screen.getByTestId("back-to-challenge"));
    expect(await screen.findByTestId("rule-condition")).toHaveTextContent("AI-revised reading");
    expect(ask).toHaveBeenCalledTimes(1);
  });

  it("when P3 finds no generalization, only the exact exception is offered; where P3 cannot run, the shared-context conditions stand in", async () => {
    setup();
    vi.spyOn(referencePlanApi, "compilerStatus").mockResolvedValue({ available: true, reason: "", model: "test-model" });
    vi.spyOn(referencePlanApi, "challenge").mockResolvedValue(challenge("outside_scope", ["aida:1113:12"]));
    const ruleBody = { ...recorded.text.interpretation.body, outside_scope: [{ field: "feature", key: "desk", op: "in", values: ["SOCCER"], clause: "" }] };
    const options = [{ kind: "exception" as const, description: "An exception", body: recorded.text.interpretation.body as never, affected: ["aida:1113:12"], extra: [] },
      { kind: "scope_restriction" as const, description: "Outside scope when desk is one of “SOCCER”", body: ruleBody as never, affected: ["aida:1113:12"], extra: [],
        predicate: { field: "feature" as const, key: "desk", op: "in" as const, values: ["SOCCER"], clause: "" } }];
    vi.spyOn(referencePlanApi, "challengeSuggestions").mockResolvedValue({ challenge_id: "chl_test", kind: "outside_scope", agent: "", options });
    const ask = vi.spyOn(referencePlanApi, "agentRevision").mockResolvedValue({ kind: "no_generalization", description: "No reusable semantic refinement is supported",
      distinction: "nothing in the text separates it from the accepted examples" });
    const user = userEvent.setup();
    await waitFor(() => expect(glyph("aida:1113:12")).toBeInTheDocument());
    await user.click(glyph("aida:1113:12"));
    await user.click(screen.getByTestId("challenge-this-repair"));
    expect(await screen.findByTestId("no-general-rule")).toHaveTextContent("No reusable refinement: only this exception.");
    expect(screen.getByTestId("no-general-rule")).toHaveAttribute("title", expect.stringContaining("nothing in the text separates it"));
    expect(screen.queryByTestId("refinement-option-scope_restriction")).toBeNull();
    expect(screen.getByTestId("refinement-option-exception")).toBeInTheDocument();
    expect(ask).toHaveBeenCalledTimes(1);
    // P3 unavailable (here: refused, as under replay without a recording): the backend's condition is B.
    await user.click(screen.getByTestId("discard-challenge"));
    vi.spyOn(referencePlanApi, "challenge").mockResolvedValue({ ...challenge("outside_scope", ["aida:1113:12"]), id: "chl_other" });
    ask.mockRejectedValue(new Error("no recorded refinement for this challenge"));
    await user.click(glyph("aida:1113:12"));
    await user.click(screen.getByTestId("challenge-this-repair"));
    expect(await screen.findByTestId("refinement-option-scope_restriction")).toHaveTextContent("Not when desk is “SOCCER”");
    expect(screen.queryByTestId("p3-pending")).toBeNull();
  });

  it("an incomplete preview shows the backend's reason and no counts, and cannot be handed over", async () => {
    setup();
    vi.spyOn(referencePlanApi, "challenge").mockResolvedValue(challenge("outside_scope", ["aida:1113:12"]));
    vi.spyOn(referencePlanApi, "challengeSuggestions").mockResolvedValue({ challenge_id: "chl_test", kind: "outside_scope", agent: "",
      options: [{ kind: "exception", description: "An exception", body: recorded.text.interpretation.body as never, affected: ["aida:1113:12"], extra: [] }] });
    vi.spyOn(referencePlanApi, "whatIf").mockResolvedValue({ complete: false, reason: "2 occurrence(s) need knowledge-graph answers the pinned compilation did not record" });
    const user = userEvent.setup();
    await waitFor(() => expect(glyph("aida:1113:12")).toBeInTheDocument());
    await user.click(glyph("aida:1113:12"));
    await user.click(screen.getByTestId("challenge-this-repair"));
    await user.click(await screen.findByTestId("preview-exception"));
    const shown = await screen.findByTestId("refinement-preview");
    expect(shown).toHaveAttribute("data-complete", "false");
    expect(shown).toHaveTextContent("did not record");
    expect(shown.textContent).not.toMatch(/\d+ change/);
    expect(screen.getAllByTestId("refinement-history-item")[0]).toHaveTextContent("n/a");
    expect(screen.getByTestId("review-refinement")).toBeDisabled();
    expect(screen.queryByTestId("boundary-unchanged")).toBeNull(); // no counts from an incomplete preview
  });

  it("a previewed draft: the drawer adopts exactly that draft (authorize with the reason, approve, compile), then opens the challenge with the chosen concern and note", async () => {
    const api = mockPlannerApi("england", compiled.plan, compiled.plan);
    vi.spyOn(referencePlanApi, "compilerStatus").mockResolvedValue({ available: false, reason: "not configured", model: "" });
    const draft = { ...compiled, id: "preview_x", interpretation_state: "draft" } as Compilation;
    const onAdopted = vi.fn();
    const source = { previewId: "preview_x", convention: { statement: "In sports reports, England is the national team" } as never, body: recorded.text.interpretation.body as never,
      examples: [], suggestionId: null, onAdopted };
    function Draft() {
      const governance = useGovernance();
      const setCompiled = governance?.setCompiled, setDraftSource = governance?.setDraftSource;
      useEffect(() => { setCompiled?.(draft); setDraftSource?.(source); }, [setCompiled, setDraftSource]);
      return null;
    }
    const authorize = vi.spyOn(referencePlanApi, "authorizeDraft").mockResolvedValue({ convention: { id: "conv_new" } as never, interpretation: { id: "int_en", version: 3 } as never });
    const approve = vi.spyOn(referencePlanApi, "approveInterpretation").mockResolvedValue({} as never);
    const compile = vi.spyOn(referencePlanApi, "compile").mockResolvedValue(compiled);
    const created = vi.spyOn(referencePlanApi, "challenge").mockResolvedValue(challenge("insufficient_evidence", ["aida:1113:12"]));
    vi.spyOn(referencePlanApi, "challengeSuggestions").mockResolvedValue({ challenge_id: "chl_test", kind: "insufficient_evidence", agent: "", options: [] });
    renderGoverned(<><Draft /><ConsequenceOverlay cases={englandCases} selectedCaseId={null} onCaseSelect={vi.fn()} /></>, "england", "aida:1113:12");
    await waitFor(() => expect(glyph("aida:1113:12")).toBeInTheDocument());
    fireEvent.click(glyph("aida:1113:12"));
    const drawer = screen.getByTestId("challenge-drawer");
    await waitFor(() => expect(within(drawer).getByTestId("challenge-starter")).toHaveAttribute("data-mode", "adopt"));
    expect(within(drawer).getByTestId("adopt-and-challenge")).toBeDisabled(); // a reason is required
    fireEvent.click(within(drawer).getByTestId("concern-insufficient_evidence"));
    fireEvent.change(within(drawer).getByTestId("challenge-feedback"), { target: { value: "the report never says which team" } });
    fireEvent.change(within(drawer).getByTestId("adopt-reason"), { target: { value: "matches our guideline" } });
    fireEvent.click(within(drawer).getByTestId("adopt-and-challenge"));
    // Exactly the previewed draft, with the reviewer's reason; then its reading approved and compiled; then the challenge.
    await waitFor(() => expect(created).toHaveBeenCalledWith("int_en", { kind: "insufficient_evidence", occurrence_ids: ["aida:1113:12"], feedback: "the report never says which team", compilation_id: compiled.id }));
    expect(authorize).toHaveBeenCalledWith("england", { convention: source.convention, body: source.body, examples: [], reason: "matches our guideline", suggestion_id: null });
    expect(onAdopted).toHaveBeenCalledWith(expect.objectContaining({ id: "conv_new" }));
    expect(approve).toHaveBeenCalledWith("int_en", { expected_version: 3, reason: "matches our guideline" });
    expect(compile).toHaveBeenCalledWith("int_en");
    expect(authorize.mock.invocationCallOrder[0]).toBeLessThan(approve.mock.invocationCallOrder[0]);
    expect(approve.mock.invocationCallOrder[0]).toBeLessThan(compile.mock.invocationCallOrder[0]);
    expect(await screen.findByTestId("challenge-flow")).toHaveAttribute("data-kind", "insufficient_evidence");
    expect(screen.getByTestId("challenge-drawer")).toHaveAttribute("data-open", "true");
    expect(api.create).not.toHaveBeenCalled(); // no decision is saved
  });

  it("a failed adoption says what state it left and keeps the drawer open to retry", async () => {
    mockPlannerApi("england", compiled.plan, compiled.plan);
    vi.spyOn(referencePlanApi, "compilerStatus").mockResolvedValue({ available: false, reason: "not configured", model: "" });
    const draft = { ...compiled, id: "preview_y", interpretation_state: "draft" } as Compilation;
    function Draft() {
      const governance = useGovernance();
      const setCompiled = governance?.setCompiled, setDraftSource = governance?.setDraftSource;
      useEffect(() => { setCompiled?.(draft); setDraftSource?.({ previewId: "preview_y", convention: {} as never, body: recorded.text.interpretation.body as never, examples: [], suggestionId: null, onAdopted: vi.fn() }); }, [setCompiled, setDraftSource]);
      return null;
    }
    vi.spyOn(referencePlanApi, "authorizeDraft").mockRejectedValue(new Error("409 a newer version exists"));
    const created = vi.spyOn(referencePlanApi, "challenge");
    renderGoverned(<><Draft /><ConsequenceOverlay cases={englandCases} selectedCaseId={null} onCaseSelect={vi.fn()} /></>, "england", "aida:1113:12");
    await waitFor(() => expect(glyph("aida:1113:12")).toBeInTheDocument());
    fireEvent.click(glyph("aida:1113:12"));
    const drawer = screen.getByTestId("challenge-drawer");
    await waitFor(() => expect(within(drawer).getByTestId("challenge-starter")).toHaveAttribute("data-mode", "adopt"));
    fireEvent.change(within(drawer).getByTestId("adopt-reason"), { target: { value: "ok" } });
    fireEvent.click(within(drawer).getByTestId("adopt-and-challenge"));
    expect(await within(drawer).findByRole("alert")).toHaveTextContent("Not adopted: 409 a newer version exists");
    expect(within(drawer).getByTestId("adopt-and-challenge")).toBeEnabled();
    expect(created).not.toHaveBeenCalled();
  });

  it("wrong target: a reviewer's decision for that occurrence (not a convention change); the AI step prefills the entity its note names, never the rejected one", async () => {
    setup();
    const created = vi.spyOn(referencePlanApi, "challenge").mockResolvedValue({ ...challenge("wrong_target", ["aida:1078:4"]), feedback: "the country, not the team" });
    vi.spyOn(referencePlanApi, "challengeSuggestions").mockResolvedValue({ challenge_id: "chl_test", kind: "wrong_target", agent: "",
      options: [{ kind: "target_correction", occurrence_id: "aida:1078:4", candidates: [{ id: "Q47762", title: "England national football team", role: "proposal" }, { id: "Q21", title: "England", role: "current" }] },
        { kind: "unresolved", description: "Leave it unresolved" }] });
    const assisted = vi.spyOn(referencePlanApi, "assistChallenge").mockResolvedValue({ mode: "ai", why: "", model: "test-model", kind: "wrong_target",
      fixes: [{ occurrence_id: "aida:1078:4", entity: { id: "Q21", title: "England" }, reason: "the sentence is about the country" }],
      support: { status: "not_supported", reason: "the report names the team", quote: "" }, conflict: null, similar: [], unclear: 0, checked: 0,
      candidates: { "aida:1078:4": [{ id: "Q47762", title: "England national football team", role: "proposal" }, { id: "Q21", title: "England", role: "current" }] } });
    const preview = vi.spyOn(referencePlanApi, "whatIf").mockResolvedValue({ complete: false, reason: "test" });
    const user = userEvent.setup();
    await waitFor(() => expect(glyph("aida:1078:4")).toBeInTheDocument());
    await user.click(glyph("aida:1078:4"));
    await user.click(screen.getByTestId("concern-wrong_target"));
    await user.click(screen.getByTestId("challenge-this-repair"));
    expect(created).toHaveBeenCalledWith("int_en", expect.objectContaining({ kind: "wrong_target", occurrence_ids: ["aida:1078:4"] }));
    const option = await screen.findByTestId("refinement-option-target_correction");
    expect(within(option).getByRole("list")).toHaveAttribute("title", "A reviewer's decision for this occurrence, not a change to the convention");
    expect(screen.queryByTestId("refinement-option-scope_restriction")).toBeNull(); // no scope restriction for a wrong target
    const select = screen.getByTestId("target-aida:1078:4");
    await waitFor(() => expect(select).toHaveValue("Q21"));
    expect(assisted).toHaveBeenCalledWith("chl_test", { peers: false }); // only the challenged occurrence is read
    expect(within(select).queryByRole("option", { name: /national football team/ })).toBeNull(); // the rejected entity is not a choice
    expect(screen.getByTestId("fix-reason")).toHaveTextContent("the sentence is about the country");
    expect(screen.getByTestId("fix-support")).toHaveTextContent("The text may not support your note: the report names the team");
    await user.click(screen.getByTestId("preview-target"));
    expect(preview).toHaveBeenCalledWith("int_en", expect.objectContaining({ decisions: [expect.objectContaining({
      kind: "explicit_label", label: { kind: "entity", id: "Q21", title: "England" }, scope: { kind: "annotation", occurrence_ids: ["aida:1078:4"] } })] }));
  });

  // Decision 323: the drawer routes a challenge by its diagnosed failure source; P3 only for a semantic boundary.
  const diagnosis = (source: "semantic_applicability" | "retrieval" | "incorrect_target" | "intent_misinterpretation", route: string) =>
    ({ source, route, p3_warranted: source === "semantic_applicability", occurrences: [{ occurrence_id: "aida:1078:4", source, route, basis: "test basis" }] });
  const wrongTarget = (source: Parameters<typeof diagnosis>[0], route: string) => {
    vi.spyOn(referencePlanApi, "challenge").mockResolvedValue({ ...challenge("wrong_target", ["aida:1078:4"]), feedback: "general sense" });
    vi.spyOn(referencePlanApi, "challengeSuggestions").mockResolvedValue({ challenge_id: "chl_test", kind: "wrong_target", agent: "", diagnosis: diagnosis(source, route),
      options: [{ kind: "target_correction", occurrence_id: "aida:1078:4", candidates: [{ id: "Q21", title: "England", role: "current" }] }, { kind: "unresolved", description: "Leave it unresolved" }] });
    vi.spyOn(referencePlanApi, "assistChallenge").mockResolvedValue({ mode: "rules", why: "", model: null, kind: "wrong_target", fixes: [], support: null, conflict: null, similar: [], unclear: 0, checked: 0, candidates: {} });
  };
  const openWrongTarget = async (user: ReturnType<typeof userEvent.setup>) => {
    await waitFor(() => expect(glyph("aida:1078:4")).toBeInTheDocument());
    await user.click(glyph("aida:1078:4"));
    await user.click(screen.getByTestId("concern-wrong_target"));
    await user.click(screen.getByTestId("challenge-this-repair"));
  };

  it("a wrong entity diagnosed as a boundary of the convention's meaning reaches P3 from the drawer: its refinement is B beside the per-occurrence entity", async () => {
    setup();
    vi.spyOn(referencePlanApi, "compilerStatus").mockResolvedValue({ available: true, reason: "", model: "test-model" });
    wrongTarget("semantic_applicability", "agent_revision");
    const ask = vi.spyOn(referencePlanApi, "agentRevision").mockResolvedValue({ kind: "agent_revision", description: "The AI's refined reading", distinction: "idioms carry no link",
      body: recorded.text.interpretation.body as never, affected: ["aida:1078:4"], extra: [], preview: { complete: false, reason: "test" } });
    const user = userEvent.setup();
    await openWrongTarget(user);
    expect(await screen.findByTestId("challenge-diagnosis")).toHaveAttribute("data-source", "semantic_applicability");
    expect(screen.getByTestId("challenge-diagnosis")).toHaveTextContent("a boundary of the convention's meaning → Refine the convention");
    expect(await screen.findByTestId("refinement-option-agent_revision")).toHaveTextContent("idioms carry no link");
    expect(ask).toHaveBeenCalledWith("chl_test", undefined);
    expect(screen.getByTestId("refinement-option-target_correction")).toBeInTheDocument(); // the per-occurrence fix stays available
  });

  it("a wrong entity diagnosed as a retrieval failure is searched again in context, never sent to P3", async () => {
    setup();
    vi.spyOn(referencePlanApi, "compilerStatus").mockResolvedValue({ available: true, reason: "", model: "test-model" });
    wrongTarget("retrieval", "contextual_reassessment");
    const ask = vi.spyOn(referencePlanApi, "agentRevision");
    const reassess = vi.spyOn(referencePlanApi, "reassessTarget").mockResolvedValue({ kind: "contextual_reassessment", description: "Reassessed in context: “England” → England",
      decisions: [{ kind: "explicit_label", label: { kind: "entity", id: "Q21", title: "England" }, scope: { kind: "annotation", occurrence_ids: ["aida:1078:4"] }, rationale: "recovered" }],
      occurrences: [{ occurrence_id: "aida:1078:4", status: "applies", selection: "selected", selected: { id: "Q21", label: "England", description: "", sources: ["recovery"], types: [] },
        candidates: [{ id: "Q21", label: "England", description: "", sources: ["recovery"], types: [] }] }] });
    const user = userEvent.setup();
    await openWrongTarget(user);
    expect(await screen.findByTestId("challenge-diagnosis")).toHaveAttribute("data-source", "retrieval");
    await user.click(await screen.findByTestId("reassess"));
    expect(reassess).toHaveBeenCalledWith("chl_test");
    expect(await screen.findByTestId("reassess-result")).toHaveTextContent("Reassessed in context");
    expect(screen.getByTestId("preview-reassess")).toBeEnabled();
    expect(ask).not.toHaveBeenCalled();
    expect(screen.queryByTestId("refinement-option-agent_revision")).toBeNull();
  });

  it("a misread convention is routed to the reading in View 3, not to an outcome-level fix", async () => {
    setup();
    vi.spyOn(referencePlanApi, "challenge").mockResolvedValue(challenge("misread_intent", ["aida:1078:4"]));
    vi.spyOn(referencePlanApi, "challengeSuggestions").mockResolvedValue({ challenge_id: "chl_test", kind: "misread_intent", agent: "", diagnosis: { ...diagnosis("intent_misinterpretation", "intent_review") },
      options: [{ kind: "unresolved", description: "Revise the reading in View 3" }] });
    const ask = vi.spyOn(referencePlanApi, "agentRevision");
    const user = userEvent.setup();
    await waitFor(() => expect(glyph("aida:1078:4")).toBeInTheDocument());
    await user.click(glyph("aida:1078:4"));
    await user.click(screen.getByTestId("concern-misread_intent"));
    await user.click(screen.getByTestId("challenge-this-repair"));
    await user.click(await screen.findByTestId("open-reading"));
    expect(screen.getByTestId("focus-probe")).toHaveTextContent("decision:aida:1078:4");
    expect(ask).not.toHaveBeenCalled();
  });

  // Final corrections (decision 309): the reviewer says what should happen, and every diagnosis is actionable.
  it.each([
    ["set_entity", { expected_action: "set_entity", expected: { kind: "entity", id: "Q21", title: "England" } }],
    ["set_nil", { expected_action: "set_nil" }],
    ["keep_existing", { expected_action: "keep_existing" }],
    ["withhold", { expected_action: "withhold" }],
  ] as const)("the reviewer states the expected outcome (%s) in the drawer and it reaches the challenge API", async (action, sent) => {
    setup();
    const created = vi.spyOn(referencePlanApi, "challenge").mockResolvedValue(challenge("wrong_target", ["aida:1078:4"]));
    vi.spyOn(referencePlanApi, "challengeSuggestions").mockResolvedValue({ challenge_id: "chl_test", kind: "wrong_target", agent: "", options: [] });
    vi.spyOn(referencePlanApi, "assistChallenge").mockResolvedValue({ mode: "rules", why: "", model: null, kind: "wrong_target", fixes: [], support: null, conflict: null, similar: [], unclear: 0, checked: 0, candidates: {} });
    const search = vi.spyOn(referencePlanApi, "entitySearch").mockResolvedValue({ source: "wikidata", results: [{ id: "Q21", label: "England", description: "country in north-west Europe" }] });
    const user = userEvent.setup();
    await waitFor(() => expect(glyph("aida:1078:4")).toBeInTheDocument());
    await user.click(glyph("aida:1078:4"));
    await user.click(screen.getByTestId("concern-wrong_target"));
    await user.click(screen.getByTestId(`expect-${action}`));
    expect(screen.getByTestId("challenge-expectation")).toHaveAttribute("data-expected", action);
    if (action === "set_entity") {
      expect(screen.getByTestId("challenge-this-repair")).toBeDisabled(); // the entity must be chosen first
      await user.type(screen.getByTestId("expected-entity-search"), "England{Enter}");
      expect(search).toHaveBeenCalledWith("England");
      await user.selectOptions(await screen.findByTestId("expected-entity"), "Q21");
    }
    await user.click(screen.getByTestId("challenge-this-repair"));
    await waitFor(() => expect(created).toHaveBeenCalledWith("int_en", { kind: "wrong_target", occurrence_ids: ["aida:1078:4"], feedback: "", compilation_id: compiled.id, ...sent }));
  });

  it("a wrong entity diagnosed as insufficient evidence offers Withhold first, previewable, and never asks P3", async () => {
    setup();
    vi.spyOn(referencePlanApi, "compilerStatus").mockResolvedValue({ available: true, reason: "", model: "test-model" });
    vi.spyOn(referencePlanApi, "challenge").mockResolvedValue(challenge("wrong_target", ["aida:1078:4"]));
    const defer = { kind: "defer" as const, scope: { kind: "annotation" as const, occurrence_ids: ["aida:1078:4"] }, rationale: "Insufficient evidence" };
    vi.spyOn(referencePlanApi, "challengeSuggestions").mockResolvedValue({ challenge_id: "chl_test", kind: "wrong_target", agent: "",
      diagnosis: { source: "insufficient_evidence", route: "withhold", p3_warranted: false, actions: ["withhold"], occurrences: [{ occurrence_id: "aida:1078:4", source: "insufficient_evidence", route: "withhold", basis: "uncertain in context" }] },
      options: [{ kind: "withhold", description: "Withhold", decisions: [defer], routed: true }, { kind: "target_correction", occurrence_id: "aida:1078:4", candidates: [] }, { kind: "unresolved", description: "Leave it" }] });
    vi.spyOn(referencePlanApi, "assistChallenge").mockResolvedValue({ mode: "rules", why: "", model: null, kind: "wrong_target", fixes: [], support: null, conflict: null, similar: [], unclear: 0, checked: 0, candidates: {} });
    const ask = vi.spyOn(referencePlanApi, "agentRevision");
    const preview = vi.spyOn(referencePlanApi, "whatIf").mockResolvedValue(whatIf([]));
    const user = userEvent.setup();
    await openWrongTarget(user);
    expect(await screen.findByTestId("challenge-diagnosis")).toHaveTextContent("Withhold");
    const options = within(screen.getByTestId("challenge-flow")).getAllByTestId(/^refinement-option-/).map((node) => node.getAttribute("data-testid"));
    expect(options[0]).toBe("refinement-option-withhold"); // the routed action comes first, whatever the concern
    expect(options).toContain("refinement-option-target_correction");
    await user.click(screen.getByTestId("preview-withhold"));
    expect(preview).toHaveBeenCalledWith("int_en", { body: undefined, decisions: [defer], compilation_id: compiled.id, challenge_id: "chl_test" });
    expect(ask).not.toHaveBeenCalled();
  });

  it("an expected NIL: the NIL correction leads, a refinement that only excludes is flagged incomplete, the exception says it keeps the link, and nothing is written", async () => {
    const api = setup();
    vi.spyOn(referencePlanApi, "compilerStatus").mockResolvedValue({ available: true, reason: "", model: "test-model" });
    vi.spyOn(referencePlanApi, "challenge").mockResolvedValue({ ...challenge("wrong_target", ["aida:1078:4"]), expected_action: "set_nil", expected: { kind: "nil" } });
    const nil = { kind: "explicit_label" as const, label: { kind: "nil" as const }, scope: { kind: "annotation" as const, occurrence_ids: ["aida:1078:4"] }, rationale: "No link" };
    vi.spyOn(referencePlanApi, "challengeSuggestions").mockResolvedValue({ challenge_id: "chl_test", kind: "wrong_target", agent: "",
      diagnosis: { source: "semantic_applicability", route: "agent_revision", p3_warranted: true, actions: ["nil_correction", "agent_revision", "exception"], expected_action: "set_nil",
        occurrences: [{ occurrence_id: "aida:1078:4", source: "semantic_applicability", route: "agent_revision", basis: "should carry no link" }] },
      options: [{ kind: "nil_correction", description: "No link", decisions: [nil], affected: ["aida:1078:4"], extra: [], routed: true },
        { kind: "exception", description: "Exception", body: recorded.text.interpretation.body as never, affected: ["aida:1078:4"], extra: [], note: "Excluding an occurrence keeps its current annotation; it never removes a link.", routed: true },
        { kind: "target_correction", occurrence_id: "aida:1078:4", candidates: [] }] });
    vi.spyOn(referencePlanApi, "assistChallenge").mockResolvedValue({ mode: "rules", why: "", model: null, kind: "wrong_target", fixes: [], support: null, conflict: null, similar: [], unclear: 0, checked: 0, candidates: {} });
    const incomplete = { expected_action: "set_nil" as const, expected: { kind: "nil" as const }, status: "incomplete" as const,
      summary: "Does not achieve what you expected (carry no link (NIL)) for 1 of 1: still carries its current link: the fix excludes it from the convention, which keeps the link",
      occurrences: [{ occurrence_id: "aida:1078:4", action: "outside_scope" as const, achieved: false, detail: "keeps the link" }] };
    vi.spyOn(referencePlanApi, "agentRevision").mockResolvedValue({ kind: "agent_revision", description: "The AI's refined reading", distinction: "a stored record is not governed",
      body: recorded.text.interpretation.body as never, affected: ["aida:1078:4"], extra: [], expectation: incomplete, preview: { complete: false, reason: "test" },
      constraints: { addresses_counterexample: false, addressed: [], preserves_positives: true, positives: [], violated_positives: [], negatives: [], ungrounded_new_elements: [], executable: true,
        preview_complete: true, supported: false, reasons: [incomplete.summary], expectation: incomplete } });
    const preview = vi.spyOn(referencePlanApi, "whatIf").mockResolvedValue({ ...whatIf([]), expectation: { ...incomplete, status: "achieves", summary: "Achieves what you expected: carry no link (NIL)." } });
    const created = vi.spyOn(referencePlanApi, "createDecision");
    const user = userEvent.setup();
    await openWrongTarget(user);
    const flow = await screen.findByTestId("challenge-flow");
    await waitFor(() => expect(within(flow).getAllByTestId(/^refinement-option-/)[0]).toHaveAttribute("data-testid", "refinement-option-nil_correction"));
    const ai = await screen.findByTestId("refinement-option-agent_revision"); // P3 is reached from a wrong-entity challenge
    expect(within(ai).getByTestId("option-expectation")).toHaveAttribute("data-status", "incomplete");
    expect(within(ai).getByTestId("option-expectation")).toHaveTextContent("Incomplete: Does not achieve what you expected");
    expect(within(ai).getByTestId("refinement-constraints")).toHaveAttribute("data-supported", "false");
    expect(screen.getByTestId("exception-keeps-link")).toHaveTextContent("Keeps the current link");
    await user.click(screen.getByTestId("preview-nil"));
    expect(preview).toHaveBeenCalledWith("int_en", { body: undefined, decisions: [nil], compilation_id: compiled.id, challenge_id: "chl_test" });
    expect(await screen.findByTestId("preview-expectation")).toHaveAttribute("data-status", "achieves");
    expect(created).not.toHaveBeenCalled(); // a NIL correction is a draft until authorized in View 3
    expect(api).toBeDefined();
  });

  it("review suggestions: at most three teal halos on existing glyphs; one opens its occurrence (and a contrast its partner); nothing is written", async () => {
    vi.spyOn(referencePlanApi, "contextNeighbours").mockResolvedValue({ basis: null, reason: "no cached MiniLM vectors for this dataset" });
    const api = setup();
    const created = vi.spyOn(referencePlanApi, "challenge");
    const user = userEvent.setup();
    const control = await screen.findByTestId("review-suggestions");
    const count = Number(control.getAttribute("data-count"));
    expect(count).toBeGreaterThan(0);
    expect(count).toBeLessThanOrEqual(3);
    expect(control).toHaveTextContent(new RegExp(`^Review suggestions\\s*${count}$`));
    expect(control.getAttribute("title")).toContain("shared wording (no cached MiniLM vectors for this dataset)"); // the fallback says so
    const markers = screen.getAllByTestId(/^review-marker-/);
    expect(markers).toHaveLength(count);
    for (const marker of markers) expect(screen.getByTestId(`overlay-case-${marker.getAttribute("data-case-id")}`)).toBeInTheDocument();
    // A marker opens its occurrence like a click on the glyph; a contrast shows its partner, linked.
    const first = markers[0];
    const caseId = first.getAttribute("data-case-id")!;
    await user.click(screen.getByTestId(`overlay-case-${caseId}`)); // the halo is click-through: its glyph opens it
    expect(await screen.findByTestId("occurrence-card")).toHaveAttribute("data-occurrence", caseId.replace("reference-plan:", ""));
    if (first.getAttribute("data-kind") === "contrast") {
      expect(screen.getByTestId("review-contrast")).toHaveAttribute("data-partner", first.getAttribute("data-partner")!);
      expect(screen.getByTestId("review-partner-ring")).toBeInTheDocument();
    }
    // A colour halo, not a number: unopened ones pulse; the one just opened stops.
    expect(first.querySelector("text")).toBeNull();
    expect(first).toHaveAttribute("data-visited", "true");
    expect(within(first).queryByTestId("review-pulse")).toBeNull();
    for (const other of markers.slice(1)) expect(within(other).getByTestId("review-pulse")).toBeInTheDocument();
    expect(first.querySelector("title")?.textContent).toMatch(/^1\. (Similar context, different outcome|Different context|Affected by refinement)/);
    // Hovering the suggested mention says, in one plain sentence, why to look (a contrast quotes its similar mention).
    fireEvent.mouseEnter(screen.getByTestId(`overlay-case-${caseId}`));
    const look = within(screen.getByTestId("overlay-card")).getByTestId("overlay-card-review");
    expect(look.textContent).toMatch(/^Worth a look: /);
    if (first.getAttribute("data-kind") === "contrast") expect(look.textContent).toMatch(/a mention worded very like this one, “….+…”/);
    expect(look.textContent).not.toMatch(/Q\d+|retained|status|compiled-/);
    // Dismissible: the control hides every marker; suggesting wrote and recorded nothing.
    await user.click(control);
    expect(screen.queryAllByTestId(/^review-marker-/)).toHaveLength(0);
    expect(created).not.toHaveBeenCalled();
    expect(api.create).not.toHaveBeenCalled();
  });

  it("review suggestions never read reference (gold) labels: replacing every reference leaves them unchanged", async () => {
    vi.spyOn(referencePlanApi, "contextNeighbours").mockResolvedValue({ basis: null, reason: "test" });
    const read = () => screen.getAllByTestId(/^review-marker-/).map((m) => [m.getAttribute("data-case-id"), m.getAttribute("data-kind"), m.getAttribute("data-partner")]);
    setup();
    await screen.findByTestId("review-suggestions");
    const before = read();
    cleanup();
    const original = cases.england.occurrences.map((o) => o.references);
    try {
      // Same reference sources, every label replaced by an unrelated entity.
      cases.england.occurrences.forEach((o, i) => { o.references = Object.fromEntries(Object.keys(o.references).map((key) => [key, { kind: "entity" as const, id: `Q${900000 + i}`, title: `Fake ${i}` }])); });
      setup();
      await screen.findByTestId("review-suggestions");
      expect(read()).toEqual(before);
    } finally {
      cases.england.occurrences.forEach((o, i) => { o.references = original[i]; });
    }
  });

  it("discarding the challenge clears its previews from the field", async () => {
    setup();
    vi.spyOn(referencePlanApi, "challenge").mockResolvedValue(challenge("outside_scope", ["aida:1113:12"]));
    vi.spyOn(referencePlanApi, "challengeSuggestions").mockResolvedValue({ challenge_id: "chl_test", kind: "outside_scope", agent: "",
      options: [{ kind: "exception", description: "An exception", body: recorded.text.interpretation.body as never, affected: ["aida:1113:12"], extra: [] }] });
    vi.spyOn(referencePlanApi, "whatIf").mockResolvedValue(whatIf([diff("aida:1113:12", "eligibility_changed", "needs_review", "not_applicable")]));
    const user = userEvent.setup();
    await waitFor(() => expect(glyph("aida:1113:12")).toBeInTheDocument());
    await user.click(glyph("aida:1113:12"));
    await user.click(screen.getByTestId("challenge-this-repair"));
    await user.click(await screen.findByTestId("preview-exception"));
    await waitFor(() => expect(screen.getByTestId("refinement-state")).toHaveTextContent("exception false"));
    await user.click(screen.getByTestId("discard-challenge"));
    expect(screen.getByTestId("refinement-state")).toHaveTextContent("none");
    expect(screen.queryByTestId("challenge-flow")).toBeNull();
    expect(screen.queryByTestId("refinement-history")).toBeNull();
    expect(roled()).toEqual([]);
  });
});

describe("VerificationQuestions", () => {
  afterEach(() => { vi.restoreAllMocks(); window.history.replaceState(null, "", "/"); });

  const counts = { changed: 1, retained: 10, blocked: 0, conflicting: 0, unresolved: 0 };
  /** A recorded-shape answer from the experimental endpoint (its content is the backend's, tested there). */
  const result = (anchor: string): VerificationResult => ({
    experimental: true, anchor_id: anchor, base_counts: counts, considered: 3,
    questions: [{
      id: "exception:document:1034", kind: "exception", prompt: "Does the change hold for the 1 in document “1034”?",
      reasons: ["answering changes 1 outcome"], examples: ["aida:1034:11"], divergence: 1, score: 1, affected: ["aida:1034:11"],
      answers: [
        { id: "holds", label: "Yes, change them", amendment: null, changes: [], counts },
        { id: "except", label: "No, keep their current link", amendment: { kind: "exceptions", add: ["aida:1034:11"] }, changes: ["aida:1034:11"], counts },
      ],
    }],
  });

  /** View 3's draft on the first OSCE mention, previewed. */
  async function previewDraft(user: ReturnType<typeof userEvent.setup>) {
    const cards = within(await screen.findByRole("radiogroup", { name: "Entity" })).getAllByTestId("entity-card");
    await user.click(cards[1]);
    await user.type(screen.getByLabelText("Rationale"), "the reference names it");
    await user.click(screen.getByRole("radio", { name: /This document/ }));
    await user.click(screen.getByTestId("preview-reference-decision"));
  }

  describe("decision-sensitive verification (experimental)", () => {
    it("is hidden from the main interface and never asked for, unless ?exp=verify", async () => {
      const api = mockPlannerApi("osce", plans.osceSavedCleanconll, plans.osceNilPolicyConflictPreview);
      const ask = vi.spyOn(referencePlanApi, "verificationQuestions").mockImplementation(async (_case, _draft, anchor) => result(anchor));
      const cases = bridgedCases("osce");
      renderGoverned(<><AuthorityDecisionPanel /><ConsequenceOverlay cases={cases} selectedCaseId={cases[0].annotation_id} onCaseSelect={vi.fn()} /></>,
        "osce", "aida:1034:0");
      await previewDraft(userEvent.setup());
      await waitFor(() => expect(api.preview).toHaveBeenCalledWith("osce", { draft_decisions: [expect.anything()] }));
      expect(screen.queryByTestId("verification-questions")).toBeNull();
      expect(ask).not.toHaveBeenCalled();
    });

    it("asks about the previewed draft only, and an answer edits View 3's draft, which is re-previewed; nothing is saved", async () => {
      const api = mockPlannerApi("osce", plans.osceSavedCleanconll, plans.osceNilPolicyConflictPreview);
      const ask = vi.spyOn(referencePlanApi, "verificationQuestions").mockImplementation(async (_case, _draft, anchor) => result(anchor));
      window.history.replaceState(null, "", "/?plan=osce&exp=verify");
      const cases = bridgedCases("osce");
      renderGoverned(<><AuthorityDecisionPanel /><ConsequenceOverlay cases={cases} selectedCaseId={cases[0].annotation_id} onCaseSelect={vi.fn()} /></>,
        "osce", "aida:1034:0");
      const user = userEvent.setup();
      expect(screen.queryByTestId("verification-questions")).toBeNull(); // no draft, no questions
      await previewDraft(user);
      await screen.findByTestId("verification-questions");
      expect(ask).toHaveBeenLastCalledWith("osce", expect.objectContaining({ kind: "explicit_label" }), "aida:1034:0");
      const question = screen.getByTestId("verification-question");
      expect(question).toHaveAttribute("data-kind", "exception");
      expect(screen.getByTestId("verification-questions")).toHaveTextContent("Experimental");
      await user.click(within(question).getByTestId("verification-answer-except"));
      // View 3's form takes the exception; its draft is previewed again with it.
      await waitFor(() => expect(api.preview).toHaveBeenLastCalledWith("osce", {
        draft_decisions: [expect.objectContaining({ exclude_ids: ["aida:1034:11"] })] }));
      expect(api.create).not.toHaveBeenCalled();
    });
  });
});

describe("refinementMarks", () => {
  const label = { kind: "entity" as const, id: "Q21", title: "England" };
  const diff = (id: string, changes: string[], before: EligibilityStatus, after: EligibilityStatus, applicability = "in_scope"): WhatIfDiff => ({
    occurrence_id: id, changes,
    before: { eligibility: before, applicability: "in_scope", obligations: "passed", proposal: null, current: label, planner_status: "retained" },
    after: { eligibility: after, applicability, obligations: "passed", proposal: null, current: label, planner_status: "retained" }, because: [],
  });

  it("classifies each backend difference into a repair change (withdrawn, new, retargeted) or a scope-only change", () => {
    expect(changeKind(diff("a", ["withdrawn_out_of_scope", "applicability_changed"], "eligible", "not_applicable", "out_of_scope"))).toBe("leaves");
    expect(changeKind(diff("a", ["needs_review"], "eligible", "needs_review"))).toBe("leaves");
    expect(changeKind(diff("a", ["newly_proposed"], "not_eligible", "eligible"))).toBe("enters");
    expect(changeKind(diff("a", ["target_changed"], "eligible", "eligible"))).toBe("retargeted");
    // Held back, or already right: B only stops the convention governing it.
    expect(changeKind(diff("a", ["eligibility_changed", "applicability_changed"], "no_change", "not_applicable", "out_of_scope"))).toBe("unscoped");
    expect(changeKind(diff("a", ["eligibility_changed", "applicability_changed"], "not_eligible", "not_applicable", "out_of_scope"))).toBe("unscoped");
    expect(changeKind(diff("a", ["conflict_new"], "not_eligible", "not_eligible"))).toBe("status");
  });

  it("marks every challenged occurrence (with its own change, if any) and every diff, nothing else; groups the others by petal", () => {
    const diffs = [diff("x", ["eligibility_changed", "applicability_changed"], "no_change", "not_applicable", "out_of_scope"), diff("y", ["newly_proposed"], "not_eligible", "eligible"), diff("c", ["withdrawn_out_of_scope"], "eligible", "not_applicable", "out_of_scope")];
    const marks = refinementMarks(diffs, ["c", "d"]);
    expect([...marks].sort()).toEqual([["c", { challenged: true, change: "leaves" }], ["d", { challenged: true, change: null }], ["x", { challenged: false, change: "unscoped" }], ["y", { challenged: false, change: "enters" }]]);
    const groups = rippleByGroup(marks, (id) => ({ x: "Cricket", y: "Soccer" })[id]);
    expect(groups).toEqual([{ group: "Cricket", ids: ["x"] }, { group: "Soccer", ids: ["y"] }]);
  });

  it("states a condition in the reviewer's terms", () => {
    expect(conditionPhrase({ field: "row", key: "AL West", op: "in", values: ["Houston"], clause: "" })).toBe("the row's AL West is “Houston”");
    expect(conditionPhrase({ field: "after", op: "starts_with", values: ["s"], clause: "" })).toBe("the next word is “s”");
    expect(conditionPhrase({ field: "feature", key: "desk", op: "in", values: ["SOCCER", "CRICKET"], clause: "" })).toBe("desk is “SOCCER” or “CRICKET”");
  });
});

describe("consequenceModel", () => {
  const caseIdOf = (occurrenceId: string) => `reference-plan:${occurrenceId}`;
  const text = (caseId: keyof typeof cases) => {
    const legend = targetLegend(cases[caseId]);
    return (key: string | null) => legend.get(key ?? "")?.text ?? "no label";
  };

  describe("consequence overlay data contract", () => {
    it("colours targets from the case's own labels, so every candidate plan shares one legend", () => {
      const legend = targetLegend(cases["wall-street"]);
      const nyse = legend.get("entity:Q13677")!, street = legend.get("entity:Q11690")!;
      expect(nyse.color).not.toBe(street.color);
      expect(TARGET_HUES).toContain(nyse.color);
      expect(nyse.letter).toMatch(/^[A-Z]$/);
      expect(street.letter).toMatch(/^[A-Z]$/);
      expect(nyse.letter).not.toBe(street.letter);
      // A legend built for plan A and one built with plan B's extra labels agree on every shared key.
      const withPlan = targetLegend(cases["wall-street"], plans.wallStreetConstraintPreview.outcomes.flatMap((outcome) => (outcome.proposed ? [outcome.proposed] : [])));
      for (const [key, item] of legend) expect(withPlan.get(key)).toEqual(item);
      expect(withPlan.get("missing:us financial industry (metonymy); no distinct kb entity")?.letter).toBe("?");
    });

    it("encodes every outcome status with its target and reason (recorded planner output)", () => {
      const changed = overlayOutcomes(plans.wallStreetCleanconllPreview, caseIdOf);
      const moved = [...changed.values()].filter((outcome) => outcome.status === "changed");
      expect(moved.map((outcome) => outcome.towards[0]).sort()).toEqual(["entity:Q11690", "entity:Q13677"]);
      const constrained = overlayOutcomes(plans.wallStreetConstraintPreview, caseIdOf);
      const statuses = [...constrained.values()].map((outcome) => outcome.status);
      for (const status of ["changed", "retained", "blocked", "unresolved"] as const) expect(statuses).toContain(status);
      const blocked = constrained.get("reference-plan:aida:1008:3")!;
      expect(blocked.status).toBe("blocked");
      expect(blocked.towards).toEqual([]);
      expect(blocked.blocked[0]).toMatchObject({ decision_id: "draft-1", by: "constraint" });
      const unresolved = constrained.get("reference-plan:aida:1031:15")!;
      expect(unresolved.reason).toMatch(/forbidden/);
    });

    it("keeps every competing target of a conflict, so a conflict is never drawn as one proposal", () => {
      const outcomes = overlayOutcomes(plans.osceNilPolicyConflictPreview, caseIdOf);
      const conflicts = [...outcomes.values()].filter((outcome) => outcome.status === "conflicting");
      expect(conflicts).toHaveLength(3);
      for (const outcome of conflicts) {
        expect(outcome.towards).toHaveLength(2);
        expect(outcome.conflicting.map((item) => item.decision_id).sort()).toEqual(["dec_saved", "draft-1"]);
      }
    });

    it("compares two candidates: exactly the occurrences whose status or target differs, with why", () => {
      const a = overlayOutcomes(plans.wallStreetSaved, caseIdOf), b = overlayOutcomes(plans.wallStreetCleanconllPreview, caseIdOf);
      expect(compareOutcomes(a, a, text("wall-street"))).toEqual([]);
      const diffs = compareOutcomes(a, b, text("wall-street"));
      expect(diffs.map((diff) => diff.occurrenceId).sort()).toEqual(["aida:1008:0", "aida:1031:23"]);
      expect(diffs.every((diff) => diff.change === "status+target")).toBe(true);
      expect(diffs.find((diff) => diff.occurrenceId === "aida:1008:0")!.why).toMatch(/^A: retained → .* · B: changed → Wall Street \(Q11690\) \(draft-1\)$/);

      const osce = compareOutcomes(overlayOutcomes(plans.osceSavedCleanconll, caseIdOf), overlayOutcomes(plans.osceNilPolicyConflictPreview, caseIdOf), text("osce"));
      const conflicts = osce.filter((diff) => diff.b?.status === "conflicting");
      expect(conflicts).toHaveLength(3);
      expect(conflicts[0].why).toMatch(/B: conflicting → NIL vs .*\(dec_saved vs draft-1\)/);
    });

    it("summarises outcomes and differences per petal (document)", () => {
      const groups = new Map(bridgedCases("osce").map((item) => [item.annotation_id, item.table_id]));
      const a = overlayOutcomes(plans.osceSavedCleanconll, caseIdOf), b = overlayOutcomes(plans.osceNilPolicyConflictPreview, caseIdOf);
      const summary = groupSummary(groups, b, compareOutcomes(a, b, text("osce")));
      const rows = [...summary.values()];
      expect(rows.reduce((sum, row) => sum + row.total, 0)).toBe(11);
      expect(rows.reduce((sum, row) => sum + row.conflicting, 0)).toBe(3);
      expect(rows.reduce((sum, row) => sum + row.differs, 0)).toBe(3);
      // All three conflicts sit in one document: the one where CleanCoNLL keeps NIL.
      expect(rows.filter((row) => row.conflicting > 0)).toHaveLength(1);
    });

    it("reads applicability only from the planner's scope members, apart from outcomes; overlap is a four-part split", () => {
      const base = plans.wallStreetConstraintPreview;
      expect(appliesIn(base, Object.keys(base.decisions), caseIdOf)).toBeNull(); // recorded plans predate scope_members: unavailable, not guessed
      const occurrences = base.outcomes.map((outcome) => outcome.occurrence_id);
      const plan = { ...base, scope_members: { d1: { in: occurrences.slice(0, 4), excluded: [], stopped: [] }, d2: { in: occurrences.slice(2, 6), excluded: occurrences.slice(6, 7), stopped: [] } } };
      const a = appliesIn(plan, ["d1"], caseIdOf)!, b = appliesIn(plan, ["d2"], caseIdOf)!;
      const parts = overlapParts(occurrences.map(caseIdOf), a, b);
      expect([parts.aOnly.length, parts.both.length, parts.bOnly.length, parts.neither.length]).toEqual([2, 2, 2, occurrences.length - 6]);
      expect(parts.neither).toContain(caseIdOf(occurrences[6])); // an exception of d2 is not where d2 applies
      expect(entityDistribution([caseIdOf(occurrences[0])], overlayOutcomes(base, caseIdOf))).toHaveLength(1);
    });
  });
});

describe("consequenceLayout", () => {
  const size = { width: 640, height: 420 };
  const positions = (layout: ReturnType<typeof consequenceLayout>) =>
    Object.fromEntries(layout.placed.map((item) => [item.node.case_id, [Math.round(item.x * 100) / 100, Math.round(item.y * 100) / 100]]));

  /** The same case with every reference and prediction label scrambled: the layout must not move. */
  function relabelled(planCase: PlanCase): PlanCase {
    const nil = { kind: "nil" as const };
    return {
      ...planCase,
      occurrences: planCase.occurrences.map((occurrence) => ({
        ...occurrence,
        references: Object.fromEntries(Object.keys(occurrence.references).map((name) => [name, nil])),
        predictions: occurrence.predictions.map((prediction) => ({ ...prediction, label: nil, score: 0 })),
        panel: undefined,
      })),
    };
  }

  const ids = ["osce", "wall-street", "england", "world-cup", "washington"] as const;
  /** Each case under its finest label-free grouping (most petals). */
  const finest = (id: (typeof ids)[number]) => {
    const options = groupingOptions(cases[id]);
    const grouping = options[options.length - 1];
    return overlayItems(cases[id], bridgedCases(id), (occurrence) => groupOf(grouping, occurrence), grouping.label);
  };

  const layoutOf = (planCase: PlanCase, items: ReturnType<typeof overlayItems>) => consequenceLayout(items, contextSeed(planCase, items), size);

  describe("proposed entity grouping", () => {
    it("uses the planner's effective target and keeps conflicts, unresolved outcomes and NIL distinct", () => {
      for (const [id, plan] of [["osce", plans.osceNilPolicyConflictPreview], ["osce", plans.osceSavedCleanconll], ["wall-street", plans.wallStreetConstraintPreview]] as const) {
        const context = overlayItems(cases[id], bridgedCases(id));
        const outcomes = overlayOutcomes(plan, (occurrenceId) => `reference-plan:${occurrenceId}`);
        const grouped = proposedEntityItems(context, outcomes, targetLegend(cases[id]));
        expect(grouped.map((item) => item.caseId)).toEqual(context.map((item) => item.caseId));
        expect(grouped.map((item) => item.distance)).toEqual(context.map((item) => item.distance));
        for (const item of grouped) {
          const outcome = outcomes.get(item.caseId)!;
          const key = effectiveTargetKey(outcome);
          expect(item.group).toBe(key ? `target:${key}` : `status:${outcome.status}`);
        }
        if (plan === plans.osceNilPolicyConflictPreview) expect(grouped.some((item) => item.group === "status:conflicting")).toBe(true);
        if (plan === plans.osceSavedCleanconll) expect(grouped.some((item) => item.group === "target:nil:" && item.groupLabel === "NIL · no entity")).toBe(true);
        if (plan === plans.wallStreetConstraintPreview) expect(grouped.some((item) => item.group === "status:unresolved")).toBe(true);
      }
    });

    it("while comparing, each petal orders its occurrences by their group under the other candidate, as contiguous bands drawn in the same angular order", () => {
      const id = "osce";
      const context = overlayItems(cases[id], bridgedCases(id));
      const shown = overlayOutcomes(plans.osceNilPolicyConflictPreview, (occurrenceId) => `reference-plan:${occurrenceId}`);
      const other = overlayOutcomes(plans.osceSavedCleanconll, (occurrenceId) => `reference-plan:${occurrenceId}`);
      const legend = targetLegend(cases[id]);
      const grouped = proposedEntityItems(context, shown, legend, other);
      // The same occurrences and groups as without comparison; only the origin and its rank are added.
      expect(grouped.map((item) => [item.caseId, item.group])).toEqual(proposedEntityItems(context, shown, legend).map((item) => [item.caseId, item.group]));
      const bare = proposedEntityItems(context, other, legend);
      for (const item of grouped) expect(item.origin).toBe(bare.find((b) => b.caseId === item.caseId)!.group);
      // Deterministic: the largest origin of a petal first, ties by key.
      expect(proposedEntityItems(context, shown, legend, other)).toEqual(grouped);
      const layout = consequenceLayout(grouped, contextSeed(cases[id], grouped), size, "Proposed entity", undefined, true);
      const originOf = new Map(grouped.map((item) => [item.caseId, item]));
      layout.rows.forEach((row, index) => {
        const placed = layout.placed.filter((item) => item.row === index && !item.teacher).map((item) => item.node.case_id);
        const bands = originBands(placed, originOf);
        // Each origin is one band (contiguous), the bands are largest first, and together they hold the petal exactly.
        expect(new Set(bands.map((band) => band.origin)).size).toBe(bands.length);
        expect(bands.map((band) => band.ids.length)).toEqual([...bands.map((band) => band.ids.length)].sort((a, b) => b - a));
        expect(bands.flatMap((band) => band.ids).sort()).toEqual([...row.caseIds].sort());
      });
    });
  });

  describe("consequence field layout (the original evidence field's engine, context inputs only)", () => {
    it("is a pure function of context: identical for any plan or selection, and blind to reference labels", () => {
      for (const id of ids) {
        const items = overlayItems(cases[id], bridgedCases(id));
        const first = layoutOf(cases[id], items);
        const again = layoutOf(cases[id], overlayItems(cases[id], bridgedCases(id)));
        const scrambled = layoutOf(relabelled(cases[id]), overlayItems(relabelled(cases[id]), bridgedCases(id)));
        expect(positions(again)).toEqual(positions(first));
        expect(positions(scrambled)).toEqual(positions(first));
        expect(scrambled.regions.map((region) => region?.d)).toEqual(first.regions.map((region) => region?.d));
      }
    });

    it("draws one petal per source document, never by outcome, and folds one-mention documents together", () => {
      for (const id of ["osce", "wall-street"] as const) {
        const items = overlayItems(cases[id], bridgedCases(id));
        const layout = layoutOf(cases[id], items);
        const documentOf = new Map(cases[id].occurrences.map((item) => [item.id, item.document_id]));
        const documents = new Map<string, number>();
        for (const item of items) documents.set(documentOf.get(item.occurrenceId)!, (documents.get(documentOf.get(item.occurrenceId)!) ?? 0) + 1);
        const singles = [...documents.values()].filter((n) => n === 1).length;
        expect(layout.rows).toHaveLength(documents.size - (singles >= 2 ? singles - 1 : 0));
        expect(layout.placed).toHaveLength(items.length);
      }
    });

    it("puts the most typical context on the pole and every other mention inside its own petal at its context similarity, inside the frame", () => {
      for (const id of ids) {
        const items = finest(id);
        const seed = contextSeed(cases[id], items);
        const layout = consequenceLayout(items, seed, size);
        const pole = layout.radialPole!;
        const others = layout.placed.filter((item) => item.node.case_id !== seed.seed);
        for (const item of layout.placed) {
          expect(item.x).toBeGreaterThan(0);
          expect(item.x).toBeLessThan(size.width);
          expect(item.y).toBeGreaterThan(0);
          expect(item.y).toBeLessThan(size.height);
        }
        const seedItem = layout.placed.find((item) => item.node.case_id === seed.seed)!;
        expect(Math.hypot(seedItem.x - pole.x, seedItem.y - pole.y)).toBeLessThan(1e-6);
        for (const item of others) {
          const region = layout.regions[item.row];
          expect(region?.contains(item.x, item.y)).toBe(true);
        }
        // The radius is data (restored exactly after the collision pass): more similar, never further out.
        const ranked = [...others].sort((a, b) => seed.similarity.get(b.node.case_id)! - seed.similarity.get(a.node.case_id)!);
        const radius = (item: (typeof others)[number]) => Math.hypot(item.x - pole.x, item.y - pole.y);
        for (let i = 1; i < ranked.length; i += 1) expect(radius(ranked[i])).toBeGreaterThanOrEqual(radius(ranked[i - 1]) - 0.01);
      }
    });

    it("links every mention by context paths that end at the typical context, each step more similar to it", () => {
      for (const id of ids) {
        const items = finest(id);
        const seed = contextSeed(cases[id], items);
        expect(seed.similarity.get(seed.seed!)).toBe(1);
        for (const item of items) {
          if (item.caseId === seed.seed) { expect(seed.parent.has(item.caseId)).toBe(false); continue; }
          const up = seed.parent.get(item.caseId)!;
          expect(up === seed.seed || seed.similarity.get(up)! > seed.similarity.get(item.caseId)!).toBe(true);
          let at: string | undefined = item.caseId, steps = 0;
          while (at && at !== seed.seed && steps < items.length) { at = seed.parent.get(at); steps += 1; }
          expect(at).toBe(seed.seed);
        }
        expect(seed.uses.get(seed.seed!)).toBe(items.length);
        expect(contextSeed(relabelled(cases[id]), overlayItems(relabelled(cases[id]), bridgedCases(id), (o) => ({ value: o.document_id, label: o.document_id }))).seed)
          .toBe(contextSeed(cases[id], overlayItems(cases[id], bridgedCases(id), (o) => ({ value: o.document_id, label: o.document_id }))).seed);
      }
    });

    it("measures context distance as token Jaccard", () => {
      expect(contextDistance("shares on Wall Street fell", "shares on Wall Street fell")).toBe(0);
      expect(contextDistance("a b", "c d")).toBe(1);
      expect(contextDistance("a b c", "a b d")).toBeCloseTo(0.5);
    });
  });

  describe("context groups (petals when metadata cannot separate mentions)", () => {
    it("cluster every mention deterministically from its text alone, into a few readable petals", () => {
      for (const id of ids) {
        const planCase = cases[id];
        const first = contextGroups(planCase, () => null);
        expect(first.source).toBe("words");
        expect([...first.groupOf.keys()].sort()).toEqual(planCase.occurrences.map((item) => item.id).sort());
        const groups = new Set([...first.groupOf.values()].map((group) => group.value));
        expect(groups.size).toBeLessThanOrEqual(clusterCount(planCase.occurrences.length));
        if (planCase.occurrences.length >= 8) expect(groups.size).toBeGreaterThanOrEqual(2);
        expect(contextGroups(relabelled(planCase), () => null).groupOf).toEqual(first.groupOf);
        for (const group of first.groupOf.values()) expect(group.label).not.toBe("");
      }
    });

    it("use the context map's positions when every mention has one", () => {
      const planCase = cases["world-cup"];
      const map = new Map(planCase.occurrences.map((item, index) => [item.id, [index < 10 ? 0 : 1, index % 3 * 0.01] as [number, number]]));
      const groups = contextGroups(planCase, (id) => map.get(id) ?? null);
      expect(groups.source).toBe("map");
      // Two far-apart regions of the map never share a petal.
      const side = (id: string) => map.get(id)![0];
      for (const value of new Set([...groups.groupOf.values()].map((group) => group.value)))
        expect(new Set(planCase.occurrences.filter((item) => groups.groupOf.get(item.id)!.value === value).map((item) => side(item.id))).size).toBe(1);
    });
  });
});

describe("elicitation", () => {
  const outcome = (caseId: string, status: OverlayOutcome["status"], currentKey: string, extra: Partial<OverlayOutcome> = {}): OverlayOutcome => ({
    caseId, occurrenceId: caseId, status, currentKey, proposedKey: null, towards: [], reason: "", decidedBy: [], blocked: [], conflicting: [], disputedBy: [], ...extra,
  });
  const changed = (caseId: string, to: string) => outcome(caseId, "changed", "entity:Q1", { proposedKey: to, towards: [to], decidedBy: ["d1"] });

  describe("decision-sensitive evidence elicitation (experimental)", () => {
    it("stays silent when the decisions affect only a few mentions", () => {
      const outcomes = new Map([changed("a", "entity:Q2"), outcome("b", "retained", "entity:Q1")].map((item) => [item.caseId, item]));
      expect(contrastingExamples({ outcomes, groupOf: new Map(), sources: new Map(), nearest: new Map() })).toEqual([]);
    });

    it("ranks by disagreement in outcomes and evidence, spreads across context groups, and never picks a mention for a minority label alone", () => {
      const list = [
        changed("a", "entity:Q2"), changed("b", "entity:Q2"), changed("c", "entity:Q2"), changed("d", "entity:Q2"),
        outcome("conflict", "conflicting", "entity:Q1", { towards: ["entity:Q2", "nil:"], decidedBy: ["d1", "d2"] }),
        outcome("blocked", "blocked", "entity:Q1", { blocked: [{ decision_id: "d1", would_assign: { kind: "entity", id: "Q2" }, by: "constraint", detail: "" }] }),
        // A minority current label with no decision and no evidence against it: not "worth a look".
        outcome("minority", "retained", "entity:Q9"),
      ];
      const outcomes = new Map(list.map((item) => [item.caseId, item]));
      const groupOf = new Map([["a", "g1"], ["b", "g1"], ["c", "g2"], ["d", "g2"], ["conflict", "g1"], ["blocked", "g2"], ["minority", "g3"]]);
      // Two of three sources say Q1 for "c", against the proposed Q2.
      const sources = new Map([["c", [{ source: "ref", key: "entity:Q1" }, { source: "ai", key: "entity:Q1" }, { source: "x", key: "entity:Q2" }]]]);
      // "d"'s most similar context is retained.
      const nearest = new Map([["d", "minority"]]);
      const examples = contrastingExamples({ outcomes, groupOf, sources, nearest, limit: 4 });
      expect(examples[0].caseId).toBe("conflict");
      expect(examples.map((item) => item.caseId)).toContain("blocked");
      expect(examples.map((item) => item.caseId)).not.toContain("minority");
      expect(examples.find((item) => item.caseId === "c")?.reasons.join(" ")).toMatch(/2 of 3 sources label it differently/);
      expect(examples.find((item) => item.caseId === "d")?.contrastWith).toBe("minority");
      // Group spread: the first two picks come from different context groups.
      expect(groupOf.get(examples[0].caseId)).not.toBe(groupOf.get(examples[1].caseId));
      for (const item of examples) expect(item.reasons.join(" ")).not.toMatch(/error|wrong|incorrect/);
    });

    it("shows one representative per kind of disagreement in a group, carrying the others as similar", () => {
      const list = ["a", "b", "c", "d", "e"].map((id) => changed(id, "nil:"));
      const outcomes = new Map(list.map((item) => [item.caseId, item]));
      const groupOf = new Map(list.map((item) => [item.caseId, "politics"]));
      const sources = new Map(list.map((item) => [item.caseId, [{ source: "ref", key: "entity:Q1" }]]));
      const examples = contrastingExamples({ outcomes, groupOf, sources, nearest: new Map() });
      expect(examples).toHaveLength(1);
      expect(examples[0].similar).toHaveLength(4);
    });

    it("finds context neighbours and source labels from text and sources only (label-blind neighbours)", () => {
      const items = overlayItems(cases.osce, bridgedCases("osce"));
      const nearest = nearestContexts(cases.osce, items);
      expect(nearest.size).toBe(items.length);
      for (const [from, to] of nearest) expect(from).not.toBe(to);
      const sources = sourceKeys(cases.osce, items);
      for (const list of sources.values()) for (const item of list) expect(item.source).not.toBe(cases.osce.working_reference);
    });
  });
});
