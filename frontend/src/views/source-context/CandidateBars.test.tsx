import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import wallStreet from "../../../../backend/app/reference_planner/fixtures/wall-street.json";
import money from "../../../../backend/app/reference_planner/fixtures/reddit-el-money.json";
import mammotab from "../../../../backend/app/reference_planner/fixtures/mammotab-los-angeles.json";
import biodivtab from "../../../../backend/app/reference_planner/fixtures/biodivtab-actinobacteria.json";
import osce from "../../../../backend/app/reference_planner/fixtures/osce.json";
import { labelKey } from "../../governance/decisionForm";
import { currentLabel } from "../../governance/model";
import type { PlanCase } from "../../types";
import { CandidateBars } from "./CandidateBars";
import { candidateView, rankOnlyScores } from "./candidateScores";

const asCase = (data: unknown) => data as PlanCase;

describe("candidate scores (real fixtures)", () => {
  it("plots ReFinED's stored per-mention scores, sorted descending, one dot per entity, on their own scale", () => {
    for (const data of [wallStreet, money]) {
      const planCase = asCase(data);
      for (const occurrence of planCase.occurrences) {
        const view = candidateView(planCase, occurrence);
        expect(view.kind).toBe("scatter");
        if (view.kind !== "scatter") continue;
        const stored = occurrence.predictions.find((p) => p.source === "refined")!.candidates;
        // Every plotted score is a stored one (no rescaling), the order is by score, and entities are unique.
        expect(view.candidates.every((c) => stored.some((s) => labelKey(s.label) === c.key && s.score === c.score))).toBe(true);
        expect(view.candidates.map((c) => c.score)).toEqual([...view.candidates.map((c) => c.score)].sort((a, b) => b! - a!));
        expect(new Set(view.candidates.map((c) => c.key)).size).toBe(view.candidates.length);
      }
    }
  });

  it("lists GRASP's candidates by rank: its stored scores are the same sequence for every mention", () => {
    const planCase = asCase(mammotab);
    expect(rankOnlyScores(planCase, "grasp")).toBe(true);
    const view = candidateView(planCase, planCase.occurrences[0]);
    expect(view.kind).toBe("ranked");
    if (view.kind === "ranked") expect(view.reason).toMatch(/encode only the rank/);
    expect(rankOnlyScores(asCase(money), "refined")).toBe(false);
    // Identical but genuine scores (every “OSCE” mention gets ReFinED's same 0.9987 / 0.0001 / 0) are plotted, not demoted.
    const sameText = asCase(osce);
    expect(rankOnlyScores(sameText, "refined")).toBe(false);
    expect(candidateView(sameText, sameText.occurrences[0]).kind).toBe("scatter");
  });

  it("lists a single candidate (BioDivTab's GPT run) instead of plotting it", () => {
    const planCase = asCase(biodivtab);
    const view = candidateView(planCase, planCase.occurrences[0]);
    expect(view.kind).toBe("ranked");
    if (view.kind === "ranked") expect(view.reason).toBe("a single candidate");
  });
});

describe("CandidateBars", () => {
  const sourceName = (s: string) => (s === "refined" ? "ReFinED" : s);

  it("draws one bar per candidate at its stored score, marks the current link, and pins details on click", async () => {
    const planCase = asCase(money);
    const occurrence = planCase.occurrences.find((o) => o.id === "reddit:comment:dt4guyy:3")!;
    render(<CandidateBars caseData={planCase} occurrence={occurrence} sourceName={sourceName} />);
    const view = candidateView(planCase, occurrence);
    if (view.kind !== "scatter") throw new Error("expected comparable scores");
    const bars = screen.getAllByTestId("candidate-bar");
    // Descending by stored score; values printed as stored (no rescaling).
    expect(bars.map((bar) => Number(bar.getAttribute("data-score")))).toEqual(view.candidates.slice(0, bars.length).map((c) => c.score));
    const current = bars.find((bar) => bar.hasAttribute("data-current"))!;
    expect(current).toHaveAttribute("data-key", labelKey(currentLabel(planCase, occurrence)));
    expect(current).toHaveAccessibleName(/\(Q\d+\): score [\d.e-]+ · rank \d+ of \d+ · the current link/);
    await userEvent.click(bars[1]);
    const detail = screen.getByTestId("candidate-detail");
    expect(detail).toHaveAttribute("data-key", bars[1].getAttribute("data-key")!);
    expect(bars[1]).toHaveAttribute("aria-pressed", "true");
    expect(detail).toHaveTextContent(/score .* · rank \d+ of \d+/);
    expect(within(detail).getByRole("link")).toHaveAttribute("href", expect.stringMatching(/^https:\/\/www\.wikidata\.org\/wiki\/Q\d+$/));
  });

  it("shows the seven leading candidates and the rest on request", async () => {
    const planCase = asCase(money);
    const occurrence = planCase.occurrences.find((o) => { const v = candidateView(planCase, o); return v.kind === "scatter" && v.candidates.length > 7; });
    if (!occurrence) throw new Error("the fixture has a mention with nine candidates")
    render(<CandidateBars caseData={planCase} occurrence={occurrence} sourceName={sourceName} />);
    expect(screen.getAllByTestId("candidate-bar")).toHaveLength(7);
    await userEvent.click(screen.getByTestId("candidates-more"));
    const view = candidateView(planCase, occurrence);
    expect(screen.getAllByTestId("candidate-bar")).toHaveLength(view.kind === "scatter" ? view.candidates.length : 0);
  });
});
