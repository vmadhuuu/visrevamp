import { interpolateLab } from "d3";
import type { AnnotationCase } from "../types";
import { recordHeaders } from "../lib/recordComparison";

/**
 * View 1's colour grammar for current entity links. Entities differ from one mention to the next,
 * so colour encodes a link's role within its own population, never a global identity: the majority
 * link is a receding slate, the next two links are the only saturated hues (orange, violet, chosen
 * outside the blue/gold/green repair-direction grammar and validated for CVD separation), any
 * remaining links fold into a pale "other links" tail, and NIL is hatched grey. The selected
 * opportunity's list bar, matrix marginals and matrix column keys share these roles.
 */
export const LINK_ROLE = {
  majority: "#7d8aa0",
  second: "#eb6834",
  third: "#6250d6",
  other: "#c9ced8",
  nil: "#b8bec9",
} as const;

export type LinkRole = keyof typeof LINK_ROLE;
export const NIL_KEY = "NIL";
export const OTHER_KEY = "__other__";

export const linkRoleForRank = (rank: number): LinkRole =>
  rank === 0 ? "majority" : rank === 1 ? "second" : rank === 2 ? "third" : "other";

/** Hatched NIL fill as an inline CSS background (no colour-only identity). */
export const nilPattern = `repeating-linear-gradient(135deg, ${LINK_ROLE.nil} 0 2px, #eef0f4 2px 4px)`;

/**
 * Sequential count ramp for matrix cells: one slate-indigo hue, light to dark, deliberately not the
 * Change blue. The light end clears 2:1 against the panel so a single cell is never invisible.
 */
const rampLight = "#b7c2d4";
const rampDark = "#1f2d48";
export function countFill(count: number, max: number) {
  if (count <= 0) return null;
  const t = max <= 1 ? 1 : Math.sqrt((count - 1) / (max - 1));
  return interpolateLab(rampLight, rampDark)(t);
}
export const countInk = (count: number, max: number) =>
  max <= 1 || Math.sqrt((count - 1) / Math.max(1, max - 1)) > 0.45 ? "#ffffff" : "#1f2d48";
export const rampStops = [rampLight, interpolateLab(rampLight, rampDark)(0.5), rampDark];

export type LinkSegment = {
  key: string;
  label: string;
  count: number;
  role: LinkRole;
  /** The entity keys folded into this segment (several for "other links"). */
  members: string[];
};

/**
 * Orders a population's current links by frequency, keeps the top three as their own roles and
 * folds the tail into one "other links" segment; NIL is always its own last segment.
 */
export function linkSegments(
  links: Array<{ id: string; label: string; count: number }>,
  nilCount: number,
): LinkSegment[] {
  const ordered = links
    .filter((link) => link.count > 0 && link.id !== NIL_KEY)
    .sort((a, b) => b.count - a.count || a.label.localeCompare(b.label));
  const segments: LinkSegment[] = ordered.slice(0, 3).map((link, rank) => ({
    key: link.id,
    label: link.label,
    count: link.count,
    role: linkRoleForRank(rank),
    members: [link.id],
  }));
  const tail = ordered.slice(3);
  if (tail.length)
    segments.push({
      key: OTHER_KEY,
      label: `${tail.length} other links`,
      count: tail.reduce((sum, link) => sum + link.count, 0),
      role: "other",
      members: tail.map((link) => link.id),
    });
  if (nilCount > 0)
    segments.push({ key: NIL_KEY, label: "NIL", count: nilCount, role: "nil", members: [NIL_KEY] });
  return segments;
}

export const segmentBackground = (role: LinkRole) =>
  role === "nil" ? nilPattern : LINK_ROLE[role];

/**
 * Bar length for a list row: log-scaled occurrence count against the largest visible population,
 * so a 3-cell isolated mention and a 65-cell recurring one no longer draw identical full bars.
 */
export function populationLength(count: number, max: number) {
  if (count <= 0 || max <= 0) return 0;
  return Math.max(0.12, Math.log1p(count) / Math.log1p(max));
}

/* ------------------------------------------------------------------------------------------ */
/* Source header × current link matrix                                                         */
/* ------------------------------------------------------------------------------------------ */

export const entityKey = (item: AnnotationCase) =>
  item.current_predicted_entity?.uri || item.current_predicted_entity?.entity_id || NIL_KEY;

