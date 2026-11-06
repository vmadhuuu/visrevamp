import { useQuery } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useState, useId, useRef, type MouseEvent as ReactMouseEvent, useLayoutEffect } from "react";
import { arc, brush, line, pointer, select, zoom, zoomIdentity, type ZoomBehavior, type ZoomTransform } from "d3";
import { Blend, Minus, Plus, RotateCcw, Eye, Flag, PenLine, X, ChevronDown, ChevronRight } from "lucide-react";
import { useGovernance } from "../../../governance/context";
import { conventionOf, conventionShort, intentOf } from "../../../governance/convention";
import { activeArtifacts } from "../../../governance/activeArtifact";
import { describeDecision, labelKey, labelText } from "../../../governance/decisionForm";
import { groupCount, groupingByKey, groupingOptions, groupOf, workingIsAi, evidenceRows } from "../../../governance/model";
import { OUTCOME, OUTCOME_ORDER } from "../../../governance/outcomeStatus";
import { governanceKey } from "../../../governance/useReferenceGovernance";
import { useSourceNames } from "../../../governance/vocabulary";
import { referencePlanApi } from "../../../services/referencePlanApi";
import { cx } from "../../../styles/boundaryUi";
import type { AnnotationCase, DecisionDraft, PlanOccurrence, RepairPlan, OutcomeStatus, PlanBlock, PlanOutcome, PlanCase, Challenge, ChallengeKind, ChallengeOption, ChallengeSuggestions, Compilation, ProposedAction, WhatIf, VerificationQuestion } from "../../../types";
import { useVerificationQuestions, verificationEnabled, contextGroups, type Point, contextSeed, overlayItems, proposedEntityItems, appliesIn, compareOutcomes, explainOutcome, overlayOutcomes, targetLegend, type OverlayOutcome, contrastingExamples, nearestContexts, sourceKeys, CAPTION_HEIGHT, consequenceLayout, type ContextSeed, type OverlayItem, type OutcomeDiff, type OverlapPart, type OverlayTarget, OVERLAP_PARTS, entityDistribution, groupSummary, overlapParts, petalDistribution, type ReviewExample, effectiveTargetKey } from "./consequenceModel";
import { useSvgSize } from "../../../hooks/useSvgSize";
import { evidencePath, hoverFocus, selection } from "../../../styles/semanticColors";
import { BADGE_GAP, GRID, INK, INK_2, MUTED, NAME_LINE, SURFACE, leanFill, leanInk, leanText, pathDistance } from "../petalGraph";
import { contextParts, unitOf } from "../../../governance/medium";
import { APPLICABILITY, challengeable, describePredicate, ELIGIBILITY, EVIDENCE, KINDS } from "../../../governance/interpretation";

// ── ConsequenceOverlay.tsx ────────────────────────────────────────────────────────────────────
type Props = {
  cases: AnnotationCase[];
  selectedCaseId: string | null;
  onCaseSelect: (caseId: string) => void;
  onGroupSelect?: (key: string, label: string, ids: string[]) => void;
  onHoverCase?: (caseId: string | null) => void;
};

/** View 4's own grouping: petals by similar source context (not a planner scope, so not shared with View 3). */
const CONTEXT = "context";

/** Every decision id an outcome involves (deciding, blocked or competing). */
const idsOf = (plan: RepairPlan | undefined) => new Set((plan?.outcomes ?? []).flatMap((outcome) =>
  [...outcome.decided_by, ...outcome.blocked.map((block) => block.decision_id), ...outcome.conflicting.map((item) => item.decision_id)]));

/** A plan's five outcomes as one small proportional bar (inside the A/B switch). */
function MiniBar({ plan, testId }: { plan?: RepairPlan; testId: string }) {
  const total = Math.max(1, plan?.outcomes.length ?? 0);
  return <span data-testid={testId} aria-hidden="true" className="flex h-2 w-11 overflow-hidden rounded-sm bg-slate-200">
    {plan && OUTCOME_ORDER.map((status) => plan.counts[status] > 0 && <span key={status} style={{ width: `${(100 * plan.counts[status]) / total}%`, background: OUTCOME[status].color }} className="border-r border-white last:border-r-0" />)}
  </span>;
}

/**
 * View 4 in Consequences mode, for a bridged reference-planner region. Candidate A is the saved
 * plan, or a draft the reviewer pinned; candidate B is the draft being edited in View 3 (or the
 * saved plan). Both come from POST /preview, which never writes; nothing here saves, decides,
 * applies or touches the working boundary. Positions are computed without either plan (and
 * without the selection), so they stay put when switching candidates or selecting a mention.
 */
