/**
 * A convention's structured interpretation and its compilation, in words (backend
 * reference_planner/interpretation.py and compilation.py). Pure helpers: nothing here decides.
 *
 * Status vocabulary, kept distinct on purpose:
 * - convention: draft → authorized (→ referenced by a decision); retracted;
 * - interpretation: proposed (by the agent or a reviewer) → approved | rejected; stale when the
 *   convention changed;
 * - compilation: a proposal (planner drafts for ELIGIBLE occurrences only), never saved or applied;
 * - per occurrence, six separate assessments: applicability (in scope / out / indeterminate),
 *   obligations (passed / failed / indeterminate, clause by clause), evidence (sufficient /
 *   insufficient / contradictory, with provenance), conflicts (human decisions, approved exceptions,
 *   other conventions), semantic adjudication (never performed by the system) and eligibility
 *   (eligible / needs review / no change / not eligible / not applicable). Passing obligations is
 *   NOT semantic correctness; nothing here says a link is correct.
 * - an approved, executed plan: not available yet.
 */
import type { Assessment, ChallengeKind, Conflict, EligibilityStatus, InterpretationBody, Interpretation, Obligation, Predicate, TargetConstraint, ValueSource } from "../types";

export const INTERPRETATION_STATE: Record<Interpretation["state"], { label: string; tone: string; meaning: string }> = {
  proposed: { label: "Proposed · not approved", tone: "bg-amber-50 text-[#8a4b0a]", meaning: "Awaiting your review. It can be compiled to preview its consequences, but it does not carry your approval." },
  approved: { label: "Approved interpretation", tone: "bg-[#e3f4f1] text-[#0f6b5f]", meaning: "You approved this exact structured version. Compiling it previews a proposal; nothing is saved or applied." },
  rejected: { label: "Rejected", tone: "bg-slate-100 text-slate-500", meaning: "You declined this interpretation; undo restores the previous version." },
  stale: { label: "Stale · convention changed", tone: "bg-slate-100 text-slate-600", meaning: "The convention changed since this was proposed. Propose a new interpretation of the current text." },
};

type Tone = { label: string; color: string; meaning: string };

export const ELIGIBILITY: Record<EligibilityStatus, Tone> = {
  eligible: { label: "Eligible", color: "#0f766e", meaning: "In scope, every obligation passes, the evidence does not contradict it, and no human decision or other convention governs it. It enters the proposed plan. Not a claim that the link is correct." },
  needs_review: { label: "Needs review", color: "#b45309", meaning: "The obligations pass, but reviewer-visible evidence contradicts the proposal. Left out of the proposed plan until a human decides." },
  no_change: { label: "No change", color: "#475569", meaning: "The annotation (or a saved human decision) already has the proposed target." },
  not_eligible: { label: "Not eligible", color: "#b42318", meaning: "Left out of the proposed plan: a human decision prevails, a conflict is unresolved, no target was established, or an obligation fails or cannot be checked." },
  not_applicable: { label: "Not applicable", color: "#94a3b8", meaning: "The convention does not apply to this occurrence." },
};
export const ELIGIBILITY_ORDER: EligibilityStatus[] = ["eligible", "needs_review", "no_change", "not_eligible", "not_applicable"];

export const OBLIGATIONS: Record<Assessment["obligations_status"], Tone> = {
  passed: { label: "Obligations pass", color: "#0f766e", meaning: "Every encoded obligation holds on the assessed label. This does not establish that the link is correct." },
  failed: { label: "An obligation fails", color: "#b42318", meaning: "The assessed label breaks an explicit obligation of the convention." },
  indeterminate: { label: "Indeterminate", color: "#b45309", meaning: "An obligation cannot be checked: missing context, no target, or no recorded statement." },
  not_applicable: { label: "n/a", color: "#94a3b8", meaning: "Out of scope: no obligation applies." },
};
export const OBLIGATION_ORDER: Assessment["obligations_status"][] = ["passed", "failed", "indeterminate", "not_applicable"];

export const EVIDENCE: Record<Assessment["evidence"]["status"], Tone> = {
  sufficient: { label: "Evidence sufficient", color: "#475569", meaning: "The context and recorded KG statements the obligations need are present, and no reviewer-visible human reference contradicts the proposal." },
  insufficient: { label: "Evidence missing", color: "#b45309", meaning: "Some context or KG statement the obligations need is missing." },
  contradictory: { label: "Evidence contradicts", color: "#b42318", meaning: "A reviewer-visible human reference links another entity." },
  not_applicable: { label: "", color: "#94a3b8", meaning: "" },
};

