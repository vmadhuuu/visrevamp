import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useEffect } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { useGovernance } from "../../../governance/context";
import { bridgedCases, mockPlannerApi, plans, renderGoverned, savedDecision } from "../../../test/referencePlanFixtures";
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

function renderOverlay(caseId: "osce" | "wall-street", draft: DecisionDraft | null, onCaseSelect = vi.fn()) {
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
    expect(screen.getByTestId("overlay-legend")).toHaveTextContent("Blocked");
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
});