export function ConsequenceOverlay({ cases, selectedCaseId, onCaseSelect, onGroupSelect, onHoverCase }: Props) {
  const governance = useGovernance();
  const names = useSourceNames();
  const [pinned, setPinned] = useState<DecisionDraft | null>(null);
  const [showing, setShowing] = useState<"A" | "B">("B");
  const [layoutMode, setLayoutMode] = useState<"context" | "entity">("context");
  // Petals: the shared context grouping unless View 4 picked its own; similar context when the shared one cannot separate mentions.
  const [petalsBy, setPetalsBy] = useState<string | null>(null);
  const caseId = governance?.caseId ?? "";
  const pinnedPlan = useQuery({
    queryKey: [...governanceKey(caseId), "preview", "candidate-a", JSON.stringify(pinned)],
    queryFn: () => referencePlanApi.preview(caseId, { draft_decisions: [pinned!] }),
    enabled: Boolean(governance && pinned),
    retry: false,
  });
  const summaries = useQuery({ queryKey: ["reference-plan", "cases"], queryFn: () => referencePlanApi.cases(), staleTime: Infinity, enabled: Boolean(governance) });
  const datasetId = summaries.data?.find((item) => item.id === caseId)?.dataset_id;
  // The label-blind MiniLM context map View 1 also draws (cached; absent maps fall back to wording).
  const contextMap = useQuery({ queryKey: ["reference-plan", "context-map", datasetId], queryFn: () => referencePlanApi.contextMap(datasetId!), staleTime: Infinity, enabled: Boolean(datasetId), retry: false });
  // EXPERIMENTAL: decision-sensitive verification questions about the previewed draft (hidden unless ?exp=verify).
  const [verifying] = useState(() => verificationEnabled(typeof window === "undefined" ? "" : window.location.search));
  const verification = useVerificationQuestions(verifying);
  const caseData = governance?.caseData;
  const caseIdOf = useMemo(() => {
    const map = new Map(cases.flatMap((item) => (typeof item.dataset_metadata?.occurrence_id === "string" ? [[item.dataset_metadata.occurrence_id, item.annotation_id] as const] : [])));
    return (occurrenceId: string) => map.get(occurrenceId) ?? null;
  }, [cases]);
  const position = useMemo(() => {
    const points = new Map<string, Point>((contextMap.data?.available ? contextMap.data.review ?? [] : []).filter((point) => point.case_id === caseId).map((point) => [point.id, [point.x, point.y]]));
    return (id: string) => points.get(id) ?? null;
  }, [contextMap.data, caseId]);
  const shared = useMemo(() => (caseData ? groupingByKey(caseData, governance?.groupingKey) : null), [caseData, governance?.groupingKey]);
  // The shared grouping cannot separate mentions when it yields one group, or one group holds nearly all of them.
  const separates = useMemo(() => {
    if (!caseData || !shared) return false;
    const sizes = new Map<string, number>();
    for (const occurrence of caseData.occurrences) { const value = groupOf(shared, occurrence).value; sizes.set(value, (sizes.get(value) ?? 0) + 1); }
    return sizes.size >= 2 && Math.max(...sizes.values()) < 0.9 * caseData.occurrences.length;
  }, [caseData, shared]);
  const chosen = petalsBy ?? (separates ? shared!.key : CONTEXT);
  const context = useMemo(() => (caseData && chosen === CONTEXT ? contextGroups(caseData, position) : null), [caseData, chosen, position]);
  const grouping = chosen === CONTEXT || !caseData ? null : groupingByKey(caseData, chosen);
  const groupingLabel = grouping?.label ?? "Context";
  const contextItems = useMemo(() => {
    if (!caseData) return [];
    const groupFor = (occurrence: PlanOccurrence) => (context ? context.groupOf.get(occurrence.id)! : groupOf(grouping!, occurrence));
    return overlayItems(caseData, cases, groupFor, groupingLabel, position);
  // eslint-disable-next-line react-hooks/exhaustive-deps -- grouping is derived from `chosen`
  }, [caseData, cases, context, chosen, groupingLabel, position]);
  // The pole of the original field: the population's most typical context (label-blind, plan-free).
  const seed = useMemo(() => (caseData ? contextSeed(caseData, contextItems, position) : contextSeed({ occurrences: [] } as unknown as NonNullable<typeof caseData>, [])), [caseData, contextItems, position]);
  // The shown artifact (B) and its baseline (A) come from the same selector as the bottom dock
  // (governance/activeArtifact.ts): a refinement against the compiled baseline, a draft against the
  // saved plan, else the compiled proposal or the saved plan alone.
  const artifacts = governance ? activeArtifacts(governance) : null;
  const compiled = governance?.compiled?.case_id === caseId ? governance.compiled : null;
  const refinement = artifacts?.primary.kind === "refinement" ? governance!.refinement : null;
  const steering = Boolean(refinement);
  const planA: RepairPlan | undefined = steering ? artifacts!.baseline!.plan : pinned ? pinnedPlan.data : artifacts?.baseline?.plan ?? governance?.savedPlan;
  const planB: RepairPlan | undefined = artifacts?.primary.plan;
  // A convention being taught by examples (View 3) is a what-if against the saved plan, like a draft decision.
  const taught = compiled?.interpretation_state === "draft";
  const comparing = steering || Boolean(pinned || governance?.previewing || taught);
  // Panel votes first, as View 2 does, so every entity keeps one colour across the views.
  const extraLabels = useMemo(() => [...(caseData?.occurrences.flatMap((item) => item.panel?.votes.map((vote) => vote.label) ?? []) ?? []), ...[planA, planB].flatMap((plan) => plan?.outcomes.flatMap((outcome) => [outcome.proposed, ...outcome.conflicting.map((item) => item.proposed)]) ?? [])].filter((label): label is NonNullable<typeof label> => Boolean(label)), [caseData, planA, planB]);
  const targets = useMemo(() => (caseData ? targetLegend(caseData, extraLabels) : new Map()), [caseData, extraLabels]);
  const outcomesA = useMemo(() => overlayOutcomes(planA, caseIdOf), [planA, caseIdOf]);
  const outcomesB = useMemo(() => overlayOutcomes(planB, caseIdOf), [planB, caseIdOf]);
  // Steering: exactly the backend's per-occurrence differences (eligibility and applicability too, not only planner outcomes).
  const refinedDiffs = refinement?.preview.diffs;
  const diffs = useMemo(() => {
    if (refinedDiffs) return refinedDiffs.flatMap((diff) => {
      const caseId = caseIdOf(diff.occurrence_id);
      return caseId ? [{ caseId, occurrenceId: diff.occurrence_id, a: outcomesA.get(caseId) ?? null, b: outcomesB.get(caseId) ?? null,
        change: "status" as const, why: `${diff.changes.join(", ").replaceAll("_", " ")}: ${diff.because.join("; ")}` }] : [];
    });
    return comparing ? compareOutcomes(outcomesA, outcomesB, (key) => targets.get(key ?? "")?.text ?? "no label") : [];
  }, [refinedDiffs, caseIdOf, comparing, outcomesA, outcomesB, targets]);
  // For the experimental review list: label-blind context neighbours and what each source says.
  const nearest = useMemo(() => (caseData ? nearestContexts(caseData, contextItems, position) : new Map<string, string>()), [caseData, contextItems, position]);
  const sources = useMemo(() => (caseData ? sourceKeys(caseData, contextItems) : new Map()), [caseData, contextItems]);
  const [focus, setFocus] = useState<Focus | null>(null);
  const [tab, setTab] = useState<"inspect" | "diffs" | "verify" | "review" | "challenge">("inspect");
  // The selected occurrences (workspace case ids; stable, never positions) and the subset being challenged.
  const [selection, setSelection] = useState<string[]>([]);
  const [challenging, setChallenging] = useState<string[] | null>(null);
  // The field's hit test for overlays (a function in state: wrap it so React does not call it).
  const [covers, setCoversState] = useState<((x: number, y: number, w: number, h: number) => boolean) | null>(null);
  const setCovers = useCallback((test: (x: number, y: number, w: number, h: number) => boolean) => setCoversState(() => test), []);
  // A new comparison opens on its differences; leaving it returns to the inspector. An open challenge stays in front.
  useEffect(() => { setTab((now) => (now === "challenge" ? now : comparing ? "diffs" : "inspect")); }, [comparing]);
  // A new compilation is a new baseline: the previous selection and challenge no longer refer to it.
  const compiledId = governance?.compiled?.id;
  useEffect(() => { setChallenging(null); setSelection([]); setTab("inspect"); }, [compiledId]);
  const highlightIds = governance?.highlight?.ids;
  const emphasis = useMemo(() => (highlightIds ? new Set(highlightIds.flatMap((id) => caseIdOf(id) ?? [])) : null), [highlightIds, caseIdOf]);
  const shown = showing === "A" ? outcomesA : outcomesB;
  const shownPlan = showing === "A" ? planA : planB;
  const involved = idsOf(shownPlan);
  const structure = !comparing && involved.size === 0;
  const targetGrouping = layoutMode === "entity" && !structure;
  const items = useMemo(() => targetGrouping ? proposedEntityItems(contextItems, shown, targets) : contextItems, [targetGrouping, contextItems, shown, targets]);
  const contextGroupOf = useMemo(() => new Map(contextItems.map((item) => [item.caseId, item.group])), [contextItems]);
  if (!governance) return null;
  if (!caseData) return <div role="status" className="grid place-items-center p-4 text-[10px] text-slate-500">Loading the reference plan…</div>;

  const saved = new Map(governance.decisions.map((decision) => [decision.id, decision]));
  // A decision names the convention it implements, so every outcome explanation shows the intent behind it.
  const implementing = (decision: DecisionDraft) => { const convention = conventionOf(decision, governance.conventions); return convention ? `, implementing “${conventionShort(convention, 48)}”` : ""; };
  const decisionText = (id: string) => {
    const decision = saved.get(id);
    if (decision) return `${id} v${decision.version}: ${describeDecision(decision, caseData)}${implementing(decision)}`;
    if (id.startsWith("compiled-")) return taught ? `${id}: proposal of the convention being taught by examples (not authorized)` : `${id}: compiled proposal of convention ${compiled?.convention_id ?? ""} (not saved)`;
    const drafted = refinement && id.startsWith("draft-") ? refinement.action.decisions?.[Number(id.slice(6)) - 1] : null;
    if (drafted) return `${id} (reviewer draft, not saved): ${describeDecision(drafted, caseData)}`;
    const draft = showing === "A" ? pinned : governance.draft;
    return draft ? `${id} (unsaved): ${describeDecision(draft, caseData)}${implementing(draft)}` : id;
  };
  const occurrenceOfCase = new Map(items.map((item) => [item.caseId, item.occurrenceId]));
  const occurrenceById = new Map(caseData.occurrences.map((item) => [item.id, item]));
  const surfaceOf = (id: string) => cases.find((item) => item.annotation_id === id)?.surface_value ?? id;
  const documentOf = (id: string) => occurrenceById.get(occurrenceOfCase.get(id) ?? "")?.document_id ?? id;
  const panelOf = (id: string) => { const panel = occurrenceById.get(occurrenceOfCase.get(id) ?? "")?.panel; return panel ? { marked: panel.marked_by, size: panel.size } : null; };
  const active = governance.decisions.filter((decision) => decision.status === "active").length;
  const savedLabel = `Saved plan · ${active} ${active === 1 ? "decision" : "decisions"}`;
  const compiledLabel = !compiled ? savedLabel : taught
    ? `Convention draft from examples · ${compiled.summary.proposed_changes} eligible · not authorized`
    : `Compiled proposal · interpretation v${compiled.interpretation_version} (${compiled.interpretation_state}) · ${compiled.summary.proposed_changes} eligible`;
  // A/B labels in the dock's words: artifact · versions · authorization.
  const artifactText = (artifact: { label: string; version: string; authorization: string }) => `${artifact.label} · ${artifact.version} · ${artifact.authorization}`;
  const labelA = refinement ? `A · ${artifactText(artifacts!.baseline!)}` : pinned ? `Pinned draft: ${describeDecision(pinned, caseData)}` : savedLabel;
  const labelB = refinement ? `B · ${artifactText(artifacts!.primary)}: ${refinement.action.description}`
    : governance.previewing && governance.draft ? `Draft: ${describeDecision(governance.draft, caseData)}` : compiled ? compiledLabel : savedLabel;
  // The hub's decisions: the shown candidate's unsaved ones when it has any, else the saved ones.
  const savedIds = new Set(governance.decisions.filter((decision) => decision.status === "active").map((decision) => decision.id));
  const unsaved = new Set([...involved].filter((id) => !savedIds.has(id)));
  const shownDraft = showing === "A" ? pinned : governance.previewing ? governance.draft : null;
  // No decision touches the shown candidate: the flower shows context and current labels only.
  const hub: Hub = {
    letter: comparing ? showing : structure ? "Now" : "Plan",
    title: showing === "A" ? labelA : labelB,
    detail: unsaved.size && shownDraft ? describeDecision(shownDraft, caseData).split(" · ")[0] : structure ? "no decision" : `${active} saved`,
  };
  // Applicability (A/B only): where each candidate's own decisions apply, from the planner's exact
  // scope membership. A's own are the pinned draft's, else the saved decisions; B's are the draft's.
  const ownOf = (plan: RepairPlan | undefined, unsavedOnly: boolean) => Object.keys(plan?.decisions ?? {}).filter((id) => (unsavedOnly ? !savedIds.has(id) : savedIds.has(id)));
  const appliesA = comparing ? appliesIn(planA, ownOf(planA, Boolean(pinned)), caseIdOf) : null;
  const appliesB = comparing ? appliesIn(planB, ownOf(planB, true), caseIdOf) : null;
  const applicability: Applicability | undefined = !comparing ? undefined : appliesA && appliesB
    ? { a: appliesA, b: appliesB, aLabel: labelA, bLabel: labelB }
    : { unavailable: "Where A and B apply is not shown: this planner response has no scope membership. Outcome differences are listed below." };
  const options = groupingOptions(caseData);
  const groups = new Set(items.map((item) => item.group)).size;
  const petalNote = targetGrouping
    ? `${groups} groups by effective proposed entity or unresolved status; these petals do not represent context similarity`
    : chosen === CONTEXT
    ? `${groups} context groups from ${context?.source === "map" ? "the MiniLM context map" : "shared wording"}${petalsBy ? "" : ` (${shared?.label.toLowerCase() ?? "metadata"} cannot separate these mentions)`}; not evidence of correctness`
    : `${groups} ${groupingLabel.toLowerCase()} groups, label-free`;
  /** Select occurrences (Shift extends): highlighted across views; the inspector lists exactly them. */
  const choose = (caseIds: string[], label: string) => {
    setSelection(caseIds);
    governance.setHighlight(caseIds.length ? { label, ids: caseIds.flatMap((id) => occurrenceOfCase.get(id) ?? []) } : null);
    setTab("inspect");
  };
  const inspectGroup = (_key: string, label: string, caseIds: string[], extend = false) => {
    if (extend && selection.length) {
      choose([...new Set([...selection, ...caseIds])], `selected in View 4`);
      setFocus(null);
      return;
    }
    const ids = caseIds.flatMap((id) => occurrenceOfCase.get(id) ?? []);
    const name = `${groupingLabel}: ${label}`;
    // Clicking the focused petal again releases it.
    if (governance.highlight?.label === name) { governance.setHighlight(null); setFocus(null); setSelection([]); return; }
    governance.setHighlight({ label: name, ids });
    if (ids[0]) governance.selectOccurrence(ids[0]);
    setFocus({ kind: "petal", key: _key, title: label, caseIds });
    setSelection(caseIds);
    setTab("inspect");
  };
  const selectMention = (id: string, extend = false) => {
    if (extend) {
      choose(selection.includes(id) ? selection.filter((item) => item !== id) : [...selection, id], "selected in View 4");
      setFocus(null);
      return;
    }
    setFocus({ kind: "mention", caseId: id }); setSelection([id]); setTab("inspect"); onCaseSelect(id);
  };
  const clearSelection = () => { setSelection([]); setFocus(null); setChallenging(null); if (governance.highlight) governance.setHighlight(null); };
  /** Highlight mentions across Views 1–4; the same highlight again releases it. */
  const highlightCases = (label: string, caseIds: string[]) => {
    if (governance.highlight?.label === label) { governance.setHighlight(null); return; }
    governance.setHighlight({ label, ids: caseIds.flatMap((id) => occurrenceOfCase.get(id) ?? []) });
  };
  const inspectEvidence = (id: string) => { const occurrence = occurrenceOfCase.get(id); if (occurrence) { setFocus({ kind: "mention", caseId: id }); governance.requestFocus("evidence", occurrence); } };
  const refine = (id: string) => { const occurrence = occurrenceOfCase.get(id); if (occurrence) { setFocus({ kind: "mention", caseId: id }); governance.requestFocus("decision", occurrence); } };
  const short = (key: string | null) => (key ? targets.get(key)?.text.replace(/ \(Q\d+\)$/, "") : null) ?? "no label";
  const outcomeText = (outcome: OverlayOutcome | null) => {
    if (!outcome) return "no outcome";
    return outcome.status === "changed" ? `→ ${short(outcome.proposedKey)}` : outcome.status === "conflicting" ? `conflict: ${outcome.towards.map(short).join(" vs ")}` : outcome.status === "retained" ? `keeps ${short(outcome.currentKey)}` : OUTCOME[outcome.status].label.toLowerCase();
  };
  const responsible = (outcome: OverlayOutcome | null) => outcome ? [...outcome.decidedBy, ...outcome.blocked.map((block) => block.decision_id), ...outcome.conflicting.map((item) => item.decision_id)] : [];
  const working = `${names(caseData.working_reference)}${workingIsAi(caseData) ? ", AI" : ""}`;
  const petalOf = new Map(items.map((item) => [item.caseId, item.groupLabel]));
  // A/B differences by pattern: same petal, same A and B outcome, same responsible decisions.
  const patterns = new Map<string, { petal: string; a: string; b: string; because: string; caseIds: string[] }>();
  for (const diff of diffs) {
    const because = [...new Set([...responsible(diff.a), ...responsible(diff.b)])].map(decisionText).join("; ") || "no decision applies";
    const petal = petalOf.get(diff.caseId) ?? "";
    const key = [petal, outcomeText(diff.a), outcomeText(diff.b), because].join("|");
    const row = patterns.get(key) ?? { petal, a: outcomeText(diff.a), b: outcomeText(diff.b), because, caseIds: [] };
    row.caseIds.push(diff.caseId);
    patterns.set(key, row);
  }
  const inspectOverlap = (label: string, caseIds: string[]) => {
    const ids = caseIds.flatMap((id) => occurrenceOfCase.get(id) ?? []);
    governance.setHighlight({ label: `${label} (View 4)`, ids });
    if (ids[0]) governance.selectOccurrence(ids[0]);
  };
  const inspectSegment = (key: string, title: string, status: keyof typeof OUTCOME, caseIds: string[]) => {
    if (!caseIds.length) return;
    const label = `${OUTCOME[status].label.toLowerCase()} in ${title}`;
    governance.setHighlight({ label, ids: caseIds.flatMap((id) => occurrenceOfCase.get(id) ?? []) });
    setSelection(caseIds);
    setFocus({ kind: "petal", key: `${key}:${status}`, title: `${title} · ${OUTCOME[status].label.toLowerCase()}`, caseIds, segmentStatus: status });
    setTab("inspect");
    onCaseSelect(caseIds[0]);
  };
  const showPattern = (row: { petal: string; caseIds: string[] }) => {
    const ids = row.caseIds.flatMap((id) => occurrenceOfCase.get(id) ?? []);
    governance.setHighlight({ label: `A≠B in ${row.petal}`, ids });
    if (row.caseIds[0]) onCaseSelect(row.caseIds[0]);
  };
  const counts = shownPlan?.counts;
  const statusLabel = (status: string) => `${status} (View 4)`;
  const textOf = (key: string | null) => short(key);
  const examples = structure ? [] : contrastingExamples({ outcomes: shown, groupOf: contextGroupOf, sources, nearest, differing: new Set(diffs.map((diff) => diff.caseId)), surfaceOf });
  const questions = verifying && governance.previewing && governance.draft ? (verification.data?.questions ?? []) : [];
  // The human intent being evaluated: the conventions the shown candidate's decisions cite (saved and unsaved).
  const shownDecisions = [...involved].flatMap((id) => { const decision = saved.get(id) ?? (unsaved.has(id) ? shownDraft : null); return decision ? [decision] : []; });
  const intent = intentOf(shownDecisions, governance.conventions);
  const intentText = intent.cited.length
    ? `Intent: ${intent.cited.map((item) => `“${conventionShort(item, 40)}”`).join(", ")}${intent.uncited ? ` + ${intent.uncited} one-off` : ""}`
    : "Intent: no convention cited";
  const intentTitle = intent.cited.length
    ? `${intent.cited.map((item) => `“${item.statement}” (${item.state}${item.applies_when ? `; applies when ${item.applies_when}` : ""})`).join("\n")}\nThe planner evaluates the decisions that cite a convention, not its text; the outcomes below follow from those decisions.${intent.uncited ? `\n${intent.uncited} decision(s) cite no convention.` : ""}`
    : "The decisions evaluated here cite no annotation convention: they are one-off decisions. Write and authorize a convention in View 3 A, then cite it in a decision.";
  const inspection = {
    caseData, occurrenceOf: (id: string) => occurrenceById.get(occurrenceOfCase.get(id) ?? ""), caseIdOf, surfaceOf, petalOf: (id: string) => petalOf.get(id) ?? "",
    targets, names, shown, outcomesA, outcomesB, comparing, structure, shownPlan, decisionText, working,
    onHighlight: highlightCases, onInspectEvidence: inspectEvidence, onRefine: refine, onSelectMention: selectMention,
  };

  return (
    <div data-testid="consequence-overlay" data-structure={structure || undefined} className="grid min-h-0 min-w-0 grid-cols-[minmax(0,1fr)] grid-rows-[auto_minmax(0,1fr)_auto]">
      {/* Fixed-height header and footer: no state (default, draft, A or B) ever resizes the flower, so nothing moves. */}
      <div className="grid h-[52px] content-center gap-1 border-b border-slate-200 px-2.5 text-[10.5px] text-slate-600">
        <div data-testid="overlay-compare" className="flex min-w-0 flex-nowrap items-center gap-x-2 whitespace-nowrap">
          {comparing ? (
            <div role="radiogroup" aria-label="Candidate shown on the field" className="inline-flex shrink-0 overflow-hidden rounded border border-slate-300">
              {(["A", "B"] as const).map((name) => (
                <button key={name} type="button" role="radio" aria-checked={showing === name} data-testid={`overlay-show-${name}`} title={name === "A" ? labelA : labelB}
                  className={cx("inline-flex items-center gap-1 px-1.5 py-px", showing === name ? "bg-slate-800 font-semibold text-white" : "bg-white hover:bg-slate-50")} onClick={() => setShowing(name)}>
                  {name}<MiniBar plan={name === "A" ? planA : planB} testId={`overlay-summary-${name}`} />
                </button>
              ))}
            </div>
          ) : <span data-testid="overlay-shown" className="min-w-0 shrink truncate rounded bg-slate-100 px-1.5 font-semibold text-slate-700" title={labelB}>{structure ? "No decision yet" : compiled ? compiledLabel : savedLabel}</span>}
          <span data-testid="overlay-candidate-a" className="sr-only">A {labelA}</span>
          <span data-testid="overlay-candidate-b" className="sr-only">B {labelB}</span>
          {comparing && <span className="min-w-0 truncate text-slate-700" title={showing === "A" ? labelA : labelB}>{showing === "A" ? labelA : labelB}</span>}
          {governance.previewPending && <span data-testid="overlay-preview-pending" role="status" className="shrink-0 rounded bg-sky-50 px-1.5 text-[#155d8d]">Updating preview…</span>}
          {comparing && <span data-testid="overlay-differ-count" className="shrink-0 rounded bg-amber-50 px-1.5 font-semibold text-[#7c3d06]">{diffs.length} {diffs.length === 1 ? "differs" : "differ"}</span>}
          {!structure && <span data-testid="overlay-intent" data-cited={intent.cited.length} title={intentTitle} className={cx("min-w-0 shrink truncate rounded px-1.5", intent.cited.length ? "bg-[#eef4fa] text-[#245d96]" : "bg-slate-50 text-slate-500")}>{intentText}</span>}
          {!comparing && <span className="min-w-0 truncate text-slate-400">{structure ? "Preview a decision in View 3 to see its consequences here." : compiled ? "Select occurrences to inspect or challenge their outcome." : "Preview a draft in View 3 to compare it with this plan."}</span>}
          <span className="ml-auto inline-flex shrink-0 items-center gap-1">
            <span role="group" aria-label="Group by" className="inline-flex shrink-0 items-center gap-0.5 rounded border border-slate-300 bg-white px-0.5">
              <span className="px-1 text-slate-500">Group by:</span>
              <button type="button" data-testid="overlay-layout-context" aria-pressed={!targetGrouping} onClick={() => setLayoutMode("context")}
                className={cx("rounded px-1.5 py-0.5", !targetGrouping ? "bg-slate-800 font-semibold text-white" : "text-slate-700 hover:bg-slate-50")}>Context</button>
              <button type="button" data-testid="overlay-layout-entity" aria-pressed={targetGrouping} disabled={structure} onClick={() => setLayoutMode("entity")}
                title={structure ? "Preview a decision to group its proposed outcomes" : "Group by each outcome's effective proposed entity; conflicts and unresolved mentions stay separate"}
                className={cx("rounded px-1.5 py-0.5 disabled:opacity-40", targetGrouping ? "bg-slate-800 font-semibold text-white" : "text-slate-700 hover:bg-slate-50")}>Proposed entity</button>
            </span>
            {!targetGrouping && <label className="inline-flex items-center gap-1 text-slate-500" title={`${petalNote}. Context petals never use reference labels, plans or outcomes.`}>Petals
              <select data-testid="overlay-grouping" aria-label="Group petals by" value={chosen} onChange={(event) => {
                setPetalsBy(event.target.value);
                if (event.target.value !== CONTEXT) governance.setGroupingKey(event.target.value);
              }} className="max-w-[9rem] rounded border border-slate-300 px-0.5 text-[10.5px] text-slate-700">
                {options.map((option) => <option key={option.key} value={option.key}>{option.label} ({groupCount(caseData, option)})</option>)}
                <option value={CONTEXT}>Similar context</option>
              </select>
            </label>}
            {governance.draft && <button type="button" data-testid="overlay-pin" title="Keep this draft as A, then edit another draft as B" className="rounded border border-slate-300 px-1.5"
              onClick={() => { setPinned(governance.draft); setShowing("B"); }}>Pin as A</button>}
            {pinned && <button type="button" data-testid="overlay-unpin" className="rounded border border-slate-300 px-1.5" onClick={() => setPinned(null)}>Clear A</button>}
            {refinement && <button type="button" data-testid="overlay-clear-refinement" title="Stop comparing with the drafted refinement (it stays drafted on its challenge)" className="rounded border border-slate-300 px-1.5"
              onClick={() => governance.setRefinement(null)}>Clear B</button>}
          </span>
        </div>
        <div data-testid="overlay-legend" className="flex min-w-0 flex-nowrap items-center gap-x-2.5 overflow-hidden whitespace-nowrap text-[10px]">
          {OUTCOME_ORDER.map((status) => (
            <button key={status} type="button" data-testid={`overlay-count-${status}`} data-count={counts?.[status] ?? 0} aria-pressed={governance.highlight?.label === statusLabel(status)}
              title={`${OUTCOME[status].help} Click to highlight these mentions in Views 1–4.`}
              onClick={() => highlightCases(statusLabel(status), [...shown.values()].filter((outcome) => outcome.status === status).map((outcome) => outcome.caseId))}
              className={cx("shrink-0 items-center gap-1 rounded px-1 text-slate-700 hover:bg-slate-100", governance.highlight?.label === statusLabel(status) && "bg-slate-800 text-white hover:bg-slate-700", structure || !counts?.[status] ? "hidden" : "inline-flex")}>
              <svg width="12" height="12" aria-hidden="true"><g transform="translate(6 6)"><circle r="4.2" fill="none" stroke={OUTCOME[status].color} strokeWidth={status === "changed" || status === "conflicting" ? 2.2 : status === "retained" ? 1 : 1.4} strokeDasharray={status === "unresolved" ? "2 1.6" : undefined} />{status === "blocked" && <line x1="-3" y1="3" x2="3" y2="-3" stroke={OUTCOME.blocked.color} strokeWidth="1.4" />}</g></svg>
              <b className="tabular-nums">{counts?.[status] ?? 0}</b> {OUTCOME[status].label.toLowerCase()}
            </button>
          ))}
          {structure && <span className="shrink-0 text-slate-500" title="With no decision, rings are neutral and nothing is called an error or exception.">Cores: current labels ({working})</span>}
          <span data-testid="overlay-preview-only" className="ml-auto shrink-0 rounded bg-slate-100 px-1.5 text-slate-600" title="Saving a governance decision records it; it never edits an annotation. Machine (HarmonyGNN) proposals are in Boundary mode.">
            {structure ? "Current annotations · nothing proposed" : comparing ? "Read-only preview · nothing is applied" : "Read-only · nothing is applied"}</span>
          <span className="sr-only">Working annotation: {working}</span>
        </div>
      </div>
      {/* The field and, in its upper-left corner, the entity legend (full names; geometry untouched). */}
      <div className="relative grid min-h-0 min-w-0 grid-cols-[minmax(0,1fr)]">
      <ConsequenceField items={items} seed={seed} outcomes={shown} structure={structure} diffs={diffs} comparing={comparing} targets={targets} hub={hub} surfaceOf={surfaceOf} documentOf={documentOf} panelOf={panelOf} decisionText={decisionText}
        layoutMode={targetGrouping ? "entity" : "context"} contextGroupOf={contextGroupOf} onInspectSegment={inspectSegment}
        selectedCaseId={selectedCaseId} groupingLabel={targetGrouping ? "Proposed entity" : groupingLabel} emphasis={emphasis} workingName={working} applicability={applicability}
        onInspectGroup={inspectGroup} onInspectOverlap={inspectOverlap} onCaseSelect={selectMention} onBackground={clearSelection} onObstructionTest={setCovers} onGroupSelect={onGroupSelect} onHoverCase={onHoverCase} />
      <EntityLegend targets={targets} outcomes={shown} structure={structure} covers={covers} />
      </div>
      {/* Fixed-height inspector: tabs never resize the field. Inactive tabs stay mounted (hidden). */}
      <div data-testid="overlay-inspector" className="grid h-[196px] min-w-0 grid-rows-[1.9rem_minmax(0,1fr)] border-t border-slate-200 text-[13px] leading-snug">
        <div role="tablist" aria-label="View 4 details" className="flex min-w-0 items-end gap-3 border-b border-slate-100 px-2.5">
          {([["inspect", focus?.kind === "petal" ? `Inspect ${focus.title.length > 18 ? `${focus.title.slice(0, 17)}…` : focus.title}` : "Inspect"], ...(comparing ? [["diffs", `A/B differences (${diffs.length})`]] : []), ...(challenging ? [["challenge", "Challenge"]] : []), ...(questions.length ? [["verify", `Verify (${questions.length}) · exp.`]] : []), ...(examples.length ? [["review", `Worth a look (${examples.length}) · exp.`]] : [])] as Array<[typeof tab, string]>).map(([id, label]) => (
            <button key={id} type="button" role="tab" data-testid={`overlay-tab-${id}`} aria-selected={tab === id} onClick={() => setTab(id)}
              className={cx("-mb-px shrink-0 border-b-2 pb-1 text-[12.5px] font-semibold", tab === id ? "border-[#1f5fb0] text-slate-900" : "border-transparent text-slate-500 hover:text-slate-800")}>{label}</button>
          ))}
          <span data-testid="overlay-grouping-note" className="ml-auto min-w-0 truncate pb-1 text-[11px] text-slate-400" title={petalNote}>{petalNote}</span>
        </div>
        <div role="tabpanel" hidden={tab !== "inspect"} className="min-h-0 overflow-auto px-2.5 py-1">
          {compiled && selection.length > 0
            ? <SelectionInspector key={selection.join(",")} compiled={compiled} occurrenceIds={selection.flatMap((id) => occurrenceOfCase.get(id) ?? [])}
              occurrenceOf={(id) => occurrenceById.get(id)} onInspectEvidence={(id) => { const caseId = caseIdOf(id); if (caseId) inspectEvidence(caseId); }}
              onRefine={(id) => { const caseId = caseIdOf(id); if (caseId) refine(caseId); }}
              onPoint={(id) => { const caseId = caseIdOf(id); if (caseId) onCaseSelect(caseId); }}
              onNarrow={(ids) => choose(ids.flatMap((id) => caseIdOf(id) ?? []), "selected in View 4")}
              onClear={clearSelection} onChallenge={taught ? undefined : (ids) => { setChallenging(ids); setTab("challenge"); }} />
            : <ConsequenceInspector {...inspection} focus={focus} selectedCaseId={selectedCaseId}
              hint={taught
                ? "A convention being taught by examples in View 3 (not authorized): select occurrences to inspect their outcome, then refine the draft there."
                : compiled
                ? "Click a petal or a mention to select it (Shift-click adds to the selection); the selected occurrences' compiled outcomes can be challenged."
                : structure
                  ? "Exploring current annotations: petals group mentions by context and glyph cores show their current links; nothing is proposed. Click a petal or a mention to inspect it. To see consequences, preview a decision in View 3 (B) or compile an approved convention interpretation (View 3 A)."
                  : "Click a petal to see its labels and disagreements, or a mention to see its evidence and outcome. No compiled convention yet, so there are no proposed repairs to challenge."} />}
        </div>
        {challenging && compiled && (
          <div role="tabpanel" hidden={tab !== "challenge"} data-testid="overlay-challenge" className="min-h-0 overflow-auto px-2.5 py-1">
            <ChallengeFlow key={challenging.join(",")} compiled={compiled} occurrenceIds={challenging} occurrenceOf={(id) => occurrenceById.get(id)}
              onInspectEvidence={(id) => { const caseId = caseIdOf(id); if (caseId) inspectEvidence(caseId); }}
              onClose={() => { setChallenging(null); setTab("inspect"); }} />
          </div>
        )}
        {comparing && (
          <div role="tabpanel" hidden={tab !== "diffs"} data-testid="overlay-diffs" className="min-h-0 overflow-auto px-2.5 py-1 text-[12.5px]">
            {refinement && <PreviewSummary preview={refinement.preview} challenged={refinement.challenge.occurrence_ids} />}
            {refinement && refinement.preview.diffs?.map((diff) => {
              const caseId = caseIdOf(diff.occurrence_id);
              const challenged = refinement.challenge.occurrence_ids.includes(diff.occurrence_id);
              return <button key={diff.occurrence_id} type="button" data-testid="refinement-diff" data-changes={diff.changes.join(" ")} data-challenged={challenged} title={diff.because.join("\n")}
                className="grid w-full min-w-0 grid-cols-[minmax(0,8.5rem)_minmax(0,1.3fr)_minmax(0,1fr)] gap-x-2 overflow-hidden text-left text-slate-600 hover:bg-slate-50"
                onClick={() => caseId && selectMention(caseId)}>
                <span className="truncate"><b>{surfaceOf(caseId ?? "")}</b> {challenged ? <span className="text-slate-500">challenged</span> : <b className="text-[#8a4b0a]">not challenged</b>} <span className="text-slate-400">{petalOf.get(caseId ?? "")}</span></span>
                <span className="truncate">{diff.changes.map((c) => c.replaceAll("_", " ")).join(", ")}: {diff.before.eligibility.replace("_", " ")} → <b>{diff.after.eligibility.replace("_", " ")}</b></span>
                <span className="truncate text-slate-500">because {diff.because.join("; ") || "the refinement"}</span>
              </button>;
            })}
            {!refinement && <p className="m-0 font-semibold text-slate-700">Outcome differences: {diffs.length} {diffs.length === 1 ? "occurrence differs" : "occurrences differ"} between A and B{patterns.size > 0 ? ` · ${patterns.size} ${patterns.size === 1 ? "pattern" : "patterns"}` : ""}</p>}
            {!refinement && [...patterns.values()].map((row, index) => {
              const first = row.caseIds[0];
              const why = `A ${explainOutcome(outcomesA.get(first), textOf, decisionText)} · B ${explainOutcome(outcomesB.get(first), textOf, decisionText)}`;
              return <button key={index} type="button" data-testid="overlay-diff-group" data-count={row.caseIds.length} title={`${why}\nClick to highlight these mentions in Views 1–4`}
                className="grid w-full min-w-0 grid-cols-[minmax(0,8.5rem)_minmax(0,1.3fr)_minmax(0,1fr)] gap-x-2 overflow-hidden text-left text-slate-600 hover:bg-slate-50" onClick={() => showPattern(row)}>
                <span className="truncate"><b className="tabular-nums text-[#7c3d06]">{row.caseIds.length}</b> in {row.petal}</span>
                <span className="truncate">A {row.a} · B {row.b}</span>
                <span className="truncate text-slate-500">because {row.because}</span>
              </button>;
            })}
          </div>
        )}
        {questions.length > 0 && governance.draftAnchor && (
          <div role="tabpanel" hidden={tab !== "verify"} data-testid="overlay-verify" className="min-h-0 overflow-auto px-2.5 py-1">
            <VerificationQuestions questions={questions} anchor={governance.draftAnchor}
              surfaceOf={(id) => surfaceOf(caseIdOf(id) ?? id)} petalOf={(id) => petalOf.get(caseIdOf(id) ?? "") ?? ""}
              onSelect={(id) => { const caseId = caseIdOf(id); if (caseId) selectMention(caseId); }}
              onHighlight={(label, ids) => governance.setHighlight({ label, ids })} />
          </div>
        )}
        {examples.length > 0 && (
          <div role="tabpanel" hidden={tab !== "review"} className="min-h-0 overflow-auto px-2.5 py-1">
            <ReviewExamples {...inspection} examples={examples} />
          </div>
        )}
      </div>
    </div>
  );
}

