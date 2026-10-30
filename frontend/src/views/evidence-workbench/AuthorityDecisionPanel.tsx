import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import {
  ACTION_KINDS,
  ACTIONS,
  applyAction,
  buildDraft,
  defaultAction,
  describeDecision,
  emptyForm,
  KIND_LABEL,
  labelKey,
  labelOptions,
  labelText,
  MISSING,
  sourceNames,
  type DecisionAction,
  type DecisionForm,
  type GroupScope,
  type ScopeChoice,
} from "../../governance/decisionForm";
import { useGovernance } from "../../governance/context";
import { candidateLabels, groupingByKey, groupOf, sourceRoles } from "../../governance/model";
import { OUTCOME, OUTCOME_ORDER } from "../../governance/outcomeStatus";
import { referencePlanApi } from "../../services/referencePlanApi";
import type { DecisionKind, PlanCase, PlanOccurrence, ReferenceDecision, RepairPlan } from "../../types";
import { cx, scrollThin } from "../../styles/boundaryUi";

const KINDS: Array<{ id: string; kind: DecisionKind; missing?: boolean; label: string }> = [
  { id: "select_reference", kind: "select_reference", label: "Adopt a source" },
  { id: "nil_policy", kind: "nil_policy", label: KIND_LABEL.nil_policy },
  { id: "explicit_label", kind: "explicit_label", label: KIND_LABEL.explicit_label },
  { id: "missing", kind: "explicit_label", missing: true, label: "Missing target" },
  { id: "confirm_current", kind: "confirm_current", label: KIND_LABEL.confirm_current },
  { id: "defer", kind: "defer", label: KIND_LABEL.defer },
  { id: "forbid_label", kind: "forbid_label", label: KIND_LABEL.forbid_label },
];

const field = "w-full rounded border border-slate-300 px-1.5 py-0.5 text-[10.5px] focus:border-[#176ca6] focus:outline-none";
const sectionTitle = "m-0 mt-2 text-[9.5px] font-bold uppercase tracking-[.06em] text-slate-500";
const toggle = (active: boolean) => cx("rounded border px-1.5 py-0.5 text-[10px] font-semibold", active ? "border-[#176ca6] bg-[#e5f0f9] text-[#155d8d]" : "border-slate-200 bg-white text-slate-600 hover:border-slate-400");

function Counts({ plan, testId }: { plan?: RepairPlan; testId: string }) {
  if (!plan) return null;
  return <div data-testid={testId} className="flex flex-wrap gap-1">
    {OUTCOME_ORDER.map((status) => <span key={status} data-testid={`${testId}-${status}`} data-count={plan.counts[status]} title={OUTCOME[status].help} className="inline-flex items-center gap-1 rounded border border-slate-200 px-1 text-[9.5px] font-semibold text-slate-700">
      <span className="h-1.5 w-1.5 rounded-full" style={{ background: OUTCOME[status].color }} aria-hidden="true" />{OUTCOME[status].label} {plan.counts[status]}
    </span>)}
  </div>;
}

function History({ decision }: { decision: ReferenceDecision }) {
  const versions = useQuery({ queryKey: ["reference-plan", "versions", decision.id, decision.version], queryFn: () => referencePlanApi.versions(decision.id) });
  return <ol data-testid={`decision-history-${decision.id}`} className="m-0 mt-0.5 list-none space-y-0.5 p-0 text-[9.5px] text-slate-500">
    {(versions.data ?? []).map((version) => <li key={version.version}>v{version.version} · {version.action} · {version.status} · {version.actor}: {version.reason}</li>)}
  </ol>;
}

/**
 * View 3's compact decision menu: always available for a governed region. It sets the action the
 * decision form shows controls for; it decides nothing by itself.
 */
export function DecisionMenu({ onChoose }: { onChoose?: (action: DecisionAction) => void }) {
  const governance = useGovernance();
  if (!governance?.caseData) return null;
  const occurrence = governance.caseData.occurrences.find((item) => item.id === governance.selectedOccurrenceId);
  const active = governance.action ?? (occurrence ? defaultAction(governance.caseData, occurrence) : null);
  return <div role="toolbar" aria-label="Decision" data-testid="decision-menu" className="flex flex-wrap gap-1 border-b border-slate-200 px-2 py-1">
    {ACTIONS.map((item) => <button key={item.id} type="button" title={item.help} aria-pressed={active === item.id} data-testid={`decision-action-${item.id}`}
      className={toggle(active === item.id)} onClick={() => { governance.setAction(item.id); onChoose?.(item.id); }}>{item.label}</button>)}
  </div>;
}

