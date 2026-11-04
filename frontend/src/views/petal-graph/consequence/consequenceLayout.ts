import { CONTAINER_LABELS } from "../../../governance/medium";
import { DOCUMENT_GROUPING, groupOf as groupOfGrouping, MAX_PETALS } from "../../../governance/model";
import type { AnnotationCase, BoundaryInference, BoundaryInferenceNode, PlanCase, PlanOccurrence } from "../../../types";
import { computeFieldLayout } from "../evidence-field/fieldLayout";
import { layoutGroupLabels } from "../evidence-field/labelLayout";
import { contextRegions } from "../evidence-field/petalRegions";
import { pathDistance, type ContextRow } from "../layout/evidenceField";
import { contextMetric, medoid, type Point } from "./contextGroups";

export { contextDistance } from "./contextGroups";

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

export type OverlayItem = { caseId: string; occurrenceId: string; group: string; groupLabel: string; distance: number };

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
const layoutNode = (caseId: string, similarity: number): BoundaryInferenceNode => ({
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
      const ordered = [...members].sort((a, b) => a.distance - b.distance || a.occurrenceId.localeCompare(b.occurrenceId));
      return {
        key, label: CONTAINER_LABELS.has(groupingLabel) ? `${groupingLabel} ${letter}` : members[0].groupLabel, letter, title: CONTAINER_LABELS.has(groupingLabel) ? `${groupingLabel} ${letter}` : members[0].groupLabel,
        // The original label's mini row (8 boxes wide) holds the petal's entity and outcome bars here.
        layout: { columns: 8, valueColumn: null, headers: null }, example: "", tables: new Set(members.map((member) => documentOf(member.caseId))).size,
        nodes: ordered.map((member) => layoutNode(member.caseId, similarity.get(member.caseId) ?? 0.02)), keys: [key], caseIds: ordered.map((member) => member.caseId),
      };
    });
}

/** Guide rings: context-similarity levels inside the drawn range (the original field's reference rings). */
const LEVELS = [0.9, 0.7, 0.5, 0.3, 0.1];
/** The original field's caption strip height when nothing is taught. */
export const CAPTION_HEIGHT = 20;

/** The original evidence field's layout for a population, from context alone. */
export function consequenceLayout(items: OverlayItem[], seed: ContextSeed, size: { width: number; height: number }, groupingLabel = "Document", documentOf?: (caseId: string) => string) {
  const rows = overlayRows(items, groupingLabel, seed.similarity, documentOf);
  const nodes = rows.flatMap((row) => row.nodes);
  const { width, height: plotHeight } = size;
  // The original glyph size: the population shares about 8.5% of the plot area.
  const radius = Math.max(2.6, Math.min(6.2, Math.sqrt((width * plotHeight * 0.085) / (Math.PI * Math.max(1, nodes.length)))));
  const inference = { nodes, positive_example_ids: seed.seed ? [seed.seed] : [], counterexample_ids: [], parameters: {} } as unknown as BoundaryInference;
  const layout = computeFieldLayout({ inference, rows, width, plotHeight, captionHeight: CAPTION_HEIGHT, radius, mode: seed.seed ? "supporting" : "untaught", gates: { change: null, keep: null } });
  const regions = contextRegions({ rows, placed: layout.placed, radialPole: layout.radialPole, sectors: layout.sectors, radius, axisY: plotHeight / 2 });
  const labels = layoutGroupLabels(regions, rows, { width, captionHeight: CAPTION_HEIGHT, plotHeight });
  const levels = LEVELS.filter((level) => pathDistance(level) <= layout.cap * 1.02);
  return { ...layout, rows, regions, labels, radius, levels };
}
