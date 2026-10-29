import { describe, expect, it } from "vitest";
import type { AnnotationCase, BoundaryHypothesis } from "../../../types";
import { clueCondition, evaluateBoundaryClue } from "./boundaryClue";

const cell = (id: string, headers: string[], values: string[]): AnnotationCase => ({
  annotation_id: id, dataset_id: "d", table_id: `t-${id}`, row_index: 0, column_index: headers.length - 1, surface_value: "J2 League",
  current_predicted_entity: null, candidate_entities: [], row_context: { values }, column_context: {}, table_context: { headers },
  risk_signals: {}, related_case_ids: [], region_ids: [], review_status: "flagged", dataset_metadata: {},
});
const season: BoundaryHypothesis = { column: 0, header: "Season", value: "2001", distinguishes: "season year", candidate_ids: ["Q2001"], why: "This row's Season dates the edition." };

describe("boundary clue", () => {
  it("splits the population by each cell's own Season: same, other, or no Season to compare", () => {
    const seed = cell("seed", ["Season", "Club", "League"], ["2001", "Kofu", "J2 League"]);
    const cases = [seed, cell("a", ["Season", "Club", "League"], ["2001", "Mito", "J2 League"]), cell("b", ["Season", "Club", "League"], ["2015", "Kofu", "J2 League"]),
      cell("c", ["Season", "League"], ["2015", "J2 League"]), cell("d", ["Club", "League"], ["Kofu", "J2 League"]), cell("e", ["Season", "League"], ["", "J2 League"])];
    const clue = evaluateBoundaryClue(season, seed, cases);
    expect(clue).toMatchObject({ header: "Season", value: "2001", comparable: true, same: ["seed", "a"], differ: ["b", "c"], missing: ["d", "e"] });
    expect(clue.otherValues).toEqual([{ value: "2015", count: 2 }]);
    expect(clueCondition(clue)).toMatchObject({ field: "row_value", header: "Season", operator: "equals", value: "2001" });
  });

  it("never treats a generic header as the same field across tables", () => {
    const seed = cell("seed", ["col0", "col1"], ["2001", "J2 League"]);
    const clue = evaluateBoundaryClue({ ...season, header: "col0" }, seed, [seed, cell("x", ["col0", "col1"], ["2001", "J2 League"])]);
    expect(clue.comparable).toBe(false);
    expect(clue.same).toEqual([]);
    expect(clue.missing).toEqual(["seed", "x"]);
  });
});