export const qidOf = (key: string) => key.match(/Q\d+$/)?.[0] ?? null;

export function entityLabel(item: AnnotationCase) {
  const entity = item.current_predicted_entity;
  if (!entity) return "NIL";
  const key = entityKey(item);
  return entity.label || qidOf(key) || key;
}

const placeholderHeader = (raw: string) =>
  !raw || /^col(?:umn)?\s*\d+$/i.test(raw) || /header unavailable/i.test(raw);
/** Genuine but uninformative on its own (a bare number or a single character). */
const weakHeader = (raw: string) => /^\s*[\d.,]+\s*$/.test(raw) || raw.trim().length < 2;

/**
 * The nearest genuine header beside the target column, used to name a column whose own header is
 * missing or uninformative ("after Club"). Derived from the real source table, never invented.
 */
function neighbourContext(headers: string[], column: number) {
  for (let offset = 1; offset < headers.length; offset += 1) {
    const left = headers[column - offset];
    if (left !== undefined && !placeholderHeader(left) && !weakHeader(left)) return `after ${left}`;
    const right = headers[column + offset];
    if (right !== undefined && !placeholderHeader(right) && !weakHeader(right)) return `before ${right}`;
  }
  return null;
}

export type MatrixRow = {
  key: string;
  label: string;
  /** Genuine source header of the target column (null when the source has none). */
  header: string | null;
  /** Neighbouring genuine header used when the own header is missing or uninformative. */
  context: string | null;
  /** False when the source table has no genuine header for this column. */
  genuine: boolean;
  total: number;
  cells: Map<string, AnnotationCase[]>;
  /** The most common source schema of the row's tables, target column marked. */
  schema: { headers: string[]; column: number } | null;
};

export type MatrixColumn = {
  key: string;
  label: string;
  qid: string | null;
  total: number;
  role: LinkRole;
  /** Entity keys represented by this column (several for the folded "other" column). */
  members: string[];
};

export type MatrixModel = {
  rows: MatrixRow[];
  columns: MatrixColumn[];
  max: number;
  total: number;
};

/**
 * Rows: the genuine source header of each cell's own column; a missing or bare-number header is
 * named by its nearest genuine neighbouring header and flagged. Columns: current links ordered by
 * frequency, coloured by role. `maxColumns` folds the least frequent links into one "other" column
 * so the matrix fits its width; pass Infinity to keep every link (the scrolling layout).
 */
export type ContextDimension = { kind: "target" } | { kind: "table" } | { kind: "neighbor"; header: string };

/** Genuine non-target headers shared by at least two cases; no inferred column names are offered. */
export function neighboringDimensions(cases: AnnotationCase[]): ContextDimension[] {
  const counts = new Map<string, number>();
  for (const item of cases) {
    const headers = recordHeaders(item);
    const seen = new Map<string, number>();
    headers.forEach((header, index) => {
      if (index === item.column_index || placeholderHeader(header) || weakHeader(header)) return;
      const name = header.trim();
      seen.set(name, (seen.get(name) ?? 0) + 1);
    });
    for (const [header, count] of seen) if (count === 1) counts.set(header, (counts.get(header) ?? 0) + 1);
  }
  return [...counts].filter(([, count]) => count >= 2).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .slice(0, 6).map(([header]) => ({ kind: "neighbor", header }));
}

