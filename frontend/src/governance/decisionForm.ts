/**
 * Pure helpers for reference-governance decisions: the reviewer's form → a planner DecisionDraft,
 * with the same rules the backend enforces (backend/app/reference_planner/schemas.py), so mistakes
 * show before a preview is requested. Nothing here talks to the server.
 */
import { evidenceRows, humansDisagree } from "./model";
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

/** The reviewer's intent, chosen in View 3's decision bar; it decides which controls are shown.
 *  "keep" and "correct" (change the entity) are the two ordinary corrections. */
export type DecisionAction = "keep" | "correct" | "policy" | "exception" | "scope" | "defer";

export const ACTIONS: Array<{ id: DecisionAction; label: string; help: string }> = [
  { id: "keep", label: "Keep current", help: "The annotation under review is right for this mention." },
  { id: "correct", label: "Change entity", help: "Choose the entity this mention refers to, or mark it NIL." },
  { id: "policy", label: "Policy / authority", help: "Set a rule for this text: follow one source, decide what happens to mentions with no entity (NIL), or rule out an entity." },
  { id: "exception", label: "Exception", help: "Make this mention an exception to a broader saved decision." },
  { id: "scope", label: "Authorize scope", help: "Choose how far a decision applies: this mention, its document or table, a context group, or every mention." },
  { id: "defer", label: "Defer", help: "Decide later. Nothing changes and the mention stays unresolved." },
];

/**
 * The choices the form offers. "nil" is an explicit NIL label shown as its own choice; a target
 * missing from the KB is offered inside "Replace entity". Both are explicit_label underneath.
 */
export type KindId = DecisionKind | "nil";

export const KIND_CHOICE: Record<KindId, string> = {
  confirm_current: "Keep current",
  explicit_label: "Replace entity",
  nil: "Mark NIL",
  select_reference: "Follow a source",
  nil_policy: "NIL policy",
  forbid_label: "Rule out an entity",
  defer: "Defer",
};

/** One line under a policy choice, saying what it does. */
export const KIND_HELP: Partial<Record<KindId, string>> = {
  select_reference: "Use one source's labels for this text.",
  nil_policy: "Decide what happens to mentions that have no entity (NIL) now.",
  forbid_label: "This entity may not be assigned here, whatever a source says.",
};

/** Choices offered under each action (before checking what the evidence supports; see actionKinds). */
export const ACTION_KINDS: Record<DecisionAction, KindId[]> = {
  keep: ["confirm_current"],
  correct: ["explicit_label", "nil"],
  policy: ["select_reference", "nil_policy", "forbid_label"],
  exception: ["confirm_current", "explicit_label", "nil"],
  scope: ["confirm_current", "explicit_label", "nil", "select_reference", "nil_policy", "forbid_label", "defer"],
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
  /** The authorized convention this decision implements ("" for a one-off decision). */
  conventionId: string;
};

/** A target missing from the KB, chosen inside "Replace entity"; it is an explicit_label underneath. */
export const MISSING = "missing";
export const NIL_KEY = "nil:";

export const kindIdOf = (form: DecisionForm): KindId => (form.kind === "explicit_label" && form.labelKey === NIL_KEY ? "nil" : form.kind);

/** The form with another choice made; a label chosen for one kind never silently carries into NIL or back. */
export function withKind(form: DecisionForm, id: KindId): DecisionForm {
  if (id === "nil") return { ...form, kind: "explicit_label", labelKey: NIL_KEY };
  return { ...form, kind: id, labelKey: kindIdOf(form) === "nil" ? "" : form.labelKey };
}

/** Sources other than the one under review: what a policy can follow or link from. */
export const otherSources = (caseData: PlanCase) => sourceNames(caseData).filter((name) => name !== caseData.working_reference);

/**
 * The choices an action offers for this case's evidence. Following a source needs a source other
 * than the one under review; nothing ever requires a second human reference.
 */
export function actionKinds(action: DecisionAction, caseData?: PlanCase): KindId[] {
  if (!caseData || otherSources(caseData).length) return ACTION_KINDS[action];
  return ACTION_KINDS[action].filter((kind) => kind !== "select_reference");
}

export const emptyForm = (caseData?: PlanCase): DecisionForm => ({
  kind: "select_reference",
  reference: caseData ? otherSources(caseData)[0] ?? "" : "",
  nilPolicy: caseData && !otherSources(caseData).length ? "keep_nil" : "link_from_sources",
  sources: [],
  labelKey: "",
  missingDescription: "",
  scope: "annotation",
  contextText: "",
  justification: "",
  exceptions: [],
  rationale: "",
  conventionId: "",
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
  // Provenance only: the planner never reads it. Left out when empty, as the backend does.
  if (form.conventionId) draft.convention_id = form.conventionId;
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
 * The action a reviewer most likely needs for this mention, from its evidence only: human sources
 * disagreeing with one another (e.g. two references) is an authority question; another source
 * disputing the working label (an AI or a single reference) suggests changing the entity; with no
 * dispute, keeping it. A split annotator panel is not assumed to be a policy difference.
 */
export function defaultAction(caseData: PlanCase, occurrence: PlanOccurrence): DecisionAction {
  if (humansDisagree(caseData, occurrence)) return "policy";
  return evidenceRows(caseData, occurrence).some((row) => row.differs) ? "correct" : "keep";
}

/**
 * The form after choosing an action: the choice is kept if the action offers it, otherwise the
 * action's usual one. Narrow actions (keep, correct, exception, defer) apply to this mention only; a wider
 * scope is set under "Authorize scope".
 */
export function applyAction(form: DecisionForm, action: DecisionAction, group: GroupScope | null, kinds: KindId[] = ACTION_KINDS[action]): DecisionForm {
  const next = kinds.includes(kindIdOf(form)) ? form
    : withKind({ ...form, labelKey: action === "correct" || form.labelKey === MISSING ? "" : form.labelKey }, kinds[0]);
  if (action === "keep" || action === "correct" || action === "exception" || action === "defer") return { ...next, scope: "annotation", exceptions: [] };
  if (action === "scope" && next.scope === "annotation") return { ...next, scope: group?.feature ? "group" : "document" };
  return next;
}
