import { describe, expect, it } from "vitest";
import { distributionCounts, distributionScale, positivePosition, positiveValue } from "./queueScale";

describe("discovery distribution scales", () => {
  it("spaces skewed positive values logarithmically with ticks in original units", () => {
    const scale = distributionScale([5, 5, 10, 139, null], false);
    expect(scale.min).toBe(5);
    expect(scale.max).toBe(139);
    expect(positivePosition(5, scale)).toBe(0);
    expect(positivePosition(139, scale)).toBe(1);
    for (const value of [5, 10, 40, 139]) expect(positiveValue(positivePosition(value, scale), scale)).toBeCloseTo(value);
    expect(positivePosition(10, scale)).toBeGreaterThan((10 - 5) / (139 - 5));
  });
  it("keeps zero and unknown separate while preserving every task and the upper endpoint", () => {
    const scale = distributionScale([0, 0, 1, 2, 100, null], true, 100);
    const histogram = distributionCounts([0, 0, 1, 2, 100, null], scale, 12);
    expect(histogram.zero).toBe(2);
    expect(histogram.unknown).toBe(1);
    expect(histogram.counts[0]).toBe(1);
    expect(histogram.counts[11]).toBe(1);
    expect(histogram.counts.reduce((sum, count) => sum + count, 0)).toBe(3);
    expect(scale.max).toBe(100);
  });
  it("keeps constant and empty pools finite without inventing observations", () => {
    for (const values of [[5, 5], [0, null], []]) {
      const scale = distributionScale(values, true);
      expect(Number.isFinite(positivePosition(scale.positiveMin, scale))).toBe(true);
      expect(Number.isFinite(positiveValue(0.5, scale))).toBe(true);
      const counts = distributionCounts(values, scale);
      expect(counts.counts.reduce((sum, count) => sum + count, counts.zero + counts.unknown)).toBe(values.length);
    }
  });
});
