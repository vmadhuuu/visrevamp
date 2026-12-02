// ── reviewSuggestions.ts ──────────────────────────────────────────────────────────────────────
/**
 * Boundary-aware contrastive review (decision 297): up to three occurrences worth a look before a bulk repair is
 * authorized. Not a prediction of which annotations are wrong: each suggestion names a reason a human might learn
 * something about the repair's boundary there.
 *
 *  - contrast: contextually similar occurrences with different computed outcomes (proposed target, applicability or
 *    planner outcome), after contrastive acquisition (Margatina et al., EMNLP 2021): similar inputs, divergent
 *    outputs. The suggestion carries its contrasting partner.
 *  - boundary: when an A/B refinement is shown, an occurrence it changes that the reviewer has not inspected, repair
 *    changes before scope-only ones (Nemo, Hsieh et al., PVLDB 2022, steers review towards what a rule change affects).
 *  - diversity: a proposed repair from a context group nothing selected, inspected or confirmed covers yet, the most
 *    central of its group (coverage-based selection, Gupta et al., EMNLP 2023).
 *
 * Pure and deterministic: a greedy, diversity-aware pass in a fixed priority order with ties broken by occurrence id;
 * no thresholds on scores, no training, no model call. Similarity is the caller's: MiniLM neighbours from the context
 * map, or an explicitly labelled wording fallback; with neither, no contrast is offered. It reads computed outcomes,
 * groups and the reviewer's own history only, never references or gold labels. Fewer than three meaningful
 * suggestions yield fewer; none yields none.
 */

export type ReviewKind = "contrast" | "boundary" | "diversity";

export type ReviewOccurrence = {
  id: string;
  /** Its context group (the field's petals: metadata or similar context), never an outcome. */
  group: string;
  /** Its computed outcome as one categorical key: planner outcome, proposed target, applicability, contextual reading. */
  outcome: string;
  /** The plan proposes to repair it (the "Challenge repair" action applies). */
  repair: boolean;
};

/** Each occurrence's most similar occurrences in the population, most similar first (ties by id). */
export type Neighbours = Map<string, Array<[string, number]>>;

export type ReviewInput = {
  occurrences: ReviewOccurrence[];
  neighbours: Neighbours | null;
  /** The refinement shown as B: the occurrences it changes, repair changes apart from scope-only ones. */
  changed?: Array<{ id: string; tier: "repair" | "scope" }>;
  challenged?: string[];
  /** Occurrences the reviewer already opened. */
  inspected?: string[];
  /** Human-confirmed examples (never suggested themselves; one may be a contrast's partner). */
  confirmed?: string[];
};

export type ReviewSuggestion = {
  id: string;
  kind: ReviewKind;
  reason: string;
  /** contrast: the similar occurrence with a different outcome. */
  partner?: string;
  /** boundary: whether the refinement changes its repair or only its scope. */
  tier?: "repair" | "scope";
  group: string;
};

export const REVIEW_REASON = {
  contrast: "Similar context, different outcome",
  boundary: "Affected by refinement",
  boundaryScope: "Affected by refinement (scope only)",
  diversity: "Different context",
} as const;

/** How many neighbours count as "similar" for a contrast, and as a near-duplicate of a selection (ranks, not scores). */
const CONTRAST_RANK = 5;
const DUPLICATE_RANK = 3;

const byId = (a: string, b: string) => (a < b ? -1 : a > b ? 1 : 0);

