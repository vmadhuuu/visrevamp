import { labelKey } from "../../../governance/decisionForm";
import { evidenceRows } from "../../../governance/model";
import type { PlanCase } from "../../../types";
import { contextMetric, type Point } from "./contextGroups";
import type { OverlayItem } from "./consequenceLayout";
import type { OverlayOutcome } from "./consequenceModel";

/**
 * EXPERIMENTAL: decision-sensitive evidence elicitation. When the shown decisions affect many
 * mentions, pick a few informative ones to look at before saving. "Informative" is measured only by
 * disagreement, never by assumed correctness:
 * - in the planner's outcome (a conflict between decisions, a blocked or unresolved outcome);
 * - between candidates A and B (the two plans give the mention different outcomes);
 * - between the sources and the outcome's resulting label (references and predictions that label it
 *   differently from what it would become);
 * - between context neighbours (its most similar context gets a different outcome: the edge of the
 *   decision's effect).
 * Nothing here marks a mention as an error, and nothing is decided: the reviewer inspects them.
 */

export type ReviewExample = {
  caseId: string;
  score: number;
  reasons: string[];
  contrastWith: string | null;
  /** Other mentions with the same kinds of disagreement in the same context group (represented by this one). */
  similar: string[];
};

/** Each mention's most similar other mention by source context (label-blind; ties by id). */
export function nearestContexts(planCase: PlanCase, items: OverlayItem[], position: (id: string) => Point | null = () => null) {
  const occurrence = new Map(planCase.occurrences.map((item) => [item.id, item]));
  const members = [...items].sort((a, b) => a.caseId.localeCompare(b.caseId));
  const metric = contextMetric(members.map((item) => occurrence.get(item.occurrenceId)!), position);
  const nearest = new Map<string, string>();
  members.forEach((item, i) => {
    let best = -1, bestDistance = Infinity;
    members.forEach((_, j) => {
      if (j === i) return;
      const d = metric.distance(i, j);
      if (d < bestDistance - 1e-12) { best = j; bestDistance = d; }
    });
    if (best >= 0) nearest.set(item.caseId, members[best].caseId);
  });
  return nearest;
}

/** What each source says about each mention, as label keys (references and predictions; the working annotation excluded). */
export function sourceKeys(planCase: PlanCase, items: OverlayItem[]) {
  const occurrence = new Map(planCase.occurrences.map((item) => [item.id, item]));
  return new Map(items.map((item) => {
    const found = occurrence.get(item.occurrenceId);
    const rows = found ? evidenceRows(planCase, found).filter((row) => row.kind !== "working") : [];
    return [item.caseId, rows.map((row) => ({ source: row.source, key: labelKey(row.label) }))] as const;
  }));
}

const signature = (outcome: OverlayOutcome | undefined) => (outcome ? `${outcome.status}|${outcome.towards.join("+")}` : "none");
/** The label a mention would carry under the outcome, or null when nothing is chosen. */
const resultKey = (outcome: OverlayOutcome) =>
  outcome.status === "changed" ? outcome.proposedKey : outcome.status === "retained" || outcome.status === "blocked" ? outcome.currentKey : null;

/**
 * Up to `limit` mentions worth a look under the shown outcomes, or none when the decisions affect
 * fewer than `minAffected` mentions. Greedy, with a penalty for repeating a context group, so the
 * examples contrast different contexts. Deterministic.
 */
export function contrastingExamples({ outcomes, groupOf, sources, nearest, differing = new Set(), surfaceOf = (id) => id, limit = 4, minAffected = 5 }: {
  outcomes: Map<string, OverlayOutcome>;
  groupOf: Map<string, string>;
  sources: Map<string, Array<{ source: string; key: string }>>;
  nearest: Map<string, string>;
  differing?: Set<string>;
  surfaceOf?: (caseId: string) => string;
  limit?: number;
  minAffected?: number;
}): ReviewExample[] {
  const affected = [...outcomes.values()].filter((outcome) => outcome.status !== "retained");
  if (affected.length < minAffected) return [];
  const scored: Array<ReviewExample & { kind: string }> = [];
  for (const outcome of outcomes.values()) {
    const governed = outcome.status !== "retained" || outcome.decidedBy.length > 0;
    if (!governed) continue;
    const reasons: string[] = [];
    const kinds: string[] = [];
    let score = 0;
    if (outcome.status === "conflicting") { score += 3; kinds.push("conflict"); reasons.push("decisions conflict here (planner)"); }
    if (outcome.status === "blocked") { score += 2; kinds.push("blocked"); reasons.push(`a change is blocked (${[...new Set(outcome.blocked.map((block) => block.by.replaceAll("_", " ")))].join(", ")})`); }
    if (outcome.status === "unresolved") { score += 2; kinds.push("unresolved"); reasons.push("the planner leaves it unresolved"); }
    if (differing.has(outcome.caseId)) { score += 1.5; kinds.push("ab"); reasons.push("A and B give it different outcomes"); }
    const result = resultKey(outcome);
    const said = sources.get(outcome.caseId) ?? [];
    if (result && said.length) {
      const against = said.filter((item) => item.key !== result);
      if (against.length) {
        score += 3 * (against.length / said.length);
        kinds.push(`sources:${against.map((item) => item.source).join("+")}`);
        reasons.push(`${against.length} of ${said.length} sources label it differently from the result (${against.map((item) => item.source).join(", ")})`);
      }
    }
    const neighbour = nearest.get(outcome.caseId) ?? null;
    let contrastWith: string | null = null;
    if (neighbour && signature(outcomes.get(neighbour)) !== signature(outcome)) {
      score += 1.5;
      kinds.push("neighbour");
      contrastWith = neighbour;
      reasons.push(`its most similar context ("${surfaceOf(neighbour)}") gets a different outcome`);
    }
    if (score > 0) scored.push({ caseId: outcome.caseId, score, reasons, contrastWith, similar: [], kind: `${groupOf.get(outcome.caseId) ?? ""}|${signature(outcome)}|${kinds.join(",")}` });
  }
  // One representative per kind of disagreement in a context group (the highest scoring), so the
  // examples contrast; it carries the others as "similar".
  const byKind = new Map<string, Array<ReviewExample & { kind: string }>>();
  for (const item of scored) byKind.set(item.kind, [...(byKind.get(item.kind) ?? []), item]);
  const representatives = [...byKind.values()].map((list) => {
    const sorted = [...list].sort((a, b) => b.score - a.score || a.caseId.localeCompare(b.caseId));
    return { ...sorted[0], similar: sorted.slice(1).map((item) => item.caseId) };
  });
  const picked: ReviewExample[] = [];
  const used = new Map<string, number>();
  const left = [...representatives];
  while (picked.length < limit && left.length) {
    left.sort((a, b) => (b.score - (used.get(groupOf.get(b.caseId) ?? "") ?? 0)) - (a.score - (used.get(groupOf.get(a.caseId) ?? "") ?? 0)) || a.caseId.localeCompare(b.caseId));
    const next = left.shift()!;
    picked.push({ caseId: next.caseId, score: next.score, reasons: next.reasons, contrastWith: next.contrastWith, similar: next.similar });
    const group = groupOf.get(next.caseId) ?? "";
    used.set(group, (used.get(group) ?? 0) + 1);
  }
  return picked;
}
