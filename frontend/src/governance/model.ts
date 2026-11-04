import { unitOf } from "./medium";
import type { PlanCase, PlanLabel, PlanOccurrence } from "../types";
import { labelKey } from "./decisionForm";

/**
 * The general governance data model, read from any planner case (types/referencePlan.ts). It makes
 * no assumption about the dataset: one working annotation is required; competing references are
 * optional; AI predictions may be the only other source (or the working annotation itself);
 * context groups come from whatever label-free features the occurrences carry.
 *
 *   occurrence ── source context (document, context window, features)
 *       │── working annotation (the label under repair)
 *       │── evidence: references (optional) and AI predictions, with scores and candidates
 *       └── context group (document, or any feature with a few distinct values)
 *   human decisions + applicability constraints → planner → consequences (RepairPlan)
 */

/**
 * The label under repair: from the working source, a human reference or an AI prediction source.
 * The backend guarantees every occurrence has one (schemas.Case._working_labels).
 */
export function currentLabel(caseData: PlanCase, occurrence: PlanOccurrence): PlanLabel {
  const working = caseData.working_reference;
  return occurrence.references[working] ?? occurrence.predictions.find((item) => item.source === working)!.label;
}

/** True when the working source is an AI prediction run (it gives predictions), not a human reference. */
export const workingIsAi = (caseData: PlanCase) =>
  caseData.occurrences.some((item) => item.predictions.some((prediction) => prediction.source === caseData.working_reference));

/**
 * Whether human sources disagree with one another on this mention: two references, or the working
 * human annotation against a reference. Only that is an authority question by default; an AI or a
 * single reference disputing the working label, or a split annotator panel, starts as an ordinary
 * correction (a panel split is not assumed to be a policy difference).
 */
export function humansDisagree(caseData: PlanCase, occurrence: PlanOccurrence) {
  return new Set(Object.keys(caseData.references).flatMap((name) => (occurrence.references[name] ? [labelKey(occurrence.references[name])] : []))).size > 1;
}

export type SourceKind = "working" | "reference" | "prediction";
export type SourceRole = { name: string; kind: SourceKind; ai: boolean; description: string };

/** Every source in a case, working annotation first. A working source that is an AI run says so. */
export function sourceRoles(caseData: PlanCase): SourceRole[] {
  const predictions = new Set(caseData.occurrences.flatMap((item) => item.predictions.map((prediction) => prediction.source)));
  const working = caseData.working_reference;
  const roles: SourceRole[] = [{ name: working, kind: "working", ai: workingIsAi(caseData), description: caseData.references[working] ?? "AI annotation under review" }];
  for (const [name, description] of Object.entries(caseData.references)) if (name !== working) roles.push({ name, kind: "reference", ai: false, description });
  for (const name of [...predictions].sort()) if (name !== working && !(name in caseData.references)) roles.push({ name, kind: "prediction", ai: true, description: "AI prediction" });
  return roles;
}

export type EvidenceRow = { source: string; kind: SourceKind; ai: boolean; label: PlanLabel; score: number | null; differs: boolean };

/** What each source says about one occurrence, against the working annotation. */
export function evidenceRows(caseData: PlanCase, occurrence: PlanOccurrence): EvidenceRow[] {
  const current = currentLabel(caseData, occurrence);
  return sourceRoles(caseData).flatMap((role) => {
    const prediction = occurrence.predictions.find((item) => item.source === role.name);
    const label = role.kind === "prediction" ? prediction?.label : occurrence.references[role.name] ?? prediction?.label;
    if (!label) return [];
    return [{ source: role.name, kind: role.kind, ai: role.ai, label, score: prediction?.score ?? null, differs: labelKey(label) !== labelKey(current) }];
  });
}

/** AI candidates for an occurrence beyond its sources' labels (e.g. a linker's top-k), best first. */
export function candidateLabels(occurrence: PlanOccurrence) {
  const seen = new Set<string>();
  return occurrence.predictions
    .flatMap((prediction) => (prediction.candidates ?? []).map((candidate) => ({ ...candidate, source: prediction.source })))
    .sort((a, b) => b.score - a.score)
    .filter((candidate) => !seen.has(labelKey(candidate.label)) && Boolean(seen.add(labelKey(candidate.label))));
}

