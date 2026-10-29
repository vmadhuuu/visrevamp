import type { RuntimeCandidate, RuntimeEntity } from "../../../types";

export type CandidateSignalMetric = {
  key: "ranker_score" | "retrieval_score" | "semantic_similarity" | "model_score";
  label: string;
  shortLabel: string;
  explanation: string;
};

export type CandidateSignalRow = {
  candidate: RuntimeCandidate;
  rank: number;
  score: number | null;
  isCurrent: boolean;
};

export type CandidateSignalModel = {
  metric: CandidateSignalMetric | null;
  rows: CandidateSignalRow[];
  scoredCount: number;
  leadGap: number | null;
};

const metrics: CandidateSignalMetric[] = [
  {
    key: "ranker_score",
    label: "Lexical ranker score",
    shortLabel: "Lexical score",
    explanation: "Stored label/alias matching signal; it is not calibrated confidence.",
  },
  {
    key: "retrieval_score",
    label: "Retrieval score",
    shortLabel: "Retrieval",
    explanation: "Stored search-retrieval signal; it ranks candidates but does not establish correctness.",
  },
  {
    key: "semantic_similarity",
    label: "Semantic similarity",
    shortLabel: "Similarity",
    explanation: "Stored semantic similarity; it is evidence for comparison, not calibrated confidence.",
  },
  {
    key: "model_score",
    label: "Model score",
    shortLabel: "Model score",
    explanation: "Stored model-ranking signal; it is not calibrated confidence.",
  },
];

function entityId(entity: RuntimeCandidate | RuntimeEntity) {
  return entity.uri || entity.entity_id;
}

function finiteUnitScore(candidate: RuntimeCandidate, key: CandidateSignalMetric["key"]) {
  const direct = (candidate as unknown as Record<string, unknown>)[key];
  const saved = candidate.evidence?.[key] ?? direct;
  const value = typeof saved === "number" ? saved : typeof saved === "string" && saved.trim() ? Number(saved) : NaN;
  return Number.isFinite(value) && value >= 0 && value <= 1 ? value : null;
}

function savedRank(candidate: RuntimeCandidate, fallback: number) {
  const value = candidate.evidence?.retrieval_rank;
  const rank = typeof value === "number" ? value : typeof value === "string" ? Number(value) : NaN;
  return Number.isInteger(rank) && rank > 0 ? rank : fallback;
}

export function buildCandidateSignalModel(
  candidates: RuntimeCandidate[],
  current: RuntimeEntity | null | undefined,
): CandidateSignalModel {
  const currentId = current ? entityId(current) : "";
  const metric = metrics
    .map((item, priority) => ({
      item,
      priority,
      coverage: candidates.filter((candidate) => finiteUnitScore(candidate, item.key) !== null).length,
    }))
    .filter((item) => item.coverage > 0)
    .sort((left, right) => right.coverage - left.coverage || left.priority - right.priority)[0]?.item ?? null;

  const rows = candidates
    .map((candidate, index) => ({
      candidate,
      rank: savedRank(candidate, index + 1),
      score: metric ? finiteUnitScore(candidate, metric.key) : null,
      isCurrent: Boolean(currentId) && entityId(candidate) === currentId,
      sourceIndex: index,
    }))
    .sort((left, right) => left.rank - right.rank || left.sourceIndex - right.sourceIndex)
    .map(({ candidate, rank, score, isCurrent }) => ({ candidate, rank, score, isCurrent }));
  const scores = rows
    .map((row) => row.score)
    .filter((score): score is number => score !== null)
    .sort((left, right) => right - left);

  return {
    metric,
    rows,
    scoredCount: scores.length,
    leadGap: scores.length > 1 ? scores[0] - scores[1] : null,
  };
}
