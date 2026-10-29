import { arc, curveCatmullRomClosed, line, pointRadial, polygonContains, polygonHull } from "d3";
import type { ContextRow } from "../layout/evidenceField";
import { radialAngle, type Placed, type Region } from "./fieldConstants";

/**
 * Context regions of the evidence field: petals (annular sectors) around a radial pole, smoothed
 * hulls in the bipolar field. Each carries its label anchor and a hit test for brushing.
 */
export function contextRegions({
  rows,
  placed,
  radialPole,
  sectors,
  radius,
  axisY,
}: {
  rows: ContextRow[];
  /** Occurrences at their currently shown (animated) positions. */
  placed: Placed[];
  radialPole: { x: number; y: number } | null;
  sectors: Map<string, { start: number; end: number; mid: number }>;
  radius: number;
  /** The bipolar axis height: hulls above it label upward, below it downward. */
  axisY: number;
}): Array<Region | null> {
  return rows.map((row, index) => {
  const members = placed.filter(
    (item) => item.row === index && !item.teacher,
  );
  if (!members.length) return null;
  const pole = radialPole;
  if (pole) {
    const sector = sectors.get(row.key)!;
    const radii = members.map((item) =>
      Math.hypot(item.x - pole.x, item.y - pole.y),
    );
    const inner = Math.max(0, Math.min(...radii) - radius - 7),
      outer = Math.max(...radii) + radius + 7;
    const d =
      arc().cornerRadius(7)({
        innerRadius: inner,
        outerRadius: outer,
        startAngle: sector.start,
        endAngle: sector.end,
      }) ?? "";
    const [lx, ly] = pointRadial(sector.mid, outer + 10);
    const anchor: Region["label"]["anchor"] =
      Math.abs(lx) < 12 ? "middle" : lx > 0 ? "start" : "end";
    const vertical = ly / (outer + 10);
    const side: Region["label"]["side"] =
      vertical < -0.55 ? "above" : vertical > 0.55 ? "below" : "beside";
    return {
      index,
      d,
      transform: `translate(${pole.x} ${pole.y})`,
      label: { x: pole.x + lx, y: pole.y + ly, anchor, side },
      contains: (x: number, y: number) => {
        const r = Math.hypot(x - pole.x, y - pole.y),
          angle = radialAngle(x - pole.x, y - pole.y);
        return (
          r >= inner &&
          r <= outer &&
          angle >= sector.start &&
          angle <= sector.end
        );
      },
    };
  }
  const cloud: Array<[number, number]> = members.flatMap((item) =>
    Array.from(
      { length: 12 },
      (_, k) =>
        [
          item.x + Math.cos((k / 12) * 2 * Math.PI) * (radius + 8),
          item.y + Math.sin((k / 12) * 2 * Math.PI) * (radius + 8),
        ] as [number, number],
    ),
  );
  const hull = polygonHull(cloud) ?? cloud;
  const top = hull.reduce(
    (best, point) => (point[1] < best[1] ? point : best),
    hull[0],
  );
  const bottom = hull.reduce(
    (best, point) => (point[1] > best[1] ? point : best),
    hull[0],
  );
  const above = (top[1] + bottom[1]) / 2 < axisY;
  return {
    index,
    d: line().curve(curveCatmullRomClosed.alpha(0.5))(hull) ?? "",
    label: {
      x: (above ? top : bottom)[0],
      y: above ? top[1] - 4 : bottom[1] + 4,
      anchor: "middle",
      side: above ? "above" : "below",
    },
    contains: (x: number, y: number) => polygonContains(hull, [x, y]),
  };
  });
}
