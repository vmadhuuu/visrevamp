/**
 * Teach by examples (View 3 A): pure helpers. The builder edits the SAME structures as every other
 * path (a ConventionDraft and its InterpretationBody, backend interpretation.py); nothing here is a
 * second rule language. `compose` writes the convention text from the structured conditions, so each
 * element's `clause` quotes the text the reviewer authorizes, verbatim and visibly.
 */
import { describeConstraint, describePredicate } from "./interpretation";
import type {
  ConventionDraft,
  EntityRef,
  Example,
  InterpretationBody,
  Judgment,
  OccurrenceException,
  PlanCase,
  Predicate,
  PredicateOp,
  TargetConstraint,
} from "../types";

export const JUDGMENTS: Record<Judgment, { label: string; tone: string }> = {
  applies: { label: "Applies", tone: "bg-[#e3f4f1] text-[#0f6b5f] border-[#9fd5cb]" },
  does_not_apply: { label: "Does not apply", tone: "bg-[#fdecea] text-[#b42318] border-[#f3b8b0]" },
  unsure: { label: "Unsure", tone: "bg-slate-100 text-slate-600 border-slate-300" },
};

/** The declarative operators, in words (the backend's closed set; no regular expressions). */
export const OPERATORS: Array<{ op: PredicateOp; label: string; unary?: boolean }> = [
  { op: "in", label: "is one of" }, { op: "not_in", label: "is none of" },
  { op: "contains", label: "contains" }, { op: "not_contains", label: "does not contain" },
  { op: "has_word", label: "has the words" }, { op: "not_has_word", label: "does not have the words" },
  { op: "starts_with", label: "starts with the words" }, { op: "ends_with", label: "ends with the words" },
  { op: "is_year", label: "is a year", unary: true }, { op: "starts_with_date", label: "starts with a date", unary: true },
  { op: "exists", label: "is present", unary: true }, { op: "not_exists", label: "is absent", unary: true },
];
export const isUnary = (op: PredicateOp) => OPERATORS.some((item) => item.op === op && item.unary);

/** A field a condition (or a value source) can read in this case: its features, then the medium's own. */
export type FieldOption = { value: string; label: string; field: Predicate["field"]; key: string | null };

export function fieldOptions(caseData: PlanCase): FieldOption[] {
  const keys = [...new Set(caseData.occurrences.flatMap((o) => Object.keys(o.features)))].sort();
  const headers = [...new Set(caseData.occurrences.flatMap((o) => (o.cell ? o.cell.headers.filter((h, i) => h.trim() && i !== o.cell!.column_index) : [])))].sort();
  const table = caseData.medium === "table";
  return [
    { value: "surface", label: table ? "the cell text" : "the mention", field: "surface", key: null },
    ...keys.map((key): FieldOption => ({ value: `feature:${key}`, label: key === "column_header" ? "column header" : key.replaceAll("_", " "), field: "feature", key })),
    ...(table ? headers.map((h): FieldOption => ({ value: `row:${h}`, label: `the row's ${h}`, field: "row", key: h })) : [{ value: "document_title", label: "document title", field: "document_title" as const, key: null }]),
    { value: "before", label: table ? "cells before it in the row" : "text before", field: "before", key: null },
    { value: "after", label: table ? "cells after it in the row" : "text after", field: "after", key: null },
    { value: "context", label: "the whole context", field: "context", key: null },
  ];
}
export const optionOf = (predicate: Pick<Predicate, "field" | "key">) =>
  predicate.field === "feature" || predicate.field === "row" ? `${predicate.field}:${predicate.key}` : predicate.field;

/** A condition is complete when its operator has the operands it needs. */
export const complete = (predicate: Predicate) => isUnary(predicate.op) ? predicate.values.length === 0 : predicate.values.some((v) => v.trim());
export const clean = (predicate: Predicate): Predicate => ({
  field: predicate.field, key: predicate.key ?? null, op: predicate.op, clause: "", origin: predicate.origin ?? "",
  values: isUnary(predicate.op) ? [] : predicate.values.map((v) => v.trim()).filter(Boolean),
});

/** The target (THEN): what the intended entity must be, checked on its own Wikidata statements.
 * `entity` NAMES it (one fixed entity, e.g. people Q2472587); otherwise constraints single it out. */
/** `contextual`: the referent is read from each occurrence's own context (e.g. who a pronoun refers to), so no single
 * entity or constraint names it; contextual inference chooses among verified Wikidata candidates, or abstains. */
export type Then = { description: string; entity: EntityRef | null; instance_of: EntityRef[]; constraints: TargetConstraint[]; contextual: boolean; abstain_when: string; assumptions: Array<{ text: string; clause: string }> };

export const blankConstraint = (): TargetConstraint => ({ properties: [""], compare: "text", clause: "", value: { source: "field", field: "surface", key: null, parse: "text", map: [] } });

export type Draft = {
  statement: string;
  authority: string;
  when: Predicate[];
  outside: Predicate[];
  exceptions: OccurrenceException[];
  then: Then;
  /** Requirements no predicate can express, kept as the reading stated them for contextual inference. */
  semantic_requirements: NonNullable<InterpretationBody["semantic_requirements"]>;
};

