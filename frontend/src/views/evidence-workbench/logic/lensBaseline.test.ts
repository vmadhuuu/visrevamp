import { describe, expect, it } from "vitest";
import type { AnnotationCase } from "../../../types";
import { partitionCandidates } from "./entityPartition";
import { baselineWorkspace, withRecordedChecks } from "./lensBaseline";

const entity = (id: string, label: string, description: string) => ({ entity_id: id, label, description, aliases: [], types: [], evidence: {}, kg_source: "Wikidata" });
const item: AnnotationCase = {
  annotation_id: "recorded:J2", dataset_id: "recorded", table_id: "T", row_index: 3, column_index: 2, surface_value: "J2 League",
  current_predicted_entity: entity("Q1", "J2 League", "football league"), candidate_entities: [entity("Q1", "J2 League", "football league"), entity("Q2", "2021 J2 League", "23rd season")],
  row_context: { values: ["2001", "Ventforet Kofu", "J2 League"] }, column_context: {}, table_context: { headers: ["Season", "Club", "League"] },
  risk_signals: {}, related_case_ids: [], region_ids: [], review_status: "flagged", dataset_metadata: {},
};

describe("recorded-check baseline", () => {
  it("draws a conflicting check as a connection but never excludes a candidate", () => {
    const baseline = baselineWorkspace(item, partitionCandidates(item));
    const season = baseline.relationships?.find(relation => relation.comparator === "check_conflict");
    expect(season).toMatchObject({ left: { label: "Season check", value: "2001", column: 0 }, members: [{ candidate_id: "Q2", status: "contradicted" }] });
    expect(baseline.candidate_effect.map(effect => effect.group)).toEqual(["plausible", "plausible"]);
    expect(baseline.summary_status).toMatchObject({ remaining: 2, excluded_by_fact: 0, readiness: "not_narrowed" });
  });

  it("adds a recorded check to the AI workspace only for an attribute the AI did not compare", () => {
    const baseline = baselineWorkspace(item, partitionCandidates(item));
    const season = baseline.relationships!.find(relation => relation.comparator === "check_conflict")!;
    const comparedSeason = { ...baseline, relationships: [{ ...season, id: "ai", comparator: "differs" as const, left: { ...season.left, source: "row_cell" as const, label: "Season" } }] };
    expect(withRecordedChecks(comparedSeason, baseline).relationships!.some(relation => relation.left.label === "Season check")).toBe(false);
    expect(withRecordedChecks({ ...baseline, relationships: [] }, baseline).relationships!.some(relation => relation.left.label === "Season check")).toBe(true);
  });
});
