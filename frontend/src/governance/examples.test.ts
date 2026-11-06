/** Teach by examples: the builder's structure becomes the same convention text + interpretation body. */
import { describe, expect, it } from "vitest";
import biodivtab from "../../../backend/app/reference_planner/fixtures/biodivtab-actinobacteria.json";
import england from "../../../backend/app/reference_planner/fixtures/england.json";
import recorded from "../test/compilationFixture.json";
import type { InterpretationBody, PlanCase } from "../types";
import { blankConstraint, compose, emptyDraft, fieldOptions, fromBody, missing, type Draft } from "./examples";

const taughtBody = recorded.taught.body as unknown as InterpretationBody;

describe("compose", () => {
  it("writes each condition, constraint and the target into the text it authorizes, so every clause is quoted verbatim", () => {
    const draft = fromBody(taughtBody, { ...emptyDraft(), statement: "A taxon name links to the taxon of its column's rank." });
    const { convention, body } = compose(draft);
    const text = [convention.statement, convention.applies_when, convention.granularity, convention.authority, convention.exceptions].join("\n");
    for (const clause of [...body.applies_when, ...body.outside_scope, ...body.target.constraints].map((e) => e.clause).concat(body.target.clause)) {
      expect(clause).not.toBe("");
      expect(text).toContain(clause);
    }
    expect(convention.applies_when).toBe("column_header is one of “phylum”, “class”");
    expect(body.target.constraints.map((c) => [c.properties, c.compare])).toEqual([[["P225"], "text"], [["P105"], "entity"]]);
    expect(convention.authority).toBe("taught by marked examples");
  });

  it("drops incomplete conditions and constraints rather than sending them, and says what is missing", () => {
    const draft: Draft = { ...emptyDraft(), when: [{ field: "feature", key: "desk", op: "in", values: [" ", ""], clause: "" }] };
    expect(missing(draft)).toEqual([
      "Say in words what the examples should mean.",
      "Add at least one complete WHEN condition.",
      "Describe the intended target (THEN).",
      "Give the target at least one Wikidata property constraint (e.g. P225 for a taxon name).",
    ]);
    const { body } = compose({ ...draft, then: { ...draft.then, constraints: [blankConstraint()] } });
    expect(body.applies_when).toEqual([]);
    expect(body.target.constraints).toEqual([]);
  });

  it("names occurrences as exceptions by stable id, never by position", () => {
    const draft = { ...fromBody(taughtBody, emptyDraft()), statement: "x", exceptions: [{ occurrence_id: "biodivtab:t:3:4", reason: "r", origin: "example" }] };
    const { convention, body } = compose(draft);
    expect(body.exceptions).toEqual([{ occurrence_id: "biodivtab:t:3:4", reason: "r", origin: "example" }]);
    expect(convention.exceptions).toBe("1 occurrence named as exceptions");
  });
});

describe("fieldOptions", () => {
  it("offers a table's features and row columns, and a text's document title, never a label", () => {
    const table = fieldOptions(biodivtab as unknown as PlanCase).map((o) => o.value);
    expect(table).toContain("feature:column_header");
    expect(table).toContain("row:genus");
    expect(table).not.toContain("document_title");
    const text = fieldOptions(england as unknown as PlanCase).map((o) => o.value);
    expect(text).toContain("feature:desk");
    expect(text).toContain("document_title");
    expect(text.some((value) => value.startsWith("row:"))).toBe(false);
  });
});