// ── ConsequenceField.tsx ──────────────────────────────────────────────────────────────────────
const blockKey = (block: PlanBlock) => labelKey(block.would_assign);
const conflictKey = (item: PlanOutcome["conflicting"][number]) => labelKey(item.proposed);
const NO_TARGET: OverlayTarget = { key: "unresolved", letter: "?", text: "no label", color: "#ffffff", kind: "missing" };
/** A/B outcome difference: a dashed dark-amber ring (conflict uses the lighter amber). */
export const DIFFER = "#7c3d06";
/** Applicability of candidate A and B: blue and gold glows that multiply where both apply (the original gate glows). */
export const APPLIES = { A: "#2a78d6", B: "#cca21e" } as const;
const NEUTRAL_RING = "#b8b6c4";
/** Retained in summaries: a light tint of its hue, so what changes stands out. */
const RETAINED_TINT = "#c5dccb";
const summaryColor = (status: OutcomeStatus) => (status === "retained" ? RETAINED_TINT : OUTCOME[status].color);

/** Ring per status: the outcome grammar's colour plus a form, so status is never colour alone. */
const RING: Record<OutcomeStatus, { width: number; dash?: string }> = {
  changed: { width: 1.9 },
  retained: { width: 1 },
  blocked: { width: 1.3 },
  conflicting: { width: 1.8 },
  unresolved: { width: 1.1, dash: "1.8 1.4" },
};

/** What the shown candidate is. */
export type Hub = { letter: string; title: string; detail: string };
/** Where the candidates' own decisions apply (planner scope membership), or why that is not shown. */
export type Applicability = { a: Set<string>; b: Set<string>; aLabel: string; bLabel: string } | { unavailable: string };

type ConsequenceFieldProps = {
  items: OverlayItem[];
  /** The population's most typical context (the pole) and context similarities, label-blind. */
  seed: ContextSeed;
  outcomes: Map<string, OverlayOutcome>;
  /** No decision applies to the shown candidate: show context and current labels, not outcomes. */
  structure?: boolean;
  diffs: OutcomeDiff[];
  comparing?: boolean;
  applicability?: Applicability;
  targets: Map<string, OverlayTarget>;
  hub: Hub;
  surfaceOf: (caseId: string) => string;
  documentOf: (caseId: string) => string;
  panelOf?: (caseId: string) => { marked: number; size: number } | null;
  decisionText: (decisionId: string) => string;
  selectedCaseId: string | null;
  groupingLabel?: string;
  layoutMode?: "context" | "entity";
  contextGroupOf?: Map<string, string>;
  emphasis?: Set<string> | null;
  workingName?: string;
  /** `extend`: Shift was held, so the group is added to the current selection. */
  onInspectGroup?: (key: string, label: string, caseIds: string[], extend?: boolean) => void;
  onInspectSegment?: (key: string, label: string, status: OutcomeStatus, caseIds: string[]) => void;
  onInspectOverlap?: (label: string, caseIds: string[]) => void;
  onCaseSelect: (caseId: string, extend?: boolean) => void;
  /** A plain click on empty space (no petal, no glyph): clear the selection. */
  onBackground?: () => void;
  /** Receives a test of whether a box (field pixels, unzoomed) would cover a petal or a glyph. */
  onObstructionTest?: (covers: (x: number, y: number, width: number, height: number) => boolean) => void;
  onGroupSelect?: (key: string, label: string, ids: string[]) => void;
  onHoverCase?: (caseId: string | null) => void;
};

const PART_WORDS: Record<OverlapPart, string> = { aOnly: "A only", both: "both A and B", bOnly: "B only", neither: "neither" };

/** Proportional segments with a surface gap (petal label bars). */
function Segments({ parts, width, height = 4 }: { parts: Array<{ key: string; count: number; color: string; title: string; hollow?: boolean }>; width: number; height?: number }) {
  const total = Math.max(1, parts.reduce((sum, part) => sum + part.count, 0));
  let x = 0;
  return <>{parts.filter((part) => part.count > 0).map((part) => {
    const w = (part.count / total) * width;
    const at = x; x += w;
    return <rect key={part.key} x={at + 0.4} width={Math.max(1, w - 0.8)} height={height} rx=".8" fill={part.color} stroke={part.hollow ? MUTED : "none"} strokeWidth=".6"><title>{part.title}: {part.count}</title></rect>;
  })}</>;
}

/**
 * View 4's Consequences field: the original evidence field (its layout engine, petal regions,
 * reference rings, labels, links and glyphs) with governance semantics. The pole is the
 * population's most typical context; a mention's radius is its context similarity to it; petals
 * are context groups. Cores are current (working) entities, rings the reference planner's outcomes,
 * a chip the proposed target. A petal leans blue where the planner changes its mentions, green
 * where a decision keeps them, and stays gold (no lean) otherwise, as in the original. An optional
 * layer shows where candidate A's and B's own decisions apply, from the planner's scope membership.
 * Read-only: it selects, brushes, zooms and inspects; it never decides, saves or applies.
 */
