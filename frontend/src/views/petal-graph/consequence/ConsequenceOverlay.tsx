import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { useGovernance } from "../../../governance/context";
import { describeDecision } from "../../../governance/decisionForm";
import { groupCount, groupingByKey, groupingOptions, groupOf, workingIsAi } from "../../../governance/model";
import { OUTCOME, OUTCOME_ORDER } from "../../../governance/outcomeStatus";
import { governanceKey } from "../../../governance/useReferenceGovernance";
import { useSourceNames } from "../../../governance/vocabulary";
import { referencePlanApi } from "../../../services/referencePlanApi";
import { cx } from "../../../styles/boundaryUi";
import type { AnnotationCase, DecisionDraft, PlanOccurrence, RepairPlan } from "../../../types";
import { ConsequenceField, type Applicability, type Hub } from "./ConsequenceField";
import { ConsequenceInspector, ReviewExamples, type Focus } from "./ConsequenceInspector";
import { useVerificationQuestions } from "./useVerificationQuestions";
import { VerificationQuestions } from "./VerificationQuestions";
import { contextGroups, type Point } from "./contextGroups";
import { contextSeed, overlayItems } from "./consequenceLayout";
import { appliesIn, compareOutcomes, explainOutcome, overlayOutcomes, targetLegend, type OverlayOutcome } from "./consequenceModel";
import { contrastingExamples, nearestContexts, sourceKeys } from "./elicitation";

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
  // EXPERIMENTAL: decision-sensitive verification questions about the previewed draft.
  const verification = useVerificationQuestions();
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
  const items = useMemo(() => {
    if (!caseData) return [];
    const groupFor = (occurrence: PlanOccurrence) => (context ? context.groupOf.get(occurrence.id)! : groupOf(grouping!, occurrence));
    return overlayItems(caseData, cases, groupFor, groupingLabel, position);
  // eslint-disable-next-line react-hooks/exhaustive-deps -- grouping is derived from `chosen`
  }, [caseData, cases, context, chosen, groupingLabel, position]);
  // The pole of the original field: the population's most typical context (label-blind, plan-free).
  const seed = useMemo(() => (caseData ? contextSeed(caseData, items, position) : contextSeed({ occurrences: [] } as unknown as NonNullable<typeof caseData>, [])), [caseData, items, position]);
  const planA: RepairPlan | undefined = pinned ? pinnedPlan.data : governance?.savedPlan;
  const planB: RepairPlan | undefined = governance?.plan;
  const comparing = Boolean(pinned || governance?.previewing);
  // Panel votes first, as View 2 does, so every entity keeps one colour across the views.
  const extraLabels = useMemo(() => [...(caseData?.occurrences.flatMap((item) => item.panel?.votes.map((vote) => vote.label) ?? []) ?? []), ...[planA, planB].flatMap((plan) => plan?.outcomes.flatMap((outcome) => [outcome.proposed, ...outcome.conflicting.map((item) => item.proposed)]) ?? [])].filter((label): label is NonNullable<typeof label> => Boolean(label)), [caseData, planA, planB]);
  const targets = useMemo(() => (caseData ? targetLegend(caseData, extraLabels) : new Map()), [caseData, extraLabels]);
  const outcomesA = useMemo(() => overlayOutcomes(planA, caseIdOf), [planA, caseIdOf]);
  const outcomesB = useMemo(() => overlayOutcomes(planB, caseIdOf), [planB, caseIdOf]);
  const diffs = useMemo(() => (comparing ? compareOutcomes(outcomesA, outcomesB, (key) => targets.get(key ?? "")?.text ?? "no label") : []), [comparing, outcomesA, outcomesB, targets]);
  // For the experimental review list: label-blind context neighbours and what each source says.
  const nearest = useMemo(() => (caseData ? nearestContexts(caseData, items, position) : new Map<string, string>()), [caseData, items, position]);
  const sources = useMemo(() => (caseData ? sourceKeys(caseData, items) : new Map()), [caseData, items]);
  const [focus, setFocus] = useState<Focus | null>(null);
  const [tab, setTab] = useState<"inspect" | "diffs" | "verify" | "review">("inspect");
  // A new comparison opens on its differences; leaving it returns to the inspector.
  useEffect(() => { setTab(comparing ? "diffs" : "inspect"); }, [comparing]);
  const highlightIds = governance?.highlight?.ids;
  const emphasis = useMemo(() => (highlightIds ? new Set(highlightIds.flatMap((id) => caseIdOf(id) ?? [])) : null), [highlightIds, caseIdOf]);
  if (!governance) return null;
  if (!caseData) return <div role="status" className="grid place-items-center p-4 text-[10px] text-slate-500">Loading the reference plan…</div>;

  const saved = new Map(governance.decisions.map((decision) => [decision.id, decision]));
  const decisionText = (id: string) => {
    const decision = saved.get(id);
    if (decision) return `${id} v${decision.version}: ${describeDecision(decision, caseData)}`;
    const draft = showing === "A" ? pinned : governance.draft;
    return draft ? `${id} (unsaved): ${describeDecision(draft, caseData)}` : id;
  };
  const occurrenceOfCase = new Map(items.map((item) => [item.caseId, item.occurrenceId]));
  const occurrenceById = new Map(caseData.occurrences.map((item) => [item.id, item]));
  const surfaceOf = (id: string) => cases.find((item) => item.annotation_id === id)?.surface_value ?? id;
  const documentOf = (id: string) => occurrenceById.get(occurrenceOfCase.get(id) ?? "")?.document_id ?? id;
  const panelOf = (id: string) => { const panel = occurrenceById.get(occurrenceOfCase.get(id) ?? "")?.panel; return panel ? { marked: panel.marked_by, size: panel.size } : null; };
  const active = governance.decisions.filter((decision) => decision.status === "active").length;
  const savedLabel = `Saved plan · ${active} ${active === 1 ? "decision" : "decisions"}`;
  const labelA = pinned ? `Pinned draft: ${describeDecision(pinned, caseData)}` : savedLabel;
  const labelB = governance.previewing && governance.draft ? `Draft: ${describeDecision(governance.draft, caseData)}` : savedLabel;
  const shown = showing === "A" ? outcomesA : outcomesB;
  const shownPlan = showing === "A" ? planA : planB;
  // The hub's decisions: the shown candidate's unsaved ones when it has any, else the saved ones.
  const savedIds = new Set(governance.decisions.filter((decision) => decision.status === "active").map((decision) => decision.id));
  const involved = idsOf(shownPlan);
  const unsaved = new Set([...involved].filter((id) => !savedIds.has(id)));
  const shownDraft = showing === "A" ? pinned : governance.previewing ? governance.draft : null;
  // No decision touches the shown candidate: the flower shows context and current labels only.
  const structure = !comparing && involved.size === 0;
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
  const petalNote = chosen === CONTEXT
    ? `${groups} context groups from ${context?.source === "map" ? "the MiniLM context map" : "shared wording"}${petalsBy ? "" : ` (${shared?.label.toLowerCase() ?? "metadata"} cannot separate these mentions)`}; not evidence of correctness`
    : `${groups} ${groupingLabel.toLowerCase()} groups, label-free`;
  const inspectGroup = (_key: string, label: string, caseIds: string[]) => {
    const ids = caseIds.flatMap((id) => occurrenceOfCase.get(id) ?? []);
    const name = `${groupingLabel}: ${label}`;
    // Clicking the focused petal again releases it.
    if (governance.highlight?.label === name) { governance.setHighlight(null); setFocus(null); return; }
    governance.setHighlight({ label: name, ids });
    if (ids[0]) governance.selectOccurrence(ids[0]);
    setFocus({ kind: "petal", key: _key, title: label, caseIds });
    setTab("inspect");
  };
  const selectMention = (id: string) => { setFocus({ kind: "mention", caseId: id }); setTab("inspect"); onCaseSelect(id); };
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
  const showPattern = (row: { petal: string; caseIds: string[] }) => {
    const ids = row.caseIds.flatMap((id) => occurrenceOfCase.get(id) ?? []);
    governance.setHighlight({ label: `A≠B in ${row.petal}`, ids });
    if (row.caseIds[0]) onCaseSelect(row.caseIds[0]);
  };
  const counts = shownPlan?.counts;
  const statusLabel = (status: string) => `${status} (View 4)`;
  const textOf = (key: string | null) => short(key);
  const examples = structure ? [] : contrastingExamples({ outcomes: shown, groupOf: new Map(items.map((item) => [item.caseId, item.group])), sources, nearest, differing: new Set(diffs.map((diff) => diff.caseId)), surfaceOf });
  const questions = governance.previewing && governance.draft ? (verification.data?.questions ?? []) : [];
  const inspection = {
    caseData, occurrenceOf: (id: string) => occurrenceById.get(occurrenceOfCase.get(id) ?? ""), caseIdOf, surfaceOf, petalOf: (id: string) => petalOf.get(id) ?? "",
    targets, names, shown, outcomesA, outcomesB, comparing, structure, shownPlan, decisionText, working,
    onHighlight: highlightCases, onInspectEvidence: inspectEvidence, onRefine: refine,
  };
  const entityKey = [...targets.values()].filter((item) => item.kind === "entity" && [...shown.values()].some((outcome) => outcome.currentKey === item.key || outcome.towards.includes(item.key))).slice(0, 4);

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
          ) : <span className="shrink-0 rounded bg-slate-100 px-1.5 font-semibold text-slate-700">{structure ? "No decision yet" : savedLabel}</span>}
          <span data-testid="overlay-candidate-a" className="sr-only">A {labelA}</span>
          <span data-testid="overlay-candidate-b" className="sr-only">B {labelB}</span>
          {comparing && <span className="min-w-0 truncate text-slate-700" title={showing === "A" ? labelA : labelB}>{showing === "A" ? labelA : labelB}</span>}
          {governance.previewPending && <span data-testid="overlay-preview-pending" role="status" className="shrink-0 rounded bg-sky-50 px-1.5 text-[#155d8d]">Updating preview…</span>}
          {comparing && <span data-testid="overlay-differ-count" className="shrink-0 rounded bg-amber-50 px-1.5 font-semibold text-[#7c3d06]">{diffs.length} {diffs.length === 1 ? "differs" : "differ"}</span>}
          {!comparing && <span className="min-w-0 truncate text-slate-400">{structure ? "Preview a decision in View 3 to see its consequences here." : "Preview a draft in View 3 to compare it with this plan."}</span>}
          <span className="ml-auto inline-flex shrink-0 items-center gap-1">
            <label className="inline-flex items-center gap-1 text-slate-500" title={`${petalNote}. Petals never use reference labels, plans or outcomes.`}>Petals
              <select data-testid="overlay-grouping" aria-label="Group petals by" value={chosen} onChange={(event) => {
                setPetalsBy(event.target.value);
                if (event.target.value !== CONTEXT) governance.setGroupingKey(event.target.value);
              }} className="max-w-[9rem] rounded border border-slate-300 px-0.5 text-[10.5px] text-slate-700">
                {options.map((option) => <option key={option.key} value={option.key}>{option.label} ({groupCount(caseData, option)})</option>)}
                <option value={CONTEXT}>Similar context</option>
              </select>
            </label>
            {governance.draft && <button type="button" data-testid="overlay-pin" title="Keep this draft as A, then edit another draft as B" className="rounded border border-slate-300 px-1.5"
              onClick={() => { setPinned(governance.draft); setShowing("B"); }}>Pin as A</button>}
            {pinned && <button type="button" data-testid="overlay-unpin" className="rounded border border-slate-300 px-1.5" onClick={() => setPinned(null)}>Clear A</button>}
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
          <span data-testid="overlay-targets" className="flex min-w-0 items-center gap-x-2 overflow-hidden">
            {entityKey.map((item) => (
              <span key={item.key} className="inline-flex min-w-[4.5rem] max-w-[10rem] items-center gap-1 text-slate-600" title={item.text}><span aria-hidden="true" className="inline-block h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: item.color }} /><span className="truncate">{item.text.replace(/ \(Q\d+\)$/, "")}</span></span>
            ))}
          </span>
          <span data-testid="overlay-preview-only" className="ml-auto shrink-0 rounded bg-slate-100 px-1.5 text-slate-600" title="Saving a governance decision records it; it never edits an annotation. Machine (HarmonyGNN) proposals are in Boundary mode.">
            Read-only preview · nothing is applied</span>
          <span className="sr-only">Working annotation: {working}</span>
        </div>
      </div>
      <ConsequenceField items={items} seed={seed} outcomes={shown} structure={structure} diffs={diffs} comparing={comparing} targets={targets} hub={hub} surfaceOf={surfaceOf} documentOf={documentOf} panelOf={panelOf} decisionText={decisionText}
        selectedCaseId={selectedCaseId} groupingLabel={groupingLabel} emphasis={emphasis} workingName={working} applicability={applicability}
        onInspectGroup={inspectGroup} onInspectOverlap={inspectOverlap} onCaseSelect={selectMention} onGroupSelect={onGroupSelect} onHoverCase={onHoverCase} />
      {/* Fixed-height inspector: tabs never resize the field. Inactive tabs stay mounted (hidden). */}
      <div data-testid="overlay-inspector" className="grid h-[150px] min-w-0 grid-rows-[1.6rem_minmax(0,1fr)] border-t border-slate-200 text-[10.5px]">
        <div role="tablist" aria-label="View 4 details" className="flex min-w-0 items-end gap-3 border-b border-slate-100 px-2.5">
          {([["inspect", focus?.kind === "petal" ? `Inspect ${focus.title.length > 18 ? `${focus.title.slice(0, 17)}…` : focus.title}` : "Inspect"], ...(comparing ? [["diffs", `A/B differences (${diffs.length})`]] : []), ...(questions.length ? [["verify", `Verify (${questions.length}) · exp.`]] : []), ...(examples.length ? [["review", `Worth a look (${examples.length}) · exp.`]] : [])] as Array<[typeof tab, string]>).map(([id, label]) => (
            <button key={id} type="button" role="tab" data-testid={`overlay-tab-${id}`} aria-selected={tab === id} onClick={() => setTab(id)}
              className={cx("-mb-px shrink-0 border-b-2 pb-1 text-[10.5px] font-semibold", tab === id ? "border-[#1f5fb0] text-slate-900" : "border-transparent text-slate-500 hover:text-slate-800")}>{label}</button>
          ))}
          <span data-testid="overlay-grouping-note" className="ml-auto min-w-0 truncate pb-1 text-[10px] text-slate-400" title={`${petalNote}. Petals never use reference labels, plans or outcomes.`}>{petalNote}</span>
        </div>
        <div role="tabpanel" hidden={tab !== "inspect"} className="min-h-0 overflow-auto px-2.5 py-1">
          <ConsequenceInspector {...inspection} focus={focus} selectedCaseId={selectedCaseId}
            hint="Click a petal to see its labels and disagreements, or a mention to see its evidence and outcome. Outcome counts above highlight their mentions." />
        </div>
        {comparing && (
          <div role="tabpanel" hidden={tab !== "diffs"} data-testid="overlay-diffs" className="min-h-0 overflow-auto px-2.5 py-1 text-[10px]">
            <p className="m-0 font-semibold text-slate-700">Outcome differences: {diffs.length} {diffs.length === 1 ? "occurrence differs" : "occurrences differ"} between A and B{patterns.size > 0 ? ` · ${patterns.size} ${patterns.size === 1 ? "pattern" : "patterns"}` : ""}</p>
            {[...patterns.values()].map((row, index) => {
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
