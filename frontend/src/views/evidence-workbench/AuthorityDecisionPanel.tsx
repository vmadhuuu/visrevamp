import { useQuery } from "@tanstack/react-query";
import { ArrowLeftRight, Check, CircleSlash, Clock, Eye, Maximize2, Scale, Search, Split } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Summary } from "../../components/Disclosure";
import { useGovernance } from "../../governance/context";
import {
  actionKinds,
  ACTIONS,
  applyAction,
  buildDraft,
  defaultAction,
  describeDecision,
  emptyForm,
  KIND_CHOICE,
  KIND_HELP,
  kindIdOf,
  labelKey,
  labelOptions,
  labelText,
  MISSING,
  NIL_KEY,
  otherSources,
  scopeOf,
  scopeText,
  sourceNames,
  withKind,
  type DecisionAction,
  type DecisionForm,
  type GroupScope,
  type KindId,
  type ScopeChoice,
} from "../../governance/decisionForm";
import { candidateLabels, currentLabel, groupingByKey, groupOf, sourceRoles } from "../../governance/model";
import { OUTCOME, OUTCOME_ORDER } from "../../governance/outcomeStatus";
import { interpretationTargets, type TargetSupport } from "../../governance/textModel";
import { ui } from "../../governance/ui";
import { entityName, roleName, useSourceNames } from "../../governance/vocabulary";
import { referencePlanApi } from "../../services/referencePlanApi";
import { cx } from "../../styles/boundaryUi";
import type { PlanCase, PlanLabel, PlanOccurrence, ReferenceDecision, RepairPlan } from "../../types";
import { targetLegend, type OverlayTarget } from "../petal-graph/consequence/consequenceModel";
import { Pips, SourceMark, TargetSwatch } from "../source-context/marks";
import { ConsequenceSummary } from "./ConsequenceSummary";

const field = "mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-[13.5px] font-normal focus:border-[#176ca6] focus:outline-none";
const chip = (active: boolean) => cx("inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[13px]", ui.focus,
  active ? "border-[#1f5fb0] bg-[#e8f1fa] font-semibold text-[#123f73]" : "border-slate-200 bg-white text-slate-700 hover:border-slate-400");
const quiet = "inline-flex items-center px-0.5 text-[12px] text-[#155d8d] hover:underline disabled:text-slate-300 disabled:no-underline";
const PREVIEW_ROWS = 6;
const SHOWN_CANDIDATES = 5;
/** A decision reaching at least this many mentions is called out as broad before it is saved. */
const BROAD = 10;

const ICONS: Record<DecisionAction, typeof Check> = { keep: Check, correct: ArrowLeftRight, policy: Scale, exception: Split, scope: Maximize2, defer: Clock };
/** Short visible labels for the governance row; the full label is the accessible name and tooltip. */
const SHORT: Partial<Record<DecisionAction, string>> = { policy: "Policy", exception: "Exception", scope: "Scope", defer: "Defer" };
const FULL: Partial<Record<DecisionAction, string>> = { policy: "Choose policy / authority", exception: "Add exception", scope: "Authorize scope", defer: "Defer" };

type Stage = "incomplete" | "ready" | "previewing" | "error" | "previewed";
const STAGE: Record<Stage, string> = {
  incomplete: "Draft · incomplete",
  ready: "Draft · not previewed",
  previewing: "Previewing…",
  error: "Preview failed",
  previewed: "Previewed · not saved",
};

function Counts({ plan, testId, hideZero = false }: { plan?: RepairPlan; testId: string; hideZero?: boolean }) {
  if (!plan) return null;
  return <span data-testid={testId} className="inline-flex flex-wrap gap-x-2.5 gap-y-0.5 text-[12px]">
    {OUTCOME_ORDER.map((status) => <span key={status} data-testid={`${testId}-${status}`} data-count={plan.counts[status]} title={OUTCOME[status].help}
      className={cx("inline-flex items-center gap-1", plan.counts[status] ? "font-semibold text-slate-700" : hideZero ? "sr-only" : "text-slate-400")}>
      <span className="h-1.5 w-1.5 rounded-full" style={{ background: OUTCOME[status].color }} aria-hidden="true" />{OUTCOME[status].label} {plan.counts[status]}
    </span>)}
  </span>;
}

function History({ decision }: { decision: ReferenceDecision }) {
  const versions = useQuery({ queryKey: ["reference-plan", "versions", decision.id, decision.version], queryFn: () => referencePlanApi.versions(decision.id) });
  return <ol data-testid={`decision-history-${decision.id}`} className="m-0 mt-0.5 list-none space-y-0.5 p-0 text-[12px] text-slate-500">
    {(versions.data ?? []).map((version) => <li key={version.version}>v{version.version} · {version.action} · {version.status} · {version.actor}: {version.reason}</li>)}
  </ol>;
}

/**
 * View 3's decision bar, always visible above the form: the two ordinary corrections as primary
 * choices, and the governance decisions labelled beside them (never behind a menu). It sets the
 * action the form shows controls for; it decides nothing by itself.
 */