export function ConsequenceField({ items, seed, outcomes, structure = false, diffs, comparing = false, applicability, targets, hub, surfaceOf, documentOf, panelOf, decisionText, selectedCaseId, groupingLabel = "Document", layoutMode = "context", contextGroupOf, emphasis = null, workingName, onInspectGroup, onInspectSegment, onInspectOverlap, onCaseSelect, onBackground, onObstructionTest, onGroupSelect, onHoverCase }: ConsequenceFieldProps) {
  const uid = useId().replace(/:/g, "");
  const { svgRef, width: measuredWidth, height: measuredHeight } = useSvgSize();
  const width = Math.max(320, measuredWidth);
  const plotHeight = Math.max(240, measuredHeight);
  const documentRef = useRef(documentOf);
  documentRef.current = documentOf;
  const layout = useMemo(() => consequenceLayout(items, seed, { width, height: plotHeight }, groupingLabel, (id) => documentRef.current(id), layoutMode === "entity"), [items, seed, width, plotHeight, groupingLabel, layoutMode]);
  const r = layout.radius;
  const pole = layout.radialPole;
  const diffOf = useMemo(() => new Map(diffs.map((diff) => [diff.caseId, diff])), [diffs]);
  const summary = useMemo(() => groupSummary(new Map(items.map((item) => [item.caseId, item.group])), outcomes, diffs), [items, outcomes, diffs]);
  const position = useMemo(() => new Map(layout.placed.map((item) => [item.node.case_id, item])), [layout]);
  const target = (key: string | null) => (key ? targets.get(key) : undefined) ?? NO_TARGET;
  const [view, setView] = useState<ZoomTransform>(zoomIdentity);
  const [hovered, setHovered] = useState<string | null>(null);
  const [hoverRow, setHoverRow] = useState<number | null>(null);
  const [hoveredPart, setHoveredPart] = useState<OverlapPart | null>(null);
  const [showApplies, setShowApplies] = useState(false);
  const [motionReady, setMotionReady] = useState(false);
  const [moving, setMoving] = useState(false);
  const previousLayout = useRef<typeof layout | null>(null);
  useEffect(() => setMotionReady(true), []);
  useEffect(() => {
    if (!previousLayout.current) { previousLayout.current = layout; return; }
    previousLayout.current = layout;
    setMoving(true);
    const timer = window.setTimeout(() => setMoving(false), 650);
    return () => window.clearTimeout(timer);
  }, [layout]);
  const brushRef = useRef<SVGGElement>(null);
  const zoomRef = useRef<ZoomBehavior<SVGSVGElement, unknown> | null>(null);
  const applies = applicability && "a" in applicability ? applicability : null;
  const overlapOn = Boolean(applies && showApplies);
  const allIds = useMemo(() => items.map((item) => item.caseId), [items]);
  const parts = useMemo(() => (applies ? overlapParts(allIds, applies.a, applies.b) : null), [applies, allIds]);

  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    // Wheel zooms; Shift-drag pans (a plain drag brushes); double-click resets.
    const behaviour = zoom<SVGSVGElement, unknown>().scaleExtent([1, 8])
      .filter((event) => event.type === "wheel" || (event.type === "mousedown" && event.shiftKey))
      .on("zoom", (event) => setView(event.transform));
    zoomRef.current = behaviour;
    const chosen = select(svg).call(behaviour);
    chosen.on("dblclick.zoom", null).on("dblclick.reset", () => chosen.call(behaviour.transform, zoomIdentity));
    return () => { chosen.on(".zoom", null).on("dblclick.reset", null); };
  }, [svgRef]);
  const zoomBy = (factor: number | null) => {
    const svg = svgRef.current, behaviour = zoomRef.current;
    if (!svg || !behaviour) return;
    if (factor === null) select(svg).call(behaviour.transform, zoomIdentity);
    else select(svg).call(behaviour.scaleBy, factor);
  };

  const inspectRow = (index: number, extend = false) => {
    const row = layout.rows[index];
    if (row) onInspectGroup?.(row.key, row.title, row.caseIds, extend);
  };
  const backgroundRef = useRef(onBackground);
  backgroundRef.current = onBackground;
  // Overlays (the entity legend) ask whether they would cover a petal or a glyph at the unzoomed layout.
  useEffect(() => {
    onObstructionTest?.((x, y, w, h) => {
      for (let px = x; px <= x + w; px += 6) for (let py = y; py <= y + h; py += 6)
        if (layout.regions.some((region) => region?.contains(px, py))) return true;
      return layout.placed.some((item) => item.x + r >= x && item.x - r <= x + w && item.y + r >= y && item.y - r <= y + h);
    });
  }, [layout, r, onObstructionTest]);
  /**
   * Dense petals overlap glyph hit areas, so the topmost glyph is not always the one pointed at. A
   * pointer click selects the glyph whose centre is nearest the pointer, within that glyph's own hit
   * radius. Keyboard and synthetic clicks (no pointer position) keep their own glyph. No geometry changes.
   */
  const pointedAt = (event: ReactMouseEvent<SVGGElement>, own: string) => {
    // During the CSS transition, the displayed position is between the two pure layouts.
    // The clicked glyph's stable id is the only exact hit target until motion ends.
    if (moving) return own;
    const layer = event.currentTarget.parentNode as SVGGElement | null;
    const ctm = event.detail > 0 && layer && typeof layer.getScreenCTM === "function" ? layer.getScreenCTM() : null;
    if (!ctm) return own;
    const at = new DOMPoint(event.clientX, event.clientY).matrixTransform(ctm.inverse());
    let best = own, distance = Infinity;
    for (const item of layout.placed) {
      const d = Math.hypot(item.x - at.x, item.y - at.y);
      if (d <= (item.hit ?? 12) && d < distance) { best = item.node.case_id; distance = d; }
    }
    return best;
  };
  // The brush sits above the petals: a plain click (no rectangle) inspects the petal under the pointer.
  const regionsRef = useRef(layout.regions);
  regionsRef.current = layout.regions;
  const inspectRef = useRef(inspectRow);
  inspectRef.current = inspectRow;
  useEffect(() => {
    const node = brushRef.current;
    if (!node) return;
    const behaviour = brush().extent([[0, 0], [width, plotHeight]]).filter((event) => !event.shiftKey && !event.button).on("end", (event) => {
      const area = event.selection as [[number, number], [number, number]] | null;
      if (!event.sourceEvent) return;
      if (!area) {
        const [x, y] = pointer(event.sourceEvent, node);
        const region = regionsRef.current.find((item) => item?.contains(x, y));
        if (region) inspectRef.current(region.index);
        else backgroundRef.current?.();
        return;
      }
      if (!onGroupSelect) return;
      const [[x0, y0], [x1, y1]] = area;
      const ids = layout.placed.filter((item) => item.x >= x0 && item.x <= x1 && item.y >= y0 && item.y <= y1).map((item) => item.node.case_id);
      select(node).call(behaviour.move, null);
      if (ids.length) onGroupSelect(`overlay-brush-${Math.round(x0)}-${Math.round(y0)}`, `Brushed · ${ids.length}`, ids);
    });
    select(node).call(behaviour);
    return () => { select(node).on(".brush", null); };
  }, [layout, width, plotHeight, onGroupSelect]);

  const differing = comparing && diffs.length > 0;
  const partSet = hoveredPart && parts ? new Set(parts[hoveredPart]) : null;
  /** How strongly a mention is drawn: a hovered overlap part, a highlight from another view, or the A/B differences. */
  const weight = (id: string) => {
    if (id === selectedCaseId) return 1;
    if (partSet) return partSet.has(id) ? 1 : 0.2;
    if (emphasis) return emphasis.has(id) ? 1 : 0.2;
    if (differing) return diffOf.has(id) ? 1 : 0.4;
    return 1;
  };

  /**
   * A petal's lean, the original diverging scale: toward blue by the share of mentions the planner
   * changes, toward green by the share a decision keeps (blocked, or retained by a deciding
   * decision), gold (no lean) when nothing applies. With no decision every petal is gold.
   */
  const leanOf = (ids: string[]) => {
    if (structure) return 0;
    let changed = 0, kept = 0;
    for (const id of ids) {
      const outcome = outcomes.get(id);
      if (outcome?.status === "changed") changed += 1;
      else if (outcome?.status === "blocked" || (outcome?.status === "retained" && outcome.decidedBy.length)) kept += 1;
    }
    return (changed - kept) / Math.max(1, ids.length);
  };
  const leans = layout.rows.map((row) => leanOf(row.caseIds));

  const ringFor = (outcome: OverlayOutcome | undefined, radius: number) => {
    if (!outcome || structure) return <circle r={radius} fill="none" stroke={NEUTRAL_RING} strokeWidth="1" />;
    const style = RING[outcome.status];
    if (outcome.status === "conflicting" && outcome.towards.length > 1) {
      // A split ring: one arc per competing target.
      const share = (2 * Math.PI) / outcome.towards.length;
      return <g data-ring="split">{outcome.towards.map((key, index) => (
        <path key={key} d={arc()({ innerRadius: radius - 0.9, outerRadius: radius + 0.9, startAngle: index * share, endAngle: (index + 1) * share - 0.25 }) ?? ""} fill={target(key).kind === "entity" ? target(key).color : MUTED} />
      ))}<circle r={radius + 2.1} fill="none" stroke={OUTCOME.conflicting.color} strokeWidth=".9" /></g>;
    }
    return <>
      <circle r={radius} fill="none" stroke={OUTCOME[outcome.status].color} strokeWidth={style.width} strokeDasharray={style.dash} />
      {/* Blocked by a planner constraint, exclusion, counterexample or more specific decision: a bar across the glyph. */}
      {outcome.status === "blocked" && <line x1={-radius * 0.72} y1={radius * 0.72} x2={radius * 0.72} y2={-radius * 0.72} stroke={OUTCOME.blocked.color} strokeWidth="1.2" />}
    </>;
  };
  const entityParts = (ids: string[]) => entityDistribution(ids, outcomes).map(([key, count]) => ({ key, count, color: target(key).kind === "entity" ? target(key).color : "#ffffff", hollow: target(key).kind !== "entity", title: target(key).text }));
  const outcomeParts = (ids: string[]) => { const { status } = petalDistribution(ids, outcomes); return OUTCOME_ORDER.map((key) => ({ key, count: status[key], color: summaryColor(key), title: OUTCOME[key].label })); };

  // Context paths (the original witness links, from context similarity): faint at rest; the
  // hovered or selected mention's path to the typical context is traced.
  const maxUses = Math.max(1, ...seed.uses.values());
  const pathOf = (id: string | null) => {
    const out: string[] = [];
    for (let at = id; at && out.length < 64; at = seed.parent.get(at) ?? null) out.push(at);
    return out;
  };
  const traced = pathOf(hovered ?? selectedCaseId);
  const cardOutcome = hovered ? outcomes.get(hovered) : undefined;
  const cardDiff = hovered ? diffOf.get(hovered) : undefined;
  const cardItem = hovered ? position.get(hovered) : undefined;
  const screen = (x: number, y: number) => ({ x: x * view.k + view.x, y: y * view.k + view.y });
  const affected = [...outcomes.values()].filter((outcome) => outcome.status !== "retained").length;

  return (
    <div data-testid="consequence-field" data-layout-mode={layoutMode} data-moving={moving || undefined} data-structure={structure || undefined} data-overlap={overlapOn || undefined} className="relative grid min-h-0 min-w-0 grid-cols-[minmax(0,1fr)] grid-rows-[minmax(0,1fr)]">
      <svg ref={svgRef} role="img" aria-label={`Consequence field: ${layoutMode === "context" ? "context petals" : "effective proposed entity petals"} around the most typical context; each core is the current annotation and each ring is the planner outcome`} className="h-full min-h-[220px] w-full">
        <defs>
          {pole && <radialGradient id={`${uid}-surface`} gradientUnits="userSpaceOnUse" cx={pole.x} cy={pole.y} r={Math.max(width, plotHeight) * 0.62}>
            <stop offset="0" stopColor="#f4f5fc" /><stop offset="1" stopColor="#ffffff" />
          </radialGradient>}
          {(["A", "B"] as const).map((name) => (
            <radialGradient key={name} id={`${uid}-applies-${name}`}>
              <stop offset="0" stopColor={APPLIES[name]} stopOpacity=".34" />
              <stop offset=".6" stopColor={APPLIES[name]} stopOpacity=".16" />
              <stop offset="1" stopColor={APPLIES[name]} stopOpacity="0" />
            </radialGradient>
          ))}
        </defs>
        {pole && <rect x="0" y={CAPTION_HEIGHT - 4} width={width} height={plotHeight - CAPTION_HEIGHT + 4} fill={`url(#${uid}-surface)`} />}
        <g data-testid="overlay-zoom" transform={view.toString()}>
          <g data-testid="overlay-guides" pointerEvents="none">
            {pole && layout.levels.map((level) => {
              const ringRadius = layout.toRadius(pathDistance(level));
              return <g key={level}>
                <circle cx={pole.x} cy={pole.y} r={ringRadius} fill="none" stroke={GRID} strokeWidth="1" vectorEffect="non-scaling-stroke" />
                <text x={pole.x} y={pole.y - ringRadius + 8} textAnchor="middle" fontSize="7" fill={MUTED}>{level}</text>
              </g>;
            })}
          </g>
          <g data-testid="overlay-petals">
            {layout.regions.map((region) => {
              if (!region) return null;
              const row = layout.rows[region.index];
              const counts = summary.get(row.key);
              const lit = !emphasis || row.caseIds.some((id) => emphasis.has(id));
              const differs = counts?.differs ?? 0;
              // Every mention of the petal differs: a solid outline; only some (mixed): dashed.
              const mixed = differs > 0 && differs < row.caseIds.length;
              const { status } = petalDistribution(row.caseIds, outcomes);
              const affectedHere = structure ? 0 : status.changed + status.conflicting + status.blocked + status.unresolved;
              const lean = leans[region.index];
              const contextCount = new Set(row.caseIds.map((id) => contextGroupOf?.get(id) ?? id)).size;
              return <g key={`${layoutMode}:${row.key}:${row.caseIds.join("|")}`} data-testid={`overlay-petal-${row.key}`} data-lean={lean.toFixed(2)} data-differs={differs} data-mixed={differing && mixed ? true : undefined} data-affected={affectedHere} data-count={row.caseIds.length} data-contexts={contextCount}
                role="button" tabIndex={0} aria-label={`Inspect ${row.title}: ${row.caseIds.length} mentions${structure ? "" : `, ${affectedHere} affected`}${differs ? `, ${differs} differ between A and B` : ""}`}
                opacity={lit ? 1 : 0.45} className="cursor-pointer outline-none"
                onClick={() => inspectRow(region.index)} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); inspectRow(region.index); } }}>
                <path className="field-fade-in" d={region.d} transform={region.transform} fill={leanFill(lean)} fillOpacity={overlapOn ? 0.45 : 1}
                  stroke={differing && differs ? DIFFER : leanInk(lean)} strokeWidth={differing && differs ? 1.4 : hoverRow === region.index ? 1.6 : 1}
                  strokeDasharray={differing && mixed ? "5 3" : undefined} vectorEffect="non-scaling-stroke" />
              </g>;
            })}
          </g>
          <g ref={brushRef} data-testid="overlay-brush" pointerEvents={moving ? "none" : undefined} onClick={(event) => {
            // Shift-click (the brush ignores it) adds the petal under the pointer to the selection.
            if (!event.shiftKey || !brushRef.current) return;
            const [x, y] = pointer(event.nativeEvent, brushRef.current);
            const region = layout.regions.find((item) => item?.contains(x, y));
            if (region) inspectRow(region.index, true);
          }} onMouseMove={(event) => {
            if (!brushRef.current) return;
            const [x, y] = pointer(event.nativeEvent, brushRef.current);
            const region = layout.regions.find((item) => item?.contains(x, y));
            setHoverRow(region ? region.index : null);
          }} onMouseLeave={() => setHoverRow(null)} />
          <g data-testid="overlay-links" pointerEvents="none">
            {layout.placed.map((item) => {
              const id = item.node.case_id, up = seed.parent.get(id);
              const parent = up ? position.get(up) : undefined;
              if (!up || !parent) return null;
              const dim = (emphasis && !(emphasis.has(id) || emphasis.has(up))) || (differing && !diffOf.has(id));
              return <line key={id} data-testid="overlay-link" x1={item.x} y1={item.y} x2={parent.x} y2={parent.y} stroke={evidencePath}
                strokeWidth={0.5 + 1.4 * Math.sqrt((seed.uses.get(id) ?? 1) / maxUses)} strokeOpacity={dim ? 0.04 : 0.18} strokeLinecap="round" vectorEffect="non-scaling-stroke" />;
            })}
            {traced.length > 1 && <path data-testid="overlay-trace" d={line()(traced.flatMap((id) => { const at = position.get(id); return at ? [[at.x, at.y] as [number, number]] : []; })) ?? ""}
              fill="none" stroke={evidencePath} strokeWidth="1.8" strokeOpacity=".7" strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" />}
          </g>
          {/* Applicability (optional): where A's and B's own decisions apply, as the original's soft gate glows, multiplied where both apply. */}
          {overlapOn && applies && <g data-testid="overlay-applies" pointerEvents="none">
            {(["A", "B"] as const).map((name) => {
              const members = layout.placed.filter((item) => (name === "A" ? applies.a : applies.b).has(item.node.case_id));
              return <g key={name} data-testid={`overlay-applies-region-${name}`} data-count={members.length}>
                {members.map((item) => <circle key={item.node.case_id} data-testid={`overlay-applies-${name}`} data-case-id={item.node.case_id} cx={item.x} cy={item.y} r={r * 3.4}
                  fill={`url(#${uid}-applies-${name})`} style={{ mixBlendMode: "multiply" }} opacity={partSet && !partSet.has(item.node.case_id) ? 0.25 : 1} />)}
              </g>;
            })}
          </g>}
          <g data-testid="overlay-region-labels">
            {layout.labels.map((item) => {
              const row = layout.rows[item.index];
              const lean = leans[item.index];
              const textX = item.badge + BADGE_GAP;
              const rowY = item.lines.length * NAME_LINE + 1.5;
              const { status } = petalDistribution(row.caseIds, outcomes);
              const affectedHere = status.changed + status.conflicting + status.blocked + status.unresolved;
              const differs = summary.get(row.key)?.differs ?? 0;
              const lit = !emphasis || row.caseIds.some((id) => emphasis.has(id));
              const labelCount = entityDistribution(row.caseIds, outcomes).length;
              const contextCount = new Set(row.caseIds.map((id) => contextGroupOf?.get(id) ?? id)).size;
              const meta = layoutMode === "entity" ? `${row.caseIds.length} · ${contextCount} ${contextCount === 1 ? "context" : "contexts converge"}` : structure ? `${row.caseIds.length} · ${labelCount} ${labelCount === 1 ? "label" : "labels"}` : `${row.caseIds.length}${affectedHere ? ` · ${affectedHere} affected` : ""}`;
              return <g key={row.key} data-testid={`overlay-label-${row.key}`} transform={`translate(${item.x0} ${item.top})${view.k !== 1 ? ` scale(${1 / view.k})` : ""}`}
                role="button" tabIndex={0} aria-label={`Select ${row.title}: ${row.caseIds.length} mentions, ${meta}`} className="cursor-pointer outline-none" opacity={lit ? 1 : 0.4}
                onClick={() => inspectRow(item.index)} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); inspectRow(item.index); } }}>
                <title>{row.title} · {row.caseIds.length} mentions · {meta} · click to focus it in Views 1–3</title>
                <rect x="-2" y="-1.5" width={item.width + 4} height={item.height + 2} fill="transparent" />
                <rect x="0" y="0.5" width={item.badge} height="11" rx="3" fill={leanFill(lean)} stroke={leanInk(lean)} strokeWidth="1" />
                <text x={item.badge / 2} y="8.8" textAnchor="middle" fontSize="7.5" fontWeight="800" fill={leanText(lean)}>{row.letter}</text>
                <text x={textX} y="8.5" fontSize="9" fontWeight="800" fill={leanText(lean)} stroke="#ffffff" strokeWidth="3" strokeLinejoin="round" paintOrder="stroke">
                  {item.lines.map((text, index) => <tspan key={index} x={textX} dy={index ? NAME_LINE : 0}>{text}</tspan>)}
                </text>
                {/* The original mini row: here the petal's current entity mix, and under it (with a decision) its outcome mix. */}
                <g data-testid={`overlay-entities-${row.key}`} transform={`translate(${textX} ${rowY})`}>
                  <rect x="-1.5" y="-1.5" width={item.rowWidth + 3} height={structure ? 7 : 10} rx="1.5" fill="#ffffff" fillOpacity=".9" />
                  <Segments parts={entityParts(row.caseIds)} width={item.rowWidth} />
                </g>
                <g data-testid={`overlay-band-status-${row.key}`} data-distribution={JSON.stringify(status)} transform={`translate(${textX} ${rowY + 5})`}>
                  {!structure && <Segments parts={outcomeParts(row.caseIds)} width={item.rowWidth} height={2.5} />}
                </g>
                <text x={textX + item.rowWidth + 5} y={rowY + 4.5} fontSize="7" fill={MUTED} stroke="#ffffff" strokeWidth="2.5" strokeLinejoin="round" paintOrder="stroke">
                  {meta}{differing && differs > 0 && <tspan data-testid={`overlay-label-differs-${row.key}`} dx="4" fontWeight="700" fill={DIFFER}>{differs} ≠ A/B</tspan>}
                </text>
              </g>;
            })}
          </g>
          <g data-testid="overlay-points">
            {layout.placed.map((item) => {
              const id = item.node.case_id;
              const outcome = outcomes.get(id);
              const current = target(outcome?.currentKey ?? null);
              const diff = diffOf.get(id);
              const selected = id === selectedCaseId;
              const towards = !structure && outcome?.status === "changed" ? outcome.towards[0] : undefined;
              const isSeed = id === seed.seed;
              return (
                <g key={id} role="button" tabIndex={0} data-testid={`overlay-case-${id}`} data-case-id={id}
                  data-status={outcome?.status ?? "none"} data-current={outcome?.currentKey} data-towards={outcome?.towards.join("|") || undefined}
                  data-differs={diff ? diff.change : undefined} data-seed={isSeed || undefined}
                  data-applies={applies ? [applies.a.has(id) ? "A" : "", applies.b.has(id) ? "B" : ""].join("") || "none" : undefined}
                  data-emphasised={emphasis ? emphasis.has(id) : undefined} opacity={weight(id)}
                  aria-label={`${surfaceOf(id)}: ${outcome ? (structure ? target(outcome.currentKey).text : OUTCOME[outcome.status].label) : "no outcome"}`}
                  aria-pressed={selected} transform={`translate(${item.x} ${item.y})`} style={{ transform: `translate(${item.x}px, ${item.y}px)` }} className={`cursor-pointer outline-none ${motionReady ? "overlay-position-transition" : ""}`}
                  onMouseEnter={() => { setHovered(id); onHoverCase?.(id); }} onMouseLeave={() => { setHovered(null); onHoverCase?.(null); }}
                  onClick={(event) => onCaseSelect(pointedAt(event, id), event.shiftKey)} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); onCaseSelect(id, event.shiftKey); } }}>
                  <circle r={isSeed ? Math.max(item.hit ?? 12, r + 2) : item.hit ?? 12} fill="transparent" />
                  {selected && <circle r={r + 4.4} fill={selection} fillOpacity=".12" stroke={selection} strokeWidth="1.5" />}
                  {hovered === id && !selected && <circle r={r + 3.6} fill={hoverFocus} fillOpacity=".1" stroke={hoverFocus} strokeWidth="1.4" />}
                  {diff && <circle data-testid={`overlay-differs-${id}`} r={r + 3.4} fill="none" stroke={DIFFER} strokeWidth="1.1" strokeDasharray="2.4 1.4" />}
                  <circle r={r + 1.8} fill={SURFACE} />
                  {ringFor(outcome, r + 0.9)}
                  <circle data-core="current" r={Math.max(1.6, r * 0.55)} fill={current.color} stroke={current.kind === "entity" ? "none" : MUTED} strokeWidth=".8" strokeDasharray={current.kind === "missing" ? "1.5 1" : undefined} />
                  {towards && <circle data-testid={`overlay-towards-${id}`} cx={r * 0.85} cy={-r * 0.85} r={Math.max(1.8, r * 0.42)}
                    fill={target(towards).kind === "entity" ? target(towards).color : "#ffffff"} stroke={target(towards).kind === "entity" ? "#ffffff" : INK_2} strokeWidth=".9" />}
                </g>
              );
            })}
          </g>
          {/* Segment hit targets sit above glyphs, so every exact planner slice remains clickable. */}
          {layoutMode === "context" && !structure && pole && <g data-testid="overlay-outcome-arcs">
            {layout.regions.map((region) => {
              if (!region) return null;
              const row = layout.rows[region.index];
              const sector = layout.sectors.get(row.key);
              const members = layout.placed.filter((item) => item.row === region.index && !item.teacher);
              if (!sector || !members.length) return null;
              const outer = Math.max(...members.map((item) => Math.hypot(item.x - pole.x, item.y - pole.y))) + r + 6;
              let at = sector.start;
              return OUTCOME_ORDER.map((key) => {
                const ids = row.caseIds.filter((id) => outcomes.get(id)?.status === key);
                if (!ids.length) return null;
                const start = at;
                at += ((sector.end - sector.start) * ids.length) / row.caseIds.length;
                const path = arc()({ innerRadius: Math.max(0, outer - 4), outerRadius: outer, startAngle: start + 0.006, endAngle: at - 0.006 }) ?? "";
                return <path key={`${row.key}:${key}:${ids.join("|")}`} data-testid={`overlay-arc-${row.key}-${key}`} data-count={ids.length} data-case-ids={ids.join("|")} d={path}
                  transform={`translate(${pole.x} ${pole.y})`} fill={summaryColor(key)} className="outcome-arc-reveal cursor-pointer"
                  role="button" tabIndex={0} aria-label={`Inspect ${ids.length} ${OUTCOME[key].label.toLowerCase()} mentions in ${row.title}`}
                  onClick={() => onInspectSegment?.(row.key, row.title, key, ids)}
                  onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); onInspectSegment?.(row.key, row.title, key, ids); } }}>
                  <title>{OUTCOME[key].label}: {ids.length} of {row.caseIds.length} mentions · select to inspect the exact occurrences</title>
                </path>;
              });
            })}
          </g>}
          {/* The seed marker of the original field, in its own layer so it never widens the glyph's target. */}
          {layoutMode === "context" && seed.seed && position.get(seed.seed) && (() => {
            const at = position.get(seed.seed!)!;
            return <g data-testid="overlay-seed-marker" pointerEvents="none" transform={`translate(${at.x} ${at.y})`}>
              <circle r={r + 3.1} fill="none" stroke={INK} strokeWidth=".9" strokeDasharray="2.2 1.6" />
              <text x={r + 4.5} y={-r - 2.5} fontSize="7.5" fontWeight="700" fill={INK} stroke="#ffffff" strokeWidth="2.5" strokeLinejoin="round" paintOrder="stroke">typical context</text>
            </g>;
          })()}
        </g>
        {/* The candidate shown is named in the header; here it is only described for assistive technology. */}
        <g data-testid="overlay-hub" role="img" aria-label={`${hub.letter}: ${hub.title}. ${structure ? `${items.length} mentions, no decision` : `${affected} mentions affected`}`} transform="translate(8 4)">
          <title>{hub.title}</title>
        </g>
        <text data-testid="overlay-caption" x="8" y="12" fontSize="7.5" fill={MUTED}>{layoutMode === "entity" ? "Petals: effective proposed entities; unresolved and conflicts separate · " : ""}Radius: context similarity to the typical context ({seed.source === "map" ? "MiniLM map" : "shared words"})</text>
      </svg>
      <div className="absolute right-1.5 top-1.5 flex flex-col overflow-hidden rounded border border-slate-200 bg-white/90 text-slate-600 shadow-sm" role="group" aria-label="Zoom and layers">
        <button type="button" aria-label="Zoom in" className="grid h-6 w-6 place-items-center hover:bg-slate-100" onClick={() => zoomBy(1.4)}><Plus size={13} /></button>
        <button type="button" aria-label="Zoom out" className="grid h-6 w-6 place-items-center hover:bg-slate-100" onClick={() => zoomBy(1 / 1.4)}><Minus size={13} /></button>
        <button type="button" aria-label="Reset zoom" title="Reset (or double-click). Wheel zooms; Shift-drag pans; drag to brush." className="grid h-6 w-6 place-items-center hover:bg-slate-100" onClick={() => zoomBy(null)}><RotateCcw size={12} /></button>
        {applicability && <button type="button" data-testid="overlay-applies-toggle" aria-pressed={overlapOn} disabled={!applies}
          aria-label={applies ? (overlapOn ? "Hide where A and B apply" : "Show where A and B apply") : "Where A and B apply: not available"}
          title={applies ? "Where the candidates' own decisions apply (planner scope membership). Applying is not changing, and overlap is not conflict." : "unavailable" in applicability ? applicability.unavailable : ""}
          className={overlapOn ? "grid h-6 w-6 place-items-center bg-slate-800 text-white" : "grid h-6 w-6 place-items-center hover:bg-slate-100 disabled:opacity-35"} onClick={() => setShowApplies(!showApplies)}><Blend size={12} /></button>}
      </div>
      {overlapOn && applies && parts && (
        <div data-testid="overlay-overlap" className="absolute left-1.5 top-[18px] w-[172px] rounded border border-slate-200 bg-white/90 px-2 py-1 text-[9.5px] leading-tight text-slate-600 shadow-sm">
          <p className="m-0 font-semibold text-slate-800" title="From the planner's scope membership of each candidate's own decisions. Applying is not changing, and an overlap is not a conflict.">Where decisions apply</p>
          <svg width="156" height="48" role="group" aria-label="Applicability of A and B">
            <circle cx="38" cy="25" r="20" fill={APPLIES.A} fillOpacity=".2" stroke={APPLIES.A} strokeOpacity=".6" style={{ mixBlendMode: "multiply" }} />
            <circle cx="66" cy="25" r="20" fill={APPLIES.B} fillOpacity=".25" stroke={APPLIES.B} strokeOpacity=".7" style={{ mixBlendMode: "multiply" }} />
            <text x="20" y="9" fontSize="7.5" fontWeight="800" fill={APPLIES.A}>A</text>
            <text x="80" y="9" fontSize="7.5" fontWeight="800" fill="#8a6408">B</text>
            {OVERLAP_PARTS.map((part) => {
              const at = { aOnly: [28, 29], both: [52, 29], bOnly: [76, 29], neither: [126, 27] }[part];
              const count = parts[part].length;
              const choose = () => { if (count) onInspectOverlap?.(`applies to ${PART_WORDS[part]}`, parts[part]); };
              return <g key={part} data-testid={`overlay-overlap-${part}`} data-count={count} role="button" tabIndex={count ? 0 : -1} className={count ? "cursor-pointer" : undefined}
                aria-label={`Applies to ${PART_WORDS[part]}: ${count} mentions`} onMouseEnter={() => count && setHoveredPart(part)} onMouseLeave={() => setHoveredPart(null)}
                onClick={choose} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); choose(); } }}>
                <circle cx={at[0]} cy={at[1] - 3} r="9" fill="transparent" />
                <text x={at[0]} y={at[1]} textAnchor="middle" fontSize="9.5" fontWeight="700" fill={hoveredPart === part ? INK : INK_2}>{count}</text>
                {part === "neither" && <text x={at[0]} y={at[1] + 10} textAnchor="middle" fontSize="7" fill={MUTED}>neither</text>}
                <title>Applies to {PART_WORDS[part]}: {count} mentions. Click to highlight them in Views 1–4.</title>
              </g>;
            })}
          </svg>
          <p data-testid="overlay-overlap-conflicts" className="m-0 truncate text-slate-500" title={`A: ${applies.aLabel}\nB: ${applies.bLabel}`}>
            {parts.both.length ? `of both: ${parts.both.filter((id) => outcomes.get(id)?.status === "conflicting").length} in conflict (planner)` : "no overlap"}
          </p>
        </div>
      )}
      {applicability && "unavailable" in applicability && (
        <p data-testid="overlay-applies-unavailable" className="absolute left-1.5 top-[18px] m-0 max-w-[260px] rounded bg-white/90 px-1.5 py-0.5 text-[9.5px] text-slate-500">{applicability.unavailable}</p>
      )}
      {cardOutcome && cardItem && (
        <div data-testid="overlay-card" role="status" className="pointer-events-none absolute z-30 w-[260px] rounded-md border border-slate-200 bg-white/95 p-2 text-[10.5px] leading-snug text-slate-700 shadow-md"
          style={{ left: Math.min(width - 270, Math.max(4, screen(cardItem.x, cardItem.y).x + 14)), top: Math.min(plotHeight - 130, Math.max(4, screen(cardItem.x, cardItem.y).y - 12)) }}>
          <p className="m-0 font-semibold text-slate-900">{surfaceOf(cardOutcome.caseId)} <span className="font-normal text-slate-400">{cardOutcome.occurrenceId}</span></p>
          <p className="m-0">Current{workingName ? ` (${workingName})` : ""}: <b>{target(cardOutcome.currentKey).text}</b></p>
          {!structure && <p className="m-0"><span className="font-semibold" style={{ color: OUTCOME[cardOutcome.status].color }}>{OUTCOME[cardOutcome.status].label}</span>{cardOutcome.status === "changed" ? ` → ${target(cardOutcome.proposedKey).text}` : ""}</p>}
          {!structure && <p data-testid="overlay-card-reason" className="m-0 text-slate-500">{cardOutcome.reason}</p>}
          {cardOutcome.decidedBy.length > 0 && <p className="m-0">Decided by: {cardOutcome.decidedBy.map(decisionText).join("; ")}</p>}
          {cardOutcome.blocked.map((block) => <p key={block.decision_id} data-testid="overlay-card-blocked" className="m-0">Blocked: {decisionText(block.decision_id)} would assign {target(blockKey(block)).text}; stopped by {block.by.replaceAll("_", " ")}</p>)}
          {cardOutcome.conflicting.map((item) => <p key={item.decision_id} data-testid="overlay-card-conflict" className="m-0">Conflict: {decisionText(item.decision_id)} wants {target(conflictKey(item)).text}</p>)}
          {applies && <p data-testid="overlay-card-applies" className="m-0 text-slate-500">Applies here: {[applies.a.has(cardOutcome.caseId) ? "A" : "", applies.b.has(cardOutcome.caseId) ? "B" : ""].filter(Boolean).join(" and ") || "neither A nor B"}</p>}
          {cardOutcome.disputedBy.length > 0 && <p data-testid="overlay-card-disputed" className="m-0 text-slate-500">Other sources label it differently: {cardOutcome.disputedBy.join(", ")} (evidence, not a confirmed error)</p>}
          {(() => { const panel = panelOf?.(cardOutcome.caseId); return panel && panel.marked < panel.size
            ? <p data-testid="overlay-card-panel" className="m-0 text-slate-500">Annotators: {panel.marked}/{panel.size} marked this span as a mention ({panel.size - panel.marked} did not; that is not NIL)</p> : null; })()}
          {cardDiff && <p data-testid="overlay-card-diff" className="m-0 mt-1 border-t border-slate-200 pt-1 font-semibold text-[#7c3d06]">A/B outcomes differ ({cardDiff.change}): {cardDiff.why}</p>}
          <p className="m-0 mt-0.5 text-[9.5px] text-slate-400">Context similarity to the typical context: {(seed.similarity.get(cardOutcome.caseId) ?? 0).toFixed(2)} · group: {groupingLabel.toLowerCase()} · click to read it in View 2</p>
        </div>
      )}
    </div>
  );
}

