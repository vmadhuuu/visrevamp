import { labelKey } from "../../governance/decisionForm";
import type { PlanCase, PlanLabel, PlanOccurrence } from "../../types";

/**
 * View 2's candidate plot: which entities an AI linker considered for one mention, with the scores the
 * dataset STORES for them. Nothing is computed or rescaled here:
 * - the candidates are one source's own list (the AI under review when it has one, else the first source
 *   that carries candidates), so every score on the axis comes from the same model run;
 * - a score is shown on its stored scale (e.g. ReFinED: per-mention model scores in [0, 1] that need not
 *   sum to 1 and are not calibrated probabilities);
 * - when the scores cannot be compared as quantities (a candidate has none, there is a single candidate,
 *   or the source's scores only restate the rank: every mention of the case carries the identical
 *   sequence, as with rank-derived retrieval scores), the candidates are a ranked list instead.
 */

export type ScoredCandidate = { key: string; label: PlanLabel; score: number | null; rank: number };
export type CandidateView =
  | { kind: "scatter"; source: string; candidates: ScoredCandidate[] }
  | { kind: "ranked"; source: string; candidates: ScoredCandidate[]; reason: string }
  | { kind: "none" };

const finite = (value: unknown): value is number => typeof value === "number" && Number.isFinite(value);

/** True when a source's stored candidate scores carry nothing beyond the rank: at least two mentions of the case
 * have three or more scored candidates from it, all such mentions share one identical score sequence, AND that
 * sequence falls by a constant step (a rank turned into a number, e.g. 1.0, 0.92, 0.84 …). Identical genuine
 * scores (the same string in the same kind of context, e.g. every “OSCE”) do not fall by a constant step. */
export function rankOnlyScores(caseData: PlanCase, source: string) {
  const sequences = caseData.occurrences.flatMap((occurrence) => occurrence.predictions
    .filter((prediction) => prediction.source === source && (prediction.candidates?.length ?? 0) >= 3)
    .map((prediction) => (prediction.candidates ?? []).map((candidate) => candidate.score)));
  if (sequences.length < 2 || sequences.some((scores) => !scores.every(finite))) return false;
  const first = JSON.stringify(sequences[0]);
  if (!sequences.every((scores) => JSON.stringify(scores) === first)) return false;
  const steps = (sequences[0] as number[]).slice(1).map((score, index) => (sequences[0][index] as number) - score);
  return steps.every((step) => step > 0 && Math.abs(step - steps[0]) < 1e-6);
}

export function candidateView(caseData: PlanCase, occurrence: PlanOccurrence): CandidateView {
  const withCandidates = occurrence.predictions.filter((prediction) => (prediction.candidates?.length ?? 0) > 0);
  if (!withCandidates.length) return { kind: "none" };
  const prediction = withCandidates.find((item) => item.source === caseData.working_reference) ?? withCandidates[0];
  // One dot per entity: a repeated entity keeps its best stored score and its first rank.
  const byEntity = new Map<string, ScoredCandidate>();
  (prediction.candidates ?? []).forEach((candidate, index) => {
    const label = candidate.label as PlanLabel;
    if (!label) return;
    const key = labelKey(label);
    const score = finite(candidate.score) ? candidate.score : null;
    const seen = byEntity.get(key);
    if (!seen) byEntity.set(key, { key, label, score, rank: index + 1 });
    else if (score !== null && (seen.score === null || score > seen.score)) seen.score = score;
  });
  const listed = [...byEntity.values()];
  const ranked = (reason: string): CandidateView => ({ kind: "ranked", source: prediction.source, candidates: listed.sort((a, b) => a.rank - b.rank), reason });
  if (listed.length < 2) return ranked("a single candidate");
  if (listed.some((candidate) => candidate.score === null)) return ranked("some candidates have no stored score");
  if (rankOnlyScores(caseData, prediction.source)) return ranked("its stored scores repeat the same sequence for every mention, so they encode only the rank");
  return { kind: "scatter", source: prediction.source, candidates: listed.sort((a, b) => b.score! - a.score! || a.rank - b.rank) };
}