/** A label-free way to partition a case into context groups (petals). */
export type Grouping = { key: string; label: string; feature: string | null };

export const DOCUMENT_GROUPING: Grouping = { key: "document", label: "Document", feature: null };

/** One group per source container, named for the case's medium ("Document" or "Table"). */
export const containerGrouping = (caseData: PlanCase): Grouping => ({ ...DOCUMENT_GROUPING, label: unitOf(caseData).One });

/**
 * Groupings a case supports: always its source containers (documents or tables), plus every occurrence feature with
 * between 2 and 12 distinct values that does not single out each occurrence. Nothing is named in
 * advance; a dataset offers groupings by carrying features.
 */
export function groupingOptions(caseData: PlanCase): Grouping[] {
  const values = new Map<string, Set<string>>();
  for (const occurrence of caseData.occurrences)
    for (const [name, value] of Object.entries(occurrence.features ?? {})) {
      if (!values.has(name)) values.set(name, new Set());
      values.get(name)!.add(value);
    }
  const features = [...values.entries()]
    .filter(([, seen]) => seen.size >= 2 && seen.size <= 12 && seen.size < caseData.occurrences.length)
    .map(([name]) => name)
    .sort();
  return [containerGrouping(caseData), ...features.map((name) => ({ key: `feature:${name}`, label: name.replace(/[_-]/g, " ").replace(/^./, (c) => c.toUpperCase()), feature: name }))];
}

export function groupingByKey(caseData: PlanCase, key: string | null | undefined) {
  return groupingOptions(caseData).find((item) => item.key === key) ?? containerGrouping(caseData);
}

export function groupOf(grouping: Grouping, occurrence: PlanOccurrence) {
  if (!grouping.feature) return { value: occurrence.document_id, label: occurrence.document_title || occurrence.document_id };
  const value = occurrence.features?.[grouping.feature] ?? "";
  return { value: value || "(none)", label: value || "(none)" };
}

export type LabelCount = { key: string; label: PlanLabel; count: number };

function countLabels(labels: PlanLabel[]): LabelCount[] {
  const counts = new Map<string, LabelCount>();
  for (const label of labels) {
    const key = labelKey(label);
    const entry = counts.get(key) ?? { key, label, count: 0 };
    entry.count += 1;
    counts.set(key, entry);
  }
  return [...counts.values()].sort((a, b) => b.count - a.count || a.key.localeCompare(b.key));
}

export type ContextInterpretation = {
  value: string;
  label: string;
  occurrences: PlanOccurrence[];
  /** Working labels in this group, most common first. */
  working: LabelCount[];
  /** Per non-working source: its labels in this group and how many differ from the working ones. */
  sources: Array<{ source: string; kind: SourceKind; labels: LabelCount[]; differs: number }>;
};

/** How each source interprets the text within each context group: the context-dependence view. */
export function interpretations(caseData: PlanCase, grouping: Grouping): ContextInterpretation[] {
  const groups = new Map<string, { label: string; occurrences: PlanOccurrence[] }>();
  for (const occurrence of caseData.occurrences) {
    const group = groupOf(grouping, occurrence);
    const entry = groups.get(group.value) ?? { label: group.label, occurrences: [] };
    entry.occurrences.push(occurrence);
    groups.set(group.value, entry);
  }
  const roles = sourceRoles(caseData).filter((role) => role.kind !== "working");
  return [...groups.entries()]
    .sort((a, b) => b[1].occurrences.length - a[1].occurrences.length || a[0].localeCompare(b[0]))
    .map(([value, group]) => ({
      value,
      label: group.label,
      occurrences: group.occurrences,
      working: countLabels(group.occurrences.map((item) => currentLabel(caseData, item))),
      sources: roles.map((role) => {
        const pairs = group.occurrences.flatMap((item) => {
          const label = evidenceRows(caseData, item).find((row) => row.source === role.name);
          return label ? [label] : [];
        });
        return { source: role.name, kind: role.kind, labels: countLabels(pairs.map((row) => row.label)), differs: pairs.filter((row) => row.differs).length };
      }),
    }));
}

