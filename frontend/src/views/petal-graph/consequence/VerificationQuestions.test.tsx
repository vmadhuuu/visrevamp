import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { referencePlanApi } from "../../../services/referencePlanApi";
import { bridgedCases, mockPlannerApi, plans, renderGoverned } from "../../../test/referencePlanFixtures";
import type { VerificationResult } from "../../../types";
import { AuthorityDecisionPanel } from "../../evidence-workbench/AuthorityDecisionPanel";
import { ConsequenceOverlay } from "./ConsequenceOverlay";

afterEach(() => vi.restoreAllMocks());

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

describe("decision-sensitive verification (experimental)", () => {
  it("asks about the previewed draft only, and an answer edits View 3's draft, which is re-previewed; nothing is saved", async () => {
    const api = mockPlannerApi("osce", plans.osceSavedCleanconll, plans.osceNilPolicyConflictPreview);
    const ask = vi.spyOn(referencePlanApi, "verificationQuestions").mockImplementation(async (_case, _draft, anchor) => result(anchor));
    const cases = bridgedCases("osce");
    renderGoverned(<><AuthorityDecisionPanel /><ConsequenceOverlay cases={cases} selectedCaseId={cases[0].annotation_id} onCaseSelect={vi.fn()} /></>,
      "osce", "aida:1034:0");
    const user = userEvent.setup();
    expect(screen.queryByTestId("overlay-tab-verify")).toBeNull(); // no draft, no questions
    const cards = within(await screen.findByRole("radiogroup", { name: "Entity" })).getAllByTestId("entity-card");
    await user.click(cards[1]);
    await user.type(screen.getByLabelText("Rationale"), "the reference names it");
    await user.click(screen.getByRole("radio", { name: /This document/ }));
    await user.click(screen.getByTestId("preview-reference-decision"));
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
