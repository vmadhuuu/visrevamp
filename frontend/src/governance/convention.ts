/**
 * Annotation conventions: the reviewer's stated intent for a population, recorded as text with its
 * own versioned ledger (backend reference_planner/conventions.py). Nothing parses, checks or
 * compiles the text itself, and the planner never reads it. "Referenced" means a saved decision
 * cites it; that is citation, not compilation. A structured interpretation (approved separately)
 * is what is compiled and verified (governance/interpretation.ts).
 */
import type { Convention, ConventionState, DecisionDraft, ReferenceDecision } from "../types";

export const CONVENTION_STATE: Record<ConventionState, { label: string; tone: string; meaning: string }> = {
  draft: {
    label: "Draft · text only",
    tone: "bg-slate-100 text-slate-600",
    meaning: "Saved text, not authorized. No decision can cite it, and the planner does not read it.",
  },
  authorized: {
    label: "Authorized · not compiled",
    tone: "bg-[#e6f1fb] text-[#245d96]",
    meaning: "Authorized text. Nothing executes until a structured interpretation is approved and compiled, or a decision cites it. The planner does not read the text.",
  },
  referenced: {
    label: "Referenced by decisions",
    tone: "bg-[#e3f4f1] text-[#0f6b5f]",
    meaning: "Saved decisions cite it. Citing is not compilation: the planner executes those decisions, not this text, and citing alone checks nothing. Interpret the convention to compile and verify it.",
  },
  retracted: {
    label: "Retracted",
    tone: "bg-slate-100 text-slate-400",
    meaning: "Withdrawn. Decisions that cite it stay as saved; undo restores it.",
  },
};

/** Conventions a decision may cite: only authorized ones (the backend refuses any other). */
export const citable = (conventions: Convention[]) => conventions.filter((item) => item.status === "authorized");

/** A convention's statement, shortened for one line. */
export const conventionShort = (convention: Pick<Convention, "statement">, length = 60) => {
  const text = convention.statement.trim().replace(/\s+/g, " ");
  return text.length > length ? `${text.slice(0, length - 1)}…` : text;
};

/** The convention a decision cites, if it cites one that is still recorded. */
export const conventionOf = (decision: DecisionDraft | ReferenceDecision | null | undefined, conventions: Convention[]) =>
  decision?.convention_id ? conventions.find((item) => item.id === decision.convention_id) ?? null : null;

/**
 * The intent behind a set of decisions, for "which convention is being evaluated": the conventions
 * they cite (deduplicated, in order) and how many of them cite none.
 */
export function intentOf(decisions: Array<DecisionDraft | ReferenceDecision>, conventions: Convention[]) {
  const cited: Convention[] = [];
  let uncited = 0;
  for (const decision of decisions) {
    const convention = conventionOf(decision, conventions);
    if (!convention) uncited += 1;
    else if (!cited.includes(convention)) cited.push(convention);
  }
  return { cited, uncited };
}