/** Why the draft cannot be previewed yet (empty when it can). */
export function missing(draft: Draft): string[] {
  const out: string[] = [];
  if (!draft.statement.trim()) out.push("Say in words what the examples should mean.");
  if (!draft.when.some(complete)) out.push("Add at least one complete WHEN condition.");
  if (!draft.then.description.trim()) out.push("Describe the intended target (THEN).");
  const constraints = draft.then.constraints.filter((c) => c.properties.some((p) => /^P[1-9]\d*$/.test(p.trim())));
  const entity = draft.then.entity;
  if (entity && (entity.id || entity.label) && !(/^Q[1-9]\d*$/.test(entity.id) && entity.label.trim())) out.push("A named entity needs its Wikidata id (Q…) and label.");
  if (!constraints.length && !namedEntity(draft) && !draft.then.contextual)
    out.push("Say what the target is: name one entity, or tick “Read the target from each mention's context” when it differs per mention (e.g. who a pronoun refers to).");
  if (draft.then.instance_of.some((t) => (t.id || t.label) && !(/^Q[1-9]\d*$/.test(t.id) && t.label.trim()))) out.push("A type needs its Wikidata id (Q…) and label.");
  for (const c of constraints) {
    if (c.value.source === "literal" && !(c.value.entity?.id && c.value.entity.label)) out.push("A fixed-entity constraint needs its entity id and label.");
    if (c.value.source === "field" && c.value.parse === "entity" && !c.value.map.some((m) => m.when.trim() && m.entity.id && m.entity.label))
      out.push("A mapped constraint needs at least one value → entity row.");
  }
  return out;
}

/**
 * The convention text and its interpretation, from the builder's structure. Every condition's,
 * constraint's and the target's clause is the exact wording written into the text, so grounding is
 * verifiable; assumptions keep their own (possibly empty) clause and stay visible as inferences.
 */
/** The named target entity, when the draft names a complete one. */
const namedEntity = (draft: Draft): EntityRef | null => {
  const entity = draft.then.entity;
  return entity && /^Q[1-9]\d*$/.test(entity.id.trim()) && entity.label.trim() ? { id: entity.id.trim(), label: entity.label.trim() } : null;
};

export function compose(draft: Draft): { convention: ConventionDraft; body: InterpretationBody } {
  const when = draft.when.filter(complete).map(clean).map((p) => ({ ...p, clause: describePredicate(p) }));
  const outside = draft.outside.filter(complete).map(clean).map((p) => ({ ...p, clause: describePredicate(p) }));
  const constraints = draft.then.constraints
    .map((c) => ({ ...c, properties: c.properties.map((p) => p.trim()).filter((p) => /^P[1-9]\d*$/.test(p)) }))
    .filter((c) => c.properties.length)
    .map((c) => ({ ...c, value: { ...c.value, map: c.value.map.filter((m) => m.when.trim() && m.entity.id && m.entity.label) } }))
    .map((c) => ({ ...c, clause: describeConstraint(c) }));
  const description = draft.then.description.trim();
  const exceptionText = [
    ...outside.map((p) => p.clause),
    ...(draft.exceptions.length ? [`${draft.exceptions.length} occurrence${draft.exceptions.length === 1 ? "" : "s"} named as exceptions`] : []),
  ].join("; ");
  const convention: ConventionDraft = {
    statement: draft.statement.trim(),
    applies_when: when.map((p) => p.clause).join("; "),
    granularity: [description, ...(namedEntity(draft) ? [`${namedEntity(draft)!.label} (${namedEntity(draft)!.id})`] : []), ...constraints.map((c) => c.clause)].filter(Boolean).join("; "),
    authority: draft.authority.trim() || "taught by marked examples",
    exceptions: exceptionText,
    actor: "reviewer",
  };
  const body: InterpretationBody = {
    summary: draft.statement.trim(),
    applies_when: when,
    outside_scope: outside,
    exceptions: draft.exceptions,
    target: { description, entity: namedEntity(draft), instance_of: draft.then.instance_of.filter((e) => e.id && e.label), constraints,
      // Sent only when set, as the backend serialises it, so readings without it keep their digests.
      ...(draft.then.contextual ? { contextual: true } : {}), clause: description },
    abstain_when: draft.then.abstain_when.trim(),
    assumptions: draft.then.assumptions.filter((a) => a.text.trim()),
    ...(draft.semantic_requirements.length ? { semantic_requirements: draft.semantic_requirements } : {}),
  };
  return { convention, body };
}

/** The builder's structure from an interpretation body (an agent suggestion, or the advanced editor). */
export function fromBody(body: InterpretationBody, previous: Draft): Draft {
  return {
    ...previous,
    statement: previous.statement || body.summary,
    when: body.applies_when.map((p) => ({ ...p, values: [...p.values] })),
    outside: body.outside_scope.map((p) => ({ ...p, values: [...p.values] })),
    exceptions: body.exceptions?.length ? body.exceptions : previous.exceptions,
    // A body written as text may omit empty lists (a literal value has no `map`): normalize them.
    then: { description: body.target.description ?? "", entity: body.target.entity ?? null, instance_of: body.target.instance_of ?? [],
      constraints: (body.target.constraints ?? []).map((c) => ({ ...c, value: { ...c.value, map: c.value.map ?? [] } })),
      contextual: Boolean(body.target.contextual), abstain_when: body.abstain_when ?? "", assumptions: body.assumptions ?? [] },
    semantic_requirements: body.semantic_requirements ?? [],
  };
}

export const emptyDraft = (): Draft => ({
  statement: "", authority: "", when: [], outside: [], exceptions: [],
  then: { description: "", entity: null, instance_of: [], constraints: [blankConstraint()], contextual: false, abstain_when: "", assumptions: [] },
  semantic_requirements: [],
});

/** Marked examples, in the order marked, as the API stores them. */
export const examplesOf = (marks: Map<string, { judgment: Judgment; origin: string }>): Example[] =>
  [...marks].map(([occurrence_id, mark]) => ({ occurrence_id, judgment: mark.judgment, origin: mark.origin.slice(0, 200) }));
