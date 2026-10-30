/**
 * Pure helpers for reference-governance decisions: the reviewer's form → a planner DecisionDraft,
 * with the same rules the backend enforces (backend/app/reference_planner/schemas.py), so mistakes
 * show before a preview is requested. Nothing here talks to the server.
 */
import type {
  DecisionDraft,
  DecisionKind,
  PlanCase,
  PlanLabel,
  PlanOccurrence,
  PlanScope,
  ReferenceDecision,
} from "../types";

export type ScopeChoice = "annotation" | "document" | "group" | "context" | "similar" | "corpus";

/** The reviewer's intent, chosen in View 3's decision menu; it decides which controls are shown. */
export type DecisionAction = "correct" | "policy" | "exception" | "scope" | "defer";

export const ACTIONS: Array<{ id: DecisionAction; label: string; help: string }> = [
  { id: "correct", label: "Confirm / Correct", help: "This annotation is right, or should be another target (an ordinary correction; no policy needed)." },
  { id: "policy", label: "Policy / Authority", help: "Which source, NIL policy or forbidden label governs this text." },
  { id: "exception", label: "Exception", help: "This mention is an exception to a broader decision." },
  { id: "scope", label: "Authorize scope", help: "How far the current decision may apply: this mention, a context group, similar contexts, every mention." },
  { id: "defer", label: "Defer", help: "Decide later; nothing changes and the mentions stay unresolved." },
];

/** Decision kinds offered under each action ("missing" is an explicit label without a KB id). */
export const ACTION_KINDS: Record<DecisionAction, string[]> = {
  correct: ["confirm_current", "explicit_label", "missing"],
  policy: ["select_reference", "nil_policy", "forbid_label"],
  exception: ["confirm_current", "explicit_label"],
  scope: ["select_reference", "nil_policy", "explicit_label", "missing", "confirm_current", "defer", "forbid_label"],
  defer: ["defer"],
};

/** A context group the selected mention belongs to, for a "this context group" scope. */
export type GroupScope = { feature: string | null; value: string; label: string; grouping: string };

export type DecisionForm = {
  kind: DecisionKind;
  reference: string;
  nilPolicy: "keep_nil" | "link_from_sources";
  /** Ordered: the first listed source that gives an entity wins. */
  sources: string[];
  /** Key of the chosen label (explicit_label, forbid_label). */
  labelKey: string;
  missingDescription: string;
  scope: ScopeChoice;
  contextText: string;
  justification: string;
  exceptions: string[];
  rationale: string;
};

export const KIND_LABEL: Record<DecisionKind, string> = {
  select_reference: "Adopt a reference",
  nil_policy: "NIL policy",
  explicit_label: "Explicit label",
  confirm_current: "Confirm working",
  defer: "Defer",
  forbid_label: "Forbid label",
};

/** The form offers a missing (not-in-KB) target as its own choice; it is an explicit_label underneath. */
export const MISSING = "missing";

export const emptyForm = (caseData?: PlanCase): DecisionForm => ({
  kind: "select_reference",
  reference: (caseData ? sourceNames(caseData) : []).find((name) => name !== caseData?.working_reference) ?? "",
  nilPolicy: "link_from_sources",
  sources: [],
  labelKey: "",
  missingDescription: "",
  scope: "annotation",
  contextText: "",
  justification: "",
  exceptions: [],
  rationale: "",
});

/** Mirrors Label.key() in the backend: decisions agree when their keys are equal. */
export function labelKey(label: PlanLabel | null | undefined) {
  if (!label) return "unresolved";
  if (label.kind === "entity") return `entity:${label.id}`;
  return `${label.kind}:${(label.description ?? label.title ?? "").trim().toLowerCase()}`;
}

export function labelText(label: PlanLabel | null | undefined) {
  if (!label) return "—";
  if (label.kind === "nil") return "NIL";
  if (label.kind === "missing") return `Missing: ${label.description ?? label.title ?? ""}`;
  return label.title ? `${label.title} (${label.id})` : label.id;
}

