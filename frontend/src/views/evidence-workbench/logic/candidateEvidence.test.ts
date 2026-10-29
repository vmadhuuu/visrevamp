import { describe, expect, it } from "vitest";
import type { AnnotationCase, RuntimeCandidate } from "../../../types";
import { buildCandidateEvidenceModel, candidateRowChecks } from "./candidateEvidence";
import { buildCandidateSignalModel } from "./candidateSignals";

function candidate(id: string, label: string, description: string, types: string[] = []): RuntimeCandidate {
  return {
    entity_id: id,
    uri: `kg:${id}`,
    label,
    aliases: [],
    description,
    types,
    kg_source: "Wikidata",
    evidence: { retrieval_rank: Number(id.slice(1)), retrieval_score: 0.8 },
  };
}

function annotation(candidates: RuntimeCandidate[]): AnnotationCase {
  return {
    annotation_id: "case-1",
    dataset_id: "dataset-1",
    table_id: "table-1",
    row_index: 1,
    column_index: 0,
    surface_value: "Mercury",
    current_predicted_entity: candidates[0],
    candidate_entities: candidates,
    row_context: { headers: ["name", "classification", "orbit"], values: ["Mercury", "terrestrial planet", "Sun"] },
    column_context: { header: "name" },
    table_context: { caption: "Planets of the solar system" },
    risk_signals: {},
    related_case_ids: [],
    region_ids: [],
    review_status: "flagged",
    dataset_metadata: {},
  };
}

describe("candidate evidence landscape", () => {
  it("keeps name, context, and stored ranking evidence as separate observable measures", () => {
    const candidates = [
      candidate("Q1", "Mercury", "small terrestrial planet orbiting the Sun", ["planet"]),
      candidate("Q2", "Mercury Records", "American record label", ["business"]),
      candidate("Q3", "Mercury", "chemical element", ["element"]),
    ];
    const item = annotation(candidates);
    const signals = buildCandidateSignalModel(candidates, item.current_predicted_entity);
    const evidence = buildCandidateEvidenceModel(item, signals.rows);

    expect(evidence.rows[0].nameOverlap).toBe(1);
    expect(evidence.rows[0].contextOverlap).toBeGreaterThan(evidence.rows[1].contextOverlap ?? 0);
    expect(evidence.rows[0].sharedContextTerms).toEqual(expect.arrayContaining(["planet", "sun"]));
    expect(evidence.rows[0].sourceContextTerms).toEqual(expect.arrayContaining(["orbit", "planet", "sun"]));
    expect(evidence.rows[0].candidateContextTerms).toEqual(expect.arrayContaining(["orbit", "planet", "sun"]));
    expect(evidence.rows[0].score).toBe(0.8);
    expect(evidence.rows[0].levels).toEqual({ name: 2, context: 1, stored: 2 });
    expect(evidence.rows[0].pattern).toBe("mixed");
    expect(evidence.rows[0].signalSpread).toBeCloseTo(0.385, 2);
    expect(evidence.binCounts.name.reduce((total, count) => total + count, 0)).toBe(3);
    expect(evidence.binCounts.stored).toEqual([0, 0, 3]);
  });

  it("marks context as unavailable instead of manufacturing a zero", () => {
    const candidates = [candidate("Q1", "Mercury", "")];
    const item = { ...annotation(candidates), row_context: {}, column_context: {}, table_context: {} };
    const signals = buildCandidateSignalModel(candidates, item.current_predicted_entity);
    const evidence = buildCandidateEvidenceModel(item, signals.rows);

    expect(evidence.rows[0].contextOverlap).toBeNull();
    expect(evidence.rows[0].sourceContextTerms).toEqual([]);
    expect(evidence.rows[0].candidateContextTerms).toEqual([]);
    expect(evidence.rows[0].levels.context).toBeNull();
    expect(evidence.rows[0].pattern).toBe("partial");
  });
});

describe("candidate row check", () => {
  const league = candidate("Q1", "J2 League", "second level of association football in Japan");
  const seasons = ["2021", "2018", "2015"].map((year, index) => ({ ...candidate(`Q${index + 2}`, `${year} J2 League`, "season of the J2 League"), aliases: [`J2 League ${year}`] }));
  const cell = (values: string[], extra: Record<string, unknown> = {}): AnnotationCase => ({ ...annotation([league, ...seasons]), surface_value: "J2 League", row_context: { values, ...extra }, column_context: { header: "col2" }, table_context: { headers: ["col0", "col1", "col2"] } });

  it("flags a candidate whose year contradicts the row, and has nothing to check for the plain league", () => {
    const checks = candidateRowChecks(cell(["2001", "Ventforet Kofu", "J2 League"]), [league, ...seasons]);
    expect(checks[0]).toEqual({ state: "none", term: null, rowTerm: null });
    expect(checks[1]).toEqual({ state: "conflict", term: "2021", rowTerm: "2001" });
    expect(checks.slice(1).every((check) => check.state === "conflict")).toBe(true);
  });

  it("supports the season the row names, and never reads neighbouring rows", () => {
    const checks = candidateRowChecks(cell(["2018", "Kamatamare Sanuki", "J2 League"]), [league, ...seasons]);
    expect(checks.map((check) => check.state)).toEqual(["none", "conflict", "match", "conflict"]);
    expect(checks[2]).toEqual({ state: "match", term: "2018", rowTerm: "2018" });
    const neighbours = candidateRowChecks(cell(["2001", "Ventforet Kofu", "J2 League"], { neighboring_rows: [["2018", "Kamatamare Sanuki", "J2 League"]] }), [league, ...seasons]);
    expect(neighbours[2].state).toBe("conflict");
  });

  it("matches a distinguishing term that is not a year, ignores shared terms and incidental description years", () => {
    const planet = candidate("Q1", "Mercury", "planet founded 1999 of the solar system");
    const element = candidate("Q2", "Mercury", "chemical element of the solar system");
    const item = { ...annotation([planet, element]), row_context: { values: ["Mercury", "chemical element", "2001"] }, column_context: {}, table_context: {} };
    const checks = candidateRowChecks(item, [planet, element]);
    // "solar"/"system" belong to both candidates, so they cannot tell them apart.
    expect(checks[1]).toEqual({ state: "match", term: "chemical", rowTerm: "chemical" });
    // 1999 sits in a description, not the name, so the row's 2001 does not contradict it.
    expect(checks[0].state).toBe("none");
    expect(buildCandidateEvidenceModel(item, buildCandidateSignalModel([planet, element], planet).rows).rows[1].rowCheck.state).toBe("match");
  });
});
