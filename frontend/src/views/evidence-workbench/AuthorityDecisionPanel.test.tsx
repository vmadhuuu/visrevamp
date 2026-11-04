import { render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { GovernanceProvider } from "../../governance/GovernanceContext";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { useGovernance } from "../../governance/context";
import {
  mockPlannerApi,
  plans,
  renderGoverned,
  savedDecision,
  selectedCaseFor,
} from "../../test/referencePlanFixtures";
import { AuthorityDecisionPanel } from "./AuthorityDecisionPanel";

afterEach(() => vi.restoreAllMocks());

describe("View 3 reference authority decisions", () => {
  it("shows evidence provenance visually without presenting support or reach as correctness", async () => {
    mockPlannerApi(
      "osce",
      plans.osceSavedCleanconll,
      plans.osceNilPolicyConflictPreview,
    );
    renderGoverned(<AuthorityDecisionPanel />, "osce", "aida:1034:0");
    const chooser = await screen.findByRole("radiogroup", { name: "Entity" });
    expect(
      screen.getByText("What should “OSCE” refer to?"),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Source support is evidence, not a correctness score/),
    ).toBeInTheDocument();
    expect(
      within(chooser).getAllByTestId("entity-card").length,
    ).toBeGreaterThanOrEqual(2);
    expect(
      screen.getByText("Potential reach, not guaranteed changes"),
    ).toBeInTheDocument();
    expect(screen.getByTestId("scope-choice-annotation")).toHaveAttribute(
      "aria-checked",
      "true",
    );
    expect(screen.getByTestId("scope-choice-corpus")).toHaveAttribute(
      "data-share",
      "1.00",
    );
  });

  it("asks one policy question where references disagree, validates scope, previews without writing, then saves version 1", async () => {
    const api = mockPlannerApi(
      "wall-street",
      plans.wallStreetSaved,
      plans.wallStreetCleanconllPreview,
    );
    renderGoverned(<AuthorityDecisionPanel />, "wall-street", "aida:1008:0");
    const user = userEvent.setup();
    // AIDA and CleanCoNLL disagree here: one targeted question, one choice per disagreeing reference.
    const question = await screen.findByTestId("policy-question");
    expect(question).toHaveTextContent("Which source governs “Wall Street”?");
    expect(
      within(question).getAllByRole("button", { name: /^Follow/ }),
    ).toHaveLength(2);
    expect(screen.queryByLabelText("Rationale")).toBeNull(); // nothing chosen, nothing to justify yet
    await user.click(within(question).getByTestId("policy-choice-cleanconll"));
    await user.click(
      screen.getByRole("radio", { name: "Every “Wall Street”" }),
    );
    expect(screen.getByTestId("scope-reach")).toHaveAttribute(
      "data-reach",
      "10",
    );
    expect(screen.getByTestId("scope-reach")).toHaveAttribute(
      "data-broad",
      "true",
    ); // called out before saving
    expect(screen.getByTestId("decision-sentence")).toHaveTextContent("Follow");
    await user.type(
      screen.getByLabelText("Rationale"),
      "CleanCoNLL governs this surface",
    );
    expect(screen.getByTestId("decision-form-errors")).toHaveTextContent(
      "needs a written justification",
    );
    expect(screen.getByTestId("preview-reference-decision")).toBeDisabled();
    expect(screen.getByTestId("save-reference-decision")).toBeDisabled();
    await user.type(
      screen.getByLabelText("Justification for applying to every mention"),
      "one expert reference",
    );
    // Preview is one explicit step; until then nothing is previewed and Save stays disabled.
    expect(
      api.preview.mock.calls.filter(([, body]) => body.draft_decisions.length),
    ).toEqual([]);
    expect(screen.getByTestId("save-reference-decision")).toBeDisabled();
    await user.click(screen.getByTestId("preview-reference-decision"));
    await waitFor(() =>
      expect(screen.getByTestId("preview-counts-changed")).toHaveAttribute(
        "data-count",
        "2",
      ),
    );
    for (const status of ["retained", "blocked", "conflicting", "unresolved"])
      expect(
        screen.getByTestId(`preview-counts-${status}`),
      ).toBeInTheDocument();
    const targets = screen
      .getAllByTestId("preview-delta-target")
      .map((item) => item.textContent)
      .sort();
    expect(targets).toEqual([
      "New York Stock Exchange (Q13677)",
      "Wall Street (Q11690)",
    ]);
    expect(api.create).not.toHaveBeenCalled();
    // One primary action at a time: Preview changes, then Save decision.
    await waitFor(() =>
      expect(screen.getByTestId("save-reference-decision")).toBeEnabled(),
    );
    expect(screen.getByTestId("preview-reference-decision")).not.toBeVisible();
    await user.click(screen.getByTestId("save-reference-decision"));
    await waitFor(() => expect(api.create).toHaveBeenCalledTimes(1));
    expect(api.create.mock.calls[0][1]).toMatchObject({
      kind: "select_reference",
      reference: "cleanconll",
      scope: {
        kind: "corpus",
        surface: "Wall Street",
        justification: "one expert reference",
      },
      rationale: "CleanCoNLL governs this surface",
    });
  });

  it("draws each scope's reach and summarises the preview as saved vs draft outcomes and from → to changes, linked to Views 2 and 4", async () => {
    mockPlannerApi(
      "wall-street",
      plans.wallStreetSaved,
      plans.wallStreetCleanconllPreview,
    );
    function Probe() {
      const governance = useGovernance();
      return (
        <span data-testid="probe">
          {governance?.highlight
            ? `${governance.highlight.label}:${governance.highlight.ids.length}`
            : ""}
        </span>
      );
    }
    renderGoverned(
      <>
        <Probe />
        <AuthorityDecisionPanel />
      </>,
      "wall-street",
      "aida:1008:0",
    );
    const user = userEvent.setup();
    await screen.findByRole("radio", { name: "Every “Wall Street”" });
    // Scope chips carry their real reach; this mention is the default; rarer scopes are one click away.
    expect(screen.getByTestId("scope-choice-annotation")).toHaveAttribute(
      "aria-checked",
      "true",
    );
    expect(screen.getByTestId("scope-choice-annotation")).toHaveAttribute(
      "data-share",
      "0.10",
    );
    expect(screen.getByTestId("scope-choice-corpus")).toHaveAttribute(
      "data-share",
      "1.00",
    );
    expect(screen.queryByTestId("scope-choice-similar")).toBeNull();
    await user.click(screen.getByTestId("scope-more"));
    expect(screen.getByTestId("scope-choice-similar")).not.toHaveAttribute(
      "data-share",
    ); // unknown until preview
    await user.click(screen.getByTestId("policy-choice-cleanconll"));
    await user.click(
      screen.getByRole("radio", { name: "Every “Wall Street”" }),
    );
    await user.type(
      screen.getByLabelText("Justification for applying to every mention"),
      "one expert reference",
    );
    await user.type(
      screen.getByLabelText("Rationale"),
      "CleanCoNLL governs this surface",
    );
    await user.click(screen.getByTestId("preview-reference-decision"));
    const summary = await screen.findByTestId("consequence-summary");
    await waitFor(() =>
      expect(
        within(screen.getByTestId("outcome-bar-draft")).getByRole("button", {
          name: /^Changed 2/,
        }),
      ).toBeInTheDocument(),
    );
    expect(
      within(screen.getByTestId("outcome-bar-saved")).queryByRole("button", {
        name: /^Changed/,
      }),
    ).toBeNull();
    const transitions = within(summary).getAllByTestId(
      "consequence-transition",
    );
    expect(transitions.map((row) => row.getAttribute("data-count"))).toEqual([
      "1",
      "1",
    ]);
    await user.click(within(transitions[0]).getByRole("button"));
    expect(screen.getByTestId("probe")).toHaveTextContent(/→.*:1$/);
    await user.click(
      within(screen.getByTestId("outcome-bar-draft")).getByRole("button", {
        name: /^Retained/,
      }),
    );
    expect(screen.getByTestId("probe")).toHaveTextContent(
      "retained (with draft):8",
    );
    await user.click(screen.getByTestId("show-affected"));
    expect(screen.getByTestId("probe")).toHaveTextContent(
      /^affected by the draft:/,
    );
  });

  it("keeps policies behind Policy & authority and shows their conflicts with a saved authority (OSCE)", async () => {
    const saved = savedDecision(
      {
        kind: "select_reference",
        reference: "cleanconll",
        rationale: "CleanCoNLL governs OSCE",
        scope: {
          kind: "corpus",
          surface: "OSCE",
          justification: "one organisation; one policy",
        },
      },
      { id: "dec_saved" },
    );
    const api = mockPlannerApi(
      "osce",
      plans.osceSavedCleanconll,
      plans.osceNilPolicyConflictPreview,
      [saved],
    );
    renderGoverned(<AuthorityDecisionPanel />, "osce", "aida:1034:0");
    const user = userEvent.setup();
    // Both references agree here (only the AI disagrees): no policy question; policies stay closed.
    expect(
      await screen.findByTestId("governance-controls"),
    ).not.toHaveAttribute("open");
    expect(screen.queryByTestId("policy-question")).toBeNull();
    await user.click(screen.getByText("Policy & authority"));
    await user.click(
      within(screen.getByRole("group", { name: "Decision kind" })).getByRole(
        "button",
        { name: "NIL policy" },
      ),
    );
    await user.click(screen.getByRole("button", { name: /refined/i }));
    await user.type(
      screen.getByLabelText("Rationale"),
      "link what ReFinED links",
    );
    await user.click(screen.getByTestId("preview-reference-decision"));
    await waitFor(() =>
      expect(screen.getByTestId("preview-counts-conflicting")).toHaveAttribute(
        "data-count",
        "3",
      ),
    );
    expect(screen.getByTestId("preview-conflicts")).toHaveTextContent(
      "dec_saved wants NIL vs draft-1 wants Organization for Security and Co-operation in Europe (Q81299)",
    );
    expect(api.preview).toHaveBeenLastCalledWith("osce", {
      draft_decisions: [
        expect.objectContaining({ kind: "nil_policy", sources: ["refined"] }),
      ],
    });
    expect(api.create).not.toHaveBeenCalled();
  });

  it("makes an ordinary correction a card, a reason and Preview: this mention by default, no Defer", async () => {
    const api = mockPlannerApi(
      "osce",
      plans.osceSavedCleanconll,
      plans.osceNilPolicyConflictPreview,
    );
    renderGoverned(<AuthorityDecisionPanel />, "osce", "aida:1034:0");
    const user = userEvent.setup();
    const cards = within(
      await screen.findByRole("radiogroup", { name: "Entity" }),
    ).getAllByTestId("entity-card");
    expect(cards.length).toBeGreaterThanOrEqual(2);
    expect(cards.length).toBeLessThanOrEqual(3);
    expect(cards[0]).toHaveAttribute("data-current", "true");
    expect(
      cards.every((card) => card.getAttribute("aria-checked") === "false"),
    ).toBe(true); // leaving it as it is needs no action
    expect(screen.queryByText("Defer")).toBeNull();
    expect(screen.queryByLabelText("Rationale")).toBeNull();
    expect(screen.getByTestId("preview-reference-decision")).toBeDisabled();
    await user.click(cards[1]);
    expect(cards[1]).toHaveAttribute("aria-checked", "true");
    expect(screen.getByTestId("scope-choice-annotation")).toHaveAttribute(
      "aria-checked",
      "true",
    );
    // A one-click reason from the chosen card's evidence; the reviewer can edit it.
    await user.click(screen.getAllByTestId("rationale-suggestion")[0]);
    expect(
      (screen.getByLabelText("Rationale") as HTMLInputElement).value,
    ).not.toBe("");
    await user.click(screen.getByTestId("preview-reference-decision"));
    await waitFor(() =>
      expect(api.preview).toHaveBeenLastCalledWith("osce", {
        draft_decisions: [
          expect.objectContaining({
            kind: "explicit_label",
            label: expect.objectContaining({
              id: cards[1].getAttribute("data-key")!.split(":")[1],
            }),
            scope: { kind: "annotation", occurrence_ids: ["aida:1034:0"] },
          }),
        ],
      }),
    );
    await waitFor(() =>
      expect(screen.getByTestId("save-reference-decision")).toBeEnabled(),
    );
    expect(screen.getByTestId("authority-decision-form")).toHaveAttribute(
      "data-stage",
      "previewed",
    );
    expect(screen.getByTestId("preview-delta-count")).toHaveTextContent(
      /would change/,
    );
    expect(screen.getByTestId("decision-status-note")).toHaveTextContent(
      "annotations stay unchanged",
    );
    // Any edit withdraws the preview: Save always saves exactly what was previewed.
    await user.click(screen.getByTestId("other-entity"));
    await user.click(screen.getByTestId("candidate-missing"));
    expect(screen.getByTestId("save-reference-decision")).toBeDisabled();
    expect(screen.queryByTestId("reference-preview")).toBeNull();
    expect(
      screen.getByLabelText("Describe the missing target"),
    ).toBeInTheDocument();
    expect(api.create).not.toHaveBeenCalled();
  });

  it("keeps the current entity with one click, and marks NIL as a mention with no entity, not a removal", async () => {
    const api = mockPlannerApi(
      "wall-street",
      plans.wallStreetSaved,
      plans.wallStreetCleanconllPreview,
    );
    renderGoverned(<AuthorityDecisionPanel />, "wall-street", "aida:1008:0");
    const user = userEvent.setup();
    const current = (await screen.findAllByTestId("entity-card")).find((card) =>
      card.hasAttribute("data-current"),
    )!;
    await user.click(current);
    expect(screen.getByTestId("decision-sentence")).toHaveTextContent("Keep");
    const nil = screen.getByTestId("entity-nil");
    expect(nil).toHaveAttribute(
      "title",
      expect.stringContaining("the mention stays"),
    );
    await user.click(nil);
    expect(current).toHaveAttribute("aria-checked", "false");
    await user.type(screen.getByLabelText("Rationale"), "no entity");
    await user.click(screen.getByTestId("preview-reference-decision"));
    await waitFor(() =>
      expect(api.preview).toHaveBeenLastCalledWith("wall-street", {
        draft_decisions: [
          expect.objectContaining({
            kind: "explicit_label",
            label: { kind: "nil" },
          }),
        ],
      }),
    );
  });

  it("undoes and retracts saved decisions as new versions; version 1 cannot be undone", async () => {
    const draft = {
      kind: "defer" as const,
      rationale: "later",
      scope: { kind: "annotation" as const, occurrence_ids: ["aida:1008:0"] },
    };
    const first = savedDecision(draft, { id: "dec_a" });
    const api = mockPlannerApi(
      "wall-street",
      plans.wallStreetSaved,
      plans.wallStreetCleanconllPreview,
      [first],
    );
    api.retract.mockResolvedValue({
      ...first,
      version: 2,
      status: "retracted",
    });
    renderGoverned(<AuthorityDecisionPanel />, "wall-street", "aida:1008:0");
    const item = await screen.findByTestId("saved-decision-dec_a");
    expect(within(item).getByRole("button", { name: /^Undo/ })).toBeDisabled();
    await userEvent.click(
      within(item).getByRole("button", { name: /^Retract/ }),
    );
    expect(api.retract).toHaveBeenCalledWith("dec_a", {
      expected_version: 1,
      reason: "retracted by reviewer",
    });
    expect(await screen.findByTestId("governance-notice")).toHaveTextContent(
      "undo restores it",
    );
  });

  it("re-previews an edit once a draft has been previewed (read-only, so View 4 follows), and Save saves exactly the previewed draft", async () => {
    const api = mockPlannerApi("osce", plans.osceSavedCleanconll, plans.osceNilPolicyConflictPreview);
    renderGoverned(<AuthorityDecisionPanel />, "osce", "aida:1034:0");
    const user = userEvent.setup();
    const cards = within(await screen.findByRole("radiogroup", { name: "Entity" })).getAllByTestId("entity-card");
    await user.click(cards[1]);
    await user.type(screen.getByLabelText("Rationale"), "first reason");
    await user.click(screen.getByTestId("preview-reference-decision"));
    await waitFor(() => expect(screen.getByTestId("authority-decision-form")).toHaveAttribute("data-stage", "previewed"));
    // An edit that keeps the decision complete is previewed again, without another click.
    await user.type(screen.getByLabelText("Rationale"), " and more");
    await waitFor(() => expect(api.preview).toHaveBeenLastCalledWith("osce", { draft_decisions: [expect.objectContaining({ rationale: "first reason and more" })] }));
    await waitFor(() => expect(screen.getByTestId("authority-decision-form")).toHaveAttribute("data-stage", "previewed"));
    expect(screen.getByTestId("save-reference-decision")).toBeEnabled();
    expect(api.create).not.toHaveBeenCalled(); // previewing never saves
  });

  it("keeps a previewed draft while another mention is selected to inspect its evidence, until it is discarded", async () => {
    const api = mockPlannerApi("osce", plans.osceSavedCleanconll, plans.osceNilPolicyConflictPreview);
    function Workspace() {
      const [selected, setSelected] = useState("aida:1034:0");
      return <GovernanceProvider caseId="osce" selectedCase={selectedCaseFor(selected)} onSelectOccurrence={setSelected}>
        <button type="button" onClick={() => setSelected("aida:1034:11")}>inspect another</button>
        <AuthorityDecisionPanel />
      </GovernanceProvider>;
    }
    render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><Workspace /></QueryClientProvider>);
    const user = userEvent.setup();
    const cards = within(await screen.findByRole("radiogroup", { name: "Entity" })).getAllByTestId("entity-card");
    await user.click(cards[1]);
    await user.type(screen.getByLabelText("Rationale"), "a reason");
    await user.click(screen.getByTestId("preview-reference-decision"));
    await waitFor(() => expect(screen.getByTestId("authority-decision-form")).toHaveAttribute("data-stage", "previewed"));
    await user.click(screen.getByRole("button", { name: "inspect another" }));
    // The draft and its form stay; View 3 says another mention is being inspected.
    expect(screen.getByTestId("draft-elsewhere")).toBeInTheDocument();
    expect(screen.getByTestId("authority-decision-form")).toHaveAttribute("data-stage", "previewed");
    expect((screen.getByLabelText("Rationale") as HTMLInputElement).value).toBe("a reason");
    await user.click(screen.getByTestId("discard-draft"));
    await waitFor(() => expect(screen.queryByTestId("draft-elsewhere")).toBeNull());
    expect(screen.getByTestId("authority-decision-form")).toHaveAttribute("data-stage", "incomplete");
    expect(api.create).not.toHaveBeenCalled();
  });
});

