import { describe, expect, it } from "vitest";
import type { AnnotationCase } from "../../../types";
import { partitionCandidates } from "./entityPartition";
import { evidenceQuestionRequest } from "./evidenceQuestions";

const entity = (id: string, label: string, description: string) => ({ entity_id: id, label, description, aliases: [], types: [], evidence: {}, kg_source: "Wikidata" });
const item: AnnotationCase = {
  annotation_id: "recorded:J2", dataset_id: "recorded", table_id: "T", row_index: 3, column_index: 2, surface_value: "J2 League",
  current_predicted_entity: entity("Q1", "J2 League", "football league"), candidate_entities: [entity("Q1", "J2 League", "football league"), entity("Q2", "2021 J2 League", "23rd season")],
  row_context: { values: ["2001", "Ventforet Kofu", "J2 League"], neighboring_rows: [["2000", "Ventforet Kofu", "J2 League"], ["2001", "Ventforet Kofu", "J2 League"], ["2002", "Ventforet Kofu", "J2 League"]], target_row_offset: 1 },
  column_context: {}, table_context: { headers: ["Season", "Club", "League"] }, risk_signals: {}, related_case_ids: [], region_ids: [], review_status: "flagged", dataset_metadata: {},
};

describe("evidence question request", () => {
  it("sends adjacent rows without the selected row, and the deterministic checks already shown", () => {
    const request = evidenceQuestionRequest(item, partitionCandidates(item), { observed_count: 12, total_count: 12,
      current_links: [{ id: "Q1", label: "J2 League", count: 10 }, { id: "Q2", label: "2021 J2 League", count: 2 }] });
    expect(request.neighbor_rows).toEqual([["2000", "Ventforet Kofu", "J2 League"], ["2002", "Ventforet Kofu", "J2 League"]]);
    const season = request.evidence_checks.find(check => check.label === "Season");
    expect(season).toMatchObject({ source_value: "2001", outcomes: { Q1: "unknown", Q2: "conflict" } });
    expect(request.linked_cells).toMatchObject({ observed_count: 12, linked_total: 12, current_links: [{ id: "Q1", count: 10 }, { id: "Q2", count: 2 }] });
  });
});
