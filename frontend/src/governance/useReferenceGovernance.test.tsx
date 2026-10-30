import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "../services/api";
import { mockPlannerApi, plans, savedDecision } from "../test/referencePlanFixtures";
import type { DecisionDraft } from "../types";
import { planDelta, useReferenceGovernance } from "./useReferenceGovernance";

const DRAFT: DecisionDraft = { kind: "select_reference", reference: "cleanconll", rationale: "CleanCoNLL governs",
  scope: { kind: "corpus", surface: "Wall Street", justification: "one expert reference" } };

function wrapper({ children }: { children: ReactNode }) {
  return <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{children}</QueryClientProvider>;
}

afterEach(() => vi.restoreAllMocks());

describe("reference governance state", () => {
  it("previews a draft without writing, and writes only on save", async () => {
    const api = mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview);
    const { result } = renderHook(() => useReferenceGovernance("wall-street"), { wrapper });
    await waitFor(() => expect(result.current.savedPlan?.counts.changed).toBe(0));
    act(() => result.current.setDraft(DRAFT));
    await waitFor(() => expect(result.current.plan?.counts.changed).toBe(2));
    expect(result.current.previewing).toBe(true);
    expect(result.current.delta.map((item) => item.after.proposed?.id).sort()).toEqual(["Q11690", "Q13677"]);
    expect(api.preview).toHaveBeenLastCalledWith("wall-street", { draft_decisions: [DRAFT] });
    expect(api.create).not.toHaveBeenCalled();
    await act(() => result.current.save.mutateAsync(DRAFT));
    expect(api.create).toHaveBeenCalledTimes(1);
    expect(result.current.draft).toBeNull();
    expect(result.current.notice).toContain("version 1");
  });

  it("reports a version conflict, reloads the ledger and overwrites nothing", async () => {
    const decision = savedDecision(DRAFT, { version: 2 });
    const api = mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview, [decision]);
    api.revert.mockRejectedValue(new ApiError("Stale decision version 2; current version is 3", 409));
    const { result } = renderHook(() => useReferenceGovernance("wall-street"), { wrapper });
    await waitFor(() => expect(result.current.decisions).toHaveLength(1));
    const reads = api.decisions.mock.calls.length;
    await act(async () => { await result.current.undo.mutateAsync(decision).catch(() => undefined); });
    expect(api.revert).toHaveBeenCalledWith(decision.id, { expected_version: 2, reason: "undo" });
    await waitFor(() => expect(result.current.notice).toContain("Version conflict"));
    await waitFor(() => expect(api.decisions.mock.calls.length).toBeGreaterThan(reads));
  });

  it("lists exactly the outcomes a draft changes relative to the saved plan", () => {
    const delta = planDelta(plans.osceSavedCleanconll, plans.osceNilPolicyConflictPreview);
    expect(delta.map((item) => item.after.status)).toEqual(["conflicting", "conflicting", "conflicting"]);
    expect(delta.every((item) => item.before?.status === "retained")).toBe(true);
    expect(planDelta(plans.wallStreetSaved, plans.wallStreetSaved)).toEqual([]);
  });
});
