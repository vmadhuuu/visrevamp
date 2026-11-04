import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useEffect } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { useGovernance } from "../../../governance/context";
import { bridgedCases, mockPlannerApi, plans, renderGoverned, savedDecision, stressPlans } from "../../../test/referencePlanFixtures";
import type { DecisionDraft } from "../../../types";
import { ConsequenceOverlay } from "./ConsequenceOverlay";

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
    // Applicability without scope membership in this (recorded) plan: said, not guessed.
    fireEvent.click(within(mention).getByTestId("inspector-review-applicability"));
    expect(within(mention).getByTestId("inspector-applicability")).toHaveTextContent("does not report scope membership");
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

