import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { useGovernance } from "../../../governance/context";
import { describeDecision } from "../../../governance/decisionForm";
import { groupCount, groupingByKey, groupingOptions, groupOf, workingIsAi } from "../../../governance/model";
import { OUTCOME, OUTCOME_ORDER } from "../../../governance/outcomeStatus";
import { governanceKey } from "../../../governance/useReferenceGovernance";
import { useSourceNames } from "../../../governance/vocabulary";
import { referencePlanApi } from "../../../services/referencePlanApi";
import { cx } from "../../../styles/boundaryUi";
import type { AnnotationCase, DecisionDraft, PlanOccurrence, RepairPlan } from "../../../types";
import { ConsequenceField, type Hub } from "./ConsequenceField";
import { contextGroups, type Point } from "./contextGroups";
import { overlayItems } from "./consequenceLayout";
import { compareOutcomes, exceptionalMentions, overlayOutcomes, targetLegend, type OverlayOutcome } from "./consequenceModel";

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

/** A plan's five outcomes as one proportional bar with counts. */
function OutcomeBar({ name, label, plan, active, testId, onClick }: { name: string; label: string; plan?: RepairPlan; active: boolean; testId: string; onClick: () => void }) {
  const total = Math.max(1, plan?.outcomes.length ?? 0);
  return <button type="button" data-testid={testId} aria-pressed={active} onClick={onClick} title={`${name}: ${label}`}
    className={cx("grid w-full grid-cols-[1.1rem_minmax(0,9rem)_minmax(0,1fr)] items-center gap-2 rounded px-1 py-0.5 text-left", active ? "bg-slate-100" : "hover:bg-slate-50")}>
    <span className={cx("grid h-4 w-4 place-items-center rounded text-[9.5px] font-bold", active ? "bg-slate-800 text-white" : "bg-slate-200 text-slate-600")}>{name}</span>
    <span className="truncate text-[10.5px] text-slate-700">{label}</span>
    <span className="flex min-w-0 items-center gap-2">
      <span className="flex h-2.5 min-w-[60px] flex-1 overflow-hidden rounded-sm bg-slate-100" aria-hidden="true">
        {plan && OUTCOME_ORDER.map((status) => plan.counts[status] > 0 && <span key={status} style={{ width: `${(100 * plan.counts[status]) / total}%`, background: OUTCOME[status].color }} className="border-r border-white last:border-r-0" />)}
      </span>
      <span className="flex shrink-0 gap-1.5 text-[10px] tabular-nums text-slate-500">
        {plan ? OUTCOME_ORDER.map((status) => <span key={status} title={OUTCOME[status].label} className={plan.counts[status] ? "font-semibold text-slate-700" : "opacity-50"}>
          <span aria-hidden="true" className="mr-0.5 inline-block h-1.5 w-1.5 rounded-full" style={{ background: OUTCOME[status].color }} />{plan.counts[status]}</span>) : "…"}
      </span>
    </span>
  </button>;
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
  const planA: RepairPlan | undefined = pinned ? pinnedPlan.data : governance?.savedPlan;
  const planB: RepairPlan | undefined = governance?.plan;
  const comparing = Boolean(pinned || governance?.previewing);
  const extraLabels = useMemo(() => [planA, planB].flatMap((plan) => plan?.outcomes.flatMap((outcome) => [outcome.proposed, ...outcome.conflicting.map((item) => item.proposed)]) ?? []).filter((label): label is NonNullable<typeof label> => Boolean(label)), [planA, planB]);
  const targets = useMemo(() => (caseData ? targetLegend(caseData, extraLabels) : new Map()), [caseData, extraLabels]);
  const outcomesA = useMemo(() => overlayOutcomes(planA, caseIdOf), [planA, caseIdOf]);
  const outcomesB = useMemo(() => overlayOutcomes(planB, caseIdOf), [planB, caseIdOf]);
  const diffs = useMemo(() => (comparing ? compareOutcomes(outcomesA, outcomesB, (key) => targets.get(key ?? "")?.text ?? "no label") : []), [comparing, outcomesA, outcomesB, targets]);
  const groupOfCase = useMemo(() => new Map(items.map((item) => [item.caseId, item.group])), [items]);
  const exceptionalA = useMemo(() => exceptionalMentions(groupOfCase, outcomesA), [groupOfCase, outcomesA]);
  const exceptionalB = useMemo(() => exceptionalMentions(groupOfCase, outcomesB), [groupOfCase, outcomesB]);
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
  const hub: Hub = {
    letter: comparing ? showing : "Plan",
    title: showing === "A" ? labelA : labelB,
    detail: unsaved.size && shownDraft ? describeDecision(shownDraft, caseData).split(" · ")[0] : active ? `${active} saved` : "no decisions",
    influence: unsaved.size ? unsaved : new Set([...involved].filter((id) => savedIds.has(id))),
  };
  const options = groupingOptions(caseData);
  const groups = new Set(items.map((item) => item.group)).size;
  const petalNote = chosen === CONTEXT
    ? `${groups} context groups from ${context?.source === "map" ? "the MiniLM context map" : "shared wording"}${petalsBy ? "" : ` (${shared?.label.toLowerCase() ?? "metadata"} cannot separate these mentions)`}; not evidence of correctness`
    : `${groups} ${groupingLabel.toLowerCase()} groups, label-free`;
  const inspectGroup = (_key: string, label: string, caseIds: string[]) => {
    const ids = caseIds.flatMap((id) => occurrenceOfCase.get(id) ?? []);
    const name = `${groupingLabel}: ${label}`;
    // Clicking the focused petal again releases it.
    if (governance.highlight?.label === name) { governance.setHighlight(null); return; }
    governance.setHighlight({ label: name, ids });
    if (ids[0]) governance.selectOccurrence(ids[0]);
  };
  const exceptional = showing === "A" ? exceptionalA : exceptionalB;
  const reviewExceptions = () => {
    const ids = [...exceptional].flatMap((id) => occurrenceOfCase.get(id) ?? []);
    governance.setHighlight({ label: "possible exceptions (View 4)", ids });
    if (ids[0]) governance.selectOccurrence(ids[0]);
  };
  const outcomeText = (outcome: OverlayOutcome | null) => {
    if (!outcome) return "no outcome";
    const target = (key: string | null) => (key ? targets.get(key)?.text.replace(/ \(Q\d+\)$/, "") : null) ?? "no label";
    return outcome.status === "changed" ? `→ ${target(outcome.proposedKey)}` : outcome.status === "conflicting" ? outcome.towards.map(target).join(" vs ") : outcome.status === "retained" ? `keeps ${target(outcome.currentKey)}` : OUTCOME[outcome.status].label.toLowerCase();
  };
  const responsible = (outcome: OverlayOutcome | null) => outcome ? [...outcome.decidedBy, ...outcome.blocked.map((block) => block.decision_id), ...outcome.conflicting.map((item) => item.decision_id)] : [];
  const selectedA = selectedCaseId ? outcomesA.get(selectedCaseId) ?? null : null;
  const selectedB = selectedCaseId ? outcomesB.get(selectedCaseId) ?? null : null;
  const selectedShown = showing === "A" ? selectedA : selectedB;
  const working = `${names(caseData.working_reference)}${workingIsAi(caseData) ? ", AI" : ""}`;

  return (
    <div data-testid="consequence-overlay" className="grid min-h-0 min-w-0 grid-cols-[minmax(0,1fr)] grid-rows-[auto_minmax(0,1fr)_auto]">
      <div className="grid gap-1 border-b border-slate-200 px-2.5 py-1.5 text-[10.5px] text-slate-600">
        <div data-testid="overlay-compare" className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <div role="radiogroup" aria-label="Candidate shown on the field" className="inline-flex overflow-hidden rounded border border-slate-300">
            {(["A", "B"] as const).map((name) => (
              <button key={name} type="button" role="radio" aria-checked={showing === name} data-testid={`overlay-show-${name}`} title={name === "A" ? labelA : labelB}
                className={showing === name ? "bg-slate-800 px-2 font-semibold text-white" : "bg-white px-2 hover:bg-slate-50"} onClick={() => setShowing(name)}>
                {name}
              </button>
            ))}
          </div>
          <span data-testid="overlay-candidate-a" className="sr-only">A {labelA}</span>
          <span data-testid="overlay-candidate-b" className="sr-only">B {labelB}</span>
          {comparing
            ? <span data-testid="overlay-differ-count" className="rounded bg-amber-50 px-1.5 font-semibold text-[#7c3d06]">{diffs.length} {diffs.length === 1 ? "mention differs" : "mentions differ"} between A and B</span>
            : <span className="text-slate-400">Preview a decision in View 3 to compare it with the saved plan.</span>}
          <span className="ml-auto inline-flex items-center gap-1">
            <label className="inline-flex items-center gap-1 text-slate-500">Petals
              <select data-testid="overlay-grouping" aria-label="Group petals by" value={chosen} onChange={(event) => {
                setPetalsBy(event.target.value);
                if (event.target.value !== CONTEXT) governance.setGroupingKey(event.target.value);
              }} className="rounded border border-slate-300 px-0.5 text-[10.5px] text-slate-700">
                {options.map((option) => <option key={option.key} value={option.key}>{option.label} ({groupCount(caseData, option)})</option>)}
                <option value={CONTEXT}>Similar context</option>
              </select>
            </label>
            <button type="button" data-testid="overlay-pin" disabled={!governance.draft} title="Keep this draft as A, then edit another draft as B" className="rounded border border-slate-300 px-1.5 disabled:opacity-40"
              onClick={() => { setPinned(governance.draft); setShowing("B"); }}>Pin draft as A</button>
            {pinned && <button type="button" data-testid="overlay-unpin" className="rounded border border-slate-300 px-1.5" onClick={() => setPinned(null)}>Clear A</button>}
          </span>
        </div>
        <div data-testid="overlay-summary" className="grid gap-0.5">
          {comparing && <OutcomeBar name="A" label={labelA} plan={planA} active={showing === "A"} testId="overlay-summary-A" onClick={() => setShowing("A")} />}
          <OutcomeBar name={comparing ? "B" : "A"} label={labelB} plan={planB} active={!comparing || showing === "B"} testId="overlay-summary-B" onClick={() => setShowing("B")} />
        </div>
        {/* Fixed-height rows: switching A and B must never resize the field (positions would move). */}
        <div className="flex h-4 min-w-0 flex-nowrap items-center gap-x-2 overflow-hidden whitespace-nowrap text-[10px] text-slate-500">
          <span data-testid="overlay-grouping-note" className="min-w-0 truncate" title={`${petalNote}. Petals never use reference labels, plans or outcomes.`}>{petalNote}</span>
          {exceptional.size > 0 && <button type="button" data-testid="overlay-exceptions" className="shrink-0 font-semibold text-[#155d8d] hover:underline" onClick={reviewExceptions}
            title="Mentions whose outcome differs from most of their petal. Highlights them in Views 1–3 to decide on in View 3; nothing is decided here.">◇ {exceptional.size} possible {exceptional.size === 1 ? "exception" : "exceptions"} · review in View 3</button>}
          <span data-testid="overlay-preview-only" className="ml-auto shrink-0 rounded bg-slate-100 px-1.5 text-slate-600" title="Saving a governance decision records it; it never edits an annotation. Machine (HarmonyGNN) proposals are in Boundary mode.">
            Read-only preview · nothing is applied</span>
          <span className="sr-only">Working annotation: {working}</span>
        </div>
      </div>
      <ConsequenceField items={items} outcomes={shown} diffs={diffs} targets={targets} hub={hub} surfaceOf={surfaceOf} documentOf={documentOf} panelOf={panelOf} decisionText={decisionText}
        selectedCaseId={selectedCaseId} groupingLabel={groupingLabel} exceptional={exceptional} emphasis={emphasis} workingName={working}
        statusCounts={shownPlan?.counts} onInspectGroup={inspectGroup}
        onCaseSelect={onCaseSelect} onGroupSelect={onGroupSelect} onHoverCase={onHoverCase} />
      <div className={cx("grid min-w-0 grid-rows-[1.6rem_minmax(0,1fr)] border-t border-slate-200 text-[10.5px]", comparing ? "h-[112px]" : "h-[1.7rem]")}>
        <div data-testid="overlay-inspector" className="flex min-w-0 flex-nowrap items-baseline gap-x-2 overflow-hidden whitespace-nowrap px-2.5 py-1 text-slate-600">
        {selectedCaseId && selectedShown && <>
          <b className="text-slate-900">{surfaceOf(selectedCaseId)}</b>
          {comparing ? <>
            <span><b>A</b> {OUTCOME[selectedA?.status ?? "retained"].label.toLowerCase()} {outcomeText(selectedA)}</span>
            <span><b>B</b> {OUTCOME[selectedB?.status ?? "retained"].label.toLowerCase()} {outcomeText(selectedB)}</span>
          </> : <span style={{ color: OUTCOME[selectedShown.status].color }} className="font-semibold">{OUTCOME[selectedShown.status].label} <span className="font-normal text-slate-600">{outcomeText(selectedShown)}</span></span>}
          <span className="min-w-0 truncate text-slate-500" title={selectedShown.reason}>{selectedShown.reason}</span>
          {responsible(selectedShown).length > 0 && <span className="min-w-0 truncate text-slate-500" title={responsible(selectedShown).map(decisionText).join("\n")}>by {responsible(selectedShown).map(decisionText).join("; ")}</span>}
        </>}
        </div>
        {comparing && (
          <div data-testid="overlay-diffs" className="min-h-0 overflow-auto border-t border-slate-100 px-2.5 py-1 text-[10px]">
            <p className="m-0 font-semibold text-slate-700">{diffs.length} {diffs.length === 1 ? "occurrence differs" : "occurrences differ"} between A and B</p>
            {diffs.map((diff) => (
              <button key={diff.caseId} type="button" data-testid={`overlay-diff-${diff.caseId}`} data-change={diff.change}
                className="grid w-full min-w-0 grid-cols-[minmax(0,7rem)_minmax(0,1fr)_minmax(0,1fr)_minmax(0,1.2fr)] gap-x-2 overflow-hidden text-left text-slate-600 hover:bg-slate-50" title={diff.why} onClick={() => onCaseSelect(diff.caseId)}>
                <b className="truncate">{surfaceOf(diff.caseId)}</b>
                <span className="truncate">A {diff.a ? OUTCOME[diff.a.status].label.toLowerCase() : "—"} {outcomeText(diff.a)}</span>
                <span className="truncate">B {diff.b ? OUTCOME[diff.b.status].label.toLowerCase() : "—"} {outcomeText(diff.b)}</span>
                <span className="truncate text-slate-500">because {[...new Set([...responsible(diff.a), ...responsible(diff.b)])].map(decisionText).join("; ") || "no decision applies"}</span>
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
