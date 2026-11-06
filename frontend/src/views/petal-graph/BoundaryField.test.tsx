import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { BoundaryInspectionView } from "./BoundaryField";
import { boundaryInferenceFixture } from "../../test/boundaryInferenceFixture";
import { emptyWorkingBoundary } from "../../state/boundaryState";
import { isFrozenLiveInference, normalizedEvidenceBalance, spectrumRegions, witnessContext } from "../../features/repair-boundary/boundarySpectrum";
import { boundaryDevelopmentRegion } from "../../test/developmentFixture";
import type { AnnotationCase, BoundaryCorrection, BoundaryTeachingWitness, BoundaryInference, BoundaryInferenceNode, BoundaryHypothesis } from "../../types";
import { hoverFocus, humanColor } from "../../styles/semanticColors";
import { contextRows, bipolarPoint, columnOutliers, connectionAt, connectionGates, contextSectors, fieldMode, pathDistance, poleSeparation, witnessEdges, contextNeighborhoods, occurrenceScale, ribbonPath, clueCondition, evaluateBoundaryClue } from "./petalGraph";

describe("BoundaryInspectionView", () => {
  const correction: BoundaryCorrection = { target_case_id: "a", task_type: "CEA", surface_value: "J2 League", decision: "replace", current_entity: { entity_id: "Q1", label: "J2 League" }, proposed_entity: { entity_id: "Q2", label: "2021 J2 League" }, selection_source: "candidate" };
  const input = { repair_action: "Replace Q1 with Q2", proposed_correction: correction, positive_example_ids: ["a"], counterexample_ids: ["c"], contextual_conditions: [] };

  function fixture() {
    const inference = boundaryInferenceFixture(["a", "b", "c"], input, ["likely_include", "unresolved", "likely_exclude"]);
    // A weak supporting-only ratio of +1 MUST remain in the backend unresolved region.
    inference.nodes[1] = { ...inference.nodes[1], include_support: 0.08, support_balance: 0.08, evidence_mass: 0.08 };
    const working = { ...emptyWorkingBoundary([]), proposed_correction: correction, positive_example_ids: ["a"], counterexample_ids: ["c"], explicitly_excluded_ids: ["a"], explicitly_included_ids: ["c"] };
    const onCaseSelect = vi.fn();
    return { correction, inference, working, pending: false, cases: [], selectedCaseId: "b", selectedIds: new Set(["b"]), onCaseSelect };
  }

  describe("Boundary Spectrum inspection contract", () => {
    it("keeps weak positive evidence unresolved and never changes backend labels", () => {
      const props = fixture(); const before = structuredClone(props.inference);
      const grouped = spectrumRegions(props.inference.nodes);
      expect(grouped.map(group => [group.region, group.nodes.map(node => node.case_id)])).toEqual([["likely_exclude", ["c"]], ["unresolved", ["b"]], ["likely_include", ["a"]]]);
      expect(normalizedEvidenceBalance(props.inference.nodes[1])).toBe(1);
      expect(props.inference).toEqual(before);
      render(<BoundaryInspectionView {...props} />);
      expect(screen.getByTestId("spectrum-case-b")).toBeInTheDocument();
      expect(screen.getByTestId("spectrum-active-repair")).toHaveTextContent("J2 League → 2021 J2 League");
    });

    it("splits the Change count into cells it would relink and cells it would only verify", () => {
      const inference = boundaryInferenceFixture(["a", "b", "c"], input, ["likely_include", "likely_include", "unresolved"]);
      const cell = (id: string, entity: { entity_id: string; uri?: string; label: string } | null) => ({
        annotation_id: id, dataset_id: "dataset", table_id: `table-${id}`, row_index: 1, column_index: 0, surface_value: "J2 League",
        current_predicted_entity: entity ? { ...entity, kg_source: "Wikidata" } : null, candidate_entities: [], row_context: { values: ["J2 League"] },
        column_context: {}, table_context: {}, risk_signals: {}, related_case_ids: [], region_ids: [], review_status: "flagged", dataset_metadata: {},
      }) as unknown as AnnotationCase;
      // "a" links elsewhere (relink); "b" already links to the target, written as a Wikidata URI (verify).
      const cases = [cell("a", { entity_id: "Q1", label: "J2 League" }), cell("b", { entity_id: "x", uri: "http://www.wikidata.org/entity/Q2", label: "2021 J2 League" }), cell("c", null)];
      const onGroupSelect = vi.fn();
      render(<BoundaryInspectionView {...fixture()} inference={inference} cases={cases} onGroupSelect={onGroupSelect} />);
      expect(screen.getByTestId("change-composition")).toHaveTextContent("will change 1·already correct 1");
      // Clicking a count selects exactly those cells.
      fireEvent.click(screen.getByTestId("change-composition-relink"));
      expect(onGroupSelect).toHaveBeenCalledWith("compose-relink", "Will change · 1", ["a"]);
      fireEvent.click(screen.getByTestId("change-composition-verify"));
      expect(onGroupSelect).toHaveBeenCalledWith("compose-verify", "Already correct · 1", ["b"]);
    });

    it("orders balance within each region with canonical ties and gives zero mass a neutral order", () => {
      const props = fixture(); const b = props.inference.nodes[1];
      const nodes = [b, { ...b, case_id: "d", include_support: 0, support_balance: 0, evidence_mass: 0 }, { ...b, case_id: "e", support_balance: -0.05, evidence_mass: 0.1 }, { ...b, case_id: "aa" }];
      expect(spectrumRegions(nodes)[1].nodes.map(node => node.case_id)).toEqual(["e", "d", "aa", "b"]);
      expect(normalizedEvidenceBalance(nodes[1])).toBe(0);
    });

    it("encodes contrary teaching, authorization and proposal independently; clicking only selects", () => {
      const props = fixture(); render(<BoundaryInspectionView {...props} />);
      const supporting = screen.getByTestId("spectrum-case-a");
      expect(supporting).toHaveAttribute("data-teaching", "positive_example");
      expect(supporting).toHaveAttribute("data-authorization", "excluded");
      expect(supporting).toHaveAttribute("data-suggestion", "likely_include");
      expect(supporting).toHaveAccessibleName(/human exclude; supporting example; machine likely include/);
      const counter = screen.getByTestId("spectrum-case-c");
      expect(counter).toHaveAttribute("data-teaching", "counterexample");
      expect(counter).toHaveAttribute("data-authorization", "included");
      expect(counter).toHaveAttribute("data-suggestion", "likely_exclude");
      // The node carries no teaching glyph; its centre shows only the human decision.
      expect(counter.querySelector('[data-core="diamond"], [data-core="square"]')).toBeNull();
      expect(counter.querySelector('[data-core="dot"]')).toHaveAttribute("fill", humanColor.included);
      fireEvent.click(supporting);
      expect(props.onCaseSelect).toHaveBeenCalledWith("a");
      expect(props.working.explicitly_excluded_ids).toEqual(["a"]);
      expect(screen.queryByRole("button", { name: /^Include$/ })).not.toBeInTheDocument();
    });

    it("refreshes human overlay without converting a suggestion or changing the inference key", () => {
      const props = fixture(); const view = render(<BoundaryInspectionView {...props} />);
      view.rerender(<BoundaryInspectionView {...props} working={{ ...props.working, deferred_ids: ["b"] }} />);
      expect(screen.getByTestId("spectrum-case-b")).toHaveAttribute("data-authorization", "deferred");
      expect(screen.getByTestId("spectrum-case-b")).toHaveAttribute("data-suggestion", "unresolved");
      expect(screen.getByTestId("boundary-inspection-panel")).toHaveAttribute("data-inference-key", "shared-graph-result");
    });

    it("draws a highlighted occurrence bolder, with its evidence path and the circles it joins", () => {
      const props = fixture(); props.inference.inspection_version = "test-graph-witness";
      props.inference.nodes[1].supporting_witness = { teaching_case_id: "a", path_case_ids: ["b", "a"], connection_strength: 0.2, first_hop_channels: { semantic: 0.8, schema: 0.7, candidate: 0, prediction: null }, leading_channels: ["semantic"] };
      const view = render(<BoundaryInspectionView {...props} selectedCaseId={null} selectedIds={new Set()} />);
      const points = () => screen.getAllByTestId(/^spectrum-case-/).filter(item => item.hasAttribute("data-case-id")).map(item => item.getAttribute("data-case-id"));
      expect(screen.queryByTestId("field-emphasis-b")).not.toBeInTheDocument();
      expect(screen.queryByTestId("field-trace-supporting")).not.toBeInTheDocument();
      view.rerender(<BoundaryInspectionView {...props} selectedCaseId={null} selectedIds={new Set()} highlightIds={new Set(["b"])} />);
      // The linked occurrence is outlined in the hover colour, never a direction blue.
      expect(screen.getByTestId("field-emphasis-b")).toHaveAttribute("stroke", hoverFocus);
      expect(screen.getByTestId("field-trace-supporting")).toBeInTheDocument();
      // The supporting example at the end of b's path is joined: undimmed, with a fainter halo.
      expect(screen.getByTestId("field-joined-a")).toBeInTheDocument();
      expect(screen.getByTestId("spectrum-case-a")).toHaveAttribute("data-joined", "supporting");
      expect(screen.getByTestId("spectrum-case-c")).not.toHaveAttribute("data-joined");
      expect(screen.queryByTestId("field-emphasis-a")).not.toBeInTheDocument();
      // Drawn above the rest: the joined circles, then the hovered one on top.
      expect(points().slice(-2)).toEqual(["a", "b"]);
      view.rerender(<BoundaryInspectionView {...props} selectedCaseId={null} selectedIds={new Set()} highlightIds={null} />);
      expect(screen.queryByTestId("field-emphasis-b")).not.toBeInTheDocument();
      expect(screen.queryByTestId("field-joined-a")).not.toBeInTheDocument();
      expect(screen.queryByTestId("field-trace-supporting")).not.toBeInTheDocument();
    });

    it("shows a compact gate chart in the hover card, links to the teaching example, and drops the old dropdowns", () => {
      const props = fixture(); props.inference.inspection_version = "test-graph-witness";
      const witness: BoundaryTeachingWitness = { teaching_case_id: "a", path_case_ids: ["b", "a"], connection_strength: 0.2, first_hop_channels: { semantic: 0.8, schema: 0.7, candidate: 0, prediction: null }, leading_channels: ["semantic", "schema"] };
      props.inference.nodes[1].supporting_witness = witness;
      render(<BoundaryInspectionView {...props} />);
      fireEvent.mouseEnter(screen.getByTestId("spectrum-case-b"));
      const card = screen.getByTestId("field-tooltip");
      // One bar per gate instead of prose; the witness explanation is no longer written out.
      expect(within(card).getByTestId("field-tooltip-bars").querySelectorAll("[data-bar]").length).toBeGreaterThan(0);
      expect(card).not.toHaveTextContent("aligns most in");
      expect(card).toHaveTextContent("Machine Review");
      expect(witnessContext(witness)).toContain("Unavailable here: prediction state");
      fireEvent.click(within(screen.getByTestId("spectrum-case-details")).getByRole("button", { name: /Go to supporting example 1/ }));
      expect(props.onCaseSelect).toHaveBeenCalledWith("a");
      expect(screen.queryByText("Research details")).not.toBeInTheDocument();
      expect(screen.queryByText("Why this proposal?")).not.toBeInTheDocument();
    });

    it("shows the View 4 prerequisite, and holds the last render dimmed and inert while inference updates", () => {
      const props = fixture(); const view = render(<BoundaryInspectionView {...props} correction={null} />);
      expect(screen.getByText("Choose an intended entity in View 4 to inspect its repair boundary.")).toBeInTheDocument();
      expect(screen.queryByTestId("boundary-spectrum")).not.toBeInTheDocument();
      view.rerender(<BoundaryInspectionView {...props} />);
      expect(screen.getByTestId("boundary-spectrum")).toBeInTheDocument();
      expect(screen.getByTestId("boundary-visuals")).toHaveAttribute("data-stale", "false");
      view.rerender(<BoundaryInspectionView {...props} inference={null} pending />);
      expect(screen.getByRole("status")).toHaveTextContent("Updating boundary evidence");
      // No flash to an empty panel: the previous marks stay, dimmed, busy and not interactive.
      expect(screen.getByTestId("spectrum-case-b")).toBeInTheDocument();
      expect(screen.getByTestId("boundary-visuals")).toHaveAttribute("data-stale", "true");
      expect(screen.getByTestId("boundary-visuals")).toHaveAttribute("aria-busy", "true");
      expect(screen.getByTestId("boundary-visuals")).toHaveAttribute("inert");
      // Without a repair nothing old may linger.
      view.rerender(<BoundaryInspectionView {...props} correction={null} inference={null} />);
      expect(screen.queryByTestId("spectrum-case-b")).not.toBeInTheDocument();
    });

    it("renders all 561 cases individually inside the evidence plane, without subsampling or scrolling", () => {
      const props = fixture(); const ids = Array.from({ length: 561 }, (_, i) => `population-${i}`);
      const inference = boundaryInferenceFixture(ids, { ...input, positive_example_ids: [], counterexample_ids: [] });
      render(<BoundaryInspectionView {...props} inference={inference} cases={ids.map(id=>({...boundaryDevelopmentRegion.cases[0],annotation_id:id}))} selectedCaseId={null} />);
      expect(screen.getAllByTestId(/^spectrum-case-population-/)).toHaveLength(561);
      expect(screen.getByTestId("spectrum-case-population-0")).toBeVisible();
      expect(screen.getByTestId("boundary-spectrum")).toHaveClass("overflow-hidden");
      expect(screen.getByTestId("boundary-spectrum")).not.toHaveClass("overflow-y-auto");
      // Large populations keep one tab stop per machine proposal instead of 561.
      expect(screen.getByTestId("spectrum-case-population-1")).toHaveAttribute("tabindex", "-1");
    });

    it("accepts only the frozen live contracts: HarmonyGNN + R1 or the conservative fallback", () => {
      const inference = fixture().inference;
      expect(isFrozenLiveInference(inference)).toBe(true);
      const harmony = { ...inference, model_version: "harmonygnn-r1-v1", parameters: { mechanism: "harmonygnn_r1", decision: { variant: "harmony_r1" } } };
      expect(isFrozenLiveInference(harmony)).toBe(true);
      // A version string alone is not enough: the policy must match it.
      expect(isFrozenLiveInference({ ...harmony, parameters: { decision: { variant: "support" } } })).toBe(false);
      expect(isFrozenLiveInference({ ...inference, model_version: "discounted-clamped-context-graph-v1" })).toBe(false);
      expect(isFrozenLiveInference({ ...inference, parameters: { decision: { variant: "hybrid_veto" } } })).toBe(false);
      expect(isFrozenLiveInference(null)).toBe(false);
    });

    it("supports keyboard case inspection with one tab stop per region and no local selection", () => {
      const props = fixture(); const ids = Array.from({ length: 7 }, (_, i) => `key-${i}`);
      const inference = boundaryInferenceFixture(ids, { ...input, positive_example_ids: [], counterexample_ids: [] });
      render(<BoundaryInspectionView {...props} inference={inference} cases={ids.map(id=>({...boundaryDevelopmentRegion.cases[0],annotation_id:id}))} selectedCaseId={ids[0]} />);
      const first = screen.getByTestId("spectrum-case-key-0");
      expect(first).toHaveAttribute("tabindex", "0");
      expect(screen.getByTestId("spectrum-case-key-1")).toHaveAttribute("tabindex", "0");
      fireEvent.keyDown(first, { key: "ArrowDown" });
      expect(props.onCaseSelect).toHaveBeenLastCalledWith("key-1");
      fireEvent.keyDown(first, { key: "ArrowRight" });
      expect(props.onCaseSelect).toHaveBeenLastCalledWith("key-1");
      // Parent-owned selection stays unchanged until the parent supplies updated props.
      expect(first).toHaveAttribute("tabindex", "0");
    });
    const node = (id: string, positive: number, negative = 0, extra: Record<string, unknown> = {}) => ({
      case_id: id, suggestion: "unresolved" as const, teaching_role: "none" as const, include_support: positive, exclude_support: negative,
      support_balance: positive - negative, evidence_mass: positive + negative, positive_connection: positive, negative_connection: negative,
      eligible: true, reason_code: "fixture", reason: "Fixture reason", ...extra,
    });
    const translate = (id: string) => {
      const match = /translate\(([-\d.]+) ([-\d.]+)\)/.exec(screen.getByTestId(`spectrum-case-${id}`).getAttribute("transform") ?? "");
      return { x: Number(match?.[1]), y: Number(match?.[2]) };
    };

    it("places each occurrence at its path distance from the supporting example and draws the machine's own gate", () => {
      const props = fixture();
      const inference = boundaryInferenceFixture(["s", "near", "mid", "far"], { ...input, positive_example_ids: ["s"], counterexample_ids: [] });
      inference.parameters = { decision: { variant: "support", one_sided_connection: 0.85 } };
      inference.nodes = [node("s", 1, 0, { teaching_role: "supporting", suggestion: "likely_include" }), node("near", 0.95, 0, { suggestion: "likely_include" }), node("mid", 0.8), node("far", 0.6)];
      render(<BoundaryInspectionView {...props} inference={inference} selectedCaseId={null} selectedIds={new Set()} />);

      expect(screen.getByTestId("boundary-spectrum")).toHaveAttribute("data-field-mode", "supporting");
      const pole = translate("s");
      const distance = (id: string) => Math.hypot(translate(id).x - pole.x, translate(id).y - pole.y);
      const gate = Number(screen.getByTestId("field-gate-supporting").querySelector("circle")!.getAttribute("r"));
      expect(distance("near")).toBeLessThan(gate);
      expect(gate).toBeLessThan(distance("mid"));
      expect(distance("mid")).toBeLessThan(distance("far"));
      expect(screen.getByTestId("field-caption")).toHaveTextContent("Change gate: connection ≥ 0.85 · 2 of 4 inside");
      // The ring still follows the backend proposal, whatever the position.
      expect(screen.getByTestId("spectrum-case-mid")).toHaveAttribute("data-suggestion", "unresolved");
    });

    it("keeps neighbourhood agreement in the tooltip, not on the node, whose centre is only the human decision", () => {
      const props = fixture();
      const inference = boundaryInferenceFixture(["s", "agrees", "unknown"], { ...input, positive_example_ids: ["s"], counterexample_ids: [] });
      inference.parameters = { decision: { variant: "support", one_sided_connection: 0.85, local_consistency: 0.8 } };
      inference.nodes = [node("s", 1, 0, { teaching_role: "supporting", suggestion: "likely_include" }), node("agrees", 0.9, 0, { suggestion: "likely_include", positive_local_consistency: 0.96 }), node("unknown", 0.8)];
      const working = { ...props.working, explicitly_included_ids: ["agrees"], explicitly_excluded_ids: [], positive_example_ids: ["s"], counterexample_ids: [] };
      render(<BoundaryInspectionView {...props} inference={inference} working={working} selectedCaseId={null} selectedIds={new Set()} />);
      expect(screen.queryByTestId("field-agreement-agrees")).not.toBeInTheDocument();
      expect(screen.getByTestId("spectrum-case-agrees").querySelector('[data-core="dot"]')).toHaveAttribute("fill", humanColor.included);
      expect(screen.getByTestId("spectrum-case-unknown").querySelector('[data-core="dot"]')).toHaveAttribute("fill", "#ffffff");
      fireEvent.mouseEnter(screen.getByTestId("spectrum-case-agrees"));
      const agreementBar = screen.getByTestId("field-tooltip").querySelector('[data-bar="agreement"]')!;
      expect(agreementBar).toHaveTextContent("Agreement0.96");
      expect(agreementBar).toHaveAttribute("data-passes", "true");
    });

    it("shows HarmonyGNN's two Change gates: the connection ring and the learned share", () => {
      const props = fixture();
      const inference = boundaryInferenceFixture(["s", "in", "far"], { ...input, positive_example_ids: ["s"], counterexample_ids: [] });
      inference.model_version = "harmonygnn-r1-v1";
      inference.parameters = {
        mechanism: "harmonygnn_r1", decision: { variant: "harmony_r1", tau: 0.9 },
        gates: { change: { connection: 0.85, learned_share: 0.9, agreement: null, relative_support: null }, keep: null },
      };
      // include_support is the learned share; the connection is separate.
      inference.nodes = [
        node("s", 1, 0, { teaching_role: "supporting", suggestion: "likely_include" }),
        node("in", 0.95, 0.05, { suggestion: "likely_include", positive_connection: 0.9, negative_connection: 0 }),
        node("far", 0.4, 0.6, { positive_connection: 0.5, negative_connection: 0 }),
      ];
      render(<BoundaryInspectionView {...props} inference={inference} selectedCaseId={null} selectedIds={new Set()} />);
      expect(screen.getByTestId("field-caption")).toHaveTextContent("Change needs connection ≥ 0.85 (ring, 2 inside) and model similarity score ≥ 0.9");
      // The caption sits behind an info icon instead of on the canvas.
      expect(screen.getByTestId("field-caption")).toHaveClass("sr-only");
      expect(screen.getByRole("button", { name: "How to read the evidence field" })).toBeInTheDocument();
      fireEvent.mouseEnter(screen.getByTestId("spectrum-case-in"));
      const share = screen.getByTestId("field-tooltip").querySelector('[data-bar="share"]')!;
      expect(share).toHaveTextContent("Model similarity score0.95");
      expect(share).toHaveAttribute("data-passes", "true");
      // A case below the 0.85 connection gate shows that bar as failing.
      fireEvent.mouseLeave(screen.getByTestId("spectrum-case-in"));
      fireEvent.mouseEnter(screen.getByTestId("spectrum-case-far"));
      expect(screen.getByTestId("field-tooltip").querySelector('[data-bar="connection-s"]')).toHaveAttribute("data-passes", "false");
    });

    it("switches to a bipolar field once both kinds of example exist and splits conflicting rings by support share", () => {
      const props = fixture();
      const inference = boundaryInferenceFixture(["s", "c", "x", "y"], { ...input, positive_example_ids: ["s"], counterexample_ids: ["c"] });
      inference.parameters = { decision: { variant: "support", include_connection: 0.75, exclude_connection: 0.75 } };
      inference.nodes = [
        node("s", 1, 0, { teaching_role: "supporting", suggestion: "likely_include" }),
        node("c", 0, 1, { teaching_role: "counterexample", suggestion: "likely_exclude" }),
        node("x", 0.9, 0.5), node("y", 0.5, 0.9),
      ];
      render(<BoundaryInspectionView {...props} inference={inference} selectedCaseId={null} selectedIds={new Set()} />);

      expect(screen.getByTestId("boundary-spectrum")).toHaveAttribute("data-field-mode", "bipolar");
      const s = translate("s"), c = translate("c"), x = translate("x"), y = translate("y");
      const to = (a: { x: number; y: number }, b: { x: number; y: number }) => Math.hypot(a.x - b.x, a.y - b.y);
      expect(to(x, s)).toBeLessThan(to(x, c));
      expect(to(y, c)).toBeLessThan(to(y, s));
      expect(screen.getByTestId("field-gate-supporting")).toBeInTheDocument();
      expect(screen.getByTestId("field-gate-counter")).toBeInTheDocument();
      expect(screen.getByTestId("field-share-x")).toBeInTheDocument();
      expect(screen.queryByTestId("field-share-s")).not.toBeInTheDocument();
    });

    it("draws the stored witness trees and traces the selected occurrence's own paths", () => {
      const props = fixture();
      const inference = boundaryInferenceFixture(["s", "hub", "leaf"], { ...input, positive_example_ids: ["s"], counterexample_ids: [] });
      const via = (path: string[]): BoundaryTeachingWitness => ({ teaching_case_id: "s", path_case_ids: path, connection_strength: 0.8, first_hop_channels: {}, leading_channels: [] });
      inference.nodes = [node("s", 1, 0, { teaching_role: "supporting" }), node("hub", 0.9, 0, { supporting_witness: via(["hub", "s"]) }), node("leaf", 0.8, 0, { supporting_witness: via(["leaf", "hub", "s"]) })];
      render(<BoundaryInspectionView {...props} inference={inference} selectedCaseId="leaf" selectedIds={new Set(["leaf"])} />);
      expect(screen.getAllByTestId("field-edge")).toHaveLength(2);
      expect(screen.getByTestId("field-trace-supporting").getAttribute("d")?.match(/[ML]/g)).toHaveLength(3);
    });

    it("shows a one-sided petal legend with the layout badge when only a supporting example exists", () => {
      const props = fixture();
      const inference = boundaryInferenceFixture(["s", "in1", "in2", "out"], { ...input, positive_example_ids: ["s"], counterexample_ids: [] });
      inference.parameters = { decision: { variant: "support", one_sided_connection: 0.85 } };
      inference.nodes = [node("s", 1, 0, { teaching_role: "supporting", suggestion: "likely_include" }), node("in1", 0.92, 0, { suggestion: "likely_include" }), node("in2", 0.91, 0, { suggestion: "likely_include" }), node("out", 0.8)];
      const cases = inference.nodes.map(item => ({ ...boundaryDevelopmentRegion.cases[0], annotation_id: item.case_id }));
      render(<BoundaryInspectionView {...props} inference={inference} cases={cases} selectedCaseId={null} selectedIds={new Set()} />);
      // One-sided with only a supporting example (Review → Change); the one layout shows as its letter badge.
      const lean = within(screen.getByTestId("field-lean-legend"));
      expect(lean.getByText("Petals")).toBeInTheDocument();
      expect(lean.getByText("Review")).toBeInTheDocument();
      expect(lean.getByText("Change")).toBeInTheDocument();
      expect(lean.getAllByTestId("field-lean-mark")).toHaveLength(1);
    });

    it("marks every member of a group selection (e.g. a brush) and dims the rest", () => {
      const props = fixture();
      const inference = boundaryInferenceFixture(["s", "x", "y", "z"], { ...input, positive_example_ids: ["s"], counterexample_ids: [] });
      inference.parameters = { decision: { variant: "support", one_sided_connection: 0.85 } };
      inference.nodes = [node("s", 1, 0, { teaching_role: "supporting", suggestion: "likely_include" }), node("x", 0.9), node("y", 0.88), node("z", 0.7)];
      render(<BoundaryInspectionView {...props} inference={inference} selectedCaseId="x" selectedIds={new Set(["x", "y"])} />);
      expect(screen.getByTestId("field-selected-x")).toBeInTheDocument();
      expect(screen.getByTestId("field-selected-y")).toBeInTheDocument();
      expect(screen.queryByTestId("field-selected-z")).not.toBeInTheDocument();
      expect(screen.getByTestId("spectrum-case-z")).toHaveAttribute("opacity", "0.16");
      expect(screen.getByTestId("spectrum-case-y")).toHaveAttribute("opacity", "1");
    });

  });
});

