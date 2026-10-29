import { describe, expect, it } from "vitest";
import type { AnnotationCase, RuntimeCandidate } from "../../../types";
import { candidateGroups, dimensionContribution, partitionCandidates, partitionDimensions } from "./entityPartition";

const entity = (id: string, label: string, description = "", aliases: string[] = []): RuntimeCandidate => ({ entity_id: id, label, description, aliases, types: [], evidence: {}, kg_source: "Wikidata" });
function caseOf(surface: string, target: number, headers: string[], values: string[], candidates: RuntimeCandidate[]): AnnotationCase {
  return { annotation_id: surface, dataset_id: "recorded", table_id: "recorded", row_index: 0, column_index: target, surface_value: surface,
    current_predicted_entity: candidates[0], candidate_entities: candidates, row_context: { values }, column_context: {}, table_context: { headers },
    risk_signals: {}, related_case_ids: [], region_ids: [], review_status: "flagged", dataset_metadata: {} };
}

describe("source-backed candidate partitions", () => {
  it("exposes J2 season conflicts while retaining the generic league as unknown", () => {
    const item = caseOf("J2 League", 2, ["Season", "Club", "League"], ["2001", "Ventforet Kofu", "J2 League"], [
      entity("Q3805121", "J2 League"), entity("2015", "2015 J2 League"), entity("2018", "2018 J2 League"), entity("2021", "2021 J2 League"),
    ]);
    const candidates = partitionCandidates(item);
    const dims = partitionDimensions(item, candidates);
    expect(dims.map(dimension => dimension.id)).toEqual(["name", "year"]);
    expect(candidateGroups(candidates, dims, ["name"])).toHaveLength(1);
    const groups = candidateGroups(candidates, dims, ["name", "year"]);
    expect(groups.find(group => group.states.includes("conflict"))?.candidates).toHaveLength(3);
    expect(groups.find(group => group.states.includes("unknown"))?.candidates).toHaveLength(1);
    expect(dimensionContribution(candidates, dims, ["name", "year"])).toContain("3 explicit conflicts");
  });

  it("treats ABC's absent alias as unknown and leaves the program relation for investigation", () => {
    const item = caseOf("ABC", 4, ["Year", "Actor", "Role", "Program", "Network"], ["1976 (34th)", "Ed Asner", "Axel Jordache", "Rich Man, Poor Man", "ABC"], [
      entity("Q169889", "American Broadcasting Company", "television network", ["ABC"]), entity("Q781365", "Australian Broadcasting Corporation", "national broadcaster"),
    ]);
    const candidates = partitionCandidates(item);
    const dims = partitionDimensions(item, candidates);
    expect(dims.map(dimension => dimension.id)).toEqual(["name"]);
    expect(candidateGroups(candidates, dims, ["name"])).toHaveLength(2);
    expect(dimensionContribution(candidates, dims, ["name"])).toContain("no candidate excluded");
  });

  it("does not invent type or relationship partitions in the other recorded cases", () => {
    const samples = [
      caseOf("Ford", 3, ["#", "Driver", "Team", "Make", "Sponsor"], ["97", "Kurt Busch", "Roush Racing", "Ford", "Sharpie Metallic Silver"], [entity("company", "Ford Motor Company", "automotive company", ["Ford"]), entity("brand", "Ford", "car brand")]),
      caseOf("George Reeves", 2, ["Actor", "Motion Picture", "Character"], ["Ben Affleck", "Hollywoodland", "George Reeves"], [entity("actor", "George Reeves", "American actor"), entity("pianist", "George Reeves", "English pianist")]),
      caseOf("Aligarh", 0, ["Constituency", "Member", "Party"], ["Aligarh", "Satya Pal Malik", "Janata Dal"], [entity("city", "Aligarh", "city"), entity("seat", "Aligarh Lok Sabha constituency", "constituency")]),
      caseOf("Saint-Maurice", 2, ["", "Name", "Party"], ["Georges-Isidore Delisle", "Liberal", "Saint-Maurice"], [entity("district", "Saint-Maurice", "district in Quebec"), entity("commune", "Saint-Maurice", "commune in France")]),
    ];
    for (const item of samples) {
      const candidates = partitionCandidates(item);
      const dims = partitionDimensions(item, candidates);
      expect(dims.map(dimension => dimension.id)).toEqual(["name"]);
      expect(candidateGroups(candidates, dims, ["name"]).every(group => !group.states.includes("conflict"))).toBe(true);
    }
  });

  it("does not assert a partition or NIL answer for Nami's lone current link", () => {
    const item = caseOf("Nami_face.jpg", 0, ["File"], ["Nami_face.jpg"], [entity("Q877964", "Nami", "fictional character")]);
    const candidates = partitionCandidates(item);
    expect(partitionDimensions(item, candidates).map(dimension => dimension.id)).toEqual(["name"]);
    expect(candidateGroups(candidates, partitionDimensions(item, candidates), ["name"])).toHaveLength(1);
  });

  it("does not use a target column header as type evidence without verified header provenance", () => {
    const item = caseOf("Arthropoda", 0, ["Phylum"], ["Arthropoda"], [
      { ...entity("Q1360", "Arthropoda"), types: ["Phylum"] },
      entity("Q1", "Arthropoda"),
    ]);
    expect(partitionDimensions(item, partitionCandidates(item)).map(dimension => dimension.id)).toEqual(["name"]);
    item.table_context.source_header_provenance = { verified: true };
    expect(partitionDimensions(item, partitionCandidates(item)).map(dimension => dimension.id)).toEqual(["name", "type"]);
  });
});
