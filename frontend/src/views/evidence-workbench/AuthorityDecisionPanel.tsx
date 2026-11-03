import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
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
  type ScopeChoice,
} from "../../governance/decisionForm";
import { Summary } from "../../components/Disclosure";
import { useGovernance } from "../../governance/context";
import { candidateLabels, currentLabel, groupingByKey, groupOf, sourceRoles } from "../../governance/model";
import { OUTCOME, OUTCOME_ORDER } from "../../governance/outcomeStatus";
import { ui } from "../../governance/ui";
import { roleName, useSourceNames } from "../../governance/vocabulary";
import { referencePlanApi } from "../../services/referencePlanApi";
import type { PlanCase, PlanOccurrence, ReferenceDecision, RepairPlan } from "../../types";
import { cx } from "../../styles/boundaryUi";

const field = "mt-0.5 w-full rounded border border-slate-300 px-2 py-1 text-[12px] focus:border-[#176ca6] focus:outline-none";
const fieldLabel = "mt-2 block text-[11.5px] font-semibold text-slate-700";
const choice = (active: boolean) => cx("rounded border px-2 py-1 text-[12px] font-semibold", active ? "border-[#1f5fb0] bg-[#e8f1fa] text-[#123f73]" : "border-slate-300 bg-white text-slate-700 hover:border-slate-500");
const link = "font-semibold text-[#155d8d] underline underline-offset-2";
const quiet = "px-0.5 text-[11px] text-[#155d8d] underline underline-offset-2 disabled:text-slate-300 disabled:no-underline";
const PREVIEW_ROWS = 8;

/** Draft → Preview → Save: where the reviewer is, and what to do next. Saving never applies a change. */
const STEPS = ["Draft", "Preview", "Save decision"] as const;
type Stage = "incomplete" | "ready" | "previewing" | "error" | "previewed";
const STEP_OF: Record<Stage, number> = { incomplete: 0, ready: 1, previewing: 1, error: 1, previewed: 2 };
const STAGE_TEXT: Record<Stage, string> = {
  incomplete: "Draft · incomplete: fill in what is missing above.",
  ready: "Draft · not previewed: preview it to see what would change.",
  previewing: "Previewing…",
  error: "Preview failed: see the message above, then preview again.",
  previewed: "Previewed · not saved: check what would change, then save the decision.",
};

function Counts({ plan, testId }: { plan?: RepairPlan; testId: string }) {
  if (!plan) return null;
  return <span data-testid={testId} className="inline-flex flex-wrap gap-x-2 gap-y-0.5 text-[11px]">
    {OUTCOME_ORDER.map((status) => <span key={status} data-testid={`${testId}-${status}`} data-count={plan.counts[status]} title={OUTCOME[status].help}
      className={cx("inline-flex items-center gap-1", plan.counts[status] ? "font-semibold text-slate-700" : "text-slate-400")}>
      <span className="h-1.5 w-1.5 rounded-full" style={{ background: OUTCOME[status].color }} aria-hidden="true" />{OUTCOME[status].label} {plan.counts[status]}
    </span>)}
  </span>;
}

function History({ decision }: { decision: ReferenceDecision }) {
  const versions = useQuery({ queryKey: ["reference-plan", "versions", decision.id, decision.version], queryFn: () => referencePlanApi.versions(decision.id) });
  return <ol data-testid={`decision-history-${decision.id}`} className="m-0 mt-0.5 list-none space-y-0.5 p-0 text-[11px] text-slate-500">
    {(versions.data ?? []).map((version) => <li key={version.version}>v{version.version} · {version.action} · {version.status} · {version.actor}: {version.reason}</li>)}
  </ol>;
}

/**
 * View 3's decision menu: one row, always visible for a governed region. It sets the action the
 * decision form shows controls for; it decides nothing by itself.
 */