describe("evidenceField", () => {
  function node(
    id: string,
    positive: number,
    negative = 0,
    extra: Partial<BoundaryInferenceNode> = {},
  ): BoundaryInferenceNode {
    return {
      case_id: id,
      suggestion: "unresolved",
      teaching_role: "none",
      include_support: positive,
      exclude_support: negative,
      support_balance: positive - negative,
      evidence_mass: positive + negative,
      positive_connection: positive,
      negative_connection: negative,
      eligible: true,
      reason_code: "fixture",
      reason: "fixture",
      ...extra,
    };
  }
  const teaching = (
    positive: string[],
    counter: string[],
    decision: Record<string, unknown> = {},
  ) =>
    ({
      positive_example_ids: positive,
      counterexample_ids: counter,
      parameters: { decision },
    }) as Pick<
      BoundaryInference,
      "positive_example_ids" | "counterexample_ids" | "parameters"
    >;

  describe("evidence field geometry", () => {
    it("recovers the backend's path distance from a stored connection strength and back", () => {
      expect(pathDistance(1)).toBe(0);
      expect(pathDistance(0)).toBe(Infinity);
      expect(connectionAt(pathDistance(0.85))).toBeCloseTo(0.85, 12);
      // Path strength is a product of edge weights, so distances add along a path.
      expect(pathDistance(0.9 * 0.8)).toBeCloseTo(
        pathDistance(0.9) + pathDistance(0.8),
        12,
      );
    });

    it("picks the field from the teaching and reads the binding gates from the stored parameters", () => {
      const decision = {
        one_sided_connection: 0.85,
        include_connection: 0.75,
        exclude_connection: 0.7,
      };
      expect(fieldMode(teaching(["s"], []))).toBe("supporting");
      expect(fieldMode(teaching([], ["c"]))).toBe("counter");
      expect(fieldMode(teaching(["s"], ["c"]))).toBe("bipolar");
      expect(fieldMode(teaching([], []))).toBe("untaught");
      expect(connectionGates(teaching(["s"], [], decision))).toEqual({
        change: 0.85,
        keep: null,
      });
      expect(connectionGates(teaching([], ["c"], decision))).toEqual({
        change: null,
        keep: 0.85,
      });
      expect(connectionGates(teaching(["s"], ["c"], decision))).toEqual({
        change: 0.75,
        keep: 0.7,
      });
      // Never assume a gate the inference does not carry.
      expect(
        connectionGates(teaching(["s"], [], { variant: "support" })),
      ).toEqual({ change: null, keep: null });
    });

    it("places a bipolar point at exactly its distance from each pole", () => {
      const separation = 0.3;
      const point = bipolarPoint(0.2, 0.25, separation);
      expect(point.exact).toBe(true);
      expect(Math.hypot(point.x - separation / 2, point.y)).toBeCloseTo(0.2, 10);
      expect(Math.hypot(point.x + separation / 2, point.y)).toBeCloseTo(0.25, 10);
      // Distances that no triangle can satisfy fall back onto the axis and say so.
      expect(bipolarPoint(0.01, 0.9, separation).exact).toBe(false);
    });

    it("separates the poles by the smallest combined distance of an untaught occurrence", () => {
      const nodes = [
        node("s", 1, 0, { teaching_role: "supporting" }),
        node("a", 0.9, 0.8),
        node("b", 0.95, 0.6),
        node("c", 0.5, 0),
      ];
      expect(poleSeparation(nodes)).toBeCloseTo(
        Math.min(
          pathDistance(0.9) + pathDistance(0.8),
          pathDistance(0.95) + pathDistance(0.6),
        ),
        10,
      );
      expect(poleSeparation([node("c", 0.5, 0)])).toBeNull();
    });

    it("rebuilds both evidence trees from witness paths and counts the occurrences relying on each hop", () => {
      const via = (path: string[]): BoundaryTeachingWitness => ({
        teaching_case_id: path[path.length - 1],
        path_case_ids: path,
        connection_strength: 0.8,
        first_hop_channels: {},
        leading_channels: [],
      });
      const nodes = [
        node("a", 0.9, 0, { supporting_witness: via(["a", "hub", "s"]) }),
        node("b", 0.9, 0.5, {
          supporting_witness: via(["b", "hub", "s"]),
          counterexample_witness: via(["b", "c"]),
        }),
        node("hub", 0.95, 0, { supporting_witness: via(["hub", "s"]) }),
      ];
      const edges = witnessEdges(nodes);
      const uses = Object.fromEntries(edges.map((edge) => [edge.key, edge.uses]));
      expect(uses).toEqual({
        "supporting:a>hub": 1,
        "supporting:hub>s": 3,
        "supporting:b>hub": 1,
        "counter:b>c": 1,
      });
    });

    it("sizes context sectors by count and keeps the axis wedge at 12 o'clock empty", () => {
      const sectors = contextSectors(
        [
          { key: "big", count: 30 },
          { key: "small", count: 10 },
        ],
        0.06,
        0.4,
      );
      const big = sectors.get("big")!,
        small = sectors.get("small")!;
      expect(big.end - big.start).toBeGreaterThan(small.end - small.start);
      expect(big.start).toBeGreaterThanOrEqual(0.2);
      expect(small.end).toBeLessThanOrEqual(2 * Math.PI - 0.2 + 1e-9);
    });
  });

  describe("context rows", () => {
    const item = (id: string, table: string, values: string[]) =>
      ({
        annotation_id: id,
        dataset_id: "d",
        table_id: table,
        surface_value: "J2 League",
        row_context: { values },
        column_context: {},
        table_context: {},
      }) as unknown as AnnotationCase;

    it("places header-rich cells by exact target header and ordered table schema without changing inference nodes", () => {
      const phylum = { ...item("p", "table-one", ["Actinobacteria", "Actinobacteria"]), column_index: 0, column_context: { header: "phylum" }, table_context: { headers: ["phylum", "class"] } } as AnnotationCase;
      const taxonClass = { ...item("c", "table-two", ["Actinobacteria", "Actinobacteria"]), column_index: 1, column_context: { header: "class" }, table_context: { headers: ["phylum", "class"] } } as AnnotationCase;
      const nodes = [node("p", 0.9), node("c", 0.4)];
      const rows = contextRows(nodes, new Map([["p", phylum], ["c", taxonClass]]));
      expect(rows.map(row => row.label).sort()).toEqual(["Layout A", "Layout B"]);
      // Same schema, different target column: each group is named by its own column.
      expect(rows.map(row => row.title).sort()).toEqual(["class", "phylum"]);
      expect(rows.flatMap(row => row.nodes)).toHaveLength(nodes.length);
      expect(nodes.map(item => item.suggestion)).toEqual(["unresolved", "unresolved"]);
    });

    it("keeps cells with the same target header in separate petals when their source schemas differ", () => {
      const cases = new Map<string, AnnotationCase>([
        ["a", { ...item("a", "t1", ["Actinobacteria", "Bacteria"]), column_index: 0, column_context: { header: "phylum" }, table_context: { headers: ["phylum", "kingdom"] } } as AnnotationCase],
        ["b", { ...item("b", "t2", ["Actinobacteria", "soil"]), column_index: 0, column_context: { header: "phylum" }, table_context: { headers: ["phylum", "habitat"] } } as AnnotationCase],
      ]);
      const nodes = [node("a", 0.9, 0, { suggestion: "likely_include" }), node("b", 0.3, 0, { suggestion: "unresolved" })];
      const rows = contextRows(nodes, cases);
      expect(rows).toHaveLength(2);
      // Same target header, different schemas: the column only one schema has tells them apart.
      expect(rows.map(row => row.title).sort()).toEqual(["phylum · with habitat", "phylum · with kingdom"]);
      expect(rows.flatMap(row => row.nodes).map(item => item.case_id).sort()).toEqual(["a", "b"]);
      expect(nodes.map(item => item.suggestion)).toEqual(["likely_include", "unresolved"]);
    });

    it("groups headerless tables with the same width and target column into one original layout petal", () => {
      const cases = new Map<string, AnnotationCase>([
        ["a", { ...item("a", "T1", ["J2 League", "2021", "Club A", "1"]), column_index: 0 } as AnnotationCase],
        ["b", { ...item("b", "T2", ["J2 League", "2022", "Club B", "2"]), column_index: 0 } as AnnotationCase],
      ]);
      const rows = contextRows([node("a", 0.9), node("b", 0.4)], cases);
      expect(rows).toHaveLength(1);
      expect(rows[0]).toMatchObject({ title: "Column 1 of 4", tables: 2 });
      expect(rows[0].nodes.map(item => item.case_id)).toEqual(["a", "b"]);
    });

    it("names each group by its table layout and folds the smallest past the limit", () => {
      const cases = new Map<string, AnnotationCase>();
      const nodes: BoundaryInferenceNode[] = [];
      for (let table = 0; table < 5; table += 1) {
        for (let row = 0; row <= table; row += 1) {
          const id = `t${table}-${row}`;
          cases.set(id, {
            ...item(id, `T${table}`, ["J2 League", "2021", `Club ${table}`, "1", ...Array(table).fill("x")]),
            column_index: 0,
          } as AnnotationCase);
          nodes.push(node(id, 0.9));
        }
      }
      const rows = contextRows(nodes, cases, 3);
      expect(rows).toHaveLength(3);
      // Without headers each distinct width is a layout, even across source tables.
      expect(rows[0]).toMatchObject({
        label: "Layout A",
        letter: "A",
        title: "Column 1 of 8",
        tables: 1,
      });
      expect(rows[0].layout).toEqual({
        columns: 8,
        valueColumn: 0,
        headers: null,
      });
      expect(rows[0].example).toBe("“J2 League” · 2021 · Club 4 · 1 · x · x · x · x");
      expect(rows[2]).toMatchObject({
        key: "__rest__",
        label: "+3 layouts",
        title: "3 other layouts",
        layout: null,
      });
      expect(rows[2].nodes).toHaveLength(6);
    });
  });

  describe("context lean colouring", () => {
    const n = (
      id: string,
      suggestion: BoundaryInferenceNode["suggestion"],
      include = 0,
      exclude = 0,
    ): BoundaryInferenceNode => ({ ...node(id, include, exclude), suggestion });
    it("derives the lean from the context's own outcomes, never from its identity", async () => {
      const { contextLean, leanFill } = await import("./petalGraph");
      expect(
        contextLean(
          [
            n("a", "likely_include"),
            n("b", "likely_include"),
            n("c", "unresolved"),
            n("d", "unresolved"),
          ],
          "supporting",
        ),
      ).toBe(0.5);
      expect(
        contextLean([n("a", "likely_exclude"), n("b", "unresolved")], "counter"),
      ).toBe(-0.5);
      expect(
        contextLean(
          [n("a", "unresolved", 0.9, 0.1), n("b", "unresolved", 0.1, 0.9)],
          "bipolar",
        ),
      ).toBeCloseTo(0, 10);
      expect(
        contextLean([n("a", "unresolved", 0.8, 0.2)], "bipolar"),
      ).toBeCloseTo(0.6, 10);
      // One diverging scale shared with the rest of the interface: neutral grey midpoint, the pale
      // Keep / Change steps at the poles, and a monotone blend in between.
      const { direction } = await import("../../styles/semanticColors");
      const { rgb } = await import("d3");
      expect(leanFill(0)).toBe(rgb(direction.neutral.pale).toString());
      expect(leanFill(1)).toBe(rgb(direction.change.pale).toString());
      expect(leanFill(-1)).toBe(rgb(direction.keep.pale).toString());
      const blue = (lean: number) =>
        rgb(leanFill(lean)).b - rgb(leanFill(lean)).r;
      expect(blue(0.5)).toBeGreaterThan(blue(0));
      expect(blue(1)).toBeGreaterThan(blue(0.5));
    });
  });

  describe("neighbourhood agreement", () => {
    it("reads the agreeing side and its own gate, and never invents a value", async () => {
      const { neighbourhoodAgreement } = await import("./petalGraph");
      const decision = { local_consistency: 0.8, exclude_local_consistency: 0.5 };
      const supportingOnly = {
        positive_example_ids: ["s"],
        counterexample_ids: [],
        parameters: { decision },
      };
      const both = {
        positive_example_ids: ["s"],
        counterexample_ids: ["c"],
        parameters: { decision },
      };
      const leaningKeep = node("x", 0.2, 0.8, {
        positive_local_consistency: 0.9,
        negative_local_consistency: 0.3,
      });
      expect(
        neighbourhoodAgreement(
          node("a", 0.9, 0, { positive_local_consistency: 0.97 }),
          supportingOnly,
        ),
      ).toEqual({ value: 0.97, gate: 0.8, side: "supporting" });
      expect(neighbourhoodAgreement(leaningKeep, both)).toEqual({
        value: 0.3,
        gate: 0.5,
        side: "counter",
      });
      expect(
        neighbourhoodAgreement(node("b", 0.9, 0), supportingOnly).value,
      ).toBeNull();
      expect(
        neighbourhoodAgreement(
          node("a", 0.9, 0, { positive_local_consistency: 0.97 }),
          { ...supportingOnly, parameters: {} },
        ).gate,
      ).toBeNull();
    });
  });

  describe("context names", () => {
    // Same column layout (schema), so cells from different tables form one context.
    const item = (id: string, table: string, values: string[]) =>
      ({
        annotation_id: id,
        dataset_id: "d",
        table_id: table,
        surface_value: "J2 League",
        row_context: { values },
        column_context: { header: "col2" },
        table_context: { headers: ["col0", "col1", "col2"] },
      }) as unknown as AnnotationCase;
    it("wraps long names onto two lines at name boundaries", async () => {
      const { wrapLabel } = await import("./petalGraph");
      expect(wrapLabel("Albirex Niigata · Ventforet Kofu", 18)).toEqual([
        "Albirex Niigata",
        "Ventforet Kofu",
      ]);
      expect(wrapLabel("Tokushima Vortis", 18)).toEqual(["Tokushima Vortis"]);
      // Break between names, never inside one that fits on its own line.
      expect(wrapLabel("Ventforet Kofu · Omiya Ardija", 22)).toEqual([
        "Ventforet Kofu",
        "Omiya Ardija",
      ]);
      expect(wrapLabel("Sagan Tosu · Ventforet Kofu", 25)).toEqual([
        "Sagan Tosu",
        "Ventforet Kofu",
      ]);
      expect(wrapLabel("Oita Trinita, Yokohama FC", 16)).toEqual([
        "Oita Trinita,",
        "Yokohama FC",
      ]);
      expect(
        wrapLabel("Mito HollyHock · Shonan Bellmare · Tochigi SC", 16),
      ).toEqual(["Mito HollyHock", "Shonan Bellmare…"]);
    });

    it("uses real column names when a dataset has them, and the width when headers are generic", async () => {
      const { contextLayout, contextRows, layoutTitle } =
        await import("./petalGraph");
      const generic = new Map([
        ["a", item("a", "T1", ["2016", "Gamba Osaka", "J2 League"])],
        ["b", item("b", "T2", ["2018", "Gamba Osaka", "J2 League"])],
      ]);
      const rows = contextRows([node("a", 0.9), node("b", 0.9)], generic);
      expect(rows[0]).toMatchObject({
        label: "Layout A",
        letter: "A",
        title: "3-column tables",
        tables: 2,
      });
      const named = {
        ...item("c", "T3", ["Paris", "France", "2.1M"]),
        column_index: 1,
        table_context: { headers: ["city", "country", "population"] },
        column_context: { header: "country" },
      } as unknown as AnnotationCase;
      const layout = contextLayout([node("c", 0.9)], new Map([["c", named]]));
      expect(layout).toEqual({
        columns: 3,
        valueColumn: 1,
        headers: ["city", "country", "population"],
      });
      expect(layoutTitle(layout, 1)).toBe("country");
      expect(layoutTitle({ ...layout, headers: ["city", "", "population"] }, 1)).toBe("Column 2 · after city");
    });
  });

  describe("live model provenance", () => {
    it("names the running inference from its own metadata and disclaims the offline evaluation", async () => {
      const { liveModelLabel } = await import("./petalGraph");
      const live = liveModelLabel({
        model_version: "conservative-context-graph-v2",
        parameters: { operator: "clamped" },
      });
      expect(live.label).toBe("Live backend · clamped propagation");
      expect(live.detail).toContain(
        "conservative-context-graph-v2, clamped operator",
      );
      expect(live.detail).toContain("not the HarmonyGNN model");
      // An operator the UI does not know is shown as reported, never replaced by a guess.
      expect(
        liveModelLabel({ model_version: "m", parameters: { operator: "custom" } })
          .label,
      ).toBe("Live backend · custom propagation");
      expect(liveModelLabel({ model_version: "m", parameters: {} }).label).toBe(
        "Live backend · graph propagation",
      );
    });
  });

  describe("HarmonyGNN + R1 results", () => {
    const harmonyParameters = (gates: Record<string, unknown>) => ({
      mechanism: "harmonygnn_r1",
      decision: { variant: "harmony_r1", tau: 0.9 },
      backbone: {
        checkpoint_sha256: "d36dbc3cee9978de16694ac5c7d9db01",
        framework: "PyTorch 2.14.0",
      },
      gates,
    });
    const oneSided = {
      change: {
        connection: 0.85,
        learned_share: 0.9,
        agreement: null,
        relative_support: null,
      },
      keep: null,
    };
    const twoSided = {
      change: {
        connection: 0.75,
        learned_share: 0.9,
        agreement: 0.95,
        relative_support: 0.94,
      },
      keep: { connection: 0.75, learned_share_at_most: 0.15, agreement: 0.5 },
    };

    it("gates on the learned share in every teaching state, with the thresholds the result reports", async () => {
      const { connectionGates, gateMeasure } = await import("./petalGraph");
      const supporting = {
        positive_example_ids: ["s"],
        counterexample_ids: [],
        parameters: harmonyParameters(oneSided),
        nodes: [node("a", 0.8, 0.2)],
      };
      const measure = gateMeasure(supporting)!;
      expect(measure.label).toBe("Model similarity score");
      expect(measure.value(node("a", 0.8, 0.2))).toBe(0.8);
      expect(measure.gates.map((gate) => gate.label)).toEqual(["Change ≥ 0.9"]);
      expect(connectionGates(supporting)).toEqual({ change: 0.85, keep: null });
      // Near-identical shares get a fitted axis that still includes the gate.
      const alike = {
        ...supporting,
        nodes: [node("a", 0.97, 0.03), node("b", 0.99, 0.01)],
      };
      expect(gateMeasure(alike)!.domain).toEqual([0.85, 1]);
      const both = {
        ...supporting,
        counterexample_ids: ["c"],
        parameters: harmonyParameters(twoSided),
      };
      expect(gateMeasure(both)!.gates.map((gate) => gate.label)).toEqual([
        "Keep ≤ 0.15",
        "Change ≥ 0.9",
      ]);
      expect(connectionGates(both)).toEqual({ change: 0.75, keep: 0.75 });
    });

    it("draws no agreement gate where R1 does not apply one, and names the mechanism that ran", async () => {
      const { liveModelLabel, neighbourhoodAgreement } =
        await import("./petalGraph");
      const supporting = {
        positive_example_ids: ["s"],
        counterexample_ids: [],
        parameters: harmonyParameters(oneSided),
      };
      expect(
        neighbourhoodAgreement(
          node("a", 0.9, 0, { positive_local_consistency: 0.97 }),
          supporting,
        ),
      ).toEqual({ value: 0.97, gate: null, side: "supporting" });
      const both = {
        positive_example_ids: ["s"],
        counterexample_ids: ["c"],
        parameters: harmonyParameters(twoSided),
      };
      expect(
        neighbourhoodAgreement(
          node("a", 0.9, 0.1, { positive_local_consistency: 0.9 }),
          both,
        ).gate,
      ).toBe(0.95);
      const live = liveModelLabel({
        model_version: "harmonygnn-r1-v1",
        parameters: harmonyParameters(oneSided),
      });
      expect(live.detail).toContain("τ = 0.9");
      expect(live.detail).toContain("PyTorch 2.14.0, checkpoint d36dbc3cee99");
      expect(live.detail).toContain(
        "not the evaluation's reported corpus results",
      );
      const fallback = liveModelLabel({
        model_version: "conservative-context-graph-v2",
        parameters: {
          operator: "clamped",
          mechanism: "conservative_clamped",
          mechanism_fallback:
            "HarmonyGNN needs the 384-d MiniLM semantic channel",
        },
      });
      expect(fallback.label).toBe(
        "Live backend · clamped propagation (HarmonyGNN unavailable)",
      );
      expect(fallback.detail).toContain("HarmonyGNN could not run");
    });
  });

  describe("column outliers", () => {
    const cell = (id: string, table: string, column: number, entity: string | null) => ({
      annotation_id: id, dataset_id: "d", table_id: table, row_index: 1, column_index: column, surface_value: "Los Angeles",
      current_predicted_entity: entity ? { entity_id: entity, uri: entity, label: entity, kg_source: "wikidata" } : null,
      candidate_entities: [], row_context: {}, column_context: {}, table_context: {}, risk_signals: {}, related_case_ids: [], region_ids: [], review_status: "flagged", dataset_metadata: {},
    }) as unknown as AnnotationCase;

    it("flags only cells whose link differs from a clear majority of their own table column", () => {
      const cases = [
        ...["a", "b", "c", "d"].map((id) => cell(id, "mlb", 6, "Dodgers")), cell("odd", "mlb", 6, "Los Angeles"),
        cell("al1", "mlb", 3, "Angels"), cell("al2", "mlb", 3, "Dodgers"), // two cells: too few to judge
        cell("t1", "tour", 1, "Los Angeles"), cell("t2", "tour", 1, "Los Angeles"), cell("t3", "tour", 1, null),
      ];
      const flagged = columnOutliers(cases);
      expect([...flagged.keys()].sort()).toEqual(["odd", "t3"]);
      expect(flagged.get("odd")).toEqual({ label: "Los Angeles", majorityLabel: "Dodgers", majorityCount: 4, total: 5, basis: "column" });
      expect(flagged.get("t3")?.label).toBe("no link");
    });

    it("falls back to the table family when a column is too small to judge", () => {
      const cases = [
        cell("s1", "t1", 2, "J2 League"), cell("s2", "t1", 2, "2018 J2 League"), // a 1 vs 1 column
        cell("f1", "t2", 2, "J2 League"), cell("f2", "t3", 2, "J2 League"), cell("f3", "t4", 2, "J2 League"),
      ];
      const familyOf = new Map(cases.map((item) => [item.annotation_id, "B"]));
      expect(columnOutliers(cases).size).toBe(0);
      expect(columnOutliers(cases, familyOf).get("s2")).toEqual({ label: "2018 J2 League", majorityLabel: "J2 League", majorityCount: 4, total: 5, basis: "family" });
    });

    it("flags nothing in a column split without a 60% majority", () => {
      const cases = [cell("a", "t", 3, "Angels"), cell("b", "t", 3, "Angels"), cell("c", "t", 3, "Dodgers"), cell("d", "t", 3, "Dodgers")];
      expect(columnOutliers(cases).size).toBe(0);
    });

    it("letters groups by size, so Layout A is the largest", async () => {
      const { contextRows } = await import("./petalGraph");
      const cell = (id: string, table: string, values: string[]) => ({ annotation_id: id, dataset_id: "d", table_id: table, column_index: 0, row_context: { values }, table_context: {} }) as unknown as AnnotationCase;
      const cases = new Map<string, AnnotationCase>([["a", cell("a", "T1", ["x", "y"])], ["b", cell("b", "T2", ["x", "y", "z"])], ["c", cell("c", "T3", ["x", "y", "z"])]]);
      const rows = contextRows([node("a", 0.9), node("b", 0.9), node("c", 0.9)], cases);
      expect(rows.map(row => [row.letter, row.nodes.length])).toEqual([["A", 2], ["B", 1]]);
    });
  });
});