export const APPLICABILITY: Record<Assessment["applicability"]["status"], string> = {
  in_scope: "In scope", out_of_scope: "Out of scope", indeterminate: "Applicability indeterminate",
};

export const RESOLUTION: Record<Conflict["resolution"], string> = {
  human_decision_prevails: "the human decision prevails", unresolved: "unresolved: a human must decide", consistent: "consistent",
};

export const SEMANTIC_NOTE = "Semantic correctness is not adjudicated: passing the encoded obligations does not make a link correct.";

export const BASIS: Record<Obligation["basis"], string> = { context: "source context", kg: "KG statements", convention: "the convention's named entity" };

const FIELD: Record<string, string> = { surface: "the text", document_title: "the title", context: "the context", before: "the text before", after: "the text after" };
const OPS: Record<Predicate["op"], string> = {
  in: "is one of", not_in: "is none of", contains: "contains", not_contains: "does not contain", starts_with: "starts with the words",
  ends_with: "ends with the words", has_word: "has the words", not_has_word: "does not have the words", is_year: "is a year",
  starts_with_date: "starts with a date", exists: "is present", not_exists: "is absent",
};
const UNARY: Predicate["op"][] = ["is_year", "starts_with_date", "exists", "not_exists"];

const fieldName = (field: string | null | undefined, key: string | null | undefined) =>
  field === "feature" ? `${key}` : field === "row" ? `the row's ${key}` : FIELD[field ?? ""] ?? field ?? "";

export function describePredicate(predicate: Predicate) {
  const values = UNARY.includes(predicate.op) ? "" : ` ${predicate.values.map((value) => `“${value}”`).join(", ")}`;
  return `${fieldName(predicate.field, predicate.key)} ${OPS[predicate.op]}${values}`;
}

export function describeValue(value: ValueSource) {
  if (value.source === "literal") return `${value.entity?.label} (${value.entity?.id})`;
  if (value.source === "current") return "the current link";
  const where = fieldName(value.field, value.key);
  if (value.parse === "year") return `the year in ${where}`;
  if (value.parse === "text") return `the name in ${where}`;
  return `${where}: ${value.map.map((entry) => `${entry.when} → ${entry.entity.label}`).join(", ")}`;
}

/** What a reading says the target is, in words: a named entity, a contextual referent, or a described one. */
export function describeTarget(body: InterpretationBody) {
  if (body.target.entity) return body.target.description;
  if (body.target.contextual) return `${body.target.description} (read from each occurrence's context, chosen among verified Wikidata candidates, or left unresolved)`;
  return body.target.description;
}

export function describeConstraint(constraint: TargetConstraint) {
  const props = constraint.properties.join(" or ");
  return constraint.compare === "year" ? `${props} in ${describeValue(constraint.value)}` : `${props} = ${describeValue(constraint.value)}`;
}

/** Whether an element (e.g. "applies_when[0]") quotes the authorized convention verbatim. */
export const groundingOf = (interpretation: Pick<Interpretation, "grounding">, element: string) =>
  interpretation.grounding.find((mark) => mark.element === element);

/** A starting point for a reviewer-written interpretation (every element still to be filled in). */
export const skeleton = (surface: string): InterpretationBody => ({
  summary: `What the convention means for “${surface}”`,
  applies_when: [{ field: "feature", key: "column_header", op: "in", values: ["…"], clause: "" }],
  outside_scope: [],
  target: { description: "the intended entity", instance_of: [], clause: "",
    constraints: [{ properties: ["P31"], compare: "entity", clause: "", value: { source: "literal", entity: { id: "Q5", label: "human" }, parse: "entity", map: [] } }] },
  abstain_when: "",
  assumptions: [],
});

/* ---- View 4 challenges (consequence-driven steering) ---- */

export const KINDS: Record<ChallengeKind, { label: string; meaning: string }> = {
  outside_scope: { label: "Outside intended scope", meaning: "The convention should not govern these occurrences: refine its scope with an exception or a restriction." },
  wrong_target: { label: "Wrong target", meaning: "The convention applies, but the entity is wrong: a reviewer's decision for these occurrences, not a convention change." },
  insufficient_evidence: { label: "Insufficient evidence", meaning: "The proposal may be plausible, but its support is inadequate: withhold it or keep the challenge open. Not proof that it is wrong." },
  misread_intent: { label: "Misreads the convention", meaning: "The AI's reading of the convention, not this outcome, is wrong: revise the reading in View 3." },
};

/** An occurrence's compiled outcome can be challenged when the convention applies or may apply to it. */
export const challengeable = (assessment: Assessment | undefined) => Boolean(assessment && assessment.applicability.status !== "out_of_scope");

