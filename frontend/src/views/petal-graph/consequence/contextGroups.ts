import type { PlanCase, PlanOccurrence } from "../../../types";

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
const contextOf = (item: PlanOccurrence) => `${item.context.left ?? ""} ${item.context.right ?? ""}`;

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
