import { describe, expect, it } from "vitest";
import { cases } from "../test/referencePlanFixtures";
import { actionKinds, applyAction, buildDraft, emptyForm, kindIdOf, labelKey, labelOptions, MISSING, NIL_KEY, scopeOf, sourceNames, withKind } from "./decisionForm";

const wallStreet = cases["wall-street"];
const seed = wallStreet.occurrences.find((item) => item.id === "aida:1008:0")!;
const form = (patch: Partial<ReturnType<typeof emptyForm>>) => ({ ...emptyForm(wallStreet), rationale: "because", ...patch });

describe("reference decision form", () => {
  it("defaults to adopting the first non-working reference for this mention only", () => {
    const { draft, errors } = buildDraft(form({}), wallStreet, seed);
    expect(errors).toEqual([]);
    expect(draft).toMatchObject({ kind: "select_reference", reference: "cleanconll", scope: { kind: "annotation", occurrence_ids: ["aida:1008:0"] } });
  });

  it("requires a justification for every mention of the surface and context text for a context scope", () => {
    expect(buildDraft(form({ scope: "corpus" }), wallStreet, seed).errors).toEqual([
      "Applying to every “Wall Street” mention needs a written justification."]);
    const corpus = buildDraft(form({ scope: "corpus", justification: "one reference for the surface" }), wallStreet, seed);
    expect(corpus.draft?.scope).toEqual({ kind: "corpus", surface: "Wall Street", justification: "one reference for the surface" });
    expect(buildDraft(form({ scope: "context" }), wallStreet, seed).draft).toBeNull();
    expect(scopeOf(form({ scope: "context", contextText: " stock " }), seed)).toEqual({
      kind: "subgroup", surface: "Wall Street", conditions: [{ field: "context", op: "contains", value: "stock" }] });
    expect(buildDraft(form({ rationale: "  " }), wallStreet, seed).errors).toContain("Give a rationale.");
  });

  it("offers each label once with the sources that give it, plus NIL", () => {
    const options = labelOptions(wallStreet, seed);
    expect(options.map((option) => [option.key, option.sources])).toEqual([
      ["entity:Q13677", ["aida", "prior_linker"]],
      ["entity:Q11690", ["cleanconll", "refined"]],
      ["nil:", []],
    ]);
  });

  it("records a missing target without an id and refuses to forbid one", () => {
    expect(buildDraft(form({ kind: "explicit_label", labelKey: MISSING }), wallStreet, seed).errors).toContain("Describe the target the KB is missing.");
    const missing = buildDraft(form({ kind: "explicit_label", labelKey: MISSING, missingDescription: "Wall Street as a street" }), wallStreet, seed);
    expect(missing.draft?.label).toEqual({ kind: "missing", description: "Wall Street as a street" });
    expect(buildDraft(form({ kind: "forbid_label", labelKey: MISSING, missingDescription: "x" }), wallStreet, seed).errors)
      .toContain("A missing target cannot be forbidden.");
  });

  it("keeps NIL-policy sources in the order chosen and requires at least one", () => {
    expect(sourceNames(wallStreet)).toEqual(["aida", "cleanconll", "refined", "prior_linker"]);
    expect(buildDraft(form({ kind: "nil_policy" }), wallStreet, seed).errors).toContain("List at least one source to link from, in order.");
    const draft = buildDraft(form({ kind: "nil_policy", sources: ["refined", "cleanconll"] }), wallStreet, seed).draft;
    expect(draft).toMatchObject({ nil_policy: "link_from_sources", sources: ["refined", "cleanconll"] });
  });

  it("mirrors the backend label key, so agreement is judged the same way", () => {
    expect(labelKey({ kind: "missing", description: "  Club " })).toBe("missing:club");
    expect(labelKey({ kind: "nil" })).toBe("nil:");
    expect(labelKey(null)).toBe("unresolved");
  });

  it("offers policy choices only where the evidence supports them; nothing needs a second reference", () => {
    const aiOnly = { ...wallStreet, working_reference: "refined", references: {},
      occurrences: wallStreet.occurrences.map((item) => ({ ...item, references: {}, predictions: item.predictions.filter((p) => p.source === "refined") })) };
    expect(actionKinds("policy", aiOnly)).toEqual(["nil_policy", "forbid_label"]); // nothing else to follow
    expect(emptyForm(aiOnly)).toMatchObject({ reference: "", nilPolicy: "keep_nil" });
    expect(applyAction(emptyForm(aiOnly), "policy", null, actionKinds("policy", aiOnly)).kind).toBe("nil_policy");
    expect(buildDraft({ ...applyAction(emptyForm(aiOnly), "policy", null, actionKinds("policy", aiOnly)), rationale: "r" }, aiOnly, aiOnly.occurrences[0]).errors).toEqual([]);
    const oneReference = { ...aiOnly, references: { gold: "one human reference" }, occurrences: aiOnly.occurrences.map((item, index) => ({ ...item, references: { gold: wallStreet.occurrences[index].references.aida } })) };
    expect(actionKinds("policy", oneReference)).toEqual(["select_reference", "nil_policy", "forbid_label"]);
    expect(emptyForm(oneReference).reference).toBe("gold");
  });

  it("offers Mark NIL as its own choice and keeps narrow actions to this mention", () => {
    const nil = withKind(form({}), "nil");
    expect(nil).toMatchObject({ kind: "explicit_label", labelKey: NIL_KEY });
    expect(kindIdOf(nil)).toBe("nil");
    expect(buildDraft(nil, wallStreet, seed).draft?.label).toEqual({ kind: "nil" });
    expect(withKind(nil, "explicit_label").labelKey).toBe(""); // NIL never carries into "Replace entity"
    const wide = form({ scope: "corpus", justification: "x", exceptions: ["aida:1:0"] });
    for (const action of ["correct", "exception", "defer"] as const) expect(applyAction(wide, action, null)).toMatchObject({ scope: "annotation", exceptions: [] });
    expect(applyAction(form({}), "correct", null)).toMatchObject({ kind: "explicit_label", labelKey: "" });
    expect(applyAction(form({ kind: "explicit_label", labelKey: MISSING }), "policy", null)).toMatchObject({ kind: "select_reference", labelKey: "" });
    // Widening without a grouping feature means this document.
    expect(applyAction(form({}), "scope", { feature: null, value: "d", label: "Document: d", grouping: "document" }).scope).toBe("document");
  });
});
