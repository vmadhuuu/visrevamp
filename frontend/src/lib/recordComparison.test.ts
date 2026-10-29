import { describe, expect, it } from "vitest";
import type { AnnotationCase } from "../types";
import { compareRecords, rankRelatedRecords, recordValuesByHeader } from "./recordComparison";

function record(id: string, values: unknown[], entity: string, table = `table-${id}`): AnnotationCase {
  return {
    annotation_id: id, dataset_id: "dataset", table_id: table, row_index: 0, column_index: 0,
    surface_value: String(values[0]),
    current_predicted_entity: { entity_id: entity, uri: `kg:${entity}`, label: entity, kg_source: "Wikidata" },
    candidate_entities: [], row_context: { values }, table_context: { headers: ["name", "kind", "place"] }, column_context: {}, risk_signals: {}, related_case_ids: [], region_ids: [], review_status: "flagged", dataset_metadata: {},
  };
}

describe("record comparison", () => {
  it("compares only observable aligned header/value fields and excludes the target field", () => {
    const focus = record("focus", ["Mercury", "planet", "Solar System"], "planet");
    const related = record("related", ["Mercury", "planet", "Solar System"], "planet");
    const relationship = compareRecords(focus, related);
    expect(relationship.sameMention).toBe(true);
    expect(relationship.sameEntity).toBe(true);
    expect(relationship.sharedFields).toEqual(["kind", "place"]);
  });

  it("aligns fields by stored header rather than transient column position", () => {
    const focus = record("focus", ["Mercury", "planet", "Solar System"], "planet");
    const reordered = { ...record("reordered", ["Solar System", "Mercury", "planet"], "element"), table_context: { headers: ["place", "name", "kind"] }, column_index: 1 };
    expect(recordValuesByHeader(reordered).get("kind")).toBe("planet");
    expect(compareRecords(focus, reordered).sharedFields).toEqual(["kind", "place"]);
  });

  it("ranks exact contextual evidence without manufacturing a composite similarity score", () => {
    const focus = record("focus", ["Mercury", "planet", "Solar System"], "planet");
    const weak = record("weak", ["Mercury", "element", "laboratory"], "element");
    const strong = record("strong", ["Mercury", "planet", "Solar System"], "planet");
    const ranked = rankRelatedRecords(focus, [weak, strong]);
    expect(ranked.map((item) => item.candidate.annotation_id)).toEqual(["strong", "weak"]);
    expect(ranked[0].relationship.sharedFields).toHaveLength(2);
    expect(ranked[0].relationship).not.toHaveProperty("score");
  });
});
