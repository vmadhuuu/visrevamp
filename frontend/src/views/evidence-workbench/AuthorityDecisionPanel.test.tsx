import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { useGovernance } from "../../governance/context";
import { mockPlannerApi, plans, renderGoverned, savedDecision } from "../../test/referencePlanFixtures";
import { AuthorityDecisionPanel, DecisionMenu } from "./AuthorityDecisionPanel";

afterEach(() => vi.restoreAllMocks());

describe("View 3 reference authority decisions", () => {
  it("validates scope, previews conflicting targets without writing, then saves version 1", async () => {
    const api = mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview);
    renderGoverned(<AuthorityDecisionPanel />, "wall-street", "aida:1008:0");
    const user = userEvent.setup();
    // References disagree here, so the panel opens on a policy, with where it applies as scope chips and their reach.
    await user.click(await screen.findByRole("radio", { name: "Every “Wall Street”" }));
    expect(screen.getByTestId("scope-reach")).toHaveAttribute("data-reach", "10");
    expect(screen.getByTestId("scope-reach")).toHaveAttribute("data-broad", "true"); // called out before saving
    expect(screen.getByTestId("decision-sentence")).toHaveTextContent("Follow");
    await user.type(screen.getByLabelText("Rationale"), "CleanCoNLL governs this surface");
    expect(screen.getByTestId("decision-form-errors")).toHaveTextContent("needs a written justification");
    expect(screen.getByTestId("preview-reference-decision")).toBeDisabled();
    expect(screen.getByTestId("save-reference-decision")).toBeDisabled();
    await user.type(screen.getByLabelText("Justification for applying to every mention"), "one expert reference");
    // Preview is one explicit step; until then nothing is previewed and Save stays disabled.
    expect(api.preview.mock.calls.filter(([, body]) => body.draft_decisions.length)).toEqual([]);
    expect(screen.getByTestId("save-reference-decision")).toBeDisabled();
    await user.click(screen.getByTestId("preview-reference-decision"));
    await waitFor(() => expect(screen.getByTestId("preview-counts-changed")).toHaveAttribute("data-count", "2"));
    const targets = screen.getAllByTestId("preview-delta-target").map((item) => item.textContent).sort();
    expect(targets).toEqual(["New York Stock Exchange (Q13677)", "Wall Street (Q11690)"]);
    expect(api.create).not.toHaveBeenCalled();
    await waitFor(() => expect(screen.getByTestId("save-reference-decision")).toBeEnabled());
    await user.click(screen.getByTestId("save-reference-decision"));
    await waitFor(() => expect(api.create).toHaveBeenCalledTimes(1));
    expect(api.create.mock.calls[0][1]).toMatchObject({ kind: "select_reference", reference: "cleanconll",
      scope: { kind: "corpus", surface: "Wall Street", justification: "one expert reference" }, rationale: "CleanCoNLL governs this surface" });
  });

  it("draws each scope's reach and summarises the preview as saved vs draft outcomes and from → to changes, linked to Views 2 and 4", async () => {
    mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview);
    function Probe() {
      const governance = useGovernance();
      return <span data-testid="probe">{governance?.highlight ? `${governance.highlight.label}:${governance.highlight.ids.length}` : ""}</span>;
    }
    renderGoverned(<><Probe /><AuthorityDecisionPanel /></>, "wall-street", "aida:1008:0");
    const user = userEvent.setup();
    await screen.findByRole("radio", { name: "Every “Wall Street”" });
    // Reach bars: the share of this text's mentions each scope covers; unknown (dotted) until preview for similar contexts.
    expect(screen.getByTestId("scope-choice-annotation")).toHaveAttribute("data-share", "0.10");
    expect(screen.getByTestId("scope-choice-corpus")).toHaveAttribute("data-share", "1.00");
    expect(screen.getByTestId("scope-choice-similar")).not.toHaveAttribute("data-share");
    expect(screen.getByTestId("scope-legend")).toHaveTextContent("share of the 10 “Wall Street” mentions");
    await user.click(screen.getByRole("radio", { name: "Every “Wall Street”" }));
    await user.type(screen.getByLabelText("Justification for applying to every mention"), "one expert reference");
    await user.type(screen.getByLabelText("Rationale"), "CleanCoNLL governs this surface");
    await user.click(screen.getByTestId("preview-reference-decision"));
    const summary = await screen.findByTestId("consequence-summary");
    await waitFor(() => expect(within(screen.getByTestId("outcome-bar-draft")).getByRole("button", { name: /^Changed 2/ })).toBeInTheDocument());
    expect(within(screen.getByTestId("outcome-bar-saved")).queryByRole("button", { name: /^Changed/ })).toBeNull();
    const transitions = within(summary).getAllByTestId("consequence-transition");
    expect(transitions.map((row) => row.getAttribute("data-count"))).toEqual(["1", "1"]);
    await user.click(within(transitions[0]).getByRole("button"));
    expect(screen.getByTestId("probe")).toHaveTextContent(/→.*:1$/);
    await user.click(within(screen.getByTestId("outcome-bar-draft")).getByRole("button", { name: /^Retained/ }));
    expect(screen.getByTestId("probe")).toHaveTextContent("retained (with draft):8");
  });

  it("shows conflicts between a NIL policy and a saved authority (OSCE)", async () => {
    const saved = savedDecision({ kind: "select_reference", reference: "cleanconll", rationale: "CleanCoNLL governs OSCE",
      scope: { kind: "corpus", surface: "OSCE", justification: "one organisation; one policy" } }, { id: "dec_saved" });
    const api = mockPlannerApi("osce", plans.osceSavedCleanconll, plans.osceNilPolicyConflictPreview, [saved]);
    renderGoverned(<><DecisionMenu /><AuthorityDecisionPanel /></>, "osce", "aida:1034:0");
    const user = userEvent.setup();
    // Both references agree here (only the AI disagrees), so the menu opens on Confirm / Correct;
    // a NIL policy is a deliberate Policy / Authority choice.
    expect(await screen.findByTestId("decision-action-correct")).toHaveAttribute("aria-pressed", "true");
    await user.click(screen.getByTestId("decision-action-policy"));
    await user.click(await screen.findByRole("button", { name: "NIL policy" }));
    await user.click(screen.getByRole("button", { name: /refined/i }));
    await user.type(screen.getByLabelText("Rationale"), "link what ReFinED links");
    await user.click(screen.getByTestId("preview-reference-decision"));
    await waitFor(() => expect(screen.getByTestId("preview-counts-conflicting")).toHaveAttribute("data-count", "3"));
    expect(screen.getByTestId("preview-conflicts")).toHaveTextContent("dec_saved wants NIL vs draft-1 wants Organization for Security and Co-operation in Europe (Q81299)");
    expect(api.preview).toHaveBeenLastCalledWith("osce", { draft_decisions: [expect.objectContaining({ kind: "nil_policy", sources: ["refined"] })] });
    expect(api.create).not.toHaveBeenCalled();
  });

  it("keeps an ordinary correction short: Keep current or Change entity, with candidate cards, for this mention", async () => {
    const api = mockPlannerApi("osce", plans.osceSavedCleanconll, plans.osceNilPolicyConflictPreview);
    renderGoverned(<><DecisionMenu /><AuthorityDecisionPanel /></>, "osce", "aida:1034:0");
    const user = userEvent.setup();
    // Only the AI disagrees here: the bar opens on Change entity; the governance actions sit labelled beside it.
    expect(await screen.findByTestId("decision-action-correct")).toHaveAttribute("aria-pressed", "true");
    for (const id of ["keep", "policy", "exception", "scope", "defer"]) expect(screen.getByTestId(`decision-action-${id}`)).toBeVisible();
    expect(screen.getByRole("button", { name: "Choose policy / authority" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Rationale")).toBeNull(); // asked once the entity is chosen
    const cards = within(screen.getByRole("radiogroup", { name: "Change to" })).getAllByTestId("candidate-card");
    await user.click(cards[0]);
    expect(cards[0]).toHaveAttribute("aria-checked", "true");
    expect(screen.getByTestId("scope-this-mention")).toBeInTheDocument();
    expect(screen.queryByRole("radiogroup", { name: "Scope" })).toBeNull();
    await user.type(screen.getByLabelText("Rationale"), "the context names it");
    await user.click(screen.getByTestId("preview-reference-decision"));
    await waitFor(() => expect(api.preview).toHaveBeenLastCalledWith("osce", { draft_decisions: [expect.objectContaining({
      kind: "explicit_label", scope: { kind: "annotation", occurrence_ids: ["aida:1034:0"] } })] }));
    await waitFor(() => expect(screen.getByTestId("save-reference-decision")).toBeEnabled());
    expect(screen.getByTestId("decision-stage")).toHaveTextContent("Previewed · not saved");
    expect(screen.getByTestId("preview-delta-count")).toHaveTextContent(/would change/);
    // Any edit withdraws the preview: Save always saves exactly what was previewed.
    await user.click(screen.getByTestId("candidate-missing"));
    expect(screen.getByTestId("save-reference-decision")).toBeDisabled();
    expect(screen.queryByTestId("reference-preview")).toBeNull();
    expect(screen.getByLabelText("Describe the missing target")).toBeInTheDocument();
    expect(screen.getByTestId("decision-status-note")).toHaveTextContent("applying repairs is not available");
    expect(api.create).not.toHaveBeenCalled();
  });

  it("marks NIL as a mention with no entity, not a removal", async () => {
    const api = mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview);
    renderGoverned(<><DecisionMenu /><AuthorityDecisionPanel /></>, "wall-street", "aida:1008:0");
    const user = userEvent.setup();
    await user.click(await screen.findByTestId("decision-action-correct"));
    const nil = within(screen.getByRole("radiogroup", { name: "Change to" })).getAllByTestId("candidate-card").find((card) => card.getAttribute("data-key") === "nil:")!;
    await user.click(nil);
    expect(screen.getByTestId("nil-meaning")).toHaveTextContent("does not remove the mention");
    await user.type(screen.getByLabelText("Rationale"), "no entity");
    await user.click(screen.getByTestId("preview-reference-decision"));
    await waitFor(() => expect(api.preview).toHaveBeenLastCalledWith("wall-street", { draft_decisions: [expect.objectContaining({ kind: "explicit_label", label: { kind: "nil" } })] }));
  });

  it("undoes and retracts saved decisions as new versions; version 1 cannot be undone", async () => {
    const draft = { kind: "defer" as const, rationale: "later", scope: { kind: "annotation" as const, occurrence_ids: ["aida:1008:0"] } };
    const first = savedDecision(draft, { id: "dec_a" });
    const api = mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview, [first]);
    api.retract.mockResolvedValue({ ...first, version: 2, status: "retracted" });
    renderGoverned(<AuthorityDecisionPanel />, "wall-street", "aida:1008:0");
    const item = await screen.findByTestId("saved-decision-dec_a");
    expect(within(item).getByRole("button", { name: /^Undo/ })).toBeDisabled();
    await userEvent.click(within(item).getByRole("button", { name: /^Retract/ }));
    expect(api.retract).toHaveBeenCalledWith("dec_a", { expected_version: 1, reason: "retracted by reviewer" });
    expect(await screen.findByTestId("governance-notice")).toHaveTextContent("undo restores it");
  });
});
