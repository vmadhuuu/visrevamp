import { Delaunay, pointRadial } from "d3";
import { DOCUMENT_GROUPING, groupOf as groupOfGrouping, MAX_PETALS } from "../../../governance/model";
import type { AnnotationCase, BoundaryInferenceNode, PlanCase, PlanOccurrence } from "../../../types";
import type { Placed } from "../evidence-field/fieldConstants";
import { contextSectors, type ContextRow } from "../layout/evidenceField";
import { contextMetric, medoid, type Point } from "./contextGroups";

export { contextDistance } from "./contextGroups";

/**
 * Stable geometry for View 4's Consequences mode: the petal field of Boundary mode (petals =
 * context groups around a centre, the same sectors and petal outlines), packed so every petal is
 * filled rather than strung along one rim.
 *
 * Inputs are label-free and decision-free: each mention's context group and its source context.
 * Within a petal, mentions fill rings outward from the centre in order of how typical their context
 * is of the petal (distance to the petal's medoid: MiniLM map distance when the dataset has a
 * context map, word overlap otherwise). No plan, reference label, prediction, evaluation outcome or
 * selection is an input, so candidates A and B, and any selection, are drawn on identical positions.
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

/** Keeps the MAX_PETALS - 1 largest groups and folds the rest into one labelled "other" petal. */
export function foldGroups(items: OverlayItem[], groupingLabel = DOCUMENT_GROUPING.label): OverlayItem[] {
  const sizes = new Map<string, number>();
  for (const item of items) sizes.set(item.group, (sizes.get(item.group) ?? 0) + 1);
  if (sizes.size <= MAX_PETALS) return items.map((item) => ({ ...item }));
  const kept = new Set([...sizes.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, MAX_PETALS - 1).map(([group]) => group));
  const folded = sizes.size - kept.size;
  return items.map((item) => (kept.has(item.group) ? { ...item } : { ...item, group: "__other__", groupLabel: `${folded} other ${groupingLabel.toLowerCase()}s` }));
}

/** A layout-only node: it carries no machine proposal of any kind. */
const layoutNode = (caseId: string): BoundaryInferenceNode => ({
  case_id: caseId, suggestion: "unresolved", teaching_role: "none", include_support: 0, exclude_support: 0, support_balance: 0,
  evidence_mass: 0, positive_connection: 0, negative_connection: 0, eligible: true, reason_code: "consequence_overlay_layout", reason: "",
});

/** Petals: one per context group, ordered by size then id (stable), lettered like Boundary mode. */
export function overlayRows(items: OverlayItem[], groupingLabel = "Document"): ContextRow[] {
  const groups = new Map<string, OverlayItem[]>();
  for (const item of items) groups.set(item.group, [...(groups.get(item.group) ?? []), item]);
  return [...groups.entries()]
    .sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0]))
    .map(([key, members], index) => {
      const letter = String.fromCharCode(65 + (index % 26));
      const ordered = [...members].sort((a, b) => a.distance - b.distance || a.occurrenceId.localeCompare(b.occurrenceId));
      return { key, label: groupingLabel === "Document" ? `Document ${letter}` : members[0].groupLabel, letter, title: members[0].groupLabel, layout: null, example: "", tables: 1,
        nodes: ordered.map((member) => layoutNode(member.caseId)), keys: [key] };
    });
}

/** Where each petal's mentions go for a glyph radius r: ring by ring, inner rings first, centred in the petal. */
function pack(rows: ContextRow[], sectors: Map<string, { start: number; end: number; mid: number }>, hub: number, r: number, spread = 1) {
  const step = (2 * r + 2.8) * spread;
  const spots: Array<{ row: number; caseId: string; radius: number; angle: number }> = [];
  let reach = hub;
  rows.forEach((row, index) => {
    const sector = sectors.get(row.key)!;
    let ring = 0, placed = 0;
    while (placed < row.nodes.length) {
      const radius = hub + 6 + step * (ring + 0.5);
      const pad = Math.min(step / 2 / radius, (sector.end - sector.start) / 2);
      const span = sector.end - sector.start - 2 * pad;
      const capacity = Math.max(1, Math.floor(span * radius / step) + 1);
      const take = Math.min(capacity, row.nodes.length - placed);
      const gap = take > 1 ? Math.min(step / radius, span / (take - 1)) : 0;
      for (let j = 0; j < take; j += 1)
        spots.push({ row: index, caseId: row.nodes[placed + j].case_id, radius, angle: sector.mid + (j - (take - 1) / 2) * gap });
      placed += take;
      reach = Math.max(reach, radius + r);
      ring += 1;
    }
  });
  return { spots, reach };
}

/**
 * The packed petal field: sectors as in Boundary mode (angle grows with a group's size, sublinearly,
 * so large groups also reach further out), a hub at the centre for the decision, and the largest
 * glyph radius (within bounds) at which every petal fits the frame.
 */
export function consequenceLayout(items: OverlayItem[], size: { width: number; height: number }, radius = 5.5, groupingLabel = "Document") {
  const rows = overlayRows(items, groupingLabel);
  const sectors = contextSectors(rows.map((row) => ({ key: row.key, count: Math.pow(row.nodes.length, 0.6) })), rows.length > 1 ? 0.1 : 0.16, 0);
  const centre = { x: size.width / 2, y: size.height / 2 + 4 };
  const room = Math.max(60, Math.min(size.width / 2 - 64, size.height / 2 - 26));
  const hub = Math.max(20, Math.min(30, room * 0.16));
  // The largest glyph (from `radius` up to twice it, down to 3px) at which every petal fits.
  let r = radius * 2, result = pack(rows, sectors, hub, r);
  while (result.reach > room && r > 3) { r = Math.max(3, r - 0.25); result = pack(rows, sectors, hub, r); }
  // A small population at full glyph size still leaves the field mostly empty: loosen the packing
  // (up to twice the spacing) until the petals reach about two thirds of the room.
  let spread = 1;
  while (result.reach < room * 0.66 && spread < 2) { const next = pack(rows, sectors, hub, r, spread + 0.1); if (next.reach > room * 0.7) break; spread += 0.1; result = next; }
  // Still too large at the smallest glyph: scale the whole drawing toward the centre.
  const fit = result.reach > room ? room / result.reach : 1;
  const placed: Placed[] = result.spots.map((spot) => {
    const [dx, dy] = pointRadial(spot.angle, spot.radius * fit);
    const x = centre.x + dx, y = centre.y + dy;
    return { node: rows[spot.row].nodes.find((node) => node.case_id === spot.caseId)!, row: spot.row, teacher: null, anchorX: x, anchorY: y, x, y, exactRadius: spot.radius * fit, reach: "none" };
  });
  // Hit areas: up to 12px but never past half the distance to the nearest neighbour.
  if (placed.length > 1) {
    const delaunay = Delaunay.from(placed, (item) => item.x, (item) => item.y);
    placed.forEach((item, index) => {
      let nearest = Infinity;
      for (const neighbour of delaunay.neighbors(index)) nearest = Math.min(nearest, Math.hypot(placed[neighbour].x - item.x, placed[neighbour].y - item.y));
      item.hit = Math.max(r * fit + 1, Math.min(12, nearest / 2));
    });
  } else placed.forEach((item) => { item.hit = 12; });
  return { placed, radialPole: centre, sectors, rows, glyph: r * fit, hub: hub * fit };
}
