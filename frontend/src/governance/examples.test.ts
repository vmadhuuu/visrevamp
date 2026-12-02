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
      "Say what the target is: name one entity, or tick “Read the target from each mention's context” when it differs per mention (e.g. who a pronoun refers to).",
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

describe("fromBody", () => {
  it("accepts a reading written as text that omits empty lists (a literal constraint without a map)", async () => {
    const { fromBody, compose, emptyDraft } = await import("./examples");
    const draft = fromBody({
      summary: "s", applies_when: [], outside_scope: [], abstain_when: "",
      target: { description: "the team", instance_of: [], clause: "", constraints: [{ properties: ["P1532"], compare: "entity", clause: "", value: { source: "literal", entity: { id: "Q21", label: "England" }, parse: "entity" } }] },
    } as never, emptyDraft());
    expect(draft.then.constraints[0].value.map).toEqual([]);
    expect(draft.then.assumptions).toEqual([]);
    expect(() => compose(draft)).not.toThrow();
  });
});

describe("a named target", () => {
  it("needs no constraint, round-trips through the builder and is sent as named", () => {
    const draft = { ...emptyDraft(), statement: "people is people", when: [{ field: "surface", key: null, op: "in", values: ["people"], clause: "", origin: "" }],
      then: { ...emptyDraft().then, description: "people", entity: { id: "Q2472587", label: "people" }, constraints: [] } } as Draft;
    expect(missing(draft)).toEqual([]);
    const { body } = compose(draft);
    expect(body.target.entity).toEqual({ id: "Q2472587", label: "people" });
    expect(body.target.constraints).toEqual([]);
    expect(fromBody(body, emptyDraft()).then.entity).toEqual({ id: "Q2472587", label: "people" });
    expect(missing({ ...draft, then: { ...draft.then, entity: { id: "people", label: "" } } })).toContain("A named entity needs its Wikidata id (Q…) and label.");
  });
});

describe("a contextual target", () => {
  // Reddit “he”: the referent differs per mention, so no entity or constraint can name it.
  const reading = {
    summary: "Link “he” to the person it refers to", applies_when: [{ field: "surface", key: null, op: "in", values: ["he"], clause: "surface is “he”" }],
    outside_scope: [], abstain_when: "the person cannot be identified", assumptions: [],
    target: { description: "the person “he” refers to", instance_of: [{ id: "Q5", label: "human" }], constraints: [], contextual: true, clause: "the person" },
    semantic_requirements: [{ kind: "applicability", text: "used as a personal pronoun, with the person identifiable from the comment or thread", clause: "" }],
  };

  it("keeps the AI's contextual target and requirements, so the reading can be previewed without a Q-id", () => {
    const draft = { ...fromBody(reading as never, emptyDraft()), statement: reading.summary };
    expect(draft.then.contextual).toBe(true);
    expect(missing(draft)).toEqual([]);
    const { body } = compose(draft);
    expect(body.target.contextual).toBe(true);
    expect(body.target.entity).toBeNull();
    expect(body.semantic_requirements).toEqual(reading.semantic_requirements);
  });

  it("is left out of a reading that is not contextual, as the backend serialises it", () => {
    const { body } = compose({ ...emptyDraft(), statement: "s" });
    expect("contextual" in body.target).toBe(false);
    expect("semantic_requirements" in body).toBe(false);
  });
});
