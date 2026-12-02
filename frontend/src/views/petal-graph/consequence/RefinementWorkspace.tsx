import { Fragment, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, ChevronLeft, ChevronRight, FileText, LoaderCircle, Sparkles } from "lucide-react";
import { useGovernance, type Refinement } from "../../../governance/context";
import { labelKey } from "../../../governance/decisionForm";
import { ELIGIBILITY } from "../../../governance/interpretation";
import { OUTCOME } from "../../../governance/outcomeStatus";
import { referencePlanApi } from "../../../services/referencePlanApi";
import { cx } from "../../../styles/boundaryUi";
import type { Assessment, Challenge, ChallengeKind, ChallengeOption, ChallengeSuggestions, Compilation, DecisionDraft, EligibilityStatus, PlanLabel, PlanOccurrence, Predicate, ProposedAction, WhatIfDiff } from "../../../types";
import { Section } from "./ChallengeDrawer";
import { mac, SOURCES } from "./drawerUi";
import { BASIS, CHALLENGED, CHANGE, CHANGE_ORDER, conditionPhrase, TIER, type ChangeKind, type ChangeTier, type OverlayOutcome, type OverlayTarget, type RefinementMark } from "./consequenceModel";

// ── RefinementWorkspace.tsx ───────────────────────────────────────────────────────────────────
/**
 * View 4's task panel: the selected occurrence, the counterexample workspace (challenge → exact
 * exception or general rule → preview), what a previewed refinement changes, and the what-if
 * history. Every count and occurrence comes from the backend (suggestions, what-if diffs); nothing
 * here authorizes, saves or applies: "Review for authorization" hands the chosen preview to View 3.
 */

/** The field's own marks, small: a repair change is a solid ring, scope only a dashed one, the challenged occurrence a reticle. */
export function MarkSwatch({ change, challenged = false, size = 12 }: { change?: ChangeKind | null; challenged?: boolean; size?: number }) {
  const c = size / 2, r = challenged ? size * 0.26 : size / 2 - 1.6;
  const tier = change ? TIER[CHANGE[change].tier] : null;
  return <svg width={size} height={size} aria-hidden="true" className="shrink-0">
    {change && <circle cx={c} cy={c} r={r} fill={CHANGE[change].tier === "repair" ? CHANGE[change].color : "#fff"} fillOpacity={CHANGE[change].tier === "repair" ? 0.22 : 1}
      stroke={CHANGE[change].color} strokeWidth={Math.min(1.8, tier!.ring * 0.7)} strokeDasharray={tier!.dash ? "1.6 1.2" : undefined} />}
    {challenged && <Reticle cx={c} cy={c} r={size / 2 - 1} width={1.4} />}
  </svg>;
}

/** The challenged mark: a ring with four ticks, unlike any outcome or change ring. */
export function Reticle({ cx: x = 0, cy: y = 0, r, width }: { cx?: number; cy?: number; r: number; width: number }) {
  const tick = r * 0.42;
  return <g stroke={CHALLENGED.color} strokeWidth={width} fill="none" strokeLinecap="round">
    <circle cx={x} cy={y} r={r} />
    <path d={`M${x},${y - r - tick * 0.35}v${tick}M${x},${y + r + tick * 0.35}v${-tick}M${x - r - tick * 0.35},${y}h${tick}M${x + r + tick * 0.35},${y}h${-tick}`} />
  </g>;
}

// ── A restriction's condition, in the reviewer's terms and in each occurrence's source ─────────────
export type Evidence = NonNullable<ChallengeOption["evidence"]>[number];
const Hit = ({ children }: { children: ReactNode }) => <mark data-testid="evidence-hit" className="rounded-sm bg-[#ede9fe] px-0.5 font-semibold not-italic text-[#4c1d95]">{children}</mark>;