// ── ConsequenceInspector.tsx ──────────────────────────────────────────────────────────────────
/** What the inspector shows: a petal (context group) or the selected mention. */
export type Focus = { kind: "petal"; key: string; title: string; caseIds: string[]; segmentStatus?: OutcomeStatus } | { kind: "mention"; caseId: string };

type Shared = {
  caseData: PlanCase;
  occurrenceOf: (caseId: string) => PlanOccurrence | undefined;
  caseIdOf: (occurrenceId: string) => string | null;
  surfaceOf: (caseId: string) => string;
  petalOf: (caseId: string) => string;
  targets: Map<string, OverlayTarget>;
  names: (source: string) => string;
  /** Outcomes of the candidate shown, and of A and B when comparing. */
  shown: Map<string, OverlayOutcome>;
  outcomesA: Map<string, OverlayOutcome>;
  outcomesB: Map<string, OverlayOutcome>;
  comparing: boolean;
  structure: boolean;
  shownPlan: RepairPlan | undefined;
  decisionText: (decisionId: string) => string;
  working: string;
  /** Highlight mentions across Views 1–4 (and dim the rest of the field). */
  onHighlight: (label: string, caseIds: string[]) => void;
  /** Feedback actions: View 2 for evidence, View 3 to refine the decision. Navigation only. */
  onInspectEvidence: (caseId: string) => void;
  onRefine: (caseId: string) => void;
  onSelectMention: (caseId: string) => void;
};