export function DecisionMenu({ onChoose }: { onChoose?: (action: DecisionAction) => void }) {
  const governance = useGovernance();
  if (!governance?.caseData) return null;
  const occurrence = governance.caseData.occurrences.find((item) => item.id === governance.selectedOccurrenceId);
  const active = governance.action ?? (occurrence ? defaultAction(governance.caseData, occurrence) : null);
  return <div role="toolbar" aria-label="Decision" data-testid="decision-menu" className="mx-3 my-2 grid grid-cols-5 gap-px overflow-hidden rounded-md border border-slate-300 bg-slate-300">
    {ACTIONS.map((item) => <button key={item.id} type="button" title={item.help} aria-pressed={active === item.id} data-testid={`decision-action-${item.id}`}
      className={cx("min-h-[36px] px-1 py-1 text-[11.5px] font-semibold leading-tight focus-visible:relative focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#176ca6]",
        active === item.id ? "bg-[#1f5fb0] text-white" : "bg-white text-slate-700 hover:bg-slate-50")}
      onClick={() => { governance.setAction(item.id); onChoose?.(item.id); }}>{item.label}</button>)}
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
  const candidates = useMemo(() => {
    const own = new Set(labelOptions(caseData, occurrence).map((option) => option.key));
    // AI candidates beyond the sources' own labels: the targets an ordinary correction can pick.
    return candidateLabels(occurrence).filter((candidate) => !own.has(labelKey(candidate.label)))
      .map((candidate) => ({ key: labelKey(candidate.label), label: candidate.label, sources: [] as string[], candidate: true }));
  }, [caseData, occurrence]);
  const options = useMemo(() => [...labelOptions(caseData, occurrence), ...candidates], [caseData, occurrence, candidates]);
  const sources = useMemo(() => sourceNames(caseData), [caseData]);
  const linkable = useMemo(() => otherSources(caseData), [caseData]);
  const roles = useMemo(() => new Map(sourceRoles(caseData).map((role) => [role.name, role])), [caseData]);
  const { draft: candidate, errors } = useMemo(() => buildDraft(form, caseData, occurrence, "reviewer", group, candidates), [form, caseData, occurrence, group, candidates]);
  const { draft, setDraft, setFormDirty, delta, previewPending, previewError, plan, save } = governance;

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

  const reaching = governance.savedPlan?.outcomes.find((outcome) => outcome.occurrence_id === occurrence.id);
  const broader = [...new Set([...(reaching?.decided_by ?? []), ...(reaching?.blocked.map((block) => block.decision_id) ?? [])])]
    .map((id) => governance.decisions.find((decision) => decision.id === id && decision.status === "active"))
    .filter((decision): decision is ReferenceDecision => Boolean(decision) && decision!.scope.kind !== "annotation");
  const scopeChoices: Array<{ id: ScopeChoice; label: string }> = [
    { id: "annotation", label: "This mention" },
    { id: "document", label: "This document" },
    ...(group.feature ? [{ id: "group" as const, label: `This ${group.label}` }] : []),
    { id: "context", label: "Context contains…" },
    { id: "similar", label: "Similar contexts" },
    { id: "corpus", label: `Every “${occurrence.surface}”` },
  ];
  const sameSurface = caseData.occurrences.filter((item) => item.surface.trim().toLowerCase() === occurrence.surface.trim().toLowerCase()
    && (form.scope !== "document" || item.document_id === occurrence.document_id)
    && (form.scope !== "group" || groupOf(grouping, item).value === group.value));
  const kindId = kindIdOf(form);
  const working = labelText(currentLabel(caseData, occurrence));
  const conflicts = (plan?.outcomes ?? []).filter((outcome) => outcome.status === "conflicting");
  const showErrors = attempted || dirty;
  const stage: Stage = !previewed ? (candidate ? "ready" : "incomplete") : previewPending ? "previewing" : previewError ? "error" : "previewed";
  const scopeInputs = <>
    {form.scope === "context" && <label className={fieldLabel}>Text that must appear around the mention
      <input aria-label="Context text" className={field} value={form.contextText} onChange={(event) => update({ contextText: event.target.value })} /></label>}
    {form.scope === "corpus" && <label className={fieldLabel}>Why one decision should govern every “{occurrence.surface}” mention (required)
      <textarea aria-label="Justification for applying to every mention" className={field} rows={2} value={form.justification} onChange={(event) => update({ justification: event.target.value })} /></label>}
  </>;

  return <div data-testid="authority-decision-form" data-stage={stage} className="text-[12px] text-slate-700">
    <p className="m-0 leading-snug text-slate-600">{ACTIONS.find((item) => item.id === action)?.help}</p>
    {action === "exception" && <div data-testid="exception-context" className="mt-1.5 leading-snug text-slate-600">
      {broader.length
        ? <>Exception to: {broader.map((decision) => <span key={decision.id} className="mr-1 inline-block rounded bg-slate-100 px-1">{describeDecision(decision, caseData)}</span>)}</>
        : <span className="text-slate-500">No broader saved decision reaches this mention yet; an exception matters once one does.</span>}
    </div>}

    {kinds.length > 1 && <div className="mt-2 flex flex-wrap gap-1.5" role="group" aria-label="Decision kind">
      {kinds.map((id) => <button key={id} type="button" aria-pressed={kindId === id} className={choice(kindId === id)}
        onClick={() => setForm((current) => withKind(current, id))}>{KIND_CHOICE[id]}</button>)}
    </div>}
    {action !== "correct" && action !== "exception" && KIND_HELP[kindId] && <p data-testid="kind-help" className={cx("m-0 mt-1.5", ui.meta)}>{KIND_HELP[kindId]}</p>}

    {kindId === "confirm_current" && <p className="m-0 mt-1.5 leading-snug text-slate-600">The current annotation, <strong className="text-slate-800">{working}</strong>, is right here{action === "correct" ? "." : ", even where a broader decision says otherwise."}</p>}
    {kindId === "nil" && <p data-testid="nil-meaning" className="m-0 mt-1.5 leading-snug text-slate-600">This is a mention of something with no entity in the knowledge base (NIL). It stays a mention; nothing is removed.</p>}
    {kindId === "explicit_label" && <>
      <label className={fieldLabel}>Replace with
        <select aria-label="Replace with" className={field} value={form.labelKey} onChange={(event) => update({ labelKey: event.target.value })}>
          <option value="">Choose an entity…</option>
          {options.filter((option) => option.key !== NIL_KEY).map((option) => <option key={option.key} value={option.key}>{labelText(option.label)}{"candidate" in option ? " — AI candidate" : option.sources.length ? ` — ${option.sources.map(names).join(", ")}` : ""}</option>)}
          <option value={MISSING}>Not in the knowledge base…</option>
        </select></label>
      {form.labelKey === MISSING && <label className={fieldLabel}>Describe the intended target (no id is created)
        <input aria-label="Describe the missing target" className={field} value={form.missingDescription} onChange={(event) => update({ missingDescription: event.target.value })} /></label>}
    </>}
    {kindId === "forbid_label" && <label className={fieldLabel}>Entity to rule out
      <select aria-label="Label forbidden in this scope" className={field} value={form.labelKey} onChange={(event) => update({ labelKey: event.target.value })}>
        <option value="">Choose an entity…</option>
        {options.map((option) => <option key={option.key} value={option.key}>{labelText(option.label)}{"candidate" in option ? " — AI candidate" : option.sources.length ? ` — ${option.sources.map(names).join(", ")}` : ""}</option>)}
      </select></label>}
    {kindId === "select_reference" && <label className={fieldLabel}>Source to follow
      <select aria-label="Source to follow" className={field} value={form.reference} onChange={(event) => update({ reference: event.target.value })}>
        {[...sources].sort((a, b) => Number(roles.get(a)?.ai) - Number(roles.get(b)?.ai)).map((name) => { const role = roles.get(name); return <option key={name} value={name} title={role?.description}>
          {role ? roleName(role) : "Source"}: {names(name)}{role?.kind === "working" ? " (the annotation under review)" : ""}</option>; })}
      </select></label>}
    {kindId === "nil_policy" && <div className="mt-2">
      <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label="NIL policy">
        <button type="button" role="radio" aria-checked={form.nilPolicy === "keep_nil"} className={choice(form.nilPolicy === "keep_nil")} onClick={() => update({ nilPolicy: "keep_nil" })}>Keep NIL</button>
        {linkable.length > 0 && <button type="button" role="radio" aria-checked={form.nilPolicy === "link_from_sources"} className={choice(form.nilPolicy === "link_from_sources")} onClick={() => update({ nilPolicy: "link_from_sources" })}>Link from sources</button>}
      </div>
      {form.nilPolicy === "keep_nil" && <p className={cx("m-0 mt-1.5", ui.meta)}>Mentions with no entity (NIL) now stay NIL.</p>}
      {form.nilPolicy === "link_from_sources" && <>
        <p className={cx("m-0 mt-1.5", ui.meta)}>Pick sources in order; the first that gives an entity wins. Only mentions with no entity (NIL) now are affected.</p>
        <div className="mt-1 flex flex-wrap gap-1.5" aria-label="Sources in order">
          {linkable.map((name) => { const position = form.sources.indexOf(name); return <button key={name} type="button" aria-pressed={position >= 0} title={roles.get(name) ? roleName(roles.get(name)!) : undefined} className={choice(position >= 0)}
            onClick={() => update({ sources: position >= 0 ? form.sources.filter((item) => item !== name) : [...form.sources, name] })}>{position >= 0 ? `${position + 1}. ` : ""}{names(name)}</button>; })}
        </div>
      </>}
    </div>}

    {action === "scope" ? <fieldset className="m-0 mt-2.5 border-0 p-0">
      <legend className="p-0 text-[11.5px] font-semibold text-slate-700">Applies to</legend>
      <div className="mt-1 flex flex-wrap gap-1.5" role="radiogroup" aria-label="Scope">
        {scopeChoices.map((item) => <button key={item.id} type="button" role="radio" aria-checked={form.scope === item.id} className={choice(form.scope === item.id)} onClick={() => update({ scope: item.id, exceptions: [] })}>{item.label}</button>)}
      </div>
      {scopeInputs}
      {form.scope !== "annotation" && <details data-testid="scope-exclusions" className="mt-2 text-[11.5px] text-slate-600">
        <summary className="cursor-pointer select-none font-semibold text-[#155d8d]">Leave out specific mentions{form.exceptions.length ? ` (${form.exceptions.length} left out)` : ""}</summary>
        <div className="mt-1 flex flex-wrap gap-1" aria-label="Exceptions">
          {sameSurface.map((item) => { const on = form.exceptions.includes(item.id); return <button key={item.id} type="button" aria-pressed={on} className={choice(on)}
            onClick={() => update({ exceptions: on ? form.exceptions.filter((id) => id !== item.id) : [...form.exceptions, item.id] })}>{item.id.split(":").slice(1).join(":")}</button>; })}
        </div>
      </details>}
    </fieldset> : <>
      <p data-testid={form.scope === "annotation" ? "scope-this-mention" : "scope-summary"} className="m-0 mt-2.5 text-[11.5px] text-slate-600">
        Applies to {form.scope === "annotation" ? "this mention only" : scopeText(scopeOf(form, occurrence, group), caseData)}.{" "}
        <button type="button" className={link} onClick={() => governance.setAction("scope")}>{form.scope === "annotation" ? "Authorize a wider scope" : "Change scope"}</button>
      </p>
      {scopeInputs}
    </>}

    <label className={fieldLabel}>Rationale (required)
      <textarea aria-label="Rationale" className={field} rows={2} value={form.rationale} onChange={(event) => update({ rationale: event.target.value })}
        placeholder={action === "exception" && broader.length ? "Why this mention is an exception" : "Why this decision holds here"} /></label>

    {showErrors && errors.length > 0 && <ul data-testid="decision-form-errors" aria-live="polite" className="m-0 mt-1.5 list-disc pl-4 text-[11.5px] text-[#6b5004]">{errors.map((error) => <li key={error}>{error}</li>)}</ul>}

    <ol data-testid="decision-steps" aria-label="Decision steps" className="m-0 mt-3 flex list-none flex-wrap items-center gap-x-1.5 p-0 text-[11.5px]">
      {STEPS.map((step, index) => {
        const reached = STEP_OF[stage];
        return <li key={step} data-step={step} aria-current={index === reached ? "step" : undefined}
          className={cx("inline-flex items-center gap-1", index === reached ? "font-semibold text-[#123f73]" : index < reached ? "text-slate-600" : "text-slate-400")}>
          <span className={cx("grid h-4 w-4 place-items-center rounded-full text-[10px]", index === reached ? "bg-[#1f5fb0] text-white" : index < reached ? "bg-slate-300 text-white" : "border border-slate-300")}>{index < reached ? "✓" : index + 1}</span>
          {step}{index < STEPS.length - 1 && <span aria-hidden="true" className="ml-1 text-slate-300">›</span>}
        </li>;
      })}
    </ol>
    <div className="mt-2 flex flex-wrap items-center gap-2">
      <button type="button" data-testid="preview-reference-decision" disabled={!candidate || previewed}
        onClick={() => { setAttempted(true); if (candidate) setDraft(candidate); }}
        className={cx("rounded px-3 py-1.5 text-[12px] font-semibold disabled:cursor-not-allowed", previewed ? "border border-slate-300 text-slate-500" : "bg-[#176ca6] text-white disabled:opacity-40")}>Preview decision</button>
      <button type="button" data-testid="save-reference-decision" disabled={!previewed || previewPending || Boolean(previewError) || save.isPending}
        onClick={() => draft && save.mutate(draft, { onSuccess: reset })}
        className={cx("rounded px-3 py-1.5 text-[12px] font-semibold disabled:cursor-not-allowed disabled:opacity-40", previewed ? "bg-[#176ca6] text-white" : "border border-slate-300 text-slate-600")}>Save decision</button>
      <button type="button" onClick={reset} className="px-1 text-[12px] text-slate-600 underline underline-offset-2">Clear</button>
    </div>
    <p data-testid="decision-stage" role="status" className={cx("m-0 mt-1.5", ui.meta)}>{STAGE_TEXT[stage]}</p>

    {previewed && <div data-testid="reference-preview" aria-busy={previewPending || undefined} className="mt-2 rounded border border-dashed border-slate-300 bg-slate-50/70 p-2">
      <p className="m-0 text-[11.5px] font-semibold text-slate-700">Draft preview · not saved{previewPending ? " · updating…" : ""}</p>
      {previewError && <p role="alert" data-testid="reference-preview-error" className="m-0 text-red-700">{previewError}</p>}
      {!previewError && plan && <>
        <Counts plan={plan} testId="preview-counts" />
        <p className="m-0 mt-1 text-slate-600" data-testid="preview-delta-count">{delta.length} {delta.length === 1 ? "outcome differs" : "outcomes differ"} from the saved plan</p>
        <ul className="m-0 list-none space-y-1 p-0 text-[11.5px]" aria-label="Previewed consequences">
          {(allRows ? delta : delta.slice(0, PREVIEW_ROWS)).map(({ before, after }) => <li key={after.occurrence_id} data-testid={`preview-delta-${after.occurrence_id}`} data-status={after.status}>
            <button type="button" className="text-left font-semibold text-[#155d8d]" onClick={() => governance.selectOccurrence(after.occurrence_id)}>{after.occurrence_id.split(":").slice(1).join(":")}</button>
            {" "}{labelText(after.current)} → <strong style={{ color: OUTCOME[after.status].color }}>{OUTCOME[after.status].label}</strong>{after.proposed && after.status !== "retained" && after.status !== "blocked" && <>: <span data-testid="preview-delta-target">{labelText(after.proposed)}</span></>}
            {before && before.status !== "retained" && <span className="text-slate-400"> (was {OUTCOME[before.status].label.toLowerCase()})</span>}
            <span className="block text-slate-500">{after.reason}{after.blocked.length ? ` · blocked: ${after.blocked.map((b) => `${b.decision_id} (${b.by})`).join(", ")}` : ""}</span>
          </li>)}
        </ul>
        {delta.length > PREVIEW_ROWS && <button type="button" className={cx(link, "mt-1 text-[11.5px]")} onClick={() => setAllRows(!allRows)}>{allRows ? `Show the first ${PREVIEW_ROWS}` : `Show all ${delta.length}`}</button>}
        {conflicts.length > 0 && <div data-testid="preview-conflicts" className="mt-1 text-[11.5px] text-[#6b5004]">
          {conflicts.map((outcome) => <p key={outcome.occurrence_id} className="m-0">Conflict at {outcome.occurrence_id}: {outcome.conflicting.map((c) => `${c.decision_id} wants ${labelText(c.proposed)}${c.contradicted_by ? ` (forbidden by ${c.contradicted_by.join(", ")})` : ""}`).join(" vs ")}</p>)}
        </div>}
        {plan.warnings.length > 0 && <ul className="m-0 mt-1 list-disc pl-4 text-[11px] text-slate-500">{plan.warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul>}
      </>}
    </div>}
    <p data-testid="decision-status-note" className="m-0 mt-2 text-[11px] leading-snug text-slate-500">
      Saving records a versioned decision you can undo or retract. It does not change any annotation: applying repairs is not available in this prototype.
    </p>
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
  if (error) return <p role="alert" className="p-3 text-[12px] text-red-700">Reference planner unavailable: {String(error)}</p>;
  if (!caseData) return <p className="p-3 text-[12px] text-slate-500">Loading reference planner…</p>;
  const occurrence = caseData.occurrences.find((item) => item.id === selectedOccurrenceId);
  const active = decisions.filter((decision) => decision.status === "active").length;
  return <div data-testid="authority-decision-panel" className="pb-1">
    {occurrence ? <DecisionForm key={occurrence.id} caseData={caseData} occurrence={occurrence} /> : <p className="text-[12px] text-slate-500">Select a mention.</p>}
    {notice && <p role="status" data-testid="governance-notice" className="m-0 mt-2 rounded bg-slate-100 px-2 py-1 text-[11.5px] text-slate-700">{notice} <button type="button" className={link} onClick={clearNotice}>dismiss</button></p>}
    <details data-testid="saved-decisions" open={savedOpen} onToggle={(event) => setSavedOpen((event.target as HTMLDetailsElement).open)} aria-label="Saved decisions" className="group mt-3 border-t border-slate-200">
      <Summary>Saved decisions <span className="font-normal text-slate-500">({active} active)</span></Summary>
      {savedPlan && <p className="m-0 flex flex-wrap items-center gap-x-1.5 text-[11px] text-slate-500">With them: <Counts plan={savedPlan} testId="saved-counts" /></p>}
      {decisions.length === 0 && <p className="m-0 mt-0.5 text-[11.5px] text-slate-500">None yet.</p>}
      <ul className="m-0 mt-1 list-none space-y-1 p-0">
        {decisions.map((decision) => <li key={decision.id} data-testid={`saved-decision-${decision.id}`} data-status={decision.status} data-version={decision.version}
          className={cx("rounded border border-slate-200 px-2 py-1 text-[11.5px]", decision.status === "retracted" && "opacity-60")}>
          <div className="flex items-start justify-between gap-2">
            <span className="min-w-0 leading-snug"><span className="text-slate-800">{describeDecision(decision, caseData)}</span><span className="text-slate-500"> · v{decision.version}{decision.status === "active" ? "" : ` · ${decision.status}`}</span></span>
            <span className="flex shrink-0 gap-1">
              <button type="button" aria-label={`Undo last change to ${decision.id}`} disabled={decision.version < 2 || undo.isPending} onClick={() => undo.mutate(decision)} className={quiet}>Undo</button>
              <button type="button" aria-label={`Retract ${decision.id}`} disabled={decision.status === "retracted" || retract.isPending} onClick={() => retract.mutate({ decision, reason: "retracted by reviewer" })} className={quiet}>Retract</button>
              <button type="button" aria-expanded={historyOpen === decision.id} onClick={() => setHistoryOpen(historyOpen === decision.id ? null : decision.id)} className={quiet}>History</button>
            </span>
          </div>
          {historyOpen === decision.id && <div className="mt-1 border-t border-slate-100 pt-1">
            <p className="m-0 text-[11px] text-slate-600">{decision.id} · by {decision.actor}: {decision.rationale}</p>
            <History decision={decision} />
          </div>}
        </li>)}
      </ul>
    </details>
  </div>;
}