/** Where the condition matched one occurrence, in its own source: the row's cell, the metadata value, or the word beside the mention. */
export function EvidenceText({ occurrence, predicate, evidence }: { occurrence: PlanOccurrence; predicate: Predicate; evidence: Evidence }) {
  if (predicate.field === "row" && occurrence.cell) {
    const cell = occurrence.cell, row = cell.rows[cell.target_row_offset];
    const lead = cell.column_index !== 0 && cell.headers[0] && cell.headers[0] !== predicate.key ? `${cell.headers[0]} ${row[0]} · ` : "";
    return <span data-testid="evidence-text" className="text-slate-600">{lead}{predicate.key}: <Hit>{evidence.value}</Hit></span>;
  }
  if (predicate.field !== "before" && predicate.field !== "after") return <span data-testid="evidence-text" className="text-slate-600">{predicate.key ?? predicate.field}: <Hit>{evidence.value}</Hit></span>;
  // The backend's excerpt of the matched side; the matched word is highlighted where it sits (with a leading apostrophe, as in “’s”).
  const text = evidence.excerpt, lower = text.toLowerCase(), word = evidence.value.toLowerCase();
  let at = predicate.field === "after" ? lower.indexOf(word) : lower.lastIndexOf(word);
  let end = at + word.length;
  if (at > 0 && /['’]/.test(text[at - 1])) at -= 1;
  if (at < 0) { at = 0; end = 0; }
  const quote = <>{text.slice(0, at)}<Hit>{text.slice(at, end)}</Hit>{text.slice(end)}</>;
  return <span data-testid="evidence-text" className="font-serif italic text-slate-600">
    {predicate.field === "after" ? <><b className="not-italic text-slate-900">{occurrence.surface}</b> {quote}…</> : <>…{quote} <b className="not-italic text-slate-900">{occurrence.surface}</b></>}
  </span>;
}

/** Plain words for the repair boundary (an occurrence's eligibility under the compiled reading). */
const BOUNDARY: Record<EligibilityStatus, string> = {
  eligible: "Would be repaired", needs_review: "Needs review", no_change: "Already this target", not_eligible: "Held back", not_applicable: "Outside the convention",
};

/** The contextual reading of an occurrence, in one line: what the model found in its context (model-supported, never verified). */
export function ContextReading({ reading }: { reading: NonNullable<Assessment["contextual"]> }) {
  const words = { applies: "applies", non_referential: "refers to nothing", does_not_apply: "does not apply", uncertain: "uncertain" }[reading.status];
  const chosen = reading.selection === "selected" ? reading.candidates.find((c) => c.id === reading.selected) : undefined;
  const abstained = reading.status === "applies" && reading.selection !== "selected" && reading.selection !== "not_run";
  const quote = (reading.selection_evidence[0] ?? reading.evidence[0]) || "";
  return <p data-testid="occurrence-context-reading" data-status={reading.status} data-selection={reading.selection} className="m-0 min-w-0 text-[12px] leading-snug text-slate-700"
    title={`Read in its own context by ${reading.model}: model-supported evidence for the planner, not a check of correctness.${reading.selection_reason ? ` ${reading.selection_reason}` : ""}`}>
    <span className="text-slate-500">In context: </span><b className={reading.status === "does_not_apply" ? "text-[#b45309]" : reading.status === "uncertain" ? "text-[#8a4b0a]" : "text-slate-900"}>{words}</b>
    {reading.meaning && <> — {reading.meaning}</>}
    {chosen && <> → <b className="text-slate-900">{chosen.label}</b> <span className="text-slate-500">({reading.candidates.length} verified candidate{reading.candidates.length === 1 ? "" : "s"})</span></>}
    {abstained && <> · <span className="text-[#8a4b0a]">no target: {reading.selection.replaceAll("_", " ")}</span></>}
    {quote && <span className="block truncate font-serif italic text-slate-500" title={quote}>“{quote}”</span>}
  </p>;
}

/** A rule's condition basis, as a short tag (its caution is the tag's hover text). */
const BASIS_TAG: Record<NonNullable<ChallengeOption["basis"]>, string> = { metadata: "shared metadata", table_row: "shared row value", wording: "wording match" };

const plain = (text: string) => text.replace(/ \(Q\d+\)$/, "");

/** An entity as the field draws it: the current entity is a filled core, the proposed one the ring around it. */
function EntityMark({ target, as }: { target: OverlayTarget | undefined; as: "core" | "ring" }) {
  const entity = target?.kind === "entity";
  const color = entity ? target!.color : "#898781";
  return <svg width="12" height="12" aria-hidden="true" className="shrink-0">
    {as === "core" ? <circle cx="6" cy="6" r="4.2" fill={entity ? color : "#ffffff"} stroke={entity ? "none" : color} strokeWidth="1" />
      : <circle cx="6" cy="6" r="4.4" fill="#ffffff" stroke={color} strokeWidth="2.2" />}
  </svg>;
}

function Target({ target, text, testId, as = "core", muted = false, id }: { target?: OverlayTarget; text: string; testId?: string; as?: "core" | "ring"; muted?: boolean; id?: string }) {
  return <span data-testid={testId} className={cx("inline-flex min-w-0 items-center gap-1.5 rounded-md px-1.5 py-0.5", muted ? "bg-slate-50 text-slate-500" : "bg-slate-100 text-slate-900")} title={text}>
    <EntityMark target={target} as={as} /><span className="truncate font-semibold">{plain(text)}</span>{id && <span className="shrink-0 font-normal text-slate-500">{id}</span>}</span>;
}
/** The Wikidata id in a label key ("entity:Q123"), shown only to tell apart two entities with one name. */
const idIn = (key: string | null | undefined) => (key?.startsWith("entity:") ? key.slice(7) : undefined);

// ── OccurrenceCard ────────────────────────────────────────────────────────────────────────────
type CardProps = {
  occurrence: PlanOccurrence;
  group: string;
  outcome?: OverlayOutcome;
  assessment?: Assessment;
  targets: Map<string, OverlayTarget>;
  structure: boolean;
  /** Under a previewed refinement: this occurrence's mark and the backend's per-occurrence difference. */
  mark?: RefinementMark | null;
  diff?: WhatIfDiff;
  /** When the shown refinement is a condition this occurrence matched: the condition and where it matched. */
  matched?: { predicate: Predicate; evidence: Evidence; basis?: ChallengeOption["basis"] } | null;
  onSource: () => void;
  onBack?: () => void;
};

/** What happens to the occurrence, in its own terms: a change only when its entity actually changes. */
const STAYS: Record<string, string> = { retained: "stays as it is", blocked: "held back", conflicting: "decisions conflict", unresolved: "left unresolved" };
/** The plan's effective action for an occurrence, in words (decisions 306, 309): outside the convention keeps the current annotation. */
const ACTION_TEXT: Record<string, string> = { keep: "already this target", outside_scope: "not governed here: current link kept", set_entity: "set entity",
  set_nil: "remove the link (NIL)", withhold: "withheld" };

/**
 * One occurrence in the drawer: the mention and its status, Current → Proposed in the field's own marks (an arrow
 * only when the entity would change), and "View source" (View 2 scrolls to it and flashes it; its passage is not
 * repeated here). Why it was repaired (the contextual reading, the condition it matched) is one click away.
 */
export function OccurrenceCard({ occurrence, group, outcome, assessment, targets, structure, mark, diff, matched, onSource, onBack }: CardProps) {
  const target = (key: string | null | undefined) => (key ? targets.get(key) : undefined);
  const labelTarget = (label: PlanLabel | null | undefined) => (label ? targets.get(labelKey(label)) : undefined);
  const currentTarget = target(outcome?.currentKey) ?? labelTarget(assessment?.current);
  const currentText = currentTarget?.text ?? assessment?.current.title ?? "no link";
  const eligibility = assessment && !structure ? assessment.eligibility.status : null;
  // The planner's outcome decides: a repair is shown as one only when the shown result changes the entity.
  const repaired = !structure && (outcome ? outcome.status === "changed" : eligibility === "eligible");
  const proposal = assessment?.proposal && assessment.proposal.id !== assessment.current.id ? assessment.proposal : null;
  const proposedKey = repaired ? (outcome?.proposedKey ?? (proposal ? labelKey(proposal) : null)) : proposal ? labelKey(proposal) : null;
  const proposedText = proposedKey ? (target(proposedKey)?.text ?? (proposal?.kind === "nil" ? "no link" : proposal?.title ?? proposal?.id ?? "")) : "";
  // A proposal the plan does not carry (needs review, held back): shown, but muted and with a dashed arrow.
  const pending = !repaired && Boolean(proposedKey) && !structure;
  // Two different entities with one name (a taxon at two ranks): their ids tell them apart.
  const sameName = Boolean(proposedKey && plain(proposedText) === plain(currentText) && proposedKey !== (outcome?.currentKey ?? (assessment ? labelKey(assessment.current) : null)));
  const pill = (color: string) => ({ color, background: `${color}14` });
  const status = eligibility
    ? <span data-testid="occurrence-status" data-eligibility={eligibility} title={ELIGIBILITY[eligibility].meaning} className="shrink-0 rounded-full px-2 py-px text-[11px] font-semibold" style={pill(ELIGIBILITY[eligibility].color)}>{BOUNDARY[eligibility]}</span>
    : outcome && !structure ? <span data-testid="occurrence-status" title={OUTCOME[outcome.status].help} className="shrink-0 rounded-full px-2 py-px text-[11px] font-semibold" style={pill(OUTCOME[outcome.status].color)}>{OUTCOME[outcome.status].label}</span> : null;
  const change = mark?.change ?? null;
  const reason = assessment && !structure ? assessment.eligibility.reasons[0] : undefined;
  const details = Boolean((assessment?.contextual && !structure) || matched || (change && diff?.because.length) || reason);
  return <div data-testid="occurrence-card" data-occurrence={occurrence.id} data-action={!structure ? assessment?.action : undefined} data-role={mark ? (mark.challenged ? "challenged" : change ?? undefined) : undefined} className={mac.group}>
    <div className="grid gap-2 px-3 py-2.5">
      <div className="flex min-w-0 items-center gap-2">
        <b className="min-w-0 truncate text-[14px] font-semibold tracking-[-0.01em] text-slate-900" title={`${occurrence.surface}${group ? ` · ${group}` : ""}`}>{occurrence.surface}</b>
        {status}
        <button type="button" data-testid="inspect-in-view2" className={cx(mac.quiet, "ml-auto shrink-0")} onClick={onSource} title="Show it in its source in View 2"><FileText size={12} aria-hidden="true" />View source</button>
      </div>
      <div data-testid="occurrence-transition" data-kind={repaired ? "change" : pending ? "pending" : "stays"} className="flex min-w-0 flex-wrap items-center gap-1 text-[12.5px]">
        <Target target={currentTarget} text={currentText} testId="occurrence-current" id={sameName ? idIn(outcome?.currentKey ?? (assessment ? labelKey(assessment.current) : null)) : undefined} />
        {proposedKey ? <>
          <ArrowRight size={14} aria-hidden="true" className={cx("shrink-0", repaired ? "text-slate-600" : "text-slate-300")} strokeDasharray={repaired ? undefined : "3 3"} />
          <Target target={target(proposedKey)} text={proposedText} testId="occurrence-proposed" as="ring" muted={!repaired} id={sameName ? idIn(proposedKey) : undefined} />
        </> : !structure && outcome && <span data-testid="occurrence-stays" className="text-slate-500">
          {assessment?.action === "outside_scope" || assessment?.action === "withhold" ? ACTION_TEXT[assessment.action] : STAYS[outcome.status] ?? ""}</span>}
      </div>
      {mark && (change || mark.challenged) && <p data-testid="occurrence-role" data-tier={change ? CHANGE[change].tier : undefined} className="m-0 flex min-w-0 items-center gap-1.5 text-[12px]">
        <MarkSwatch change={change} challenged={mark.challenged} />
        <span className="min-w-0 truncate">{change ? <b style={{ color: CHANGE[change].color }}>{TIER[CHANGE[change].tier].label.replace(/s$/, "")}: under B it {CHANGE[change].label}</b>
          : <span className="text-slate-500">Challenged; unchanged by this preview</span>}</span>
      </p>}
    </div>
    {details && <details data-testid="occurrence-details" className="group border-t border-[rgba(15,23,42,0.07)] text-[12px] text-slate-600">
      <summary className="flex cursor-pointer select-none list-none items-center gap-1 px-3 py-1.5 text-[11.5px] font-medium text-slate-500 hover:text-slate-800 [&::-webkit-details-marker]:hidden">
        <ChevronRight size={12} aria-hidden="true" className="transition-transform group-open:rotate-90" />Why</summary>
      <div className="grid gap-1 px-3 pb-2">
        {assessment?.contextual && !structure && <ContextReading reading={assessment.contextual} />}
        {reason && <p className="m-0 line-clamp-2 text-slate-500" title={assessment!.eligibility.reasons.join("\n")}>{reason}</p>}
        {matched && !mark?.challenged && <p data-testid="occurrence-matched" className="m-0 min-w-0" title={matched.basis ? BASIS[matched.basis].caution : undefined}>
          <span className="text-slate-500">Reached because {conditionPhrase(matched.predicate)}{matched.basis ? ` (${BASIS[matched.basis].label})` : ""}: </span>
          <EvidenceText occurrence={occurrence} predicate={matched.predicate} evidence={matched.evidence} /></p>}
        {!matched && change && diff && diff.because.length > 0 && <p className="m-0 text-slate-500">because {diff.because.join("; ")}</p>}
      </div>
    </details>}
    {onBack && <button type="button" data-testid="back-to-challenge" className="flex w-full items-center gap-1 border-t border-[rgba(15,23,42,0.07)] px-3 py-1.5 text-left text-[12px] font-medium text-[#0a64d6] hover:bg-slate-50" onClick={onBack}>
      <ChevronLeft size={13} aria-hidden="true" />Back to the challenge</button>}
  </div>;
}

/** Several selected occurrences: what each is and its status; challenging them together is below the list. */
export function SelectionList({ occurrences, assessments, groupOf, onPoint }: {
  occurrences: PlanOccurrence[]; assessments: Map<string, Assessment>; groupOf: (id: string) => string; onPoint: (id: string) => void;
}) {
  return <div data-testid="selection-list" className="grid gap-1.5">
    <h3 className={cx("m-0", mac.label)}>{occurrences.length} selected</h3>
    <ul className={cx("m-0 list-none p-0", mac.group, mac.rows)}>
      {occurrences.map((o) => { const a = assessments.get(o.id); return <li key={o.id} data-testid={`selected-${o.id}`}>
        <button type="button" className="flex w-full min-w-0 items-center gap-2 px-3 py-1.5 text-left text-[12.5px] hover:bg-slate-50" title={groupOf(o.id)} onClick={() => onPoint(o.id)}>
          <b className="min-w-0 truncate font-semibold text-slate-900">{o.surface}</b>
          <span className="min-w-0 flex-1 truncate text-[11.5px] text-slate-400">{groupOf(o.id)}</span>
          {a && <span className="shrink-0 text-[11.5px] font-semibold" style={{ color: ELIGIBILITY[a.eligibility.status].color }}>{BOUNDARY[a.eligibility.status]}</span>}
        </button>
      </li>; })}
    </ul>
  </div>;
}

// ── ChallengeWorkspace ────────────────────────────────────────────────────────────────────────
const actionOf = (option: ChallengeOption): ProposedAction => option.kind === "agent_revision"
  ? { kind: "agent_revision", description: option.description ?? "AI-revised reading", body: option.body!, decisions: [], suggestion_id: option.suggestion_id ?? null }
  : { kind: option.kind === "no_generalization" ? "unresolved" : option.kind, description: option.description ?? option.kind, body: option.body ?? null, decisions: option.decisions ?? [] };

const CHIP_OK = "inline-flex items-center rounded-full bg-[#e6f4f1] px-1.5 text-[11px] font-medium text-[#0f6b5f]";

/** P3's constraint check: a compact "Grounded" chip (details in its tooltip), or why it is not supported, in words. */
function ConstraintLine({ constraints }: { constraints: NonNullable<ChallengeOption["constraints"]> }) {
  const kept = constraints.positives.length;
  if (constraints.supported) return <span data-testid="refinement-constraints" data-supported="true" className={CHIP_OK}
    title={`Addresses the counterexample${kept ? ` · keeps your ${kept} accepted example${kept === 1 ? "" : "s"}` : ""} · grounded in the source and executable`}>✓ Grounded</span>;
  return <p data-testid="refinement-constraints" data-supported="false" className="m-0 text-[11.5px] text-[#8a4b0a]">Not supported: {constraints.reasons.join("; ")}</p>;
}

const correction = (options: ChallengeOption[], targets: Record<string, string>, challenge: Challenge): ProposedAction | null => {
  const decisions: DecisionDraft[] = Object.entries(targets).flatMap(([occurrenceId, entityId]) => {
    const candidate = options.flatMap((o) => o.candidates ?? []).find((c) => c.id === entityId);
    return candidate ? [{ kind: "explicit_label" as const, label: { kind: "entity" as const, id: candidate.id, title: candidate.title },
      scope: { kind: "annotation" as const, occurrence_ids: [occurrenceId] }, rationale: `Wrong target (challenge ${challenge.id}): ${challenge.feedback || "reviewer correction"}` }] : [];
  });
  return decisions.length ? { kind: "target_correction", description: `Reviewer's target for ${decisions.length} occurrence(s)`, decisions } : null;
};

/** Which history entry (B1, B2, …) previewed exactly this action, if any. */
const previewedAs = (history: Refinement[], action: ProposedAction | null) =>
  action ? history.findIndex((s) => JSON.stringify(s.action) === JSON.stringify(action)) : -1;

/** One fix: a row of the drawer's group (its letter, a short title, its Preview), with any detail below. */
function Choice({ testId, letter, title, children, footer, action, chosen }: { testId: string; letter: string; title: ReactNode; children?: ReactNode; footer?: ReactNode; action: ReactNode; chosen?: boolean }) {
  return <section data-testid={testId} data-chosen={chosen || undefined} className={cx("relative grid min-w-0 gap-1 px-3 py-2 transition-colors", chosen && "bg-[#0a64d6]/[0.05]")}>
    {chosen && <span aria-hidden="true" className="absolute inset-y-1.5 left-0 w-[3px] rounded-r bg-[#0a64d6]" />}
    <div className="flex min-w-0 items-center gap-2">
      <span className="grid h-[18px] w-[18px] shrink-0 place-items-center rounded-[5px] bg-[rgba(15,23,42,0.07)] text-[10px] font-bold text-slate-600">{letter}</span>
      <h4 className="m-0 min-w-0 flex-1 text-[12.5px] font-semibold text-slate-900">{title}</h4>
      <span className="flex shrink-0 items-center gap-1">{action}</span>
    </div>
    {children && <div className="min-w-0 pl-[26px] text-[12px] leading-snug text-slate-600">{children}</div>}
    {footer && <div className="flex min-w-0 flex-wrap items-center gap-2 pl-[26px]">{footer}</div>}
  </section>;
}

/**
 * The counterexample workspace. The challenge is recorded when it opens (its kind was the reviewer's
 * click); the backend then suggests refinements. For "shouldn't be repaired": A, an exact exception
 * for the challenged occurrences, and B, a reusable rule (an outside-scope condition the challenged
 * occurrences share), each previewed as a real what-if. Other kinds keep their own semantics.
 * The drawer's title bar names the challenge and discards it.
 */
export function ChallengeWorkspace({ compiled, occurrenceIds, kind, challenge, suggested, recordError, occurrenceOf, history, current, onPreviewed, onSelect, ripple }: {
  compiled: Compilation;
  occurrenceIds: string[];
  kind: ChallengeKind;
  /** Recorded once by View 4 when the challenge opens (never by this panel, which may remount). */
  challenge: Challenge | null;
  suggested: ChallengeSuggestions | null;
  recordError: string;
  occurrenceOf: (id: string) => PlanOccurrence | undefined;
  history: Refinement[];
  current: Refinement | null;
  onPreviewed: (snapshot: Refinement) => void;
  onSelect: (snapshot: Refinement) => void;
  /** What the shown preview changes beyond the challenge (RippleOverview, compact). */
  ripple?: ReactNode;
}) {
  // On a remount (back from another occurrence), the B row shows the rule that is shown as B.
  const [rule, setRule] = useState(() => {
    const shown = current?.option.predicate ? JSON.stringify(current.option.predicate) : null;
    const index = (suggested?.options ?? []).filter((o) => o.kind === "scope_restriction").findIndex((o) => JSON.stringify(o.predicate) === shown);
    return Math.max(0, index);
  });
  const [targets, setTargets] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState("");
  const compiler = useQuery({ queryKey: ["reference-plan", "compiler", compiled.case_id], queryFn: () => referencePlanApi.compilerStatus(compiled.case_id), staleTime: Infinity });
  const contextualOn = Boolean(compiler.data?.contextual?.available);
  // P3 (decision 298): for "shouldn't be repaired", the counterexample is sent to the refinement agent as soon as the challenge
  // is recorded, where a provider may read this dataset. Cached per challenge, so returning to it never asks again.
  // Decision 323: P3 runs only where the diagnosed failure is a boundary of the convention's meaning, whatever concern raised it.
  const diagnosis = suggested?.diagnosis;
  const semantic = kind === "outside_scope" || Boolean(diagnosis?.p3_warranted);
  const p3Supported = semantic && Boolean(compiler.data?.available) && compiler.data?.contextual?.licensing_allows !== false;
  const p3 = useQuery({ queryKey: ["reference-plan", "agent-revision", challenge?.id ?? ""], queryFn: () => referencePlanApi.agentRevision(challenge!.id, contextualOn || undefined),
    enabled: Boolean(challenge && p3Supported && compiler.data && (kind === "outside_scope" || diagnosis)), staleTime: Infinity, gcTime: Infinity, retry: false });
  const governance = useGovernance();
  // A retrieval failure (decision 307/308): the challenged occurrences re-read in context, with the one bounded recovery pass.
  const [reassessed, setReassessed] = useState<ChallengeOption | null>(null);
  const reassess = () => run("reassess", async () => {
    if (!challenge) return;
    const option = await referencePlanApi.reassessTarget(challenge.id);
    setReassessed(option);
    const picked = Object.fromEntries((option.occurrences ?? []).flatMap((o) => (o.selected ? [[o.occurrence_id, o.selected.id]] : [])));
    setFound((now) => ({ ...now, ...Object.fromEntries((option.occurrences ?? []).map((o) => [o.occurrence_id, (o.candidates ?? []).map((c) => ({ id: c.id, title: c.label, role: c.sources.includes("recovery") ? "recovered in context" : "verified candidate" }))])) }));
    setTargets((now) => ({ ...picked, ...now }));
  });
  const ai = p3.data?.kind === "agent_revision" ? p3.data : null;
  const aiNone = p3.data && p3.data.kind !== "agent_revision" ? p3.data : null;
  // P3 unavailable here (no provider, restricted text, or no recorded answer under replay): the backend's shared-context conditions stand in.
  const p3Pending = p3Supported && (compiler.isLoading || p3.isLoading) && !p3.isError;
  // A wrong entity: the AI step reads the reviewer's note and prefills the entity it names (verified candidates only).
  const assist = useQuery({ queryKey: ["reference-plan", "assist", challenge?.id ?? ""], queryFn: () => referencePlanApi.assistChallenge(challenge!.id, { peers: false }),
    enabled: Boolean(challenge && kind === "wrong_target"), staleTime: Infinity, gcTime: Infinity, retry: false });
  const [prefilled, setPrefilled] = useState<unknown>(null);
  if (assist.data && prefilled !== assist.data) {
    setPrefilled(assist.data);
    setTargets((now) => ({ ...Object.fromEntries(assist.data.fixes.flatMap((f) => (f.entity ? [[f.occurrence_id, f.entity.id]] : []))), ...now }));
  }
  const [found, setFound] = useState<Record<string, Array<{ id: string; title: string; role: string }>>>({});
  const [presetFor, setPresetFor] = useState<string | null>(null);
  const run = async (what: string, step: () => Promise<void>) => {
    setBusy(what); setError("");
    try { await step(); } catch (failure) { setError(failure instanceof Error ? failure.message : String(failure)); } finally { setBusy(null); }
  };
  const preview = (option: ChallengeOption, action: ProposedAction | null, key: string) => run(key, async () => {
    if (!action || !challenge) return;
    // P3 already previewed its own refinement (the exact what-if it was checked on); other options are previewed here.
    // Decision 309: every preview is asked with its challenge, so it reports whether it produces what the reviewer expected.
    const result = option.kind === "agent_revision" && option.preview?.complete ? { ...option.preview, expectation: option.expectation ?? option.constraints?.expectation ?? null }
      : await referencePlanApi.whatIf(compiled.interpretation_id, { body: action.body ?? undefined, decisions: action.decisions ?? [], compilation_id: compiled.id, challenge_id: challenge.id, ...(contextualOn ? { contextual: true } : {}) });
    onPreviewed({ challenge, option, action, preview: result, review: false });
  });
  const surfaces = [...new Set(occurrenceIds.map((id) => occurrenceOf(id)?.surface ?? id))];
  const who = occurrenceIds.length === 1 ? `“${surfaces[0]}”` : `${occurrenceIds.length} occurrences`;
  const options = suggested?.options ?? [];
  const exception = options.find((o) => o.kind === "exception");
  // B: P3's one reusable refinement where it runs; none when it finds no generalization; the shared-context conditions only where P3 cannot run.
  const rules = ai ? [ai] : aiNone || p3Pending ? [] : options.filter((o) => o.kind === "scope_restriction");
  // The entities a wrong-target correction may choose from: the AI step's verified candidates (or the suggestions'), plus any the reviewer searched.
  // The entity the reviewer expects, per occurrence: the one they named, or (for "Keep current") its current link.
  const expectedOf = (id: string) => {
    if (challenge?.expected?.kind === "entity" && challenge.expected.id) return { id: challenge.expected.id, title: challenge.expected.title ?? challenge.expected.id, role: "your expectation" };
    const current = challenge?.expected_action === "keep_existing" ? challenge.original.find((o) => o.occurrence_id === id)?.current : undefined;
    return current?.kind === "entity" && current.id ? { id: current.id, title: current.title ?? current.id, role: "your expectation" } : null;
  };
  const listed = (id: string) => { const expectedEntity = expectedOf(id);
    return [...(expectedEntity ? [expectedEntity] : []), ...(assist.data?.candidates[id] ?? options.find((o) => o.occurrence_id === id)?.candidates ?? [])
      .filter((c) => c.role !== "proposal" && c.id !== expectedEntity?.id)]; };
  // The entity the reviewer said it should be is preselected once per challenge (a reviewer's choice, still previewed first).
  if (challenge && presetFor !== challenge.id && occurrenceIds.some((id) => expectedOf(id))) {
    setPresetFor(challenge.id);
    setTargets((now) => ({ ...Object.fromEntries(occurrenceIds.flatMap((id) => { const e = expectedOf(id); return e ? [[id, e.id]] : []; })), ...now }));
  }
  const targetOptions: ChallengeOption[] = occurrenceIds.map((id) => ({ kind: "target_correction" as const, occurrence_id: id,
    candidates: [...listed(id), ...(found[id] ?? []).filter((f) => !listed(id).some((c) => c.id === f.id))] }));
  const search = (id: string, query: string) => run(`search:${id}`, async () => {
    if (query.trim().length < 2) return;
    const { results } = await referencePlanApi.entitySearch(query.trim());
    setFound((now) => ({ ...now, [id]: results.map((r) => ({ id: r.id, title: r.label, role: "Wikidata search" })) }));
  });
  const chosenRule = rules[Math.min(rule, Math.max(0, rules.length - 1))];
  const isShown = (action: ProposedAction | null) => Boolean(current && action && JSON.stringify(current.action) === JSON.stringify(action));
  /** A preview's place in the history, as a chip that restores it. */
  const state = (action: ProposedAction | null) => {
    const index = previewedAs(history, action);
    if (index < 0) return null;
    const snapshot = history[index];
    const shown = current?.preview === snapshot.preview;
    return <button type="button" data-testid="option-previewed" aria-pressed={shown} className={cx("h-5 rounded-full px-1.5 text-[11px] font-semibold tabular-nums transition-colors", shown ? "bg-[#0a64d6] text-white" : "bg-[rgba(15,23,42,0.07)] text-slate-600 hover:bg-[rgba(15,23,42,0.12)]")}
      title={shown ? "Shown on the field as B" : "Show this preview as B"} onClick={() => onSelect(snapshot)}>
      B{index + 1} · {snapshot.preview.complete ? `${snapshot.preview.summary?.changed ?? 0} change${snapshot.preview.summary?.changed === 1 ? "" : "s"}` : "not available"}</button>;
  };
  const previewButton = (testId: string, action: ProposedAction | null, option: ChallengeOption | undefined, key: string) => <>
    {state(action)}
    {previewedAs(history, action) < 0 && <button type="button" data-testid={testId} className={mac.secondary} disabled={Boolean(busy) || !action || !option}
      onClick={() => option && void preview(option, action, key)}>{busy === key ? <><LoaderCircle size={12} className="animate-spin" aria-hidden="true" />Preview</> : "Preview"}</button>}
  </>;
  const ruleName = (o: ChallengeOption) => (o.kind === "agent_revision" ? "AI-revised reading" : `Not when ${o.predicate ? conditionPhrase(o.predicate) : o.description}`);

  // Decision 309: the fixes are those the diagnosis routes to (its order first), then the concern's own, so every diagnosis
  // is actionable whatever concern raised it. Letters follow the shown order.
  const byRoute: Record<string, string[]> = { agent_revision: ["agent_revision", "exception"], target_correction: ["target_correction"],
    contextual_reassessment: ["contextual_reassessment", "target_correction"], withhold: ["withhold"], intent_review: ["intent_review"] };
  const routedActions = diagnosis?.actions ?? (diagnosis ? byRoute[diagnosis.route] ?? [] : []);
  const has = (name: string) => routedActions.includes(name);
  const nilOption = options.find((o) => o.kind === "nil_correction");
  const withhold = options.find((o) => o.kind === "withhold");
  const expectsNil = challenge?.expected_action === "set_nil";
  const own: Record<ChallengeKind, string[]> = { outside_scope: ["exception", "agent_revision"], wrong_target: ["target_correction"], insufficient_evidence: ["withhold"], misread_intent: ["intent_review"] };
  const offered = (name: string) => ({
    intent_review: kind === "misread_intent" || has("intent_review"), exception: Boolean(exception) && (kind === "outside_scope" || has("exception")),
    agent_revision: kind === "outside_scope" || semantic, contextual_reassessment: kind === "wrong_target" && has("contextual_reassessment"),
    target_correction: kind === "wrong_target" || has("target_correction"), nil_correction: Boolean(nilOption), withhold: Boolean(withhold) && (kind === "insufficient_evidence" || has("withhold")),
  } as Record<string, boolean>)[name] ?? false;
  const order = [...new Set([...routedActions, ...own[kind]])].filter(offered);
  let letters = 0;
  const letter = () => "ABCDEFGH"[letters++] ?? "·";
  const noRule = (text: string) => <p data-testid="no-general-rule" data-ai={aiNone ? "true" : undefined} className={cx("m-0 truncate px-3 py-2", mac.meta)}
    title={aiNone ? `${aiNone.distinction || aiNone.description}${aiNone.why_included ? ` (it was included because ${aiNone.why_included})` : ""}` : undefined}>{text}</p>;
  const choices: Record<string, (l: string) => ReactNode> = {
    intent_review: (l) => <Choice testId="refinement-option-intent_review" letter={l} title="Revise the reading in View 3"
      action={<button type="button" data-testid="open-reading" className={mac.secondary} disabled={!governance} onClick={() => governance?.requestFocus("decision", occurrenceIds[0])}>Open</button>}>
      <span>Re-interpret your convention, or switch the usage back to your own words. An outcome-level fix would leave the misreading in place.</span>
    </Choice>,
    exception: (l) => <Choice testId="refinement-option-exception" letter={l} title={occurrenceIds.length === 1 ? "Exclude only this" : `Exclude only these ${occurrenceIds.length}`}
      chosen={isShown(exception ? actionOf(exception) : null)} action={previewButton("preview-exception", exception ? actionOf(exception) : null, exception, "exception")}>
      {expectsNil && <span data-testid="exception-keeps-link" className="text-[#8a4b0a]" title={`Excluding is not “no link”. ${exception?.note ?? ""}`.trim()}>Keeps the current link</span>}
    </Choice>,
    agent_revision: (l) => p3Pending ? <p data-testid="p3-pending" className={cx("m-0 flex items-center gap-1.5 px-3 py-2", mac.meta)}><LoaderCircle size={12} className="animate-spin" aria-hidden="true" />Finding a reusable refinement…</p>
      : aiNone ? noRule(kind === "outside_scope" ? "No reusable refinement: only this exception." : "No reusable refinement: correct this occurrence only.")
      : !rules.length && kind !== "outside_scope" ? (p3Supported ? null : noRule(compiler.data?.contextual?.licensing_allows === false
        ? "A reusable refinement needs the AI, which may not read this dataset's text." : "A reusable refinement needs the AI, which is not configured here."))
      : <Choice testId={kind === "outside_scope" ? "refinement-option-scope_restriction" : "refinement-option-agent_revision"} letter={l} chosen={isShown(chosenRule ? actionOf(chosenRule) : null)}
        title={chosenRule && rules.length === 1 ? <span data-testid="rule-condition" className="block truncate font-semibold" title={ruleName(chosenRule)}>{ruleName(chosenRule)}</span> : "Refine the rule"}
        action={chosenRule ? previewButton("preview-rule", actionOf(chosenRule), chosenRule, "rule") : null}>
        {chosenRule ? <div className="grid gap-1">
          {rules.length > 1 && <>
            <span data-testid="rule-condition" className="sr-only">{ruleName(chosenRule)}</span>
            <select aria-label="Condition" data-testid="rule-choice" value={Math.min(rule, rules.length - 1)} onChange={(event) => setRule(Number(event.target.value))}
              className={cx(mac.field, "truncate py-0.5 font-medium")}>{rules.map((o, index) => <option key={index} value={index}>{ruleName(o)}</option>)}</select>
          </>}
          {(chosenRule.affected || chosenRule.basis) && <p className="m-0 flex min-w-0 flex-wrap items-center gap-x-2 gap-y-0.5">
            {chosenRule.affected && <span data-testid="option-reach" className={mac.meta}>Reaches {chosenRule.affected.length}{chosenRule.extra?.length ? <> · <b className="font-semibold text-slate-700">{chosenRule.extra.length} not inspected</b></> : " · only the challenged"}</span>}
            {chosenRule.basis && <span data-testid="rule-basis" data-basis={chosenRule.basis} title={`Shared by the challenged ${occurrenceIds.length === 1 ? "occurrence" : "occurrences"}. ${BASIS[chosenRule.basis].caution}`}
              className="rounded-full bg-[#fdf3e3] px-1.5 text-[11px] font-medium text-[#8a4b0a]">{BASIS_TAG[chosenRule.basis]}</span>}
          </p>}
          {chosenRule.kind === "agent_revision" && <>
            {/* At a glance: whether it does what the reviewer asked, and whether it is grounded. A failed check keeps its words. */}
            {(chosenRule.expectation || chosenRule.constraints?.supported) && <p className="m-0 flex flex-wrap items-center gap-1">
              {chosenRule.expectation && (chosenRule.expectation.status === "achieves"
                ? <span data-testid="option-expectation" data-status="achieves" className={CHIP_OK} title={chosenRule.expectation.summary}>✓ As expected</span>
                : <span data-testid="option-expectation" data-status={chosenRule.expectation.status} className="text-[11.5px] font-medium text-[#8a4b0a]">
                  {chosenRule.expectation.status === "incomplete" ? "Incomplete: " : ""}{chosenRule.expectation.summary}</span>)}
              {chosenRule.constraints?.supported && <ConstraintLine constraints={chosenRule.constraints} />}
            </p>}
            {chosenRule.constraints && !chosenRule.constraints.supported && <ConstraintLine constraints={chosenRule.constraints} />}
            {chosenRule.body?.assumptions.map((a) => <p key={a.text} className="m-0 text-[11.5px] text-[#8a4b0a]">Assumption: {a.text}</p>)}
            {(chosenRule.distinction || chosenRule.changes) && <details data-testid="refinement-why" className="text-[11.5px]">
              <summary className="cursor-pointer select-none text-slate-500 hover:text-slate-700">Why</summary>
              {chosenRule.distinction && <p data-testid="refinement-distinction" className="m-0 mt-1 text-slate-700">{chosenRule.distinction}</p>}
              {chosenRule.changes && (() => { const parts = [...chosenRule.changes.outside_scope.map((c) => `not when ${c}`), ...chosenRule.changes.applies_when.map((c) => `only when ${c}`), ...chosenRule.changes.semantic_requirements.map((r) => `in context: ${r}`), ...(chosenRule.changes.target_changed ? ["target changed"] : [])].join(" · ");
                return <p data-testid="refinement-changes" className="m-0 mt-1 text-slate-500">{parts || "no change to the reading"}</p>; })()}
            </details>}
          </>}
        </div> : <p data-testid="no-general-rule" className={cx("m-0", mac.meta)} title={`The challenged ${occurrenceIds.length === 1 ? "occurrence shares" : "occurrences share"} no context feature (a field value or the neighbouring words) that the planner can state as a condition without switching the convention off.`}>No shared condition found.</p>}
      </Choice>,
    contextual_reassessment: (l) => <Choice testId="refinement-option-reassess" letter={l} title="Search again in context"
      action={reassessed?.decisions?.length ? previewButton("preview-reassess", actionOf(reassessed), reassessed, "reassess")
        : <button type="button" data-testid="reassess" className={mac.secondary} disabled={Boolean(busy)} onClick={() => void reassess()}>{busy === "reassess" ? <LoaderCircle size={12} className="animate-spin" aria-hidden="true" /> : "Search"}</button>}>
      <span data-testid="reassess-result">{reassessed ? reassessed.description : "Re-read in context, with one recovery search for the referent the context names; verified candidates only."}</span>
    </Choice>,
    target_correction: (l) => <Choice testId="refinement-option-target_correction" letter={l} title="Set the right entity"
      action={previewButton("preview-target", challenge ? correction(targetOptions, targets, challenge) : null, targetOptions[0], "target")}>
      <ul className="m-0 grid list-none gap-1.5 p-0" title="A reviewer's decision for this occurrence, not a change to the convention">
        {occurrenceIds.map((id) => { const reason = assist.data?.fixes.find((f) => f.occurrence_id === id)?.reason;
          return <li key={id} className="grid min-w-0 gap-1">
            <select aria-label={`Target for ${id}`} data-testid={`target-${id}`} value={targets[id] ?? ""} onChange={(event) => setTargets({ ...targets, [id]: event.target.value })} className={cx(mac.field, "py-0.5")}>
              <option value="">{assist.isLoading ? "Reading your note…" : occurrenceIds.length > 1 ? `${occurrenceOf(id)?.surface}: choose…` : "Choose an entity…"}</option>
              {(targetOptions.find((o) => o.occurrence_id === id)?.candidates ?? []).map((c) => <option key={c.id} value={c.id}>{c.title} ({c.id}){c.role === "Wikidata search" ? " · Wikidata search" : c.role === "your expectation" ? " · your expectation" : ""}</option>)}
            </select>
            {assist.data?.mode === "ai" && reason && <p data-testid="fix-reason" className={cx("m-0 flex items-start gap-1.5", mac.meta)}><Sparkles size={12} aria-hidden="true" className="mt-px shrink-0 text-[#0a64d6]" />{reason}</p>}
            {assist.data?.support && assist.data.support.status !== "supported" && <p data-testid="fix-support" className="m-0 text-[12px] text-[#8a4b0a]" title={assist.data.support.quote ? `“${assist.data.support.quote}”` : undefined}>
              {assist.data.support.status === "not_supported" ? "The text may not support your note" : "The text is unclear about your note"}{assist.data.support.reason ? `: ${assist.data.support.reason}` : "."}</p>}
            {assist.data?.conflict && <p data-testid="fix-conflict" className="m-0 text-[12px] text-[#8a4b0a]" title={assist.data.conflict.reason}>Your convention says “{assist.data.conflict.clause}”; this decision overrides it here only.</p>}
            <form className="flex min-w-0 items-center gap-1.5" onSubmit={(event) => { event.preventDefault(); void search(id, String(new FormData(event.currentTarget).get("q") ?? "")); }}>
              <input name="q" data-testid={`entity-search-${id}`} aria-label="Search Wikidata" placeholder="Search Wikidata…" className={cx(mac.field, "py-0.5")} />
              <button type="submit" className={mac.secondary} disabled={busy === `search:${id}`}>{busy === `search:${id}` ? <LoaderCircle size={12} className="animate-spin" aria-hidden="true" /> : "Search"}</button>
            </form>
          </li>; })}
      </ul>
    </Choice>,
    nil_correction: (l) => <Choice testId="refinement-option-nil_correction" letter={l} title={occurrenceIds.length === 1 ? "Set no link" : `Set no link for these ${occurrenceIds.length}`}
      chosen={isShown(nilOption ? actionOf(nilOption) : null)} action={previewButton("preview-nil", nilOption ? actionOf(nilOption) : null, nilOption, "nil")}>
      <span title="Removes the link (NIL) here only: a reviewer's decision for exactly these occurrences, not a change to the convention. It stays a draft until you authorize it in View 3.">{occurrenceIds.length === 1 ? "This mention only" : "These mentions only"}</span>
    </Choice>,
    withhold: (l) => <Choice testId="refinement-option-withhold" letter={l} title="Withhold the proposal"
      action={previewButton("preview-withhold", withhold ? actionOf(withhold) : null, withhold, "withhold")}>
      <span title="Leaves them unresolved until evidence supports a target; missing evidence is not treated as a wrong target.">Leave {who} unresolved</span>
    </Choice>,
  };

  return <div data-testid="challenge-flow" data-kind={kind} data-step={!challenge ? "record" : current ? "previewed" : "propose"} className="grid gap-3">
    {!suggested && !error && !recordError && <p className={cx("m-0 flex items-center gap-1.5 px-1", mac.meta)}><LoaderCircle size={12} className="animate-spin" aria-hidden="true" />{challenge ? "Finding fixes…" : "Recording…"}</p>}
    {suggested && diagnosis && <p data-testid="challenge-diagnosis" data-source={diagnosis.source} data-route={diagnosis.route} className={cx("m-0 px-1", mac.meta)}
      title={diagnosis.occurrences.map((o) => o.basis).filter((b, i, all) => all.indexOf(b) === i).join("; ")}>
      Diagnosed: <b className="font-semibold text-slate-700">{SOURCES[diagnosis.source]?.label ?? diagnosis.source}</b> → {SOURCES[diagnosis.source]?.route ?? diagnosis.route}</p>}
    {suggested && <Section title="Fixes">
      <div className={cx(mac.group, mac.rows)}>{order.map((name) => <Fragment key={name}>{choices[name]?.(letter())}</Fragment>)}</div>
    </Section>}
    {suggested && current?.preview.complete && current.preview.expectation && <p data-testid="preview-expectation" data-status={current.preview.expectation.status}
      className={cx("m-0 px-1 text-[12px]", current.preview.expectation.status === "achieves" ? "text-[#0f6b5f]" : "text-[#8a4b0a]")}>{current.preview.expectation.summary}</p>}
    {suggested && current?.preview.complete && ripple && <Section title="Preview">{ripple}</Section>}
    {suggested && current?.preview && !current.preview.complete && <p data-testid="refinement-preview" data-complete="false" className="m-0 px-1 text-[12px] text-[#8a4b0a]">Preview not available: {current.preview.reason}</p>}
    {(error || recordError) && <p role="alert" className="m-0 px-1 text-[12px] text-[#b42318]">{error || recordError}</p>}
  </div>;
}

// ── HistoryStrip ──────────────────────────────────────────────────────────────────────────────
const SHORT: Record<string, string> = { exception: "exception", scope_restriction: "rule", agent_revision: "AI reading", target_correction: "target", withhold: "withhold", unresolved: "open" };

/** Original → B1 → B2 …: each a real what-if computed for this challenge; selecting one shows it as B. Nothing is authorized here. */
export function HistoryStrip({ history, current, onSelect, onReview, reviewing, error }: {
  history: Refinement[]; current: Refinement | null; onSelect: (snapshot: Refinement | null) => void; onReview: () => void; reviewing: boolean; error: string;
}) {
  const chip = (on: boolean) => cx("h-6 shrink-0 rounded-[6px] px-2 text-[11.5px] transition-all", on ? "bg-white font-semibold text-slate-900 shadow-[0_0_0_0.5px_rgba(15,23,42,0.1),0_1px_3px_rgba(15,23,42,0.12)]" : "text-slate-500 hover:text-slate-800");
  return <div data-testid="refinement-history" className="grid min-w-0 gap-2 border-t border-[rgba(15,23,42,0.08)] bg-[#eceef1] px-3 py-2.5">
    <div role="group" aria-label="Computed what-if versions" className="flex min-w-0 flex-wrap items-center gap-0.5 rounded-[8px] bg-[rgba(15,23,42,0.06)] p-0.5">
      <button type="button" data-testid="history-original" aria-pressed={!current} className={chip(!current)} title="The compiled proposal, without a refinement" onClick={() => onSelect(null)}>Original</button>
      {history.map((snapshot, index) => {
        const on = current?.preview === snapshot.preview;
        return <button key={index} type="button" data-testid="refinement-history-item" aria-pressed={on} className={chip(on)} title={snapshot.action.description} onClick={() => onSelect(snapshot)}>
          B{index + 1} <span className="font-normal text-slate-400">{SHORT[snapshot.action.kind] ?? snapshot.action.kind}</span> <span className="tabular-nums text-slate-500">{snapshot.preview.complete ? `±${snapshot.preview.summary?.changed ?? 0}` : "n/a"}</span>
        </button>;
      })}
      {history.length === 0 && <span className="px-1.5 text-[11.5px] text-slate-400">No previews yet</span>}
    </div>
    {error && <span role="alert" className="text-[11.5px] text-[#b42318]" title={error}>{error}</span>}
    <button type="button" data-testid="review-refinement" className={cx(mac.primary, "w-full")} disabled={!current?.preview.complete || reviewing} onClick={onReview}
      title={current ? "Open this preview in View 3, where only your explicit authorization makes it active" : "Select a preview (B1, B2…) first"}>
      {reviewing ? "Opening…" : "Review for authorization"}<ArrowRight size={13} aria-hidden="true" /></button>
  </div>;
}

// ── RippleOverview ────────────────────────────────────────────────────────────────────────────
/**
 * What the shown refinement changes, in the drawer: how many occurrences, how many of them the reviewer did not
 * inspect (each tier highlights them in Views 1–4), and, for a condition, why they are reached. The list of them is
 * one click away; every occurrence is selectable and every one is a backend what-if diff.
 */
export function RippleOverview({ refinement, marks, groupOf, occurrenceOf, onSelect, onHighlight, label }: {
  refinement: Refinement;
  /** Which history entry it is (B1, B2, …). */
  label?: string;
  marks: Map<string, RefinementMark>;
  groupOf: (occurrenceId: string) => string;
  occurrenceOf: (occurrenceId: string) => PlanOccurrence | undefined;
  onSelect: (occurrenceId: string) => void;
  onHighlight: (label: string, occurrenceIds: string[]) => void;
}) {
  const preview = refinement.preview;
  if (!preview.complete) return <p data-testid="refinement-preview" data-complete="false" className="m-0 text-[12.5px] text-[#8a4b0a]">Preview not available: {preview.reason}</p>;
  const others = [...marks].filter(([, mark]) => !mark.challenged && mark.change).map(([id, mark]) => ({ id, change: mark.change! }))
    .sort((a, b) => CHANGE_ORDER.indexOf(a.change) - CHANGE_ORDER.indexOf(b.change) || groupOf(a.id).localeCompare(groupOf(b.id)));
  const tierOf = (tier: ChangeTier) => others.filter((o) => CHANGE[o.change].tier === tier);
  const predicate = refinement.option.kind === "scope_restriction" ? refinement.option.predicate : undefined;
  const evidence = new Map((refinement.option.evidence ?? []).map((e) => [e.occurrence_id, e]));
  const basis = refinement.option.basis;
  const total = preview.diffs?.length ?? 0;
  const why = predicate ? `They are reached because ${conditionPhrase(predicate)}${basis ? ` — ${BASIS[basis].label} the challenged occurrence shares, not a verified reason.` : "."}` : "";
  return <div data-testid="ripple-overview" className={mac.group}>
    <div className="grid gap-1 px-3 py-2">
      <p data-testid="refinement-preview" data-complete="true" className="m-0 flex min-w-0 items-baseline gap-1.5 text-[12.5px] text-slate-700">
        {label && <span className="rounded-full bg-[#0a64d6] px-1.5 text-[11px] font-semibold text-white">{label}</span>}
        <span>Changes <b data-testid="ripple-total" className="tabular-nums text-slate-900">{total}</b> occurrence{total === 1 ? "" : "s"}</span></p>
      {others.length > 0 ? <p className="m-0 flex min-w-0 flex-wrap items-center gap-x-2 gap-y-0.5 text-[12px] text-slate-600">
        <span><b data-testid="ripple-others" className="tabular-nums text-slate-900">{others.length}</b> not inspected:</span>
        {(["repair", "scope"] as const).map((tier) => tierOf(tier).length > 0 && <button key={tier} type="button" data-testid={`ripple-tier-${tier}`} data-count={tierOf(tier).length}
          className="inline-flex items-center gap-1 rounded-[5px] px-1 hover:bg-[rgba(15,23,42,0.06)]" title={`${TIER[tier].help}. Highlight them in Views 1–4.`}
          onClick={() => onHighlight(`${TIER[tier].label.toLowerCase()} under B`, tierOf(tier).map((o) => o.id))}>
          <MarkSwatch change={tierOf(tier)[0].change} size={11} /><b className="tabular-nums">{tierOf(tier).length}</b> {TIER[tier].label.toLowerCase()}</button>)}
      </p> : <p data-testid="ripple-local" className="m-0 text-[12px] text-[#0f6b5f]">Local: nothing else changes</p>}
      {(preview.partition?.unresolved.length ?? 0) > 0 && <p data-testid="ripple-unresolved" className="m-0 text-[12px] text-[#b45309]">{preview.partition!.unresolved.length} unresolved or in conflict</p>}
      {others.length > 0 && predicate && <p data-testid="ripple-condition" className="m-0 truncate text-[11.5px] text-slate-500" title={why}>
        Via <b className="font-semibold text-slate-700">{conditionPhrase(predicate)}</b>{basis ? " · unverified" : ""}<span className="sr-only">. {why}</span></p>}
    </div>
    {others.length > 0 && <details data-testid="ripple-inspector" className="group border-t border-[rgba(15,23,42,0.07)] text-[12px]">
      <summary className="flex cursor-pointer select-none list-none items-center gap-1 px-3 py-1.5 text-[11.5px] font-medium text-slate-500 hover:text-slate-800 [&::-webkit-details-marker]:hidden">
        <ChevronRight size={12} aria-hidden="true" className="transition-transform group-open:rotate-90" />Inspect {others.length}</summary>
      <ul className={cx("m-0 list-none p-0 pb-1", mac.rows)}>
      {others.slice(0, 12).map(({ id, change }) => { const occurrence = occurrenceOf(id); const hit = evidence.get(id);
        return <li key={id}><button type="button" data-testid="ripple-occurrence" data-occurrence={id} data-role={change} data-tier={CHANGE[change].tier}
          className="flex w-full min-w-0 items-center gap-1.5 px-3 py-1 text-left text-[12px] hover:bg-slate-50" title={`${groupOf(id)} · under B it ${CHANGE[change].label}`} onClick={() => onSelect(id)}>
          <MarkSwatch change={change} size={11} />
          <b className="shrink-0 font-semibold text-slate-800">{occurrence?.surface ?? id}</b>
          <span className="min-w-0 flex-1 truncate text-slate-500">{occurrence && predicate && hit ? <EvidenceText occurrence={occurrence} predicate={predicate} evidence={hit} /> : groupOf(id)}</span>
        </button></li>; })}
      {others.length > 12 && <li className={cx("px-3 py-1", mac.meta)}>+{others.length - 12} more, highlighted on the field</li>}
      </ul>
    </details>}
  </div>;
}