const plain = (text: string) => text.replace(/ \(Q\d+\)$/, "");
const buttonShape = "rounded border px-1.5 py-px text-[12.5px] font-semibold";
const button = `${buttonShape} border-slate-300 bg-white text-slate-700 hover:bg-slate-50`;
const pressedButton = `${buttonShape} border-slate-700 bg-slate-800 text-white hover:bg-slate-700`;
const chip = "inline-flex items-center gap-1 rounded px-1 py-px text-[12.5px] hover:bg-slate-100";

function Swatch({ target }: { target: OverlayTarget | undefined }) {
  const entity = target?.kind === "entity";
  return <span aria-hidden="true" className="inline-block h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: entity ? target!.color : "#ffffff", border: entity ? "none" : "1px solid #898781" }} />;
}

/**
 * Applicability review: which of the shown candidate's decisions cover these mentions (the planner's
 * exact scope membership), the reviewer-listed exceptions and counterexamples that stop them, and
 * planner blocks. Any decision's whole reach can be highlighted.
 */
function ConsequenceInspectorApplicability(props: Shared & { ids: string[] }) {
  // Opened below the actions: bring it into view inside the inspector.
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => { box.current?.scrollIntoView?.({ block: "nearest" }); box.current?.focus({ preventScroll: true }); }, []);
  return <div ref={box} tabIndex={-1} aria-label="Applicability details"><ApplicabilityRows {...props} /></div>;
}

function ApplicabilityRows({ ids, ...shared }: Shared & { ids: string[] }) {
  const { shownPlan, caseIdOf, decisionText, shown, onHighlight } = shared;
  const members = shownPlan?.scope_members;
  const decisions = Object.keys(shownPlan?.decisions ?? {});
  if (!decisions.length) return <p data-testid="inspector-applicability" className="m-0 text-slate-500">No decision applies in the shown plan.</p>;
  if (!members) return <p data-testid="inspector-applicability" className="m-0 text-slate-500">This planner response does not report scope membership, so applicability is not shown.</p>;
  const here = new Set(ids);
  const blockedHere = ids.filter((id) => shown.get(id)?.blocked.some((block) => block.by === "constraint")).length;
  return <div data-testid="inspector-applicability" className="grid gap-0.5">
    {decisions.map((id) => {
      const scope = members[id] ?? { in: [], excluded: [], stopped: [] };
      const toCases = (list: string[]) => list.flatMap((occurrenceId) => caseIdOf(occurrenceId) ?? []);
      const inScope = toCases(scope.in), excluded = toCases(scope.excluded), stopped = toCases(scope.stopped);
      const covered = inScope.filter((caseId) => here.has(caseId)).length;
      const exceptions = excluded.filter((caseId) => here.has(caseId)).length, counter = stopped.filter((caseId) => here.has(caseId)).length;
      return <div key={id} data-testid={`inspector-applies-${id}`} data-covered={covered} className="flex min-w-0 flex-wrap items-baseline gap-x-2 text-[12.5px]">
        <span className="min-w-0 max-w-full truncate font-semibold text-slate-700" title={decisionText(id)}>{decisionText(id)}</span>
        <span className="text-slate-600">{ids.length === 1 ? (covered ? "covers this mention" : exceptions ? "listed as an exception here" : counter ? "stopped here by a counterexample" : "does not cover it") : `covers ${covered} of ${ids.length} here`}</span>
        <span className="text-slate-400">reach {inScope.length}{excluded.length ? ` · ${excluded.length} exceptions` : ""}{stopped.length ? ` · ${stopped.length} stopped` : ""}</span>
        {inScope.length > 0 && <button type="button" className="text-[12.5px] font-semibold text-[#155d8d] hover:underline" onClick={() => onHighlight(`covered by ${id}`, inScope)}>highlight its {inScope.length}</button>}
      </div>;
    })}
    {blockedHere > 0 && <p className="m-0 text-[12.5px] text-slate-600">{blockedHere} {blockedHere === 1 ? "is" : "are"} blocked by a constraint (planner).</p>}
  </div>;
}

function Actions({ caseId, onApplicability, applicability, showApplicability, ...shared }: Shared & { caseId: string; onApplicability: () => void; applicability: boolean; showApplicability: boolean }) {
  return <div className="flex flex-wrap gap-1.5 pt-0.5">
    <button type="button" data-testid="inspector-inspect-evidence" className={button} onClick={() => shared.onInspectEvidence(caseId)} title="Open this mention's source context in View 2">Inspect evidence · View 2</button>
    <button type="button" data-testid="inspector-refine" className={button} onClick={() => shared.onRefine(caseId)} title="Select this mention in View 3 to change its convention, target, policy or scope (nothing changes here)">Refine decision · View 3</button>
    {showApplicability && <button type="button" data-testid="inspector-review-applicability" aria-pressed={applicability} className={applicability ? pressedButton : button} onClick={onApplicability}
      title="Which decisions cover these mentions, and which exceptions, counterexamples or constraints apply">Review applicability</button>}
  </div>;
}

function MentionInspector({ caseId, ...shared }: Shared & { caseId: string }) {
  const { caseData, occurrenceOf, surfaceOf, petalOf, targets, names, shown, outcomesA, outcomesB, comparing, structure, decisionText, working } = shared;
  const [applicability, setApplicability] = useState(false);
  const occurrence = occurrenceOf(caseId);
  const outcome = shown.get(caseId);
  if (!occurrence || !outcome) return <p className="m-0 text-slate-500">This mention has no planner outcome.</p>;
  const text = (key: string | null) => (key ? plain(targets.get(key)?.text ?? key) : "no label");
  const rows = evidenceRows(caseData, occurrence);
  const parts = contextParts(occurrence);
  const left = parts.before.slice(-110), right = parts.after.slice(0, 110);
  const hasApplicability = Boolean(shared.shownPlan?.scope_members && Object.keys(shared.shownPlan.decisions ?? {}).length);
  return <div data-testid="inspector-mention" data-case-id={caseId} className="grid gap-1.5 text-[13px] leading-snug">
    <div className="grid min-w-0 gap-1">
      <p className="m-0"><b className="text-[14px] text-slate-900">{surfaceOf(caseId)}</b> <span className="text-slate-500">in {petalOf(caseId)} · {occurrence.document_title || occurrence.document_id}</span></p>
      <p data-testid="inspector-context" className="m-0 rounded bg-slate-50 px-2 py-1 font-serif italic text-slate-700" title={`${parts.before} ${occurrence.surface} ${parts.after}`}>…{left} <b className="not-italic text-slate-950">{occurrence.surface}</b> {right}…</p>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <p className="m-0 flex min-w-0 items-center gap-1"><span className="text-slate-500">Current:</span><Swatch target={targets.get(outcome.currentKey)} /><b className="truncate">{text(outcome.currentKey)}</b><span className="text-[11px] text-slate-400">{working}</span></p>
        {outcome.proposedKey && <p className="m-0 flex min-w-0 items-center gap-1"><span className="text-slate-500">Proposed:</span><Swatch target={targets.get(outcome.proposedKey)} /><b className="truncate">{text(outcome.proposedKey)}</b></p>}
        <p data-testid="inspector-outcome" className="m-0" title={explainOutcome(outcome, text, decisionText)}><b style={{ color: OUTCOME[outcome.status].color }}>{OUTCOME[outcome.status].label}</b></p>
      </div>
      {!structure && comparing && <details className="text-[12.5px] text-slate-600"><summary className="cursor-pointer">Compare plan details</summary>
        <p data-testid="inspector-outcome-A" className="m-0 mt-1"><b>A</b> {explainOutcome(outcomesA.get(caseId), text, decisionText)}</p>
        <p data-testid="inspector-outcome-B" className="m-0"><b>B</b> {explainOutcome(outcomesB.get(caseId), text, decisionText)}</p>
      </details>}
      <details className="text-[12px]">
        <summary className="cursor-pointer text-slate-600">Source evidence</summary>
      <ul data-testid="inspector-evidence" aria-label="What each source says" className="m-0 grid min-w-0 list-none content-start gap-px p-0">
        {rows.map((row) => <li key={row.source} data-source={row.source} data-differs={row.differs || undefined} className="flex min-w-0 items-center gap-1 text-[12.5px]">
          <span className="w-[5.5rem] shrink-0 truncate text-slate-500" title={row.kind === "working" ? "working annotation" : row.ai ? "AI source" : "human reference"}>{names(row.source)}{row.ai ? " (AI)" : ""}</span>
          <Swatch target={targets.get(labelKey(row.label))} /><span className="truncate">{text(labelKey(row.label))}</span>
          {row.kind !== "working" && <span className={cx("ml-auto shrink-0", row.differs ? "font-semibold text-slate-700" : "text-slate-400")}>{row.differs ? "differs" : "same"}</span>}
        </li>)}
        {occurrence.panel && <li className="text-[12.5px] text-slate-500">Annotators: {occurrence.panel.marked_by}/{occurrence.panel.size} marked a mention{occurrence.panel.marked_by < occurrence.panel.size ? " (not marking is not NIL)" : ""}</li>}
      </ul>
      </details>
    </div>
    <Actions {...shared} caseId={caseId} applicability={applicability} showApplicability={hasApplicability} onApplicability={() => setApplicability(!applicability)} />
    {applicability && <ConsequenceInspectorApplicability {...shared} ids={[caseId]} />}
  </div>;
}

function PetalInspector({ focus, ...shared }: Shared & { focus: Extract<Focus, { kind: "petal" }> }) {
  const { caseData, occurrenceOf, targets, names, shown, structure, onHighlight, surfaceOf } = shared;
  const [applicability, setApplicability] = useState(false);
  const [occurrencesOpen, setOccurrencesOpen] = useState(Boolean(focus.segmentStatus));
  const ids = focus.caseIds;
  const text = (key: string) => plain(targets.get(key)?.text ?? key);
  const documents = new Set(ids.map((id) => occurrenceOf(id)?.document_id)).size;
  // Disagreements: sources whose label differs from the working one (evidence, not confirmed errors).
  const differing = new Map<string, string[]>();
  let panelSplit: string[] = [];
  for (const id of ids) {
    const occurrence = occurrenceOf(id);
    if (!occurrence) continue;
    for (const row of evidenceRows(caseData, occurrence)) if (row.differs) differing.set(row.source, [...(differing.get(row.source) ?? []), id]);
    if (occurrence.panel && occurrence.panel.marked_by < occurrence.panel.size) panelSplit = [...panelSplit, id];
  }
  const disputed = ids.filter((id) => [...differing.values()].some((list) => list.includes(id)));
  const statuses = OUTCOME_ORDER.map((status) => ({ status, ids: ids.filter((id) => shown.get(id)?.status === status) }));
  return <div data-testid="inspector-petal" data-key={focus.key} className="grid gap-1">
    <p className="m-0 truncate"><b className="text-slate-900">{focus.title}</b> <span className="text-slate-500">{ids.length} mentions · {documents} {documents === 1 ? unitOf(caseData).one : unitOf(caseData).many}</span></p>
    <div data-testid="inspector-entities" className="flex flex-wrap items-center gap-x-1"><span className="text-slate-500">Current labels:</span>
      {entityDistribution(ids, shown).map(([key, count]) => <button key={key} type="button" className={chip} title={`Highlight the ${count} with ${text(key)}`}
        onClick={() => onHighlight(`${focus.title}: ${text(key)}`, ids.filter((id) => shown.get(id)?.currentKey === key))}><Swatch target={targets.get(key)} />{text(key)} <b className="tabular-nums">{count}</b></button>)}
    </div>
    <div data-testid="inspector-disagreements" className="flex flex-wrap items-center gap-x-1"><span className="text-slate-500">Sources differ from the current label:</span>
      {differing.size === 0 && !panelSplit.length && <span className="text-slate-400">none</span>}
      {[...differing.entries()].map(([source, list]) => <button key={source} type="button" className={chip} onClick={() => onHighlight(`${focus.title}: ${names(source)} differs`, list)}>{names(source)} <b className="tabular-nums">{list.length}</b></button>)}
      {panelSplit.length > 0 && <button type="button" className={chip} onClick={() => onHighlight(`${focus.title}: annotators split on the mention`, panelSplit)} title="Some annotators did not mark a mention here (not NIL)">annotators split <b className="tabular-nums">{panelSplit.length}</b></button>}
    </div>
    {!structure && <div data-testid="inspector-petal-outcomes" className="flex flex-wrap items-center gap-x-1"><span className="text-slate-500">Outcomes:</span>
      {statuses.filter((item) => item.ids.length).map((item) => <button key={item.status} type="button" className={chip} onClick={() => onHighlight(`${focus.title}: ${OUTCOME[item.status].label.toLowerCase()}`, item.ids)}>
        <span aria-hidden="true" className="inline-block h-2 w-2 rounded-full" style={{ background: OUTCOME[item.status].color }} />{OUTCOME[item.status].label.toLowerCase()} <b className="tabular-nums">{item.ids.length}</b></button>)}
    </div>}
    <details open={occurrencesOpen} onToggle={(event) => setOccurrencesOpen(event.currentTarget.open)} data-testid="inspector-group-occurrences" className="text-[12.5px]">
      <summary className="cursor-pointer font-semibold text-[#155d8d]">Inspect {ids.length} {ids.length === 1 ? "occurrence" : "occurrences"}</summary>
      <ul className="m-0 mt-1 grid list-none gap-0.5 p-0">
        {ids.map((id) => <li key={id} data-case-id={id}>
          <button type="button" className="flex w-full items-center gap-2 rounded px-1 text-left hover:bg-slate-50" onClick={() => shared.onSelectMention(id)}>
            <b className="min-w-0 truncate">{surfaceOf(id)}</b>
            <span className="ml-auto shrink-0" style={{ color: OUTCOME[shown.get(id)?.status ?? "unresolved"].color }}>{OUTCOME[shown.get(id)?.status ?? "unresolved"].label}</span>
          </button>
        </li>)}
      </ul>
    </details>
    <Actions {...shared} caseId={disputed[0] ?? ids[0]} applicability={applicability} showApplicability={Boolean(shared.shownPlan?.scope_members && Object.keys(shared.shownPlan.decisions ?? {}).length)} onApplicability={() => setApplicability(!applicability)} />
    {applicability && <ConsequenceInspectorApplicability {...shared} ids={ids} />}
  </div>;
}

/** The inspector: the focused petal, else the selected mention, else a hint. */
export function ConsequenceInspector({ focus, selectedCaseId, hint, ...shared }: Shared & { focus: Focus | null; selectedCaseId: string | null; hint: string }) {
  if (focus?.kind === "petal") return <PetalInspector key={focus.key} {...shared} focus={focus} />;
  if (selectedCaseId && shared.shown.has(selectedCaseId)) return <MentionInspector key={selectedCaseId} {...shared} caseId={selectedCaseId} />;
  return <p data-testid="inspector-hint" className="m-0 text-slate-500">{hint}</p>;
}

