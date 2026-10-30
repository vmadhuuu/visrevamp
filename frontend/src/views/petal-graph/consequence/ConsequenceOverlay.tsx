import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { useGovernance } from "../../../governance/context";
import { describeDecision } from "../../../governance/decisionForm";
import { groupCount, groupingByKey, groupingOptions, MAX_PETALS } from "../../../governance/model";
import { governanceKey } from "../../../governance/useReferenceGovernance";
import { referencePlanApi } from "../../../services/referencePlanApi";
import type { AnnotationCase, DecisionDraft, RepairPlan } from "../../../types";
import { ConsequenceField } from "./ConsequenceField";
import { overlayItems } from "./consequenceLayout";
import { compareOutcomes, exceptionalMentions, overlayOutcomes, targetLegend } from "./consequenceModel";

type Props = {
  cases: AnnotationCase[];
  selectedCaseId: string | null;
  onCaseSelect: (caseId: string) => void;
  onGroupSelect?: (key: string, label: string, ids: string[]) => void;
  onHoverCase?: (caseId: string | null) => void;
};

/**
 * View 4 in Consequences mode, for a bridged reference-planner region. Candidate A is the saved
 * plan, or a draft the reviewer pinned; candidate B is the draft being edited in View 3 (or the
 * saved plan). Both come from POST /preview, which never writes; nothing here saves, decides or
 * touches the working boundary. Positions are computed without either plan, so they stay put.
 */
