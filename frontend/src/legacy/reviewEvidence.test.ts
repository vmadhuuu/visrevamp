import { describe, expect, it } from "vitest";
import { assignmentRibbons, candidateCoverage, evidenceMetrics, gapPosition, queueMetricValue, taskMatchesBrushes, type ReviewEvidence } from "./reviewEvidence";
import type { ReviewTaskOverview } from "../types";

const evidence: ReviewEvidence = {
  total_count: 100, observed_count: 80,
  current_links: [{ id: "a", label: "A", count: 59 }, { id: "b", label: "B", count: 1 }],
  candidates: [{ id: "a", label: "A" }, { id: "b", label: "B" }],
  nil_count: 8, missing_prediction_count: 12, no_candidate_count: 40,
};
const task = { occurrence_count: 100, review_evidence: evidence } as ReviewTaskOverview;

describe("review evidence scales", () => {
  it("uses linked cells for splits and observed cells for independent status proportions", () => {
    const metrics = evidenceMetrics(evidence)!;
    expect(metrics.linkedCount).toBe(60);
    expect(metrics.disagreement).toBeCloseTo(1 / 60);
    expect(metrics.nilShare).toBe(0.1);
    expect(metrics.absentShare).toBe(0.15);
    expect(metrics.noCandidateShare).toBe(0.5);
    expect(metrics.unavailableCount).toBe(20);
    expect(evidenceMetrics(undefined)).toBeNull();
    expect(evidenceMetrics({ ...evidence, observed_count: 0 })).toBeNull();
  });

  it("preserves proportional ribbon thickness and positions small gaps without inflating counts", () => {
    const ribbons = assignmentRibbons(evidence);
    // 60 linked cells plus 20 with no link (8 NIL + 12 without a prediction): shares of all 80.
    expect(ribbons[0].share).toBe(59 / 80);
    expect(ribbons[1].share).toBe(1 / 80);
    expect(ribbons[2]).toMatchObject({ id: "__no_link__", count: 20, noLink: true, share: 20 / 80 });
    expect(ribbons[0].height / ribbons[1].height).toBeCloseTo(59);
    expect(ribbons.reduce((sum, ribbon) => sum + ribbon.height, 0)).toBeCloseTo(20);
    expect(ribbons[1].targetY).toBeGreaterThan(ribbons[0].targetY + ribbons[0].height);
    expect(assignmentRibbons({ ...evidence, current_links: [] })).toEqual([]);
    expect(gapPosition(0)).toBe(0);
    expect(gapPosition(1)).toBe(1);
    expect(gapPosition(0.02)).toBeGreaterThan(0.2);
    expect(gapPosition(0.03)).toBeGreaterThan(gapPosition(0.02));
  });

  it("groups a long tail while preserving total frequency and leaving source data intact", () => {
    const links = [1, 2, 3, 4, 5, 6].map(count => ({ id: String(count), label: String(count), count }));
    const points = assignmentRibbons({ ...evidence, current_links: links });
    expect(points).toHaveLength(5);
    expect(points[3].label).toBe("3 other entities");
    expect(points[3].aggregate).toBe(true);
    expect(points[3].count).toBe(6);
    expect(points[4]).toMatchObject({ noLink: true, count: 20 });
    expect(points.reduce((sum, point) => sum + point.count, 0)).toBe(41);
    expect(links[0].count).toBe(1);
  });

  it("filters unlinked counts separately from cache availability and supports explicit unknown metrics", () => {
    expect(queueMetricValue(task, "missing")).toBe(20);
    expect(candidateCoverage(task)).toBe("present");
    expect(taskMatchesBrushes(task, { missing: [20, 20] }, [], "present")).toBe(true);
    expect(taskMatchesBrushes(task, { missing: [0, 19] })).toBe(false);
    const noCache = { ...task, review_evidence: { ...evidence, candidates: [], no_candidate_count: 80 } };
    expect(queueMetricValue(noCache, "missing")).toBe(20);
    expect(taskMatchesBrushes(noCache, { missing: [20, 20] }, [], "absent")).toBe(true);
    const noLinks = { ...task, review_evidence: { ...evidence, current_links: [] } };
    expect(queueMetricValue(noLinks, "split")).toBeNull();
    expect(taskMatchesBrushes(noLinks, {}, ["split"])).toBe(true);
    expect(taskMatchesBrushes(noLinks, { split: [0, 100] })).toBe(false);
    expect(taskMatchesBrushes(task, {}, ["split"])).toBe(false);
    expect(candidateCoverage({ ...task, review_evidence: undefined })).toBe("unknown");
  });
});