/** EXPERIMENTAL review list: a few informative mentions under the shown decisions, with why. */
export function ReviewExamples({ examples, ...shared }: Shared & { examples: ReviewExample[] }) {
  const { surfaceOf, petalOf, shown, targets, decisionText, onHighlight } = shared;
  const text = (key: string | null) => (key ? plain(targets.get(key)?.text ?? key) : "no label");
  return <div data-testid="review-examples" className="grid gap-0.5">
    <p className="m-0 flex items-baseline gap-2 text-slate-500">
      <span>Experimental: mentions where the outcome, the sources or a similar context disagree. Worth a look before saving; not errors.</span>
      <button type="button" className="shrink-0 font-semibold text-[#155d8d] hover:underline" onClick={() => onHighlight("worth a look (View 4, experimental)", examples.flatMap((item) => [item.caseId, ...item.similar, ...(item.contrastWith ? [item.contrastWith] : [])]))}>highlight</button>
    </p>
    {examples.map((item) => {
      const outcome = shown.get(item.caseId);
      return <div key={item.caseId} data-testid="review-example" data-case-id={item.caseId} className="grid min-w-0 grid-cols-[minmax(0,10rem)_minmax(0,1fr)_auto] items-baseline gap-x-2 text-[12.5px]">
        <span className="truncate"><b>{surfaceOf(item.caseId)}</b> <span className="text-slate-500">in {petalOf(item.caseId)}</span>
          {item.similar.length > 0 && <button type="button" data-testid="review-example-similar" className="ml-1 text-[#155d8d] hover:underline" title="Highlight the mentions with the same kinds of disagreement in this group"
            onClick={() => onHighlight(`like ${surfaceOf(item.caseId)} in ${petalOf(item.caseId)} (View 4, experimental)`, [item.caseId, ...item.similar])}>+{item.similar.length} similar</button>}</span>
        <span className="truncate text-slate-600" title={`${explainOutcome(outcome, text, decisionText)}\n${item.reasons.join("\n")}`}>
          <b style={{ color: outcome ? OUTCOME[outcome.status as OutcomeStatus].color : undefined }}>{outcome ? OUTCOME[outcome.status].label.toLowerCase() : ""}</b> · {item.reasons.join(" · ")}
        </span>
        <span className="flex shrink-0 gap-1">
          <button type="button" className={button} onClick={() => shared.onInspectEvidence(item.caseId)}>Evidence</button>
          <button type="button" className={button} onClick={() => shared.onRefine(item.caseId)}>Refine</button>
        </span>
      </div>;
    })}
  </div>;
}

