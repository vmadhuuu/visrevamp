import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState, useId, useRef, type MouseEvent as ReactMouseEvent, type ReactNode } from "react";
import { arc, brush, line, pointer, select, zoom, zoomIdentity, type ZoomBehavior, type ZoomTransform } from "d3";
import { Blend, Minus, Plus, RotateCcw, Flag } from "lucide-react";
import { useGovernance, type Refinement } from "../../../governance/context";
import { conventionOf, conventionShort, intentOf } from "../../../governance/convention";
import { activeArtifacts } from "../../../governance/activeArtifact";
import { describeDecision, labelKey } from "../../../governance/decisionForm";
import { groupCount, groupingByKey, groupingOptions, groupOf, workingIsAi, evidenceRows } from "../../../governance/model";
import { OUTCOME, OUTCOME_ORDER } from "../../../governance/outcomeStatus";
import { governanceKey } from "../../../governance/useReferenceGovernance";
import { useSourceNames } from "../../../governance/vocabulary";
import { contextParts } from "../../../governance/medium";
import { referencePlanApi } from "../../../services/referencePlanApi";
import { cx } from "../../../styles/boundaryUi";
import type { AnnotationCase, DecisionDraft, PlanOccurrence, RepairPlan, OutcomeStatus, PlanBlock, PlanOutcome, PlanCase, Challenge, ChallengeKind, ChallengeSuggestions, Expectation, VerificationQuestion } from "../../../types";
import { useVerificationQuestions, verificationEnabled, contextGroups, type Point, contextSeed, overlayItems, proposedEntityItems, appliesIn, compareOutcomes, overlayOutcomes, targetLegend, type OverlayOutcome, CAPTION_HEIGHT, consequenceLayout, fitTransform, type ContextSeed, type OverlayItem, type OutcomeDiff, type OverlapPart, type OverlayTarget, OVERLAP_PARTS, entityDistribution, groupSummary, overlapParts, petalDistribution, effectiveTargetKey, entityGroupOf, originBands, OTHER_TARGET, refinementMarks, markRole, conditionPhrase, type RefinementMark, CHANGE, CHANGE_ORDER, CHALLENGED, TIER, type ChangeTier, contextDistance, plainOutcome } from "./consequenceModel";
import { WhyNoRepairs } from "../../../components/common";
import { ChallengeWorkspace, HistoryStrip, MarkSwatch, OccurrenceCard, Reticle, RippleOverview, SelectionList } from "./RefinementWorkspace";
import { REVIEW_REASON, selectReviewSuggestions, wordingNeighbours, type Neighbours, type ReviewKind } from "./reviewSuggestions";
import { CategoryIcon, ConsequenceSummary, type ColumnStyle, type MatrixRow, type OutcomeColumn, type SummaryCategory } from "./ConsequenceSummary";
import { RepairFlow } from "./RepairFlow";
import { ChallengeStarter, DrawerShell, type Adopting } from "./ChallengeDrawer";
import { concernLabel } from "./drawerUi";
import type { FlowColumn, FlowItem, FlowStep } from "./flowModel";

/** The flow's outcome column: what the shown plan does with an occurrence (exact planner outcomes; never a score). */
const FLOW_OUTCOME = {
  changed: { label: "Repair", color: OUTCOME.changed.color, help: "The plan replaces the current entity" },
  already: { label: "Already the target", color: "#94a3b8", help: "The convention applies and the occurrence already has its target" },
  held: { label: "Held back", color: "#7c3aed", help: "The convention applies, but the reading in context is uncertain or a check failed: no repair is proposed" },
  outside: { label: "Does not apply", color: "#cbd5e1", help: "Outside the convention: its condition, or its meaning in context, is not met" },
  none: { label: "No decision", color: "#cbd5e1", help: "No decision or convention applies under this plan" },
  blocked: { label: "Blocked", color: OUTCOME.blocked.color, help: OUTCOME.blocked.help },
  conflicting: { label: "Conflict", color: OUTCOME.conflicting.color, help: OUTCOME.conflicting.help },
  unresolved: { label: "Unresolved", color: OUTCOME.unresolved.color, help: OUTCOME.unresolved.help },
} as const;
/** Context groups by size; entities by size; outcomes beside the entities that feed them; results beside their outcomes. */
const FLOW_COLUMNS: FlowColumn[] = [
  { cap: 7, folded: "groups", order: "size" },
  { cap: 7, folded: "other entities", order: "size" },
  { cap: Infinity, folded: "other outcomes", order: "flow" },
  { cap: 7, folded: "other entities", order: "flow" },
];
import { useStableLayoutSize, useSvgSize } from "../../../hooks/useSvgSize";
import { evidencePath, hoverFocus, selection } from "../../../styles/semanticColors";
import { BADGE_GAP, GRID, INK, INK_2, MUTED, NAME_LINE, SURFACE, leanFill, leanInk, leanText, pathDistance } from "../petalGraph";
import { unitOf } from "../../../governance/medium";
import { challengeable } from "../../../governance/interpretation";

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

/**
 * View 4 in Consequences mode, for a bridged reference-planner region. Candidate A is the saved
 * plan, or a draft the reviewer pinned; candidate B is the draft being edited in View 3 (or the
 * saved plan). Both come from POST /preview, which never writes; nothing here saves, decides,
 * applies or touches the working boundary. Positions are computed without either plan (and
 * without the selection), so they stay put when switching candidates or selecting a mention.
 */
/** The strip's words: what an outcome or a change means for the annotations, in plain terms. */
const OUTCOME_WORDS: Record<string, string> = { changed: "would change", retained: "stay as they are", blocked: "held back", conflicting: "in conflict", unresolved: "unresolved" };
function impactWords(kind: string, n: number, repairs: boolean) {
  const s = n === 1 ? "" : "s";
  if (kind === "leaves") return `repair${s} prevented`;
  if (kind === "enters") return `new repair${s}`;
  if (kind === "retargeted") return `repaired differently`;
  if (kind === "unscoped") return repairs ? "more outside scope" : "outside scope, no repair changes";
  return `status change${s} only`;
}

/** The strip's icon for an outcome: exactly the mark the field draws for it. A repair is the current entity's core inside
 * a ring of the proposed entity (`core`, `ring`: the most common pair); held back or unresolved a dashed ring; stays a faint ring. */