export function selectReviewSuggestions(input: ReviewInput, limit = 3): ReviewSuggestion[] {
  const of = new Map(input.occurrences.map((o) => [o.id, o]));
  const neighbours = input.neighbours ?? new Map<string, Array<[string, number]>>();
  const top = (id: string, n: number) => (neighbours.get(id) ?? []).filter(([other]) => of.has(other)).slice(0, n).map(([other]) => other);
  const nearDuplicate = (a: string, b: string) => top(a, DUPLICATE_RANK).includes(b) || top(b, DUPLICATE_RANK).includes(a);
  const seen = new Set([...(input.inspected ?? []), ...(input.challenged ?? [])]);
  const confirmed = new Set(input.confirmed ?? []);
  const selectable = (id: string) => of.has(id) && !seen.has(id) && !confirmed.has(id);

  // Contrast candidates: each unordered pair of similar occurrences whose outcomes differ, once.
  type Candidate = ReviewSuggestion & { order: Array<number | string> };
  const contrast: Candidate[] = [];
  const pairs = new Set<string>();
  for (const o of [...input.occurrences].sort((a, b) => byId(a.id, b.id))) {
    (neighbours.get(o.id) ?? []).filter(([other]) => of.has(other)).slice(0, CONTRAST_RANK).forEach(([otherId, similarity], rank) => {
      const other = of.get(otherId)!;
      if (other.outcome === o.outcome) return;
      const key = [o.id, otherId].sort(byId).join("|");
      if (pairs.has(key)) return;
      pairs.add(key);
      // The suggested member is the proposed repair (the boundary of a bulk repair); the other is its partner.
      const [chosen, partner] = o.repair || !other.repair ? [o, other] : [other, o];
      if (!selectable(chosen.id)) return; // its partner may be inspected or confirmed: that is the contrast
      const shape = chosen.repair && !partner.repair ? 0 : chosen.repair && partner.repair ? 1 : 2; // across the repair's edge first
      contrast.push({ id: chosen.id, kind: "contrast", reason: REVIEW_REASON.contrast, partner: partner.id, group: chosen.group,
        order: [shape, rank, -similarity, chosen.id, partner.id] });
    });
  }
  // Boundary candidates: what the shown refinement changes beyond the challenge, unseen ones only.
  const boundary: Candidate[] = (input.changed ?? []).filter((c) => selectable(c.id)).map((c) => ({
    id: c.id, kind: "boundary", reason: c.tier === "repair" ? REVIEW_REASON.boundary : REVIEW_REASON.boundaryScope, tier: c.tier,
    group: of.get(c.id)!.group, order: [c.tier === "repair" ? 0 : 1, c.id] }));
  // Diversity candidates: the most central proposed repair of each group (most same-group neighbours, then their similarity).
  const groupSize = new Map<string, number>();
  for (const o of input.occurrences) if (o.repair) groupSize.set(o.group, (groupSize.get(o.group) ?? 0) + 1);
  const diversity: Candidate[] = input.occurrences.filter((o) => o.repair && selectable(o.id)).map((o) => {
    const near = (neighbours.get(o.id) ?? []).filter(([other]) => of.get(other)?.group === o.group);
    return { id: o.id, kind: "diversity", reason: REVIEW_REASON.diversity, group: o.group,
      order: [-(groupSize.get(o.group) ?? 0), o.group, -near.length, -near.reduce((sum, [, s]) => sum + s, 0), o.id] };
  });
  const sort = (list: Candidate[]) => list.sort((a, b) => {
    for (let i = 0; i < Math.max(a.order.length, b.order.length); i += 1) {
      const x = a.order[i], y = b.order[i];
      if (x === y) continue;
      return typeof x === "number" && typeof y === "number" ? x - y : byId(String(x), String(y));
    }
    return 0;
  });
  const lists: Record<ReviewKind, Candidate[]> = { contrast: sort(contrast), boundary: sort(boundary), diversity: sort(diversity) };
  const priority: ReviewKind[] = boundary.length ? ["boundary", "contrast", "diversity"] : ["contrast", "diversity"];

  // Greedy, diversity-aware: each pick is new, not a near-duplicate of a pick (or its partner), and a "different
  // context" pick opens a group nothing selected, inspected or confirmed covers.
  const picked: ReviewSuggestion[] = [];
  const used = new Set<string>();
  const covered = new Set([...seen, ...confirmed].flatMap((id) => (of.has(id) ? [of.get(id)!.group] : [])));
  const valid = (c: Candidate) => !used.has(c.id) && !(c.partner && used.has(c.partner))
    && ![...used].some((u) => nearDuplicate(u, c.id) && u !== c.partner) && (c.kind !== "diversity" || !covered.has(c.group));
  // Actionable first (decision 298): when the plan proposes repairs, a suggestion the reviewer can challenge (a proposed
  // repair, a repair the refinement changes) is taken before one they can only look at; the others still fill what is left.
  const proposing = input.occurrences.some((o) => o.repair);
  const actionable = (c: Candidate) => (c.kind === "boundary" ? c.tier === "repair" : c.kind === "contrast" ? Boolean(of.get(c.id)?.repair) : true);
  const take = (kind: ReviewKind, onlyActionable = false) => {
    const options = lists[kind].filter((c) => valid(c) && (!onlyActionable || actionable(c)));
    // Within the best tier (repair before scope; across the repair's edge first), an uncovered group first.
    const choice = options.find((c) => c.order[0] === options[0]?.order[0] && !covered.has(c.group)) ?? options[0];
    if (!choice) return false;
    picked.push({ id: choice.id, kind: choice.kind, reason: choice.reason, group: choice.group,
      ...(choice.partner ? { partner: choice.partner } : {}), ...(choice.tier ? { tier: choice.tier } : {}) });
    used.add(choice.id);
    if (choice.partner) used.add(choice.partner);
    covered.add(choice.group);
    return true;
  };
  for (const strict of proposing ? [true, false] : [false]) {
    for (const kind of priority) if (picked.length < limit) take(kind, strict);
    let progress = true;
    while (picked.length < limit && progress) {
      progress = false;
      for (const kind of priority) if (picked.length < limit && take(kind, strict)) progress = true;
    }
  }
  return picked;
}

/**
 * Wording neighbours, for a dataset without verified embeddings: the field's own context distance (token Jaccard over
 * each occurrence's context), most similar first, ties by id. Explicitly a fallback; callers label it.
 */
export function wordingNeighbours(texts: Map<string, string>, distance: (a: string, b: string) => number, k = 8): Neighbours {
  const ids = [...texts.keys()].sort(byId);
  const result: Neighbours = new Map();
  for (const id of ids) {
    const scored = ids.filter((other) => other !== id).map((other) => [other, Math.round((1 - distance(texts.get(id)!, texts.get(other)!)) * 1e4) / 1e4] as [string, number]);
    scored.sort((a, b) => b[1] - a[1] || byId(a[0], b[0]));
    result.set(id, scored.slice(0, k));
  }
  return result;
}

/** A small diagnostic of a selection (not accuracy): distinct groups covered, near-duplicate pairs, consequential picks. */
export function reviewDiagnostics(ids: string[], input: ReviewInput) {
  const of = new Map(input.occurrences.map((o) => [o.id, o]));
  const top = (id: string) => (input.neighbours?.get(id) ?? []).slice(0, DUPLICATE_RANK).map(([other]) => other);
  let duplicates = 0;
  for (let i = 0; i < ids.length; i += 1) for (let j = i + 1; j < ids.length; j += 1) if (top(ids[i]).includes(ids[j]) || top(ids[j]).includes(ids[i])) duplicates += 1;
  return { count: ids.length, groups: new Set(ids.map((id) => of.get(id)?.group)).size, nearDuplicatePairs: duplicates,
    repairs: ids.filter((id) => of.get(id)?.repair).length,
    contrasts: ids.filter((id) => (input.neighbours?.get(id) ?? []).slice(0, CONTRAST_RANK).some(([other]) => of.has(other) && of.get(other)!.outcome !== of.get(id)!.outcome)).length };
}