// ── ChallengePanel.tsx ────────────────────────────────────────────────────────────────────────
const buttonShapeChallengePanel = "inline-flex items-center rounded border px-2 py-0.5 text-[12.5px] font-semibold disabled:cursor-not-allowed disabled:opacity-40";
const buttonChallengePanel = `${buttonShapeChallengePanel} border-slate-300 bg-white text-slate-700 hover:bg-slate-50`;
const primary = `${buttonShapeChallengePanel} border-[#1f5fb0] bg-[#1f5fb0] text-white hover:bg-[#184f94]`;
const chipChallengePanel = (on: boolean) => cx("rounded border px-1.5 py-px text-[12.5px]", on ? "border-slate-800 bg-slate-800 font-semibold text-white" : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50");

type ChallengePanelShared = {
  compiled: Compilation;
  occurrenceOf: (occurrenceId: string) => PlanOccurrence | undefined;
  onInspectEvidence: (occurrenceId: string) => void;
};

/**
 * The selected occurrences (stable ids, never positions or group labels) with their compiled
 * outcome: current annotation → proposal, eligibility, the clause that put them in scope, evidence.
 * A subset can be checked (all / none, then the intended ones) and challenged, or the selection
 * narrowed to it. A row's name points at that exact occurrence (View 2 and the field's selection
 * ring follow), which settles which glyph is which where glyphs crowd. Read-only.
 */
export function SelectionInspector({ compiled, occurrenceIds, occurrenceOf, onInspectEvidence, onRefine, onPoint, onNarrow, onClear, onChallenge }: ChallengePanelShared & {
  occurrenceIds: string[];
  /** Open View 3 on this occurrence (navigation only). */
  onRefine: (occurrenceId: string) => void;
  /** Point at one occurrence (workspace selection) without changing the selected set. */
  onPoint: (occurrenceId: string) => void;
  /** Keep only these occurrences selected. */
  onNarrow: (occurrenceIds: string[]) => void;
  onClear: () => void;
  /** Absent for a convention draft (Teach by examples): only an authorized interpretation can be challenged. */
  onChallenge?: (occurrenceIds: string[]) => void;
}) {
  const assessments = new Map(compiled.assessments.map((a) => [a.occurrence_id, a]));
  const [unchecked, setUnchecked] = useState<Set<string>>(new Set());
  const checked = occurrenceIds.filter((id) => !unchecked.has(id) && challengeable(assessments.get(id)));
  const toggle = (id: string) => setUnchecked((now) => { const next = new Set(now); if (next.has(id)) next.delete(id); else next.add(id); return next; });
  const narrower = checked.length > 0 && checked.length < occurrenceIds.length;
  const single = occurrenceIds.length === 1 ? occurrenceIds[0] : null;
  const governing = compiled.interpretation_state === "draft" ? "a convention draft from examples (not authorized)"
    : `convention ${compiled.convention_id} v${compiled.convention_version} · interpretation v${compiled.interpretation_version} (${compiled.interpretation_state})`;
  const sourceOf = (occurrence: PlanOccurrence | undefined) => occurrence?.cell
    ? `table ${occurrence.cell.table_id} · row ${occurrence.cell.row_index} · ${occurrence.cell.headers[occurrence.cell.column_index] || "column " + occurrence.cell.column_index}`
    : occurrence?.document_title || occurrence?.document_id || "";
  const challenge = !onChallenge ? <span data-testid="challenge-unavailable" className="text-[12px] text-slate-500">Refine the draft in View 3 (Teach by examples)</span> : <button type="button" data-testid="challenge-outcome" className={primary} disabled={!checked.length}
    title={checked.length ? "Challenge the compiled outcome of the checked occurrences" : "Only occurrences the convention applies (or may apply) to have an outcome to challenge"}
    onClick={() => onChallenge(checked)}><Flag size={13} aria-hidden="true" className="mr-1 inline" />Challenge outcome{checked.length > 1 ? ` (${checked.length})` : ""}</button>;
  const clear = <button type="button" data-testid="clear-selection" className={buttonChallengePanel} onClick={onClear}><X size={13} aria-hidden="true" className="mr-0.5 inline" />Clear selection</button>;

  if (single) {
    const a = assessments.get(single);
    const occurrence = occurrenceOf(single);
    const proposes = a?.proposal && a.proposal.id !== a.current.id;
    const parts = occurrence?.cell ? null : occurrence?.context;
    return <div data-testid="selection-inspector" data-mode="single" className="grid gap-1.5">
      <div data-testid={`selected-${single}`} data-eligibility={a?.eligibility.status} className="grid min-w-0 grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] gap-x-4">
        <div className="grid min-w-0 content-start gap-0.5">
          <p className="m-0 truncate"><button type="button" data-testid={`point-${single}`} className="text-[14.5px] font-bold text-slate-900 hover:text-[#155d8d] hover:underline" title="Point at this occurrence (View 2 shows it, View 4 rings it)" onClick={() => onPoint(single)}>{occurrence?.surface}</button>
            <span className="ml-1.5 text-slate-500">{sourceOf(occurrence)}</span></p>
          <p className="m-0 line-clamp-2 font-serif italic text-slate-600" title={occurrence?.cell ? occurrence.cell.rows[occurrence.cell.target_row_offset].join(" · ") : `${parts?.left ?? ""} ${occurrence?.surface} ${parts?.right ?? ""}`}>
            {occurrence?.cell ? occurrence.cell.rows[occurrence.cell.target_row_offset].join(" · ") : <>…{parts?.left?.slice(-90)} <b className="not-italic text-slate-900">{occurrence?.surface}</b> {parts?.right?.slice(0, 90)}…</>}
          </p>
          <p className="m-0"><span className="text-slate-500">Current</span> <b>{labelText(a?.current)}</b></p>
          <p className="m-0"><span className="text-slate-500">Proposed</span> {proposes ? <b className="text-[#155d8d]">{labelText(a?.proposal)}</b> : <span className="text-slate-500">{a?.proposal ? "no change (already the target)" : "none"}</span>}</p>
        </div>
        <dl className="m-0 grid min-w-0 grid-cols-[auto_minmax(0,1fr)] content-start gap-x-2 gap-y-0.5">
          <dt className="text-slate-500">Applies</dt><dd className="m-0 truncate" title={a?.applicability.reasons.join("; ")}>{a ? APPLICABILITY[a.applicability.status] : "—"}</dd>
          <dt className="text-slate-500">Evidence</dt><dd className="m-0" style={{ color: a && a.evidence.status !== "not_applicable" ? EVIDENCE[a.evidence.status].color : undefined }}>{a && a.evidence.status !== "not_applicable" ? EVIDENCE[a.evidence.status].label : "—"}</dd>
          <dt className="text-slate-500">Repair</dt><dd className="m-0 font-semibold" title={a?.eligibility.reasons.join("; ")} style={{ color: a ? ELIGIBILITY[a.eligibility.status].color : undefined }}>{a ? ELIGIBILITY[a.eligibility.status].label : "—"}</dd>
          <dt className="text-slate-500">Governed by</dt><dd className="m-0 truncate text-slate-600" title={governing}>{governing}</dd>
        </dl>
      </div>
      <p className="m-0 flex flex-wrap items-center gap-1.5">
        <button type="button" data-testid="inspect-in-view2" className={buttonChallengePanel} onClick={() => onInspectEvidence(single)}><Eye size={13} aria-hidden="true" className="mr-1 inline" />Inspect in View 2</button>
        <button type="button" data-testid="review-in-view3" className={buttonChallengePanel} onClick={() => onRefine(single)}><PenLine size={13} aria-hidden="true" className="mr-1 inline" />Review in View 3</button>
        {challenge}
        <span className="ml-auto">{clear}</span>
      </p>
    </div>;
  }

  return <div data-testid="selection-inspector" data-mode="multiple" className="grid gap-1">
    <p className="m-0 flex flex-wrap items-center gap-x-2 gap-y-1">
      <b className="text-[14px] text-slate-900">{occurrenceIds.length} selected</b>
      <span className="truncate text-slate-500" title={governing}>{governing}</span>
      <span className="text-slate-500">Check
        <button type="button" data-testid="check-all" className="ml-1 font-semibold text-[#155d8d] hover:underline" onClick={() => setUnchecked(new Set())}>all</button>
        {" / "}<button type="button" data-testid="check-none" className="font-semibold text-[#155d8d] hover:underline" onClick={() => setUnchecked(new Set(occurrenceIds))}>none</button></span>
      <span className="ml-auto flex flex-wrap gap-1.5">
        {narrower && <button type="button" data-testid="narrow-selection" className={buttonChallengePanel} title="Keep only the checked occurrences selected" onClick={() => onNarrow(checked)}>Keep only checked ({checked.length})</button>}
        {challenge}{clear}
      </span>
    </p>
    <ul aria-label="Selected occurrences" className="m-0 grid list-none gap-px p-0">
      {occurrenceIds.map((id) => {
        const a = assessments.get(id);
        const occurrence = occurrenceOf(id);
        const can = challengeable(a);
        return <li key={id} data-testid={`selected-${id}`} data-eligibility={a?.eligibility.status}
          className="grid min-w-0 grid-cols-[auto_minmax(0,1fr)_minmax(0,1.3fr)_7.5rem_auto] items-baseline gap-x-2 border-b border-slate-100 py-0.5">
          <input type="checkbox" aria-label={`Include ${id}`} checked={can && !unchecked.has(id)} disabled={!can} onChange={() => toggle(id)} />
          <span className="min-w-0 truncate" title={sourceOf(occurrence)}>
            <button type="button" data-testid={`point-${id}`} title="Point at this occurrence (View 2 shows it, View 4 rings it)" className="font-bold text-slate-900 hover:text-[#155d8d] hover:underline"
              onClick={() => onPoint(id)}>{occurrence?.surface}</button> <span className="text-slate-500">{sourceOf(occurrence)}</span>
          </span>
          <span className="min-w-0 truncate" title={a?.applicability.reasons.join("; ")}>
            {a?.proposal && a.proposal.id !== a.current.id ? <>{labelText(a.current)} → <b>{labelText(a.proposal)}</b></> : labelText(a?.current)}
          </span>
          <span className="truncate" title={a?.eligibility.reasons.join("; ")}>
            {a && <b style={{ color: ELIGIBILITY[a.eligibility.status].color }}>{ELIGIBILITY[a.eligibility.status].label}</b>}
            {a && a.evidence.status !== "sufficient" && a.evidence.status !== "not_applicable" && <span className="block text-[12px]" style={{ color: EVIDENCE[a.evidence.status].color }}>{EVIDENCE[a.evidence.status].label.toLowerCase()}</span>}
          </span>
          <button type="button" className="font-semibold text-[#155d8d] hover:underline" title="Inspect its source in View 2" onClick={() => onInspectEvidence(id)}><Eye size={13} aria-hidden="true" className="mr-0.5 inline" />View 2</button>
        </li>;
      })}
    </ul>
  </div>;
}

const decisionsFor = (option: ChallengeOption, targets: Record<string, string>, challenge: Challenge): DecisionDraft[] =>
  option.kind === "target_correction"
    ? Object.entries(targets).flatMap(([occurrenceId, entityId]) => {
      const candidate = option.candidates?.find((c) => c.id === entityId);
      return candidate ? [{ kind: "explicit_label" as const, label: { kind: "entity" as const, id: candidate.id, title: candidate.title },
        scope: { kind: "annotation" as const, occurrence_ids: [occurrenceId] }, rationale: `Wrong target (challenge ${challenge.id}): ${challenge.feedback || "reviewer correction"}` }] : [];
    })
    : option.decisions ?? [];

/**
 * Challenge outcome → propose a structured refinement → preview it (non-destructive) → review it
 * in View 3. Suggestions come from the backend with the occurrences each affects; nothing here is
 * authorized, saved or applied.
 */
export function ChallengeFlow({ compiled, occurrenceIds, occurrenceOf, onInspectEvidence, onClose }: ChallengePanelShared & { occurrenceIds: string[]; onClose: () => void }) {
  const governance = useGovernance()!;
  const [kind, setKind] = useState<ChallengeKind>("outside_scope");
  const [feedback, setFeedback] = useState("");
  const [challenge, setChallenge] = useState<Challenge | null>(null);
  const [suggested, setSuggested] = useState<ChallengeSuggestions | null>(null);
  const [choice, setChoice] = useState(0);
  const [targets, setTargets] = useState<Record<string, string>>({});
  // An AI revision answering this challenge (asked for explicitly); chosen instead of a listed option.
  const [ai, setAi] = useState<ChallengeOption | null>(null);
  const [useAi, setUseAi] = useState(false);
  const compiler = useQuery({ queryKey: ["reference-plan", "compiler"], queryFn: () => referencePlanApi.compilerStatus(), staleTime: Infinity });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const refinement = governance.refinement?.challenge.id === challenge?.id ? governance.refinement : null;
  const run = async (step: () => Promise<void>) => {
    setBusy(true); setError("");
    try { await step(); } catch (failure) { setError(failure instanceof Error ? failure.message : String(failure)); } finally { setBusy(false); }
  };
  const start = () => run(async () => {
    const made = await referencePlanApi.challenge(compiled.interpretation_id, { kind, occurrence_ids: occurrenceIds, feedback, compilation_id: compiled.id });
    setChallenge(made);
    setSuggested(await referencePlanApi.challengeSuggestions(made.id));
  });
  // Wrong target: one target choice per occurrence; otherwise one refinement among the suggestions.
  const options = (suggested?.options ?? []).filter((o) => o.kind !== "unresolved" && o.kind !== "target_correction");
  const corrections = (suggested?.options ?? []).filter((o) => o.kind === "target_correction");
  const option = challenge?.kind === "wrong_target" ? corrections[0] : options[choice];
  const askAi = () => run(async () => {
    if (!challenge) return;
    setAi(await referencePlanApi.agentRevision(challenge.id));
    setUseAi(true);
  });
  const actionOf = (): ProposedAction | null => {
    if (challenge && useAi && ai?.body) return { kind: "agent_revision", description: ai.description ?? "AI revision", body: ai.body, decisions: [], suggestion_id: ai.suggestion_id ?? null };
    if (!option || !challenge) return null;
    if (challenge.kind === "wrong_target") {
      const merged: ChallengeOption = { kind: "target_correction", candidates: corrections.flatMap((o) => o.candidates ?? []) };
      const decisions = decisionsFor(merged, targets, challenge);
      return decisions.length ? { kind: "target_correction", description: `Reviewer's target for ${decisions.length} occurrence(s)`, decisions } : null;
    }
    return { kind: option.kind, description: option.description ?? option.kind, body: option.body ?? null, decisions: option.decisions ?? [] };
  };
  const preview = () => run(async () => {
    const action = actionOf();
    if (!action || !challenge) return;
    const result: WhatIf = await referencePlanApi.whatIf(compiled.interpretation_id, { body: action.body ?? undefined, decisions: action.decisions ?? [], compilation_id: compiled.id });
    governance.setRefinement({ challenge, option, action, preview: result, review: false });
  });
  const review = () => run(async () => {
    if (!refinement || !challenge) return;
    const drafted = await referencePlanApi.draftChallengeAction(challenge.id, { expected_version: challenge.version, action: refinement.action, preview: refinement.preview.summary ?? null });
    setChallenge(drafted);
    governance.setRefinement({ ...refinement, challenge: drafted, review: true });
    governance.requestFocus("decision", drafted.occurrence_ids[0]);
  });
  const discard = () => { governance.setRefinement(null); onClose(); };

  if (!challenge)
    return <div data-testid="challenge-flow" data-step="classify" className="grid gap-1">
      <p className="m-0 text-slate-600">Challenge the compiled outcome of {occurrenceIds.length} occurrence(s). What is the concern?</p>
      <div role="radiogroup" aria-label="Concern" className="flex flex-wrap gap-1">
        {(Object.keys(KINDS) as ChallengeKind[]).map((id) => <button key={id} type="button" role="radio" aria-checked={kind === id} data-testid={`challenge-kind-${id}`}
          title={KINDS[id].meaning} className={chipChallengePanel(kind === id)} onClick={() => setKind(id)}>{KINDS[id].label}</button>)}
      </div>
      <p className="m-0 text-slate-500">{KINDS[kind].meaning}</p>
      <input aria-label="Your feedback" value={feedback} onChange={(event) => setFeedback(event.target.value)} placeholder="Why? (kept with the challenge)"
        className="rounded border border-slate-300 px-1.5 py-px text-[13px]" />
      <span className="flex gap-1.5">
        <button type="button" data-testid="challenge-continue" className={primary} disabled={busy} onClick={start}>{busy ? "Recording…" : "Continue"}</button>
        <button type="button" className={buttonChallengePanel} onClick={onClose}>Cancel</button>
      </span>
      {error && <p role="alert" className="m-0 text-[#b42318]">{error}</p>}
    </div>;

  return <div data-testid="challenge-flow" data-step={refinement ? "previewed" : "propose"} className="grid gap-1">
    <p className="m-0 text-slate-600"><b>{KINDS[challenge.kind].label}</b> · challenge {challenge.id} · {challenge.occurrence_ids.length} occurrence(s) · raised on interpretation v{challenge.baseline.interpretation_version}</p>
    <p className="m-0 text-slate-500">{suggested?.agent}</p>
    {challenge.kind === "wrong_target" ? (
      <ul aria-label="Reviewer's target" className="m-0 grid list-none gap-px p-0">
        {corrections.map((o) => <li key={o.occurrence_id} className="flex min-w-0 items-center gap-1.5">
          <span className="truncate">{occurrenceOf(o.occurrence_id ?? "")?.surface} <span className="text-slate-400">{o.occurrence_id}</span></span>
          <select aria-label={`Target for ${o.occurrence_id}`} data-testid={`target-${o.occurrence_id}`} value={targets[o.occurrence_id ?? ""] ?? ""}
            onChange={(event) => setTargets({ ...targets, [o.occurrence_id ?? ""]: event.target.value })} className="max-w-[16rem] rounded border border-slate-300 text-[12.5px]">
            <option value="">Leave unresolved</option>
            {o.candidates?.map((c) => <option key={c.id} value={c.id}>{c.title} ({c.id}) · {c.role}</option>)}
          </select>
          <button type="button" className="text-[12.5px] font-semibold text-[#155d8d] hover:underline" onClick={() => onInspectEvidence(o.occurrence_id ?? "")}>View 2</button>
        </li>)}
      </ul>
    ) : (
      <div role="radiogroup" aria-label="Proposed refinement" className="grid gap-px">
        {options.map((o, index) => <label key={index} data-testid={`refinement-option-${o.kind}`} className="flex min-w-0 items-baseline gap-1.5">
          <input type="radio" name={`refinement-${challenge.id}`} checked={!useAi && choice === index} onChange={() => { setChoice(index); setUseAi(false); }} />
          <span className="min-w-0">{o.description}
            {o.predicate && <span className="text-slate-500"> · exact meaning: {describePredicate(o.predicate)} (outside_scope)</span>}
            {o.affected && <span data-testid="option-reach" className="text-slate-500"> · takes {o.affected.length} out of scope: {o.affected.length - (o.extra?.length ?? 0)} challenged
              {o.extra?.length ? <b className="text-[#8a4b0a]"> + {o.extra.length} not challenged</b> : <> only</>}</span>}
            {o.extra && o.extra.length > 0 && <AlsoExcluded ids={o.extra} occurrenceOf={occurrenceOf} />}
          </span>
        </label>)}
      </div>
    )}
    {challenge.kind !== "insufficient_evidence" && (
      <div data-testid="ai-revision" className="grid gap-px border-t border-slate-100 pt-1">
        {ai ? (
          <label data-testid="refinement-option-agent_revision" className="flex min-w-0 items-baseline gap-1.5">
            <input type="radio" name={`refinement-${challenge.id}`} checked={useAi} onChange={() => setUseAi(true)} />
            <span className="min-w-0">{ai.description} <span className="text-slate-500">· a revised interpretation for every occurrence it governs; preview it before anything else</span>
              {ai.body?.assumptions.map((a) => <span key={a.text} className="block text-[12px] text-[#8a4b0a]">assumption: {a.text}</span>)}</span>
          </label>
        ) : (
          <span className="flex flex-wrap items-baseline gap-1.5">
            <button type="button" data-testid="ask-ai-revision" className={buttonChallengePanel} disabled={busy || !compiler.data?.available}
              title={compiler.data?.available ? `Sends the convention, the current interpretation, these occurrences (context, current link, proposal) and your feedback to ${compiler.data.model}. Nothing is stored.` : compiler.data?.reason}
              onClick={askAi}>Ask AI to revise the interpretation</button>
            {compiler.data && !compiler.data.available && <span className="text-[12px] text-slate-500">AI unavailable: {compiler.data.reason}</span>}
          </span>
        )}
      </div>
    )}
    {refinement?.preview && <PreviewSummary preview={refinement.preview} challenged={challenge.occurrence_ids} />}
    <span className="flex flex-wrap gap-1.5">
      <button type="button" data-testid="preview-refinement" className={refinement ? buttonChallengePanel : primary} disabled={busy || !actionOf()} onClick={preview}>{busy ? "Previewing…" : "Preview changes"}</button>
      {refinement?.preview.complete && <button type="button" data-testid="review-refinement" className={primary} disabled={busy} onClick={review}
        title="Open the drafted refinement in View 3, where only your explicit authorization makes it active">Review refinement in View 3</button>}
      <button type="button" className={buttonChallengePanel} onClick={discard}>Discard</button>
    </span>
    {error && <p role="alert" className="m-0 text-[#b42318]">{error}</p>}
  </div>;
}

/**
 * The occurrences a suggested restriction would ALSO exclude beyond the challenged ones, by name and
 * context, with a highlight across Views 2–4 (they are not challenged; nothing here excludes them).
 */
export function AlsoExcluded({ ids, occurrenceOf }: { ids: string[]; occurrenceOf: (id: string) => PlanOccurrence | undefined }) {
  const governance = useGovernance();
  const label = `also excluded, not challenged (${ids.length})`;
  const on = governance?.highlight?.label === label;
  return <details data-testid="also-excluded" className="group">
    <summary className="cursor-pointer text-[12.5px] text-[#8a4b0a] hover:underline">the {ids.length} not challenged</summary>
    <ul className="m-0 list-none p-0 pl-2">
      {ids.map((id) => { const occurrence = occurrenceOf(id); return <li key={id} data-testid={`also-excluded-${id}`} className="truncate text-[12.5px] text-slate-600">
        <b>{occurrence?.surface}</b> <span className="text-slate-400">{id}</span> {occurrence?.cell ? occurrence.cell.rows[occurrence.cell.target_row_offset].join(" · ") : `…${occurrence?.context.left?.slice(-40) ?? ""}`}</li>; })}
    </ul>
    <button type="button" data-testid="highlight-also-excluded" aria-pressed={on} className="ml-2 text-[12.5px] font-semibold text-[#155d8d] hover:underline"
      onClick={() => governance?.setHighlight(on ? null : { label, ids })}>{on ? "clear highlight" : "highlight them in Views 2–4"}</button>
  </details>;
}

/** What the refinement would change, exactly as the backend computed it (or why it could not). With the
 * challenged occurrences, the changes are split into challenged and not challenged. */
export function PreviewSummary({ preview, challenged }: { preview: WhatIf; challenged?: string[] }) {
  if (!preview.complete || !preview.summary)
    return <p data-testid="refinement-preview" data-complete="false" className="m-0 text-[#8a4b0a]">Preview not available: {preview.reason}</p>;
  const s = preview.summary;
  const changes = Object.entries(s.by_change).map(([change, n]) => `${n} ${change.replaceAll("_", " ")}`).join(", ");
  return <p data-testid="refinement-preview" data-complete="true" className="m-0 text-slate-700">
    <b className="tabular-nums">{s.changed}</b> change{changes ? ` (${changes})` : ""} · <b className="tabular-nums">{s.unchanged}</b> unchanged
    · {s.newly_blocked} newly blocked · {s.needs_review} need review · eligible proposals {s.proposals_before} → {s.proposals_after}
    {challenged && preview.diffs && (() => {
      const others = preview.diffs.filter((d) => !challenged.includes(d.occurrence_id)).length;
      return <span data-testid="preview-split"> · of the changes, {preview.diffs.length - others} challenged{others ? <b className="text-[#8a4b0a]"> + {others} not challenged</b> : ""}</span>;
    })()}
    {!s.precedence_preserved && <b className="text-[#b42318]"> · precedence check failed</b>}
    <span className="text-slate-500"> · reviewer draft, not authorized; against compilation {preview.baseline?.compilation_id}</span>
  </p>;
}

// ── VerificationQuestions.tsx ─────────────────────────────────────────────────────────────────
/**
 * EXPERIMENTAL: decision-sensitive verification. While View 3 previews a draft, the backend asks
 * which few questions have answers that change the draft's downstream outcomes most (each answer
 * planned counterfactually; observable evidence only; backend reference_planner/experimental).
 * Choosing an answer sends it to View 3 as an edit of its form, which re-previews it; View 4 then
 * shows the changed consequences. Nothing here saves, applies or authors a decision.
 */
const buttonVerificationQuestions = "rounded border border-slate-300 bg-white px-1.5 py-px text-[10px] font-semibold text-slate-700 hover:border-[#1f5fb0] hover:text-[#155d8d]";

export function VerificationQuestions({ questions, anchor, surfaceOf, petalOf, onSelect, onHighlight }: {
  questions: VerificationQuestion[];
  anchor: string;
  surfaceOf: (caseId: string) => string;
  petalOf: (caseId: string) => string;
  /** Workspace case ids are the bridged ids of occurrences; the caller maps. */
  onSelect: (occurrenceId: string) => void;
  onHighlight: (label: string, occurrenceIds: string[]) => void;
}) {
  const governance = useGovernance()!;
  return <div data-testid="verification-questions" className="grid gap-1">
    <p className="m-0 text-slate-500">Experimental: questions whose answers change this draft's consequences most (each answer previewed by the planner). An answer only edits View 3's draft.</p>
    {questions.map((question) => <div key={question.id} data-testid="verification-question" data-kind={question.kind} data-divergence={question.divergence}
      className="grid min-w-0 gap-0.5 border-t border-slate-100 pt-1 text-[10px]">
      <p className="m-0 truncate font-semibold text-slate-800" title={question.prompt}>{question.prompt}</p>
      <p className="m-0 truncate text-slate-500" title={question.reasons.join("\n")}>{question.reasons.join(" · ")}
        {question.examples.length > 0 && <> · e.g. {question.examples.map((id, index) => <button key={id} type="button" data-testid="verification-example"
          className="mx-0.5 text-[#155d8d] hover:underline" title={index ? "A changed mention this answer leaves alone" : "A mention this answer changes"}
          onClick={() => onSelect(id)}>{surfaceOf(id)} in {petalOf(id)}</button>)}</>}
      </p>
      <div className="flex flex-wrap items-center gap-1">
        {question.answers.map((answer) => <button key={answer.id} type="button" data-testid={`verification-answer-${answer.id}`}
          className={cx(buttonVerificationQuestions, !answer.amendment && "text-slate-500")}
          title={answer.amendment ? `Edits View 3's draft; ${answer.changes.length} outcome(s) differ from the current preview` : "Keeps the draft as it is"}
          onMouseEnter={() => answer.changes.length && onHighlight(`${answer.label} (View 4, experimental)`, answer.changes)}
          onClick={() => {
            if (!answer.amendment) return;
            governance.requestAmend(answer.amendment, anchor);
            governance.requestFocus("decision", anchor);
          }}>
          {answer.label}{answer.amendment && <span className="ml-1 font-normal tabular-nums text-slate-500">Δ{answer.changes.length}</span>}
        </button>)}
      </div>
    </div>)}
  </div>;
}

// ── EntityLegend.tsx ──────────────────────────────────────────────────────────────────────────
const SHOWN = 6;

/**
 * The entities on the field, in its upper-left corner: each entity's existing colour, its FULL name,
 * and how many mentions currently link it and (in a plan) are proposed to. Counts come from the
 * outcomes the field shows. Collapsible, and scrollable when long; it never covers the zoom controls
 * and changes nothing in the field's geometry. It opens expanded only where its box would cover no
 * petal and no glyph (`covers`, the field's own hit test); otherwise it starts as its one-line header,
 * and the reviewer can expand it over the field.
 */
export function EntityLegend({ targets, outcomes, structure, covers }: {
  targets: Map<string, OverlayTarget>; outcomes: Map<string, OverlayOutcome>; structure: boolean;
  covers?: ((x: number, y: number, width: number, height: number) => boolean) | null;
}) {
  const [open, setOpen] = useState(true);
  const chosen = useRef(false);
  const box = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const node = box.current;
    if (chosen.current || !node || !covers || !open) return;
    if (covers(node.offsetLeft, node.offsetTop, node.offsetWidth, node.offsetHeight)) setOpen(false);
  }, [covers, open]);
  const [all, setAll] = useState(false);
  const current = new Map<string, number>();
  const after = new Map<string, number>();
  let withoutSingleTarget = 0;
  for (const outcome of outcomes.values()) {
    current.set(outcome.currentKey, (current.get(outcome.currentKey) ?? 0) + 1);
    const key = effectiveTargetKey(outcome);
    if (key) after.set(key, (after.get(key) ?? 0) + 1);
    else withoutSingleTarget += 1;
  }
  const rows = [...targets.values()].filter((target) => current.has(target.key) || after.has(target.key))
    .sort((a, b) => (current.get(b.key) ?? 0) + (after.get(b.key) ?? 0) - ((current.get(a.key) ?? 0) + (after.get(a.key) ?? 0)) || a.text.localeCompare(b.text));
  if (!rows.length) return null;
  const shown = all ? rows : rows.slice(0, SHOWN);
  return (
    <div ref={box} data-testid="entity-legend" data-open={open} className="pointer-events-auto absolute left-2 top-[18px] z-[2] max-h-[45%] w-max min-w-[11rem] max-w-[min(17rem,40%)] overflow-auto rounded-md border border-slate-200 bg-white/92 px-2 py-1 text-[12px] shadow-sm backdrop-blur-sm">
      <button type="button" aria-expanded={open} title={open ? "Collapse the legend" : "Show the entity legend (it may cover part of the field)"} onClick={() => { chosen.current = true; setOpen(!open); }} className="flex w-full items-center gap-1 text-left text-[11.5px] font-semibold text-slate-600">
        {open ? <ChevronDown size={12} aria-hidden="true" /> : <ChevronRight size={12} aria-hidden="true" />}
        Entities <span className="font-normal text-slate-400">{rows.length}</span>
        <span className="ml-auto font-normal text-slate-400">{structure ? "current" : "before → after"}</span>
      </button>
      {open && <ul className="m-0 mt-0.5 grid list-none gap-0.5 p-0">
        {shown.map((target) => (
          <li key={target.key} data-testid={`legend-entity-${target.key}`} className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-start gap-x-1.5 leading-snug">
            <span aria-hidden="true" className="mt-[3px] inline-block h-2.5 w-2.5 shrink-0 rounded-full"
              style={{ background: target.kind === "entity" ? target.color : "#ffffff", border: target.kind === "entity" ? "none" : "1px solid #898781" }} />
            <span className="min-w-0 break-words text-slate-800">{target.text}</span>
            <span className="tabular-nums text-slate-500" title={`${current.get(target.key) ?? 0} currently linked${structure ? "" : `, ${after.get(target.key) ?? 0} would carry this label after the shown plan`}`}>
              {current.get(target.key) ?? 0}{!structure && <> → <span className={cx(Boolean(after.get(target.key)) && "font-semibold text-slate-700")}>{after.get(target.key) ?? 0}</span></>}
            </span>
          </li>
        ))}
      </ul>}
      {open && !structure && withoutSingleTarget > 0 && <p data-testid="legend-without-target" className="m-0 mt-1 text-[11.5px] text-slate-500">{withoutSingleTarget} conflicting or unresolved · no single after entity</p>}
      {open && rows.length > SHOWN && <button type="button" className="mt-0.5 text-[11.5px] font-semibold text-[#155d8d] hover:underline" onClick={() => setAll(!all)}>
        {all ? "Show fewer" : `Show all ${rows.length}`}</button>}
    </div>
  );
}
