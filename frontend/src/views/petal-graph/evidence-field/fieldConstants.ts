import type { SimulationNodeDatum } from "d3";
import type { AnnotationCase, BoundaryInferenceNode } from "../../../types";
import { agreement as agreementColor, humanColor } from "../../../styles/semanticColors";

/** Palette, metrics, types and small helpers shared by the evidence field and its layout. */
// Rings sit beneath the context petals and stay lighter than their pale fills; the gate circle
// shares the ring grey over a soft glow in its direction colour (blue Change, red Keep).
export const INK = "#0b0b0b",
  INK_2 = "#52514e",
  MUTED = "#898781",
  GRID = "#e4e3ee",
  GATE_RING = "#cbc7e0",
  AXIS = "#c3c0d6",
  SURFACE = "#ffffff";
export const humanWord = {
  included: "include",
  excluded: "exclude",
  deferred: "defer",
  undecided: "undecided",
} as const;
export const humanFill = humanColor;
// Neighbourhood agreement is an evidence-quality gate, so it takes violet, never a direction hue.
export const AGREEMENT = agreementColor.mark;
// The link-assignment purple of View 1: a suspected error, i.e. a cell linked differently from
// most of its own table column. "Suspected": the column majority is evidence, not proof.
export const DIFFERS = "#6d4ab1";
// The layout-tint colour bar: its width, and the panel width from which it fits beside the caption.
export const LEAN_LEGEND_W = 208,
  LEAN_LEGEND_BESIDE = 640;
export const suggestions = ["likely_include", "unresolved", "likely_exclude"] as const;
// The empty wedge at 12 o'clock that carries the radial axis labels, so they never sit on data.
export const AXIS_WEDGE = 0.42;

export type Placed = SimulationNodeDatum & {
  node: BoundaryInferenceNode;
  row: number;
  teacher: "supporting" | "counter" | null;
  anchorX: number;
  anchorY: number;
  x: number;
  y: number;
  exactRadius?: number;
  reach: "both" | "supporting" | "counter" | "none";
  hit?: number;
};
export type Card = { ids: string[]; label: string; x: number; y: number };
export type Region = {
  index: number;
  d: string;
  transform?: string;
  label: {
    x: number;
    y: number;
    anchor: "start" | "middle" | "end";
    side: "above" | "below" | "beside";
  };
  contains: (x: number, y: number) => boolean;
};
export type LabelLayout = {
  index: number;
  x0: number;
  top: number;
  lines: string[];
  counts: string;
  width: number;
  height: number;
  badge: number;
  shown: number;
  box: number;
  rowWidth: number;
};
// Label metrics: bold 9px names, 7px detail line (≈ average advance per character).
export const NAME_CHAR = 4.9,
  META_CHAR = 3.5,
  NAME_LINE = 10.5,
  META_LINE = 9.5,
  BADGE_GAP = 4,
  MAX_BOXES = 24;

export function rowValues(item?: AnnotationCase) {
  const raw = item?.row_context?.values;
  return Array.isArray(raw)
    ? raw
        .map(String)
        .filter((value) => value.trim() && value !== item?.surface_value)
        .slice(0, 3)
    : [];
}
export const fmt = (value: number) => value.toFixed(2);
export const clip = (text: string, length: number) =>
  text.length > length ? `${text.slice(0, length - 1)}…` : text;
// d3 radial convention: 0 = 12 o'clock, clockwise; returns [0, 2π).
export const radialAngle = (dx: number, dy: number) => {
  const angle = Math.atan2(dx, -dy);
  return angle < 0 ? angle + 2 * Math.PI : angle;
};