export function DecisionMenu({ onChoose }: { onChoose?: (action: DecisionAction) => void }) {
  const governance = useGovernance();
  if (!governance?.caseData) return null;
  const occurrence = governance.caseData.occurrences.find((item) => item.id === governance.selectedOccurrenceId);
  const active = governance.action ?? (occurrence ? defaultAction(governance.caseData, occurrence) : null);
  const button = (id: DecisionAction, primary: boolean) => {
    const item = ACTIONS.find((entry) => entry.id === id)!;
    const Icon = ICONS[id];
    const on = active === id;
    return <button key={id} type="button" title={`${FULL[id] ?? item.label}: ${item.help}`} aria-label={FULL[id] ?? item.label} aria-pressed={on} data-testid={`decision-action-${id}`}
      onClick={() => { governance.setAction(id); onChoose?.(id); }}
      className={cx("inline-flex items-center justify-center gap-1.5 rounded-lg font-semibold transition-colors", ui.focus,
        primary ? "h-9 px-3 text-[14px]" : "h-8 flex-1 px-1.5 text-[13px]",
        on ? "bg-[#1f5fb0] text-white shadow-sm" : primary ? "bg-slate-100 text-slate-800 hover:bg-slate-200" : "text-slate-600 hover:bg-slate-100 hover:text-slate-900")}>
      <Icon size={primary ? 16 : 14} aria-hidden="true" />{primary ? item.label : SHORT[id]}
    </button>;
  };
  return <div role="toolbar" aria-label="Decision" data-testid="decision-menu" className="px-4 pb-2">
    <div className="grid grid-cols-2 gap-2">{button("keep", true)}{button("correct", true)}</div>
    <div className="mt-1 flex items-center gap-0.5 rounded-lg bg-slate-50 p-0.5" role="group" aria-label="Governance decisions">
      {button("policy", false)}{button("exception", false)}{button("scope", false)}{button("defer", false)}
    </div>
  </div>;
}

type Candidate = { key: string; label: PlanLabel; support?: TargetSupport; ai?: { source: string; score: number } };

/** Entities to choose from, as cards: who supports each (the marks of View 2), AI candidates with
 *  their model score, and a target missing from the knowledge base. Filterable when there are many. */
function CandidatePicker({ candidates, selected, onPick, legend, names, panelSize, allowMissing, missingDescription, onMissing, ariaLabel, current }: {
  candidates: Candidate[]; selected: string; onPick: (key: string) => void; legend: Map<string, OverlayTarget>; names: (source: string) => string;
  panelSize?: number; allowMissing: boolean; missingDescription: string; onMissing: (text: string) => void; ariaLabel: string; current?: PlanLabel;
}) {
  // Two entities with the same name (or the current one's name) are told apart by their KB id.
  const nameCounts = new Map<string, number>();
  for (const name of [...candidates.map((item) => entityName(item.label)), ...(current ? [entityName(current)] : [])]) nameCounts.set(name, (nameCounts.get(name) ?? 0) + 1);
  const display = (label: PlanLabel) => ((nameCounts.get(entityName(label)) ?? 0) > 1 && label.id ? `${entityName(label)} (${label.id})` : entityName(label));
  const [query, setQuery] = useState("");
  const [all, setAll] = useState(false);
  const needle = query.trim().toLowerCase();
  const matching = candidates.filter((item) => !needle || entityName(item.label).toLowerCase().includes(needle) || (item.label.id ?? "").toLowerCase() === needle);
  const shown = all || needle ? matching : matching.slice(0, SHOWN_CANDIDATES);
  const card = (key: string, body: ReactNode, testId = "candidate-card") => {
    const on = selected === key;
    return <button key={key} type="button" role="radio" aria-checked={on} data-testid={testId} data-key={key} onClick={() => onPick(key)}
      className={cx("flex w-full items-start gap-2.5 rounded-lg px-3 py-2 text-left transition-colors", ui.focus,
        on ? "bg-[#e8f1fa] shadow-[inset_0_0_0_2px_#1f5fb0]" : "bg-slate-50 hover:bg-slate-100")}>
      {body}
      <span className={cx("ml-auto mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full", on ? "bg-[#1f5fb0] text-white" : "border border-slate-300 bg-white")}>{on && <Check size={13} aria-hidden="true" />}</span>
    </button>;
  };
  return <div role="radiogroup" aria-label={ariaLabel} className="mt-2 space-y-1.5">
    {candidates.length > SHOWN_CANDIDATES && <label className="flex items-center gap-2 rounded-md bg-white px-2.5 py-1.5 shadow-[inset_0_0_0_1px_#e2e8f0]">
      <Search size={14} className="text-slate-400" aria-hidden="true" />
      <input data-testid="candidate-search" aria-label="Search candidate entities" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search the candidates"
        className="min-w-0 flex-1 bg-transparent text-[13.5px] outline-none" />
    </label>}
    {shown.map((item) => card(item.key, <>
      <TargetSwatch target={legend.get(item.key)} />
      <span className="min-w-0">
        <strong className="block text-[14px] font-semibold leading-snug text-slate-900" title={labelText(item.label)}>{display(item.label)}</strong>
        {item.label.description && <span className="block text-[12.5px] text-slate-500">{item.label.description}</span>}
        <span className="mt-0.5 flex flex-wrap items-center gap-x-2.5 gap-y-0.5 text-[12.5px] text-slate-600">
          {item.support?.sources.map((source) => <span key={source.source} className="inline-flex items-center gap-1"><SourceMark ai={source.ai} size={9} />{names(source.source)}</span>)}
          {item.support && item.support.annotators > 0 && panelSize && <span className="inline-flex items-center gap-1"><Pips n={item.support.annotators} size={panelSize} label={`${item.support.annotators} of ${panelSize} annotators`} />{item.support.annotators} of {panelSize} annotators</span>}
          {item.ai && <span className="inline-flex items-center gap-1 text-slate-500"><SourceMark ai size={9} muted />{names(item.ai.source)} candidate · score {item.ai.score.toFixed(2)}</span>}
          {!item.support?.sources.length && !item.support?.annotators && !item.ai && <span className="text-slate-400">no source proposes it</span>}
        </span>
      </span>
    </>))}
    {!needle && matching.length > SHOWN_CANDIDATES && <button type="button" data-testid="candidate-more" className={cx("text-[13px]", ui.link)} onClick={() => setAll(!all)}>
      {all ? "Fewer candidates" : `${matching.length - SHOWN_CANDIDATES} more candidates`}</button>}
    {needle && !matching.length && <p className={cx("m-0", ui.meta)}>No candidate matches “{query}”.</p>}
    {allowMissing && card(MISSING, <>
      <TargetSwatch />
      <span className="min-w-0 flex-1">
        <strong className="block text-[14px] font-semibold text-slate-900">Not in the knowledge base</strong>
        <span className="block text-[12.5px] text-slate-500">Describe the intended entity; no id is created.</span>
      </span>
    </>, "candidate-missing")}
    {allowMissing && selected === MISSING && <input aria-label="Describe the missing target" className={field} value={missingDescription} onChange={(event) => onMissing(event.target.value)} placeholder="The entity this mention means" />}
  </div>;
}

