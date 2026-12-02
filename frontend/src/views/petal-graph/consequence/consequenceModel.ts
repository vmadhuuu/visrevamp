import { useQuery } from "@tanstack/react-query";
import { labelKey, labelText } from "../../../governance/decisionForm";
import { currentLabel, DOCUMENT_GROUPING, groupOf as groupOfGrouping, MAX_PETALS, evidenceRows } from "../../../governance/model";
import type { OutcomeStatus, PlanBlock, PlanCase, PlanLabel, PlanOutcome, RepairPlan, AnnotationCase, BoundaryInference, BoundaryInferenceNode, PlanOccurrence, WhatIfDiff, ChallengeOption, Predicate } from "../../../types";
import { describePredicate } from "../../../governance/interpretation";
import { CONTAINER_LABELS, contextText } from "../../../governance/medium";
import { computeFieldLayout, layoutGroupLabels, contextRegions, pathDistance, type ContextRow } from "../petalGraph";
import { useGovernance } from "../../../governance/context";
import { governanceKey } from "../../../governance/useReferenceGovernance";
import { referencePlanApi } from "../../../services/referencePlanApi";

// ── consequenceModel.ts ───────────────────────────────────────────────────────────────────────
/**
 * View 4 consequence overlay: the data contract between the reference planner's plans and the
 * radial field. Pure. Nothing here reads a reference as truth; "current" is the working annotation.
 *
 * Encoding (see docs/reference-planner/consequence-overlay.md):
 * - core  = the current working annotation's target (identity colour, letter key on zoom);
 * - ring  = the planned outcome status (colour + stroke pattern, never colour alone);
 * - chips = where the outcome would go: one chip for a change, one per competing target for a
 *           conflict;
 * - halo  = in comparison mode, the outcome differs between candidate A and candidate B.
 */

/** Target identity hues: validated categorical slots (dataviz validator, light surface) that avoid
 * the blue / green / amber / grey of the outcome statuses. A fifth target and beyond fold into
 * "other"; identity is always also given by the letter key and the legend text. */
export const TARGET_HUES = ["#6250d6", "#eb6834", "#1baf7a", "#e87ba4"] as const;
export const OTHER_TARGET = "#a9a8a1";

export type OverlayTarget = { key: string; letter: string; text: string; color: string; kind: PlanLabel["kind"] };

/**
 * The target legend for a case, from the case's own labels (every reference and prediction) in
 * occurrence order. It never depends on a plan, so candidate A and candidate B colour the same
 * entity the same way, and a decision cannot repaint the field.
 */
export function targetLegend(planCase: PlanCase, extra: PlanLabel[] = []): Map<string, OverlayTarget> {
  const seen = new Map<string, PlanLabel>();
  const add = (label: PlanLabel | null | undefined) => {
    const key = labelKey(label);
    if (label && !seen.has(key)) seen.set(key, label);
  };
  for (const occurrence of planCase.occurrences) {
    add(currentLabel(planCase, occurrence));
    Object.keys(planCase.references).sort().forEach((name) => add(occurrence.references[name]));
    occurrence.predictions.forEach((prediction) => add(prediction.label));
  }
  extra.forEach(add);
  const legend = new Map<string, OverlayTarget>();
  let slot = 0;
  for (const [key, label] of seen) {
    const entity = label.kind === "entity";
    const color = !entity ? "#ffffff" : slot < TARGET_HUES.length ? TARGET_HUES[slot] : OTHER_TARGET;
    legend.set(key, { key, letter: entity ? String.fromCharCode(65 + Math.min(slot, 25)) : label.kind === "nil" ? "∅" : "?", text: labelText(label), color, kind: label.kind });
    if (entity) slot += 1;
  }
  return legend;
}

export type OverlayOutcome = {
  caseId: string;
  occurrenceId: string;
  status: OutcomeStatus;
  currentKey: string;
  proposedKey: string | null;
  /** Targets the outcome points to: the proposal of a change, every competing proposal of a conflict. */
  towards: string[];
  reason: string;
  decidedBy: string[];
  blocked: PlanBlock[];
  conflicting: PlanOutcome["conflicting"];
  /** Sources (references, predictions) that disagree with the working annotation. */
  disputedBy: string[];
};

/** The single entity that would remain after the shown plan. Conflicts and unresolved outcomes
 * have no single proposed destination; they must stay outside the after-entity totals. */
export function effectiveTargetKey(outcome: OverlayOutcome): string | null {
  if (outcome.status === "changed") return outcome.proposedKey;
  if (outcome.status === "retained" || outcome.status === "blocked") return outcome.currentKey;
  return null;
}

/** Plan outcomes keyed by workspace case id (bridged regions map occurrence -> case 1:1). */
export function overlayOutcomes(plan: RepairPlan | undefined, caseIdOf: (occurrenceId: string) => string | null) {
  const out = new Map<string, OverlayOutcome>();
  for (const outcome of plan?.outcomes ?? []) {
    const caseId = caseIdOf(outcome.occurrence_id);
    if (!caseId) continue;
    const towards = outcome.status === "conflicting"
      ? [...new Set(outcome.conflicting.map((item) => labelKey(item.proposed)))]
      : outcome.status === "changed" && outcome.proposed ? [labelKey(outcome.proposed)] : [];
    out.set(caseId, {
      caseId,
      occurrenceId: outcome.occurrence_id,
      status: outcome.status,
      currentKey: labelKey(outcome.current),
      proposedKey: outcome.proposed ? labelKey(outcome.proposed) : null,
      towards,
      reason: outcome.reason,
      decidedBy: outcome.decided_by,
      blocked: outcome.blocked,
      conflicting: outcome.conflicting,
      disputedBy: Object.keys(outcome.dispute).sort(),
    });
  }
  return out;
}

