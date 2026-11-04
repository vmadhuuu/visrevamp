import { labelKey, labelText } from "../../../governance/decisionForm";
import { currentLabel } from "../../../governance/model";
import type { OutcomeStatus, PlanBlock, PlanCase, PlanLabel, PlanOutcome, RepairPlan } from "../../../types";

/**
 * View 4 consequence overlay: the data contract between the reference planner's plans and the
 * radial field. Pure. Nothing here reads a reference as truth; "current" is the working annotation.
 *
 * Encoding (see docs/reference-planner/consequence-overlay.md):
 * - core  = the current working annotation's target (identity colour, letter key on zoom);
 * - ring  = the planned outcome status (colour + stroke pattern, never colour alone);
 * - chips = where the outcome would go: one chip for a change, one per competing target for a
 *           conflict;
 * - halo  = in comparison mode, the outcome differs between candidate A and candidate B.
 */

/** Target identity hues: validated categorical slots (dataviz validator, light surface) that avoid
 * the blue / green / amber / grey of the outcome statuses. A fifth target and beyond fold into
 * "other"; identity is always also given by the letter key and the legend text. */
export const TARGET_HUES = ["#6250d6", "#eb6834", "#1baf7a", "#e87ba4"] as const;
export const OTHER_TARGET = "#a9a8a1";

export type OverlayTarget = { key: string; letter: string; text: string; color: string; kind: PlanLabel["kind"] };

/**
 * The target legend for a case, from the case's own labels (every reference and prediction) in
 * occurrence order. It never depends on a plan, so candidate A and candidate B colour the same
 * entity the same way, and a decision cannot repaint the field.
 */
export function targetLegend(planCase: PlanCase, extra: PlanLabel[] = []): Map<string, OverlayTarget> {
  const seen = new Map<string, PlanLabel>();
  const add = (label: PlanLabel | null | undefined) => {
    const key = labelKey(label);
    if (label && !seen.has(key)) seen.set(key, label);
  };
  for (const occurrence of planCase.occurrences) {
    add(currentLabel(planCase, occurrence));
    Object.keys(planCase.references).sort().forEach((name) => add(occurrence.references[name]));
    occurrence.predictions.forEach((prediction) => add(prediction.label));
  }
  extra.forEach(add);
  const legend = new Map<string, OverlayTarget>();
  let slot = 0;
  for (const [key, label] of seen) {
    const entity = label.kind === "entity";
    const color = !entity ? "#ffffff" : slot < TARGET_HUES.length ? TARGET_HUES[slot] : OTHER_TARGET;
    legend.set(key, { key, letter: entity ? String.fromCharCode(65 + Math.min(slot, 25)) : label.kind === "nil" ? "∅" : "?", text: labelText(label), color, kind: label.kind });
    if (entity) slot += 1;
  }
  return legend;
}

export type OverlayOutcome = {
  caseId: string;
  occurrenceId: string;
  status: OutcomeStatus;
  currentKey: string;
  proposedKey: string | null;
  /** Targets the outcome points to: the proposal of a change, every competing proposal of a conflict. */
  towards: string[];
  reason: string;
  decidedBy: string[];
  blocked: PlanBlock[];
  conflicting: PlanOutcome["conflicting"];
  /** Sources (references, predictions) that disagree with the working annotation. */
  disputedBy: string[];
};

/** Plan outcomes keyed by workspace case id (bridged regions map occurrence -> case 1:1). */
export function overlayOutcomes(plan: RepairPlan | undefined, caseIdOf: (occurrenceId: string) => string | null) {
  const out = new Map<string, OverlayOutcome>();
  for (const outcome of plan?.outcomes ?? []) {
    const caseId = caseIdOf(outcome.occurrence_id);
    if (!caseId) continue;
    const towards = outcome.status === "conflicting"
      ? [...new Set(outcome.conflicting.map((item) => labelKey(item.proposed)))]
      : outcome.status === "changed" && outcome.proposed ? [labelKey(outcome.proposed)] : [];
    out.set(caseId, {
      caseId,
      occurrenceId: outcome.occurrence_id,
      status: outcome.status,
      currentKey: labelKey(outcome.current),
      proposedKey: outcome.proposed ? labelKey(outcome.proposed) : null,
      towards,
      reason: outcome.reason,
      decidedBy: outcome.decided_by,
      blocked: outcome.blocked,
      conflicting: outcome.conflicting,
      disputedBy: Object.keys(outcome.dispute).sort(),
    });
  }
  return out;
}

export type OutcomeDiff = {
  caseId: string;
  occurrenceId: string;
  a: OverlayOutcome | null;
  b: OverlayOutcome | null;
  change: "status" | "target" | "status+target";
  why: string;
};

const sameTarget = (a: OverlayOutcome, b: OverlayOutcome) => a.proposedKey === b.proposedKey && a.towards.join("|") === b.towards.join("|");

/**
 * Occurrences whose outcome differs between candidate A and candidate B, with why: each side's
 * status, target and responsible decisions. Positions are not involved; only outcomes compare.
 */
