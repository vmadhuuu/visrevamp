import { useEffect, useRef, useState } from "react";
import { labelKey } from "../../../governance/decisionForm";
import { contextParts, unitOf } from "../../../governance/medium";
import { evidenceRows } from "../../../governance/model";
import { OUTCOME, OUTCOME_ORDER } from "../../../governance/outcomeStatus";
import { cx } from "../../../styles/boundaryUi";
import type { OutcomeStatus, PlanCase, PlanOccurrence, RepairPlan } from "../../../types";
import { entityDistribution, explainOutcome, type OverlayOutcome, type OverlayTarget } from "./consequenceModel";
import type { ReviewExample } from "./elicitation";

/** What the inspector shows: a petal (context group) or the selected mention. */
export type Focus = { kind: "petal"; key: string; title: string; caseIds: string[] } | { kind: "mention"; caseId: string };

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
};

const plain = (text: string) => text.replace(/ \(Q\d+\)$/, "");
const buttonShape = "rounded border px-1.5 py-px text-[10px] font-semibold";
const button = `${buttonShape} border-slate-300 bg-white text-slate-700 hover:bg-slate-50`;
const pressedButton = `${buttonShape} border-slate-700 bg-slate-800 text-white hover:bg-slate-700`;
const chip = "inline-flex items-center gap-1 rounded px-1 py-px text-[10px] hover:bg-slate-100";

function Swatch({ target }: { target: OverlayTarget | undefined }) {
  const entity = target?.kind === "entity";
  return <span aria-hidden="true" className="inline-block h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: entity ? target!.color : "#ffffff", border: entity ? "none" : "1px solid #898781" }} />;
}

/**
 * Applicability review: which of the shown candidate's decisions cover these mentions (the planner's
 * exact scope membership), the reviewer-listed exceptions and counterexamples that stop them, and
 * planner blocks. Any decision's whole reach can be highlighted.
 */
function Applicability(props: Shared & { ids: string[] }) {
  // Opened below the actions: bring it into view inside the inspector.
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => { box.current?.scrollIntoView?.({ block: "nearest" }); }, []);
  return <div ref={box}><ApplicabilityRows {...props} /></div>;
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
      return <div key={id} data-testid={`inspector-applies-${id}`} data-covered={covered} className="flex min-w-0 flex-wrap items-baseline gap-x-2 text-[10px]">
        <span className="min-w-0 max-w-full truncate font-semibold text-slate-700" title={decisionText(id)}>{decisionText(id)}</span>
        <span className="text-slate-600">{ids.length === 1 ? (covered ? "covers this mention" : exceptions ? "listed as an exception here" : counter ? "stopped here by a counterexample" : "does not cover it") : `covers ${covered} of ${ids.length} here`}</span>
        <span className="text-slate-400">reach {inScope.length}{excluded.length ? ` · ${excluded.length} exceptions` : ""}{stopped.length ? ` · ${stopped.length} stopped` : ""}</span>
        {inScope.length > 0 && <button type="button" className="text-[10px] font-semibold text-[#155d8d] hover:underline" onClick={() => onHighlight(`covered by ${id}`, inScope)}>highlight its {inScope.length}</button>}
      </div>;
    })}
    {blockedHere > 0 && <p className="m-0 text-[10px] text-slate-600">{blockedHere} {blockedHere === 1 ? "is" : "are"} blocked by a constraint (planner).</p>}
  </div>;
}