export type OutcomeDiff = {
  caseId: string;
  occurrenceId: string;
  a: OverlayOutcome | null;
  b: OverlayOutcome | null;
  change: "status" | "target" | "status+target";
  /** The technical account: each side's status, target and responsible decisions. */
  why: string;
  /** The same in plain words, for the hover card ("A keeps South Africa · B changes it to United Kingdom"). */
  plain: string;
};

/** What a plan does to one mention, in plain words: "keeps South Africa", "changes it to United Kingdom". */
export function plainOutcome(outcome: OverlayOutcome | null, targetText: (key: string | null) => string): string {
  if (!outcome) return "does not cover it";
  const name = (key: string | null) => targetText(key).replace(/ \(Q\d+\)$/, "");
  switch (outcome.status) {
    case "changed": return `changes it to ${name(outcome.proposedKey)}`;
    case "retained": return `keeps ${name(outcome.currentKey)}`;
    case "blocked": return `would change it, but a rule stops that, so it keeps ${name(outcome.currentKey)}`;
    case "conflicting": return `has decisions that disagree (${outcome.towards.map(name).join(" or ")})`;
    case "unresolved": return "leaves it unresolved";
  }
}

const sameTarget = (a: OverlayOutcome, b: OverlayOutcome) => a.proposedKey === b.proposedKey && a.towards.join("|") === b.towards.join("|");

/**
 * Occurrences whose outcome differs between candidate A and candidate B, with why: each side's
 * status, target and responsible decisions. Positions are not involved; only outcomes compare.
 */
export function compareOutcomes(a: Map<string, OverlayOutcome>, b: Map<string, OverlayOutcome>, targetText: (key: string | null) => string): OutcomeDiff[] {
  const ids = [...new Set([...a.keys(), ...b.keys()])].sort();
  const side = (name: string, outcome: OverlayOutcome | null) => {
    if (!outcome) return `${name}: no outcome`;
    const target = outcome.status === "conflicting"
      ? outcome.towards.map(targetText).join(" vs ")
      : outcome.status === "changed" ? targetText(outcome.proposedKey) : targetText(outcome.currentKey);
    const by = outcome.status === "blocked"
      ? outcome.blocked.map((block) => `${block.decision_id} stopped by ${block.by.replaceAll("_", " ")}`).join("; ")
      : outcome.status === "conflicting" ? outcome.conflicting.map((item) => item.decision_id).join(" vs ") : outcome.decidedBy.join(", ");
    return `${name}: ${outcome.status} → ${target}${by ? ` (${by})` : ""}`;
  };
  const diffs: OutcomeDiff[] = [];
  for (const caseId of ids) {
    const x = a.get(caseId) ?? null, y = b.get(caseId) ?? null;
    const statusDiffers = (x?.status ?? null) !== (y?.status ?? null);
    const targetDiffers = x && y ? !sameTarget(x, y) : x !== y;
    if (!statusDiffers && !targetDiffers) continue;
    diffs.push({
      caseId,
      occurrenceId: (x ?? y)!.occurrenceId,
      a: x,
      b: y,
      change: statusDiffers && targetDiffers ? "status+target" : statusDiffers ? "status" : "target",
      why: `${side("A", x)} · ${side("B", y)}`,
      plain: `A ${plainOutcome(x, targetText)} · B ${plainOutcome(y, targetText)}`,
    });
  }
  return diffs;
}

/** Per-petal counts of outcomes and of A/B differences, for the petal summary arcs. */
export function groupSummary(groupOf: Map<string, string>, outcomes: Map<string, OverlayOutcome>, diffs: OutcomeDiff[] = []) {
  const summary = new Map<string, { total: number; differs: number } & Record<OutcomeStatus, number>>();
  const differing = new Set(diffs.map((diff) => diff.caseId));
  for (const [caseId, group] of groupOf) {
    const row = summary.get(group) ?? { total: 0, differs: 0, changed: 0, retained: 0, blocked: 0, conflicting: 0, unresolved: 0 };
    row.total += 1;
    const outcome = outcomes.get(caseId);
    if (outcome) row[outcome.status] += 1;
    if (differing.has(caseId)) row.differs += 1;
    summary.set(group, row);
  }
  return summary;
}

/** Per petal: outcome statuses and the targets mentions would carry after the plan (for the petal bands). */
export function petalDistribution(members: string[], outcomes: Map<string, OverlayOutcome>) {
  const status: Record<OutcomeStatus, number> = { changed: 0, retained: 0, blocked: 0, conflicting: 0, unresolved: 0 };
  const targets = new Map<string, number>();
  for (const id of members) {
    const outcome = outcomes.get(id);
    if (!outcome) continue;
    status[outcome.status] += 1;
    const after = outcome.status === "changed" ? outcome.proposedKey : outcome.status === "retained" || outcome.status === "blocked" ? outcome.currentKey : null;
    const key = after ?? "undecided";
    targets.set(key, (targets.get(key) ?? 0) + 1);
  }
  return { status, targets: [...targets.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])) };
}