export type ProblemPattern = {
  id: string;
  from: PlanLabel;
  to: PlanLabel;
  /** Sources proposing `to` where the working annotation says `from`. */
  sources: string[];
  occurrenceIds: string[];
  groups: string[];
  /** Mentions with the same working label where no source proposes `to`: a blanket fix would change them unsupported. */
  unsupportedReach: number;
  recurring: boolean;
  /** The alternative is proposed in some context groups, while the same working label stands unchallenged in others. */
  contextDependent: boolean;
};

/**
 * Recurring disagreement patterns in a case ("working X, a source proposes Y"), ranked by how many
 * mentions they cover and how many independent sources propose them. Generic: patterns come from
 * labels and groups only, never from a dataset-specific rule.
 */
export function problemPatterns(caseData: PlanCase, grouping: Grouping): ProblemPattern[] {
  const patterns = new Map<string, ProblemPattern>();
  const workingKey = (item: PlanOccurrence) => labelKey(currentLabel(caseData, item));
  for (const occurrence of caseData.occurrences) {
    const current = currentLabel(caseData, occurrence);
    for (const row of evidenceRows(caseData, occurrence)) {
      if (!row.differs) continue;
      const id = `${labelKey(current)}→${labelKey(row.label)}`;
      const pattern = patterns.get(id) ?? { id, from: current, to: row.label, sources: [], occurrenceIds: [], groups: [], unsupportedReach: 0, recurring: false, contextDependent: false };
      if (!pattern.sources.includes(row.source)) pattern.sources.push(row.source);
      if (!pattern.occurrenceIds.includes(occurrence.id)) pattern.occurrenceIds.push(occurrence.id);
      const group = groupOf(grouping, occurrence).value;
      if (!pattern.groups.includes(group)) pattern.groups.push(group);
      patterns.set(id, pattern);
    }
  }
  for (const pattern of patterns.values()) {
    const fromKey = labelKey(pattern.from);
    const unsupported = caseData.occurrences.filter((item) => workingKey(item) === fromKey && !pattern.occurrenceIds.includes(item.id));
    pattern.unsupportedReach = unsupported.length;
    pattern.recurring = pattern.occurrenceIds.length >= 2;
    pattern.contextDependent = unsupported.some((item) => !pattern.groups.includes(groupOf(grouping, item).value));
    pattern.sources.sort();
  }
  return [...patterns.values()].sort((a, b) =>
    b.occurrenceIds.length - a.occurrenceIds.length || b.sources.length - a.sources.length || a.id.localeCompare(b.id));
}

/** Generic size and contestation of a case, for ranking populations against each other. */
export function caseProfile(caseData: PlanCase) {
  const disputed = caseData.occurrences.filter((item) => evidenceRows(caseData, item).some((row) => row.differs)).length;
  const labels = new Set(caseData.occurrences.flatMap((item) => evidenceRows(caseData, item).map((row) => labelKey(row.label))));
  return {
    mentions: caseData.occurrences.length,
    documents: new Set(caseData.occurrences.map((item) => item.document_id)).size,
    disputed,
    interpretations: labels.size,
    sources: sourceRoles(caseData).length,
  };
}

/** The most petals the field draws; smaller groups beyond it fold into one "other" petal. */
export const MAX_PETALS = 8;

export function groupCount(caseData: PlanCase, grouping: Grouping) {
  return new Set(caseData.occurrences.map((item) => groupOf(grouping, item).value)).size;
}

/**
 * The grouping a case opens with: the finest label-free grouping that still fits on the field
 * (2 to MAX_PETALS groups), preferring a data feature over documents on ties; documents (folded)
 * when nothing fits. Never a single undifferentiated ring when the data offer a split.
 */
export function defaultGrouping(caseData: PlanCase): Grouping {
  const fitting = groupingOptions(caseData)
    .map((option) => ({ option, groups: groupCount(caseData, option) }))
    .filter((item) => item.groups >= 2 && item.groups <= MAX_PETALS)
    .sort((a, b) => b.groups - a.groups || Number(Boolean(b.option.feature)) - Number(Boolean(a.option.feature)));
  return fitting[0]?.option ?? containerGrouping(caseData);
}