function DecisionForm({ caseData, occurrence }: { caseData: PlanCase; occurrence: PlanOccurrence }) {
  const governance = useGovernance()!;
  const action = governance.action ?? defaultAction(caseData, occurrence);
  // Memoised: a fresh grouping each render would rebuild the draft and loop through setDraft.
  const grouping = useMemo(() => groupingByKey(caseData, governance.groupingKey), [caseData, governance.groupingKey]);
  const group: GroupScope | null = useMemo(() => {
    const value = groupOf(grouping, occurrence);
    return { feature: grouping.feature, value: value.value, label: `${grouping.label}: ${value.label}`, grouping: grouping.key };
  }, [grouping, occurrence]);
  const [form, setForm] = useState<DecisionForm>(() => applyAction(emptyForm(caseData), action, group));
  const [formAction, setFormAction] = useState(action);
  if (formAction !== action) { setFormAction(action); setForm((current) => applyAction(current, action, group)); }
  const update = (patch: Partial<DecisionForm>) => setForm((current) => ({ ...current, ...patch }));
  const candidates = useMemo(() => {
    const own = new Set(labelOptions(caseData, occurrence).map((option) => option.key));
    // AI candidates beyond the sources' own labels: the targets an ordinary correction can pick.
    return candidateLabels(occurrence).filter((candidate) => !own.has(labelKey(candidate.label)))
      .map((candidate) => ({ key: labelKey(candidate.label), label: candidate.label, sources: [`${candidate.source} candidate ${candidate.score.toFixed(2)}`] }));
  }, [caseData, occurrence]);
  const options = useMemo(() => [...labelOptions(caseData, occurrence), ...candidates], [caseData, occurrence, candidates]);
  const sources = useMemo(() => sourceNames(caseData), [caseData]);
  const roles = useMemo(() => new Map(sourceRoles(caseData).map((role) => [role.name, role])), [caseData]);
  const { draft, errors } = useMemo(() => buildDraft(form, caseData, occurrence, "reviewer", group, candidates), [form, caseData, occurrence, group, candidates]);
  const { setDraft } = governance;
  useEffect(() => { setDraft(draft); }, [draft, setDraft]);
  useEffect(() => () => setDraft(null), [setDraft]);
  const narrow = action === "correct" || action === "exception";
  const scopeChoices: Array<{ id: ScopeChoice; label: string }> = [
    { id: "annotation", label: "This mention" },
    { id: "document", label: "This document" },
    ...(group.feature ? [{ id: "group" as const, label: `This ${group.label}` }] : []),
    { id: "context", label: "Context contains…" },
    { id: "similar", label: "Similar contexts" },
    { id: "corpus", label: `Every “${occurrence.surface}”` },
  ];
  const reaching = (governance.savedPlan?.outcomes.find((outcome) => outcome.occurrence_id === occurrence.id));
  const broader = [...new Set([...(reaching?.decided_by ?? []), ...(reaching?.blocked.map((block) => block.decision_id) ?? [])])]
    .map((id) => governance.decisions.find((decision) => decision.id === id && decision.status === "active"))
    .filter((decision): decision is ReferenceDecision => Boolean(decision) && decision!.scope.kind !== "annotation");
  const sameSurface = caseData.occurrences.filter((item) => item.surface.trim().toLowerCase() === occurrence.surface.trim().toLowerCase()
    && (form.scope !== "document" || item.document_id === occurrence.document_id)
    && (form.scope !== "group" || groupOf(grouping, item).value === group.value));
  const missing = form.kind === "explicit_label" && form.labelKey === MISSING;
  const kindId = missing ? "missing" : form.kind;
  const { delta, previewPending, previewError, plan, save } = governance;
  const conflicts = (plan?.outcomes ?? []).filter((outcome) => outcome.status === "conflicting");
  return <div data-testid="authority-decision-form">
    <p className={sectionTitle}>{ACTIONS.find((item) => item.id === action)?.label}</p>
    <p className="m-0 text-[9.5px] text-slate-500">{ACTIONS.find((item) => item.id === action)?.help}</p>
    {action === "exception" && <div data-testid="exception-context" className="mt-1 text-[10px] text-slate-600">
      {broader.length
        ? <>Exception to: {broader.map((decision) => <span key={decision.id} className="mr-1 inline-block rounded bg-slate-100 px-1">{decision.id} · {describeDecision(decision, caseData)}</span>)}</>
        : <span className="text-slate-500">No broader saved decision reaches this mention; an exception matters once one does.</span>}
    </div>}
    <div className="mt-1 flex flex-wrap gap-1" role="group" aria-label="Decision kind">
      {ACTION_KINDS[action].map((id) => KINDS.find((item) => item.id === id)!).map((item) => <button key={item.id} type="button" aria-pressed={kindId === item.id} className={toggle(kindId === item.id)}
        onClick={() => update({ kind: item.kind, labelKey: item.missing ? MISSING : form.labelKey === MISSING ? "" : form.labelKey })}>{item.label}</button>)}
    </div>
    {form.kind === "select_reference" && <label className="mt-1 block text-[10px] text-slate-600">Source that governs
      <select aria-label="Source that governs" className={field} value={form.reference} onChange={(event) => update({ reference: event.target.value })}>
        {sources.map((name) => { const role = roles.get(name); return <option key={name} value={name}>{name}{role?.kind === "working" ? " (working)" : role?.ai ? " (AI predictions)" : " (reference)"}{role?.description ? ` — ${role.description}` : ""}</option>; })}
      </select></label>}
    {form.kind === "nil_policy" && <div className="mt-1 text-[10px] text-slate-600">
      <div className="flex gap-1" role="radiogroup" aria-label="NIL policy">
        <button type="button" role="radio" aria-checked={form.nilPolicy === "keep_nil"} className={toggle(form.nilPolicy === "keep_nil")} onClick={() => update({ nilPolicy: "keep_nil" })}>Keep NIL (KB snapshot)</button>
        <button type="button" role="radio" aria-checked={form.nilPolicy === "link_from_sources"} className={toggle(form.nilPolicy === "link_from_sources")} onClick={() => update({ nilPolicy: "link_from_sources" })}>Link from sources</button>
      </div>
      {form.nilPolicy === "link_from_sources" && <div className="mt-1 flex flex-wrap items-center gap-1" aria-label="Sources in order">
        {sources.map((name) => { const position = form.sources.indexOf(name); return <button key={name} type="button" aria-pressed={position >= 0} className={toggle(position >= 0)}
          onClick={() => update({ sources: position >= 0 ? form.sources.filter((item) => item !== name) : [...form.sources, name] })}>{position >= 0 ? `${position + 1}. ` : ""}{name}</button>; })}
        <span className="text-[9px] text-slate-400">first listed source with an entity wins; only currently-NIL mentions are governed</span>
      </div>}
    </div>}
    {(form.kind === "explicit_label" || form.kind === "forbid_label") && !missing && <label className="mt-1 block text-[10px] text-slate-600">{form.kind === "forbid_label" ? "Label forbidden in this scope" : "Label"}
      <select aria-label={form.kind === "forbid_label" ? "Label forbidden in this scope" : "Label"} className={field} value={form.labelKey} onChange={(event) => update({ labelKey: event.target.value })}>
        <option value="">Choose…</option>
        {options.map((option) => <option key={option.key} value={option.key}>{labelText(option.label)}{option.sources.length ? ` · ${option.sources.join(", ")}` : ""}</option>)}
      </select></label>}
    {missing && <label className="mt-1 block text-[10px] text-slate-600">Target missing from the KB (no id is created)
      <input aria-label="Describe the missing target" className={field} value={form.missingDescription} onChange={(event) => update({ missingDescription: event.target.value })} placeholder="describe the intended target, which the KB lacks" /></label>}
    {form.kind === "confirm_current" && <p className="m-0 mt-1 text-[10px] text-slate-500">The working annotation ({labelText(occurrence.references[caseData.working_reference])}) is right in this scope; it stops broader decisions (a counterexample).</p>}

    <p className={sectionTitle}>Scope</p>
    {narrow && form.scope === "annotation" ? <p data-testid="scope-this-mention" className="m-0 text-[10px] text-slate-600">This mention only. <button type="button" className="text-[#155d8d] underline" onClick={() => governance.setAction("scope")}>Authorize a wider scope</button></p> : <>
    <div className="mt-0.5 flex flex-wrap gap-1" role="radiogroup" aria-label="Scope">
      {scopeChoices.map((choice) => <button key={choice.id} type="button" role="radio" aria-checked={form.scope === choice.id} className={toggle(form.scope === choice.id)} onClick={() => update({ scope: choice.id, exceptions: [] })}>{choice.label}</button>)}
    </div>
    {form.scope === "context" && <input aria-label="Context text" className={cx(field, "mt-1")} value={form.contextText} onChange={(event) => update({ contextText: event.target.value })} placeholder="text that must appear around the mention" />}
    {form.scope === "corpus" && <textarea aria-label="Justification for applying to every mention" className={cx(field, "mt-1")} rows={2} value={form.justification} onChange={(event) => update({ justification: event.target.value })} placeholder={`Why one decision should govern every “${occurrence.surface}” mention`} />}
    {form.scope !== "annotation" && <div className="mt-1 flex flex-wrap items-center gap-1 text-[9.5px] text-slate-500" aria-label="Exceptions">
      <span>Except:</span>
      {sameSurface.map((item) => { const on = form.exceptions.includes(item.id); return <button key={item.id} type="button" aria-pressed={on} className={toggle(on)}
        onClick={() => update({ exceptions: on ? form.exceptions.filter((id) => id !== item.id) : [...form.exceptions, item.id] })}>{item.id.split(":").slice(1).join(":")}</button>; })}
    </div>}
    </>}

    <p className={sectionTitle}>Rationale</p>
    <textarea aria-label="Rationale" className={field} rows={2} value={form.rationale} onChange={(event) => update({ rationale: event.target.value })} placeholder={action === "exception" && broader.length ? `Why this mention is an exception to ${broader[0].id}` : "Why this decision holds here"} />

    {errors.length > 0 && <ul data-testid="decision-form-errors" className="m-0 mt-1 list-disc pl-4 text-[10px] text-[#6b5004]">{errors.map((error) => <li key={error}>{error}</li>)}</ul>}

    <div data-testid="reference-preview" aria-busy={previewPending || undefined} className="mt-2 rounded border border-dashed border-slate-300 bg-slate-50/70 p-1.5">
      <p className="m-0 text-[9.5px] font-bold text-slate-600">Preview · not saved{previewPending ? " · updating…" : ""}</p>
      {!draft && <p className="m-0 text-[10px] text-slate-500">Complete the decision to preview its consequences.</p>}
      {draft && previewError && <p role="alert" data-testid="reference-preview-error" className="m-0 text-[10px] text-red-700">{previewError}</p>}
      {draft && !previewError && plan && <>
        <Counts plan={plan} testId="preview-counts" />
        <p className="m-0 mt-1 text-[10px] text-slate-600" data-testid="preview-delta-count">{delta.length} {delta.length === 1 ? "outcome differs" : "outcomes differ"} from the saved plan</p>
        <ul className="m-0 list-none space-y-0.5 p-0 text-[9.5px]" aria-label="Previewed consequences">
          {delta.map(({ before, after }) => <li key={after.occurrence_id} data-testid={`preview-delta-${after.occurrence_id}`} data-status={after.status}>
            <button type="button" className="text-left font-semibold text-[#155d8d]" onClick={() => governance.selectOccurrence(after.occurrence_id)}>{after.occurrence_id.split(":").slice(1).join(":")}</button>
            {" "}{labelText(after.current)} → <strong style={{ color: OUTCOME[after.status].color }}>{OUTCOME[after.status].label}</strong>{after.proposed && after.status !== "retained" && after.status !== "blocked" && <>: <span data-testid="preview-delta-target">{labelText(after.proposed)}</span></>}
            {before && before.status !== "retained" && <span className="text-slate-400"> (was {OUTCOME[before.status].label.toLowerCase()})</span>}
            <span className="block text-slate-500">{after.reason}{after.blocked.length ? ` · blocked: ${after.blocked.map((b) => `${b.decision_id} (${b.by})`).join(", ")}` : ""}</span>
          </li>)}
        </ul>
        {conflicts.length > 0 && <div data-testid="preview-conflicts" className="mt-1 text-[9.5px] text-[#6b5004]">
          {conflicts.map((outcome) => <p key={outcome.occurrence_id} className="m-0">Conflict at {outcome.occurrence_id}: {outcome.conflicting.map((c) => `${c.decision_id} wants ${labelText(c.proposed)}${c.contradicted_by ? ` (forbidden by ${c.contradicted_by.join(", ")})` : ""}`).join(" vs ")}</p>)}
        </div>}
        {plan.warnings.length > 0 && <ul className="m-0 mt-1 list-disc pl-4 text-[9.5px] text-slate-500">{plan.warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul>}
      </>}
    </div>
    <div className="mt-1.5 flex gap-1">
      <button type="button" data-testid="save-reference-decision" disabled={!draft || previewPending || Boolean(previewError) || save.isPending}
        onClick={() => draft && save.mutate(draft, { onSuccess: () => setForm(emptyForm(caseData)) })}
        className="rounded bg-[#176ca6] px-2 py-0.5 text-[10.5px] font-semibold text-white disabled:opacity-40">Save decision</button>
      <button type="button" onClick={() => setForm(emptyForm(caseData))} className="rounded border border-slate-300 px-2 py-0.5 text-[10.5px] text-slate-600">Clear</button>
    </div>
  </div>;
}

/**
 * View 3 for a bridged planner case: decide which reference, NIL policy or explicit label governs,
 * with an explicit scope and rationale, preview the consequences (never saved), then save a
 * versioned decision that can be undone or retracted. Separate from Keep / Replace / NIL: nothing
 * here edits the entity-correction working boundary.
 */
export function AuthorityDecisionPanel() {
  const governance = useGovernance();
  const [historyOpen, setHistoryOpen] = useState<string | null>(null);
  if (!governance) return null;
  const { caseData, selectedOccurrenceId, decisions, savedPlan, undo, retract, notice, clearNotice, error } = governance;
  if (error) return <p role="alert" className="p-3 text-[11px] text-red-700">Reference planner unavailable: {String(error)}</p>;
  if (!caseData) return <p className="p-3 text-[11px] text-slate-500">Loading reference planner…</p>;
  const occurrence = caseData.occurrences.find((item) => item.id === selectedOccurrenceId);
  const active = decisions.filter((decision) => decision.status === "active").length;
  const step = (testId: string, on: boolean, title: string, detail: string, muted = false) =>
    <li data-testid={testId} data-active={on || undefined} className={cx("min-w-0 flex-1 rounded border px-1.5 py-0.5", muted ? "border-dashed border-slate-300 text-slate-400" : on ? "border-[#1f5fb0] bg-[#f0f7fc] text-slate-800" : "border-slate-200 text-slate-500")}>
      <span className="block text-[9.5px] font-bold">{title}</span><span className="block truncate text-[9px]" title={detail}>{detail}</span>
    </li>;
  return <div data-testid="authority-decision-panel" className={cx("h-full min-h-0 overflow-auto px-2.5 pb-2 pt-1", scrollThin)}>
    <ol aria-label="Decision state" className="m-0 mb-1 flex list-none gap-1 p-0">
      {step("decision-state-draft", Boolean(governance.draft), "1 · Draft", governance.draft ? "previewed below; not saved" : "none yet")}
      {step("decision-state-saved", active > 0, `2 · Saved · ${active}`, "versioned; undo or retract any time")}
      {step("decision-state-applied", false, "3 · Applied", "not available: saved decisions do not change annotations", true)}
    </ol>
    {occurrence ? <DecisionForm key={occurrence.id} caseData={caseData} occurrence={occurrence} /> : <p className="text-[11px] text-slate-500">Select a mention.</p>}
    {notice && <p role="status" data-testid="governance-notice" className="m-0 mt-1.5 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-700">{notice} <button type="button" className="text-[#155d8d] underline" onClick={clearNotice}>dismiss</button></p>}
    <p className={sectionTitle}>Saved decisions · versioned</p>
    <Counts plan={savedPlan} testId="saved-counts" />
    {decisions.length === 0 && <p className="m-0 mt-0.5 text-[10px] text-slate-500">None yet. Saved decisions never change annotations; they define the plan.</p>}
    <ul className="m-0 mt-0.5 list-none space-y-1 p-0">
      {decisions.map((decision) => <li key={decision.id} data-testid={`saved-decision-${decision.id}`} data-status={decision.status} data-version={decision.version} className={cx("rounded border border-slate-200 px-1.5 py-1 text-[10px]", decision.status === "retracted" && "opacity-60")}>
        <div className="flex items-start justify-between gap-1">
          <span className="min-w-0"><strong className="text-slate-800">{describeDecision(decision, caseData)}</strong><span className="block text-slate-500">v{decision.version} · {decision.status} · {decision.actor}: {decision.rationale}</span></span>
          <span className="flex shrink-0 gap-1">
            <button type="button" aria-label={`Undo last change to ${decision.id}`} disabled={decision.version < 2 || undo.isPending} onClick={() => undo.mutate(decision)} className="rounded border border-slate-300 px-1 text-[9.5px] disabled:opacity-40">Undo</button>
            <button type="button" aria-label={`Retract ${decision.id}`} disabled={decision.status === "retracted" || retract.isPending} onClick={() => retract.mutate({ decision, reason: "retracted by reviewer" })} className="rounded border border-slate-300 px-1 text-[9.5px] disabled:opacity-40">Retract</button>
            <button type="button" aria-expanded={historyOpen === decision.id} onClick={() => setHistoryOpen(historyOpen === decision.id ? null : decision.id)} className="rounded border border-slate-300 px-1 text-[9.5px]">History</button>
          </span>
        </div>
        {historyOpen === decision.id && <History decision={decision} />}
      </li>)}
    </ul>
  </div>;
}
