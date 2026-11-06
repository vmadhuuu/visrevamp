import { fireEvent, screen, waitFor, within, render } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useEffect, type ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useGovernance } from "../../../governance/context";
import { bridgedCases, mockPlannerApi, plans, renderGoverned, savedDecision, stressPlans, cases } from "../../../test/referencePlanFixtures";
import type { DecisionDraft, AnnotationCase, Challenge, Compilation, PlanCase, WhatIf, VerificationResult } from "../../../types";
import { ConsequenceOverlay, ChallengeFlow, SelectionInspector } from "./ConsequenceOverlay";
import england from "../../../../../backend/app/reference_planner/fixtures/england.json";
import { GovernanceProvider } from "../../../governance/GovernanceContext";
import { referencePlanApi } from "../../../services/referencePlanApi";
import recorded from "../../../test/compilationFixture.json";
import { AuthorityDecisionPanel } from "../../evidence-workbench/EvidenceWorkbench";
import { appliesIn, compareOutcomes, entityDistribution, groupSummary, overlapParts, overlayOutcomes, targetLegend, TARGET_HUES, consequenceLayout, contextDistance, contextSeed, overlayItems, proposedEntityItems, effectiveTargetKey, clusterCount, contextGroups, type OverlayOutcome, contrastingExamples, nearestContexts, sourceKeys } from "./consequenceModel";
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
    renderGoverned(<><Draft draft={draft} /><ConsequenceOverlay cases={cases} selectedCaseId={cases[0].annotation_id} onCaseSelect={onCaseSelect} /></>, caseId, cases[0].dataset_metadata.occurrence_id as string);
    return { cases, onCaseSelect };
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
      expect(screen.getByTestId("overlay-diffs")).toHaveTextContent("3 occurrences differ between A and B");
      expect(screen.getAllByTestId(/^overlay-petal-/).filter((petal) => petal.getAttribute("data-differs") === "3")).toHaveLength(1);
      // Inspection names both decisions and what each wants.
      fireEvent.mouseEnter(conflicts[0]);
      const card = screen.getByTestId("overlay-card");
      expect(within(card).getAllByTestId("overlay-card-conflict").map((line) => line.textContent).join(" ")).toMatch(/dec_saved v1: Adopt cleanconll.*wants NIL.*draft-1 \(unsaved\).*wants Organization for Security and Co-operation in Europe/);
      expect(within(card).getByTestId("overlay-card-diff")).toHaveTextContent("A: retained → NIL (dec_saved) · B: conflicting → NIL vs Organization for Security and Co-operation in Europe (Q81299) (dec_saved vs draft-1)");
      // Preview only: the overlay reads plans and never writes.
      expect(api.preview).toHaveBeenCalled();
      expect(api.create).not.toHaveBeenCalled();
      expect(api.revert).not.toHaveBeenCalled();
      expect(api.retract).not.toHaveBeenCalled();
      expect(screen.getByTestId("overlay-preview-only")).toHaveTextContent("Read-only preview");
    });

    it("keeps every position when switching between candidate A and candidate B", async () => {
      mockPlannerApi("osce", plans.osceSavedCleanconll, plans.osceNilPolicyConflictPreview, [savedClean]);
      renderOverlay("osce", linkPolicy);
      await waitFor(() => expect(screen.getByTestId("overlay-count-conflicting")).toHaveAttribute("data-count", "3"));
      const before = transforms();
      const user = userEvent.setup();
      await user.click(screen.getByTestId("overlay-show-A"));
      await waitFor(() => expect(screen.getByTestId("overlay-count-conflicting")).toHaveAttribute("data-count", "0"));
      expect(screen.getAllByTestId(/^overlay-case-/).filter((node) => node.getAttribute("data-status") === "changed")).toHaveLength(8);
      expect(transforms()).toEqual(before);
    });

    it("draws exact planner outcome arcs, opens their occurrences, and restores Context coordinates after entity regrouping", async () => {
      const api = mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetConstraintPreview);
      const { onCaseSelect } = renderOverlay("wall-street", { kind: "explicit_label", label: { kind: "entity", id: "Q11690", title: "Wall Street" }, scope: WALL, rationale: "test proposal" });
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
      expect(onCaseSelect).toHaveBeenCalledWith(exactIds[0]);

      fireEvent.click(screen.getByTestId("overlay-layout-entity"));
      expect(screen.getByTestId("consequence-field")).toHaveAttribute("data-layout-mode", "entity");
      expect(Object.keys(transforms()).sort()).toEqual(Object.keys(context).sort());
      expect(transforms()).not.toEqual(context);
      expect(screen.getAllByTestId(/^overlay-petal-/).some((petal) => Number(petal.getAttribute("data-contexts")) > 1)).toBe(true);
      expect(screen.getByTestId("overlay-caption")).toHaveTextContent("effective proposed entities");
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
      expect(screen.getByTestId("overlay-legend")).toHaveTextContent("4 blocked");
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
      await user.click(screen.getByTestId("overlay-pin"));
      await waitFor(() => expect(screen.getByTestId("overlay-candidate-a")).toHaveTextContent("Pinned draft: Adopt cleanconll"));
      // A pinned draft and the same live draft agree, so nothing differs.
      await waitFor(() => expect(screen.getByTestId("overlay-diffs")).toHaveTextContent("0 occurrences differ"));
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
      expect(screen.getByTestId("overlay-summary-A")).toBeInTheDocument();
      expect(screen.getByTestId("overlay-preview-only")).toHaveTextContent("nothing is applied");
    });

    it("groups the A/B differences by pattern and highlights a pattern's mentions on click", async () => {
      mockPlannerApi("osce", plans.osceSavedCleanconll, plans.osceNilPolicyConflictPreview, [savedClean]);
      function Probe() {
        const governance = useGovernance();
        return <span data-testid="probe">{governance?.highlight ? `${governance.highlight.label}:${governance.highlight.ids.length}` : "none"}</span>;
      }
      const cases = bridgedCases("osce");
      const onCaseSelect = vi.fn();
      renderGoverned(<><Draft draft={linkPolicy} /><Probe /><ConsequenceOverlay cases={cases} selectedCaseId={null} onCaseSelect={onCaseSelect} /></>, "osce", cases[0].dataset_metadata.occurrence_id as string);
      await waitFor(() => expect(screen.getByTestId("overlay-count-conflicting")).toHaveAttribute("data-count", "3"));
      const rows = screen.getAllByTestId("overlay-diff-group");
      expect(rows.map((row) => Number(row.getAttribute("data-count"))).reduce((a, b) => a + b, 0)).toBe(3);
      expect(rows[0]).toHaveTextContent(/A keeps .* · B conflict: /);
      expect(rows[0]).toHaveTextContent(/because dec_saved v1: .*draft-1 \(unsaved\)/);
      // Differing petals say so in words; mentions that do not differ recede.
      expect(screen.getAllByTestId(/^overlay-label-differs-/).map((label) => label.textContent)).toEqual(["3 ≠ A/B"]);
      const glyphs = screen.getAllByTestId(/^overlay-case-/);
      for (const node of glyphs) expect(node.getAttribute("opacity")).toBe(node.hasAttribute("data-differs") ? "1" : "0.4");
      fireEvent.click(rows[0]);
      expect(screen.getByTestId("probe")).toHaveTextContent(new RegExp(`^A≠B in .*:${rows[0].getAttribute("data-count")}$`));
      expect(onCaseSelect).toHaveBeenCalled();
    });

    it("with no decision, shows context groups and current labels only: neutral rings, no outcomes, no exceptions", async () => {
      mockPlannerApi("england", stressPlans.england.saved, stressPlans.england.saved);
      renderOverlay("england", null);
      await waitFor(() => expect(screen.getByTestId("consequence-overlay")).toHaveAttribute("data-structure", "true"));
      expect(screen.getByTestId("overlay-hub")).toHaveAccessibleName(/^Now: /);
      expect(screen.queryByTestId("overlay-exceptions")).toBeNull();
      expect(screen.queryAllByTestId(/^overlay-exception-/)).toHaveLength(0);
      expect(screen.queryAllByTestId(/^overlay-towards-/)).toHaveLength(0);
      expect(screen.getByTestId("overlay-legend")).toHaveTextContent("Cores: current labels");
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
      expect(screen.getByTestId("overlay-grouping-note")).toHaveTextContent(/context groups from shared wording.*not evidence of correctness/);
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

    it("inspects a petal (labels, source disagreements, outcomes) and a mention (evidence, context, outcome); its actions only navigate", async () => {
      const api = mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview);
      const draft: DecisionDraft = { kind: "select_reference", reference: "cleanconll", scope: WALL, rationale: "CleanCoNLL" };
      function Probe() {
        const governance = useGovernance();
        return <span data-testid="focus-probe">{governance?.focusRequest ? `${governance.focusRequest.target}:${governance.focusRequest.occurrenceId}` : "none"}</span>;
      }
      const cases = bridgedCases("wall-street");
      const onSelect = vi.fn();
      renderGoverned(<><Draft draft={draft} /><Probe /><ConsequenceOverlay cases={cases} selectedCaseId={cases[0].annotation_id} onCaseSelect={vi.fn()} /></>, "wall-street", cases[0].dataset_metadata.occurrence_id as string, onSelect);
      await waitFor(() => expect(screen.getByTestId("overlay-count-changed")).toHaveAttribute("data-count", "2"));
      // A/B opens on its differences; the inspector is one click away.
      expect(screen.getByTestId("overlay-tab-diffs")).toHaveAttribute("aria-selected", "true");
      const petal = screen.getAllByTestId(/^overlay-petal-/)[0];
      fireEvent.click(petal);
      const inspector = await screen.findByTestId("inspector-petal");
      expect(screen.getByTestId("overlay-tab-inspect")).toHaveAttribute("aria-selected", "true");
      expect(within(inspector).getByTestId("inspector-entities").textContent).toMatch(/\d/);
      expect(within(inspector).getByTestId("inspector-disagreements")).toHaveTextContent(/Sources differ from the current label/);
      expect(within(inspector).getByTestId("inspector-petal-outcomes")).toBeInTheDocument();
      // A mention: its current label, A and B outcomes with what decided them, each source, and its source context.
      fireEvent.click(screen.getByTestId("overlay-case-reference-plan:aida:1008:0"));
      const mention = await screen.findByTestId("inspector-mention");
      expect(within(mention).getByTestId("inspector-outcome-B")).toHaveTextContent(/B/);
      expect(within(mention).getByTestId("inspector-evidence").querySelectorAll("li").length).toBeGreaterThan(1);
      expect(within(mention).getByTestId("inspector-context")).toHaveTextContent("Wall Street");
      fireEvent.click(within(mention).getByTestId("inspector-inspect-evidence"));
      expect(screen.getByTestId("focus-probe")).toHaveTextContent("evidence:aida:1008:0");
      fireEvent.click(within(mention).getByTestId("inspector-refine"));
      expect(screen.getByTestId("focus-probe")).toHaveTextContent("decision:aida:1008:0");
      expect(onSelect).toHaveBeenCalledWith("aida:1008:0");
      // No applicability action is offered when the planner has no scope membership to show.
      expect(within(mention).queryByTestId("inspector-review-applicability")).toBeNull();
      expect(api.create).not.toHaveBeenCalled();
      expect(api.revert).not.toHaveBeenCalled();
    });

    it("reviews applicability from the planner's scope membership, and lists a few contrasting mentions worth a look (experimental), without writing", async () => {
      const all = plans.osceSavedCleanconll.outcomes.map((outcome) => outcome.occurrence_id);
      const members = (ids: string[], excluded: string[] = []) => ({ in: ids, excluded, stopped: [] });
      const preview = { ...plans.osceNilPolicyConflictPreview, scope_members: { dec_saved: members(all), "draft-1": members(all.slice(1), all.slice(0, 1)) } };
      const api = mockPlannerApi("osce", { ...plans.osceSavedCleanconll, scope_members: { dec_saved: members(all) } }, preview, [savedClean]);
      const cases = bridgedCases("osce");
      const first = cases.find((item) => item.dataset_metadata.occurrence_id === all[0])!;
      renderGoverned(<><Draft draft={linkPolicy} /><ConsequenceOverlay cases={cases} selectedCaseId={first.annotation_id} onCaseSelect={vi.fn()} /></>, "osce", all[0]);
      await waitFor(() => expect(screen.getByTestId("overlay-count-conflicting")).toHaveAttribute("data-count", "3"));
      fireEvent.click(screen.getByTestId("overlay-tab-inspect"));
      fireEvent.click(screen.getByTestId("inspector-review-applicability"));
      expect(screen.getByLabelText("Applicability details")).toHaveFocus();
      expect(screen.getByTestId("inspector-applies-dec_saved")).toHaveAttribute("data-covered", "1");
      expect(screen.getByTestId("inspector-applies-draft-1")).toHaveTextContent("listed as an exception here");
      // Experimental: conflicts lead, every example says why, nothing is called an error.
      fireEvent.click(screen.getByTestId("overlay-tab-review"));
      const examples = screen.getAllByTestId("review-example");
      expect(examples.length).toBeGreaterThan(0);
      expect(examples.length).toBeLessThanOrEqual(4);
      expect(examples[0].textContent).toMatch(/conflict/);
      for (const example of examples) expect(example.textContent).not.toMatch(/error|wrong|incorrect/i);
      expect(api.create).not.toHaveBeenCalled();
    });
  });
});