function DecisionForm({ caseData, occurrence }: { caseData: PlanCase; occurrence: PlanOccurrence }) {
  const governance = useGovernance()!;
  const action = governance.action ?? defaultAction(caseData, occurrence);
  // Memoised: a fresh grouping each render would rebuild the candidate draft every render.
  const grouping = useMemo(() => groupingByKey(caseData, governance.groupingKey), [caseData, governance.groupingKey]);
  const group: GroupScope | null = useMemo(() => {
    const value = groupOf(grouping, occurrence);
    return { feature: grouping.feature, value: value.value, label: `${grouping.label}: ${value.label}`, grouping: grouping.key };
  }, [grouping, occurrence]);
  const kinds = actionKinds(action, caseData);
  const fresh = () => applyAction(emptyForm(caseData), action, group, kinds);
  const [form, setForm] = useState<DecisionForm>(fresh);
  const [formAction, setFormAction] = useState(action);
  if (formAction !== action) { setFormAction(action); setForm((current) => applyAction(current, action, group, kinds)); }
  const names = useSourceNames();
  const [attempted, setAttempted] = useState(false);
  const [allRows, setAllRows] = useState(false);
  const update = (patch: Partial<DecisionForm>) => setForm((current) => ({ ...current, ...patch }));
  const aiCandidates = useMemo(() => {
    const own = new Set(labelOptions(caseData, occurrence).map((option) => option.key));
    // AI candidates beyond the sources' own labels: further targets an ordinary correction can pick.
    return candidateLabels(occurrence).filter((candidate) => !own.has(labelKey(candidate.label)))
      .map((candidate) => ({ key: labelKey(candidate.label), label: candidate.label, sources: [] as string[], source: candidate.source, score: candidate.score }));
  }, [caseData, occurrence]);
  const sources = useMemo(() => sourceNames(caseData), [caseData]);
  const linkable = useMemo(() => otherSources(caseData), [caseData]);
  const roles = useMemo(() => new Map(sourceRoles(caseData).map((role) => [role.name, role])), [caseData]);
  const legend = useMemo(() => targetLegend(caseData), [caseData]);
  const targets = useMemo(() => interpretationTargets(caseData, occurrence), [caseData, occurrence]);
  const { draft: candidate, errors } = useMemo(() => buildDraft(form, caseData, occurrence, "reviewer", group, aiCandidates), [form, caseData, occurrence, group, aiCandidates]);
  const { draft, setDraft, setFormDirty, delta, previewPending, previewError, plan, save, setHighlight, selectOccurrence } = governance;

  // Preview is an explicit step, and Save saves exactly what was previewed: any edit withdraws it.
  const candidateKey = JSON.stringify(candidate);
  const previewed = Boolean(draft) && JSON.stringify(draft) === candidateKey;
  const lastCandidate = useRef(candidateKey);
  useEffect(() => {
    if (lastCandidate.current === candidateKey) return;
    lastCandidate.current = candidateKey;
    setDraft(null);
  }, [candidateKey, setDraft]);
  useEffect(() => () => setDraft(null), [setDraft]);
  // Typed text counts as unsaved work, previewed or not, so leaving asks first.
  const dirty = Boolean(form.rationale.trim() || form.justification.trim() || form.contextText.trim() || form.missingDescription.trim());
  useEffect(() => { setFormDirty(dirty); }, [dirty, setFormDirty]);
  useEffect(() => () => setFormDirty(false), [setFormDirty]);
  const reset = () => { setForm(fresh()); setAttempted(false); setDraft(null); };
  // The consequences are read before saving: once a preview arrives, bring it into view.
  const previewBox = useRef<HTMLDivElement>(null);
  const previewReady = previewed && Boolean(plan) && !previewPending;
  useEffect(() => { if (previewReady) previewBox.current?.scrollIntoView?.({ block: "nearest", behavior: "smooth" }); }, [previewReady]);

  const reaching = governance.savedPlan?.outcomes.find((outcome) => outcome.occurrence_id === occurrence.id);
  const broader = [...new Set([...(reaching?.decided_by ?? []), ...(reaching?.blocked.map((block) => block.decision_id) ?? [])])]
    .map((id) => governance.decisions.find((decision) => decision.id === id && decision.status === "active"))
    .filter((decision): decision is ReferenceDecision => Boolean(decision) && decision!.scope.kind !== "annotation");
  const surfaceOf = (item: PlanOccurrence) => item.surface.trim().toLowerCase();
  const sameText = caseData.occurrences.filter((item) => surfaceOf(item) === surfaceOf(occurrence));
  /** The mentions a scope choice would reach, as far as the browser can tell (similar contexts: at preview). */
  const reachOf = (choice: ScopeChoice): PlanOccurrence[] | null => {
    if (choice === "annotation") return [occurrence];
    if (choice === "document") return sameText.filter((item) => item.document_id === occurrence.document_id);
    if (choice === "group") return sameText.filter((item) => groupOf(grouping, item).value === group.value);
    if (choice === "corpus") return sameText;
    if (choice === "context") return form.contextText.trim()
      ? sameText.filter((item) => `${item.context.left ?? ""} ${item.surface} ${item.context.right ?? ""}`.toLowerCase().includes(form.contextText.trim().toLowerCase())) : null;
    return null;
  };
  const scopeChoices: Array<{ id: ScopeChoice; label: string }> = [
    { id: "annotation", label: "This mention" },
    { id: "document", label: "This document" },
    ...(group.feature ? [{ id: "group" as const, label: `This ${group.label}` }] : []),
    { id: "context", label: "Context contains…" },
    { id: "similar", label: "Similar contexts" },
    { id: "corpus", label: `Every “${occurrence.surface}”` },
  ];
  const reach = reachOf(form.scope)?.filter((item) => !form.exceptions.includes(item.id)) ?? null;
  const inScope = reachOf(form.scope) ?? sameText;
  const kindId = kindIdOf(form);
  const current = currentLabel(caseData, occurrence);
  const alternatives = targets.filter((target) => !target.current);
  const conflicts = (plan?.outcomes ?? []).filter((outcome) => outcome.status === "conflicting");
  const showErrors = attempted || dirty;
  const stage: Stage = !previewed ? (candidate ? "ready" : "incomplete") : previewPending ? "previewing" : previewError ? "error" : "previewed";
  const changed = delta.filter(({ after }) => after.status === "changed");
  const governanceAction = action === "policy" || action === "exception" || action === "scope" || action === "defer";
  const byKey = new Map(targets.map((target) => [target.key, target]));

  /** Entities to choose: what the sources (and annotators) give, most supported first, then AI candidates. */
  const pickable = (includeCurrent: boolean): Candidate[] => {
    const own = labelOptions(caseData, occurrence).filter((option) => includeCurrent || option.key !== labelKey(current));
    const fromSources: Candidate[] = own.map((option) => ({ key: option.key, label: option.label, support: byKey.get(option.key) }))
      .sort((a, b) => (b.support ? b.support.sources.length + b.support.annotators : 0) - (a.support ? a.support.sources.length + a.support.annotators : 0));
    const panelOnly: Candidate[] = targets.filter((target) => !target.current && !own.some((option) => option.key === target.key))
      .map((target) => ({ key: target.key, label: target.label, support: target }));
    return [...fromSources, ...panelOnly, ...aiCandidates.map((item) => ({ key: item.key, label: item.label, ai: { source: item.source, score: item.score } }))];
  };
  const labelFor = (key: string) => pickable(true).find((item) => item.key === key)?.label;
  const changeKey = kindId === "nil" ? NIL_KEY : form.kind === "explicit_label" ? form.labelKey : "";
  const pickChange = (key: string) => setForm((currentForm) => (key === NIL_KEY ? withKind(currentForm, "nil") : { ...withKind(currentForm, "explicit_label"), labelKey: key }));
  const changePicker = <CandidatePicker ariaLabel="Change to" current={current} legend={legend} names={names} panelSize={occurrence.panel?.size} candidates={pickable(false)}
    selected={changeKey} onPick={pickChange} allowMissing missingDescription={form.missingDescription} onMissing={(text) => update({ missingDescription: text })} />;
  // The rationale is asked for once the decision itself is made.
  const chosen = action !== "correct" || Boolean(changeKey);

  const sentence = (() => {
    const what: Record<KindId, ReactNode> = {
      confirm_current: <>Keep <strong>{entityName(current)}</strong></>,
      explicit_label: form.labelKey === MISSING ? <>Mark as missing from the knowledge base</> : form.labelKey ? <>Change to <strong>{entityName(labelFor(form.labelKey))}</strong></> : <>Change the entity</>,
      nil: <>Mark as <strong>no entity (NIL)</strong></>,
      select_reference: <>Follow <strong>{form.reference ? names(form.reference) : "a source"}</strong></>,
      nil_policy: form.nilPolicy === "keep_nil" ? <>Keep mentions with no entity as <strong>NIL</strong></> : <>Link mentions with no entity from <strong>{form.sources.length ? form.sources.map(names).join(" → ") : "chosen sources"}</strong></>,
      forbid_label: <>Rule out <strong>{form.labelKey ? entityName(labelFor(form.labelKey)) : "an entity"}</strong></>,
      defer: <>Leave this mention <strong>unresolved</strong> for now</>,
    };
    const where = form.scope === "annotation" ? "this mention" : scopeText(scopeOf(form, occurrence, group), caseData);
    return <>{what[kindId]} <span className="text-slate-500">· {where}{form.exceptions.length ? `, except ${form.exceptions.length}` : ""}</span></>;
  })();

  const scopeBlock = <div className="mt-3">
    <p className={cx("m-0 mb-1.5", ui.label)}>Applies to <span data-testid="scope-legend" className="font-normal text-slate-500">· bar: share of the {sameText.length} “{occurrence.surface}” mentions</span></p>
    <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label="Scope">
      {scopeChoices.map((item) => {
        const count = reachOf(item.id)?.length;
        const share = count !== undefined ? count / Math.max(1, sameText.length) : null;
        return <button key={item.id} type="button" role="radio" aria-checked={form.scope === item.id} aria-label={item.label} data-testid={`scope-choice-${item.id}`} data-share={share?.toFixed(2)}
          className={cx(chip(form.scope === item.id), "relative overflow-hidden pb-1.5")} onClick={() => update({ scope: item.id, exceptions: [] })}>
          {item.label}{count !== undefined && <span className={cx("tabular-nums", form.scope === item.id ? "text-[#1f5fb0]" : "text-slate-400")}>{count}</span>}
          {/* Reach: the share of this text's mentions the scope covers (unknown until preview for similar contexts). */}
          <span aria-hidden="true" className="absolute inset-x-2.5 bottom-[3px] h-[3px] rounded-full bg-slate-100">
            {share !== null ? <span className="block h-full rounded-full" style={{ width: `${Math.max(share ? 6 : 0, share * 100)}%`, background: "#1f5fb0", opacity: form.scope === item.id ? 1 : 0.55 }} />
              : <span className="block h-full w-full rounded-full bg-[repeating-linear-gradient(90deg,#cbd5e1_0_3px,transparent_3px_6px)]" />}
          </span>
        </button>;
      })}
    </div>
    {form.scope === "context" && <label className={cx("mt-2 block", ui.label)}>Text that must appear around the mention
      <input aria-label="Context text" className={field} value={form.contextText} onChange={(event) => update({ contextText: event.target.value })} /></label>}
    {form.scope === "corpus" && <label className={cx("mt-2 block", ui.label)}>Why one decision should govern every “{occurrence.surface}” mention <span className="font-normal text-slate-400">required</span>
      <textarea aria-label="Justification for applying to every mention" className={field} rows={2} value={form.justification} onChange={(event) => update({ justification: event.target.value })} /></label>}
    <p data-testid="scope-reach" data-reach={reach?.length ?? ""} data-broad={reach && reach.length >= BROAD ? "true" : undefined} className={cx("m-0 mt-2 flex flex-wrap items-center gap-x-2 gap-y-1", ui.meta)}>
      {reach ? <span className={reach.length >= BROAD ? "font-semibold text-slate-800" : undefined}>
        Reaches {reach.length} of {sameText.length} mentions of “{occurrence.surface}”{reach.length >= BROAD ? ": a broad decision, so check its preview before saving" : ""}</span>
        : <span>Its reach is computed when you preview.</span>}
      {reach && reach.length > 1 && <button type="button" data-testid="show-reach" className={cx("inline-flex items-center gap-1", ui.link)}
        onClick={() => setHighlight({ label: "within the scope", ids: reach.map((item) => item.id) })}><Eye size={13} aria-hidden="true" />Show in Views 2 and 4</button>}
    </p>
    {form.scope !== "annotation" && <details data-testid="scope-exclusions" className="group mt-1">
      <Summary className="text-[12.5px]">Leave out specific mentions{form.exceptions.length ? ` (${form.exceptions.length} left out)` : ""}</Summary>
      <div className="flex flex-wrap gap-1.5" aria-label="Exceptions">
        {inScope.map((item) => { const on = form.exceptions.includes(item.id); return <button key={item.id} type="button" aria-pressed={on} title={item.id}
          className={chip(on)} onClick={() => update({ exceptions: on ? form.exceptions.filter((id) => id !== item.id) : [...form.exceptions, item.id] })}>
          <span className="max-w-[16rem] truncate">…{(item.context.left ?? "").slice(-18)}<strong>{item.surface}</strong>{(item.context.right ?? "").slice(0, 18)}…</span></button>; })}
      </div>
    </details>}
  </div>;

  const narrowScope = <p data-testid={form.scope === "annotation" ? "scope-this-mention" : "scope-summary"} className={cx("m-0 mt-3", ui.meta)}>
    Applies to {form.scope === "annotation" ? "this mention only" : scopeText(scopeOf(form, occurrence, group), caseData)}.{" "}
    <button type="button" className={ui.link} onClick={() => governance.setAction("scope")}>{form.scope === "annotation" ? "Authorize a wider scope" : "Change scope"}</button>
  </p>;

  const kindSwitch = (choices: KindId[]) => choices.length > 1 && <div className="mt-3 inline-flex flex-wrap rounded-lg bg-slate-100 p-0.5" role="group" aria-label="Decision kind">
    {choices.map((id) => <button key={id} type="button" aria-pressed={kindId === id} onClick={() => setForm((currentForm) => withKind(currentForm, id))}
      className={cx("rounded-md px-2.5 py-1 text-[13px] font-semibold", ui.focus, kindId === id ? "bg-white text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-800")}>{KIND_CHOICE[id]}</button>)}
  </div>;

  const kindControls = <>
    {kindId === "select_reference" && <div className="mt-2.5 flex flex-wrap gap-1.5" role="radiogroup" aria-label="Source to follow">
      {[...sources].sort((a, b) => Number(roles.get(a)?.ai) - Number(roles.get(b)?.ai)).map((name) => { const role = roles.get(name); return <button key={name} type="button" role="radio" data-testid={`source-chip-${name}`}
        aria-checked={form.reference === name} title={role ? `${roleName(role)}${role.description ? ` — ${role.description}` : ""}` : undefined} className={chip(form.reference === name)} onClick={() => update({ reference: name })}>
        <SourceMark ai={Boolean(role?.ai)} size={9} />{names(name)}{role?.kind === "working" && <span className="text-[11.5px] font-normal text-slate-500">under review</span>}</button>; })}
    </div>}
    {kindId === "nil_policy" && <div className="mt-2.5">
      <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label="NIL policy">
        <button type="button" role="radio" aria-checked={form.nilPolicy === "keep_nil"} className={chip(form.nilPolicy === "keep_nil")} onClick={() => update({ nilPolicy: "keep_nil" })}>Keep NIL</button>
        {linkable.length > 0 && <button type="button" role="radio" aria-checked={form.nilPolicy === "link_from_sources"} className={chip(form.nilPolicy === "link_from_sources")} onClick={() => update({ nilPolicy: "link_from_sources" })}>Link from sources</button>}
      </div>
      {form.nilPolicy === "link_from_sources" && <div className="mt-2 flex flex-wrap items-center gap-1.5" aria-label="Sources in order">
        <span className={ui.meta}>In order:</span>
        {linkable.map((name) => { const position = form.sources.indexOf(name); return <button key={name} type="button" aria-pressed={position >= 0} title={roles.get(name) ? roleName(roles.get(name)!) : undefined} className={chip(position >= 0)}
          onClick={() => update({ sources: position >= 0 ? form.sources.filter((item) => item !== name) : [...form.sources, name] })}>
          {position >= 0 ? <span className="tabular-nums">{position + 1}.</span> : <SourceMark ai={Boolean(roles.get(name)?.ai)} size={9} />}{names(name)}</button>; })}
      </div>}
    </div>}
    {kindId === "forbid_label" && <CandidatePicker ariaLabel="Entity to rule out" current={current} legend={legend} names={names} panelSize={occurrence.panel?.size} candidates={pickable(true)}
      selected={form.labelKey} onPick={(key) => update({ labelKey: key })} allowMissing={false} missingDescription="" onMissing={() => undefined} />}
    {(kindId === "explicit_label" || kindId === "nil") && changePicker}
  </>;

  return <div data-testid="authority-decision-form" data-stage={stage} className={ui.body}>
    {action === "keep" && <div data-testid="keep-summary" className="mt-1">
      <p className="m-0 flex flex-wrap items-center gap-2 text-[14px] text-slate-800">
        <TargetSwatch target={legend.get(labelKey(current))} />Keep <strong className="font-semibold">{entityName(current)}</strong> for this mention.</p>
      {alternatives.length > 0 && <div data-testid="keep-alternatives" className="mt-1.5 flex flex-wrap items-center gap-1.5">
        <span className={ui.meta}>Instead:</span>
        {alternatives.map((target) => <span key={target.key} className="inline-flex items-center gap-1.5 rounded-full bg-slate-50 px-2 py-0.5 text-[12.5px] text-slate-700"
          title={[...target.sources.map((source) => names(source.source)), ...(target.annotators ? [`${target.annotators} annotator${target.annotators === 1 ? "" : "s"}`] : [])].join(", ")}>
          <TargetSwatch target={legend.get(target.key)} size={13} />{entityName(target.label)}
          {target.sources.map((source) => <SourceMark key={source.source} ai={source.ai} size={8} />)}
          {target.annotators > 0 && occurrence.panel && <Pips n={target.annotators} size={occurrence.panel.size} label={`${target.annotators} of ${occurrence.panel.size} annotators`} />}
        </span>)}
      </div>}
    </div>}

    {action === "correct" && <div className="mt-1">
      <p className={cx("m-0 flex items-center gap-2", ui.meta)}>Now: <TargetSwatch target={legend.get(labelKey(current))} size={14} /><span className="font-semibold text-slate-700">{entityName(current)}</span></p>
      {changePicker}
      {kindId === "nil" && <p data-testid="nil-meaning" className={cx("m-0 mt-1.5", ui.meta)}>NIL keeps this as a mention with no entity in the knowledge base; it does not remove the mention.</p>}
    </div>}

    {governanceAction && <div data-testid="decision-sentence" className="mt-1 rounded-lg bg-slate-50 px-3 py-2.5 text-[14px] leading-snug text-slate-800">{sentence}</div>}
    {action === "exception" && <p data-testid="exception-context" className={cx("m-0 mt-2", ui.meta)}>
      {broader.length ? <>Exception to: {broader.map((decision) => <span key={decision.id} className="mr-1 inline-block rounded bg-slate-100 px-1.5 text-slate-700">{describeDecision(decision, caseData)}</span>)}</>
        : "No broader saved decision reaches this mention yet; an exception matters once one does."}
    </p>}
    {action === "policy" && <>{kindSwitch(kinds)}{KIND_HELP[kindId] && <p data-testid="kind-help" className={cx("m-0 mt-1.5", ui.meta)}>{KIND_HELP[kindId]}</p>}{kindControls}</>}
    {action === "exception" && <>{kindSwitch(kinds)}{kindId !== "confirm_current" && kindControls}</>}
    {action === "scope" && <>
      <label className={cx("mt-3 flex items-center gap-2", ui.meta)}>Decision
        <select aria-label="Decision kind to authorize" value={kindId} onChange={(event) => setForm((currentForm) => withKind(currentForm, event.target.value as KindId))}
          className="rounded-md border border-slate-200 bg-white px-1.5 py-1 text-[13px] text-slate-700">
          {kinds.map((id) => <option key={id} value={id}>{KIND_CHOICE[id]}</option>)}
        </select>
      </label>
      {kindControls}
    </>}
    {action === "policy" || action === "scope" ? scopeBlock : chosen && narrowScope}

    {chosen && <label className={cx("mt-3 block", ui.label)}>Why? <span className="font-normal text-slate-400">required</span>
      <textarea aria-label="Rationale" className={field} rows={form.rationale ? 2 : 1} value={form.rationale} onChange={(event) => update({ rationale: event.target.value })}
        placeholder={action === "exception" && broader.length ? "Why this mention is an exception" : "The evidence that settles it"} /></label>}

    {showErrors && errors.length > 0 && <ul data-testid="decision-form-errors" aria-live="polite" className="m-0 mt-2 list-disc pl-4 text-[12.5px] text-[#7a4a00]">{errors.map((error) => <li key={error}>{error}</li>)}</ul>}

    {previewed && <div ref={previewBox} data-testid="reference-preview" aria-busy={previewPending || undefined} className="mt-3 rounded-lg bg-slate-50 px-3 py-2.5">
      {previewError ? <p role="alert" data-testid="reference-preview-error" className="m-0 text-red-700">{previewError}</p> : plan && <>
        <p data-testid="preview-delta-count" className="m-0 flex flex-wrap items-baseline gap-x-2 text-[14px] text-slate-800">
          <span><strong className="tabular-nums">{changed.length}</strong> {changed.length === 1 ? "mention would change" : "mentions would change"}</span>
          <span className={ui.meta}>{delta.length} {delta.length === 1 ? "outcome differs" : "outcomes differ"} from the saved plan{previewPending ? " · updating…" : ""}</span>
        </p>
        {changed.length >= BROAD && <p data-testid="preview-broad" className="m-0 mt-1 text-[12.5px] font-semibold text-slate-800">A broad change: check the affected mentions before saving.</p>}
        <ConsequenceSummary saved={governance.savedPlan} plan={plan} delta={delta} legend={legend} onShow={(label, ids) => setHighlight({ label, ids })}>
          <div className="pl-[5rem]"><Counts plan={plan} testId="preview-counts" hideZero /></div>
        </ConsequenceSummary>
        <details data-testid="preview-list" className="group mt-1">
        <Summary className="py-1 text-[12.5px]">Which mentions</Summary>
        <ul className="m-0 list-none space-y-1 p-0 text-[13px]" aria-label="Previewed consequences">
          {(allRows ? delta : delta.slice(0, PREVIEW_ROWS)).map(({ before, after }) => {
            const member = caseData.occurrences.find((item) => item.id === after.occurrence_id);
            return <li key={after.occurrence_id} data-testid={`preview-delta-${after.occurrence_id}`} data-status={after.status} className="flex flex-wrap items-center gap-x-1.5" title={after.reason}>
              <TargetSwatch target={legend.get(labelKey(after.current))} size={13} />
              {after.proposed && after.status !== "retained" && after.status !== "blocked" ? <><span aria-hidden="true" className="text-slate-400">→</span><TargetSwatch target={legend.get(labelKey(after.proposed))} size={13} />
                <span data-testid="preview-delta-target" className="font-semibold text-slate-800">{labelText(after.proposed)}</span></>
                : <strong style={{ color: OUTCOME[after.status].color }}>{OUTCOME[after.status].label}</strong>}
              {before && before.status !== "retained" && <span className="text-slate-400">(was {OUTCOME[before.status].label.toLowerCase()})</span>}
              <button type="button" className={cx("min-w-0 max-w-full truncate text-slate-500 hover:text-[#155d8d] hover:underline", ui.focus)} onClick={() => selectOccurrence(after.occurrence_id)}>
                …{(member?.context.left ?? "").slice(-16)}<strong className="text-slate-700">{member?.surface}</strong>{(member?.context.right ?? "").slice(0, 16)}…</button>
            </li>;
          })}
        </ul>
        {delta.length > PREVIEW_ROWS && <button type="button" className={cx("mt-1 text-[12.5px]", ui.link)} onClick={() => setAllRows(!allRows)}>{allRows ? `Show the first ${PREVIEW_ROWS}` : `Show all ${delta.length}`}</button>}
        </details>
        <div className="mt-0.5 flex flex-wrap gap-x-3">
          {delta.length > 0 && <button type="button" data-testid="show-affected" className={cx("inline-flex items-center gap-1 text-[12.5px]", ui.link)}
            onClick={() => setHighlight({ label: "affected by the draft", ids: delta.map(({ after }) => after.occurrence_id) })}><Eye size={13} aria-hidden="true" />Show in Views 2 and 4</button>}
        </div>
        {conflicts.length > 0 && <div data-testid="preview-conflicts" className="mt-1.5 text-[12.5px] text-[#7a4a00]">
          {conflicts.map((outcome) => <p key={outcome.occurrence_id} className="m-0">Conflict at {outcome.occurrence_id}: {outcome.conflicting.map((c) => `${c.decision_id} wants ${labelText(c.proposed)}${c.contradicted_by ? ` (forbidden by ${c.contradicted_by.join(", ")})` : ""}`).join(" vs ")}</p>)}
        </div>}
        {plan.warnings.length > 0 && <ul className={cx("m-0 mt-1 list-disc pl-4", ui.meta)}>{plan.warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul>}
      </>}
    </div>}

    <div className="sticky bottom-0 z-[1] -mx-4 mt-3 bg-white/95 px-4 pb-1 pt-2 shadow-[0_-1px_0_#eef2f6] backdrop-blur-sm">
      <div className="flex flex-wrap items-center gap-2">
        <span data-testid="decision-stage" role="status" className={cx("inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[12.5px] font-semibold",
          stage === "previewed" ? "bg-[#e8f1fa] text-[#123f73]" : stage === "error" ? "bg-red-50 text-red-700" : "bg-slate-100 text-slate-600")}>
          <span className={cx("h-1.5 w-1.5 rounded-full", stage === "previewed" ? "bg-[#1f5fb0]" : stage === "error" ? "bg-red-600" : "bg-slate-400")} aria-hidden="true" />{STAGE[stage]}
        </span>
        <span className="ml-auto" />
        <button type="button" onClick={reset} className={cx("rounded-md px-2 py-1.5 text-[13px] text-slate-600 hover:bg-slate-100", ui.focus)}>Clear</button>
        <button type="button" data-testid="preview-reference-decision" disabled={!candidate || previewed} hidden={previewed}
          onClick={() => { setAttempted(true); if (candidate) setDraft(candidate); }}
          className={cx("rounded-md px-3.5 py-1.5 text-[13.5px] font-semibold disabled:cursor-not-allowed", ui.focus,
            previewed ? "text-slate-400" : "bg-[#1f5fb0] text-white hover:bg-[#184f94] disabled:bg-slate-200 disabled:text-slate-500")}>Preview</button>
        <button type="button" data-testid="save-reference-decision" disabled={!previewed || previewPending || Boolean(previewError) || save.isPending}
          onClick={() => draft && save.mutate(draft, { onSuccess: reset })}
          className={cx("rounded-md px-3.5 py-1.5 text-[13.5px] font-semibold disabled:cursor-not-allowed", ui.focus,
            previewed ? "bg-[#1f5fb0] text-white hover:bg-[#184f94]" : "text-slate-400")}>Save decision</button>
      </div>
      <p data-testid="decision-status-note" className="m-0 mt-0.5 truncate text-right text-[12px] text-slate-500" title="Saving records a versioned decision you can undo; it never changes an annotation.">Saves a decision only; applying repairs is not available yet.</p>
    </div>
  </div>;
}

/**
 * View 3 for a bridged planner case: choose an action, make the one choice it needs, preview the
 * consequences (never saved), then save a versioned decision that can be undone or retracted.
 * Saved decisions define the plan; nothing here edits annotations or the entity-correction boundary.
 */
export function AuthorityDecisionPanel() {
  const governance = useGovernance();
  const [historyOpen, setHistoryOpen] = useState<string | null>(null);
  // Saved decisions stay out of the way until asked for, or until one is saved here.
  const [savedOpen, setSavedOpen] = useState(false);
  const count = governance?.decisions.length ?? 0;
  const seen = useRef(count);
  useEffect(() => { if (count > seen.current) setSavedOpen(true); seen.current = count; }, [count]);
  if (!governance) return null;
  const { caseData, selectedOccurrenceId, decisions, savedPlan, undo, retract, notice, clearNotice, error } = governance;
  if (error) return <p role="alert" className="p-3 text-[13px] text-red-700">Reference planner unavailable: {String(error)}</p>;
  if (!caseData) return <p className="p-3 text-[13px] text-slate-500">Loading reference planner…</p>;
  const occurrence = caseData.occurrences.find((item) => item.id === selectedOccurrenceId);
  const active = decisions.filter((decision) => decision.status === "active").length;
  return <div data-testid="authority-decision-panel" className="pb-1">
    {occurrence ? <DecisionForm key={occurrence.id} caseData={caseData} occurrence={occurrence} /> : <p className="text-[13px] text-slate-500">Select a mention.</p>}
    {notice && <p role="status" data-testid="governance-notice" className="m-0 mt-2 rounded-md bg-slate-100 px-2.5 py-1.5 text-[12.5px] text-slate-700">{notice} <button type="button" className={ui.link} onClick={clearNotice}>dismiss</button></p>}
    <details data-testid="saved-decisions" open={savedOpen} onToggle={(event) => setSavedOpen((event.target as HTMLDetailsElement).open)} aria-label="Saved decisions" className="group mt-2">
      <Summary>Saved decisions <span className="font-normal text-slate-500">{active} active</span></Summary>
      {savedPlan && <p className="m-0 flex flex-wrap items-center gap-x-1.5 text-[12px] text-slate-500">With them: <Counts plan={savedPlan} testId="saved-counts" /></p>}
      {decisions.length === 0 && <p className={cx("m-0 mt-0.5", ui.meta)}>None yet.</p>}
      <ul className="m-0 mt-1.5 list-none space-y-1 p-0">
        {decisions.map((decision) => <li key={decision.id} data-testid={`saved-decision-${decision.id}`} data-status={decision.status} data-version={decision.version}
          className={cx("rounded-md bg-slate-50 px-2.5 py-1.5 text-[13px]", decision.status === "retracted" && "opacity-60")}>
          <div className="flex items-start justify-between gap-2">
            <span className="min-w-0 leading-snug"><span className="text-slate-800">{describeDecision(decision, caseData)}</span><span className="text-slate-500"> · v{decision.version}{decision.status === "active" ? "" : ` · ${decision.status}`}</span></span>
            <span className="flex shrink-0 gap-1.5">
              <button type="button" aria-label={`Undo last change to ${decision.id}`} disabled={decision.version < 2 || undo.isPending} onClick={() => undo.mutate(decision)} className={quiet}>Undo</button>
              <button type="button" aria-label={`Retract ${decision.id}`} disabled={decision.status === "retracted" || retract.isPending} onClick={() => retract.mutate({ decision, reason: "retracted by reviewer" })} className={quiet}><CircleSlash size={12} className="mr-0.5" aria-hidden="true" />Retract</button>
              <button type="button" aria-expanded={historyOpen === decision.id} onClick={() => setHistoryOpen(historyOpen === decision.id ? null : decision.id)} className={quiet}>History</button>
            </span>
          </div>
          {historyOpen === decision.id && <div className="mt-1 pt-1">
            <p className="m-0 text-[12px] text-slate-600">{decision.id} · by {decision.actor}: {decision.rationale}</p>
            <History decision={decision} />
          </div>}
        </li>)}
      </ul>
    </details>
  </div>;
}