export function contextMatrix(cases: AnnotationCase[], maxColumns = Infinity, dimension: ContextDimension = { kind: "target" }): MatrixModel {
  const entityTotals = new Map<string, { label: string; count: number }>();
  for (const item of cases) {
    const key = entityKey(item);
    const entry = entityTotals.get(key) ?? { label: entityLabel(item), count: 0 };
    entry.count += 1;
    entityTotals.set(key, entry);
  }
  const ranked = [...entityTotals.entries()]
    .filter(([key]) => key !== NIL_KEY)
    .sort((a, b) => b[1].count - a[1].count || a[1].label.localeCompare(b[1].label));
  const nil = entityTotals.get(NIL_KEY);
  const slots = Math.max(1, maxColumns - (nil ? 1 : 0));
  const fold = ranked.length > slots;
  const kept = fold ? ranked.slice(0, Math.max(1, slots - 1)) : ranked;
  const folded = fold ? ranked.slice(kept.length) : [];
  const columns: MatrixColumn[] = kept.map(([key, entry], rank) => ({
    key,
    label: entry.label,
    qid: qidOf(key),
    total: entry.count,
    role: linkRoleForRank(rank),
    members: [key],
  }));
  if (folded.length)
    columns.push({
      key: OTHER_KEY,
      label: `${folded.length} other links`,
      qid: null,
      total: folded.reduce((sum, [, entry]) => sum + entry.count, 0),
      role: "other",
      members: folded.map(([key]) => key),
    });
  if (nil) columns.push({ key: NIL_KEY, label: "NIL", qid: null, total: nil.count, role: "nil", members: [NIL_KEY] });
  const columnOf = new Map(columns.flatMap((column) => column.members.map((member) => [member, column.key] as const)));

  const rows = new Map<string, MatrixRow>();
  const schemas = new Map<string, Map<string, { headers: string[]; column: number; count: number }>>();
  for (const item of cases) {
    const headers = recordHeaders(item);
    const raw = String(headers[item.column_index] ?? "").trim();
    let genuine = !placeholderHeader(raw);
    let context = !genuine || weakHeader(raw) ? neighbourContext(headers, item.column_index) : null;
    let key = genuine ? `h:${raw.toLocaleLowerCase()}|${context ?? ""}` : `c:${context ?? item.column_index}`;
    let label = genuine ? context ? `${raw} · ${context}` : raw : context ?? `Column ${item.column_index + 1}`;
    let header: string | null = genuine ? raw : null;
    if (dimension.kind === "table") {
      key = `t:${item.table_id}`;
      label = item.table_id.split(":").pop() || item.table_id;
      header = null;
      context = null;
      genuine = true;
    } else if (dimension.kind === "neighbor") {
      const matches = headers.flatMap((name, position) => position !== item.column_index && name.trim() === dimension.header ? [position] : []);
      const index = matches.length === 1 ? matches[0] : -1;
      const value = index >= 0 && Array.isArray(item.row_context.values) ? item.row_context.values[index] : null;
      const text = value === null || value === undefined || String(value).trim() === "" ? "Unavailable" : String(value).trim();
      key = `n:${dimension.header}:${index < 0 ? "missing" : text}`;
      label = text;
      header = index < 0 ? null : dimension.header;
      context = index < 0 ? `no ${dimension.header}` : null;
      genuine = index >= 0;
    }
    const row = rows.get(key) ?? {
      key,
      label,
      header,
      context,
      genuine,
      total: 0,
      cells: new Map<string, AnnotationCase[]>(),
      schema: null,
    };
    const column = columnOf.get(entityKey(item))!;
    row.cells.set(column, [...(row.cells.get(column) ?? []), item]);
    row.total += 1;
    rows.set(key, row);
    const shape = headers.map((header) => (placeholderHeader(header) ? "?" : header));
    const signature = `${shape.join("\u0001")}#${item.column_index}`;
    const bySignature = schemas.get(key) ?? new Map();
    const entry = bySignature.get(signature) ?? { headers: shape, column: item.column_index, count: 0 };
    entry.count += 1;
    bySignature.set(signature, entry);
    schemas.set(key, bySignature);
  }
  for (const [key, row] of rows) {
    const best = [...(schemas.get(key)?.values() ?? [])].sort((a, b) => b.count - a.count)[0];
    row.schema = best ? { headers: best.headers, column: best.column } : null;
  }
  const ordered = [...rows.values()].sort(
    (a, b) => Number(b.genuine) - Number(a.genuine) || b.total - a.total || a.label.localeCompare(b.label),
  );
  const max = Math.max(1, ...ordered.flatMap((row) => [...row.cells.values()].map((items) => items.length)));
  return { rows: ordered, columns, max, total: cases.length };
}

/** Middle-preserving shortening: keeps the distinguishing start and end of a long label. */
export function shortLabel(label: string, max: number) {
  if (label.length <= max) return label;
  if (max < 6) return `${label.slice(0, Math.max(1, max - 1))}…`;
  const head = Math.ceil((max - 1) * 0.62);
  const tail = max - 1 - head;
  return `${label.slice(0, head).trimEnd()}…${tail ? label.slice(-tail).trimStart() : ""}`;
}