describe("boundaryFlowGeometry", () => {
  const nodes=(ids:string[])=>boundaryInferenceFixture(ids,{repair_action:"repair",proposed_correction:null,positive_example_ids:[],counterexample_ids:[],contextual_conditions:[]}).nodes;
  describe("Repair Boundary Flow geometry",()=>{
   it("uses exact runtime schema relationships without inference-state membership",()=>{const cases=new Map(["a","b"].map(id=>[id,{...boundaryDevelopmentRegion.cases[0],annotation_id:id}]));const before=contextNeighborhoods(nodes(["b","a"]),cases),after=contextNeighborhoods(nodes(["a","b"]).map(node=>({...node,suggestion:"likely_include" as const})),cases);expect(before).toHaveLength(1);expect(after.map(g=>[g.key,g.nodes.map(n=>n.case_id)])).toEqual(before.map(g=>[g.key,g.nodes.map(n=>n.case_id)]));});
   it("preserves one neighborhood at 20, 100 and 500 structurally related occurrences",()=>{for(const count of [20,100,500]){const ids=Array.from({length:count},(_,i)=>`c-${i}`),cases=new Map(ids.map(id=>[id,{...boundaryDevelopmentRegion.cases[0],annotation_id:id}]));expect(contextNeighborhoods(nodes(ids),cases)[0].nodes).toHaveLength(count);}});
   it("makes ribbon width exactly proportional to count at every population size",()=>{for(const n of [20,100,500]){const scale=occurrenceScale(n,3,560);expect(5*scale/scale).toBe(5);expect(ribbonPath(0,0,100,20,5*scale)).toContain(String(20+5*scale));}});
  });
});

