/**
 * Revision 1, Phase 3: review-suggestion coverage and redundancy under one review budget, against random and
 * priority-only selection (no gold, no model). Runs the app's own selectReviewSuggestions / reviewDiagnostics and the
 * field's own defaultGrouping on each R case (evaluation/eurovis/revision1/raw/review_input.json):
 *  - suggested: selectReviewSuggestions(limit k), as View 4 shows them (no refinement shown, nothing inspected);
 *  - priority-only: proposed repairs first, then the rest, in occurrence-id order (actionable priority, no diversity);
 *  - random: the mean of 200 seeded draws of k, proposed repairs first when there are k of them.
 * Coverage: distinct context groups (the field's default grouping) and distinct computed outcomes among the picks;
 * redundancy: near-duplicate pairs (MiniLM top-3 neighbours). Picks are written for the post hoc (gold) error-hit count.
 *
 *   cd frontend && npx vite-node eurovis-capture/review_eval.ts
 */
import { readFileSync, writeFileSync } from "node:fs";
import { defaultGrouping, groupOf } from "../src/governance/model";
import { reviewDiagnostics, selectReviewSuggestions, type Neighbours, type ReviewInput } from "../src/views/petal-graph/consequence/reviewSuggestions";
import type { PlanCase } from "../src/types";

const ROOT = new URL("../../evaluation/eurovis/revision1/", import.meta.url);
type CaseInput = { case: PlanCase; split: string; basis: string | null; neighbours: Record<string, Array<[string, number]>>; occurrences: Array<{ id: string; outcome: string; repair: boolean }> };
const input = JSON.parse(readFileSync(new URL("raw/review_input.json", ROOT), "utf8")) as Record<string, CaseInput>;
const K = 3;
const DRAWS = 200;

function rng(seed: number) { // mulberry32: seeded, reproducible
  return () => { seed |= 0; seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
const sample = <T,>(items: T[], k: number, next: () => number) => { const pool = [...items]; const out: T[] = []; while (out.length < k && pool.length) out.push(pool.splice(Math.floor(next() * pool.length), 1)[0]); return out; };

const results: Record<string, unknown> = {};
for (const [caseId, c] of Object.entries(input)) {
  const grouping = defaultGrouping(c.case);
  const groupOfId = new Map(c.case.occurrences.map((o) => [o.id, groupOf(grouping, o).value]));
  const neighbours: Neighbours = new Map(Object.entries(c.neighbours));
  const review: ReviewInput = { occurrences: c.occurrences.map((o) => ({ ...o, group: groupOfId.get(o.id) ?? "" })), neighbours };
  const outcomeOf = new Map(c.occurrences.map((o) => [o.id, o.outcome]));
  const measure = (ids: string[]) => ({ ...reviewDiagnostics(ids, review), outcomes: new Set(ids.map((id) => outcomeOf.get(id))).size, ids });
  const suggested = selectReviewSuggestions(review, K).map((s) => s.id);
  const byId = [...c.occurrences].sort((a, b) => (a.id < b.id ? -1 : 1));
  const priority = [...byId.filter((o) => o.repair), ...byId.filter((o) => !o.repair)].slice(0, K).map((o) => o.id);
  const repairs = c.occurrences.filter((o) => o.repair).map((o) => o.id);
  const pool = repairs.length >= K ? repairs : c.occurrences.map((o) => o.id);
  const next = rng(20261121 + caseId.length);
  const draws = Array.from({ length: DRAWS }, () => measure(sample(pool, K, next)));
  const mean = (key: "groups" | "nearDuplicatePairs" | "repairs" | "contrasts" | "outcomes") => Math.round((draws.reduce((s, d) => s + d[key], 0) / DRAWS) * 100) / 100;
  results[caseId] = { split: c.split, basis: c.basis, grouping: grouping.label ?? grouping.key ?? String(grouping.feature ?? "documents"),
    population: c.occurrences.length, repairs: repairs.length, groups: new Set(groupOfId.values()).size, outcomes: new Set(outcomeOf.values()).size,
    suggested: measure(suggested), priority_only: measure(priority),
    random_mean: { groups: mean("groups"), outcomes: mean("outcomes"), nearDuplicatePairs: mean("nearDuplicatePairs"), repairs: mean("repairs"), contrasts: mean("contrasts") },
    random_draw_ids: draws.map((d) => d.ids) };
}
writeFileSync(new URL("raw/review_eval.json", ROOT), JSON.stringify(results, null, 1) + "\n");
console.log(Object.entries(results).map(([id, r]) => { const x = r as { suggested: { groups: number; outcomes: number; nearDuplicatePairs: number }; priority_only: { groups: number; outcomes: number; nearDuplicatePairs: number }; random_mean: { groups: number; outcomes: number; nearDuplicatePairs: number } };
  return `${id}: S ${x.suggested.groups}g/${x.suggested.outcomes}o/${x.suggested.nearDuplicatePairs}d | P ${x.priority_only.groups}g/${x.priority_only.outcomes}o/${x.priority_only.nearDuplicatePairs}d | R ${x.random_mean.groups}g/${x.random_mean.outcomes}o/${x.random_mean.nearDuplicatePairs}d`; }).join("\n"));