export function ConsequenceOverlay({ cases, selectedCaseId, onCaseSelect, onGroupSelect, onHoverCase }: Props) {
  const governance = useGovernance();
  const [pinned, setPinned] = useState<DecisionDraft | null>(null);
  const [showing, setShowing] = useState<"A" | "B">("B");
  const caseId = governance?.caseId ?? "";
  const pinnedPlan = useQuery({
    queryKey: [...governanceKey(caseId), "preview", "candidate-a", JSON.stringify(pinned)],
    queryFn: () => referencePlanApi.preview(caseId, { draft_decisions: [pinned!] }),
    enabled: Boolean(governance && pinned),
    retry: false,
  });
  const caseData = governance?.caseData;
  const caseIdOf = useMemo(() => {
    const map = new Map(cases.flatMap((item) => (typeof item.dataset_metadata?.occurrence_id === "string" ? [[item.dataset_metadata.occurrence_id, item.annotation_id] as const] : [])));
    return (occurrenceId: string) => map.get(occurrenceId) ?? null;
  }, [cases]);
  const focusOccurrence = typeof cases.find((item) => item.annotation_id === selectedCaseId)?.dataset_metadata?.occurrence_id === "string"
    ? String(cases.find((item) => item.annotation_id === selectedCaseId)!.dataset_metadata.occurrence_id) : null;
  const groupingKey = governance?.groupingKey;
  const grouping = useMemo(() => (caseData ? groupingByKey(caseData, groupingKey) : null), [caseData, groupingKey]);
  const items = useMemo(() => (caseData && grouping ? overlayItems(caseData, cases, focusOccurrence, grouping) : []), [caseData, cases, focusOccurrence, grouping]);
  const focusCaseId = items.find((item) => item.distance === 0)?.caseId ?? null;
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
  const surfaceOf = (id: string) => cases.find((item) => item.annotation_id === id)?.surface_value ?? id;
  const labelA = pinned ? `Pinned draft: ${describeDecision(pinned, caseData)}` : "Saved plan";
  const labelB = governance.previewing && governance.draft ? `Current draft: ${describeDecision(governance.draft, caseData)}` : "Saved plan";
  const shown = showing === "A" ? outcomesA : outcomesB;
  const groups = grouping ? groupCount(caseData, grouping) : 0;
  const petalNote = groups <= 1
    ? `One ${grouping?.label.toLowerCase() ?? "group"} only: petals cannot separate contexts here; try another grouping.`
    : groups > MAX_PETALS ? `${groups} groups; the smallest are folded into one petal.` : `${groups} context groups, label-free.`;
  const occurrenceOfCase = new Map(items.map((item) => [item.caseId, item.occurrenceId]));
  const inspectGroup = (_key: string, label: string, caseIds: string[]) => {
    const ids = caseIds.flatMap((id) => occurrenceOfCase.get(id) ?? []);
    governance.setHighlight({ label: `${grouping?.label ?? "Group"}: ${label}`, ids });
    if (ids[0]) governance.selectOccurrence(ids[0]);
  };
  const shownPlan = showing === "A" ? planA : planB;

  return (
    <div data-testid="consequence-overlay" className="grid min-h-0 grid-rows-[auto_minmax(0,1fr)_auto]">
      <div className="grid gap-1 border-b border-slate-200 px-2.5 py-1.5 text-[10px] text-slate-600">
        <div data-testid="overlay-compare" className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <span className="text-[9.5px] font-bold uppercase tracking-[.06em] text-slate-500">Compare</span>
          <div role="radiogroup" aria-label="Candidate shown on the field" className="inline-flex overflow-hidden rounded border border-slate-300">
            {(["A", "B"] as const).map((name) => (
              <button key={name} type="button" role="radio" aria-checked={showing === name} data-testid={`overlay-show-${name}`} title={name === "A" ? labelA : labelB}
                className={showing === name ? "bg-slate-800 px-2 font-semibold text-white" : "bg-white px-2 hover:bg-slate-50"} onClick={() => setShowing(name)}>
                {name}
              </button>
            ))}
          </div>
          <span data-testid="overlay-candidate-a" className="max-w-[34%] truncate" title={labelA}><b>A</b> {labelA}</span>
          <span aria-hidden="true" className="text-slate-400">vs</span>
          <span data-testid="overlay-candidate-b" className="max-w-[34%] truncate" title={labelB}><b>B</b> {labelB}</span>
          {comparing
            ? <span data-testid="overlay-differ-count" className="rounded bg-amber-50 px-1.5 font-semibold text-[#7c3d06]">{diffs.length} {diffs.length === 1 ? "mention differs" : "mentions differ"}</span>
            : <span className="text-slate-400">Draft a decision in View 3 to compare it with the saved plan.</span>}
          <span className="ml-auto inline-flex gap-1">
            <button type="button" data-testid="overlay-pin" disabled={!governance.draft} title="Keep this draft as A, then edit another draft as B" className="rounded border border-slate-300 px-1.5 disabled:opacity-40"
              onClick={() => { setPinned(governance.draft); setShowing("B"); }}>Pin draft as A</button>
            {pinned && <button type="button" data-testid="overlay-unpin" className="rounded border border-slate-300 px-1.5" onClick={() => setPinned(null)}>Clear A</button>}
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <label className="inline-flex items-center gap-1 font-semibold text-slate-600">Petals by
            <select data-testid="overlay-grouping" aria-label="Group petals by" value={grouping?.key} onChange={(event) => governance.setGroupingKey(event.target.value)} className="rounded border border-slate-300 px-0.5 text-[10px] font-normal">
              {groupingOptions(caseData).map((option) => <option key={option.key} value={option.key}>{option.label} ({groupCount(caseData, option)})</option>)}
            </select>
          </label>
          <span className="text-slate-500">{petalNote}</span>
          <span data-testid="overlay-preview-only" className="ml-auto rounded bg-slate-100 px-1.5 text-[9.5px] text-slate-600">Read-only preview · click a petal or mention to inspect it in View 2</span>
        </div>
      </div>
      <ConsequenceField items={items} focusCaseId={focusCaseId} outcomes={shown} diffs={diffs} targets={targets} surfaceOf={surfaceOf} decisionText={decisionText}
        selectedCaseId={selectedCaseId} groupingLabel={grouping?.label} exceptional={showing === "A" ? exceptionalA : exceptionalB} emphasis={emphasis}
        statusCounts={shownPlan?.counts} onInspectGroup={inspectGroup}
        onCaseSelect={onCaseSelect} onGroupSelect={onGroupSelect} onHoverCase={onHoverCase} />
      {comparing && (
        <div data-testid="overlay-diffs" className="max-h-[96px] overflow-auto border-t border-slate-200 px-2 py-1 text-[9.5px]">
          <p className="m-0 font-semibold text-slate-700">{diffs.length} {diffs.length === 1 ? "occurrence differs" : "occurrences differ"} between A and B</p>
          {diffs.map((diff) => (
            <button key={diff.caseId} type="button" data-testid={`overlay-diff-${diff.caseId}`} data-change={diff.change}
              className="block w-full truncate text-left text-slate-600 hover:bg-slate-50" title={diff.why} onClick={() => onCaseSelect(diff.caseId)}>
              <b>{surfaceOf(diff.caseId)}</b> {diff.occurrenceId}: {diff.why}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