function OutcomeRing({ status, core = "#9aa3ad", ring }: { status: OutcomeStatus; core?: string; ring?: string }) {
  return <svg width="12" height="12" aria-hidden="true" className="shrink-0">
    {status === "changed" ? <circle cx="6" cy="6" r="4.4" fill="#fff" stroke={ring ?? INK_2} strokeWidth="2.2" />
      : status === "retained" ? <circle cx="6" cy="6" r="4.4" fill="#fff" stroke={NEUTRAL_RING} strokeWidth="1" />
      : <circle cx="6" cy="6" r="4.4" fill="#fff" stroke={OUTCOME[status].color} strokeWidth="1.2" strokeDasharray="1.8 1.4" />}
    <circle cx="6" cy="6" r="2.4" fill={core} stroke={core === "#ffffff" ? MUTED : "none"} strokeWidth=".7" />
  </svg>;
}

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
  // A compiled proposal on its own is compared with what the annotations are now: A "Now" (the saved plan, i.e.
  // the current annotations and any saved decisions), B "Proposed". Switching A → B moves nothing in Context mode
  // and regroups each occurrence to its proposed entity in Proposed-entity mode.
  const proposalOnly = Boolean(compiled && !taught && !steering && !pinned && !governance?.previewing);
  const comparing = steering || proposalOnly || Boolean(pinned || governance?.previewing || taught);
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
      const a = caseId ? outcomesA.get(caseId) ?? null : null, b = caseId ? outcomesB.get(caseId) ?? null : null;
      const name = (key: string | null) => targets.get(key ?? "")?.text ?? "no label";
      return caseId ? [{ caseId, occurrenceId: diff.occurrence_id, a, b,
        change: "status" as const, why: `${diff.changes.join(", ").replaceAll("_", " ")}: ${diff.because.join("; ")}`,
        plain: `A ${plainOutcome(a, name)} · B ${plainOutcome(b, name)}` }] : [];
    });
    return comparing ? compareOutcomes(outcomesA, outcomesB, (key) => targets.get(key ?? "")?.text ?? "no label") : [];
  }, [refinedDiffs, caseIdOf, comparing, outcomesA, outcomesB, targets]);
  const [focus, setFocus] = useState<Focus | null>(null);
  // The selected occurrences (workspace case ids; stable, never positions).
  const [selection, setSelection] = useState<string[]>([]);
  // The counterexample session: what is challenged and how, the recorded challenge, and its what-if
  // history (only previews the backend computed for it). Scoped to one challenge; never authorized here.
  const [session, setSession] = useState<{ occurrenceIds: string[]; kind: ChallengeKind; key: number } | null>(null);
  const [challenge, setChallenge] = useState<Challenge | null>(null);
  const [suggested, setSuggested] = useState<ChallengeSuggestions | null>(null);
  const [recordError, setRecordError] = useState("");
  // The session a recording belongs to: a late answer for a closed session is dropped.
  const sessionKey = useRef(0);
  const [history, setHistory] = useState<Refinement[]>([]);
  const [reviewing, setReviewing] = useState(false);
  const [reviewError, setReviewError] = useState("");
  // Occurrences challenged during this visit: review suggestions treat them as inspected.
  const [checked, setChecked] = useState<string[]>([]);
  // Review suggestions (decision 297): shown or dismissed, the one being looked at, and the occurrences opened so far.
  const [suggesting, setSuggesting] = useState(true);
  const [activeSuggestion, setActiveSuggestion] = useState<string | null>(null);
  // Occurrence ids the reviewer opened in the drawer during this visit.
  const [visited, setVisited] = useState<string[]>([]);
  // The field's hit test for overlays (a function in state: wrap it so React does not call it).
  // A new compilation is a new baseline: the selection, the challenge and its history no longer refer to it.
  const compiledId = governance?.compiled?.id;
  useEffect(() => { sessionKey.current = 0; setSession(null); setChallenge(null); setSuggested(null); setHistory([]); setSelection([]); setFocus(null); setActiveSuggestion(null); setSuggesting(true); }, [compiledId]);
  // A newly shown refinement opens as B; A stays the unchanged reference.
  const refinementIdentity = refinement?.challenge.id ?? null;
  useEffect(() => { if (refinementIdentity) setShowing("B"); }, [refinementIdentity]);
  const highlightIds = governance?.highlight?.ids;
  const emphasis = useMemo(() => (highlightIds ? new Set(highlightIds.flatMap((id) => caseIdOf(id) ?? [])) : null), [highlightIds, caseIdOf]);
  const shown = showing === "A" ? outcomesA : outcomesB;
  const shownPlan = showing === "A" ? planA : planB;
  const involved = idsOf(shownPlan);
  // Nothing proposed and no convention compiled: the field shows context and current labels only. A compiled
  // reading that proposes no repair is still a plan (every occurrence keeps its link), not "no convention".
  const structure = !comparing && !compiled && involved.size === 0;
  const targetGrouping = layoutMode === "entity" && !structure;
  // Proposed entity while A and B are compared: each petal also shows where its occurrences go under the other candidate.
  const other = comparing ? (showing === "A" ? outcomesB : outcomesA) : undefined;
  const otherName = showing === "A" ? "B" : "A";
  const items = useMemo(() => targetGrouping ? proposedEntityItems(contextItems, shown, targets, other) : contextItems, [targetGrouping, contextItems, shown, targets, other]);
  const contextGroupOf = useMemo(() => new Map(contextItems.map((item) => [item.caseId, item.group])), [contextItems]);
  // What the shown refinement does to each occurrence: the backend's exact diffs and the challenge's own ids.
  const marks = useMemo(() => (refinement?.preview.diffs ? refinementMarks(refinement.preview.diffs, refinement.challenge.occurrence_ids) : null), [refinement]);
  const sessionIds = session?.occurrenceIds;
  const fieldMarks = useMemo(() => {
    const byCase = new Map<string, RefinementMark>();
    for (const [id, mark] of marks ?? []) { const caseId = caseIdOf(id); if (caseId) byCase.set(caseId, mark); }
    for (const id of sessionIds ?? []) { const caseId = caseIdOf(id); if (caseId) byCase.set(caseId, { challenged: true, change: byCase.get(caseId)?.change ?? null }); }
    return byCase.size ? byCase : null;
  }, [marks, sessionIds, caseIdOf]);
  // A condition (scope restriction) names why the others are reached; shown on the field beside the challenged occurrence.
  const condition = refinement?.option.kind === "scope_restriction" && refinement.option.predicate ? `B · not when ${conditionPhrase(refinement.option.predicate)}`
    : refinement?.option.kind === "exception" ? "B · an exception for this occurrence only" : null;
  // Adopting a previewed draft from the drawer, then challenging it (see adoptAndChallenge below).
  const queryClient = useQueryClient();
  const compilerInfo = useQuery({ queryKey: ["reference-plan", "compiler", caseId], queryFn: () => referencePlanApi.compilerStatus(caseId), staleTime: Infinity, enabled: Boolean(caseId && taught) });
  const [adopting, setAdopting] = useState<Adopting | null>(null);
  const pendingChallenge = useRef<{ ids: string[]; kind: ChallengeKind; feedback: string; compilationId: string; expectation: Expectation | null } | null>(null);
  const startPending = useRef<(() => void) | null>(null);
  const shownCompilation = compiled && !taught ? compiled.id : null;
  useEffect(() => { startPending.current?.(); }, [shownCompilation]);

  // ── Review suggestions (decision 297): up to three occurrences worth a look before authorizing, from computed
  // outcomes, the field's context groups, label-blind similarity and the reviewer's own history. Never a judgment.
  const neighbourQuery = useQuery({ queryKey: ["reference-plan", "context-neighbours", caseId], queryFn: () => referencePlanApi.contextNeighbours(caseId), staleTime: Infinity, enabled: Boolean(caseId && compiled), retry: false });
  const examplesQuery = useQuery({ queryKey: [...governanceKey(caseId), "interpretations", compiled?.convention_id ?? ""], queryFn: () => referencePlanApi.interpretations(compiled!.convention_id),
    enabled: Boolean(compiled && !taught), staleTime: 30_000 });
  // What the reviewer has opened counts as inspected from the next plan or refinement on, so markers never jump while they look.
  const refinementKey = refinement ? `${refinement.challenge.id}:${refinement.action.kind}:${(refinement.option.extra ?? []).join(",")}` : "";
  const reviewEpoch = `${compiled?.id ?? ""}|${refinementKey}|${session?.key ?? ""}`;
  const visitedNow = useRef<string[]>([]);
  visitedNow.current = visited;
  // eslint-disable-next-line react-hooks/exhaustive-deps -- frozen per plan, refinement and challenge
  const inspectedAt = useMemo(() => [...visitedNow.current], [reviewEpoch]);
  const reviewSet = useMemo(() => {
    if (!caseData || !compiled || compiled.case_id !== caseId || neighbourQuery.isLoading) return null;
    const proposal = steering ? outcomesA : outcomesB;
    const assessed = new Map(compiled.assessments.map((a) => [a.occurrence_id, a]));
    const occurrences = contextItems.map((item) => {
      const outcome = proposal.get(item.caseId), a = assessed.get(item.occurrenceId);
      return { id: item.occurrenceId, group: item.group, repair: outcome?.status === "changed",
        outcome: [outcome?.status ?? "none", outcome?.status === "changed" ? outcome.proposedKey ?? "" : "", a?.applicability.status ?? "", a?.contextual?.status ?? ""].join("|") };
    });
    const fromMap = neighbourQuery.data?.basis === "minilm" && neighbourQuery.data.neighbours;
    const neighbours: Neighbours = fromMap ? new Map(Object.entries(fromMap))
      : wordingNeighbours(new Map(caseData.occurrences.map((o) => { const parts = contextParts(o); return [o.id, `${parts.before} ${o.surface} ${parts.after}`]; })), contextDistance);
    const confirmed = [...(compiled.examples ?? []).filter((e) => e.judgment !== "unsure").map((e) => e.occurrence_id),
      ...(examplesQuery.data?.find((i) => i.id === compiled.interpretation_id)?.examples ?? []).filter((e) => e.judgment !== "unsure").map((e) => e.occurrence_id)];
    const changed = marks ? [...marks].flatMap(([id, mark]) => (mark.change && !mark.challenged ? [{ id, tier: CHANGE[mark.change].tier }] : [])) : [];
    const suggestions = selectReviewSuggestions({ occurrences, neighbours, changed, confirmed,
      challenged: [...(session?.occurrenceIds ?? []), ...(refinement?.challenge.occurrence_ids ?? [])],
      inspected: [...inspectedAt, ...checked] });
    return { suggestions, basis: fromMap ? "MiniLM context similarity" : `shared wording (${neighbourQuery.data?.reason ?? "no embeddings for this dataset"})` };
  }, [caseData, compiled, caseId, neighbourQuery.isLoading, neighbourQuery.data, examplesQuery.data, steering, outcomesA, outcomesB, contextItems, marks, session, refinement, inspectedAt, checked]);

  if (!governance) return null;
  if (!caseData) return <div role="status" className="grid place-items-center p-4 text-[11px] text-slate-500">Loading the reference plan…</div>;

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
  const labelA = refinement ? `A · ${artifactText(artifacts!.baseline!)}` : pinned ? `Pinned draft: ${describeDecision(pinned, caseData)}` : proposalOnly ? `Current annotations · ${savedLabel}` : savedLabel;
  const labelB = refinement ? `B · ${artifactText(artifacts!.primary)}: ${refinement.action.description}`
    : governance.previewing && governance.draft ? `Draft: ${describeDecision(governance.draft, caseData)}` : compiled ? compiledLabel : savedLabel;
  const shortShown = structure ? "Current annotations" : compiled ? `Proposed repairs${compiled.summary.proposed_changes ? "" : " · none"}` : "Saved decisions";
  const savedIds = new Set(governance.decisions.filter((decision) => decision.status === "active").map((decision) => decision.id));
  const unsaved = new Set([...involved].filter((id) => !savedIds.has(id)));
  const shownDraft = showing === "A" ? pinned : governance.previewing ? governance.draft : null;
  const hub: Hub = {
    letter: comparing ? showing : structure ? "Now" : "Plan",
    title: showing === "A" ? labelA : labelB,
    detail: unsaved.size && shownDraft ? describeDecision(shownDraft, caseData).split(" · ")[0] : structure ? "no decision" : `${active} saved`,
  };
  // Applicability (A/B only): where each candidate's own decisions apply, from the planner's exact scope membership.
  const ownOf = (plan: RepairPlan | undefined, unsavedOnly: boolean) => Object.keys(plan?.decisions ?? {}).filter((id) => (unsavedOnly ? !savedIds.has(id) : savedIds.has(id)));
  const appliesA = comparing ? appliesIn(planA, ownOf(planA, Boolean(pinned)), caseIdOf) : null;
  const appliesB = comparing ? appliesIn(planB, ownOf(planB, true), caseIdOf) : null;
  const applicability: Applicability | undefined = !comparing ? undefined : appliesA && appliesB
    ? { a: appliesA, b: appliesB, aLabel: labelA, bLabel: labelB }
    : { unavailable: "Where A and B apply is not shown: this planner response has no scope membership." };
  const options = groupingOptions(caseData);
  const groups = new Set(items.map((item) => item.group)).size;
  const petalNote = targetGrouping
    ? `${groups} groups by effective proposed entity or unresolved status; these petals do not represent context similarity`
    : chosen === CONTEXT
    ? `${groups} context groups from ${context?.source === "map" ? "the MiniLM context map" : "shared wording"}${petalsBy ? "" : ` (${shared?.label.toLowerCase() ?? "metadata"} cannot separate these mentions)`}; not evidence of correctness`
    : `${groups} ${groupingLabel.toLowerCase()} groups, label-free`;
  const petalOf = new Map(items.map((item) => [item.caseId, item.groupLabel]));
  const contextPetalOf = new Map(contextItems.map((item) => [item.caseId, item.groupLabel]));
  const assessments = new Map((compiled?.assessments ?? []).map((a) => [a.occurrence_id, a]));
  const working = `${names(caseData.working_reference)}${workingIsAi(caseData) ? ", AI" : ""}`;

  /** Select occurrences (Shift extends): highlighted across views; the panel describes exactly them. */
  const choose = (caseIds: string[], label: string) => {
    setSelection(caseIds); setFocus(null);
    governance.setHighlight(caseIds.length ? { label, ids: caseIds.flatMap((id) => occurrenceOfCase.get(id) ?? []) } : null);
  };
  const inspectGroup = (key: string, label: string, caseIds: string[], extend = false, open = false) => {
    if (extend && selection.length) { choose([...new Set([...selection, ...caseIds])], "selected in View 4"); return; }
    const ids = caseIds.flatMap((id) => occurrenceOfCase.get(id) ?? []);
    const name = `${targetGrouping ? "Proposed entity" : groupingLabel}: ${label}`;
    // Clicking the focused petal again releases it.
    if (governance.highlight?.label === name) { governance.setHighlight(null); setFocus(null); setSelection([]); return; }
    governance.setHighlight({ label: name, ids });
    if (ids[0]) governance.selectOccurrence(ids[0]);
    setFocus({ kind: "petal", key, title: label, caseIds, open });
    setSelection([]);
  };
  const selectMention = (id: string, extend = false) => {
    if (extend) { choose(selection.includes(id) ? selection.filter((item) => item !== id) : [...selection, id], "selected in View 4"); return; }
    setFocus(null); setSelection([id]); onCaseSelect(id);
    const occurrence = occurrenceOfCase.get(id);
    if (occurrence && !visited.includes(occurrence)) setVisited((now) => [...now, occurrence]);
    // Opening a suggested glyph opens its suggestion (a contrast shows its partner); any other id matches no suggestion.
    setActiveSuggestion(id);
  };
  /** A review suggestion opens its occurrence like any click; a contrast also shows its partner while it is selected. */
  const openSuggestion = (id: string) => { selectMention(id); setActiveSuggestion(id); };
  const selectOccurrence = (occurrenceId: string) => { const caseId = caseIdOf(occurrenceId); if (caseId) selectMention(caseId); };
  const clearSelection = () => { setSelection([]); setFocus(null); if (governance.highlight) governance.setHighlight(null); };
  const highlightCases = (label: string, caseIds: string[]) => {
    if (governance.highlight?.label === label) { governance.setHighlight(null); return; }
    governance.setHighlight({ label, ids: caseIds.flatMap((id) => occurrenceOfCase.get(id) ?? []) });
  };
  const inspectEvidence = (caseId: string) => { const occurrence = occurrenceOfCase.get(caseId); if (occurrence) governance.requestFocus("evidence", occurrence); };
  /** The reviewer's click records the challenge (its kind is the button they chose), once; the backend then suggests refinements. */
  const beginChallenge = (occurrenceIds: string[], kind: ChallengeKind, feedback = "", expectation: Expectation | null = null) => {
    if (!compiled || taught || !occurrenceIds.length) return;
    governance.setRefinement(null);
    const key = Date.now();
    sessionKey.current = key;
    setHistory([]); setChallenge(null); setSuggested(null); setRecordError(""); setReviewError("");
    setSession({ occurrenceIds, kind, key });
    setChecked((now) => [...new Set([...now, ...occurrenceIds])]);
    setSelection([]); setFocus(null);
    if (governance.highlight) governance.setHighlight(null);
    void (async () => {
      try {
        // Decision 309: what the reviewer says should happen travels with the challenge (recorded with its provenance).
        const made = await referencePlanApi.challenge(compiled.interpretation_id, { kind, occurrence_ids: occurrenceIds, feedback, compilation_id: compiled.id,
          ...(expectation ? { expected_action: expectation.expected_action, ...(expectation.expected ? { expected: expectation.expected } : {}) } : {}) });
        if (sessionKey.current !== key) return;
        setChallenge(made);
        const options = await referencePlanApi.challengeSuggestions(made.id);
        if (sessionKey.current === key) setSuggested(options);
      } catch (failure) {
        if (sessionKey.current === key) setRecordError(failure instanceof Error ? failure.message : String(failure));
      }
    })();
  };
  // A draft previewed from View 3's builder can be adopted here, then challenged: the same three governed steps as View 3
  // (authorize the text with the reviewer's reason, approve the reading they previewed, compile it), then the challenge
  // opens on the same occurrences once the compiled proposal is shown. Compiling reuses the preview's judgments.
  const adoptable = Boolean(taught && compiled && governance.draftSource?.previewId === compiled.id);
  const adoptAndChallenge = async (ids: string[], kind: ChallengeKind, feedback: string, reason: string, expectation: Expectation | null = null) => {
    const source = governance.draftSource;
    if (!source || !compiled || source.previewId !== compiled.id || !ids.length) return;
    const contextualRun = Boolean(compilerInfo.data?.contextual?.available);
    let authorized = false;
    setAdopting({ ids, kind, feedback, expectation, step: "Authorizing the convention…", error: "" });
    try {
      const made = await referencePlanApi.authorizeDraft(compiled.case_id, { convention: source.convention, body: source.body, examples: source.examples, reason, suggestion_id: source.suggestionId });
      authorized = true;
      source.onAdopted(made.convention);
      setAdopting((now) => now && { ...now, step: "Approving the reading you previewed…" });
      await referencePlanApi.approveInterpretation(made.interpretation.id, { expected_version: made.interpretation.version, reason });
      setAdopting((now) => now && { ...now, step: "Computing its repairs…" });
      const result = contextualRun ? await referencePlanApi.compile(made.interpretation.id, true) : await referencePlanApi.compile(made.interpretation.id);
      pendingChallenge.current = { ids, kind, feedback, compilationId: result.id, expectation };
      setAdopting((now) => now && { ...now, step: "Opening the challenge…" });
      governance.setCompiled(result);
      void queryClient.invalidateQueries({ queryKey: governanceKey(result.case_id) });
    } catch (failure) {
      const message = failure instanceof Error ? failure.message : String(failure);
      setAdopting((now) => now && { ...now, error: authorized ? `The convention is authorized, but its reading was not approved and compiled: ${message}. Continue in View 3.` : `Not adopted: ${message}` });
    }
  };
  // Called by the effect above once the adopted proposal is the one shown (after the reset on a new compilation):
  // opens the challenge on the occurrences that can still be challenged there.
  startPending.current = () => {
    const pending = pendingChallenge.current;
    if (!pending || shownCompilation !== pending.compilationId) return;
    pendingChallenge.current = null;
    const open = pending.ids.filter((id) => challengeable(assessments.get(id)));
    if (open.length) { setAdopting(null); beginChallenge(open, pending.kind, pending.feedback, pending.expectation); }
    else setAdopting((now) => now && { ...now, error: "Adopted, but none of these is in the convention's scope any more, so there is nothing to challenge." });
  };
  const endSession = () => { sessionKey.current = 0; setSession(null); setChallenge(null); setSuggested(null); setHistory([]); setReviewError(""); governance.setRefinement(null); };
  const previewed = (snapshot: Refinement) => { setHistory((now) => [...now, snapshot]); governance.setRefinement(snapshot); setSelection([]); setFocus(null); };
  const restore = (snapshot: Refinement | null) => { governance.setRefinement(snapshot); setSelection([]); setFocus(null); };
  /** Hand the shown preview to View 3 for authorization: recorded on the challenge as a draft, never authorized here. */
  const review = async () => {
    const shownSnapshot = governance.refinement;
    if (!shownSnapshot?.preview.complete || !challenge) return;
    setReviewing(true); setReviewError("");
    try {
      const drafted = await referencePlanApi.draftChallengeAction(challenge.id, { expected_version: challenge.version, action: shownSnapshot.action, preview: shownSnapshot.preview.summary ?? null });
      setChallenge(drafted);
      const next = { ...shownSnapshot, challenge: drafted, review: true };
      setHistory((now) => now.map((item) => (item.preview === shownSnapshot.preview ? next : item)));
      governance.setRefinement(next);
      governance.requestFocus("decision", drafted.occurrence_ids[0]);
    } catch (failure) {
      setReviewError(failure instanceof Error ? failure.message : String(failure));
    } finally {
      setReviewing(false);
    }
  };

  // The boundary line: which occurrences B changes (refinement), or how A and B differ, or the planner's counts.
  const counts = shownPlan?.counts;
  // The strip's repair icon uses the field's most common repair (current core → proposed ring), so the legend is the mark.
  const commonChange = (() => {
    const pairs = new Map<string, number>();
    for (const outcome of shown.values()) if (outcome.status === "changed") { const key = `${outcome.currentKey}|${outcome.proposedKey}`; pairs.set(key, (pairs.get(key) ?? 0) + 1); }
    const top = [...pairs.entries()].sort((a, b) => b[1] - a[1])[0]?.[0];
    if (!top) return {};
    const [from, to] = top.split("|");
    const color = (key: string) => { const item = targets.get(key); return item?.kind === "entity" ? item.color : "#ffffff"; };
    return { core: color(from), ring: color(to) === "#ffffff" ? INK_2 : color(to) };
  })();
  const statusLabel = (status: string) => `${status} (View 4)`;
  const markedCases = (test: (mark: RefinementMark) => boolean) => [...(fieldMarks ?? [])].filter(([, mark]) => test(mark)).map(([id]) => id);
  const challengedCases = markedCases((mark) => mark.challenged);
  const tierCases = (tier: ChangeTier) => markedCases((mark) => Boolean(mark.change && CHANGE[mark.change].tier === tier));
  const changedCount = markedCases((mark) => Boolean(mark.change)).length;
  const evidenceOf = new Map((refinement?.option.evidence ?? []).map((e) => [e.occurrence_id, e]));
  const diffByCase = new Map((refinement?.preview.diffs ?? []).flatMap((diff) => { const caseId = caseIdOf(diff.occurrence_id); return caseId ? [[caseId, diff] as const] : []; }));
  // ── The linked summary (task panel): occurrence-level, from the planner's A/B outcomes, or from the
  // refinement's exact what-if diffs. Every count below is a set of occurrence ids; none is a score.
  const refining = Boolean(fieldMarks && refinement?.preview.complete);
  const summaryCategories: SummaryCategory[] = refining
    ? [...CHANGE_ORDER.map((kind) => ({ key: kind, label: CHANGE[kind].plural, color: CHANGE[kind].color, ring: (CHANGE[kind].tier === "repair" ? "solid" : "dashed") as SummaryCategory["ring"], help: CHANGE[kind].help })),
      { key: "unchanged", label: "unchanged", color: "#94a3b8", ring: "faded", help: "B does not change it" }]
    : OUTCOME_ORDER.map((status) => ({ key: status, label: OUTCOME_WORDS[status], color: OUTCOME[status].color,
      ring: (status === "retained" ? "faded" : status === "changed" ? "solid" : "dashed") as SummaryCategory["ring"], help: OUTCOME[status].help }));
  const categoryOf = (caseId: string) => refining ? (fieldMarks?.get(caseId)?.change ?? "unchanged") : (shown.get(caseId)?.status ?? "unresolved");
  // Entity assignments before and after (shown per affected mention): A → B when two candidates (or a
  // refinement) are compared; else the current annotation → the shown planner result.
  const before = (caseId: string) => comparing || refining ? entityGroupOf(outcomesA.get(caseId), targets)
    : (() => { const key = shown.get(caseId)?.currentKey; return key ? { group: `target:${key}`, label: targets.get(key)?.kind === "nil" ? "NIL · no entity" : targets.get(key)?.text ?? key } : { group: "status:none", label: "no annotation" }; })();
  const after = (caseId: string) => entityGroupOf((comparing || refining ? outcomesB : shown).get(caseId), targets);
  const shortLabel = (label: string) => label.replace(/ \(Q\d+\)$/, "").replace(/ · no entity$/, "");
  // The Context × Outcome matrix. Columns are mutually exclusive, per occurrence:
  // - under a refinement, the backend's exact what-if diff: a repair change (added, withdrawn,
  //   retargeted) or a scope-only change; otherwise unchanged;
  // - otherwise A → B (or now → proposed): a repair change when the resulting annotation differs, scope
  //   only when the annotation stays but the outcome differs (held back, conflict, unresolved), else unchanged.
  const resulting = (outcome: OverlayOutcome) => (outcome.status === "changed" ? outcome.proposedKey : outcome.currentKey);
  const outcomeClass = (caseId: string): OutcomeColumn => {
    if (refining) { const change = fieldMarks?.get(caseId)?.change; return change ? (CHANGE[change].tier === "repair" ? "repair" : "scope") : "unchanged"; }
    const b = (comparing ? outcomesB : shown).get(caseId);
    if (!b) return "unchanged";
    const a = comparing ? outcomesA.get(caseId) : undefined;
    const annotation = a ? resulting(a) : b.currentKey, status = a ? a.status : "retained";
    return resulting(b) !== annotation ? "repair" : b.status !== status ? "scope" : "unchanged";
  };
  const matrixColumns: ColumnStyle = {
    repair: { label: "Repair change", color: refining ? CHANGE.leaves.color : OUTCOME.changed.color,
      help: refining ? "The refinement adds, withdraws or retargets a repair here (solid ring on the field)" : "The annotation would change" },
    scope: { label: "Scope only", color: CHANGE.unscoped.color,
      help: refining ? "The convention's reach changes here, but no annotation changes (dashed ring)" : "The annotation stays, but the outcome changes (held back, conflict or unresolved)" },
    unchanged: { label: "Unchanged", color: "#94a3b8", help: "Neither the annotation nor the outcome changes" },
  };
  // Rows: the currently selected grouping from the shared adapter, unfolded (petals may fold small groups;
  // the matrix never does), keyed by the group's value so distinct documents with one title stay apart.
  const matrixLabel = context ? "Context group" : groupingLabel;
  const matrixKey = context ? "context" : grouping?.key;
  const rowOf = (caseId: string) => {
    const occurrence = occurrenceById.get(occurrenceOfCase.get(caseId) ?? "");
    if (!occurrence) return { value: "(none)", label: "(none)" };
    return context ? (context.groupOf.get(occurrence.id) ?? { value: "(none)", label: "(none)" }) : groupOf(grouping!, occurrence);
  };
  const matrixRows = (ids: string[]): MatrixRow[] => {
    const rows = new Map<string, MatrixRow>();
    for (const id of ids) {
      const { value, label } = rowOf(id);
      const row = rows.get(value) ?? { key: value, label, cells: { repair: [], scope: [], unchanged: [] } };
      row.cells[outcomeClass(id)].push(id);
      rows.set(value, row);
    }
    const list = [...rows.values()];
    const labels = new Map<string, number>();
    for (const row of list) labels.set(row.label, (labels.get(row.label) ?? 0) + 1);
    for (const row of list) if ((labels.get(row.label) ?? 0) > 1) row.label = `${row.label} · ${row.key.split(":").pop()}`;
    const size = (row: MatrixRow) => row.cells.repair.length + row.cells.scope.length + row.cells.unchanged.length;
    return list.sort((x, y) => size(y) - size(x) || x.label.localeCompare(y.label));
  };
  // The context-to-entity repair flow: each occurrence from its source group (the same grouping and labels as the
  // matrix rows) to its effective entity under the shown plan, with its A/B change class (outcomeClass, exact).
  const sourceOf = (() => {
    const all = matrixRows(contextItems.map((item) => item.caseId));
    const out = new Map<string, { key: string; label: string }>();
    for (const row of all) for (const id of [...row.cells.repair, ...row.cells.scope, ...row.cells.unchanged]) out.set(id, { key: row.key, label: row.label });
    return out;
  })();
  // Each occurrence's path: context group → current entity → what the shown plan does → the entity it ends with
  // (only the first two before anything is proposed). The outcome is the planner's; when the shown plan is the compiled
  // proposal, a kept occurrence also says why (already the target, held back in context, outside the convention).
  const compiledShown = Boolean(compiled && (shownPlan === compiled.plan || (steering && showing === "A")));
  const entityStep = (key: string): FlowStep => {
    const entity = targets.get(key);
    return { key: `target:${key}`, label: entity?.kind === "nil" ? "NIL · no entity" : entity?.text ?? key, color: entity?.kind === "entity" ? entity.color : "#ffffff", hollow: entity?.kind !== "entity" };
  };
  const outcomeStep = (outcome: OverlayOutcome | undefined): FlowStep => {
    const kind = (() => {
      if (!outcome) return "unresolved";
      if (outcome.status !== "retained") return outcome.status;
      const eligibility = compiledShown ? assessments.get(outcome.occurrenceId)?.eligibility.status : undefined;
      if (eligibility === "no_change") return "already";
      if (eligibility === "not_eligible" || eligibility === "needs_review") return "held";
      if (eligibility === "not_applicable") return "outside";
      return outcome.decidedBy.length ? "already" : "none";
    })() as keyof typeof FLOW_OUTCOME;
    return { key: `outcome:${kind}`, ...FLOW_OUTCOME[kind], hollow: false };
  };
  const flowItems = (ids: string[]): FlowItem[] => ids.flatMap((id) => {
    const source = sourceOf.get(id);
    if (!source) return [];
    const outcome = shown.get(id);
    const context: FlowStep = { key: source.key, label: source.label, color: "#94a3b8", hollow: false };
    const current = outcome ? entityStep(outcome.currentKey) : { key: "status:none", label: "no annotation", color: "#ffffff", hollow: true };
    if (structure) return [{ id, steps: [context, current], change: null }];
    const { group, label } = entityGroupOf(outcome, targets);
    const result = group.startsWith("target:") ? entityStep(group.slice(7)) : { key: group, label, color: "#d9a33a", hollow: true };
    const kind = outcomeClass(id);
    return [{ id, steps: [context, current, outcomeStep(outcome), result],
      change: kind === "repair" ? "entity" as const : kind === "scope" ? "scope" as const : null }];
  });
  const planName = proposalOnly ? (showing === "A" ? "now" : "proposed") : comparing ? showing : "the plan";
  const flowHeadings = structure ? [matrixLabel, "Current entity"] : [matrixLabel, "Current entity", `Outcome · ${planName}`, `Entity · ${planName}`];
  const repairFlow = (ids: string[], testId = "repair-flow") => {
    const flow = flowItems(ids);
    return <RepairFlow testId={testId} items={flow} headings={flowHeadings} columns={structure ? undefined : FLOW_COLUMNS} onHighlight={highlightCases} onClear={clearSelection}
      activeLabel={governance.highlight?.label} highlighted={emphasis ?? (selection.length ? new Set(selection) : null)} scopeIds={flow.filter((item) => item.change === "scope").map((item) => item.id)} />;
  };
  /** One affected mention: what it is, where it goes, its source context. Selecting it opens its card. */
  const mentionRow = (caseId: string) => {
    const occurrence = occurrenceById.get(occurrenceOfCase.get(caseId) ?? "");
    const category = summaryCategories.find((item) => item.key === categoryOf(caseId))!;
    const from = before(caseId), to = after(caseId);
    return <li key={caseId} data-case-id={caseId}>
      <button type="button" data-testid="summary-mention" className="grid w-full min-w-0 grid-cols-[auto_minmax(0,1fr)] items-start gap-x-2 rounded px-1 py-0.5 text-left hover:bg-slate-50" onClick={() => selectMention(caseId)}>
        <span className="mt-1"><CategoryIcon category={category} /></span>
        <span className="min-w-0">
          <span className="flex min-w-0 items-baseline gap-1.5 text-[12px]"><b className="shrink-0 text-slate-900">{surfaceOf(caseId)}</b>
            <span className="min-w-0 truncate text-slate-600">{shortLabel(from.label)}{from.group !== to.group && <> → <span className="font-medium text-slate-900">{shortLabel(to.label)}</span></>}</span>
            <span className="ml-auto shrink-0 text-[11px]" style={{ color: category.ring === "faded" ? "#94a3b8" : category.color }}>{category.label}</span></span>
          {occurrence && <span className="block truncate font-serif text-[11.5px] italic text-slate-500">…{contextParts(occurrence).before.slice(-60)} <b className="not-italic text-slate-800">{occurrence.surface}</b> {contextParts(occurrence).after.slice(0, 60)}…</span>}
        </span>
      </button>
    </li>;
  };
  const questions = verifying && governance.previewing && governance.draft ? (verification.data?.questions ?? []) : [];
  // The human intent being evaluated (screen readers and tests; View 3 shows it).
  const shownDecisions = [...involved].flatMap((id) => { const decision = saved.get(id) ?? (unsaved.has(id) ? shownDraft : null); return decision ? [decision] : []; });
  const intent = intentOf(shownDecisions, governance.conventions);

  // The task panel adapts: an occurrence or petal the reviewer picked, the challenge, what B changes, or the boundary.
  const selectedOccurrences = selection.flatMap((id) => occurrenceById.get(occurrenceOfCase.get(id) ?? "") ?? []);
  const sameAsChallenge = session && selectedOccurrences.length > 0 && selectedOccurrences.every((o) => session.occurrenceIds.includes(o.id));
  const card = (caseId: string, onBack?: () => void) => {
    const occurrence = occurrenceById.get(occurrenceOfCase.get(caseId) ?? "");
    if (!occurrence) return null;
    return <OccurrenceCard key={caseId} occurrence={occurrence} group={contextPetalOf.get(caseId) ?? ""} outcome={shown.get(caseId)} assessment={compiled && !taught ? assessments.get(occurrence.id) : undefined}
      targets={targets} structure={structure} mark={fieldMarks?.get(caseId) ?? null} diff={diffByCase.get(caseId)}
      matched={refinement?.option.predicate && evidenceOf.get(occurrence.id) ? { predicate: refinement.option.predicate, evidence: evidenceOf.get(occurrence.id)!, basis: refinement.option.basis } : null}
      onSource={() => inspectEvidence(caseId)} onBack={onBack} />;
  };
  // ── The drawer: the selected occurrence(s) and their challenge, or the open challenge and its what-ifs. ──
  const drawerSelection = sameAsChallenge ? [] : selection;
  const subject = adopting && !session ? adopting.ids.flatMap((id) => caseIdOf(id) ?? []) : drawerSelection;
  const subjectIds = subject.flatMap((id) => occurrenceOfCase.get(id) ?? []);
  const startable = subjectIds.filter((id) => challengeable(assessments.get(id)));
  const start: { mode: "challenge" | "adopt" | "unavailable"; note?: string } = adopting && !session ? { mode: "adopt" }
    : session ? { mode: "unavailable", note: "A challenge is open. Discard it to start another." }
    : structure ? { mode: "unavailable", note: "Nothing is proposed yet. Explore a convention from View 3 first." }
    : taught ? (adoptable ? { mode: "adopt" } : { mode: "unavailable", note: "Adopt this draft in View 3 to challenge it." })
    : !compiled ? { mode: "unavailable", note: "Adopt a convention in View 3 to challenge it." }
    : startable.length ? { mode: "challenge" } : { mode: "unavailable", note: "Outside the convention: nothing to challenge." };
  const starter = <ChallengeStarter key={`start:${subjectIds.join("|")}`} count={start.mode === "challenge" ? startable.length : subjectIds.length} mode={start.mode} note={start.note}
    adopting={adopting} onStart={(kind, feedback, expectation) => beginChallenge(startable, kind, feedback, expectation)}
    onAdopt={(kind, feedback, reason, expectation) => void adoptAndChallenge(subjectIds, kind, feedback, reason, expectation)} />;
  let drawerBody: ReactNode = null;
  let drawerFooter: ReactNode = null;
  let drawerTitle: ReactNode = <><Flag size={13} aria-hidden="true" style={{ color: CHALLENGED.color }} />{session ? "Occurrence" : "Challenge"}</>;
  let drawerAccessory: ReactNode = null;
  if (subject.length === 1) drawerBody = <div className="grid gap-3">{card(subject[0], session ? clearSelection : undefined)}{starter}</div>;
  else if (subject.length > 1) drawerBody = <div className="grid gap-3">
    <SelectionList occurrences={subject.flatMap((id) => occurrenceById.get(occurrenceOfCase.get(id) ?? "") ?? [])} assessments={assessments}
      groupOf={(id) => contextPetalOf.get(caseIdOf(id) ?? "") ?? ""} onPoint={selectOccurrence} />{starter}</div>;
  else if (session && compiled) {
    const surfaces = [...new Set(session.occurrenceIds.map((id) => occurrenceById.get(id)?.surface ?? id))];
    drawerTitle = <><Flag size={13} aria-hidden="true" className="shrink-0" style={{ color: CHALLENGED.color }} />
      <span className="min-w-0 truncate">{session.occurrenceIds.length === 1 ? `“${surfaces[0]}”` : `${session.occurrenceIds.length} occurrences`}</span>
      <span className="shrink-0 font-normal text-slate-400">{concernLabel(session.kind)}</span></>;
    drawerAccessory = <button type="button" data-testid="discard-challenge" onClick={endSession} title="Close this challenge and clear its previews (the challenge stays recorded)"
      className="h-6 shrink-0 rounded-[6px] px-2 text-[12px] font-medium text-slate-500 transition-colors hover:bg-black/[0.06] hover:text-slate-800">Discard</button>;
    drawerBody = <ChallengeWorkspace key={session.key} compiled={compiled} occurrenceIds={session.occurrenceIds} kind={session.kind} challenge={challenge} suggested={suggested} recordError={recordError}
      occurrenceOf={(id) => occurrenceById.get(id)} history={history} current={governance.refinement} onPreviewed={previewed} onSelect={restore}
      ripple={refinement && marks ? <RippleOverview refinement={refinement} marks={marks} groupOf={(id) => contextPetalOf.get(caseIdOf(id) ?? "") ?? ""} occurrenceOf={(id) => occurrenceById.get(id)}
        label={`B${history.findIndex((item) => item.preview === refinement.preview) + 1}`} onSelect={selectOccurrence} onHighlight={(label, ids) => governance.setHighlight({ label, ids })} /> : undefined} />;
    drawerFooter = <HistoryStrip history={history} current={governance.refinement} onSelect={restore} onReview={() => void review()} reviewing={reviewing} error={reviewError} />;
  }
  const drawerOpen = Boolean(drawerBody);
  const closeDrawer = () => { if (drawerSelection.length) clearSelection(); else if (adopting?.error) setAdopting(null); };
  const drawerClosable = drawerSelection.length > 0 || Boolean(adopting?.error && !session);

  // The task panel below the field: the overview (the repair flow), a petal the reviewer picked, or verification questions.
  let panel: ReactNode;
  if (focus?.kind === "petal") panel = <PetalInspector key={focus.key} focus={focus} caseData={caseData} occurrenceOf={(id) => occurrenceById.get(occurrenceOfCase.get(id) ?? "")}
    entity={focus.key.startsWith("target:") || focus.key.startsWith("status:")} contextOf={(id) => contextPetalOf.get(id) ?? ""} layoutMode={targetGrouping ? "entity" : "context"}
    other={other} otherName={otherName} onShowContext={() => setLayoutMode("context")}
    rows={matrixRows(focus.caseIds)} flow={structure ? undefined : repairFlow(focus.caseIds, "petal-flow")} columns={matrixColumns} matrixLabel={matrixLabel} matrixKey={matrixKey} activeLabel={governance.highlight?.label}
    mentionRow={mentionRow}
    targets={targets} names={names} shown={shown} structure={structure} surfaceOf={surfaceOf} onHighlight={highlightCases} onSelectMention={selectMention} onClose={clearSelection} />;
  else if (questions.length && governance.draftAnchor) panel = <VerificationQuestions questions={questions} anchor={governance.draftAnchor}
    surfaceOf={(id) => surfaceOf(caseIdOf(id) ?? id)} petalOf={(id) => petalOf.get(caseIdOf(id) ?? "") ?? ""} onSelect={selectOccurrence} onHighlight={(label, ids) => governance.setHighlight({ label, ids })} />;
  else {
    const all = contextItems.map((item) => item.caseId);
    const affected = all.filter((id) => outcomeClass(id) !== "unchanged");
    panel = <ConsequenceSummary key={`summary:${refining ? "refining" : comparing ? "ab" : "plan"}`} testId="boundary-overview" title={structure ? "Current annotations" : `${all.length} occurrences`}
      meta={structure ? "Write a convention in View 3 to see what it would repair" : compiled && affected.length > 0 && !refining ? (taught ? "click a repair that looks wrong to adopt this draft and challenge it" : "click a repair that looks wrong to challenge it") : undefined}
      header={comparing && !refining && !proposalOnly ? <span data-testid="overlay-diffs" className="shrink-0 text-[11.5px] text-slate-500">· {diffs.length} {diffs.length === 1 ? "occurrence differs" : "occurrences differ"} between A and B{diffs.length === 0 ? ". Nothing would change." : ""}</span> : undefined}
      rows={structure ? [] : matrixRows(all)} columns={matrixColumns} groupingLabel={matrixLabel} groupingKey={matrixKey}
      body={compiled && !structure && !refining && affected.length === 0 && compiled.summary.proposed_changes === 0 && (compiled.summary.why_no_repairs ?? []).length > 0
        ? <WhyNoRepairs testId="overlay-why-no-repairs" reasons={compiled.summary.why_no_repairs!} inScope={compiled.summary.applicability.in_scope ?? 0}
            onHighlight={(label, ids) => highlightCases(`${label} (View 4)`, ids.flatMap((id) => caseIdOf(id) ?? []))}
            next="Next: click an occurrence to read it in context and challenge it, or revise the convention in View 3." />
        : repairFlow(all)}
      onHighlight={highlightCases} activeLabel={governance.highlight?.label}
      inspectorLabel="Inspect affected mentions" inspectorCount={structure ? 0 : affected.length} inspector={<ul className="m-0 grid list-none gap-px p-0">{affected.map(mentionRow)}</ul>}
      empty={<p className="m-0 text-[12px] text-slate-500">Nothing changes.</p>} />;
  }

  // The suggestions as glyphs of this field (an id without a glyph is never shown).
  const proposed = steering ? outcomesA : outcomesB;
  const targetName = (key: string | null) => targets.get(key ?? "")?.text ?? "no label";
  const words = (text: string, n: number, end: boolean) => { const all = text.trim().split(/\s+/).filter(Boolean); return (end ? all.slice(-n) : all.slice(0, n)).join(" "); };
  const snippet = (occurrenceId: string) => {
    const o = occurrenceById.get(occurrenceId);
    if (!o) return null;
    const parts = contextParts(o);
    return `“…${[words(parts.before, 6, true), o.surface, words(parts.after, 4, false)].filter(Boolean).join(" ")}…”`;
  };
  const lookOf = (item: { id: string; kind: ReviewKind; partner?: string; tier?: "repair" | "scope" }) => {
    const self = plainOutcome(proposed.get(caseIdOf(item.id) ?? "") ?? null, targetName);
    if (item.kind === "contrast" && item.partner) {
      const other = plainOutcome(proposed.get(caseIdOf(item.partner) ?? "") ?? null, targetName);
      const quote = snippet(item.partner) ?? "a nearby mention";
      return other === self
        ? `a mention worded very like this one, ${quote}, is handled differently by the rule (it ends with the same entity). Click to see it linked by a dashed line.`
        : `a mention worded very like this one, ${quote}, gets a different answer: the plan ${other} there, but ${self} here. Click to compare them (dashed line). Should they agree?`;
    }
    if (item.kind === "boundary") return item.tier === "scope"
      ? "your refinement changes whether the rule covers this mention, though its entity stays the same."
      : `your refinement changes what happens here: the plan now ${self}. Check it still reads right.`;
    return `a repair from a group of mentions you haven't opened yet (the plan ${self}). One look checks the whole group.`;
  };
  const fieldSuggestions: FieldSuggestion[] = (reviewSet?.suggestions ?? []).flatMap((item, index) => {
    const at = caseIdOf(item.id);
    return at && items.some((glyph) => glyph.caseId === at) ? [{ caseId: at, index: index + 1, kind: item.kind, reason: item.reason,
      partnerCaseId: item.partner ? caseIdOf(item.partner) : null, visited: visited.includes(item.id), look: lookOf(item) }] : [];
  });
  const focused = fieldSuggestions.find((item) => item.caseId === activeSuggestion);
  const suggestionFocus = focused && selection.length === 1 && selection[0] === focused.caseId ? { caseId: focused.caseId, partnerCaseId: focused.partnerCaseId } : null;
  const segment = (on: boolean) => cx("rounded-[5px] px-2 py-0.5 transition-colors", on ? "bg-white font-semibold text-slate-900 shadow-[0_0_0_1px_#cbd5e1,0_1px_2px_rgba(15,23,42,.08)]" : "text-slate-600 hover:text-slate-900");
  return (
    <div data-testid="consequence-overlay" data-structure={structure || undefined} className="flex min-h-0 min-w-0 flex-col">
      {/* One quiet control row: what the field shows (A/B when there is a candidate) and how petals group. */}
      <div data-testid="overlay-compare" className="flex h-10 min-w-0 shrink-0 items-center gap-2 border-b border-slate-200 px-3 text-[12px] text-slate-600">
        {comparing ? <>
          <div role="radiogroup" aria-label="Candidate shown on the field" className="inline-flex shrink-0 rounded-md bg-slate-100 p-0.5">
            {(["A", "B"] as const).map((name) => <button key={name} type="button" role="radio" aria-checked={showing === name} data-testid={`overlay-show-${name}`} title={name === "A" ? labelA : labelB}
              className={segment(showing === name)} onClick={() => setShowing(name)}>{proposalOnly ? (name === "A" ? "A · Now" : "B · Proposed") : name === "A" ? "A · Before" : "B · Candidate"}</button>)}
          </div>
          {proposalOnly && <span data-testid="overlay-shown" hidden>{shortShown} · {compiledLabel}</span>}
        </> : <span data-testid="overlay-shown" className="min-w-0 truncate font-medium text-slate-700" title={labelB}>{shortShown}<span hidden> · {structure ? "No decision yet" : compiled ? compiledLabel : savedLabel}</span></span>}
        <span data-testid="overlay-candidate-a" hidden>A {labelA}</span>
        <span data-testid="overlay-candidate-b" hidden>B {labelB}</span>
        <span data-testid="overlay-intent" data-cited={intent.cited.length} hidden>{intent.cited.length ? `Intent: ${intent.cited.map((item) => `“${conventionShort(item, 40)}”`).join(", ")}${intent.uncited ? ` + ${intent.uncited} one-off` : ""}` : "Intent: no convention cited"}</span>
        {governance.previewPending && <span data-testid="overlay-preview-pending" role="status" className="shrink-0 text-[#155d8d]">Updating…</span>}
        <span className="ml-auto inline-flex shrink-0 items-center gap-1.5">
          <span role="group" aria-label="Group petals by" className="inline-flex rounded-md bg-slate-100 p-0.5">
            <button type="button" data-testid="overlay-layout-context" aria-pressed={!targetGrouping} onClick={() => setLayoutMode("context")} title="Petals group occurrences by similar context; positions stay fixed" className={segment(!targetGrouping)}>Context</button>
            <button type="button" data-testid="overlay-layout-entity" aria-pressed={targetGrouping} disabled={structure} onClick={() => setLayoutMode("entity")}
              title={structure ? "Preview a decision to group its proposed outcomes" : "Petals group occurrences by the entity they would get; occurrences move when that changes"} className={cx(segment(targetGrouping), "disabled:opacity-40")}>Proposed entity</button>
          </span>
          {!targetGrouping && <select data-testid="overlay-grouping" aria-label="Group petals by" title={`${petalNote}. Context petals never use reference labels, plans or outcomes.`} value={chosen} onChange={(event) => {
            setPetalsBy(event.target.value);
            if (event.target.value !== CONTEXT) governance.setGroupingKey(event.target.value);
          }} className="max-w-[8.5rem] rounded-md border border-slate-200 bg-white px-1 py-0.5 text-[11.5px] text-slate-600">
            {options.map((option) => <option key={option.key} value={option.key}>{option.label} ({groupCount(caseData, option)})</option>)}
            <option value={CONTEXT}>Similar context</option>
          </select>}
          {governance.draft && <button type="button" data-testid="overlay-pin" title="Keep this draft as A, then edit another draft as B" className="rounded-md border border-slate-200 px-1.5 py-0.5 hover:bg-slate-50"
            onClick={() => { setPinned(governance.draft); setShowing("B"); }}>Pin as A</button>}
          {pinned && <button type="button" data-testid="overlay-unpin" className="rounded-md border border-slate-200 px-1.5 py-0.5 hover:bg-slate-50" onClick={() => setPinned(null)}>Clear A</button>}
        </span>
      </div>
      {/* The field dominates; legend and zoom float in its corners. Nothing around it ever resizes it. */}
      <div className="flex min-h-0 min-w-0 flex-1">
      <DrawerShell open={drawerOpen} onClose={closeDrawer} closable={drawerClosable} title={drawerTitle} accessory={drawerAccessory} footer={drawerFooter}>{drawerBody}</DrawerShell>
      <div className="@container/field relative grid min-h-0 min-w-0 flex-1 grid-cols-[minmax(0,1fr)] grid-rows-[minmax(0,1fr)]" data-testid="consequence-field-frame">
        {/* The legend sits beside the field when there is room (the field needs ~320px), otherwise under it: never over it. */}
        <div className="grid min-h-0 min-w-0 grid-cols-[minmax(0,1fr)] grid-rows-[minmax(0,1fr)_auto] @[31rem]/field:grid-cols-[minmax(0,1fr)_auto] @[31rem]/field:grid-rows-[minmax(0,1fr)]">
        <ConsequenceField items={items} seed={seed} outcomes={shown} structure={structure} diffs={diffs} comparing={comparing} proposalOnly={proposalOnly} targets={targets} hub={hub} surfaceOf={surfaceOf} documentOf={documentOf} panelOf={panelOf} decisionText={decisionText}
          layoutMode={targetGrouping ? "entity" : "context"} contextGroupOf={contextGroupOf} onInspectSegment={(key, title, status, caseIds) => inspectGroup(`${key}:${status}`, `${title} · ${OUTCOME[status].label.toLowerCase()}`, caseIds, false, true)}
          selectedCaseId={selectedCaseId} groupingLabel={targetGrouping ? "Proposed entity" : groupingLabel} emphasis={emphasis} workingName={working} applicability={applicability}
          marks={fieldMarks} condition={condition} otherName={otherName} whyOf={(caseId) => diffByCase.get(caseId)?.because.join("; ")}
          suggestions={suggesting ? fieldSuggestions : []} suggestionFocus={suggestionFocus} onSuggestion={openSuggestion}
          onInspectGroup={inspectGroup} onInspectOverlap={(label, caseIds) => highlightCases(`${label} (View 4)`, caseIds)} onCaseSelect={selectMention} onBackground={clearSelection} onGroupSelect={onGroupSelect} onHoverCase={onHoverCase} />
        <EntityLegend targets={targets} outcomes={shown} structure={structure} review={fieldSuggestions.length ? {
          count: fieldSuggestions.length, kinds: fieldSuggestions.map((item) => item.kind).join(","), on: suggesting,
          title: `${suggesting ? "Hide" : "Show"} up to three occurrences worth a look before authorizing: ${[...new Set(fieldSuggestions.map((item) => REVIEW_REASON[item.kind].toLowerCase()))].join("; ")}. Places to look, not judgments of correctness. Similarity: ${reviewSet?.basis}.`,
          toggle: () => { setSuggesting(!suggesting); setActiveSuggestion(null); } } : null} />
        </div>
      </div>
      </div>
      {/* The boundary line, a reserved row: what B changes, or how A and B differ, and the planner's counts. */}
      <div data-testid="boundary-strip" className="flex h-9 min-w-0 shrink-0 items-center gap-3 overflow-hidden whitespace-nowrap border-t border-slate-200 bg-[#fafbfc] px-3 text-[12px] text-slate-600">
        {/* One sentence, from the backend's exact counts: what changed. Scope-only changes are never counted as repairs. */}
        {structure ? <span className="truncate text-slate-500">Nothing proposed yet</span>
          : fieldMarks ? <div data-testid="boundary-transition" className="flex min-w-0 items-center gap-1.5">
            {refinement?.preview.complete ? <>
              {(["repair", "scope"] as const).map((tier) => <span key={tier} data-testid={`boundary-tier-${tier}`} data-count={tierCases(tier).length} title={TIER[tier].help}
                className={tierCases(tier).length ? "inline-flex shrink-0 items-center gap-1.5" : "sr-only"}>
                {CHANGE_ORDER.filter((kind) => CHANGE[kind].tier === tier).map((kind) => { const ids = markedCases((mark) => mark.change === kind); return ids.length > 0 &&
                  <button key={kind} type="button" data-testid={`boundary-${kind}`} data-count={ids.length} title={`${CHANGE[kind].help}. Click to highlight them.`}
                    className="inline-flex items-center gap-1 rounded px-0.5 text-slate-800 hover:bg-slate-100" onClick={() => highlightCases(`${CHANGE[kind].plural} (B)`, ids)}>
                    <MarkSwatch change={kind} size={11} /><b className="tabular-nums">{ids.length}</b>{impactWords(kind, ids.length, tierCases("repair").length > 0)}</button>; })}
              </span>)}
              {changedCount === challengedCases.length && changedCount > 0 && tierCases("repair").length + tierCases("scope").length > 0 && <span className="shrink-0 text-slate-500">· only the challenged occurrence</span>}
              <button type="button" data-testid="boundary-unchanged" title="Not changed by B (drawn faded). Click to highlight them."
                className="inline-flex shrink-0 items-center gap-1 rounded px-0.5 text-slate-500 hover:bg-slate-100"
                onClick={() => highlightCases("unchanged (B)", items.map((item) => item.caseId).filter((id) => !fieldMarks.get(id)?.change))}>
                <CategoryIcon category={{ color: "#94a3b8", ring: "faded" }} /><span className="tabular-nums">{items.length - changedCount}</span> unchanged</button>
            </> : <span className="truncate text-slate-400">Preview A or B to see what else changes</span>}
            {/* The challenged occurrence: a reticle on the field, counted once, in its own change class above. */}
            <button type="button" data-testid="boundary-challenged" data-count={challengedCases.length} title={`${CHALLENGED.help}; already counted in its change above. Click to highlight.`}
              className="inline-flex shrink-0 items-center gap-1 rounded border-l border-slate-200 pl-2 pr-0.5 text-slate-600 hover:bg-slate-100" onClick={() => highlightCases("challenged (B)", challengedCases)}>
              <MarkSwatch challenged size={12} /><span className="tabular-nums">{challengedCases.length}</span> challenged</button>
          </div>
          : <span data-testid="boundary-transition" className="flex min-w-0 items-center gap-1.5">
            {/* "changed" always (zero repairs is an answer); other outcomes only when they occur. */}
            <span data-testid="overlay-legend" className="flex shrink-0 items-center gap-1.5">
              {OUTCOME_ORDER.filter((status) => status === "changed" || counts?.[status]).map((status, index) => <button key={status} type="button" data-testid={`overlay-count-${status}`} data-count={counts?.[status] ?? 0}
                aria-pressed={governance.highlight?.label === statusLabel(status)} title={`${OUTCOME[status].help} Click to highlight them.`}
                onClick={() => highlightCases(statusLabel(status), [...shown.values()].filter((outcome) => outcome.status === status).map((outcome) => outcome.caseId))}
                className={cx("inline-flex items-center gap-1 rounded px-0.5", governance.highlight?.label === statusLabel(status) ? "bg-slate-800 text-white" : "text-slate-800 hover:bg-slate-100")}>
                {index > 0 && <span aria-hidden="true" className="text-slate-300">·</span>}
                <OutcomeRing status={status} {...(status === "changed" ? commonChange : {})} /><b className="tabular-nums">{counts?.[status] ?? 0}</b> {OUTCOME_WORDS[status]}
              </button>)}
            </span>
            {comparing && <span className={diffs.length === (counts?.changed ?? 0) ? "sr-only" : "shrink-0 text-slate-500"}>· <b data-testid="overlay-differ-count" className="tabular-nums">{diffs.length}</b> {diffs.length === 1 ? "differs" : "differ"} between A and B</span>}
          </span>}
        {(governance.highlight || focus) && <button type="button" data-testid="overlay-clear-selection" title="Clear the highlight and selection"
          className="ml-auto shrink-0 rounded px-1 text-[12px] font-medium text-[#155d8d] hover:bg-slate-100" onClick={clearSelection}>Clear</button>}
        {refinement && !session && <button type="button" data-testid="overlay-clear-refinement" title="Stop showing the refinement (it stays drafted on its challenge)" className="ml-auto shrink-0 rounded px-1 text-slate-500 hover:bg-slate-100" onClick={() => governance.setRefinement(null)}>Clear B</button>}
        <span data-testid="overlay-preview-only" className="sr-only">Read-only · nothing is applied</span>
      </div>
      {/* One task panel of fixed height: it changes with the task, the field never does. The bottom dock shows nothing
          (View 4 names the artifact itself), so its room goes to this panel and its flow. */}
      <div data-testid="overlay-inspector" className={cx("grid min-w-0 shrink-0 grid-rows-[minmax(0,1fr)_auto] border-t border-slate-200 bg-white text-[12.5px] leading-snug", "h-[312px]")}>
        <div data-testid="task-panel" className="min-h-0 overflow-auto px-3 py-2">{panel}</div>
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
  /** A previewed refinement's effect per case (challenged; a repair change or a scope-only change): the backend's exact diffs. */
  marks?: Map<string, RefinementMark> | null;
  /** The shown refinement's condition in plain words ("the row's AL West is “Houston”"), drawn beside the challenged occurrence. */
  condition?: string | null;
  /** Proposed entity while comparing: the candidate the origin bands refer to. */
  otherName?: "A" | "B";
  /** Why the refinement changes a case (the backend's per-occurrence reasons). */
  whyOf?: (caseId: string) => string | undefined;
  /** A compiled proposal compared with the current annotations: every difference is the proposal itself. */
  proposalOnly?: boolean;
  /** Review suggestions (decision 297): numbered markers, each opening its occurrence; never a judgment. */
  suggestions?: FieldSuggestion[];
  /** The suggestion being looked at, with its contrasting partner (drawn with a temporary link). */
  suggestionFocus?: { caseId: string; partnerCaseId: string | null } | null;
  onSuggestion?: (caseId: string) => void;
};

