import { describe, expect, it } from "vitest";
import type { RuntimeCandidate } from "../../../types";
import { buildCandidateSignalModel } from "./candidateSignals";

function candidate(id: string, evidence: Record<string, unknown>): RuntimeCandidate {
  return { entity_id: id, uri: `kg:${id}`, label: id, kg_source: "Wikidata", aliases: [], types: [], evidence };
}

describe("candidate signal model", () => {
  it("uses the best-covered stored metric and preserves persisted retrieval rank", () => {
    const model = buildCandidateSignalModel([
      candidate("second", { retrieval_rank: 2, retrieval_score: 0.82 }),
      candidate("first", { retrieval_rank: 1, retrieval_score: 0.94 }),
      candidate("third", { retrieval_rank: 3 }),
    ], { entity_id: "first", uri: "kg:first", label: "first", kg_source: "Wikidata" });

    expect(model.metric?.key).toBe("retrieval_score");
    expect(model.rows.map((row) => row.candidate.entity_id)).toEqual(["first", "second", "third"]);
    expect(model.rows[0].isCurrent).toBe(true);
    expect(model.scoredCount).toBe(2);
    expect(model.leadGap).toBeCloseTo(0.12);
  });

  it("shows rank-only evidence instead of inventing scores", () => {
    const model = buildCandidateSignalModel([
      candidate("one", { retrieval_rank: 1 }),
      candidate("two", {}),
    ], null);

    expect(model.metric).toBeNull();
    expect(model.rows.map((row) => row.score)).toEqual([null, null]);
    expect(model.leadGap).toBeNull();
  });

  it("rejects non-unit values rather than silently normalizing incomparable scores", () => {
    const model = buildCandidateSignalModel([
      candidate("one", { retrieval_score: 8.4 }),
      candidate("two", { retrieval_score: "unknown" }),
    ], null);

    expect(model.metric).toBeNull();
    expect(model.scoredCount).toBe(0);
  });
});
