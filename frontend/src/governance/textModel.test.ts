import { describe, expect, it } from "vitest";
import type { PlanCase, PlanOccurrence } from "../types";
import { documentExcerpt, interpretationTargets, phraseTree, sentenceAround } from "./textModel";

const entity = (id: string) => ({ kind: "entity" as const, id, title: id });
const occ = (id: string, document: string, left: string, surface: string, right: string, extra: Partial<PlanOccurrence> = {}): PlanOccurrence => ({
  id, document_id: document, document_title: "", surface, context: { left, right }, features: {},
  references: {}, predictions: [{ source: "ai", label: entity("Q1"), score: 0.9, margin: null, candidates: [], provenance: {} }], ...extra,
});
const planCase = (occurrences: PlanOccurrence[], references: Record<string, string> = {}): PlanCase =>
  ({ id: "t", title: "t", description: "", working_reference: "ai", references, occurrences, reference_usage: [], provenance: {} });

describe("text models for View 2", () => {
  it("joins windows that overlap verbatim, keeps exact mention positions, and leaves gaps as gaps", () => {
    const text = "Alpha went home. Then Alpha met Beta at the station, where Alpha waited for a long while before leaving.";
    const at = (n: number) => text.split("Alpha", n + 1).slice(0, n + 1).join("Alpha").length;
    const window = (n: number, id: string) => occ(id, "d", text.slice(Math.max(0, at(n) - 30), at(n)), "Alpha", text.slice(at(n) + 5, at(n) + 40));
    const far = occ("d:9", "d", "an unrelated passage about ", "Alpha", " much later on");
    const segments = documentExcerpt(planCase([window(0, "d:0"), window(1, "d:1"), window(2, "d:2"), far]), "d");
    expect(segments).toHaveLength(2); // the far window does not overlap: a gap, not invented text
    expect(segments[0].mentions.map((m) => m.id)).toEqual(["d:0", "d:1", "d:2"]);
    for (const mention of segments[0].mentions) expect(segments[0].text.slice(mention.start, mention.end)).toBe("Alpha");
    expect(text).toContain(segments[0].text);
  });

  it("finds the sentence holding a mention", () => {
    const text = "First one. The mention is here, said she. Last.";
    const start = text.indexOf("mention");
    const [from, to] = sentenceAround(text, start, start + 7);
    expect(text.slice(from, to)).toBe("The mention is here, said she.");
  });

  it("groups evidence by proposed target: who chose it, and how many annotators", () => {
    const item = occ("d:0", "d", "", "Alpha", "", {
      references: { human: entity("Q2") },
      predictions: [{ source: "ai", label: entity("Q1"), score: 0.9, margin: null, candidates: [], provenance: {} },
        { source: "other-ai", label: entity("Q2"), score: 0.5, margin: null, candidates: [], provenance: {} }],
      panel: { size: 3, marked_by: 3, disagreement: "entity", votes: [
        { label: entity("Q2"), annotators: 2, surface: "Alpha" }, { label: entity("Q3"), annotators: 1, surface: "Alpha" }] },
    });
    const targets = interpretationTargets(planCase([item], { human: "a reference" }), item);
    expect(targets.map((t) => [t.key, t.current, t.sources.map((s) => s.source).sort(), t.annotators])).toEqual([
      ["entity:Q1", true, ["ai"], 0],
      ["entity:Q2", false, ["human", "other-ai"], 2],
      ["entity:Q3", false, [], 1],
    ]);
  });

  it("builds a word tree of the literal next words, ending single mentions as phrases and folding the rest", () => {
    const items = [
      occ("a", "d", "", "Alpha", " said the team"), occ("b", "d", "", "Alpha", " said the coach"),
      occ("c", "d", "", "Alpha", " won the cup"), occ("d", "d", "", "Alpha", " lost again today"),
    ];
    const root = phraseTree(items, "after", 3, 2);
    expect(root.occurrenceIds).toHaveLength(4);
    expect(root.children.map((child) => [child.word, child.occurrenceIds.length])).toEqual([["said", 2], ["lost again today", 1], ["+1 more", 1]]);
    expect(root.children[0].children.map((child) => child.word)).toEqual(["the"]);
    expect(root.children[2].folded).toBe(true);
    const before = phraseTree([occ("a", "d", "the big ", "Alpha", ""), occ("b", "d", "a big ", "Alpha", "")], "before");
    expect(before.children.map((child) => child.word)).toEqual(["big"]);
  });

  it("expands a folded node to every branch it hid, and folds it again", () => {
    const items = [
      occ("a", "d", "", "Alpha", " said the team"), occ("b", "d", "", "Alpha", " said the coach"),
      occ("c", "d", "", "Alpha", " won the cup"), occ("d", "d", "", "Alpha", " lost again today"),
    ];
    const folded = phraseTree(items, "after", 3, 2);
    expect(folded.children[2]).toMatchObject({ toggle: "expand", of: "root" });
    const open = phraseTree(items, "after", 3, 2, new Set(["root"]));
    expect(open.children.map((child) => child.word)).toEqual(["said", "lost again today", "won the cup", "show fewer"]);
    expect(open.children.slice(0, 3).flatMap((child) => child.occurrenceIds).sort()).toEqual(["a", "b", "c", "d"]);
    expect(open.children[3]).toMatchObject({ toggle: "collapse", of: "root", occurrenceIds: [] });
  });
});
