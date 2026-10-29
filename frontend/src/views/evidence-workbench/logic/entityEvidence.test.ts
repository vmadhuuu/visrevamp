import { describe, expect, it } from "vitest";
import type { AnnotationCase, RuntimeCandidate } from "../../../types";
import { buildEntityEvidence } from "./entityEvidence";

// Source rows and entity wording below are recorded in the MAmmoTab workflow screenshot and
// docs/benchmarks/agent-repair-context-pilot/data/{payloads.jsonl,case_review_88.csv}.
// These are visual-design stress cases, not gold labels or a benchmark result.
function entity(id: string, label: string, description = "", aliases: string[] = []): RuntimeCandidate {
  return { entity_id: id, uri: /^Q\d+$/.test(id) ? `https://www.wikidata.org/wiki/${id}` : null, label, description, aliases, types: [], kg_source: "Wikidata", evidence: {} };
}
function annotation(surface: string, target: number, headers: string[], values: string[], current: RuntimeCandidate, alternative: RuntimeCandidate | null): AnnotationCase {
  return { annotation_id: `${surface}-${target}`, dataset_id: "mammotab25", table_id: "recorded-case", row_index: 0, column_index: target, surface_value: surface,
    current_predicted_entity: current, candidate_entities: alternative ? [current, alternative] : [current], row_context: { values }, column_context: {}, table_context: { headers },
    risk_signals: {}, related_case_ids: [], region_ids: [], review_status: "flagged", dataset_metadata: {} };
}

describe("adaptive source-to-entity evidence", () => {
  it("puts a comparable J2 League edition-year conflict ahead of shared name agreement", () => {
    const current = entity("Q3805121", "J2 League", "second level of association football in Japan");
    const alternative = entity("fixture:2021-j2", "2021 J2 League", "23rd season of the J2 League");
    const item = annotation("J2 League", 1, ["Season", "League", "Apps"], ["2001", "J2 League", "31"], current, alternative);
    const result = buildEntityEvidence(item, current, alternative);
    expect(result.visible[0].id).toBe("year");
    expect(result.visible[0].current.state).toBe("unknown");
    expect(result.visible[0].alternative.state).toBe("conflict");
    expect(result.visible.find(row => row.id === "name")?.priority).toBe("shared");
  });

  it("keeps Ford brand versus company unresolved when Make is only a suggestive header", () => {
    const current = entity("Q44294", "Ford Motor Company", "American multinational automotive company", ["Ford"]);
    const alternative = entity("Q20827633", "Ford", "car brand owned by Ford Motor Company");
    const item = annotation("Ford", 3, ["#", "Driver", "Team", "Make", "Sponsor"], ["97", "Kurt Busch", "Roush Racing", "Ford", "Sharpie Metallic Silver"], current, alternative);
    const result = buildEntityEvidence(item, current, alternative);
    expect(result.hasDistinction).toBe(false);
    expect(result.visible.map(row => row.id)).toEqual(["name"]);
    expect(result.unverified.some(row => row.id === "column")).toBe(true);
  });

  it("does not resolve two George Reeves identities from a shared name", () => {
    const current = entity("Q342537", "George Reeves", "American actor (1914–1959)");
    const alternative = entity("Q110040889", "George Reeves", "English pianist (1893-1960)");
    const item = annotation("George Reeves", 2, ["Actor", "Motion Picture", "Character"], ["Ben Affleck", "Hollywoodland", "George Reeves"], current, alternative);
    const result = buildEntityEvidence(item, current, alternative);
    expect(result.hasDistinction).toBe(false);
    expect(result.visible[0].id).toBe("name");
    expect(result.visible[0].priority).toBe("shared");
  });

  it("shows Aligarh's constituency header as one-sided lexical context, without declaring a type conflict", () => {
    const current = entity("Q201832", "Aligarh", "city in Aligarh district of Uttar Pradesh, India");
    const alternative = entity("Q371869", "Aligarh Lok Sabha constituency");
    const item = annotation("Aligarh", 0, ["Constituency", "Member", "Party"], ["Aligarh", "Satya Pal Malik", "Janata Dal"], current, alternative);
    const result = buildEntityEvidence(item, current, alternative);
    expect(result.visible[0].id).toBe("column");
    expect(result.visible[0].current.state).toBe("unknown");
    expect(result.visible[0].alternative.state).toBe("match");
    expect(result.visible.every(row => row.current.state !== "conflict" && row.alternative.state !== "conflict")).toBe(true);
  });

  it("leaves Saint-Maurice unresolved without a source location", () => {
    const current = entity("Q3462963", "Saint-Maurice", "former federal electoral district in Quebec, Canada");
    const alternative = entity("Q274327", "Saint-Maurice", "commune in Val-de-Marne, France");
    const item = annotation("Saint-Maurice", 2, ["", "Name", "Party"], ["Georges-Isidore Delisle", "Liberal", "Saint-Maurice"], current, alternative);
    const result = buildEntityEvidence(item, current, alternative);
    expect(result.hasDistinction).toBe(false);
    expect(result.visible.map(row => row.id)).toEqual(["name"]);
  });

  it("does not turn a filename and missing alternative into an asserted NIL answer", () => {
    const current = entity("Q877964", "Nami", "fictional character from One Piece");
    const item = annotation("Nami_face.jpg", 0, ["File"], ["Nami_face.jpg"], current, null);
    const result = buildEntityEvidence(item, current, null);
    expect(result.hasDistinction).toBe(false);
    expect(result.visible).toEqual([]);
    expect(result.unverified.some(row => row.id === "column")).toBe(true);
  });
});