/**
 * View 4's selection inspector and challenge flow, on the backend's own compilation of the AIDA
 * England case (src/test/compilationFixture.json). The API is stubbed per test; what the backend
 * computes (suggestions, previews) is tested in backend tests/test_refinement.py.
 */
describe("ChallengePanel", () => {
  afterEach(() => vi.restoreAllMocks());

  const planCase = england as unknown as PlanCase;
  const compiled = recorded.text.compilation as unknown as Compilation;
  const occurrenceOf = (id: string) => planCase.occurrences.find((o) => o.id === id);
  const challenge = (kind: Challenge["kind"], ids: string[]): Challenge => ({
    id: "chl_test", case_id: "england", convention_id: "conv_en", interpretation_id: "int_en", version: 1, status: "open", kind,
    occurrence_ids: ids, feedback: "", baseline: { compilation_id: "cmp_en", interpretation_version: 1, convention_version: 2 },
    original: [], action: null, preview: null, resolution: null, created_at: null,
  });

  function wrap(ui: ReactNode) {
    vi.spyOn(referencePlanApi, "case").mockResolvedValue(planCase);
    vi.spyOn(referencePlanApi, "decisions").mockResolvedValue([]);
    vi.spyOn(referencePlanApi, "conventions").mockResolvedValue([]);
    vi.spyOn(referencePlanApi, "preview").mockResolvedValue(compiled.plan);
    const occurrence = planCase.occurrences[0];
    return render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <GovernanceProvider caseId="england" onSelectOccurrence={vi.fn()}
          selectedCase={{ annotation_id: `reference-plan:${occurrence.id}`, dataset_metadata: { occurrence_id: occurrence.id } } as unknown as AnnotationCase}>
          {ui}
        </GovernanceProvider>
      </QueryClientProvider>,
    );
  }

  function Refinement() {
    const governance = useGovernance();
    return <output data-testid="refinement-state">{governance?.refinement ? `${governance.refinement.action.kind} ${governance.refinement.review}` : "none"}</output>;
  }

  describe("View 4 · selection and challenge", () => {
    it("lists exactly the selected occurrences with their compiled outcome; only in-scope ones can be challenged", async () => {
      const onChallenge = vi.fn();
      wrap(<SelectionInspector compiled={compiled} occurrenceIds={["aida:1113:12", "aida:1054:3"]} occurrenceOf={occurrenceOf}
        onInspectEvidence={vi.fn()} onRefine={vi.fn()} onPoint={vi.fn()} onNarrow={vi.fn()} onClear={vi.fn()} onChallenge={onChallenge} />);
      const contradicted = screen.getByTestId("selected-aida:1113:12");
      expect(contradicted).toHaveAttribute("data-eligibility", "needs_review");
      expect(contradicted).toHaveTextContent(/England \(Q21\) → England men's national association football team/);
      expect(contradicted).toHaveTextContent("evidence contradicts");
      const dateline = screen.getByTestId("selected-aida:1054:3"); // out of scope: no outcome to challenge
      expect(within(dateline).getByRole("checkbox")).toBeDisabled();
      await userEvent.click(screen.getByTestId("challenge-outcome"));
      expect(onChallenge).toHaveBeenCalledWith(["aida:1113:12"]);
    });

    it("one occurrence: current and proposed entity, applicability, evidence, repair status and governing versions, with labelled actions", async () => {
      const onRefine = vi.fn(), onInspect = vi.fn();
      wrap(<SelectionInspector compiled={compiled} occurrenceIds={["aida:1113:12"]} occurrenceOf={occurrenceOf}
        onInspectEvidence={onInspect} onRefine={onRefine} onPoint={vi.fn()} onNarrow={vi.fn()} onClear={vi.fn()} onChallenge={vi.fn()} />);
      const card = screen.getByTestId("selected-aida:1113:12");
      expect(card).toHaveTextContent("Current England (Q21)");
      expect(card).toHaveTextContent(/Proposed England men's national association football team/);
      expect(card).toHaveTextContent(/Applies\s*In scope/);
      expect(card).toHaveTextContent(/Evidence\s*Evidence contradicts/);
      expect(card).toHaveTextContent(/Repair\s*Needs review/);
      expect(card).toHaveTextContent(`Governed byconvention ${compiled.convention_id} v2 · interpretation v1 (proposed)`);
      await userEvent.click(screen.getByTestId("review-in-view3"));
      expect(onRefine).toHaveBeenCalledWith("aida:1113:12");
      await userEvent.click(screen.getByTestId("inspect-in-view2"));
      expect(onInspect).toHaveBeenCalledWith("aida:1113:12");
    });

    it("in a crowded group, points at an exact occurrence, checks none then the intended ones, and narrows to them", async () => {
      const onPoint = vi.fn(), onNarrow = vi.fn(), onChallenge = vi.fn();
      const crowd = ["aida:1054:0", "aida:1054:4", "aida:1054:7", "aida:1054:8"];
      wrap(<SelectionInspector compiled={compiled} occurrenceIds={crowd} occurrenceOf={occurrenceOf}
        onInspectEvidence={vi.fn()} onRefine={vi.fn()} onPoint={onPoint} onNarrow={onNarrow} onClear={vi.fn()} onChallenge={onChallenge} />);
      const user = userEvent.setup();
      await user.click(screen.getByTestId("point-aida:1054:4"));
      expect(onPoint).toHaveBeenCalledWith("aida:1054:4");
      await user.click(screen.getByTestId("check-none"));
      expect(screen.getByTestId("challenge-outcome")).toBeDisabled();
      await user.click(screen.getByLabelText("Include aida:1054:4"));
      await user.click(screen.getByTestId("narrow-selection"));
      expect(onNarrow).toHaveBeenCalledWith(["aida:1054:4"]);
      await user.click(screen.getByTestId("challenge-outcome"));
      expect(onChallenge).toHaveBeenCalledWith(["aida:1054:4"]);
    });

    it("outside scope: records the challenge, offers exact refinements, previews without writing, and hands over to View 3", async () => {
      const created = vi.spyOn(referencePlanApi, "challenge").mockResolvedValue(challenge("outside_scope", ["aida:1113:12"]));
      const body = { ...recorded.text.interpretation.body, exceptions: [{ occurrence_id: "aida:1113:12", reason: "x", origin: "challenge chl_test" }] };
      vi.spyOn(referencePlanApi, "challengeSuggestions").mockResolvedValue({ challenge_id: "chl_test", kind: "outside_scope", agent: "Suggestions come from shared context",
        options: [{ kind: "exception", description: "An exception for exactly the 1 selected occurrence(s)", body: body as never, affected: ["aida:1113:12"], extra: [] },
          { kind: "scope_restriction", description: "Outside scope when the text before ends with the words “in”", affected: ["aida:1113:12", "aida:1048:4"], extra: ["aida:1048:4"],
            predicate: { field: "before", op: "ends_with", values: ["in"], clause: "" } }] });
      const preview: WhatIf = { complete: true, baseline: { compilation_id: "cmp_en", interpretation_version: 1, convention_version: 2, kg_source: "recorded", saved_plan: "x" },
        diffs: [], baseline_plan: compiled.plan, candidate_plan: compiled.plan,
        summary: { occurrences: 37, changed: 1, unchanged: 36, by_change: { eligibility_changed: 1 }, newly_blocked: 0, needs_review: 0, proposals_before: 1, proposals_after: 1, precedence_preserved: true } };
      const whatIf = vi.spyOn(referencePlanApi, "whatIf").mockResolvedValue(preview);
      const drafted = vi.spyOn(referencePlanApi, "draftChallengeAction").mockResolvedValue({ ...challenge("outside_scope", ["aida:1113:12"]), version: 2, status: "drafted" });
      const decide = vi.spyOn(referencePlanApi, "createDecision");
      wrap(<><ChallengeFlow compiled={compiled} occurrenceIds={["aida:1113:12"]} occurrenceOf={occurrenceOf} onInspectEvidence={vi.fn()} onClose={vi.fn()} /><Refinement /></>);
      const user = userEvent.setup();
      await user.click(screen.getByTestId("challenge-kind-outside_scope"));
      await user.type(screen.getByLabelText("Your feedback"), "the place, not the team");
      await user.click(screen.getByTestId("challenge-continue"));
      expect(created).toHaveBeenCalledWith("int_en", { kind: "outside_scope", occurrence_ids: ["aida:1113:12"], feedback: "the place, not the team", compilation_id: compiled.id });
      const restriction = await screen.findByTestId("refinement-option-scope_restriction");
      expect(restriction).toHaveTextContent("exact meaning: the text before ends with the words “in”");
      expect(within(restriction).getByTestId("option-reach")).toHaveTextContent("takes 2 out of scope: 1 challenged + 1 not challenged");
      expect(within(restriction).getByTestId("also-excluded-aida:1048:4")).toHaveTextContent("England");
      expect(within(screen.getByTestId("refinement-option-exception")).getByTestId("option-reach")).toHaveTextContent("1 challenged only");
      await user.click(screen.getByTestId("preview-refinement"));
      expect(whatIf).toHaveBeenCalledWith("int_en", { body, decisions: [], compilation_id: compiled.id });
      expect(await screen.findByTestId("refinement-preview")).toHaveTextContent("1 change (1 eligibility changed) · 36 unchanged");
      expect(screen.getByTestId("refinement-state")).toHaveTextContent("exception false");
      await user.click(screen.getByTestId("review-refinement"));
      await waitFor(() => expect(screen.getByTestId("refinement-state")).toHaveTextContent("exception true"));
      expect(drafted).toHaveBeenCalledWith("chl_test", expect.objectContaining({ expected_version: 1, preview: preview.summary }));
      expect(decide).not.toHaveBeenCalled();
    });

    it("asks the AI, on request, for a revised interpretation from the challenge and its feedback; it is previewed like any refinement and carries its suggestion id", async () => {
      vi.spyOn(referencePlanApi, "compilerStatus").mockResolvedValue({ available: true, reason: "", model: "test-model" });
      vi.spyOn(referencePlanApi, "challenge").mockResolvedValue(challenge("outside_scope", ["aida:1113:12"]));
      vi.spyOn(referencePlanApi, "challengeSuggestions").mockResolvedValue({ challenge_id: "chl_test", kind: "outside_scope", agent: "", options: [] });
      const body = { ...recorded.text.interpretation.body, assumptions: [{ text: "A place after “in” is the country.", clause: "" }] };
      const ask = vi.spyOn(referencePlanApi, "agentRevision").mockResolvedValue({ kind: "agent_revision", description: "The AI's revised interpretation (test-model), answering this challenge",
        body: body as never, suggestion_id: "sug_1", proposed_by: { kind: "agent", model: "test-model", prompt_version: "v+revision-v1" } });
      const whatIf = vi.spyOn(referencePlanApi, "whatIf").mockResolvedValue({ complete: false, reason: "test" });
      wrap(<><ChallengeFlow compiled={compiled} occurrenceIds={["aida:1113:12"]} occurrenceOf={occurrenceOf} onInspectEvidence={vi.fn()} onClose={vi.fn()} /><Refinement /></>);
      const user = userEvent.setup();
      await user.type(screen.getByLabelText("Your feedback"), "the place, not the team");
      await user.click(screen.getByTestId("challenge-continue"));
      await waitFor(() => expect(screen.getByTestId("ask-ai-revision")).toBeEnabled());
      expect(ask).not.toHaveBeenCalled(); // never automatic
      await user.click(screen.getByTestId("ask-ai-revision"));
      const option = await screen.findByTestId("refinement-option-agent_revision");
      expect(option).toHaveTextContent("assumption: A place after “in” is the country.");
      await user.click(screen.getByTestId("preview-refinement"));
      expect(whatIf).toHaveBeenCalledWith("int_en", { body, decisions: [], compilation_id: compiled.id });
      expect(screen.getByTestId("refinement-state")).toHaveTextContent("agent_revision false");
    });

    it("an incomplete preview shows the backend's reason and no counts, and cannot be handed over", async () => {
      vi.spyOn(referencePlanApi, "challenge").mockResolvedValue(challenge("outside_scope", ["aida:1113:12"]));
      vi.spyOn(referencePlanApi, "challengeSuggestions").mockResolvedValue({ challenge_id: "chl_test", kind: "outside_scope", agent: "",
        options: [{ kind: "exception", description: "An exception", body: recorded.text.interpretation.body as never, affected: ["aida:1113:12"], extra: [] }] });
      vi.spyOn(referencePlanApi, "whatIf").mockResolvedValue({ complete: false, reason: "2 occurrence(s) need knowledge-graph answers the pinned compilation did not record" });
      wrap(<ChallengeFlow compiled={compiled} occurrenceIds={["aida:1113:12"]} occurrenceOf={occurrenceOf} onInspectEvidence={vi.fn()} onClose={vi.fn()} />);
      const user = userEvent.setup();
      await user.click(screen.getByTestId("challenge-continue"));
      await user.click(await screen.findByTestId("preview-refinement"));
      const shown = await screen.findByTestId("refinement-preview");
      expect(shown).toHaveAttribute("data-complete", "false");
      expect(shown).toHaveTextContent("did not record");
      expect(shown.textContent).not.toMatch(/\d+ change/);
      expect(screen.queryByTestId("review-refinement")).toBeNull();
    });

    it("wrong target: says the agent cannot reconsider single occurrences, and builds a reviewer decision from the chosen target", async () => {
      vi.spyOn(referencePlanApi, "challenge").mockResolvedValue(challenge("wrong_target", ["aida:1078:4"]));
      vi.spyOn(referencePlanApi, "challengeSuggestions").mockResolvedValue({ challenge_id: "chl_test", kind: "wrong_target",
        agent: "The compiler agent interprets conventions; it does not reconsider single occurrences. A reviewer chooses the target.",
        options: [{ kind: "target_correction", occurrence_id: "aida:1078:4", candidates: [{ id: "Q47762", title: "England national football team", role: "proposal" }, { id: "Q21", title: "England", role: "current" }] },
          { kind: "unresolved", description: "Leave it unresolved" }] });
      const whatIf = vi.spyOn(referencePlanApi, "whatIf").mockResolvedValue({ complete: false, reason: "test" });
      wrap(<ChallengeFlow compiled={compiled} occurrenceIds={["aida:1078:4"]} occurrenceOf={occurrenceOf} onInspectEvidence={vi.fn()} onClose={vi.fn()} />);
      const user = userEvent.setup();
      await user.click(screen.getByTestId("challenge-kind-wrong_target"));
      await user.click(screen.getByTestId("challenge-continue"));
      expect(await screen.findByText(/does not reconsider single occurrences/)).toBeInTheDocument();
      expect(screen.getByTestId("preview-refinement")).toBeDisabled(); // no target chosen yet: nothing to preview
      await user.selectOptions(screen.getByTestId("target-aida:1078:4"), "Q21");
      await user.click(screen.getByTestId("preview-refinement"));
      expect(whatIf).toHaveBeenCalledWith("int_en", expect.objectContaining({ decisions: [expect.objectContaining({
        kind: "explicit_label", label: { kind: "entity", id: "Q21", title: "England" }, scope: { kind: "annotation", occurrence_ids: ["aida:1078:4"] } })] }));
    });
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
      expect(screen.queryByTestId("overlay-tab-verify")).toBeNull();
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
      expect(screen.queryByTestId("overlay-tab-verify")).toBeNull(); // no draft, no questions
      await previewDraft(user);
      await user.click(await screen.findByTestId("overlay-tab-verify"));
      expect(ask).toHaveBeenLastCalledWith("osce", expect.objectContaining({ kind: "explicit_label" }), "aida:1034:0");
      const question = screen.getByTestId("verification-question");
      expect(question).toHaveAttribute("data-kind", "exception");
      expect(screen.getByTestId("overlay-verify")).toHaveTextContent("Experimental");
      await user.click(within(question).getByTestId("verification-answer-except"));
      // View 3's form takes the exception; its draft is previewed again with it.
      await waitFor(() => expect(api.preview).toHaveBeenLastCalledWith("osce", {
        draft_decisions: [expect.objectContaining({ exclude_ids: ["aida:1034:11"] })] }));
      expect(api.create).not.toHaveBeenCalled();
    });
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
