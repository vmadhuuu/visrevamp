import { fireEvent, render, screen, within } from "@testing-library/react";
import { useState, type ComponentProps } from "react";
import { describe, expect, it, vi } from "vitest";
import { BoundaryInspectionView } from "./BoundaryInspectionView";
import { boundaryInferenceFixture } from "../../test/boundaryInferenceFixture";
import { emptyWorkingBoundary } from "../../state/boundaryState";
import { isFrozenLiveInference, normalizedEvidenceBalance, spectrumRegions, witnessContext } from "../../features/repair-boundary/boundarySpectrum";
import { boundaryDevelopmentRegion } from "../../test/developmentFixture";
import type { AnnotationCase, BoundaryCorrection, BoundaryTeachingWitness } from "../../types";
import { hoverFocus, humanColor } from "../../styles/semanticColors";
import { contextRows } from "./layout/evidenceField";
import { DecisionThreads } from "../../legacy/DecisionThreads";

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

// View 5's field and View 6's decision threads, linked the way the editor page links them.
function Linked(props: ComponentProps<typeof BoundaryInspectionView>) {
  const [highlight, setHighlight] = useState<Set<string> | null>(null);
  const [hover, setHover] = useState<string | null>(null);
  const caseById = new Map([...(props.inference?.inspection_cases ?? []), ...props.cases].map(item => [item.annotation_id, item]));
  const rows = props.inference ? contextRows(props.inference.nodes, caseById) : [];
  return <>
    <BoundaryInspectionView {...props} highlightIds={highlight} onHoverCase={setHover} />
    {props.inference && <DecisionThreads inference={props.inference} rows={rows} working={props.working} focusId={hover ?? props.selectedCaseId} onHighlight={setHighlight} onCaseSelect={props.onCaseSelect} onGroupSelect={props.onGroupSelect} selectedIds={props.selectedIds} />}
  </>;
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

  it("draws a hovered decision thread's point bolder, with its evidence path and the circles it joins", () => {
    const props = fixture(); props.inference.inspection_version = "test-graph-witness";
    props.inference.nodes[1].supporting_witness = { teaching_case_id: "a", path_case_ids: ["b", "a"], connection_strength: 0.2, first_hop_channels: { semantic: 0.8, schema: 0.7, candidate: 0, prediction: null }, leading_channels: ["semantic"] };
    render(<Linked {...props} selectedCaseId={null} selectedIds={new Set()} />);
    const points = () => screen.getAllByTestId(/^spectrum-case-/).filter(item => item.hasAttribute("data-case-id")).map(item => item.getAttribute("data-case-id"));
    expect(screen.queryByTestId("field-emphasis-b")).not.toBeInTheDocument();
    expect(screen.queryByTestId("field-trace-supporting")).not.toBeInTheDocument();
    fireEvent.mouseEnter(screen.getByTestId("thread-hit-b"));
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
    fireEvent.mouseLeave(screen.getByTestId("thread-hit-b"));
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

  it("shows HarmonyGNN's two Change gates: the connection ring and the learned share on the threads", () => {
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
    render(<Linked {...props} inference={inference} selectedCaseId={null} selectedIds={new Set()} />);
    expect(screen.getByTestId("field-caption")).toHaveTextContent("Change needs connection ≥ 0.85 (ring, 2 inside) and model similarity score ≥ 0.9");
    // The caption sits behind an info icon instead of on the canvas.
    expect(screen.getByTestId("field-caption")).toHaveClass("sr-only");
    expect(screen.getByRole("button", { name: "How to read the evidence field" })).toBeInTheDocument();
    expect(within(screen.getByTestId("decision-threads")).getByTestId("threads-gate")).toHaveTextContent("Change ≥ 0.9");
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

  it("draws one decision thread per untaught occurrence through context, gate, machine and human axes", () => {
    const props = fixture(); const onGroupSelect = vi.fn();
    const inference = boundaryInferenceFixture(["s", "in1", "in2", "out"], { ...input, positive_example_ids: ["s"], counterexample_ids: [] });
    inference.parameters = { decision: { variant: "support", one_sided_connection: 0.85 } };
    inference.nodes = [node("s", 1, 0, { teaching_role: "supporting", suggestion: "likely_include" }), node("in1", 0.92, 0, { suggestion: "likely_include" }), node("in2", 0.91, 0, { suggestion: "likely_include" }), node("out", 0.8)];
    const cases = inference.nodes.map(item => ({ ...boundaryDevelopmentRegion.cases[0], annotation_id: item.case_id }));
    render(<Linked {...props} inference={inference} cases={cases} onGroupSelect={onGroupSelect} selectedCaseId={null} selectedIds={new Set()} />);
    const threads = within(screen.getByTestId("decision-threads"));
    // View 6 marks table layouts with the same letter badge View 5 uses.
    expect(threads.getAllByTestId("threads-layout-label")[0]).toHaveTextContent(/^A3$/);
    // The teaching example's evidence is fixed, so it gets no thread.
    expect(threads.getAllByTestId("decision-thread")).toHaveLength(3);
    expect(threads.getByTestId("threads-gate")).toHaveTextContent("Change gate 0.85");
    expect(screen.getByTestId("threads-machine-likely_include")).toHaveAccessibleName("Select Change: 2 occurrences");
    expect(screen.getByTestId("threads-machine-unresolved")).toHaveAccessibleName("Select Review: 1 occurrences");
    expect(screen.getByTestId("threads-human-undecided")).toHaveAccessibleName("Select Undecided: 3 occurrences");
    fireEvent.click(screen.getByTestId("threads-machine-likely_include"));
    expect(onGroupSelect).toHaveBeenCalledWith("threads-machine-likely_include", "Change · 2", ["in1", "in2"]);
    expect(props.onCaseSelect).not.toHaveBeenCalled();
    // The petal legend is one-sided with only a supporting example (Review → Change) and shows
    // the one layout as its letter badge.
    const lean = within(screen.getByTestId("field-lean-legend"));
    expect(lean.getByText("Petals")).toBeInTheDocument();
    expect(lean.getByText("Review")).toBeInTheDocument();
    expect(lean.getByText("Change")).toBeInTheDocument();
    expect(lean.getAllByTestId("field-lean-mark")).toHaveLength(1);
    // Storyline (default): in1 and in2 share layout, value cluster, proposal and decision, so their
    // lines run side by side; out sits in its own cluster below the gate, which marks the boundary.
    expect(screen.getByTestId("decision-threads")).toHaveAttribute("data-grouped", "true");
    expect(screen.getByTestId("threads-band-change-1")).toHaveAccessibleName("Select Change zone (Change gate 0.85) · 0.91–0.92: 2 occurrences");
    expect(screen.getByTestId("threads-band-between-1")).toHaveAccessibleName("Select Below Change gate 0.85 · 0.8: 1 occurrences");
    fireEvent.click(screen.getByTestId("threads-band-change-1"));
    expect(onGroupSelect).toHaveBeenLastCalledWith("threads-band-change-1", "Change zone (Change gate 0.85) · 0.91–0.92 · 2", ["in1", "in2"]);
    // Hovering one line highlights that occurrence alone; clicking selects it.
    fireEvent.mouseEnter(threads.getByTestId("thread-hit-in1"));
    const opacity = (id: string) => Number(threads.getAllByTestId("decision-thread").find(path => path.getAttribute("data-case-id") === id)!.getAttribute("stroke-opacity"));
    expect(opacity("in1")).toBeGreaterThan(opacity("in2"));
    fireEvent.mouseLeave(threads.getByTestId("thread-hit-in1"));
    fireEvent.click(threads.getByTestId("thread-hit-out"));
    expect(props.onCaseSelect).toHaveBeenCalledWith("out");
    // Show all threads restores the free threads on the continuous evidence axis.
    fireEvent.click(screen.getByTestId("threads-show-all"));
    expect(screen.getByTestId("threads-show-all")).toHaveAttribute("aria-pressed", "true");
    expect(threads.queryByTestId("threads-storyline")).not.toBeInTheDocument();
    expect(threads.getByTestId("threads-violin")).toBeInTheDocument();
    expect(threads.getAllByTestId("decision-thread")).toHaveLength(3);
  });

  it("marks every member of a group selection (e.g. a brush) and dims the rest, here and in the threads", () => {
    const props = fixture();
    const inference = boundaryInferenceFixture(["s", "x", "y", "z"], { ...input, positive_example_ids: ["s"], counterexample_ids: [] });
    inference.parameters = { decision: { variant: "support", one_sided_connection: 0.85 } };
    inference.nodes = [node("s", 1, 0, { teaching_role: "supporting", suggestion: "likely_include" }), node("x", 0.9), node("y", 0.88), node("z", 0.7)];
    render(<Linked {...props} inference={inference} selectedCaseId="x" selectedIds={new Set(["x", "y"])} />);
    expect(screen.getByTestId("field-selected-x")).toBeInTheDocument();
    expect(screen.getByTestId("field-selected-y")).toBeInTheDocument();
    expect(screen.queryByTestId("field-selected-z")).not.toBeInTheDocument();
    expect(screen.getByTestId("spectrum-case-z")).toHaveAttribute("opacity", "0.16");
    expect(screen.getByTestId("spectrum-case-y")).toHaveAttribute("opacity", "1");
    // The threads highlight the same selection.
    const opacity = (id: string) => Number(screen.getAllByTestId("decision-thread").find(path => path.getAttribute("data-case-id") === id)!.getAttribute("stroke-opacity"));
    expect(opacity("y")).toBeGreaterThan(opacity("z"));
  });

  it("lets conflicted review threads lean towards the side whose support dominates", () => {
    const props = fixture();
    const inference = boundaryInferenceFixture(["s", "c", "towardsChange", "towardsKeep"], { ...input, positive_example_ids: ["s"], counterexample_ids: ["c"] });
    inference.parameters = { include_dominance: 0.9, exclude_dominance: 0.85, decision: { variant: "support", include_connection: 0.75, exclude_connection: 0.75 } };
    inference.nodes = [
      node("s", 1, 0, { teaching_role: "supporting", suggestion: "likely_include" }), node("c", 0, 1, { teaching_role: "counterexample", suggestion: "likely_exclude" }),
      node("towardsChange", 0.8, 0.2), node("towardsKeep", 0.2, 0.8),
    ];
    render(<Linked {...props} inference={inference} selectedCaseId={null} selectedIds={new Set()} />);
    // Storyline lines keep each occurrence's own lean.
    const stroke = (id: string) => within(screen.getByTestId("decision-threads")).getAllByTestId("decision-thread").find(path => path.getAttribute("data-case-id") === id)?.getAttribute("stroke");
    const rgb = (value: string | null | undefined) => (value ?? "").match(/\d+/g)!.map(Number);
    const [change, keep] = [stroke("towardsChange"), stroke("towardsKeep")].map(rgb);
    // Towards change is bluer than it is red; towards keep is redder than it is blue.
    expect(change[2]).toBeGreaterThan(change[0]);
    expect(keep[0]).toBeGreaterThan(keep[2]);
    expect(screen.getAllByTestId("threads-gate").map(gate => gate.textContent)).toEqual(["Keep ≤ 0.15", "Change ≥ 0.9"]);
  });

});