export function compareOutcomes(a: Map<string, OverlayOutcome>, b: Map<string, OverlayOutcome>, targetText: (key: string | null) => string): OutcomeDiff[] {
  const ids = [...new Set([...a.keys(), ...b.keys()])].sort();
  const side = (name: string, outcome: OverlayOutcome | null) => {
    if (!outcome) return `${name}: no outcome`;
    const target = outcome.status === "conflicting"
      ? outcome.towards.map(targetText).join(" vs ")
      : outcome.status === "changed" ? targetText(outcome.proposedKey) : targetText(outcome.currentKey);
    const by = outcome.status === "blocked"
      ? outcome.blocked.map((block) => `${block.decision_id} stopped by ${block.by.replaceAll("_", " ")}`).join("; ")
      : outcome.status === "conflicting" ? outcome.conflicting.map((item) => item.decision_id).join(" vs ") : outcome.decidedBy.join(", ");
    return `${name}: ${outcome.status} → ${target}${by ? ` (${by})` : ""}`;
  };
  const diffs: OutcomeDiff[] = [];
  for (const caseId of ids) {
    const x = a.get(caseId) ?? null, y = b.get(caseId) ?? null;
    const statusDiffers = (x?.status ?? null) !== (y?.status ?? null);
    const targetDiffers = x && y ? !sameTarget(x, y) : x !== y;
    if (!statusDiffers && !targetDiffers) continue;
    diffs.push({
      caseId,
      occurrenceId: (x ?? y)!.occurrenceId,
      a: x,
      b: y,
      change: statusDiffers && targetDiffers ? "status+target" : statusDiffers ? "status" : "target",
      why: `${side("A", x)} · ${side("B", y)}`,
    });
  }
  return diffs;
}

/** Per-petal counts of outcomes and of A/B differences, for the petal summary arcs. */
export function groupSummary(groupOf: Map<string, string>, outcomes: Map<string, OverlayOutcome>, diffs: OutcomeDiff[] = []) {
  const summary = new Map<string, { total: number; differs: number } & Record<OutcomeStatus, number>>();
  const differing = new Set(diffs.map((diff) => diff.caseId));
  for (const [caseId, group] of groupOf) {
    const row = summary.get(group) ?? { total: 0, differs: 0, changed: 0, retained: 0, blocked: 0, conflicting: 0, unresolved: 0 };
    row.total += 1;
    const outcome = outcomes.get(caseId);
    if (outcome) row[outcome.status] += 1;
    if (differing.has(caseId)) row.differs += 1;
    summary.set(group, row);
  }
  return summary;
}

/** Per petal: outcome statuses and the targets mentions would carry after the plan (for the petal bands). */
export function petalDistribution(members: string[], outcomes: Map<string, OverlayOutcome>) {
  const status: Record<OutcomeStatus, number> = { changed: 0, retained: 0, blocked: 0, conflicting: 0, unresolved: 0 };
  const targets = new Map<string, number>();
  for (const id of members) {
    const outcome = outcomes.get(id);
    if (!outcome) continue;
    status[outcome.status] += 1;
    const after = outcome.status === "changed" ? outcome.proposedKey : outcome.status === "retained" || outcome.status === "blocked" ? outcome.currentKey : null;
    const key = after ?? "undecided";
    targets.set(key, (targets.get(key) ?? 0) + 1);
  }
  return { status, targets: [...targets.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])) };
}

/** Current (working) labels among some mentions, most frequent first: the interpretation mix. */
export function entityDistribution(members: string[], outcomes: Map<string, OverlayOutcome>) {
  const counts = new Map<string, number>();
  for (const id of members) {
    const outcome = outcomes.get(id);
    if (outcome) counts.set(outcome.currentKey, (counts.get(outcome.currentKey) ?? 0) + 1);
  }
  return [...counts.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
}

/**
 * Where a set of decisions applies in a plan: the union of their scopes' `in` members, as case ids.
 * Read only from the planner's exact `scope_members`; null when the plan does not report them, so
 * applicability is never guessed from outcomes (an in-scope decision may change nothing).
 */
export function appliesIn(plan: RepairPlan | undefined, decisionIds: Iterable<string>, caseIdOf: (occurrenceId: string) => string | null): Set<string> | null {
  if (!plan?.scope_members) return null;
  const out = new Set<string>();
  for (const id of decisionIds) for (const occurrenceId of plan.scope_members[id]?.in ?? []) {
    const caseId = caseIdOf(occurrenceId);
    if (caseId) out.add(caseId);
  }
  return out;
}

export type OverlapPart = "aOnly" | "both" | "bOnly" | "neither";
export const OVERLAP_PARTS: OverlapPart[] = ["aOnly", "both", "bOnly", "neither"];

/** The four-part split of mentions by applicability of A and B. Overlap is not conflict. */
export function overlapParts(ids: string[], a: Set<string>, b: Set<string>): Record<OverlapPart, string[]> {
  const parts: Record<OverlapPart, string[]> = { aOnly: [], both: [], bOnly: [], neither: [] };
  for (const id of ids) parts[a.has(id) ? (b.has(id) ? "both" : "aOnly") : b.has(id) ? "bOnly" : "neither"].push(id);
  return parts;
}

/** One sentence for an outcome: status, target and what decided, blocked or competed. */
export function explainOutcome(outcome: OverlayOutcome | null | undefined, text: (key: string | null) => string, decisionText: (id: string) => string) {
  if (!outcome) return "no outcome";
  const by = outcome.decidedBy.length ? ` by ${outcome.decidedBy.map(decisionText).join("; ")}` : "";
  if (outcome.status === "changed") return `changes to ${text(outcome.proposedKey)}${by}`;
  if (outcome.status === "conflicting") return `conflict: ${outcome.conflicting.map((item) => `${decisionText(item.decision_id)} wants ${text(item.proposed ? labelKey(item.proposed) : null)}`).join(" vs ")}`;
  if (outcome.status === "blocked") return `keeps ${text(outcome.currentKey)}; ${outcome.blocked.map((block) => `${decisionText(block.decision_id)} would assign ${text(labelKey(block.would_assign))}, stopped by ${block.by.replaceAll("_", " ")}`).join("; ")}`;
  if (outcome.status === "unresolved") return `unresolved: ${outcome.reason}`;
  return outcome.decidedBy.length ? `keeps ${text(outcome.currentKey)}${by}` : `keeps ${text(outcome.currentKey)} (no decision applies)`;
}