/** Current (working) labels among some mentions, most frequent first: the interpretation mix. */
export function entityDistribution(members: string[], outcomes: Map<string, OverlayOutcome>) {
  const counts = new Map<string, number>();
  for (const id of members) {
    const outcome = outcomes.get(id);
    if (outcome) counts.set(outcome.currentKey, (counts.get(outcome.currentKey) ?? 0) + 1);
  }
  return [...counts.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
}

/**
 * Where a set of decisions applies in a plan: the union of their scopes' `in` members, as case ids.
 * Read only from the planner's exact `scope_members`; null when the plan does not report them, so
 * applicability is never guessed from outcomes (an in-scope decision may change nothing).
 */
export function appliesIn(plan: RepairPlan | undefined, decisionIds: Iterable<string>, caseIdOf: (occurrenceId: string) => string | null): Set<string> | null {
  if (!plan?.scope_members) return null;
  const out = new Set<string>();
  for (const id of decisionIds) for (const occurrenceId of plan.scope_members[id]?.in ?? []) {
    const caseId = caseIdOf(occurrenceId);
    if (caseId) out.add(caseId);
  }
  return out;
}

export type OverlapPart = "aOnly" | "both" | "bOnly" | "neither";
export const OVERLAP_PARTS: OverlapPart[] = ["aOnly", "both", "bOnly", "neither"];

/** The four-part split of mentions by applicability of A and B. Overlap is not conflict. */
export function overlapParts(ids: string[], a: Set<string>, b: Set<string>): Record<OverlapPart, string[]> {
  const parts: Record<OverlapPart, string[]> = { aOnly: [], both: [], bOnly: [], neither: [] };
  for (const id of ids) parts[a.has(id) ? (b.has(id) ? "both" : "aOnly") : b.has(id) ? "bOnly" : "neither"].push(id);
  return parts;
}

/** One sentence for an outcome: status, target and what decided, blocked or competed. */
export function explainOutcome(outcome: OverlayOutcome | null | undefined, text: (key: string | null) => string, decisionText: (id: string) => string) {
  if (!outcome) return "no outcome";
  const by = outcome.decidedBy.length ? ` by ${outcome.decidedBy.map(decisionText).join("; ")}` : "";
  if (outcome.status === "changed") return `changes to ${text(outcome.proposedKey)}${by}`;
  if (outcome.status === "conflicting") return `conflict: ${outcome.conflicting.map((item) => `${decisionText(item.decision_id)} wants ${text(item.proposed ? labelKey(item.proposed) : null)}`).join(" vs ")}`;
  if (outcome.status === "blocked") return `keeps ${text(outcome.currentKey)}; ${outcome.blocked.map((block) => `${decisionText(block.decision_id)} would assign ${text(labelKey(block.would_assign))}, stopped by ${block.by.replaceAll("_", " ")}`).join("; ")}`;
  if (outcome.status === "unresolved") return `unresolved: ${outcome.reason}`;
  return outcome.decidedBy.length ? `keeps ${text(outcome.currentKey)}${by}` : `keeps ${text(outcome.currentKey)} (no decision applies)`;
}

// ── consequenceLayout.ts ──────────────────────────────────────────────────────────────────────

/**
 * Geometry for View 4's Consequences mode: the original evidence field itself. The same layout
 * engine as Boundary mode (`computeFieldLayout`, radial: context petals as sectors, each mention at
 * its distance from the pole, the 160-tick collision pass, fitted to the frame), the same petal
 * regions (`contextRegions`) and the same group labels (`layoutGroupLabels`).
 *
 * Only the inputs differ, and they are label-free and decision-free: the pole is the population's
 * most typical context (its context medoid), a mention's distance is −ln of its context similarity
 * to that mention (MiniLM context map when the dataset has one, word overlap otherwise), and petals
 * are the context groups. No plan, reference label, prediction, outcome, applicability or selection
 * is an input, so the default state, a draft, candidates A and B and any selection share one layout.
 */

export type OverlayItem = {
  caseId: string; occurrenceId: string; group: string; groupLabel: string; distance: number;
  /** Proposed-entity layout while A and B are compared: the occurrence's group under the OTHER candidate. */
  origin?: string; originLabel?: string;
  /** Its origin's place among its petal's origins (largest first), so each origin is one contiguous band. */
  rank?: number;
};

/** An occurrence's group in the Proposed-entity layout: its effective destination in a planner result.
 * A conflict or unresolved outcome has no single destination and gets its own status group. */
export function entityGroupOf(outcome: OverlayOutcome | undefined, targets: Map<string, OverlayTarget>): { group: string; label: string } {
  if (!outcome || outcome.status === "unresolved") return { group: "status:unresolved", label: "Unresolved · no proposed target" };
  if (outcome.status === "conflicting") return { group: "status:conflicting", label: "Conflicting targets" };
  const key = effectiveTargetKey(outcome);
  if (!key) return { group: "status:unresolved", label: "Unresolved · no proposed target" };
  const target = targets.get(key);
  return { group: `target:${key}`, label: target?.kind === "nil" ? "NIL · no entity" : target?.text ?? key };
}

/** Re-group the same stable occurrences by their effective destination in the shown planner result.
 * With `other` (the candidate not shown), each occurrence also carries where it goes under that
 * candidate, and its petal orders those origins as contiguous bands (largest first, ties by key):
 * deterministic, read only from the two planner results. */
export function proposedEntityItems(items: OverlayItem[], outcomes: Map<string, OverlayOutcome>, targets: Map<string, OverlayTarget>, other?: Map<string, OverlayOutcome>): OverlayItem[] {
  const grouped = items.map((item) => { const { group, label } = entityGroupOf(outcomes.get(item.caseId), targets); return { ...item, group, groupLabel: label }; });
  if (!other) return grouped;
  const withOrigin = grouped.map((item) => { const { group, label } = entityGroupOf(other.get(item.caseId), targets); return { ...item, origin: group, originLabel: label }; });
  const sizes = new Map<string, number>();
  for (const item of withOrigin) sizes.set(`${item.group}|${item.origin}`, (sizes.get(`${item.group}|${item.origin}`) ?? 0) + 1);
  const ranks = new Map<string, number>();
  for (const group of new Set(withOrigin.map((item) => item.group))) {
    const origins = [...new Set(withOrigin.filter((item) => item.group === group).map((item) => item.origin))]
      .sort((x, y) => (sizes.get(`${group}|${y}`) ?? 0) - (sizes.get(`${group}|${x}`) ?? 0) || x.localeCompare(y));
    origins.forEach((origin, index) => ranks.set(`${group}|${origin}`, index));
  }
  return withOrigin.map((item) => ({ ...item, rank: ranks.get(`${item.group}|${item.origin}`) }));
}

/** A petal's origin bands, in its angular order: [origin key, label, member ids]. */
export function originBands(memberIds: string[], originOf: Map<string, { origin?: string; originLabel?: string }>) {
  const bands: Array<{ origin: string; label: string; ids: string[] }> = [];
  for (const id of memberIds) {
    const { origin = "", originLabel = "" } = originOf.get(id) ?? {};
    const last = bands[bands.length - 1];
    if (last && last.origin === origin) last.ids.push(id);
    else bands.push({ origin, label: originLabel, ids: [id] });
  }
  return bands;
}

/** One item per bridged case, grouped by `groupFor` (default: source document), ranked within its group. */
export function overlayItems(
  planCase: PlanCase,
  cases: AnnotationCase[],
  groupFor: (occurrence: PlanOccurrence) => { value: string; label: string } = (occurrence) => groupOfGrouping(DOCUMENT_GROUPING, occurrence),
  groupingLabel = DOCUMENT_GROUPING.label,
  position: (id: string) => Point | null = () => null,
): OverlayItem[] {
  const occurrence = new Map(planCase.occurrences.map((item) => [item.id, item]));
  const items: OverlayItem[] = cases.flatMap((item) => {
    const id = typeof item.dataset_metadata?.occurrence_id === "string" ? item.dataset_metadata.occurrence_id : null;
    const source = id ? occurrence.get(id) : undefined;
    if (!id || !source) return [];
    const group = groupFor(source);
    return [{ caseId: item.annotation_id, occurrenceId: id, group: group.value, groupLabel: group.label, distance: 0 }];
  });
  const folded = foldGroups(items, groupingLabel);
  // Typicality within the (folded) group: 0 for its medoid, up to 1 for its least typical mention.
  const byGroup = new Map<string, OverlayItem[]>();
  for (const item of folded) byGroup.set(item.group, [...(byGroup.get(item.group) ?? []), item]);
  for (const members of byGroup.values()) {
    members.sort((a, b) => a.occurrenceId.localeCompare(b.occurrenceId));
    const metric = contextMetric(members.map((member) => occurrence.get(member.occurrenceId)!), position);
    const centre = medoid(members.map((_, i) => i), metric.distance);
    const raw = members.map((_, i) => metric.distance(i, centre));
    const top = Math.max(...raw, 1e-9);
    members.forEach((member, i) => { member.distance = raw[i] / top; });
  }
  return folded;
}

/**
 * Petals worth drawing: tiny groups (one mention; two in a population of 20 or more) fold together
 * when there are several of them (a petal of one says little), and beyond MAX_PETALS - 1 groups
 * the smallest fold into one "other" petal.
 */
export function foldGroups(items: OverlayItem[], groupingLabel = DOCUMENT_GROUPING.label): OverlayItem[] {
  const sizes = new Map<string, number>();
  for (const item of items) sizes.set(item.group, (sizes.get(item.group) ?? 0) + 1);
  const ranked = [...sizes.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  // "Tiny": one mention, or two in a population of 20 or more.
  const tiny = (n: number) => n <= (items.length >= 20 ? 2 : 1);
  const tinyGroups = ranked.filter(([, n]) => tiny(n)).length;
  let kept = ranked.filter(([, n]) => tinyGroups < 2 || !tiny(n)).map(([group]) => group);
  // Never fold a population into a single petal just because every group is tiny.
  if (kept.length < 2) kept = ranked.map(([group]) => group);
  if (kept.length === sizes.size && kept.length <= MAX_PETALS) return items.map((item) => ({ ...item }));
  kept = kept.slice(0, MAX_PETALS - 1);
  const keep = new Set(kept);
  const folded = sizes.size - keep.size;
  return items.map((item) => (keep.has(item.group) ? { ...item } : { ...item, group: "__other__", groupLabel: `${folded} other ${groupingLabel.toLowerCase()}s` }));
}

export type PetalRow = ContextRow & { caseIds: string[] };

/** The population's most typical context and each mention's context similarity to it, with context paths. */
export type ContextSeed = {
  seed: string | null;
  /** Context similarity to the seed in (0, 1]; the seed itself is 1. */
  similarity: Map<string, number>;
  /** Each mention's context path toward the seed: its most similar mention that is more similar to the seed. */
  parent: Map<string, string>;
  /** How many mentions' paths run through each mention (itself included), for link widths. */
  uses: Map<string, number>;
  source: "map" | "words";
};

/**
 * The seed and context paths, from context alone (label-blind). Similarity is 1 − token Jaccard
 * distance for word overlap, and exp(−d / median d) for distances on the MiniLM context map.
 */
export function contextSeed(planCase: PlanCase, items: OverlayItem[], position: (id: string) => Point | null = () => null): ContextSeed {
  const occurrence = new Map(planCase.occurrences.map((item) => [item.id, item]));
  const members = [...items].sort((a, b) => a.caseId.localeCompare(b.caseId));
  const empty: ContextSeed = { seed: null, similarity: new Map(), parent: new Map(), uses: new Map(), source: "words" };
  if (!members.length) return empty;
  const metric = contextMetric(members.map((item) => occurrence.get(item.occurrenceId)!), position);
  const all = members.map((_, i) => i);
  const seed = medoid(all, metric.distance);
  const toSeed = all.map((i) => metric.distance(i, seed));
  const positive = toSeed.filter((d) => d > 1e-9).sort((a, b) => a - b);
  const scale = positive.length ? positive[Math.floor(positive.length / 2)] : 1;
  const similar = (d: number) => Math.max(0.02, Math.min(1, metric.source === "words" ? 1 - d : Math.exp(-d / scale)));
  const similarity = new Map(all.map((i) => [members[i].caseId, i === seed ? 1 : Math.min(0.99, similar(toSeed[i]))]));
  const parent = new Map<string, string>();
  for (const i of all) {
    if (i === seed) continue;
    const mine = similarity.get(members[i].caseId)!;
    let best = seed, bestSim = similar(metric.distance(i, seed));
    for (const j of all) {
      if (j === i || j === seed || similarity.get(members[j].caseId)! <= mine) continue;
      const sim = similar(metric.distance(i, j));
      if (sim > bestSim + 1e-12) { best = j; bestSim = sim; }
    }
    parent.set(members[i].caseId, members[best].caseId);
  }
  const uses = new Map(members.map((item) => [item.caseId, 1]));
  for (const id of [...similarity.keys()].sort((a, b) => similarity.get(a)! - similarity.get(b)! || a.localeCompare(b))) {
    const up = parent.get(id);
    if (up) uses.set(up, uses.get(up)! + uses.get(id)!);
  }
  return { seed: members[seed].caseId, similarity, parent, uses, source: metric.source };
}

/** A layout-only node for the original layout engine: its connection is context similarity; it carries no proposal. */
const layoutNode = (caseId: string, similarity: number, rank?: number): BoundaryInferenceNode => ({
  ...(rank === undefined ? {} : { layout_rank: rank }),
  case_id: caseId, suggestion: "unresolved", teaching_role: "none", include_support: 0, exclude_support: 0, support_balance: 0,
  evidence_mass: 0, positive_connection: similarity, negative_connection: 0, eligible: true, reason_code: "consequence_context_layout", reason: "",
});

/** Petals: one per context group, ordered by size then id (stable), lettered as in Boundary mode. */
export function overlayRows(items: OverlayItem[], groupingLabel = "Document", similarity: Map<string, number> = new Map(), documentOf: (caseId: string) => string = (id) => id): PetalRow[] {
  const groups = new Map<string, OverlayItem[]>();
  for (const item of items) groups.set(item.group, [...(groups.get(item.group) ?? []), item]);
  return [...groups.entries()]
    .sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0]))
    .map(([key, members], index) => {
      const letter = String.fromCharCode(65 + (index % 26));
      const ordered = [...members].sort((a, b) => (a.rank ?? 0) - (b.rank ?? 0) || a.distance - b.distance || a.occurrenceId.localeCompare(b.occurrenceId));
      return {
        key, label: CONTAINER_LABELS.has(groupingLabel) ? `${groupingLabel} ${letter}` : members[0].groupLabel, letter, title: CONTAINER_LABELS.has(groupingLabel) ? `${groupingLabel} ${letter}` : members[0].groupLabel,
        // The original label's mini row (8 boxes wide) holds the petal's entity and outcome bars here.
        layout: { columns: 8, valueColumn: null, headers: null }, example: "", tables: new Set(members.map((member) => documentOf(member.caseId))).size,
        nodes: ordered.map((member) => layoutNode(member.caseId, similarity.get(member.caseId) ?? 0.02, member.rank)), keys: [key], caseIds: ordered.map((member) => member.caseId),
      };
    });
}