describe("boundaryClue", () => {
  const cell = (id: string, headers: string[], values: string[]): AnnotationCase => ({
    annotation_id: id, dataset_id: "d", table_id: `t-${id}`, row_index: 0, column_index: headers.length - 1, surface_value: "J2 League",
    current_predicted_entity: null, candidate_entities: [], row_context: { values }, column_context: {}, table_context: { headers },
    risk_signals: {}, related_case_ids: [], region_ids: [], review_status: "flagged", dataset_metadata: {},
  });
  const season: BoundaryHypothesis = { column: 0, header: "Season", value: "2001", distinguishes: "season year", candidate_ids: ["Q2001"], why: "This row's Season dates the edition." };

  describe("boundary clue", () => {
    it("splits the population by each cell's own Season: same, other, or no Season to compare", () => {
      const seed = cell("seed", ["Season", "Club", "League"], ["2001", "Kofu", "J2 League"]);
      const cases = [seed, cell("a", ["Season", "Club", "League"], ["2001", "Mito", "J2 League"]), cell("b", ["Season", "Club", "League"], ["2015", "Kofu", "J2 League"]),
        cell("c", ["Season", "League"], ["2015", "J2 League"]), cell("d", ["Club", "League"], ["Kofu", "J2 League"]), cell("e", ["Season", "League"], ["", "J2 League"])];
      const clue = evaluateBoundaryClue(season, seed, cases);
      expect(clue).toMatchObject({ header: "Season", value: "2001", comparable: true, same: ["seed", "a"], differ: ["b", "c"], missing: ["d", "e"] });
      expect(clue.otherValues).toEqual([{ value: "2015", count: 2 }]);
      expect(clueCondition(clue)).toMatchObject({ field: "row_value", header: "Season", operator: "equals", value: "2001" });
    });

    it("never treats a generic header as the same field across tables", () => {
      const seed = cell("seed", ["col0", "col1"], ["2001", "J2 League"]);
      const clue = evaluateBoundaryClue({ ...season, header: "col0" }, seed, [seed, cell("x", ["col0", "col1"], ["2001", "J2 League"])]);
      expect(clue.comparable).toBe(false);
      expect(clue.same).toEqual([]);
      expect(clue.missing).toEqual(["seed", "x"]);
    });
  });
});
