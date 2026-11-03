import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { mockPlannerApi, plans, renderGoverned, savedDecision } from "../../test/referencePlanFixtures";
import { AuthorityDecisionPanel, DecisionMenu } from "./AuthorityDecisionPanel";

afterEach(() => vi.restoreAllMocks());

describe("View 3 reference authority decisions", () => {
  it("validates scope, previews conflicting targets without writing, then saves version 1", async () => {
    const api = mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview);
    renderGoverned(<AuthorityDecisionPanel />, "wall-street", "aida:1008:0");
    const user = userEvent.setup();
    // A wider scope is authorized explicitly, from the one-line scope summary.
    await user.click(await screen.findByRole("button", { name: "Authorize a wider scope" }));
    await user.click(await screen.findByRole("radio", { name: "Every “Wall Street”" }));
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

  it("keeps an ordinary correction short: Keep current, Replace entity or Mark NIL, for this mention", async () => {
    const api = mockPlannerApi("osce", plans.osceSavedCleanconll, plans.osceNilPolicyConflictPreview);
    renderGoverned(<><DecisionMenu /><AuthorityDecisionPanel /></>, "osce", "aida:1034:0");
    const user = userEvent.setup();
    expect(await screen.findByTestId("decision-action-correct")).toHaveAttribute("aria-pressed", "true");
    const kinds = within(screen.getByRole("group", { name: "Decision kind" })).getAllByRole("button").map((button) => button.textContent);
    expect(kinds).toEqual(["Keep current", "Replace entity", "Mark NIL"]);
    expect(screen.getByTestId("scope-this-mention")).toBeInTheDocument();
    expect(screen.queryByRole("radiogroup", { name: "Scope" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Mark NIL" }));
    expect(screen.queryByRole("combobox", { name: "Replace with" })).toBeNull();
    await user.type(screen.getByLabelText("Rationale"), "no KB entity");
    await user.click(screen.getByTestId("preview-reference-decision"));
    await waitFor(() => expect(api.preview).toHaveBeenLastCalledWith("osce", { draft_decisions: [expect.objectContaining({
      kind: "explicit_label", label: { kind: "nil" }, scope: { kind: "annotation", occurrence_ids: ["aida:1034:0"] } })] }));
    await waitFor(() => expect(screen.getByTestId("save-reference-decision")).toBeEnabled());
    expect(screen.getByTestId("decision-stage")).toHaveTextContent("Previewed · not saved");
    // Any edit withdraws the preview: Save always saves exactly what was previewed.
    await user.click(screen.getByRole("button", { name: "Replace entity" }));
    expect(screen.getByTestId("save-reference-decision")).toBeDisabled();
    expect(screen.queryByTestId("reference-preview")).toBeNull();
    const select = screen.getByRole("combobox", { name: "Replace with" }) as HTMLSelectElement;
    expect([...select.options].map((option) => option.value)).not.toContain("nil:");
    expect(select.options[select.options.length - 1].value).toBe("missing");
    expect(screen.getByTestId("decision-status-note")).toHaveTextContent("applying repairs is not available");
    expect(api.create).not.toHaveBeenCalled();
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