/** Guide rings: context-similarity levels inside the drawn range (the original field's reference rings). */
const LEVELS = [0.9, 0.7, 0.5, 0.3, 0.1];
/** The original field's caption strip height when nothing is taught. */
export const CAPTION_HEIGHT = 20;

/** The original evidence field's layout for a population, from context alone. */
/**
 * The viewport transform that shows a layout computed at `layout` size inside a frame of `frame` size (decision 309):
 * one uniform scale (the largest that fits) and centring. Applied to the whole field, it preserves every glyph's
 * normalized position, its group and every relative distance, so resizing the frame (an inspector opening beside it)
 * never re-runs the semantic layout.
 */
export function fitTransform(layout: { width: number; height: number }, frame: { width: number; height: number }) {
  const k = Math.min(frame.width / layout.width, frame.height / layout.height);
  return { k, x: (frame.width - layout.width * k) / 2, y: (frame.height - layout.height * k) / 2 };
}

export function consequenceLayout(items: OverlayItem[], seed: ContextSeed, size: { width: number; height: number }, groupingLabel = "Document", documentOf?: (caseId: string) => string, targetGrouping = false) {
  const rows = overlayRows(items, groupingLabel, seed.similarity, documentOf);
  const nodes = rows.flatMap((row) => row.nodes);
  const { width, height: plotHeight } = size;
  // The original glyph size: the population shares about 8.5% of the plot area.
  const radius = Math.max(2.6, Math.min(6.2, Math.sqrt((width * plotHeight * 0.085) / (Math.PI * Math.max(1, nodes.length)))));
  // In target grouping every occurrence belongs to its entity petal. A synthetic pole preserves
  // the same context-radius scale without turning the typical occurrence into a centre-only glyph.
  const inference = { nodes, positive_example_ids: seed.seed ? [targetGrouping ? "__layout_pole__" : seed.seed] : [], counterexample_ids: [], parameters: {} } as unknown as BoundaryInference;
  const layout = computeFieldLayout({ inference, rows, width, plotHeight, captionHeight: CAPTION_HEIGHT, radius, mode: seed.seed ? "supporting" : "untaught", gates: { change: null, keep: null } });
  const regions = contextRegions({ rows, placed: layout.placed, radialPole: layout.radialPole, sectors: layout.sectors, radius, axisY: plotHeight / 2 });
  const labels = layoutGroupLabels(regions, rows, { width, captionHeight: CAPTION_HEIGHT, plotHeight });
  const levels = LEVELS.filter((level) => pathDistance(level) <= layout.cap * 1.02);
  return { ...layout, rows, regions, labels, radius, levels };
}

