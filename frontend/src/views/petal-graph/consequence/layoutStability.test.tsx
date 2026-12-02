import { describe, expect, it } from "vitest";
import { renderHook } from "@testing-library/react";
import { useStableLayoutSize } from "../../../hooks/useSvgSize";
import { fitTransform } from "./consequenceModel";

/**
 * Decision 309 (final corrections): opening or closing the occurrence inspector resizes View 4's frame, and Revision 1
 * measured every glyph moving because the radial layout was recomputed at the new size. The layout is now computed at a
 * size that changes only with the window, and the frame's resizing is one uniform viewport transform. These tests pin
 * the two halves; the browser measurement is evaluation/eurovis/final-corrections (Playwright, layout_after.json).
 */
describe("View 4 layout stability under inspector resizing", () => {
  it("the fit transform is uniform and centred, so every normalized position and relative distance is preserved", () => {
    const layout = { width: 754, height: 505 };
    const fit = fitTransform(layout, { width: 414, height: 505 }); // the frame with the inspector open (Revision 1)
    expect(fit.k).toBeCloseTo(414 / 754, 6);
    expect(fit.x).toBeCloseTo(0, 6);
    expect(fit.y).toBeCloseTo((505 - 505 * fit.k) / 2, 6);
    const points: Array<[number, number]> = [[10, 20], [377, 252], [700, 480], [120, 400]];
    const shown = points.map(([x, y]) => [x * fit.k + fit.x, y * fit.k + fit.y]);
    // Back in layout coordinates: identical. Pairwise distances: scaled by exactly k (shape preserved).
    shown.forEach(([x, y], i) => { expect((x - fit.x) / fit.k).toBeCloseTo(points[i][0], 9); expect((y - fit.y) / fit.k).toBeCloseTo(points[i][1], 9); });
    const distance = (a: number[], b: number[]) => Math.hypot(a[0] - b[0], a[1] - b[1]);
    for (let i = 0; i < points.length; i += 1) for (let j = i + 1; j < points.length; j += 1)
      expect(distance(shown[i], shown[j]) / distance(points[i], points[j])).toBeCloseTo(fit.k, 9);
    expect(fitTransform(layout, layout)).toEqual({ k: 1, x: 0, y: 0 }); // closing the inspector restores the identity
  });

  it("the layout size follows the frame until measured, then holds while the frame resizes and changes only with the window", () => {
    const { result, rerender } = renderHook(({ frame, measured }) => useStableLayoutSize(frame, measured),
      { initialProps: { frame: { width: 420, height: 250 }, measured: false } });
    expect(result.current).toEqual({ width: 420, height: 250 }); // the default before measurement is never locked
    rerender({ frame: { width: 754, height: 505 }, measured: true });
    expect(result.current).toEqual({ width: 754, height: 505 });
    rerender({ frame: { width: 414, height: 505 }, measured: true }); // inspector opens
    expect(result.current).toEqual({ width: 754, height: 505 });
    rerender({ frame: { width: 754, height: 505 }, measured: true }); // and closes
    expect(result.current).toEqual({ width: 754, height: 505 });
    const width = window.innerWidth;
    try {
      Object.defineProperty(window, "innerWidth", { configurable: true, value: width + 200 });
      rerender({ frame: { width: 954, height: 505 }, measured: true }); // the window itself changed: a new layout size
      expect(result.current).toEqual({ width: 954, height: 505 });
    } finally {
      Object.defineProperty(window, "innerWidth", { configurable: true, value: width });
    }
  });
});