export type FieldSuggestion = { caseId: string; index: number; kind: ReviewKind; reason: string; partnerCaseId: string | null; visited: boolean;
  /** Why to look, in one plain sentence for the hover card (a contrast quotes its similar mention). Never a judgment. */
  look: string };

/** Review suggestions are drawn in a neutral slate, apart from every outcome, change and challenge colour. */
/** Review suggestions' own hue (decision 299): a teal no outcome, entity or A/B change uses, so a suggestion reads at a glance. */
const REVIEW_INK = "#0f766e";
const REVIEW_GLOW = "#14b8a6";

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
export function ConsequenceField({ items, seed, outcomes, structure = false, diffs, comparing = false, applicability, targets, hub, surfaceOf, documentOf, decisionText, selectedCaseId, groupingLabel = "Document", layoutMode = "context", contextGroupOf, emphasis = null, workingName, onInspectGroup, onInspectSegment, onInspectOverlap, onCaseSelect, onBackground, onObstructionTest, onGroupSelect, onHoverCase, marks = null, condition = null, otherName = "A", whyOf, proposalOnly = false, suggestions = [], suggestionFocus = null, onSuggestion }: ConsequenceFieldProps) {
  const uid = useId().replace(/:/g, "");
  const { svgRef, width: measuredWidth, height: measuredHeight, measured } = useSvgSize();
  const frameWidth = Math.max(320, measuredWidth), frameHeight = Math.max(240, measuredHeight);
  // Decision 309: the semantic layout is computed at a size that changes only with the window; the frame's own resizing
  // (an inspector opening beside it) is a uniform viewport transform, so positions, groups and selections never move.
  const { width, height: plotHeight } = useStableLayoutSize({ width: frameWidth, height: frameHeight }, measured);
  const fit = fitTransform({ width, height: plotHeight }, { width: frameWidth, height: frameHeight });
  const documentRef = useRef(documentOf);
  documentRef.current = documentOf;
  const layout = useMemo(() => consequenceLayout(items, seed, { width, height: plotHeight }, groupingLabel, (id) => documentRef.current(id), layoutMode === "entity"), [items, seed, width, plotHeight, groupingLabel, layoutMode]);
  const r = layout.radius;
  const pole = layout.radialPole;
  const diffOf = useMemo(() => new Map(diffs.map((diff) => [diff.caseId, diff])), [diffs]);
  const summary = useMemo(() => groupSummary(new Map(items.map((item) => [item.caseId, item.group])), outcomes, diffs), [items, outcomes, diffs]);
  const position = useMemo(() => new Map(layout.placed.map((item) => [item.node.case_id, item])), [layout]);
  const target = (key: string | null) => (key ? targets.get(key) : undefined) ?? NO_TARGET;
  // Origin bands (Proposed entity, A vs B): where each petal's occurrences go under the other candidate.
  const originOf = new Map(items.filter((item) => item.origin).map((item) => [item.caseId, item]));
  const banding = layoutMode === "entity" && originOf.size > 0;
  const originColor = (origin: string) => origin.startsWith("target:") ? (target(origin.slice(7)).kind === "entity" ? target(origin.slice(7)).color : OTHER_TARGET) : "#d9a33a";
  const shortName = (label: string) => { const text = label.replace(/ \(Q\d+\)$/, "").replace(/ · no entity$/, ""); return text.length > 18 ? `${text.slice(0, 17)}…` : text; };
  const rowBands = (rowIndex: number) => originBands(layout.placed.filter((item) => item.row === rowIndex && !item.teacher).map((item) => item.node.case_id), originOf);
  const [view, setView] = useState<ZoomTransform>(zoomIdentity);
  const [hovered, setHovered] = useState<string | null>(null);
  const [hoverRow, setHoverRow] = useState<number | null>(null);
  const [hoveredPart, setHoveredPart] = useState<OverlapPart | null>(null);
  const [showApplies, setShowApplies] = useState(false);
  const [motionReady, setMotionReady] = useState(false);
  const [moving, setMoving] = useState(false);
  const previousLayout = useRef<typeof layout | null>(null);
  // Petals that receive occurrences from another group in a regrouping (Proposed entity, A ⇄ B), for 1.4 s.
  const [arriving, setArriving] = useState<Map<string, number>>(new Map());
  useEffect(() => setMotionReady(true), []);
  useEffect(() => {
    const before = previousLayout.current;
    previousLayout.current = layout;
    if (!before) return;
    setMoving(true);
    const timer = window.setTimeout(() => setMoving(false), 650);
    const was = new Map(before.rows.flatMap((row) => row.caseIds.map((id) => [id, row.key] as const)));
    const gained = new Map<string, number>();
    for (const row of layout.rows) {
      const incoming = row.caseIds.filter((id) => was.has(id) && was.get(id) !== row.key).length;
      if (incoming) gained.set(row.key, incoming);
    }
    // Only a real regrouping (some occurrences change group while most keep theirs) emphasises destinations.
    const moved = [...gained.values()].reduce((a, b) => a + b, 0);
    setArriving(layoutMode === "entity" && moved > 0 && moved < layout.placed.length ? gained : new Map());
    const settle = window.setTimeout(() => setArriving(new Map()), 1400);
    return () => { window.clearTimeout(timer); window.clearTimeout(settle); };
  // eslint-disable-next-line react-hooks/exhaustive-deps -- a new layout is the only trigger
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
    if (marks) return marks.has(id) ? 1 : 0.22; // unchanged by B: faded
    if (differing) return diffOf.has(id) ? 1 : proposalOnly ? 0.62 : 0.4;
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

  const ringFor = (outcome: OverlayOutcome | undefined, radius: number, id: string) => {
    if (!outcome || structure) return <circle r={radius} fill="none" stroke={NEUTRAL_RING} strokeWidth=".8" />;
    if (outcome.status === "changed") {
      // A repair: the ring IS the proposed entity (its colour), around the current entity (the core).
      const to = target(outcome.towards[0] ?? outcome.proposedKey);
      return <circle data-testid={`overlay-towards-${id}`} data-ring="repair" r={radius + 0.4} fill="none" stroke={to.kind === "entity" ? to.color : INK_2} strokeWidth="2.3" />;
    }
    if (outcome.status === "retained") return <circle data-ring="stays" r={radius} fill="none" stroke={NEUTRAL_RING} strokeOpacity=".8" strokeWidth=".8" />;
    const style = RING[outcome.status];
    if (outcome.status === "conflicting" && outcome.towards.length > 1) {
      // A split ring: one arc per competing target.
      const share = (2 * Math.PI) / outcome.towards.length;
      return <g data-ring="split">{outcome.towards.map((key, index) => (
        <path key={key} d={arc()({ innerRadius: radius - 0.9, outerRadius: radius + 0.9, startAngle: index * share, endAngle: (index + 1) * share - 0.25 }) ?? ""} fill={target(key).kind === "entity" ? target(key).color : MUTED} />
      ))}<circle r={radius + 2.1} fill="none" stroke={OUTCOME.conflicting.color} strokeWidth=".9" /></g>;
    }
    // Held back or unresolved: no entity change, a thin dashed ring in the status colour.
    return <circle data-ring="held" r={radius} fill="none" stroke={OUTCOME[outcome.status].color} strokeWidth={Math.min(1.2, style.width)} strokeDasharray="1.8 1.4" />;
  };
  const entityParts = (ids: string[]) => entityDistribution(ids, outcomes).map(([key, count]) => ({ key, count, color: target(key).kind === "entity" ? target(key).color : "#ffffff", hollow: target(key).kind !== "entity", title: target(key).text }));

  // Context paths (the original witness links, from context similarity): faint at rest; the
  // hovered or selected mention's path to the typical context is traced.
  const pathOf = (id: string | null) => {
    const out: string[] = [];
    for (let at = id; at && out.length < 64; at = seed.parent.get(at) ?? null) out.push(at);
    return out;
  };
  // Only the hovered occurrence's context path is traced (the field's radius already encodes context similarity).
  const traced = layoutMode === "context" ? pathOf(hovered) : [];
  /** Per petal, what B changes there beyond the challenge, by tier. */
  const rippleIn = (caseIds: string[]) => {
    const others = marks ? caseIds.flatMap((id) => { const mark = marks.get(id); return mark && !mark.challenged && mark.change ? [mark.change] : []; }) : [];
    const repair = others.filter((kind) => CHANGE[kind].tier === "repair");
    return { repair: repair.length, scope: others.length - repair.length, lead: repair[0] ?? others[0] };
  };
  const cardOutcome = hovered ? outcomes.get(hovered) : undefined;
  const cardDiff = hovered ? diffOf.get(hovered) : undefined;
  const cardLook = hovered ? suggestions.find((item) => item.caseId === hovered)?.look : undefined;
  const cardItem = hovered ? position.get(hovered) : undefined;
  const screen = (x: number, y: number) => ({ x: (x * view.k + view.x) * fit.k + fit.x, y: (y * view.k + view.y) * fit.k + fit.y });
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
        <g data-testid="overlay-fit" data-scale={fit.k.toFixed(4)} transform={`translate(${fit.x} ${fit.y}) scale(${fit.k})`}>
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
              const ripple = rippleIn(row.caseIds);
              const rippleRole = ripple.lead;
              const rippled = ripple.repair + ripple.scope;
              return <g key={`${layoutMode}:${row.key}:${row.caseIds.join("|")}`} data-ripple={rippled || undefined} data-arriving={arriving.get(row.key) || undefined} data-testid={`overlay-petal-${row.key}`} data-title={row.title} data-case-ids={row.caseIds.join("|")} data-lean={lean.toFixed(2)} data-differs={differs} data-mixed={differing && mixed ? true : undefined} data-affected={affectedHere} data-count={row.caseIds.length} data-contexts={contextCount}
                role="button" tabIndex={0} aria-label={`Inspect ${row.title}: ${row.caseIds.length} mentions${structure ? "" : `, ${affectedHere} affected`}${differs ? `, ${differs} differ between A and B` : ""}`}
                opacity={lit ? 1 : 0.45} className="cursor-pointer outline-none"
                onClick={() => inspectRow(region.index)} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); inspectRow(region.index); } }}>
                <path className="field-fade-in" d={region.d} transform={region.transform} fill={leanFill(lean)} fillOpacity={overlapOn ? 0.45 : 1}
                  stroke={rippleRole ? CHANGE[rippleRole].color : leanInk(lean)} strokeWidth={rippleRole ? (ripple.repair ? 1.6 : 1.1) : hoverRow === region.index ? 1.4 : 0.8}
                  strokeOpacity={rippleRole ? 0.9 : hoverRow === region.index ? 0.6 : 0.25}
                  strokeDasharray={rippleRole && !ripple.repair ? "3 3" : undefined} vectorEffect="non-scaling-stroke" />
                {arriving.has(row.key) && <path data-testid={`overlay-arriving-${row.key}`} data-incoming={arriving.get(row.key)} className="petal-arrive" d={region.d} transform={region.transform}
                  fill={INK} fillOpacity=".06" stroke={INK} strokeWidth="2.2" vectorEffect="non-scaling-stroke" pointerEvents="none" />}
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
            {traced.length > 1 && <path data-testid="overlay-trace" d={line()(traced.flatMap((id) => { const at = position.get(id); return at ? [[at.x, at.y] as [number, number]] : []; })) ?? ""}
              fill="none" stroke={evidencePath} strokeWidth="1.8" strokeOpacity=".7" strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" />}
          </g>
          {/* The ripple: from the challenged occurrence(s) to every other occurrence the shown refinement changes. */}
          {marks && (() => {
            const from = layout.placed.filter((item) => marks.get(item.node.case_id)?.challenged);
            const to = layout.placed.filter((item) => { const mark = marks.get(item.node.case_id); return mark && !mark.challenged && mark.change; });
            if (!from.length || !to.length) return null;
            const centre = pole ?? { x: width / 2, y: plotHeight / 2 };
            // Repair changes: solid links; scope only: dotted, thinner. Scope-only links are drawn first, under the repair ones.
            const ordered = [...to].sort((a, b) => Number(CHANGE[marks.get(a.node.case_id)!.change!].tier === "repair") - Number(CHANGE[marks.get(b.node.case_id)!.change!].tier === "repair"));
            return <g data-testid="overlay-ripple" data-count={to.length} pointerEvents="none">
              {from.slice(0, 3).flatMap((a) => ordered.slice(0, 120).map((b) => {
                const change = marks.get(b.node.case_id)!.change!;
                const tier = TIER[CHANGE[change].tier];
                // A gentle arc bowed toward the pole, so links stay readable across petals.
                const cx = (a.x + b.x) / 2 + (centre.x - (a.x + b.x) / 2) * 0.28, cy = (a.y + b.y) / 2 + (centre.y - (a.y + b.y) / 2) * 0.28;
                return <path key={`${a.node.case_id}>${b.node.case_id}`} data-testid="overlay-ripple-link" data-tier={CHANGE[change].tier} className="field-fade-in" d={`M${a.x},${a.y} Q${cx},${cy} ${b.x},${b.y}`} fill="none"
                  stroke={CHANGE[change].color} strokeOpacity=".85" strokeWidth={tier.link} strokeDasharray={tier.linkDash} strokeLinecap="round" vectorEffect="non-scaling-stroke" />;
              }))}
            </g>;
          })()}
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
              const differs = summary.get(row.key)?.differs ?? 0;
              const lit = !emphasis || row.caseIds.some((id) => emphasis.has(id));
              const labelCount = entityDistribution(row.caseIds, outcomes).length;
              const contextCount = new Set(row.caseIds.map((id) => contextGroupOf?.get(id) ?? id)).size;
              const bands = banding ? rowBands(item.index) : [];
              const meta = banding ? `${row.caseIds.length} · from ${otherName}: ${bands.slice(0, 3).map((band) => `${shortName(band.label)} ${band.ids.length}`).join(", ")}${bands.length > 3 ? ` +${bands.length - 3}` : ""}`
                : layoutMode === "entity" ? `${row.caseIds.length} · ${contextCount} ${contextCount === 1 ? "context" : "contexts converge"}` : structure ? `${row.caseIds.length} · ${labelCount} ${labelCount === 1 ? "label" : "labels"}` : `${row.caseIds.length}`;
              return <g key={row.key} data-testid={`overlay-label-${row.key}`} transform={`translate(${item.x0} ${item.top})${view.k * fit.k !== 1 ? ` scale(${1 / (view.k * fit.k)})` : ""}`}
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
                  <rect x="-1.5" y="-1.5" width={item.rowWidth + 3} height={7} rx="1.5" fill="#ffffff" fillOpacity=".9" />
                  <Segments parts={entityParts(row.caseIds)} width={item.rowWidth} />
                </g>
                <g data-testid={`overlay-band-status-${row.key}`} data-distribution={JSON.stringify(status)} aria-hidden="true" />
                <text x={textX + item.rowWidth + 5} y={rowY + 4.5} fontSize="7" fill={MUTED} stroke="#ffffff" strokeWidth="2.5" strokeLinejoin="round" paintOrder="stroke">
                  {meta}{marks && !banding ? (() => { const ripple = rippleIn(row.caseIds);
                    return ripple.lead && <tspan data-testid={`overlay-label-ripple-${row.key}`} data-repair={ripple.repair} data-scope={ripple.scope} dx="4" fontWeight="700" fill={CHANGE[ripple.lead].color}>
                      {[ripple.repair ? `+${ripple.repair} repair` : "", ripple.scope ? `+${ripple.scope} scope only` : ""].filter(Boolean).join(" · ")}</tspan>; })()
                    : !banding && differing && !proposalOnly && differs > 0 && <tspan data-testid={`overlay-label-differs-${row.key}`} dx="4" fontWeight="700" fill={DIFFER}>{differs} ≠ A/B</tspan>}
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
              const isSeed = id === seed.seed;
              const mark = marks?.get(id);
              const change = mark?.change ?? null;
              const role = mark ? markRole(mark) : undefined;
              return (
                <g key={id} role="button" tabIndex={0} data-testid={`overlay-case-${id}`} data-case-id={id} data-group={contextGroupOf?.get(id)}
                  data-status={outcome?.status ?? "none"} data-current={outcome?.currentKey} data-towards={(!structure && outcome?.towards.join("|")) || undefined}
                  data-differs={diff ? diff.change : undefined} data-role={role} data-tier={change ? CHANGE[change].tier : undefined} data-seed={isSeed || undefined}
                  data-applies={applies ? [applies.a.has(id) ? "A" : "", applies.b.has(id) ? "B" : ""].join("") || "none" : undefined}
                  data-emphasised={emphasis ? emphasis.has(id) : undefined} opacity={weight(id)}
                  aria-label={`${surfaceOf(id)}: ${outcome ? (structure ? target(outcome.currentKey).text : OUTCOME[outcome.status].label) : "no outcome"}`}
                  aria-pressed={selected} transform={`translate(${item.x} ${item.y})`} style={{ transform: `translate(${item.x}px, ${item.y}px)` }} className={`cursor-pointer outline-none ${motionReady ? "overlay-position-transition" : ""}`}
                  onMouseEnter={() => { setHovered(id); onHoverCase?.(id); }} onMouseLeave={() => { setHovered(null); onHoverCase?.(null); }}
                  onClick={(event) => onCaseSelect(pointedAt(event, id), event.shiftKey)} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); onCaseSelect(id, event.shiftKey); } }}>
                  <circle r={isSeed ? Math.max(item.hit ?? 12, r + 2) : item.hit ?? 12} fill="transparent" />
                  {/* Selection: one dark ring outside every outcome mark; hover: a light one. */}
                  {selected && <circle data-testid="overlay-selected-ring" r={r + 4.6} fill={selection} fillOpacity=".08" stroke={INK} strokeWidth="1.8" />}
                  {hovered === id && !selected && <circle r={r + 3.8} fill="none" stroke={hoverFocus} strokeWidth="1.2" />}
                  <circle r={r + 1.8} fill={SURFACE} />
                  {ringFor(outcome, r + 0.9, id)}
                  <circle data-core="current" r={Math.max(1.8, r * 0.62)} fill={current.color} stroke={current.kind === "entity" ? "none" : MUTED} strokeWidth=".8" strokeDasharray={current.kind === "missing" ? "1.5 1" : undefined} />
                </g>
              );
            })}
          </g>
          {/* A refinement's marks, above every glyph (so a stacked cluster never hides them), following each glyph's position.
              Repair change: a solid ring. Scope only: a thin dashed ring. Challenged: a reticle around either. */}
          {marks && <g data-testid="overlay-marks" pointerEvents="none">
            {layout.placed.filter((item) => marks.has(item.node.case_id))
              .sort((a, b) => Number(Boolean(marks.get(a.node.case_id)!.change && CHANGE[marks.get(a.node.case_id)!.change!].tier === "repair")) - Number(Boolean(marks.get(b.node.case_id)!.change && CHANGE[marks.get(b.node.case_id)!.change!].tier === "repair"))
                || Number(marks.get(a.node.case_id)!.challenged) - Number(marks.get(b.node.case_id)!.challenged))
              .map((item) => { const id = item.node.case_id, mark = marks.get(id)!, change = mark.change;
                return <g key={id} data-testid={`overlay-role-${id}`} data-role={markRole(mark)} data-tier={change ? CHANGE[change].tier : undefined} transform={`translate(${item.x} ${item.y})`}
                  style={{ transform: `translate(${item.x}px, ${item.y}px)` }} className={motionReady ? "overlay-position-transition" : undefined}>
                  <g className="field-fade-in">
                    {change && (CHANGE[change].tier === "repair"
                      ? <circle r={r + 3.8} fill="none" stroke={CHANGE[change].color} strokeWidth={TIER.repair.ring} />
                      : <circle r={r + 3.2} fill="none" stroke={CHANGE[change].color} strokeWidth={TIER.scope.ring} strokeDasharray={TIER.scope.dash} />)}
                    {mark.challenged && <Reticle r={r + 7.2} width={1.9} />}
                  </g>
                </g>; })}
          </g>}
          {/* Segment hit targets sit above glyphs, so every exact planner slice remains clickable. */}
          {/* Origin bands (Proposed entity, A vs B): an arc per origin at the petal's rim, coloured by the target the
              occurrences have under the other candidate; each band holds exactly those glyphs, in angular order. */}
          {banding && pole && <g data-testid="overlay-origin-arcs">
            {layout.regions.map((region) => {
              if (!region) return null;
              const row = layout.rows[region.index];
              const sector = layout.sectors.get(row.key);
              const members = layout.placed.filter((item) => item.row === region.index && !item.teacher);
              if (!sector || !members.length) return null;
              const outer = Math.max(...members.map((item) => Math.hypot(item.x - pole.x, item.y - pole.y))) + r + 7;
              const span = sector.end - sector.start;
              let at = 0;
              return <g key={`${row.key}:${row.caseIds.join("|")}`} data-testid={`overlay-origin-${row.key}`} data-bands={JSON.stringify(rowBands(region.index).map((band) => [band.label, band.ids.length]))}>
                {rowBands(region.index).map((band) => {
                  const start = sector.start + (at / members.length) * span;
                  at += band.ids.length;
                  const end = sector.start + (at / members.length) * span;
                  const path = arc()({ innerRadius: Math.max(0, outer - 5), outerRadius: outer, startAngle: start + 0.008, endAngle: end - 0.008 }) ?? "";
                  return <path key={band.origin} data-testid="overlay-origin-band" data-origin={band.origin} data-count={band.ids.length} d={path} transform={`translate(${pole.x} ${pole.y})`}
                    fill={originColor(band.origin)} className="field-fade-in cursor-pointer" role="button" tabIndex={0}
                    aria-label={`${band.ids.length} of ${row.title}: under ${otherName}, ${band.label}`}
                    onClick={() => onInspectOverlap?.(`${shortName(row.title)} · under ${otherName}: ${shortName(band.label)}`, band.ids)}>
                    <title>{band.ids.length} occurrences here are {band.label} under {otherName}. Click to highlight them in Views 1–4.</title></path>;
                })}
              </g>;
            })}
          </g>}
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
                const path = arc()({ innerRadius: Math.max(0, outer - 2), outerRadius: outer, startAngle: start + 0.006, endAngle: at - 0.006 }) ?? "";
                return <path key={`${row.key}:${key}:${ids.join("|")}`} data-testid={`overlay-arc-${row.key}-${key}`} data-count={ids.length} data-case-ids={ids.join("|")} d={path}
                  transform={`translate(${pole.x} ${pole.y})`} fill={summaryColor(key)} fillOpacity={marks ? 0.25 : key === "retained" ? 0.35 : 0.6} className="outcome-arc-reveal cursor-pointer"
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
          {/* The shown refinement's condition, tied to the challenged occurrence: the links fan out from what it states. */}
          {marks && condition && (() => {
            const at = layout.placed.find((item) => marks.get(item.node.case_id)?.challenged);
            if (!at) return null;
            const text = condition.length > 58 ? `${condition.slice(0, 57)}…` : condition;
            const w = text.length * 5.2 + 14, h = 17;
            const x = Math.max(4, Math.min(width - w - 4, at.x - w / 2));
            const above = at.y - r - 12 - h > 4;
            const y = above ? at.y - r - 12 - h : at.y + r + 12;
            return <g data-testid="overlay-condition" pointerEvents="none" className="field-fade-in">
              <line x1={at.x} y1={above ? at.y - r - 7 : at.y + r + 7} x2={Math.max(x + 6, Math.min(x + w - 6, at.x))} y2={above ? y + h : y} stroke={CHALLENGED.color} strokeWidth="1" vectorEffect="non-scaling-stroke" />
              <rect x={x} y={y} width={w} height={h} rx={h / 2} fill="#ffffff" stroke={CHALLENGED.color} strokeWidth="1" vectorEffect="non-scaling-stroke" />
              <text x={x + w / 2} y={y + h / 2 + 3.4} textAnchor="middle" fontSize="9.5" fontWeight="600" fill="#831843">{text}</text>
            </g>;
          })()}
          {/* Review suggestions (drawn last, above labels): a teal halo around each suggested glyph, pulsing until it is opened (never a
              score; click-through, so the glyph keeps its own click and Shift-click), and for the contrast being looked at, a temporary dashed link to its partner. */}
          {suggestions.length > 0 && <g data-testid="review-markers">
            {suggestionFocus?.partnerCaseId && position.get(suggestionFocus.caseId) && position.get(suggestionFocus.partnerCaseId) && (() => {
              const a = position.get(suggestionFocus.caseId)!, b = position.get(suggestionFocus.partnerCaseId!)!;
              return <g data-testid="review-contrast" data-case-id={suggestionFocus.caseId} data-partner={suggestionFocus.partnerCaseId} pointerEvents="none" className="field-fade-in">
                <line x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke={REVIEW_INK} strokeWidth="1.1" strokeDasharray="3 2.5" strokeOpacity=".75" vectorEffect="non-scaling-stroke" />
                <circle data-testid="review-partner-ring" cx={b.x} cy={b.y} r={r + 5} fill="none" stroke={REVIEW_INK} strokeWidth="1.2" strokeDasharray="2.4 1.8" />
              </g>;
            })()}
            {suggestions.map((suggestion) => {
              const at = position.get(suggestion.caseId);
              if (!at) return null;
              const words = `${suggestion.index}. ${suggestion.reason}`;
              return <g key={suggestion.caseId} data-testid={`review-marker-${suggestion.index}`} data-case-id={suggestion.caseId} data-kind={suggestion.kind} data-partner={suggestion.partnerCaseId ?? undefined}
                data-visited={suggestion.visited} role="button" tabIndex={0} aria-label={`Review suggestion ${words}`} pointerEvents="none" className={motionReady ? "overlay-position-transition" : ""}
                transform={`translate(${at.x} ${at.y})`} style={{ transform: `translate(${at.x}px, ${at.y}px)` }}
                onClick={(event) => { event.stopPropagation(); onSuggestion?.(suggestion.caseId); }}
                onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); onSuggestion?.(suggestion.caseId); } }}>
                <title>{words} · a place to look, not a judgment</title>
                <circle r={r + 6} fill={REVIEW_GLOW} fillOpacity={suggestion.visited ? 0.1 : 0.22} stroke={REVIEW_INK} strokeWidth={suggestion.visited ? 1.2 : 2}
                  strokeOpacity={suggestion.visited ? 0.5 : 1} vectorEffect="non-scaling-stroke" />
                {!suggestion.visited && <circle data-testid="review-pulse" className="review-pulse" r={r + 6} fill="none" stroke={REVIEW_GLOW} strokeWidth="2" vectorEffect="non-scaling-stroke" />}
              </g>;
            })}
          </g>}
        </g>
        </g>
        {/* The candidate shown is named in the header; here it is only described for assistive technology. */}
        <g data-testid="overlay-hub" role="img" aria-label={`${hub.letter}: ${hub.title}. ${structure ? `${items.length} mentions, no decision` : `${affected} mentions affected`}`} transform="translate(8 4)">
          <title>{hub.title}</title>
        </g>
        {layoutMode === "entity" && <text data-testid="overlay-caption" x="8" y="12" fontSize="7.5" fill={MUTED}>Petals: proposed target{banding ? ` · rim: target under ${otherName}` : ""}</text>}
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
          style={{ left: Math.min(frameWidth - 270, Math.max(4, screen(cardItem.x, cardItem.y).x + 14)), top: Math.min(frameHeight - 130, Math.max(4, screen(cardItem.x, cardItem.y).y - 12)) }}>
          <p className="m-0 font-semibold text-slate-900">{surfaceOf(cardOutcome.caseId)}</p>
          <p className="m-0" title={workingName ? `Current annotation: ${workingName}` : undefined}><b>{target(cardOutcome.currentKey).text.replace(/ \(Q\d+\)$/, "")}</b>
            {!structure && cardOutcome.status === "changed" ? <> → <b>{target(cardOutcome.proposedKey).text.replace(/ \(Q\d+\)$/, "")}</b></> : null}</p>
          {!structure && <p className="m-0"><span className="font-semibold" style={{ color: OUTCOME[cardOutcome.status].color }}>{OUTCOME[cardOutcome.status].label}</span></p>}
          {!structure && cardOutcome.status !== "changed" && cardOutcome.status !== "retained" && <p data-testid="overlay-card-reason" className="m-0 line-clamp-2 text-slate-500">{cardOutcome.reason}</p>}
          {cardOutcome.blocked.map((block) => <p key={block.decision_id} data-testid="overlay-card-blocked" className="m-0">Blocked: {decisionText(block.decision_id)} would assign {target(blockKey(block)).text}; stopped by {block.by.replaceAll("_", " ")}</p>)}
          {cardOutcome.conflicting.map((item) => <p key={item.decision_id} data-testid="overlay-card-conflict" className="m-0">Conflict: {decisionText(item.decision_id)} wants {target(conflictKey(item)).text}</p>)}

          {hovered && marks?.get(hovered) && (() => { const mark = marks.get(hovered)!; const change = mark.change;
            return <p data-testid="overlay-card-role" className="m-0 mt-1 border-t border-slate-200 pt-1 font-semibold" style={{ color: change ? CHANGE[change].color : CHALLENGED.color }}>
              {mark.challenged ? "You challenged this repair. " : ""}{change ? `${TIER[CHANGE[change].tier].label.replace(/s$/, "")}: under B it ${CHANGE[change].label}` : "B does not change it"}
              {!mark.challenged && whyOf?.(hovered) ? <span className="font-normal text-slate-600"> · {whyOf(hovered)}</span> : null}</p>; })()}
          {cardDiff && !marks && !proposalOnly && <p data-testid="overlay-card-diff" title={cardDiff.why} className="m-0 mt-1 border-t border-slate-200 pt-1 text-[#7c3d06]">{cardDiff.plain}</p>}
          {cardLook && <p data-testid="overlay-card-review" className="m-0 mt-1 border-t border-slate-200 pt-1" style={{ color: REVIEW_INK }}><b>Worth a look:</b> {cardLook}</p>}

        </div>
      )}
    </div>
  );
}

