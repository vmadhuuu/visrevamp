import { describe, expect, it } from "vitest";
import type { AnnotationCase, RuntimeCandidate } from "../types";
import { buildEntityHighlight } from "./entityHighlight";

function entity(id: string): RuntimeCandidate {
  return { entity_id: id, uri: `kg:${id}`, label: id, kg_source: "Wikidata", aliases: [], types: [], evidence: {} };
}

function annotation(id: string, current: string | null, candidates: string[]): AnnotationCase {
  return {
    annotation_id: id, dataset_id: "d", table_id: "t", row_index: 0, column_index: 0, surface_value: "J2 League",
    current_predicted_entity: current ? entity(current) : null, candidate_entities: candidates.map(entity),
    row_context: {}, column_context: {}, table_context: {}, risk_signals: {}, related_case_ids: [], region_ids: [], review_status: "flagged", dataset_metadata: {},
  };
}

describe("entity highlight for views 2 and 3", () => {
  it("separates cases already linked to the entity from cases that only list it as a candidate", () => {
    const cases = [
      annotation("selected", "J2", ["J2", "J2-2021"]),
      annotation("linked", "J2-2021", ["J2-2021"]),
      annotation("listed", "J2", ["J2", "J2-2021"]),
      annotation("unrelated", "J2", ["J2"]),
      annotation("unplotted", "J2-2021", ["J2-2021"]),
    ];
    const plotted = new Set(["selected", "linked", "listed", "unrelated"]);
    const result = buildEntityHighlight(cases, plotted, "selected", { id: "kg:J2-2021", label: "2021 J2 League" });

    expect(result.label).toBe("2021 J2 League");
    expect([...result.linkedIds]).toEqual(["linked"]);
    expect([...result.candidateIds]).toEqual(["listed"]);
  });
});