// ── contextGroups.ts ──────────────────────────────────────────────────────────────────────────
/**
 * Context groups for View 4's petals when a case's metadata cannot separate its mentions (one
 * document, no feature): clusters of mentions whose source context is alike. Inputs are text only:
 * the label-blind MiniLM/UMAP context map when the dataset has one, else word overlap. Never a
 * label, a plan or an outcome, so a decision cannot regroup the field, and similar context is not
 * evidence that an annotation is right.
 */

export type Point = [number, number];

const STOP = new Set(("a an and are as at be been but by can could did do does for from had has have he her his i if in into is it its just "
  + "me more most my no not of on or our out over said says she so than that the their them then there these they this those to up us was "
  + "we were what when where which who will with would you your about after all also any because before being both each just like only other "
  + "some such very how why s t don't it's i'm").split(/\s+/));

export const words = (text: string) => (text.toLowerCase().match(/[\p{L}\p{N}][\p{L}\p{N}'’-]*/gu) ?? []).filter((word) => word.length > 2 && !STOP.has(word));
const contextOf = contextText;

/** Token Jaccard distance between two contexts (the planner's `similar` scope uses the same lexical measure). */
export function contextDistance(a: string, b: string) {
  const x = new Set(a.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? []), y = new Set(b.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? []);
  if (!x.size && !y.size) return 1;
  let shared = 0;
  x.forEach((token) => { if (y.has(token)) shared += 1; });
  return 1 - shared / (x.size + y.size - shared);
}

/** A distance between mentions: map distance where both have a map point, word overlap otherwise. */
export function contextMetric(occurrences: PlanOccurrence[], position: (id: string) => Point | null) {
  const points = occurrences.map((item) => position(item.id));
  const useMap = points.every(Boolean);
  const texts = occurrences.map(contextOf);
  return {
    source: useMap ? "map" as const : "words" as const,
    distance: (i: number, j: number) => (useMap ? Math.hypot(points[i]![0] - points[j]![0], points[i]![1] - points[j]![1]) : contextDistance(texts[i], texts[j])),
  };
}

/** The member closest to all others (ties by order): a group's most typical context. */
export function medoid(members: number[], distance: (i: number, j: number) => number) {
  let best = members[0], bestSum = Infinity;
  for (const i of members) {
    const sum = members.reduce((total, j) => total + distance(i, j), 0);
    if (sum < bestSum - 1e-12) { best = i; bestSum = sum; }
  }
  return best;
}

/**
 * k-medoids with a deterministic farthest-point start: the first medoid is the most central
 * mention, each next one the mention farthest from those chosen. Same input, same clusters.
 */
export function kMedoids(n: number, k: number, distance: (i: number, j: number) => number, iterations = 8) {
  const all = Array.from({ length: n }, (_, i) => i);
  if (n === 0) return [] as number[];
  let medoids = [medoid(all, distance)];
  while (medoids.length < Math.min(k, n)) {
    let far = -1, farDistance = -1;
    for (const i of all) {
      if (medoids.includes(i)) continue;
      const nearest = Math.min(...medoids.map((m) => distance(i, m)));
      if (nearest > farDistance + 1e-12) { far = i; farDistance = nearest; }
    }
    if (far < 0 || farDistance <= 1e-9) break;
    medoids.push(far);
  }
  let assignment = all.map(() => 0);
  for (let round = 0; round < iterations; round += 1) {
    assignment = all.map((i) => medoids.reduce((best, m, index) => (distance(i, m) < distance(i, medoids[best]) - 1e-12 ? index : best), 0));
    const next = medoids.map((_, index) => {
      const members = all.filter((i) => assignment[i] === index);
      return members.length ? medoid(members, distance) : medoids[index];
    });
    if (next.every((m, index) => m === medoids[index])) break;
    medoids = next;
  }
  return assignment;
}

/** How many context clusters a population of n mentions gets: a few readable petals, never one per mention. */
export const clusterCount = (n: number) => (n < 4 ? 1 : Math.max(2, Math.min(6, Math.round(Math.sqrt(n / 2)))));

/**
 * Words that set a cluster apart from the rest of the case (by how much more often they occur in
 * it), for the petal label. The mention's own surface words are left out.
 */
export function distinctiveWords(clusters: number[][], texts: string[], surface: string, count = 2) {
  const own = new Set(words(surface));
  const docs = texts.map((text) => new Set(words(text).filter((word) => !own.has(word))));
  const overall = new Map<string, number>();
  docs.forEach((doc) => doc.forEach((word) => overall.set(word, (overall.get(word) ?? 0) + 1)));
  return clusters.map((members) => {
    const inside = new Map<string, number>();
    for (const i of members) docs[i].forEach((word) => inside.set(word, (inside.get(word) ?? 0) + 1));
    return [...inside.entries()]
      .filter(([, n]) => n >= Math.min(2, members.length))
      .map(([word, n]) => ({ word, score: n / members.length - (overall.get(word)! - n) / Math.max(1, docs.length - members.length) }))
      .sort((a, b) => b.score - a.score || a.word.localeCompare(b.word))
      .slice(0, count)
      .map((entry) => entry.word);
  });
}

export type ContextGroups = { source: "map" | "words"; groupOf: Map<string, { value: string; label: string }> };

/** Context clusters of a case's mentions, labelled by their distinctive words (or "context n"). */
/**
 * Clusters with no near-singletons: a cluster smaller than `minimum` joins the cluster whose medoid
 * is nearest; k grows (up to two more) while that leaves fewer than two clusters to compare.
 */
export function readableClusters(n: number, k: number, distance: (i: number, j: number) => number) {
  const minimum = Math.max(2, Math.ceil(n * 0.12));
  let best: number[] = Array.from({ length: n }, () => 0);
  for (let kk = k; kk <= k + 2 && kk <= n; kk += 1) {
    const assignment = kMedoids(n, kk, distance);
    const members = new Map<number, number[]>();
    assignment.forEach((cluster, i) => members.set(cluster, [...(members.get(cluster) ?? []), i]));
    const keep = [...members.entries()].filter(([, list]) => list.length >= minimum).map(([cluster, list]) => ({ cluster, centre: medoid(list, distance) }));
    if (!keep.length) continue;
    const merged = assignment.map((cluster, i) => (keep.some((item) => item.cluster === cluster) ? cluster
      : keep.reduce((nearest, item) => (distance(i, item.centre) < distance(i, nearest.centre) ? item : nearest)).cluster));
    best = merged;
    if (keep.length >= Math.min(2, k)) return best;
  }
  if (k < 2 || n < 2 * minimum) return best;
  // Outliers kept taking the extra medoids: split once along the axis between the most central
  // context and the one farthest from it, at the median, so both halves are readable.
  const all = Array.from({ length: n }, (_, i) => i);
  const first = medoid(all, distance);
  const far = all.reduce((most, i) => (distance(i, first) > distance(most, first) + 1e-12 ? i : most), first);
  const order = all.map((i) => ({ i, side: distance(i, first) - distance(i, far) })).sort((a, b) => a.side - b.side || a.i - b.i);
  const split = Array.from({ length: n }, () => 0);
  order.slice(Math.floor(n / 2)).forEach(({ i }) => { split[i] = 1; });
  return split;
}

export function contextGroups(caseData: PlanCase, position: (id: string) => Point | null): ContextGroups {
  const occurrences = [...caseData.occurrences].sort((a, b) => a.id.localeCompare(b.id));
  const metric = contextMetric(occurrences, position);
  const assignment = readableClusters(occurrences.length, clusterCount(occurrences.length), metric.distance);
  const clusters: number[][] = [];
  assignment.forEach((cluster, i) => { (clusters[cluster] ??= []).push(i); });
  const present = clusters.map((members, index) => ({ members: members ?? [], index })).filter((cluster) => cluster.members.length);
  const labels = distinctiveWords(present.map((cluster) => cluster.members), occurrences.map(contextOf), occurrences[0]?.surface ?? "");
  const groupOf = new Map<string, { value: string; label: string }>();
  present.forEach((cluster, index) => {
    const label = labels[index].length ? labels[index].join(" · ") : `context ${index + 1}`;
    for (const i of cluster.members) groupOf.set(occurrences[i].id, { value: `context-${cluster.index}`, label });
  });
  return { source: metric.source, groupOf };
}

// ── elicitation.ts ────────────────────────────────────────────────────────────────────────────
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

// ── useVerificationQuestions.ts ───────────────────────────────────────────────────────────────
/**
 * EXPERIMENTAL (decision-sensitive verification) is hidden from the main interface: it did not show
 * a benefit (docs/decisions.md). Its research code stays; `?exp=verify` shows it again.
 */
export const verificationEnabled = (search: string) => new URLSearchParams(search).getAll("exp").includes("verify");

/** EXPERIMENTAL: the verification questions about the draft View 3 previews (VerificationQuestions.tsx). */
export function useVerificationQuestions(enabled = true) {
  const governance = useGovernance();
  const caseId = governance?.caseData?.id ?? "";
  const draft = governance?.previewing ? governance.draft : null;
  const anchor = governance?.draftAnchor ?? null;
  const saved = (governance?.decisions ?? []).map((item) => `${item.id}@${item.version}:${item.status}`).join(",");
  return useQuery({
    queryKey: [...governanceKey(caseId), "experimental-verification", JSON.stringify(draft), anchor, saved],
    queryFn: () => referencePlanApi.verificationQuestions(caseId, draft!, anchor!),
    enabled: enabled && Boolean(caseId && draft && anchor),
    staleTime: Infinity,
  });
}

// ── refinementMarks.ts ────────────────────────────────────────────────────────────────────────
/**
 * What a previewed refinement (B) does to each occurrence, read only from the backend's exact
 * what-if diffs and the challenge's own occurrence ids (refinement.py what_if); never inferred from
 * positions, similarity or a threshold. Two tiers, drawn differently on the field:
 * - repair changes (the annotation outcome differs):
 *   - leaves:     a proposed repair B withdraws (eligible before, not under B);
 *   - enters:     a repair B newly proposes (not eligible before, eligible under B);
 *   - retargeted: still repaired, to a different target;
 * - scope only (no repair either way):
 *   - unscoped:   B takes it out of the convention's scope (it was held back or already right);
 *   - status:     any other difference (review status, conflict, obligations) without a repair change.
 * "Challenged" is a separate mark: the counterexample the reviewer raised, whatever B does to it.
 */
export type ChangeKind = "leaves" | "enters" | "retargeted" | "unscoped" | "status";
export type ChangeTier = "repair" | "scope";
export const CHANGE_ORDER: ChangeKind[] = ["leaves", "enters", "retargeted", "unscoped", "status"];

export const CHANGE: Record<ChangeKind, { tier: ChangeTier; color: string; label: string; plural: string; help: string }> = {
  leaves: { tier: "repair", color: "#ea580c", label: "is no longer repaired", plural: "no longer repaired", help: "A proposed repair that B withdraws" },
  enters: { tier: "repair", color: "#0891b2", label: "is newly repaired", plural: "newly repaired", help: "A repair that B newly proposes" },
  retargeted: { tier: "repair", color: "#b45309", label: "is repaired to a different target", plural: "different target", help: "Still repaired under B, to another target" },
  unscoped: { tier: "scope", color: "#7c3aed", label: "leaves the convention's scope; no repair either way", plural: "leave the scope", help: "B stops the convention governing it; it had no proposed repair before or after" },
  status: { tier: "scope", color: "#64748b", label: "changes status only; no repair either way", plural: "status only", help: "Its review status, conflicts or obligations change under B; no repair is added or withdrawn" },
};

/** Repair changes: a solid ring and a solid link. Scope only: a thin dashed ring and a dotted link. */
export const TIER: Record<ChangeTier, { label: string; help: string; ring: number; dash?: string; link: number; linkDash?: string }> = {
  repair: { label: "Repair changes", help: "The annotation would change: a repair is withdrawn, added or retargeted", ring: 2.6, link: 2 },
  scope: { label: "Scope only", help: "The convention's reach changes, but no annotation would change", ring: 1.4, dash: "2.6 1.8", link: 1.3, linkDash: "1.5 3" },
};

export const CHALLENGED = { color: "#db2777", label: "challenged", help: "The counterexample you challenged" } as const;

export function changeKind(diff: WhatIfDiff): ChangeKind {
  const before = diff.before.eligibility, after = diff.after.eligibility;
  if (before === "eligible" && after !== "eligible") return "leaves";
  if (before !== "eligible" && after === "eligible") return "enters";
  if (diff.changes.includes("target_changed")) return "retargeted";
  if (diff.changes.includes("applicability_changed") && diff.after.applicability === "out_of_scope") return "unscoped";
  return "status";
}

export type RefinementMark = { challenged: boolean; change: ChangeKind | null };
/** The single word a glyph's data-role carries: "challenged", else its change kind. */
export const markRole = (mark: RefinementMark) => (mark.challenged ? "challenged" : mark.change!);

/** Occurrence id → mark, for every challenged occurrence and every occurrence the preview changes. */
export function refinementMarks(diffs: WhatIfDiff[], challenged: string[]): Map<string, RefinementMark> {
  const marks = new Map<string, RefinementMark>();
  for (const diff of diffs) marks.set(diff.occurrence_id, { challenged: false, change: changeKind(diff) });
  for (const id of challenged) marks.set(id, { challenged: true, change: marks.get(id)?.change ?? null });
  return marks;
}

/** The occurrences B changes beyond the challenged ones, by the petal (context group) they sit in, largest first. */
export function rippleByGroup(marks: Map<string, RefinementMark>, groupOf: (occurrenceId: string) => string | undefined) {
  const groups = new Map<string, string[]>();
  for (const [id, mark] of marks) {
    if (mark.challenged || !mark.change) continue;
    const group = groupOf(id) ?? "";
    groups.set(group, [...(groups.get(group) ?? []), id]);
  }
  return [...groups].map(([group, ids]) => ({ group, ids })).sort((a, b) => b.ids.length - a.ids.length || a.group.localeCompare(b.group));
}

// ── A restriction's condition, in the reviewer's terms ────────────────────────────────────────
/** What the condition reads. A shared value is a candidate reason, never evidence that it is the reason. */
export const BASIS: Record<NonNullable<ChallengeOption["basis"]>, { label: string; short: string; caution: string }> = {
  metadata: { label: "document metadata", short: "shared metadata, not a verified reason", caution: "Shared metadata is a reason only if it is why the repair is wrong." },
  table_row: { label: "a value in the same table row", short: "a shared row value; it may be coincidence", caution: "A shared cell value can be coincidence: it is a reason only if it is why the repair is wrong." },
  wording: { label: "a neighbouring word", short: "a neighbouring word: it matches spelling, not meaning", caution: "It matches spelling, not meaning: a neighbouring word is not a convention unless it states why the repair is wrong." },
};

export function conditionPhrase(predicate: Predicate) {
  const values = predicate.values.map((value) => `“${value}”`).join(" or ");
  if (predicate.field === "row" && predicate.op === "in") return `the row's ${predicate.key} is ${values}`;
  if (predicate.field === "feature" && predicate.op === "in") return `${predicate.key} is ${values}`;
  if (predicate.field === "after" && predicate.op === "starts_with") return `the next word is ${values}`;
  if (predicate.field === "before" && predicate.op === "ends_with") return `the previous word is ${values}`;
  return describePredicate(predicate);
}