export type LabelOption = { key: string; label: PlanLabel; sources: string[] };

/** Every label a reference or prediction gives this occurrence, plus NIL, with who gives it. */
export function labelOptions(caseData: PlanCase, occurrence: PlanOccurrence): LabelOption[] {
  const options = new Map<string, LabelOption>();
  const add = (label: PlanLabel, source: string) => {
    const key = labelKey(label);
    const option = options.get(key) ?? { key, label, sources: [] };
    if (!option.sources.includes(source)) option.sources.push(source);
    options.set(key, option);
  };
  for (const name of Object.keys(caseData.references)) {
    const label = occurrence.references[name];
    if (label) add(label, name);
  }
  for (const prediction of occurrence.predictions) add(prediction.label, prediction.source);
  if (!options.has("nil:")) options.set("nil:", { key: "nil:", label: { kind: "nil" }, sources: [] });
  return [...options.values()];
}

/** Sources a NIL policy may link from: references and prediction sources of the case. */
export function sourceNames(caseData: PlanCase) {
  const predictions = new Set(caseData.occurrences.flatMap((occurrence) => occurrence.predictions.map((p) => p.source)));
  return [...Object.keys(caseData.references), ...[...predictions].filter((name) => !(name in caseData.references))];
}

export function scopeOf(form: DecisionForm, occurrence: PlanOccurrence, group?: GroupScope | null): PlanScope {
  const surface = occurrence.surface;
  switch (form.scope) {
    case "annotation": return { kind: "annotation", occurrence_ids: [occurrence.id] };
    case "group":
      if (group?.feature) return { kind: "subgroup", surface, conditions: [{ field: "feature", key: group.feature, op: "equals", value: group.value }] };
      return { kind: "document", document_ids: [occurrence.document_id], surface };
    case "document": return { kind: "document", document_ids: [occurrence.document_id], surface };
    case "context": return { kind: "subgroup", surface, conditions: [{ field: "context", op: "contains", value: form.contextText.trim() }] };
    case "similar": return { kind: "similar", surface, positive_ids: [occurrence.id] };
    case "corpus": return { kind: "corpus", surface, justification: form.justification.trim() };
  }
}

export function scopeText(scope: PlanScope, caseData?: PlanCase) {
  const surface = scope.surface ? `“${scope.surface}”` : "mentions";
  switch (scope.kind) {
    case "annotation": return scope.occurrence_ids?.length === 1 ? `mention ${scope.occurrence_ids[0]}` : `${scope.occurrence_ids?.length ?? 0} mentions`;
    case "document": {
      const titles = (scope.document_ids ?? []).map((id) => caseData?.occurrences.find((o) => o.document_id === id)?.document_title || id);
      return `${surface} in ${titles.join(", ")}`;
    }
    case "subgroup": return `${surface} where ${(scope.conditions ?? []).map((c) => `${c.field === "feature" ? c.key : c.field} ${c.op.replace("_", " ")} “${c.value}”`).join(" and ")}`;
    case "similar": return `${surface} in contexts similar to ${(scope.positive_ids ?? []).join(", ")}`;
    case "corpus": return `every ${surface} mention`;
  }
}

export function describeDecision(decision: DecisionDraft | ReferenceDecision, caseData?: PlanCase) {
  const what = (() => {
    switch (decision.kind) {
      case "select_reference": return `Adopt ${decision.reference}`;
      case "nil_policy": return decision.nil_policy === "keep_nil" ? "NIL policy: keep NIL" : `NIL policy: link from ${decision.sources?.join(" → ")}`;
      case "explicit_label": return `Label ${labelText(decision.label)}`;
      case "forbid_label": return `Forbid ${labelText(decision.label)}`;
      case "confirm_current": return "Confirm working annotation";
      case "defer": return "Defer";
    }
  })();
  const except = decision.exclude_ids?.length ? ` · except ${decision.exclude_ids.length}` : "";
  return `${what} · ${scopeText(decision.scope, caseData)}${except}`;
}