function Actions({ caseId, onApplicability, applicability, ...shared }: Shared & { caseId: string; onApplicability: () => void; applicability: boolean }) {
  return <div className="flex flex-wrap gap-1.5 pt-0.5">
    <button type="button" data-testid="inspector-inspect-evidence" className={button} onClick={() => shared.onInspectEvidence(caseId)} title="Open this mention's source context in View 2">Inspect evidence</button>
    <button type="button" data-testid="inspector-refine" className={button} onClick={() => shared.onRefine(caseId)} title="Select this mention in View 3 to change its target, policy or scope (nothing changes here)">Refine decision</button>
    <button type="button" data-testid="inspector-review-applicability" aria-pressed={applicability} className={applicability ? pressedButton : button} onClick={onApplicability}
      title="Which decisions cover these mentions, and which exceptions, counterexamples or constraints apply">Review applicability</button>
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
  return <div data-testid="inspector-mention" data-case-id={caseId} className="grid gap-1">
    <div className="grid min-w-0 grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)] gap-x-3">
      <div className="grid min-w-0 content-start gap-0.5">
        <p className="m-0 truncate"><b className="text-slate-900">{surfaceOf(caseId)}</b> <span className="text-slate-500">in {petalOf(caseId)} · {occurrence.document_title || occurrence.document_id}</span></p>
        <p className="m-0 flex min-w-0 items-center gap-1"><span className="text-slate-500">Current ({working}):</span><Swatch target={targets.get(outcome.currentKey)} /><b className="truncate">{text(outcome.currentKey)}</b></p>
        {!structure && (comparing
          ? <><p data-testid="inspector-outcome-A" className="m-0 truncate" title={explainOutcome(outcomesA.get(caseId), text, decisionText)}><b>A</b> {explainOutcome(outcomesA.get(caseId), text, decisionText)}</p>
            <p data-testid="inspector-outcome-B" className="m-0 truncate" title={explainOutcome(outcomesB.get(caseId), text, decisionText)}><b>B</b> {explainOutcome(outcomesB.get(caseId), text, decisionText)}</p></>
          : <p data-testid="inspector-outcome" className="m-0 truncate" title={explainOutcome(outcome, text, decisionText)}><b style={{ color: OUTCOME[outcome.status].color }}>{OUTCOME[outcome.status].label}</b> · {explainOutcome(outcome, text, decisionText)}</p>)}
        <p data-testid="inspector-context" className="m-0 truncate font-serif italic text-slate-600" title={`${parts.before} ${occurrence.surface} ${parts.after}`}>…{left} <b className="not-italic text-slate-900">{occurrence.surface}</b> {right}…</p>
      </div>
      <ul data-testid="inspector-evidence" aria-label="What each source says" className="m-0 grid min-w-0 list-none content-start gap-px p-0">
        {rows.map((row) => <li key={row.source} data-source={row.source} data-differs={row.differs || undefined} className="flex min-w-0 items-center gap-1 text-[10px]">
          <span className="w-[5.5rem] shrink-0 truncate text-slate-500" title={row.kind === "working" ? "working annotation" : row.ai ? "AI source" : "human reference"}>{names(row.source)}{row.ai ? " (AI)" : ""}</span>
          <Swatch target={targets.get(labelKey(row.label))} /><span className="truncate">{text(labelKey(row.label))}</span>
          {row.kind !== "working" && <span className={cx("ml-auto shrink-0", row.differs ? "font-semibold text-slate-700" : "text-slate-400")}>{row.differs ? "differs" : "same"}</span>}
        </li>)}
        {occurrence.panel && <li className="text-[10px] text-slate-500">Annotators: {occurrence.panel.marked_by}/{occurrence.panel.size} marked a mention{occurrence.panel.marked_by < occurrence.panel.size ? " (not marking is not NIL)" : ""}</li>}
      </ul>
    </div>
    <Actions {...shared} caseId={caseId} applicability={applicability} onApplicability={() => setApplicability(!applicability)} />
    {applicability && <Applicability {...shared} ids={[caseId]} />}
  </div>;
}

function PetalInspector({ focus, ...shared }: Shared & { focus: Extract<Focus, { kind: "petal" }> }) {
  const { caseData, occurrenceOf, targets, names, shown, structure, onHighlight } = shared;
  const [applicability, setApplicability] = useState(false);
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
    <Actions {...shared} caseId={disputed[0] ?? ids[0]} applicability={applicability} onApplicability={() => setApplicability(!applicability)} />
    {applicability && <Applicability {...shared} ids={ids} />}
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
      return <div key={item.caseId} data-testid="review-example" data-case-id={item.caseId} className="grid min-w-0 grid-cols-[minmax(0,10rem)_minmax(0,1fr)_auto] items-baseline gap-x-2 text-[10px]">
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
