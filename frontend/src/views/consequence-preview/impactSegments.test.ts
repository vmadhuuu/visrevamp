import { describe, expect, it } from "vitest";
import type { ConsequenceProjection } from "../../types";
import { impactSegments, percent } from "./impactSegments";

const projection = (ids: Partial<Record<"would_change" | "unchanged" | "exception" | "explicitly_deferred" | "unreviewed", string[]>>, population = 10) => ({
  would_change_annotation_ids: ids.would_change ?? [],
  unchanged_annotation_ids: ids.unchanged ?? [],
  exception_annotation_ids: ids.exception ?? [],
  explicitly_deferred_annotation_ids: ids.explicitly_deferred ?? [],
  unreviewed_annotation_ids: ids.unreviewed ?? [],
  population: { count: { value: population, basis: "computed" }, definition: "test population" },
}) as unknown as ConsequenceProjection;

describe("repair impact segments", () => {
  it("partitions the backend population into five outcomes with the population as denominator", () => {
    const result = impactSegments(projection({ would_change: ["a", "b"], unchanged: ["c"], exception: ["d"], explicitly_deferred: ["e"], unreviewed: ["f", "g", "h", "i", "j"] }), false);
    expect(result.segments.map((segment) => [segment.key, segment.ids.length])).toEqual([
      ["change", 2], ["already", 1], ["protected", 1], ["deferred", 1], ["unresolved", 5],
    ]);
    expect(result.total).toBe(10);
    expect(result.overlaps).toBe(0);
  });

  it("never double-counts a cell reported in two outcomes", () => {
    const result = impactSegments(projection({ would_change: ["a"], exception: ["a", "b"], unreviewed: ["c"] }, 3), true);
    expect(result.segments.find((segment) => segment.key === "protected")!.ids).toEqual(["b"]);
    expect(result.covered).toBe(3);
    expect(result.overlaps).toBe(1);
    expect(result.segments.slice(-1)[0]!.label).toMatch(/Not proposed/);
  });

  it("formats small shares visibly", () => {
    expect(percent(1, 400)).toBe("<1%");
    expect(percent(0, 400)).toBe("0%");
    expect(percent(50, 200)).toBe("25%");
  });
});