// ── PetalInspector.tsx ────────────────────────────────────────────────────────────────────────
/** What the panel shows for a petal (a context or proposed-entity group). */
export type Focus = { kind: "petal"; key: string; title: string; caseIds: string[]; open?: boolean };

const plain = (text: string) => text.replace(/ \(Q\d+\)$/, "");
const chip = "inline-flex items-center gap-1 rounded px-1 py-px text-[12px] hover:bg-slate-100";

function Swatch({ target }: { target: OverlayTarget | undefined }) {
  const entity = target?.kind === "entity";
  return <span aria-hidden="true" className="inline-block h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: entity ? target!.color : "#ffffff", border: entity ? "none" : "1px solid #898781" }} />;
}

/** A petal: the linked summary scoped to it (how its occurrences are affected, where they come from, how their
 * entities move), with its occurrences, current labels and source disagreements behind "Inspect". */
function PetalInspector({ focus, caseData, occurrenceOf, targets, names, shown, structure, onHighlight, onClose, entity = false, layoutMode = "context", onShowContext,
  rows, columns, matrixLabel, matrixKey, activeLabel, flow, mentionRow }: {
  focus: Focus; caseData: PlanCase; occurrenceOf: (caseId: string) => PlanOccurrence | undefined; targets: Map<string, OverlayTarget>; names: (source: string) => string;
  shown: Map<string, OverlayOutcome>; structure: boolean; surfaceOf: (caseId: string) => string;
  onHighlight: (label: string, caseIds: string[]) => void; onSelectMention: (caseId: string) => void; onClose: () => void;
  /** A Proposed-entity petal: the occurrences that would receive one annotation, from their source contexts. */
  entity?: boolean; contextOf?: (caseId: string) => string; layoutMode?: "context" | "entity";
  other?: Map<string, OverlayOutcome>; otherName?: "A" | "B"; onShowContext?: () => void;
  rows: MatrixRow[]; columns: ColumnStyle; matrixLabel: string; matrixKey?: string; activeLabel?: string | null;
  /** The context-to-entity repair flow of this petal's occurrences (absent with no plan). */
  flow?: ReactNode;
  mentionRow: (caseId: string) => ReactNode;
}) {
  const ids = focus.caseIds;
  const text = (key: string) => plain(targets.get(key)?.text ?? key);
  const documents = new Set(ids.map((id) => occurrenceOf(id)?.document_id)).size;
  const differing = new Map<string, string[]>();
  for (const id of ids) {
    const occurrence = occurrenceOf(id);
    if (occurrence) for (const row of evidenceRows(caseData, occurrence)) if (row.differs) differing.set(row.source, [...(differing.get(row.source) ?? []), id]);
  }
  const statuses = OUTCOME_ORDER.map((status) => ({ status, ids: ids.filter((id) => shown.get(id)?.status === status) })).filter((item) => item.ids.length);
  const line = "flex min-w-0 flex-wrap items-center gap-x-1 gap-y-0.5";
  return <ConsequenceSummary key={focus.key} testId="inspector-petal" title={plain(focus.title)}
    meta={`${ids.length} ${ids.length === 1 ? "occurrence" : "occurrences"} · ${documents} ${documents === 1 ? unitOf(caseData).one : unitOf(caseData).many}`}
    onReset={onClose} rows={structure ? [] : rows} body={flow} columns={columns} groupingLabel={matrixLabel} groupingKey={matrixKey}
    onHighlight={onHighlight} activeLabel={activeLabel}
    actions={entity && layoutMode === "entity" && onShowContext ? <button type="button" data-testid="show-in-context" className="text-[12px] font-semibold text-[#155d8d] hover:underline"
      title="Switch to the Context layout; these occurrences stay highlighted where their source context places them" onClick={onShowContext}>See them in Context →</button> : undefined}
    inspectorLabel="Inspect mentions" inspectorCount={ids.length} inspectorTestId="inspector-group-occurrences" inspectorOpen={Boolean(focus.open)}
    empty={<p className="m-0 text-[12px] text-slate-500">{structure ? "Its current labels are listed under Inspect." : "Nothing here changes."}</p>}
    inspector={<div className="grid gap-1">
      <div data-testid="inspector-entities" className={line}><span className="text-slate-500">Linked now:</span>
        {entityDistribution(ids, shown).map(([key, count]) => <button key={key} type="button" className={chip} title={`Highlight the ${count} linked to ${text(key)}`}
          onClick={() => onHighlight(`${focus.title}: ${text(key)}`, ids.filter((id) => shown.get(id)?.currentKey === key))}><Swatch target={targets.get(key)} />{text(key)} <b className="tabular-nums">{count}</b></button>)}
      </div>
      {differing.size > 0 && <div data-testid="inspector-disagreements" className={line}><span className="text-slate-500">Sources differ:</span>
        {[...differing.entries()].map(([source, list]) => <button key={source} type="button" className={chip} onClick={() => onHighlight(`${focus.title}: ${names(source)} differs`, list)}>{names(source)} <b className="tabular-nums">{list.length}</b></button>)}
      </div>}
      {!entity && !structure && <div data-testid="inspector-petal-outcomes" className={line}><span className="text-slate-500">Outcomes:</span>
        {statuses.map((item) => <button key={item.status} type="button" className={chip} onClick={() => onHighlight(`${focus.title}: ${OUTCOME[item.status].label.toLowerCase()}`, item.ids)}>
          <span aria-hidden="true" className="inline-block h-2 w-2 rounded-full" style={{ background: OUTCOME[item.status].color }} />{OUTCOME[item.status].label.toLowerCase()} <b className="tabular-nums">{item.ids.length}</b></button>)}
      </div>}
      <ul className="m-0 grid list-none gap-px p-0">{ids.map(mentionRow)}</ul>
    </div>} />;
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

/**
 * The field's legend, always shown beside the field (a fixed-width column) or, where the field is narrow, under it (a
 * fixed-height band): never over petals, glyphs or labels, and the field's size never depends on what it lists: one entity per line with its colour and count before → after the shown plan,
 * and, when there are review suggestions, their teal halo as the control that shows or hides them (decision 299).
 */
export function EntityLegend({ targets, outcomes, structure, review = null }: {
  targets: Map<string, OverlayTarget>; outcomes: Map<string, OverlayOutcome>; structure: boolean;
  review?: { count: number; kinds: string; on: boolean; title: string; toggle: () => void } | null;
}) {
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
  return (
    <aside data-testid="entity-legend" aria-label="Legend" className="flex h-[5.75rem] min-h-0 w-full flex-col border-t border-slate-100 bg-white py-1.5 pl-2.5 pr-2 text-[11.5px] text-slate-600 @[31rem]/field:h-auto @[31rem]/field:w-[9.5rem] @[31rem]/field:border-l @[31rem]/field:border-t-0 @[31rem]/field:py-2">
      {rows.length > 0 && <p className="m-0 mb-1 flex items-baseline justify-between text-[10.5px] font-semibold uppercase tracking-wide text-slate-400"
        title={structure ? "Current entity counts" : "Entity counts before → after the shown plan"}>Entities{!structure && <span className="font-normal normal-case tracking-normal">before → after</span>}</p>}
      <ul className="m-0 grid min-h-0 list-none content-start gap-1 overflow-y-auto p-0">
        {rows.map((target) => (
          <li key={target.key} data-testid={`legend-entity-${target.key}`} className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-x-1.5 leading-tight">
            <span aria-hidden="true" className="inline-block h-2.5 w-2.5 shrink-0 rounded-full"
              style={{ background: target.kind === "entity" ? target.color : "#ffffff", border: target.kind === "entity" ? "none" : "1px solid #898781" }} />
            <span className="truncate text-slate-800" title={target.text}>{target.text}</span>
            <span className="tabular-nums text-slate-500" title={`${current.get(target.key) ?? 0} currently linked${structure ? "" : `, ${after.get(target.key) ?? 0} would carry this label after the shown plan`}`}>
              {current.get(target.key) ?? 0}{!structure && <> → <span className={cx(Boolean(after.get(target.key)) && "font-semibold text-slate-700")}>{after.get(target.key) ?? 0}</span></>}
            </span>
          </li>
        ))}
        {!structure && withoutSingleTarget > 0 && <li data-testid="legend-without-target" className="text-slate-500" title="Conflicting or unresolved: no single after entity">{withoutSingleTarget} no single entity</li>}
      </ul>
      {review && <button type="button" data-testid="review-suggestions" aria-pressed={review.on} data-count={review.count} data-kinds={review.kinds} title={review.title} onClick={review.toggle}
        className={cx("mt-auto flex w-full items-center gap-1.5 rounded px-1 py-0.5 text-left transition-colors hover:bg-slate-100", review.on ? "text-slate-800" : "text-slate-400")}>
        <svg aria-hidden="true" width="14" height="14" viewBox="0 0 14 14" className="shrink-0"><circle cx="7" cy="7" r="5.5" fill={REVIEW_GLOW} fillOpacity={review.on ? 0.25 : 0.08} stroke={review.on ? REVIEW_INK : "#94a3b8"} strokeWidth="1.6" />
          <circle cx="7" cy="7" r="2" fill={review.on ? "#6250d6" : "#cbd5e1"} /></svg>
        <span className="min-w-0 flex-1">Review suggestions</span><span className="tabular-nums">{review.count}</span></button>}
    </aside>
  );
}