/** The draft for a form, or the reasons it cannot be previewed yet. */
export function buildDraft(
  form: DecisionForm,
  caseData: PlanCase,
  occurrence: PlanOccurrence,
  actor = "reviewer",
  group: GroupScope | null = null,
  /** Further valid targets, e.g. an AI linker's candidates for this mention. */
  extraOptions: LabelOption[] = [],
): { draft: DecisionDraft | null; errors: string[] } {
  const errors: string[] = [];
  const options = [...labelOptions(caseData, occurrence), ...extraOptions];
  const draft: DecisionDraft = {
    kind: form.kind,
    scope: scopeOf(form, occurrence, group),
    rationale: form.rationale.trim(),
    actor,
    exclude_ids: form.scope === "annotation" ? [] : form.exceptions,
  };
  if (form.kind === "select_reference") {
    if (!form.reference) errors.push("Choose the source that governs.");
    draft.reference = form.reference;
  }
  if (form.kind === "nil_policy") {
    draft.nil_policy = form.nilPolicy;
    if (form.nilPolicy === "link_from_sources") {
      if (!form.sources.length) errors.push("List at least one source to link from, in order.");
      draft.sources = form.sources;
    }
  }
  if (form.kind === "explicit_label" || form.kind === "forbid_label") {
    if (form.labelKey === MISSING) {
      if (form.kind === "forbid_label") errors.push("A missing target cannot be forbidden.");
      if (!form.missingDescription.trim()) errors.push("Describe the target the KB is missing.");
      draft.label = { kind: "missing", description: form.missingDescription.trim() };
    } else {
      const option = options.find((item) => item.key === form.labelKey);
      if (!option) errors.push("Choose a label.");
      draft.label = option?.label ?? null;
    }
  }
  if (form.scope === "corpus" && !form.justification.trim())
    errors.push(`Applying to every “${occurrence.surface}” mention needs a written justification.`);
  if (form.scope === "context" && !form.contextText.trim()) errors.push("Give the context text that selects the mentions.");
  if (form.scope === "group" && !group) errors.push("This mention has no context group under the current grouping.");
  if (!draft.rationale) errors.push("Give a rationale.");
  return { draft: errors.length ? null : draft, errors };
}

/**
 * The action a reviewer most likely needs for this mention, from its evidence only: a competing
 * *reference* disagreeing with the working annotation is an authority question; anything else
 * (AI disagreement, or none) starts as an ordinary confirm / correct, so ordinary errors never
 * force a policy decision.
 */
export function defaultAction(caseData: PlanCase, occurrence: PlanOccurrence): DecisionAction {
  const current = labelKey(occurrence.references[caseData.working_reference]);
  const contested = Object.entries(occurrence.references).some(([name, label]) => name !== caseData.working_reference && labelKey(label) !== current);
  return contested ? "policy" : "correct";
}

/** The form after choosing an action: the action's first kind, and a scope that suits it. */
export function applyAction(form: DecisionForm, action: DecisionAction, group: GroupScope | null): DecisionForm {
  const kindId = form.kind === "explicit_label" && form.labelKey === MISSING ? "missing" : form.kind;
  const keepKind = ACTION_KINDS[action].includes(kindId);
  const first = ACTION_KINDS[action][0];
  const kind = (keepKind ? form.kind : first === "missing" ? "explicit_label" : first) as DecisionKind;
  const next: DecisionForm = { ...form, kind, labelKey: keepKind ? form.labelKey : action === "correct" ? "" : form.labelKey === MISSING ? "" : form.labelKey };
  if (action === "correct" && !keepKind) next.kind = "explicit_label";
  if (action === "correct" || action === "exception") return { ...next, scope: "annotation", exceptions: [] };
  if (action === "scope" && next.scope === "annotation") return { ...next, scope: group ? "group" : "document" };
  return next;
}
