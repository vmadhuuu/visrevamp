/**
 * View 2's source × mention model on every text fixture the backend ships (AIDA, MSNBC, Reddit and the
 * stress cases), discovered from the fixture folder: nothing here names a dataset, mention or entity.
 */
import { describe, expect, it } from "vitest";
import type { PlanCase } from "../types";
import { labelKey } from "./decisionForm";
import { matrixUseful, panelSupport, sourceLabel, sourceMatrix } from "./inspection";
import { currentLabel, groupingOptions, sourceRoles } from "./model";

const fixtures = Object.values(import.meta.glob("../../../backend/app/reference_planner/fixtures/*.json", { eager: true, import: "default" })) as PlanCase[];
const text = fixtures.filter((item) => item.occurrences?.some((o) => o.context?.left !== undefined));
// Reviewer-visible annotator panels: no shipped fixture has one any more (Reddit's panel is evaluation
// gold, withheld), so a synthetic panel (test data, not a dataset's) exercises the feature.
const synthetic: PlanCase = (() => {
  const base = text.find((item) => item.occurrences.length >= 2)!;
  return { ...base, id: "synthetic-panel", occurrences: base.occurrences.map((o, index) => index ? o : {
    ...o, panel: { size: 3, marked_by: 2, disagreement: "mixed", votes: [
      { label: currentLabel(base, o), annotators: 1, surface: o.surface }, { label: { kind: "nil" }, annotators: 2, surface: o.surface }] } }) };
})();
const panelled = [...text, synthetic];

describe("source × mention matrix", () => {
  it("gives every source one cell per mention, compared with the annotation under review", () => {
    for (const planCase of text) {
      const grouping = groupingOptions(planCase)[0];
      const { blocks, rows } = sourceMatrix(planCase, grouping);
      expect(blocks.flatMap((block) => block.occurrences).map((o) => o.id).sort()).toEqual(planCase.occurrences.map((o) => o.id).sort());
      expect(rows.map((row) => row.role.name)).toEqual(sourceRoles(planCase).map((role) => role.name));
      for (const row of rows) for (const occurrence of planCase.occurrences) {
        const cell = row.cells.get(occurrence.id)!;
        const label = sourceLabel(planCase, occurrence, row.role.name);
        if (row.role.kind === "working") expect(cell.state).toBe("current");
        else if (!label) expect(cell.state).toBe("missing");
        else if (labelKey(label) === labelKey(currentLabel(planCase, occurrence))) expect(cell.state).toBe("agree");
        else expect(cell.state).toBe(label.kind === "nil" ? "nil" : "differs");
      }
    }
  });

  it("uses only a panel's published aggregate counts, and only when the data have a panel", () => {
    const withPanel = panelled.filter((item) => item.occurrences.some((o) => o.panel));
    expect(withPanel).toEqual([synthetic]);
    for (const planCase of panelled) {
      const { panel } = sourceMatrix(planCase, groupingOptions(planCase)[0]);
      expect(Boolean(panel)).toBe(withPanel.includes(planCase));
      for (const occurrence of planCase.occurrences) {
        if (!occurrence.panel) continue;
        const cell = panel!.get(occurrence.id)!;
        const key = labelKey(currentLabel(planCase, occurrence));
        expect(cell.chose).toBe(Math.min(occurrence.panel.size, occurrence.panel.votes.filter((v) => labelKey(v.label) === key).reduce((s, v) => s + v.annotators, 0)));
        expect(cell).toEqual({ chose: cell.chose, marked: occurrence.panel.marked_by, size: occurrence.panel.size }); // counts, no identities
      }
    }
  });

  it("gives View 2 a panel's counts per label and for no mention, never more than the panel or than recorded", () => {
    for (const planCase of panelled) for (const occurrence of planCase.occurrences) {
      const support = panelSupport(planCase, occurrence);
      if (!occurrence.panel) { expect(support).toBeNull(); continue; }
      const { size, marked_by, votes } = occurrence.panel;
      expect(support!.unmarked).toBe(size - marked_by);
      expect(support!.labels.map((entry) => entry.key).sort()).toEqual([...new Set(votes.map((vote) => labelKey(vote.label)))].sort());
      for (const entry of support!.labels) {
        const recorded = votes.filter((vote) => labelKey(vote.label) === entry.key).reduce((sum, vote) => sum + vote.annotators, 0);
        expect(entry.annotators).toBe(Math.min(size, recorded));
        expect(entry.current).toBe(entry.key === labelKey(currentLabel(planCase, occurrence)));
      }
      if (support!.labels.some((entry) => entry.current)) expect(support!.labels[0].current).toBe(true); // the label under review first
    }
  });

  it("is offered only when it shows more than one mention's interpretation cards", () => {
    const planCase = text[0];
    const one: PlanCase = { ...planCase, occurrences: planCase.occurrences.slice(0, 1) };
    expect(matrixUseful(one)).toBe(false);
    const single: PlanCase = { ...planCase, occurrences: planCase.occurrences.map((o) => ({
      ...o, references: { [planCase.working_reference]: currentLabel(planCase, o) }, predictions: [], panel: undefined })) };
    expect(matrixUseful(single)).toBe(false);
    // Real data: offered wherever a second source or a panel exists; an AI-only case (no reference,
    // no other prediction) has a single row that would repeat the mention strip.
    for (const item of text)
      expect(matrixUseful(item)).toBe(item.occurrences.length >= 2 && (sourceRoles(item).length >= 2 || item.occurrences.some((o) => o.panel)));
    expect(text.some((item) => sourceRoles(item).length === 1 && !matrixUseful(item))).toBe(true);
  });
});
