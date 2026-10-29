import { Delaunay, forceCollide, forceSimulation, forceX, forceY, pointRadial, quantile } from "d3";
import type { BoundaryInference, BoundaryInferenceNode } from "../../../types";
import {
  bipolarPoint,
  connectionGates,
  contextSectors,
  fieldMode,
  pathDistance,
  poleSeparation,
  type ContextRow,
} from "../layout/evidenceField";
import { AXIS_WEDGE, radialAngle, type Placed } from "./fieldConstants";

/**
 * Places every occurrence of the evidence field (radial or bipolar), fits the drawing inside the
 * plot frame, and sizes each glyph's hit area. Pure: same inputs, same layout (the force pass is
 * deterministic and runs a fixed number of ticks).
 */
export function computeFieldLayout({
  inference,
  rows,
  width,
  plotHeight,
  captionHeight,
  radius,
  mode,
  gates,
}: {
  inference: BoundaryInference;
  rows: ContextRow[];
  width: number;
  plotHeight: number;
  captionHeight: number;
  radius: number;
  mode: ReturnType<typeof fieldMode>;
  gates: ReturnType<typeof connectionGates>;
}) {
  const supportingIds = new Set(inference.positive_example_ids);
  const counterIds = new Set(inference.counterexample_ids);
  const teacherOf = (id: string) =>
    supportingIds.has(id)
      ? "supporting"
      : counterIds.has(id)
        ? "counter"
        : null;
  const gateS = gates.change !== null ? pathDistance(gates.change) : 0;
  const gateC = gates.keep !== null ? pathDistance(gates.keep) : 0;
  const finite = inference.nodes
    .filter((node) => node.teaching_role === "none")
    .flatMap((node) => [
      pathDistance(node.positive_connection),
      pathDistance(node.negative_connection),
    ])
    .filter(Number.isFinite);
  const q90 = finite.length ? (quantile(finite, 0.9) ?? 0) : 0;
  const maxFinite = finite.length ? Math.max(...finite) : 0;
  const cap = Math.max(
    Math.max(gateS, gateC) * 1.3,
    Math.min(maxFinite, q90 * 2.5),
    0.05,
  );
  const clampD = (d: number) => Math.min(d, cap);
  const sectors = contextSectors(
    rows.map((row) => ({ key: row.key, count: row.nodes.length })),
    0.07,
    AXIS_WEDGE,
  );
  const plotTop = captionHeight;
  const available = { x0: 8, x1: width - 8, y0: plotTop, y1: plotHeight - 4 };
  const placed: Placed[] = [];
  let polePx: {
    supporting: { x: number; y: number } | null;
    counter: { x: number; y: number } | null;
  } = { supporting: null, counter: null };
  let radialPole: { x: number; y: number } | null = null;
  let toRadius = (d: number) => d;
  let scale = 1;

  if (mode === "bipolar") {
    const separation =
      poleSeparation(inference.nodes) ?? Math.max(gateS + gateC, 0.2);
    const half = separation / 2;
    const raws: Array<{
      node: BoundaryInferenceNode;
      row: number;
      teacher: Placed["teacher"];
      x: number;
      y: number;
      reach: Placed["reach"];
    }> = [];
    let maxY = 0.02;
    rows.forEach((row, rowIndex) => {
      const sign = rowIndex % 2 === 0 ? -1 : 1;
      row.nodes.forEach((node) => {
        const teacher = teacherOf(node.case_id);
        const dS = pathDistance(node.positive_connection),
          dC = pathDistance(node.negative_connection);
        const reach: Placed["reach"] =
          Number.isFinite(dS) && Number.isFinite(dC)
            ? "both"
            : Number.isFinite(dS)
              ? "supporting"
              : Number.isFinite(dC)
                ? "counter"
                : "none";
        let x = 0,
          y = 0;
        if (teacher === "supporting") x = half;
        else if (teacher === "counter") x = -half;
        else if (reach === "both") {
          const point = bipolarPoint(clampD(dS), clampD(dC), separation);
          x = point.x;
          y = sign * point.y;
        } else if (reach === "supporting") {
          const angle = (sign * Math.PI) / 4;
          x = half + clampD(dS) * Math.cos(angle);
          y = clampD(dS) * Math.sin(angle);
        } else if (reach === "counter") {
          const angle = (sign * Math.PI) / 4;
          x = -half - clampD(dC) * Math.cos(angle);
          y = clampD(dC) * Math.sin(angle);
        }
        maxY = Math.max(maxY, Math.abs(y));
        raws.push({ node, row: rowIndex, teacher, x, y, reach });
      });
    });
    for (const raw of raws)
      if (raw.reach === "none" && !raw.teacher) raw.y = maxY * 1.2;
    // Fit the occurrences and both gate circles, so each gate is seen whole: the supporting
    // gate (radius gateS) around +half and the counterexample gate (gateC) around -half.
    const xs = raws.map((raw) => raw.x),
      ys = raws.map((raw) => raw.y);
    const reach = Math.max(gateS, gateC);
    const x0 = Math.min(-half, ...xs, half - gateS, -half - gateC),
      x1 = Math.max(half, ...xs, half + gateS, -half + gateC);
    const y0 = Math.min(0, ...ys, -reach),
      y1 = Math.max(0, ...ys, reach);
    // Data alone gets generous margins; once a gate circle sets the extent, a thin margin keeps
    // its outline (and the glyphs inside it) clear of the frame.
    const gateBound = reach > 0 && x1 - x0 <= 2 * reach + 2 * half + 1e-9;
    const padX = (x1 - x0) * (gateBound ? 0.03 : 0.16) + 1e-3,
      padY =
        (y1 - y0) * (gateBound ? 0.04 : 0.22) +
        (gateBound ? 0 : (x1 - x0) * 0.06);
    scale = Math.min(
      (available.x1 - available.x0) / (x1 - x0 + 2 * padX),
      (available.y1 - available.y0) / (y1 - y0 + 2 * padY),
    );
    const offsetX =
      (available.x0 + available.x1) / 2 - ((x0 + x1) / 2) * scale;
    const offsetY =
      (available.y0 + available.y1) / 2 - ((y0 + y1) / 2) * scale;
    polePx = {
      supporting: { x: offsetX + half * scale, y: offsetY },
      counter: { x: offsetX - half * scale, y: offsetY },
    };
    for (const raw of raws) {
      const x = offsetX + raw.x * scale,
        y = offsetY + raw.y * scale;
      placed.push({
        node: raw.node,
        row: raw.row,
        teacher: raw.teacher,
        anchorX: x,
        anchorY: y,
        x,
        y,
        reach: raw.reach,
      });
    }
  } else {
    // Radial: square-root radius so the crowded neighbourhood of the pole opens up, starting at
    // a small inner hole that holds the pole itself. Rings and gates use the same mapping, so
    // every reading stays exact.
    const rim = cap * 1.14;
    const hole = radius * 3.6 + 4;
    const room = Math.min(
      (available.x1 - available.x0) / 2 - 58,
      (available.y1 - available.y0) / 2 - 24,
    );
    scale = Math.max(10, room - hole) / Math.sqrt(rim);
    toRadius = (d: number) => hole + scale * Math.sqrt(Math.max(0, d));
    radialPole = {
      x: (available.x0 + available.x1) / 2,
      y: (available.y0 + available.y1) / 2 + 4,
    };
    polePx =
      mode === "counter"
        ? { supporting: null, counter: radialPole }
        : mode === "supporting"
          ? { supporting: radialPole, counter: null }
          : { supporting: null, counter: null };
    const toPole = (node: BoundaryInferenceNode) =>
      pathDistance(
        mode === "counter"
          ? node.negative_connection
          : node.positive_connection,
      );
    rows.forEach((row, rowIndex) => {
      const sector = sectors.get(row.key)!;
      const ordered = [...row.nodes].sort(
        (a, b) => toPole(a) - toPole(b) || a.case_id.localeCompare(b.case_id),
      );
      ordered.forEach((node, index) => {
        const teacher = teacherOf(node.case_id);
        const d = toPole(node);
        const r =
          mode === "untaught"
            ? toRadius(rim)
            : teacher
              ? 0
              : toRadius(Number.isFinite(d) ? clampD(d) : rim);
        const angle =
          sector.start +
          ((index + 0.5) / ordered.length) * (sector.end - sector.start);
        const [dx, dy] = pointRadial(angle, r);
        const x = radialPole!.x + dx,
          y = radialPole!.y + dy;
        placed.push({
          node,
          row: rowIndex,
          teacher,
          anchorX: x,
          anchorY: y,
          x,
          y,
          exactRadius: teacher ? undefined : r,
          reach: Number.isFinite(d)
            ? mode === "counter"
              ? "counter"
              : "supporting"
            : "none",
        });
      });
    });
  }

  // Teaching examples sit on their pole, fanned out when there are several.
  for (const kind of ["supporting", "counter"] as const) {
    const pole = polePx[kind];
    const teachers = placed.filter((item) => item.teacher === kind);
    teachers.forEach((item, index) => {
      const [dx, dy] =
        teachers.length > 1
          ? pointRadial((index / teachers.length) * 2 * Math.PI, radius * 2.6)
          : [0, 0];
      item.fx = (pole?.x ?? item.anchorX) + dx;
      item.fy = (pole?.y ?? item.anchorY) + dy;
      item.x = item.fx;
      item.y = item.fy;
    });
  }
  const simulation = forceSimulation(placed)
    .force("x", forceX<Placed>((item) => item.anchorX).strength(0.5))
    .force("y", forceY<Placed>((item) => item.anchorY).strength(0.5))
    .force(
      "collide",
      forceCollide<Placed>((item) =>
        item.teacher ? radius + 5 : radius + 3.2,
      ).iterations(3),
    )
    .stop();
  for (let tick = 0; tick < 160; tick += 1) simulation.tick();
  // Radial: the distance to the pole is data, so restore it exactly; only the angle moved, and it
  // stays inside the context's own petal.
  if (radialPole) {
    for (const item of placed) {
      if (item.teacher || item.exactRadius === undefined) continue;
      const sector = sectors.get(rows[item.row].key)!;
      const pad = Math.min(
        (radius + 2) / Math.max(1, item.exactRadius),
        (sector.end - sector.start) / 2,
      );
      const angle = Math.max(
        sector.start + pad,
        Math.min(
          sector.end - pad,
          radialAngle(item.x - radialPole.x, item.y - radialPole.y),
        ),
      );
      const [dx, dy] = pointRadial(angle, item.exactRadius);
      item.x = radialPole.x + dx;
      item.y = radialPole.y + dy;
    }
  }
  // Never let a glyph cross the frame. If the collision pass pushed any occurrence (with its ring
  // and selection halo) past the plot edge, shrink the whole drawing toward its centre; rings,
  // gates and petals scale with it, so every reading stays exact. A transition only interpolates
  // between two fitted layouts, so no frame of it can cut a circle off either.
  const margin = radius + 8;
  const box = {
    x0: available.x0 + margin,
    x1: available.x1 - margin,
    y0: available.y0 + margin,
    y1: available.y1 - margin,
  };
  const centre = radialPole ?? {
    x: (box.x0 + box.x1) / 2,
    y: (box.y0 + box.y1) / 2,
  };
  let fit = 1;
  for (const item of placed) {
    const dx = item.x - centre.x,
      dy = item.y - centre.y;
    if (item.x > box.x1 && dx > 0)
      fit = Math.min(fit, (box.x1 - centre.x) / dx);
    if (item.x < box.x0 && dx < 0)
      fit = Math.min(fit, (box.x0 - centre.x) / dx);
    if (item.y > box.y1 && dy > 0)
      fit = Math.min(fit, (box.y1 - centre.y) / dy);
    if (item.y < box.y0 && dy < 0)
      fit = Math.min(fit, (box.y0 - centre.y) / dy);
  }
  if (fit < 1) {
    const shrink = (point: { x: number; y: number }) => ({
      x: centre.x + (point.x - centre.x) * fit,
      y: centre.y + (point.y - centre.y) * fit,
    });
    for (const item of placed) {
      ({ x: item.x, y: item.y } = shrink(item));
      ({ x: item.anchorX, y: item.anchorY } = shrink({
        x: item.anchorX,
        y: item.anchorY,
      }));
      if (item.exactRadius !== undefined) item.exactRadius *= fit;
    }
    polePx = {
      supporting: polePx.supporting && shrink(polePx.supporting),
      counter: polePx.counter && shrink(polePx.counter),
    };
    const unfitted = toRadius;
    toRadius = (d: number) =>
      centre === radialPole ? unfitted(d) * fit : unfitted(d);
    scale *= fit;
  }
  // Hit areas: as large as 12px (a 24px target) but never past half the distance to the
  // nearest neighbour, so dense areas never let one glyph steal another's click.
  const delaunay = Delaunay.from(
    placed,
    (item) => item.x,
    (item) => item.y,
  );
  placed.forEach((item, index) => {
    let nearest = Infinity;
    for (const neighbour of delaunay.neighbors(index))
      nearest = Math.min(
        nearest,
        Math.hypot(
          placed[neighbour].x - item.x,
          placed[neighbour].y - item.y,
        ),
      );
    item.hit = Math.max(radius + 1, Math.min(12, nearest / 2));
  });
  const gatePx = {
    supporting:
      gates.change !== null
        ? radialPole
          ? toRadius(gateS)
          : gateS * scale
        : 0,
    counter:
      gates.keep !== null
        ? radialPole
          ? toRadius(gateC)
          : gateC * scale
        : 0,
  };
  return {
    placed,
    polePx,
    radialPole,
    toRadius,
    sectors,
    cap,
    gatePx,
    frame: available,
  };
}
