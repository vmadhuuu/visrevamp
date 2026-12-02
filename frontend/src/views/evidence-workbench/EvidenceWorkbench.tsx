import {
  Fragment,
  useEffect,
  useRef,
  useState,
  type ComponentProps,
  useMemo,
  type ReactNode,
} from "react";
import {
  Plus,
  Bot,
  CircleAlert,
  Sparkles,
  X,
  Check,
  UserRound,
  ArrowRight,
  CircleSlash,
  Eye,
  FileText,
  Globe2,
  Info,
  Layers,
  RotateCcw,
  Scale,
  Search,
  Split,
  Target,
  UsersRound,
  BotMessageSquare,
  CircleDashed,
  CircleX,
  CircleCheck,
  CircleHelp,
  ExternalLink,
  ChevronRight,
  Circle,
  LoaderCircle,
  MessageSquareText,
  RefreshCw,
  Undo2,
} from "lucide-react";
import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { Tooltip } from "@mui/material";
import { useGovernance } from "../../governance/context";
import { ui } from "../../governance/ui";
import {
  cx,
  panelSurface,
  viewCard,
  scrollThin,
} from "../../styles/boundaryUi";
import { ConventionBadge, ConventionCard, Summary, StepTag, WhyNoRepairs } from "../../components/common";
import type {
  Convention,
  SemanticRequirement,
  ConventionDraft,
  Compilation,
  ContextualRun,
  Judgment,
  PlanCase,
  PlanOccurrence,
  Predicate,
  TargetConstraint,
  ValueSource,
  Assessment,
  EligibilityStatus,
  Interpretation,
  InterpretationBody,
  PlanLabel,
  ReferenceDecision,
  RepairPlan,
  OutcomeStatus,
  PlanOutcome,
  AnnotationCase,
  BoundaryCorrection,
  Entity,
  LinkedCellContext,
  RuntimeCandidate,
  RuntimeEntity,
  BoundaryHypothesis,
  EvidenceChallenge,
  EvidenceQuestion,
  LensRelationship,
  LensWorkspace,
  IntentMap,
} from "../../types";
import {
  JUDGMENTS,
  OPERATORS,
  blankConstraint,
  complete,
  compose,
  clean,
  emptyDraft,
  examplesOf,
  fieldOptions,
  fromBody,
  isUnary,
  missing,
  optionOf,
  type Draft,
  type FieldOption,
} from "../../governance/examples";
import {
  describeConstraint,
  describePredicate,
  ELIGIBILITY,
  SEMANTIC_NOTE,
  APPLICABILITY,
  BASIS,
  groundingOf,
  ELIGIBILITY_ORDER,
  EVIDENCE,
  INTERPRETATION_STATE,
  OBLIGATION_ORDER,
  OBLIGATIONS,
  RESOLUTION,
  skeleton,
} from "../../governance/interpretation";
import { contextParts, conditionText, unitOf } from "../../governance/medium";
import { governanceKey } from "../../governance/useReferenceGovernance";
import { referencePlanApi } from "../../services/referencePlanApi";
import {
  labelText,
  describeDecision,
  actionKinds,
  buildDraft,
  emptyForm,
  KIND_CHOICE,
  kindIdOf,
  labelKey,
  labelOptions,
  MISSING,
  NIL_KEY,
  otherSources,
  scopeOf,
  scopeText,
  sourceNames,
  withKind,
  type DecisionForm,
  type GroupScope,
  type KindId,
  type LabelOption,
  type ScopeChoice,
} from "../../governance/decisionForm";
import {
  citable,
  conventionOf,
  conventionShort,
} from "../../governance/convention";
import {
  candidateLabels,
  currentLabel,
  groupingByKey,
  groupOf,
  humansDisagree,
  sourceRoles,
} from "../../governance/model";
import { OUTCOME, OUTCOME_ORDER } from "../../governance/outcomeStatus";
import {
  interpretationTargets,
  type TargetSupport,
} from "../../governance/textModel";
import {
  entityName,
  roleName,
  useSourceNames,
} from "../../governance/vocabulary";
import {
  BASIS as CONDITION_BASIS,
  changeKind,
  conditionPhrase,
  targetLegend,
  type OverlayTarget,
} from "../petal-graph/consequence/consequenceModel";
import { Pips, TargetSwatch } from "../source-context/SourceContextExplorer";
import { api } from "../../services/api";
import {
  type CorrectionSelectionSource,
  candidateKey,
  partitionCandidates,
  type PartitionCandidate,
  useEvidenceQuestions,
  baselineWorkspace,
  withRecordedChecks,
  contextCells,
  headerOf,
} from "./evidenceModel";
import "./evidenceWorkbench.css";

// ── EvidenceWorkbench.tsx ─────────────────────────────────────────────────────────────────────
/**
 * View 3 · Evidence & Decision Workbench: the selected occurrence's candidate entities, the
 * Enquiry Lens evidence comparison, and the Keep / Replace / NIL decision that defines the seed
 * correction. Nothing here authorizes a repair.
 *
 * For a governed region (a bridged planner case) it has two sections:
 * A · Annotation intent (AnnotationIntent): the conventions the reviewer has written or authorized
 *     for the population; recorded text that the planner never reads.
 * B · Repair decision (AuthorityDecisionPanel): entity cards, scope chips, policy controls on demand,
 *     preview and save. A saved decision may cite an authorized convention; only such decisions make
 *     a convention "referenced" (citation, not compiled execution).
 * The legacy entity correction with graph propagation (machine boundary) opens from a link at the
 * bottom and replaces both until the reviewer goes back; the two never write to each other's ledger.
 */
export function EvidenceWorkbench(
  props: ComponentProps<typeof EntityDiagnosisView>,
) {
  const governance = useGovernance();
  // Correcting one mention is the secondary path: opened by the reviewer, by View 4's navigation, or
  // whenever a decision draft exists (never hidden while it is unsaved).
  const [oneOff, setOneOff] = useState(false);
  // A starting sentence for a convention, from a broad one-off decision's "Specify when it applies".
  const [seed, setSeed] = useState<string | null>(null);
  // State B: View 4 handed over a previewed refinement for authorization.
  const refinementReady = Boolean(governance?.refinement?.review);
  useEffect(() => {
    if (refinementReady) setOneOff(false);
  }, [refinementReady, governance?.refinement?.challenge.id]);
  const drafting = Boolean(governance?.draft || governance?.formDirty || governance?.previewing);
  const showOneOff = oneOff || drafting;
  const section = useRef<HTMLElement>(null);
  const request = governance?.focusRequest;
  // An answer chosen in View 4's verification amends the one-off draft: its form must be open to receive it.
  const amend = governance?.amendRequest?.nonce;
  useEffect(() => {
    if (amend) setOneOff(true);
  }, [amend]);
  // A refinement handed over from View 4 also asks for focus; it is reviewed against the convention,
  // so it must not switch View 3 to the one-off form, during or after the review.
  const handingOver = useRef(refinementReady);
  handingOver.current = refinementReady;
  useEffect(() => {
    if (request?.target !== "decision") return;
    if (!handingOver.current) setOneOff(true);
    section.current?.scrollIntoView?.({ block: "nearest" });
    section.current?.focus({ preventScroll: true });
  }, [request]);
  if (!governance)
    return (
      <section data-testid="entity-diagnosis-panel" className={cx(panelSurface, viewCard, "min-h-0")}>
        <EntityDiagnosisView key={props.item?.annotation_id} {...props} />
      </section>
    );
  const segment = (on: boolean) => cx("rounded-[5px] px-2 py-0.5 transition-colors", on ? "bg-white font-semibold text-slate-900 shadow-[0_0_0_1px_#cbd5e1,0_1px_2px_rgba(15,23,42,.08)]" : "text-slate-600 hover:text-slate-900");
  return (
    <section
      ref={section}
      tabIndex={-1}
      data-testid="entity-diagnosis-panel"
      data-mode="decision"
      data-state={refinementReady ? "review" : showOneOff ? "one-off" : "intent"}
      data-focus-request={request?.target === "decision" ? request.nonce : undefined}
      className={cx(panelSurface, viewCard, "grid min-h-0 grid-cols-[minmax(0,1fr)] grid-rows-[auto_minmax(0,1fr)]")}
    >
      <header className={ui.viewHeader}>
        <h2 className={ui.viewTitle}>
          <span className={ui.viewNumber}>3</span>{refinementReady ? "Review refinement" : "Intent"}
        </h2>
        {!refinementReady && (
          <div role="tablist" aria-label="What to define" className="inline-flex rounded-md bg-white/70 p-0.5 text-[11.5px]">
            <button type="button" role="tab" aria-selected={!showOneOff} data-testid="intent-choice-convention" title="A convention for every mention like this one"
              className={segment(!showOneOff)} onClick={() => setOneOff(false)}>Convention</button>
            <button type="button" role="tab" aria-selected={showOneOff} data-testid="intent-choice-one-mention" title="A one-off correction of the selected mention"
              className={segment(showOneOff)} onClick={() => setOneOff(true)}>One mention</button>
          </div>
        )}
      </header>
      <div className={cx("min-h-0 overflow-auto px-4 pb-4 pt-3", scrollThin)}>
        {refinementReady && <RefinementReview />}
        {/* Kept mounted (hidden) during a review, so unsaved text in the composer is preserved. */}
        <div hidden={refinementReady}>
          {!showOneOff && <AnnotationIntent key={seed ?? ""} seed={seed} />}
          <section data-testid="repair-decision" data-open={showOneOff} aria-labelledby="repair-decision-title">
            <h3 id="repair-decision-title" className="sr-only">Correct one mention</h3>
            {showOneOff && <AuthorityDecisionPanel onSpecifyConvention={(statement) => { setSeed(statement); setOneOff(false); }} />}
          </section>
        </div>
      </div>
    </section>
  );
}

// ── AnnotationIntent.tsx ──────────────────────────────────────────────────────────────────────
const field =
  "w-full rounded-md border border-slate-300 bg-white px-2 py-1 text-[13px] font-normal placeholder:text-slate-400 focus:border-[#176ca6] focus:outline-none";
const quiet =
  "inline-flex items-center px-0.5 text-[12px] text-[#155d8d] hover:underline disabled:text-slate-300 disabled:no-underline";

type Text = Required<Omit<ConventionDraft, "actor">>;
const BLANK: Text = {
  statement: "",
  applies_when: "",
  granularity: "",
  authority: "",
  exceptions: "",
};
const PROMPTS: Array<[keyof Text, string, string]> = [
  [
    "applies_when",
    "Applies when",
    "The contexts it covers, e.g. articles about college football",
  ],
  [
    "granularity",
    "Granularity",
    "The intended interpretation, e.g. the person, not the team or the family",
  ],
  [
    "authority",
    "Authority",
    "Who or what authorizes it, e.g. guideline §3, project lead, the source text",
  ],
  ["exceptions", "Exceptions", "Where it does not hold, e.g. quoted nicknames"],
];

/** Writing or editing a convention's text. Saving records a draft; it never previews, plans or decides. */
function ConventionEditor({
  initial,
  onCancel,
}: {
  initial?: Convention;
  onCancel: () => void;
}) {
  const governance = useGovernance()!;
  const [text, setText] = useState<Text>(
    initial
      ? {
          statement: initial.statement,
          applies_when: initial.applies_when,
          granularity: initial.granularity,
          authority: initial.authority,
          exceptions: initial.exceptions,
        }
      : BLANK,
  );
  const write = governance.conventionWrite;
  const save = () => {
    const draft = {
      ...text,
      statement: text.statement.trim(),
      actor: "reviewer",
    };
    write.mutate(
      initial
        ? { kind: "revise", convention: initial, draft }
        : { kind: "create", draft },
      { onSuccess: onCancel },
    );
  };
  return (
    <form
      data-testid="convention-editor"
      className="grid gap-1.5 rounded-lg border border-[#d9e5ef] bg-white px-2.5 py-2"
      onSubmit={(event) => {
        event.preventDefault();
        if (text.statement.trim()) save();
      }}
    >
      <label className="grid gap-0.5">
        <span className={ui.label}>Convention</span>
        <textarea
          aria-label="Convention statement"
          rows={2}
          required
          value={text.statement}
          className={cx(field, "resize-y")}
          onChange={(event) =>
            setText({ ...text, statement: event.target.value })
          }
          placeholder="How should this text be annotated? e.g. In sports coverage, “Saban” refers to the coach the article names"
        />
      </label>
      <div className="grid grid-cols-[auto_minmax(0,1fr)] items-center gap-x-2 gap-y-1">
        {PROMPTS.map(([key, label, placeholder]) => (
          <label key={key} className="contents">
            <span className="text-[12px] text-slate-600">{label}</span>
            <input
              aria-label={label}
              className={field}
              value={text[key]}
              placeholder={placeholder}
              onChange={(event) =>
                setText({ ...text, [key]: event.target.value })
              }
            />
          </label>
        ))}
      </div>
      <p className={cx("m-0", ui.meta)}>
        {initial?.status === "authorized"
          ? "Edited text is saved as a new draft and must be authorized again. "
          : "Saved as a draft. "}
        Recorded text only: nothing reads, checks or applies it.
      </p>
      <div className="flex items-center justify-end gap-2">
        <button type="button" className={quiet} onClick={onCancel}>
          Cancel
        </button>
        <button
          type="submit"
          data-testid="save-convention"
          disabled={!text.statement.trim() || write.isPending}
          className={cx(
            "rounded-md bg-[#1f5fb0] px-3 py-1 text-[12.5px] font-semibold text-white hover:bg-[#184f94] disabled:cursor-not-allowed disabled:bg-slate-200 disabled:text-slate-500",
            ui.focus,
          )}
        >
          {initial ? "Save edit as draft" : "Save as draft"}
        </button>
      </div>
    </form>
  );
}

/**
 * View 3, section A · Annotation intent. By default a concise composer (ExampleBuilder): one sentence
 * of intent, optional example chips, "Interpret with AI" (the convention compiler) or hand-written
 * details, a readable WHEN / THEN / EXCEPT summary, preview, and an explicit authorization. Below it,
 * the population's conventions: each a versioned record (draft, authorized, retracted; undo) whose
 * interpretation is approved and compiled on its own card. The five-field text editor remains as
 * "Full text editor". Nothing here applies a repair, and nothing is approved without the reviewer.
 */
export function AnnotationIntent({ seed = null }: { seed?: string | null } = {}) {
  const governance = useGovernance();
  const [editing, setEditing] = useState<Convention | "new" | null>(null);
  // A new convention is being composed although one is already adopted (or one was started from a one-off decision).
  const [composing, setComposing] = useState(Boolean(seed));
  // The convention just authorized from the composer: its reading is the next step.
  const [taught, setTaught] = useState<string | null>(null);
  if (!governance) return null;
  const { conventions, conventionWrite: write } = governance;
  const live = conventions.filter((item) => item.status !== "retracted");
  const retracted = conventions.filter((item) => item.status === "retracted");
  const authorized = live.filter((item) => item.status === "authorized");
  // The adopted convention: the most recently authorized one. Others stay one click away.
  const current = authorized[authorized.length - 1] ?? null;
  const drafts = live.filter((item) => item.status === "draft");
  const others = authorized.filter((item) => item !== current);
  const actions = (convention: Convention) => (
    <>
      {convention.status === "draft" && (
        <button type="button" data-testid={`authorize-${convention.id}`} className={cx(quiet, "font-semibold")} disabled={write.isPending}
          title="Record that this exact text is authorized. It still executes only through an approved reading or saved decisions."
          onClick={() => write.mutate({ kind: "authorize", convention })}>Authorize</button>
      )}
      {convention.status !== "retracted" && <button type="button" className={quiet} onClick={() => setEditing(convention)}>Edit</button>}
      <button type="button" aria-label={`Undo last change to ${convention.id}`} className={quiet} disabled={convention.version < 2 || write.isPending}
        onClick={() => write.mutate({ kind: "undo", convention })}>Undo</button>
      {convention.status !== "retracted" && (
        <button type="button" aria-label={`Retract ${convention.id}`} className={quiet} disabled={write.isPending}
          onClick={() => write.mutate({ kind: "retract", convention })}>Retract</button>
      )}
    </>
  );
  const card = (convention: Convention) => editing !== "new" && editing?.id === convention.id
    ? <ConventionEditor key={convention.id} initial={convention} onCancel={() => setEditing(null)} />
    : <div key={convention.id}>
      <ConventionCard convention={convention} actions={actions(convention)}
        footer={convention.implemented_by.length > 0 && <span>cited by {convention.implemented_by.join(", ")}</span>} />
      {convention.status === "authorized" && <div className="ml-[22px] mt-1.5"><InterpretationPanel convention={convention} /></div>}
    </div>;
  const showCurrent = current && !composing && editing === null;
  return (
    <section data-testid="annotation-intent" aria-labelledby="annotation-intent-title" className="grid gap-3">
      <div>
        <h3 id="annotation-intent-title" className="m-0 text-[15px] font-semibold tracking-[-0.01em] text-slate-900">
          {showCurrent ? "Your convention" : "How should these mentions be annotated?"}
        </h3>
        {!showCurrent && <p data-testid={live.length === 0 ? "no-convention" : undefined} className="m-0 mt-0.5 text-[12.5px] leading-snug text-slate-500">
          Say it in one sentence. You check the reading before anything is proposed.
        </p>}
      </div>
      {taught && showCurrent && current?.id === taught && !governance.compiled && (
        <p data-testid="taught-convention" data-convention={taught} role="status" className="m-0 -mb-1 text-[12px] text-[#0f6b5f]">
          <b>Next:</b> approve its reading below if it matches your intent.
        </p>
      )}
      {showCurrent && <ActiveConvention convention={current} actions={actions(current)} />}
      {!showCurrent && editing === null && governance.caseData && <ExampleBuilder seed={seed} onAuthorized={(convention) => { setComposing(false); setTaught(convention.id); }} />}
      {editing !== null && editing !== "new" && editing.id === current?.id && <ConventionEditor key={editing.id} initial={editing} onCancel={() => setEditing(null)} />}
      {editing === "new" && <ConventionEditor onCancel={() => setEditing(null)} />}
      {drafts.length > 0 && <div className="grid grid-cols-[minmax(0,1fr)] gap-1.5">{drafts.map(card)}</div>}
      <div data-testid="intent-more" className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-slate-100 pt-2 text-[12px]">
        {current && editing === null && <button type="button" data-testid="new-convention" className={quiet} onClick={() => setComposing(!composing)}>
          {composing ? "Back to your convention" : "Write a new convention"}</button>}
        {editing === null && !showCurrent && <button type="button" data-testid="write-convention" className={quiet}
          title="Write all five fields of a convention's text yourself; authorize it, then give it a reading" onClick={() => setEditing("new")}>Full text editor</button>}
        {others.length > 0 && <details className="group basis-full">
          <Summary className="!py-0.5 text-[12px]">Other authorized conventions <span className="font-normal text-slate-500">{others.length}</span></Summary>
          <div className="grid grid-cols-[minmax(0,1fr)] gap-1.5">{others.map(card)}</div>
        </details>}
        {retracted.length > 0 && <details className="group basis-full">
          <Summary className="!py-0.5 text-[12px]">Retracted <span className="font-normal text-slate-500">{retracted.length}</span></Summary>
          <div className="grid grid-cols-[minmax(0,1fr)] gap-1.5">{retracted.map(card)}</div>
        </details>}
      </div>
    </section>
  );
}

/** The adopted convention: its words, its reading and where that reading stands. Lifecycle detail is one click away. */
function ActiveConvention({ convention, actions }: { convention: Convention; actions: ReactNode }) {
  return (
    <article data-testid={`convention-${convention.id}`} data-state={convention.state} className="grid gap-2.5 rounded-xl border border-slate-200 bg-white px-3 py-3 shadow-[0_1px_2px_rgba(15,23,42,.04)]">
      <p data-testid="convention-statement" className="m-0 text-[13.5px] leading-snug text-slate-900">“{convention.statement}”</p>
      <InterpretationPanel convention={convention} footer={<div className="flex flex-wrap items-center gap-2 border-t border-slate-100 pt-1.5 text-[11.5px] text-slate-400">
        <ConventionBadge convention={convention} />
        <span>text v{convention.version}{convention.authority ? ` · ${convention.authority}` : ""}</span>
        {convention.implemented_by.length > 0 && <span data-testid="convention-cited-by">cited by {convention.implemented_by.join(", ")}</span>}
        <span className="ml-auto flex items-center gap-2">{actions}</span>
      </div>} />
    </article>
  );
}

/** What each requirement kind does to a mention, as the reading shows it (decision 317). */
const REQUIREMENT_GROUPS: Array<{ label: string; kinds: SemanticRequirement["kind"][]; hint: string; warn?: boolean }> = [
  { label: "Only if", kinds: ["applicability", "target"], hint: "Each mention is read in its own context against these (model-supported, never verified)" },
  { label: "Not for", kinds: ["exclusion"], hint: "Mentions like these are outside the rule: it proposes no change for them" },
  { label: "Holds back", kinds: ["abstention"], hint: "When this holds, the rule proposes nothing and says why" },
  { label: "Removes links", kinds: ["unlink"], hint: "Mentions like these would be set to no link once the reading is approved (decision 306)", warn: true },
];

/** A reading in words: WHEN / THEN / EXCEPT. `added` marks what a refinement adds. By default it is plain
 * (what the rule does); `full` adds whether each part quotes the convention, the Wikidata checks, the abstain
 * condition and every assumption — shown under Details. */
export function Reading({ body, interpretation, added, testId = "reading", full = false, intentShown = false }: {
  body: InterpretationBody; interpretation?: Interpretation; added?: { exceptions: Set<string>; restrictions: Set<number> }; testId?: string; full?: boolean;
  /** The intent summary is shown beside this reading: its requirements are not repeated here. */
  intentShown?: boolean;
}) {
  const governance = useGovernance();
  const surface = (id: string) => governance?.caseData?.occurrences.find((o) => o.id === id)?.surface ?? id;
  const mark = (on: boolean | undefined) => on ? "rounded bg-emerald-50 px-1 font-medium text-emerald-900 ring-1 ring-emerald-200" : "";
  const exceptions = body.exceptions ?? [];
  // Each requirement in words; null when the intent summary beside the reading already says it (decision 304).
  const requirement = (r: SemanticRequirement, i: number) => {
    const usage = (r.origin ?? "").startsWith("intent:") && r.origin !== "intent:principle";
    if ((usage && !full) || (intentShown && (r.origin ?? "").startsWith("intent:"))) return null;
    const text = r.origin === "intent:principle" && !full
      ? `${r.text.replace(/^The reviewer's intent: /, "")} (${body.semantic_requirements!.filter((q) => (q.origin ?? "").startsWith("intent:") && q.origin !== "intent:principle").length} usage rules)`
      : r.text;
    return <span key={i} data-testid={r.origin === "intent:principle" ? "reading-intent" : undefined} className="block">{text}{full && <span className="text-slate-400"> · {r.kind.replace("_", " ")}</span>}{full && interpretation && <Clause interpretation={interpretation} element={`semantic_requirements[${i}]`} />}</span>;
  };
  // The requirements grouped by what they do to a mention, in plain words (decision 317). An unlink rule is called
  // out: once the reading is approved it carries the reviewer's authority, the only basis for removing a link (decision 306).
  const groups = REQUIREMENT_GROUPS.map((group) => ({ ...group, items: (body.semantic_requirements ?? []).map((r, i) => group.kinds.includes(r.kind) ? requirement(r, i) : null).filter(Boolean) }))
    .filter((group) => group.items.length > 0);
  return (
    <dl data-testid={testId} className="m-0 grid grid-cols-[5.4rem_minmax(0,1fr)] gap-x-2 gap-y-1 text-[12.5px] leading-snug">
      <dt className="font-semibold text-slate-500">Applies to</dt>
      <dd className="m-0 text-slate-800">{body.applies_when.length ? body.applies_when.map((p, i) => <span key={i} className="block">{describePredicate(p)}{full && interpretation && <Clause interpretation={interpretation} element={`applies_when[${i}]`} />}</span>) : <i className="text-slate-500">every mention</i>}</dd>
      <dt className="font-semibold text-slate-500">Links to</dt>
      <dd className="m-0 text-slate-800">
        {body.target.entity
          ? <span data-testid="reading-named-entity" className="block">
            <b className="font-semibold text-slate-900">{body.target.entity.label}</b>{" "}
            <a href={`https://www.wikidata.org/wiki/${body.target.entity.id}`} target="_blank" rel="noreferrer" className="text-[11.5px] text-[#155d8d] hover:underline" title={body.target.description}>({body.target.entity.id})</a>
            <span className="block text-[11.5px] text-slate-500">the same entity for every mention it applies to</span></span>
          : body.target.contextual
            ? <span data-testid="reading-contextual-target" className="block" title={body.target.description}>
              <b className="font-semibold text-[#8a4b0a]">Decided mention by mention</b>
              <span className="block text-[11.5px] text-slate-500">no single entity: each mention may get a different link, or stay unlinked</span></span>
            : body.target.description || <i className="text-[#8a4b0a]">no target yet</i>}
        {full && body.target.description && (body.target.entity || body.target.contextual) && <span className="block text-[11.5px] text-slate-500">AI's note: {body.target.description}</span>}
        {full && interpretation && <Clause interpretation={interpretation} element="target" />}
        {full && (body.target.instance_of.length > 0 || body.target.constraints.length > 0) && <details className="group text-[11.5px] text-slate-500">
          <summary className="cursor-pointer list-none hover:text-slate-700 [&::-webkit-details-marker]:hidden">How the target is checked in Wikidata ›</summary>
          {body.target.instance_of.length > 0 && <span className="block">a {body.target.instance_of.map((t) => `${t.label} (${t.id})`).join(" or ")}</span>}
          {body.target.constraints.map((c, i) => <span key={i} className="block">{describeConstraint(c)}{full && interpretation && <Clause interpretation={interpretation} element={`target.constraints[${i}]`} />}</span>)}
        </details>}</dd>
      {groups.map((group) => <Fragment key={group.label}>
        <dt className={cx("font-semibold", group.warn ? "text-[#b42318]" : "text-slate-500")}>{group.label}</dt>
        <dd data-testid="reading-requirements" data-kind={group.kinds.join(" ")} title={group.hint}
          className={cx("m-0 grid gap-0.5 text-slate-800", group.warn && "rounded-md bg-[#fef3f2] px-1.5 py-1 ring-1 ring-[#fecdca]")}>
          {group.items}
          {group.warn && <span className="block text-[11.5px] text-[#b42318]">If you approve this reading, matching mentions can have their current link removed. Edit it out if you meant only “not covered”.</span>}
        </dd>
      </Fragment>)}
      {(body.outside_scope.length > 0 || exceptions.length > 0) && <>
        <dt className="font-semibold text-slate-500">Except</dt>
        <dd className="m-0 grid gap-0.5 text-slate-800">
          {body.outside_scope.map((p, i) => <span key={i} data-testid={added?.restrictions.has(i) ? "reading-added" : undefined} className={cx("justify-self-start", mark(added?.restrictions.has(i)))}>
            {added?.restrictions.has(i) && "+ "}when {describePredicate(p)}{full && interpretation && <Clause interpretation={interpretation} element={`outside_scope[${i}]`} />}</span>)}
          {exceptions.map((e, i) => <span key={e.occurrence_id} data-testid={added?.exceptions.has(e.occurrence_id) ? "reading-added" : undefined} className={cx("justify-self-start", mark(added?.exceptions.has(e.occurrence_id)))}
            title={e.reason}>{added?.exceptions.has(e.occurrence_id) && "+ "}“{surface(e.occurrence_id)}”{full && <span className="ml-1 font-mono text-[11px] text-slate-400">{e.occurrence_id}</span>}
            {full && interpretation && <Clause interpretation={interpretation} element={`exceptions[${i}]`} />}</span>)}
        </dd>
      </>}
      {full && body.abstain_when && <><dt className="font-semibold text-slate-500">Abstain</dt><dd className="m-0 text-slate-700">{body.abstain_when}</dd></>}
      {full && body.assumptions.map((a, i) => <dd key={i} className="col-span-2 m-0 text-[11.5px] text-[#8a4b0a]">Assumption (not in your text): {a.text}{interpretation && <Clause interpretation={interpretation} element={`assumptions[${i}]`} />}</dd>)}
      {!full && body.assumptions.length > 0 && <dd data-testid="reading-assumption-note" className="col-span-2 m-0 text-[11.5px] text-[#8a4b0a]">
        It assumes {body.assumptions.length === 1 ? "one thing" : `${body.assumptions.length} things`} your text does not say (see Details).</dd>}
    </dl>
  );
}

// ── ExampleBuilder.tsx ────────────────────────────────────────────────────────────────────────
const fieldExampleBuilder =
  "rounded-md border border-slate-300 bg-white px-1.5 py-0.5 text-[12.5px] focus:border-[#176ca6] focus:outline-none";
const quietExampleBuilder =
  "inline-flex items-center px-0.5 text-[12px] text-[#155d8d] hover:underline disabled:text-slate-300 disabled:no-underline";
const primary = cx(
  "rounded-md bg-[#1f5fb0] px-2.5 py-1 text-[12px] font-semibold text-white hover:bg-[#184f94] disabled:cursor-not-allowed disabled:bg-slate-200 disabled:text-slate-500",
  ui.focus,
);
const PAGE = 30;
const ORIGIN = "View 3 list";

type Mark = { judgment: Judgment; origin: string };
type Filter = "all" | "checked" | "marked" | "unmarked" | "in_scope";

/** One occurrence as the reviewer judges it: the mention in its passage, or the cell in its row. */
function OccurrenceContext({ occurrence }: { occurrence: PlanOccurrence }) {
  const cell = occurrence.cell;
  if (cell) {
    const row = cell.rows[cell.target_row_offset] ?? [];
    const header =
      cell.headers[cell.column_index] || `column ${cell.column_index}`;
    const neighbours = cell.headers
      .map((h, i) => ({ h, v: row[i] ?? "", i }))
      .filter((item) => item.i !== cell.column_index && item.v.trim())
      .slice(0, 5);
    return (
      <span className="grid min-w-0 gap-0.5">
        <span className="min-w-0 break-words">
          <span className="text-slate-500">{header}:</span>{" "}
          <mark className="rounded bg-[#fff2c6] px-0.5 font-semibold text-slate-900">
            {occurrence.surface}
          </mark>
        </span>
        <span
          className="min-w-0 truncate text-[11.5px] text-slate-500"
          title={neighbours
            .map((n) => `${n.h || "column " + n.i}: ${n.v}`)
            .join(" · ")}
        >
          {neighbours
            .map((n) => `${n.h || "column " + n.i}: ${n.v}`)
            .join(" · ")}
        </span>
        <span className="text-[11px] text-slate-400">
          table {cell.table_id.slice(0, 8)} · row {cell.row_index}
          {occurrence.features.table_source
            ? ` · ${occurrence.features.table_source} table`
            : ""}
        </span>
      </span>
    );
  }
  const parts = contextParts(occurrence);
  return (
    <span className="grid min-w-0 gap-0.5">
      <span className="min-w-0 break-words leading-snug">
        …{parts.before.slice(-90)}{" "}
        <mark className="rounded bg-[#fff2c6] px-0.5 font-semibold text-slate-900">
          {occurrence.surface}
        </mark>{" "}
        {parts.after.slice(0, 90)}…
      </span>
      <span
        className="truncate text-[11px] text-slate-400"
        title={occurrence.document_title}
      >
        {occurrence.document_title || occurrence.document_id}
      </span>
    </span>
  );
}

function JudgmentButtons({
  mark,
  onMark,
}: {
  mark: Mark | undefined;
  onMark: (judgment: Judgment | null) => void;
}) {
  return (
    <span
      role="group"
      aria-label="Judgment"
      className="flex shrink-0 flex-col gap-0.5"
    >
      {(Object.keys(JUDGMENTS) as Judgment[]).map((judgment) => (
        <button
          key={judgment}
          type="button"
          data-testid={`judge-${judgment}`}
          aria-pressed={mark?.judgment === judgment}
          onClick={() => onMark(mark?.judgment === judgment ? null : judgment)}
          className={cx(
            "rounded border px-1.5 text-[11px] font-semibold leading-[18px]",
            ui.focus,
            mark?.judgment === judgment
              ? JUDGMENTS[judgment].tone
              : "border-slate-200 bg-white text-slate-500 hover:border-slate-400",
          )}
        >
          {JUDGMENTS[judgment].label}
        </button>
      ))}
    </span>
  );
}

/** The distinct values a field takes in the case (for "pick a value"), most frequent first. */
function valuesOf(
  caseData: PlanCase,
  option: FieldOption | undefined,
  ids?: Set<string>,
) {
  if (!option) return [];
  const counts = new Map<string, number>();
  for (const o of caseData.occurrences) {
    if (ids && !ids.has(o.id)) continue;
    const cell = o.cell;
    let value: string | undefined;
    if (option.field === "surface") value = o.surface;
    else if (option.field === "feature") value = o.features[option.key ?? ""];
    else if (option.field === "document_title") value = o.document_title;
    else if (option.field === "row" && cell)
      value = (cell.rows[cell.target_row_offset] ?? [])[
        cell.headers.findIndex(
          (h) =>
            h.trim().toLowerCase() === (option.key ?? "").trim().toLowerCase(),
        )
      ];
    if (value && value.trim() && value.length <= 120)
      counts.set(value.trim(), (counts.get(value.trim()) ?? 0) + 1);
  }
  return [...counts]
    .sort((a, b) => b[1] - a[1])
    .slice(0, 40)
    .map(([value, n]) => ({ value, n }));
}

/** One WHEN / EXCEPT condition: a field, a declarative operator and its values. No JSON, no patterns. */
function ConditionRow({
  predicate,
  options,
  caseData,
  report,
  testId,
  onChange,
  onRemove,
}: {
  predicate: Predicate;
  options: FieldOption[];
  caseData: PlanCase;
  testId: string;
  report: { matches: number; keeps: string; unreadable: number } | null;
  onChange: (predicate: Predicate) => void;
  onRemove: () => void;
}) {
  const option = options.find((o) => o.value === optionOf(predicate));
  const picks = valuesOf(caseData, option).filter(
    (item) =>
      !predicate.values
        .map((v) => v.trim().toLowerCase())
        .includes(item.value.toLowerCase()),
  );
  return (
    <li
      data-testid={testId}
      data-complete={complete(predicate)}
      className="grid gap-0.5 rounded-md border border-slate-200 bg-white px-1.5 py-1"
    >
      <span className="flex flex-wrap items-center gap-1">
        <select
          aria-label="Field"
          className={fieldExampleBuilder}
          value={optionOf(predicate)}
          onChange={(event) => {
            const next = options.find((o) => o.value === event.target.value)!;
            onChange({
              ...predicate,
              field: next.field,
              key: next.key,
              values: [],
            });
          }}
        >
          {options.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
        <select
          aria-label="Operator"
          className={fieldExampleBuilder}
          value={predicate.op}
          onChange={(event) => {
            const op = event.target.value as Predicate["op"];
            onChange({
              ...predicate,
              op,
              values: isUnary(op) ? [] : predicate.values,
            });
          }}
        >
          {OPERATORS.map((o) => (
            <option key={o.op} value={o.op}>
              {o.label}
            </option>
          ))}
        </select>
        <button
          type="button"
          aria-label="Remove condition"
          className="ml-auto text-slate-400 hover:text-[#b42318]"
          onClick={onRemove}
        >
          <X size={13} aria-hidden="true" />
        </button>
      </span>
      {!isUnary(predicate.op) && (
        <span className="flex flex-wrap items-center gap-1">
          <input
            aria-label="Values"
            className={cx(fieldExampleBuilder, "min-w-0 flex-1")}
            placeholder="values, separated by ;"
            value={predicate.values.join(";")}
            onChange={(event) =>
              onChange({
                ...predicate,
                values:
                  event.target.value === ""
                    ? []
                    : event.target.value.split(";"),
              })
            }
          />
          {picks.length > 0 && (
            <select
              aria-label="Add a value"
              className={cx(fieldExampleBuilder, "max-w-[9rem]")}
              value=""
              onChange={(event) =>
                event.target.value &&
                onChange({
                  ...predicate,
                  values: [
                    ...predicate.values.filter((v) => v.trim()),
                    event.target.value,
                  ],
                })
              }
            >
              <option value="">+ value…</option>
              {picks.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.value} ({item.n})
                </option>
              ))}
            </select>
          )}
        </span>
      )}
      <span
        data-testid="condition-scope"
        className="text-[11px] text-slate-500"
      >
        {report ? (
          <>
            matches{" "}
            <b className="tabular-nums text-slate-700">{report.matches}</b> of{" "}
            {caseData.occurrences.length}
            {report.unreadable ? ` · ${report.unreadable} cannot be read` : ""}
            {report.keeps ? ` · ${report.keeps}` : ""}
          </>
        ) : complete(predicate) ? (
          "…"
        ) : (
          "incomplete: give it a value"
        )}
      </span>
    </li>
  );
}

type SourceKind =
  | "surface_text"
  | "field_text"
  | "field_map"
  | "field_year"
  | "literal"
  | "current";
const SOURCE_KINDS: Array<[SourceKind, string]> = [
  ["surface_text", "the occurrence's own text (a name)"],
  ["field_map", "a field, mapped to entities"],
  ["field_text", "a field's text"],
  ["field_year", "a year in a field"],
  ["literal", "a fixed entity"],
  ["current", "the current link"],
];
const kindOf = (c: TargetConstraint): SourceKind =>
  c.value.source === "literal"
    ? "literal"
    : c.value.source === "current"
      ? "current"
      : c.value.parse === "year"
        ? "field_year"
        : c.value.parse === "text"
          ? c.value.field === "surface"
            ? "surface_text"
            : "field_text"
          : "field_map";

function withKindExampleBuilder(
  c: TargetConstraint,
  kind: SourceKind,
  fallback: FieldOption,
): TargetConstraint {
  const keep =
    c.value.source === "field" && c.value.field !== "surface"
      ? { field: c.value.field, key: c.value.key ?? null }
      : { field: fallback.field, key: fallback.key };
  const value: Record<SourceKind, [ValueSource, TargetConstraint["compare"]]> =
    {
      surface_text: [
        {
          source: "field",
          field: "surface",
          key: null,
          parse: "text",
          map: [],
        },
        "text",
      ],
      field_text: [
        { source: "field", ...keep, parse: "text", map: [] },
        "text",
      ],
      field_map: [
        { source: "field", ...keep, parse: "entity", map: c.value.map },
        "entity",
      ],
      field_year: [
        { source: "field", ...keep, parse: "year", map: [] },
        "year",
      ],
      literal: [
        {
          source: "literal",
          entity: c.value.entity ?? { id: "", label: "" },
          parse: "entity",
          map: [],
        },
        "entity",
      ],
      current: [{ source: "current", parse: "entity", map: [] }, "entity"],
    };
  return { ...c, value: value[kind][0], compare: value[kind][1] };
}

/** One THEN constraint: Wikidata properties whose value comes from the occurrence or a stated entity. */
function ConstraintRow({
  constraint,
  options,
  caseData,
  inScope,
  index,
  onChange,
  onRemove,
}: {
  constraint: TargetConstraint;
  options: FieldOption[];
  caseData: PlanCase;
  inScope: Set<string> | undefined;
  index: number;
  onChange: (constraint: TargetConstraint) => void;
  onRemove: () => void;
}) {
  const kind = kindOf(constraint);
  const fieldChoices = options.filter(
    (o) => o.field !== "surface" && o.field !== "context",
  );
  const option = options.find(
    (o) =>
      o.value ===
      optionOf({
        field: constraint.value.field ?? "surface",
        key: constraint.value.key,
      }),
  );
  const entity = (id: string, label: string) => ({ id: id.trim(), label });
  return (
    <li
      data-testid={`then-constraint-${index}`}
      className="grid gap-1 rounded-md border border-slate-200 bg-white px-1.5 py-1"
    >
      <span className="flex flex-wrap items-center gap-1 text-[12px]">
        <span className="text-slate-500">its</span>
        <input
          aria-label="Wikidata properties"
          className={cx(fieldExampleBuilder, "w-[7.5rem] font-mono")}
          placeholder="P225, P1448"
          value={constraint.properties.join(", ")}
          onChange={(event) =>
            onChange({
              ...constraint,
              properties: event.target.value
                .split(",")
                .map((p) => p.trim().toUpperCase()),
            })
          }
        />
        <span className="text-slate-500">
          {constraint.compare === "year" ? "falls in" : "equals"}
        </span>
        <select
          aria-label="Value from"
          className={cx(fieldExampleBuilder, "min-w-0 max-w-full")}
          value={kind}
          onChange={(event) =>
            onChange(
              withKindExampleBuilder(
                constraint,
                event.target.value as SourceKind,
                fieldChoices[0] ?? options[0],
              ),
            )
          }
        >
          {SOURCE_KINDS.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        <button
          type="button"
          aria-label="Remove constraint"
          className="ml-auto text-slate-400 hover:text-[#b42318]"
          onClick={onRemove}
        >
          <X size={13} aria-hidden="true" />
        </button>
      </span>
      {(kind === "field_text" ||
        kind === "field_map" ||
        kind === "field_year") && (
        <select
          aria-label="Value field"
          className={fieldExampleBuilder}
          value={optionOf({
            field: constraint.value.field ?? "surface",
            key: constraint.value.key,
          })}
          onChange={(event) => {
            const next = options.find((o) => o.value === event.target.value)!;
            onChange({
              ...constraint,
              value: {
                ...constraint.value,
                field: next.field,
                key: next.key,
                map: [],
              },
            });
          }}
        >
          {fieldChoices.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
      )}
      {kind === "literal" && (
        <span className="flex gap-1">
          <input
            aria-label="Entity id"
            className={cx(fieldExampleBuilder, "w-[6.5rem] font-mono")}
            placeholder="Q5"
            value={constraint.value.entity?.id ?? ""}
            onChange={(event) =>
              onChange({
                ...constraint,
                value: {
                  ...constraint.value,
                  entity: entity(
                    event.target.value,
                    constraint.value.entity?.label ?? "",
                  ),
                },
              })
            }
          />
          <input
            aria-label="Entity label"
            className={cx(fieldExampleBuilder, "min-w-0 flex-1")}
            placeholder="its Wikidata label"
            value={constraint.value.entity?.label ?? ""}
            onChange={(event) =>
              onChange({
                ...constraint,
                value: {
                  ...constraint.value,
                  entity: entity(
                    constraint.value.entity?.id ?? "",
                    event.target.value,
                  ),
                },
              })
            }
          />
        </span>
      )}
      {kind === "field_map" && (
        <div className="grid gap-0.5">
          {constraint.value.map.map((entry, i) => (
            <span
              key={i}
              data-testid="map-row"
              className="flex items-center gap-1"
            >
              <input
                aria-label="When the field is"
                className={cx(fieldExampleBuilder, "w-[6.5rem]")}
                value={entry.when}
                onChange={(event) =>
                  onChange({
                    ...constraint,
                    value: {
                      ...constraint.value,
                      map: constraint.value.map.map((m, j) =>
                        j === i ? { ...m, when: event.target.value } : m,
                      ),
                    },
                  })
                }
              />
              <span className="text-slate-400">→</span>
              <input
                aria-label="Mapped entity id"
                className={cx(fieldExampleBuilder, "w-[6.5rem] font-mono")}
                placeholder="Q…"
                value={entry.entity.id}
                onChange={(event) =>
                  onChange({
                    ...constraint,
                    value: {
                      ...constraint.value,
                      map: constraint.value.map.map((m, j) =>
                        j === i
                          ? {
                              ...m,
                              entity: entity(
                                event.target.value,
                                m.entity.label,
                              ),
                            }
                          : m,
                      ),
                    },
                  })
                }
              />
              <input
                aria-label="Mapped entity label"
                className={cx(fieldExampleBuilder, "min-w-0 flex-1")}
                placeholder="label"
                value={entry.entity.label}
                onChange={(event) =>
                  onChange({
                    ...constraint,
                    value: {
                      ...constraint.value,
                      map: constraint.value.map.map((m, j) =>
                        j === i
                          ? {
                              ...m,
                              entity: entity(m.entity.id, event.target.value),
                            }
                          : m,
                      ),
                    },
                  })
                }
              />
              <button
                type="button"
                aria-label="Remove mapping"
                className="text-slate-400 hover:text-[#b42318]"
                onClick={() =>
                  onChange({
                    ...constraint,
                    value: {
                      ...constraint.value,
                      map: constraint.value.map.filter((_, j) => j !== i),
                    },
                  })
                }
              >
                <X size={12} aria-hidden="true" />
              </button>
            </span>
          ))}
          <button
            type="button"
            data-testid="fill-map"
            className={cx(quietExampleBuilder, "justify-self-start")}
            title="One row per value this field takes in the current scope; give each its Wikidata entity"
            onClick={() => {
              const have = new Set(
                constraint.value.map.map((m) => m.when.trim().toLowerCase()),
              );
              const rows = valuesOf(caseData, option, inScope)
                .filter((v) => !have.has(v.value.toLowerCase()))
                .map((v) => ({ when: v.value, entity: { id: "", label: "" } }));
              onChange({
                ...constraint,
                value: {
                  ...constraint.value,
                  map: [...constraint.value.map, ...rows],
                },
              });
            }}
          >
            + a row per value in scope
          </button>
        </div>
      )}
    </li>
  );
}

/** A draft preview's summary: what it would propose, and how the marked examples fare. */
function ExampleBuilderPreviewSummary({ preview, current, caseData, onSelect }: { preview: Compilation; current: boolean; caseData: PlanCase; onSelect: (id: string) => void }) {
  const s = preview.summary;
  const count = (status: keyof typeof ELIGIBILITY) => s.eligibility[status] ?? 0;
  const disagreeing = (preview.examples ?? []).filter((e) => e.agreement === "disagrees");
  const surface = (id: string) => caseData.occurrences.find((o) => o.id === id)?.surface ?? id;
  return (
    <div data-testid="example-preview" data-current={current} className="grid gap-0.5 text-[12px]">
      {!current && <p data-testid="example-preview-outdated" className="m-0 flex items-center gap-1 font-semibold text-[#8a4b0a]"><CircleAlert size={12} aria-hidden="true" />Changed since this preview: explore again before adopting it.</p>}
      <p className="m-0 text-slate-700">
        View 4 shows it: <b data-testid="example-preview-eligible" data-count={count("eligible")} className="tabular-nums">{count("eligible")}</b> would be repaired
        {count("needs_review") ? <> · {count("needs_review")} need review</> : null} · <b className="tabular-nums">{s.applicability.in_scope ?? 0}</b> of {caseData.occurrences.length} in scope
        {s.applicability.indeterminate ? <> · {s.applicability.indeterminate} cannot be read</> : null}
      </p>
      {(preview.examples ?? []).length > 0 && <p data-testid="example-agreement" className="m-0 text-slate-600">
        Your examples: <b>{preview.agreement?.agrees ?? 0}</b> agree · <b className={disagreeing.length ? "text-[#b42318]" : ""}>{preview.agreement?.disagrees ?? 0}</b> disagree · {preview.agreement?.undecided ?? 0} undecided
      </p>}
      {disagreeing.map((e) => (
        <button key={e.occurrence_id} type="button" data-testid="example-disagrees" className="m-0 truncate text-left text-[11.5px] text-[#b42318] hover:underline" onClick={() => onSelect(e.occurrence_id)}>
          marked “{e.judgment.replaceAll("_", " ")}” but {e.scope === "in" ? "in scope" : "out of scope"}: {surface(e.occurrence_id)} ({e.occurrence_id})
        </button>
      ))}
      {preview.entity_checks.filter((c) => !c.ok).map((c) => <p key={c.id} className="m-0 text-[#b42318]">{c.id} is “{c.actual ?? "not found"}” in Wikidata, not “{c.claimed}”</p>)}
      {(preview as Compilation & { kg_gaps?: string[] }).kg_gaps?.length ? <p className="m-0 text-[#8a4b0a]">Some Wikidata answers are missing; the affected checks are indeterminate.</p> : null}
      {preview.contextual && <p data-testid="example-preview-contextual" data-status={preview.contextual.status} className="m-0 text-slate-600" title={preview.contextual.reason}>
        {preview.contextual.status === "run"
          ? `Read in context (${preview.contextual.model}): ${s.contextual?.applies ?? 0} apply · ${s.contextual?.does_not_apply ?? 0} do not apply · ${s.contextual?.uncertain ?? 0} uncertain · ${s.contextual?.selected ?? 0} targets selected`
          : `Not read in context: ${preview.contextual.reason}`}
      </p>}
      {count("eligible") === 0 && (s.why_no_repairs ?? []).length > 0 && <WhyNoRepairs reasons={s.why_no_repairs!} inScope={s.applicability.in_scope ?? 0} testId="example-why-no-repairs" />}
      <p className="m-0 text-[11px] text-slate-400">A what-if against the saved plan · not authorized · nothing saved</p>
    </div>
  );
}

/**
 * View 3 A · Teach by examples: an alternative way to author a convention. The reviewer marks real
 * occurrences (Applies / Does not apply / Unsure), gets a deterministic or agent suggestion, edits the
 * structured WHEN / THEN / EXCEPT, inspects each condition's scope, previews the consequences (View 4
 * shows the what-if) and finally authorizes it. The result is an ordinary convention and a proposed
 * interpretation (with the examples as provenance), approved and compiled as on every other path.
 */
/** A reading whose Wikidata relation does not hold: one sentence, one action; the technical detail under Details. */
function Ungrounded({ issues, onRevise, busy = false }: { issues: NonNullable<Interpretation["proposed_by"]["unsupported"]>; onRevise: () => void; busy?: boolean }) {
  return (
    <div data-testid="reading-ungrounded" className="grid gap-1 rounded-md bg-amber-50 px-2.5 py-1.5 text-[12px] leading-snug text-[#7a4a0b]">
      <p className="m-0"><b>This reading would repair nothing:</b> {issues[0].message}{issues.length > 1 ? ` (and ${issues.length - 1} more)` : ""}</p>
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" data-testid="revise-interpretation" disabled={busy} className="text-[12px] font-semibold text-[#155d8d] hover:underline disabled:text-slate-400" onClick={onRevise}>Revise interpretation</button>
        <details className="group text-[11.5px] text-slate-600">
          <summary className="cursor-pointer text-slate-500">Details</summary>
          {issues.map((issue) => <p key={issue.element} className="m-0 mt-0.5"><span className="font-mono">{issue.element}</span>: {issue.detail}</p>)}
        </details>
      </div>
    </div>
  );
}

/**
 * The reviewer's intent as the AI recovered it (decision 304), kept short so it costs seconds to read: the principle in
 * one line, one line of coverage (how many mentions, how many usages, how many filled in beyond the words), the usages
 * folded away, and a question ONLY where the AI's reading and the reviewer's words differ (decision 305): a conflict the
 * AI reported, or a statement the fidelity check found departs from the words (a redefined target, a widened or narrowed
 * scope). The reviewer's words are pre-selected there; choosing the AI's reading is an explicit approval. Clicking a
 * usage highlights its mentions.
 */
type IntentQuestion = { id: string; name: string; count: number; quote: string; words: string; ai: string; why: string };
function questionsOf(map: IntentMap): IntentQuestion[] {
  const out: IntentQuestion[] = [];
  const departs = (v?: { verdict: string } | null) => Boolean(v && v.verdict !== "consistent");
  if (departs(map.principle_fidelity)) out.push({ id: "principle", name: "The AI's summary of your intent", count: map.total, quote: "",
    words: map.principle_fidelity!.reviewer_words ? `“${map.principle_fidelity!.reviewer_words}”` : "your convention as written", ai: map.principle,
    why: map.principle_fidelity!.explanation });
  for (const k of map.kinds) {
    if (k.basis === "conflict" && k.literal_requirement) out.push({ id: k.id, name: k.name, count: k.occurrence_ids.length, quote: k.quote, words: k.literal_treatment, ai: k.treatment, why: "" });
    else if (departs(k.fidelity) && k.approval_requirement) out.push({ id: k.id, name: k.name, count: k.occurrence_ids.length, quote: k.quote,
      words: k.fidelity!.reviewer_words ? `As you wrote: “${k.fidelity!.reviewer_words}”` : "As your convention is written", ai: k.treatment, why: k.fidelity!.explanation });
  }
  return out;
}
function IntentSummary({ map, note, approved, caseData, onChoose, onHighlight }: {
  map: IntentMap | null; note: string | null; approved: Set<string>; caseData: PlanCase;
  onChoose: (id: string, approve: boolean) => void; onHighlight: (label: string, ids: string[]) => void;
}) {
  if (!map) return note ? <p data-testid="intent-note" className="m-0 text-[11.5px] text-slate-500">Intent: {note}</p> : null;
  const covered = map.kinds.reduce((sum, k) => sum + k.occurrence_ids.length, 0);
  const filled = map.kinds.filter((k) => k.basis === "inferred");
  const filledCount = filled.reduce((sum, k) => sum + k.occurrence_ids.length, 0);
  const questions = questionsOf(map);
  const asked = new Set(questions.map((q) => q.id));
  const surface = caseData.occurrences[0]?.surface ?? "";
  const replaced = Object.keys(map.replaced ?? {}).length;
  const badge = (k: IntentMap["kinds"][number]) => asked.has(k.id)
    ? <span className="rounded bg-amber-50 px-1 text-[10.5px] font-semibold text-[#8a4b0a]" title="The AI's reading and your words differ here: see the question">{approved.has(k.id) ? "AI reading, approved" : "your words"}</span>
    : k.basis === "inferred"
      ? <span className="rounded bg-sky-50 px-1 text-[10.5px] font-semibold text-[#155d8d]" title="Your words don't cover this usage; the AI filled it in (guidance only, never binding)">filled in</span>
      : <span className="rounded bg-slate-100 px-1 text-[10.5px] font-semibold text-slate-600" title={`Your words: “${k.clause}”`}>your words</span>;
  return (
    <div data-testid="intent-summary" data-kinds={map.kinds.length} data-questions={questions.length} className="grid gap-1.5 rounded-lg border border-sky-100 bg-sky-50/40 px-2.5 py-2">
      <p className="m-0 text-[12.5px] leading-snug text-slate-900"><b className="mr-1 text-slate-600">In the AI's words</b><span data-testid="intent-principle" data-withheld={asked.has("principle") && !approved.has("principle") ? "true" : undefined}
        className={asked.has("principle") && !approved.has("principle") ? "text-slate-400 line-through" : undefined}>{map.principle}</span></p>
      {replaced > 0 && <p data-testid="intent-replaced" className="m-0 text-[11.5px] text-[#8a4b0a]">{replaced} paraphrase{replaced === 1 ? "" : "s"} in the reading departed from your words and {replaced === 1 ? "was" : "were"} replaced by them.</p>}
      <details className="group">
        <summary data-testid="intent-coverage" className="cursor-pointer list-none text-[11.5px] text-slate-600 hover:text-slate-900 [&::-webkit-details-marker]:hidden">
          Sorts <b className="tabular-nums text-slate-800">{covered}</b>{covered < map.total ? ` of ${map.total}` : ""} mentions into {map.kinds.length} usages
          {filledCount > 0 && <> · <b className="tabular-nums text-[#155d8d]">{filledCount}</b> filled in from your intent</>}
          {map.read < map.total && <> · read {map.read} of {map.total}</>}
          <span className="ml-1 text-[#155d8d] group-open:hidden">show usages ›</span><span className="ml-1 hidden text-[#155d8d] group-open:inline">hide</span>
        </summary>
        <ul data-testid="intent-usages" className="m-0 mt-1 grid list-none gap-1 p-0">
          {map.kinds.map((k) => (
            <li key={k.id} data-testid={`intent-usage-${k.id}`} data-basis={k.basis} data-fidelity={k.fidelity?.verdict} className="grid gap-0.5 text-[11.5px] leading-snug">
              <button type="button" className="flex items-baseline gap-1.5 text-left hover:underline" title="Highlight these mentions in Views 1, 2 and 4"
                onClick={() => onHighlight(`${surface ? `“${surface}” · ` : ""}${k.name}`, k.occurrence_ids)}>
                {badge(k)}<span className="font-semibold text-slate-800">{k.name}</span><span className="tabular-nums text-slate-500">{k.occurrence_ids.length}</span>
              </button>
              <span className="pl-1 text-slate-600">→ {asked.has(k.id) && !approved.has(k.id) ? questions.find((q) => q.id === k.id)!.words : k.treatment}</span>
            </li>
          ))}
        </ul>
      </details>
      {questions.map((q) => (
        <fieldset key={q.id} data-testid={`intent-question-${q.id}`} className="m-0 grid gap-1 rounded-md border border-amber-200 bg-amber-50/60 px-2 py-1.5">
          <legend className="sr-only">Your words and the AI's reading differ for {q.name}</legend>
          <p className="m-0 text-[12px] leading-snug text-slate-800">
            <b>{q.name}</b> <span className="text-slate-500">({q.count} mentions{q.quote ? `, e.g. “…${q.quote}…”` : ""})</span></p>
          {q.why && <p data-testid={`intent-why-${q.id}`} className="m-0 text-[11.5px] text-[#8a4b0a]">{q.why}</p>}
          {[false, true].map((approve) => (
            <label key={String(approve)} className="flex items-start gap-1.5 text-[12px] text-slate-700">
              <input type="radio" name={`intent-${q.id}`} className="mt-0.5" data-testid={`intent-choice-${q.id}-${approve ? "intent" : "words"}`}
                checked={approved.has(q.id) === approve} onChange={() => onChoose(q.id, approve)} />
              <span>{approve ? q.ai : q.words} <span className="text-slate-500">{approve ? "(the AI's reading: approve it)" : "(your words)"}</span></span>
            </label>
          ))}
        </fieldset>
      ))}
    </div>
  );
}

/** The requirement swap one intent answer makes in the draft reading (decision 305): [what leaves, what enters]. */
function intentSwap(map: IntentMap, id: string, approve: boolean): [SemanticRequirement | null, SemanticRequirement | null] {
  if (id === "principle") {
    const req = { ...map.principle_requirement, authority: "approved" as const, origin: "intent:approved:principle" };
    return approve ? [null, req] : [req, null];
  }
  const k = map.kinds.find((kind) => kind.id === id);
  if (!k) return [null, null];
  if (k.basis === "conflict" && k.literal_requirement) {
    const chosen = { ...k.requirement, authority: "approved" as const };
    return approve ? [k.literal_requirement, chosen] : [chosen, k.literal_requirement];
  }
  return approve ? [null, k.approval_requirement ?? null] : [k.approval_requirement ?? null, null];
}

export function ExampleBuilder({
  onAuthorized,
  seed = null,
}: {
  onAuthorized: (convention: Convention) => void;
  /** A starting sentence from a broad one-off decision ("Specify when it applies"); only text, never authorized. */
  seed?: string | null;
}) {
  const governance = useGovernance()!;
  const client = useQueryClient();
  const caseData = governance.caseData!;
  const caseId = governance.caseId;
  const options = useMemo(() => fieldOptions(caseData), [caseData]);
  const [marks, setMarks] = useState<Map<string, Mark>>(new Map());
  const [checked, setChecked] = useState<Set<string>>(new Set());
  const [imported, setImported] = useState<Map<string, string>>(new Map());
  const [filter, setFilter] = useState<Filter>("all");
  const [limit, setLimit] = useState(PAGE);
  const [draft, setDraft] = useState<Draft>(() => (seed ? { ...emptyDraft(), statement: seed } : emptyDraft()));
  const [notes, setNotes] = useState<string[]>([]);
  // The AI's target relations that Wikidata does not support (checked by the backend): the reading would repair nothing.
  const [ungrounded, setUngrounded] = useState<NonNullable<Interpretation["proposed_by"]["unsupported"]>>([]);
  const [suggestionId, setSuggestionId] = useState<string | null>(null);
  // The reviewer's intent recovered with the reading (decision 304), and the usages whose AI reading the reviewer approved (decision 305).
  const [intent, setIntent] = useState<{ map: IntentMap | null; note: string | null; approved: Set<string> } | null>(null);
  const [error, setError] = useState("");
  const [advanced, setAdvanced] = useState<string | null>(null);
  const [preview, setPreview] = useState<{
    compilation: Compilation;
    key: string;
  } | null>(null);
  const [reason, setReason] = useState("");
  const [details, setDetails] = useState(false);
  const [browse, setBrowse] = useState(false);
  const examples = useMemo(() => examplesOf(marks), [marks]);
  const composed = useMemo(() => compose(draft), [draft]);
  const composedKey = JSON.stringify([composed, examples]);
  const fail = (failure: unknown) =>
    setError(failure instanceof Error ? failure.message : String(failure));

  // Per-condition scope, recomputed as the reviewer edits (read-only; no KG, no provider).
  const scopeBody = {
    applies_when: draft.when.filter(complete).map(clean),
    outside_scope: draft.outside.filter(complete).map(clean),
    exceptions: draft.exceptions,
    examples,
  };
  const scope = useQuery({
    queryKey: [
      ...governanceKey(caseId),
      "example-scope",
      JSON.stringify(scopeBody),
    ],
    queryFn: () => referencePlanApi.exampleScope(caseId, scopeBody),
    // Only once there is something to scope: an untouched composer sends nothing.
    enabled:
      examples.length > 0 ||
      scopeBody.applies_when.length > 0 ||
      scopeBody.outside_scope.length > 0 ||
      draft.exceptions.length > 0,
    placeholderData: keepPreviousData,
  });
  const inScope = useMemo(
    () => (scope.data ? new Set(scope.data.in_scope) : undefined),
    [scope.data],
  );
  const agreement = new Map(
    (scope.data?.examples ?? []).map((e) => [e.occurrence_id, e]),
  );
  const compiler = useQuery({
    queryKey: ["reference-plan", "compiler", caseId],
    queryFn: () => referencePlanApi.compilerStatus(caseId),
    staleTime: Infinity,
  });
  const contextualOn = Boolean(compiler.data?.contextual?.available);

  // The what-if this builder publishes to View 4 is withdrawn when the builder closes.
  const compiledRef = useRef(governance.compiled);
  compiledRef.current = governance.compiled;
  const { setCompiled, setDraftSource } = governance;
  useEffect(
    () => () => {
      if (compiledRef.current?.interpretation_state === "draft")
        setCompiled(null);
      setDraftSource(null);
    },
    [setCompiled, setDraftSource],
  );

  const mark = (ids: string[], judgment: Judgment | null) =>
    setMarks((now) => {
      const next = new Map(now);
      for (const id of ids) {
        if (judgment)
          next.set(id, {
            judgment,
            origin:
              now.get(id)?.judgment === judgment
                ? now.get(id)!.origin
                : (imported.get(id) ?? ORIGIN),
          });
        else next.delete(id);
      }
      return next;
    });
  const selection = governance.highlight?.ids.length
    ? governance.highlight
    : governance.selectedOccurrenceId
      ? {
          label: "the selected occurrence",
          ids: [governance.selectedOccurrenceId],
        }
      : null;
  const importSelection = () => {
    if (!selection) return;
    const origin = /View 4/.test(selection.label)
      ? `View 4 selection: ${selection.label}`
      : `selection: ${selection.label}`;
    setImported(
      (now) =>
        new Map([
          ...now,
          ...selection.ids.map((id) => [id, origin] as [string, string]),
        ]),
    );
    setChecked(new Set(selection.ids));
    setFilter("checked");
  };

  const occurrences = caseData.occurrences.filter((o) =>
    filter === "all"
      ? true
      : filter === "checked"
        ? checked.has(o.id)
        : filter === "marked"
          ? marks.has(o.id)
          : filter === "unmarked"
            ? !marks.has(o.id)
            : inScope?.has(o.id),
  );
  const counts = (Object.keys(JUDGMENTS) as Judgment[]).map(
    (j) =>
      [j, [...marks.values()].filter((m) => m.judgment === j).length] as const,
  );

  const suggestScope = useMutation({
    mutationFn: () => referencePlanApi.suggestScope(caseId, examples),
    onSuccess: (result) => {
      setError("");
      setNotes(result.notes);
      setDraft((d) => ({
        ...d,
        when: result.applies_when,
        outside: result.outside_scope,
        exceptions: result.exceptions,
      }));
    },
    onError: fail,
  });
  const suggestAgent = useMutation({
    mutationFn: () =>
      referencePlanApi.suggestConvention(caseId, {
        convention: composed.convention,
        examples,
      }),
    onSuccess: (result) => {
      setError("");
      setSuggestionId(result.suggestion_id);
      setDraft((d) => fromBody(result.body, d));
      setIntent(result.intent || result.intent_note ? { map: result.intent ?? null, note: result.fidelity_note ?? result.intent_note ?? null, approved: new Set() } : null);
      setUngrounded(result.proposed_by.unsupported ?? []);
      setNotes([]);
    },
    onError: fail,
  });
  const run = useMutation({
    // What was sent is kept with its answer: a later edit never relabels this preview, and View 4 can adopt
    // exactly the draft it shows.
    mutationFn: async () => {
      const sent = { ...composed, examples, suggestionId, key: composedKey };
      const result = await referencePlanApi.previewDraft(caseId, { convention: sent.convention, body: sent.body, examples: sent.examples, ...(contextualOn ? { contextual: true } : {}) });
      return { result, sent };
    },
    onSuccess: ({ result, sent }) => {
      setError("");
      setPreview({ compilation: result, key: sent.key });
      setCompiled(result);
      setDraftSource({ previewId: result.id, convention: sent.convention, body: sent.body, examples: sent.examples, suggestionId: sent.suggestionId,
        onAdopted: (convention) => { setError(""); void client.invalidateQueries({ queryKey: governanceKey(caseId) }); onAuthorized(convention); reset(); } });
    },
    onError: fail,
  });
  const authorize = useMutation({
    mutationFn: () =>
      referencePlanApi.authorizeDraft(caseId, {
        ...composed,
        examples,
        reason: reason.trim(),
        suggestion_id: suggestionId,
      }),
    onSuccess: (result) => {
      setError("");
      setCompiled(null);
      void client.invalidateQueries({ queryKey: governanceKey(caseId) });
      onAuthorized(result.convention);
      reset();
    },
    onError: fail,
  });

  const blocked = missing(draft);
  const current = preview?.key === composedKey;
  const conditionReport = (
    list: Predicate[],
    prefix: "applies_when" | "outside_scope",
    i: number,
  ) => {
    if (!complete(list[i])) return null;
    const index = list.slice(0, i).filter(complete).length;
    const found = scope.data?.conditions.find(
      (c) => c.element === `${prefix}[${index}]`,
    );
    if (!found) return null;
    const a = found.examples.applies,
      n = found.examples.does_not_apply;
    const keeps =
      prefix === "applies_when"
        ? [
            a.match + a.miss
              ? `keeps ${a.match}/${a.match + a.miss} “applies”`
              : "",
            n.match + n.miss
              ? `leaves out ${n.miss}/${n.match + n.miss} “does not apply”`
              : "",
          ]
        : [
            n.match + n.miss
              ? `excludes ${n.match}/${n.match + n.miss} “does not apply”`
              : "",
            a.match ? `also excludes ${a.match} “applies”` : "",
          ];
    return {
      matches: found.matches,
      unreadable: found.unreadable,
      keeps: keeps.filter(Boolean).join(" · "),
    };
  };
  const setWhen = (key: "when" | "outside", i: number, p: Predicate | null) =>
    setDraft((d) => ({
      ...d,
      [key]: p
        ? d[key].map((x, j) => (j === i ? p : x))
        : d[key].filter((_, j) => j !== i),
    }));
  const addCondition = (key: "when" | "outside") =>
    setDraft((d) => ({
      ...d,
      [key]: [
        ...d[key],
        {
          field: options[1]?.field ?? "surface",
          key: options[1]?.key ?? null,
          op: "in",
          values: [],
          clause: "",
        },
      ],
    }));
  const setConstraint = (i: number, c: TargetConstraint | null) =>
    setDraft((d) => ({
      ...d,
      then: {
        ...d.then,
        constraints: c
          ? d.then.constraints.map((x, j) => (j === i ? c : x))
          : d.then.constraints.filter((_, j) => j !== i),
      },
    }));
  const surfaceOf = (id: string) =>
    caseData.occurrences.find((o) => o.id === id)?.surface ?? id;

  const statement = draft.statement.trim();
  const structural = blocked.filter((item) => !item.startsWith("Say in words"));
  // Listed under the composer: the WHEN / THEN / target hints are not shown (they still gate the stage and Preview).
  const hiddenHints = ["Add at least one complete WHEN", "Describe the intended target", "Say what the target is"];
  const shownBlocked = structural.filter((item) => !hiddenHints.some((prefix) => item.startsWith(prefix)));
  // Where the reviewer is: 0 describe, 1 interpret / fill details, 2 preview, 3 authorize. Approve and
  // compile (4, 5) happen on the authorized convention's interpretation card below.
  const stage = !statement ? 0 : structural.length ? 1 : !current ? 2 : 3;
  const started = Boolean(
    statement ||
    marks.size ||
    draft.when.length ||
    draft.then.description ||
    preview,
  );
  const reset = () => {
    setDraft(emptyDraft());
    setMarks(new Map());
    setChecked(new Set());
    setImported(new Map());
    setNotes([]);
    setUngrounded([]);
    setSuggestionId(null);
    setIntent(null);
    setPreview(null);
    setReason("");
    setError("");
    setDetails(false);
    setBrowse(false);
    if (compiledRef.current?.interpretation_state === "draft")
      setCompiled(null);
  };
  const selected = governance.selectedOccurrenceId
    ? caseData.occurrences.find((o) => o.id === governance.selectedOccurrenceId)
    : undefined;
  const where = (o: PlanOccurrence) =>
    o.cell
      ? `${o.cell.headers[o.cell.column_index] || "column"} · row ${o.cell.row_index}`
      : (o.document_title || o.document_id).slice(0, 28);
  const { body } = composed;
  const hasStructure =
    body.applies_when.length > 0 ||
    Boolean(body.target.description) ||
    body.target.constraints.length > 0;

  return (
    <section data-testid="example-builder" data-stage={stage} aria-label="New convention" className="grid gap-2.5">
      {seed && draft.statement.startsWith(seed.slice(0, 12)) && <p data-testid="convention-seed-note" className="m-0 -mb-1 text-[12px] text-[#7a4a0b]">
        Started from your one-off decision. Say when it applies, then interpret it; nothing was saved or converted.</p>}
      <textarea id="primary-convention-intent" aria-label="Annotation intent" rows={3} value={draft.statement} autoFocus={Boolean(seed)}
        className={cx(fieldExampleBuilder, "w-full resize-y rounded-lg border-slate-300 bg-white px-3 py-2 text-[13.5px] leading-relaxed focus:ring-2 focus:ring-sky-100")}
        placeholder="e.g. In sports reports, “England” is the national team of the report's sport"
        onChange={(event) => setDraft({ ...draft, statement: event.target.value })} />

      {!hasStructure && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <button type="button" data-testid="interpret-with-ai" className={cx(primary, "inline-flex items-center gap-1.5 px-3 py-1.5 text-[12.5px]")} disabled={!statement || !compiler.data?.available || suggestAgent.isPending}
            title={!statement ? "Describe the convention first" : compiler.data?.available
              ? (compiler.data.contextual?.licensing_allows === false
                ? `Asks ${compiler.data.model} for WHEN / THEN / EXCEPT from your sentence only: this dataset's text is not sent. Nothing is stored or approved.`
                : `Asks ${compiler.data.model} (the convention compiler) for WHEN / THEN / EXCEPT from your sentence${examples.length ? " and examples" : ""}. Nothing is stored or approved.`) : compiler.data?.reason}
            onClick={() => suggestAgent.mutate()}><Bot size={13} aria-hidden="true" />{suggestAgent.isPending ? "Interpreting…" : "Interpret with AI"}</button>
          <button type="button" data-testid="write-details" className={quietExampleBuilder} onClick={() => setDetails(true)}>Write the reading myself</button>
          {counts[0][1] > 0 && (
            <button type="button" data-testid="suggest-scope" className={quietExampleBuilder} disabled={suggestScope.isPending}
              title="Deterministic, no AI: the context conditions that keep every “applies” example and leave out the “does not apply” ones. Never a target."
              onClick={() => { suggestScope.mutate(); setDetails(true); }}><Sparkles size={12} aria-hidden="true" className="mr-1" />Conditions from my examples</button>
          )}
          {started && <button type="button" data-testid="discard-intent" className={cx(quietExampleBuilder, "ml-auto text-slate-500")} onClick={reset}>Discard</button>}
        </div>
      )}
      {compiler.data && !compiler.data.available && <p data-testid="agent-unavailable" title={compiler.data.reason} className={cx("m-0", ui.meta, "text-[11.5px]")}>AI interpretation is not configured here; write the reading yourself.</p>}
      {notes.map((note) => <p key={note} data-testid="suggestion-note" className="m-0 text-[11.5px] text-slate-500">{note}</p>)}

      {(hasStructure || details) && (
        <div data-testid={hasStructure ? "proposed-reading" : "reading-editor"} className="grid gap-2 rounded-xl border border-slate-200 bg-[#fbfcfd] px-3 py-2.5">
          <div className="flex flex-wrap items-baseline gap-x-2">
            <b className="text-[12.5px] text-slate-900">{details ? (hasStructure ? "Edit proposed reading" : "Write the reading") : "Proposed reading"}</b>
            <span className="ml-auto flex items-center gap-3">
              <button type="button" data-testid="edit-reading" className={quietExampleBuilder} onClick={() => setDetails(!details)}>{details ? "Done editing" : "Edit"}</button>
              {hasStructure && <button type="button" data-testid="interpret-with-ai" className={quietExampleBuilder} disabled={!statement || !compiler.data?.available || suggestAgent.isPending}
                title={compiler.data?.available ? `Ask ${compiler.data.model} again` : compiler.data?.reason} onClick={() => suggestAgent.mutate()}>{suggestAgent.isPending ? "Interpreting…" : "Re-interpret"}</button>
              }
              {started && <button type="button" data-testid="discard-intent" className={cx(quietExampleBuilder, "text-slate-500")} onClick={reset}>Discard</button>}
            </span>
          </div>
          {!details && intent && <IntentSummary map={intent.map} note={intent.note} approved={intent.approved} caseData={caseData}
            onHighlight={(label, ids) => governance.setHighlight({ label, ids })}
            onChoose={(id, approve) => {
              if (!intent.map) return;
              const approved = new Set(intent.approved);
              if (approve) approved.add(id); else approved.delete(id);
              setIntent({ ...intent, approved });
              const [from, to] = intentSwap(intent.map, id, approve);
              setDraft((d) => {
                const kept = d.semantic_requirements.filter((r) => !(from && r.origin === from.origin));
                return { ...d, semantic_requirements: to && !kept.some((r) => r.origin === to.origin) ? [...kept, to] : kept };
              });
            }} />}
          {!details && hasStructure && <Reading body={{ ...body, exceptions: draft.exceptions }} testId="interpretation-summary" intentShown={Boolean(intent?.map)} />}
          {!details && ungrounded.length > 0 && <Ungrounded issues={ungrounded} onRevise={() => {
            setNotes(["Say more concretely which entity you mean (for example, name it), then interpret again."]);
            document.getElementById("primary-convention-intent")?.focus();
          }} />}
          {!details && scope.data && <p data-testid="draft-scope" className="m-0 text-[11.5px] text-slate-500">
            Applies to <b className="tabular-nums text-slate-700">{scope.data.in_scope.length}</b> of {scope.data.occurrences} mentions{scope.data.indeterminate.length ? ` · ${scope.data.indeterminate.length} cannot be read` : ""}
            {examples.length > 0 && <> · your examples: {scope.data.agreement.agrees ?? 0} agree, <span className={scope.data.agreement.disagrees ? "font-semibold text-[#b42318]" : ""}>{scope.data.agreement.disagrees ?? 0} disagree</span></>}
            {" "}<button type="button" className={quietExampleBuilder} onClick={() => { setFilter("in_scope"); setBrowse(true); }}>show them</button></p>}
          {details && <div data-testid="edit-details" className="grid gap-1 border-t border-slate-200 pt-2">
        <div data-testid="example-structure" className="grid gap-1">
        <p className="m-0 text-[12px] font-semibold text-slate-700">WHEN <span className="font-normal text-slate-500">(all must hold)</span></p>
        <ul className="m-0 grid list-none gap-1 p-0">
          {draft.when.map((p, i) => <ConditionRow key={i} testId={`when-${i}`} predicate={p} options={options} caseData={caseData} report={conditionReport(draft.when, "applies_when", i)}
            onChange={(next) => setWhen("when", i, next)} onRemove={() => setWhen("when", i, null)} />)}
        </ul>
        <button type="button" data-testid="add-when" className={cx(quietExampleBuilder, "justify-self-start")} onClick={() => addCondition("when")}><Plus size={12} aria-hidden="true" className="mr-0.5" />condition</button>

        <p className="m-0 mt-1 text-[12px] font-semibold text-slate-700">THEN <span className="font-normal text-slate-500">(the intended target, checked on its own Wikidata statements)</span></p>
        <input aria-label="Target description" className={cx(fieldExampleBuilder, "w-full")} placeholder="e.g. the taxon at the column's rank" value={draft.then.description}
          onChange={(event) => setDraft({ ...draft, then: { ...draft.then, description: event.target.value } })} />
        <label data-testid="then-contextual" className="flex items-start gap-1.5 text-[12px] text-slate-700"
          title="For a target that differs per mention (e.g. the person “he” refers to): each mention is read in its own context and linked to a verified Wikidata entity, or left unresolved. Needs contextual inference to run on this dataset.">
          <input type="checkbox" className="mt-0.5" checked={draft.then.contextual}
            onChange={(event) => setDraft((d) => ({ ...d, then: { ...d.then, contextual: event.target.checked } }))} />
          <span>Read the target from each mention's context <span className="text-slate-500">(it differs per mention, e.g. who a pronoun refers to)</span></span>
        </label>
        {!draft.then.contextual && <span data-testid="then-entity" className="flex items-center gap-1 text-[12px]" title="Name the one Wikidata entity every covered occurrence should link to. It is proposed as named; its own Wikidata label must match.">
          <span className="w-[2.6rem] text-slate-500">is</span>
          <input aria-label="Named entity id" className={cx(fieldExampleBuilder, "w-[6.5rem] font-mono")} placeholder="Q… (optional)" value={draft.then.entity?.id ?? ""}
            onChange={(event) => setDraft((d) => ({ ...d, then: { ...d.then, entity: event.target.value.trim() || d.then.entity?.label ? { id: event.target.value.trim(), label: d.then.entity?.label ?? "" } : null } }))} />
          <input aria-label="Named entity label" className={cx(fieldExampleBuilder, "min-w-0 flex-1")} placeholder="its Wikidata label (or leave both empty and use constraints)" value={draft.then.entity?.label ?? ""}
            onChange={(event) => setDraft((d) => ({ ...d, then: { ...d.then, entity: event.target.value || d.then.entity?.id ? { id: d.then.entity?.id ?? "", label: event.target.value } : null } }))} />
        </span>}
        <div data-testid="then-types" className="grid gap-0.5">
          {draft.then.instance_of.map((type, i) => (
            <span key={i} data-testid="then-type" className="flex items-center gap-1 text-[12px]">
              <span className="w-[2.6rem] text-slate-500">{i ? "or a" : "is a"}</span>
              <input aria-label="Type id" className={cx(fieldExampleBuilder, "w-[6.5rem] font-mono")} placeholder="Q…" value={type.id}
                onChange={(event) => setDraft((d) => ({ ...d, then: { ...d.then, instance_of: d.then.instance_of.map((t, j) => (j === i ? { ...t, id: event.target.value.trim() } : t)) } }))} />
              <input aria-label="Type label" className={cx(fieldExampleBuilder, "min-w-0 flex-1")} placeholder="its Wikidata label" value={type.label}
                onChange={(event) => setDraft((d) => ({ ...d, then: { ...d.then, instance_of: d.then.instance_of.map((t, j) => (j === i ? { ...t, label: event.target.value } : t)) } }))} />
              <button type="button" aria-label="Remove type" className="text-slate-400 hover:text-[#b42318]"
                onClick={() => setDraft((d) => ({ ...d, then: { ...d.then, instance_of: d.then.instance_of.filter((_, j) => j !== i) } }))}><X size={12} aria-hidden="true" /></button>
            </span>
          ))}
          <button type="button" data-testid="add-type" className={cx(quietExampleBuilder, "justify-self-start")} title="The target must be an instance of one of these Wikidata classes (P31)"
            onClick={() => setDraft((d) => ({ ...d, then: { ...d.then, instance_of: [...d.then.instance_of, { id: "", label: "" }] } }))}>
            <Plus size={12} aria-hidden="true" className="mr-0.5" />type (instance of)</button>
        </div>
        <ul className="m-0 grid list-none gap-1 p-0">
          {draft.then.constraints.map((c, i) => <ConstraintRow key={i} index={i} constraint={c} options={options} caseData={caseData} inScope={inScope}
            onChange={(next) => setConstraint(i, next)} onRemove={() => setConstraint(i, null)} />)}
        </ul>
        <button type="button" data-testid="add-constraint" className={cx(quietExampleBuilder, "justify-self-start")} onClick={() => setDraft({ ...draft, then: { ...draft.then, constraints: [...draft.then.constraints, blankConstraint()] } })}>
          <Plus size={12} aria-hidden="true" className="mr-0.5" />property constraint</button>
        <input aria-label="Abstain when" className={cx(fieldExampleBuilder, "w-full")} placeholder="Abstain when… e.g. no single taxon has this name at that rank" value={draft.then.abstain_when}
          onChange={(event) => setDraft({ ...draft, then: { ...draft.then, abstain_when: event.target.value } })} />
        {draft.then.assumptions.length > 0 && (
          <ul aria-label="Assumptions" className="m-0 list-none p-0 text-[11.5px] text-slate-600">
            {draft.then.assumptions.map((a, i) => <li key={i} className="flex items-start gap-1"><span className="rounded bg-amber-50 px-1 font-semibold text-[#8a4b0a]">assumption</span>{a.text}
              <button type="button" aria-label="Remove assumption" className="ml-auto text-slate-400 hover:text-[#b42318]" onClick={() => setDraft({ ...draft, then: { ...draft.then, assumptions: draft.then.assumptions.filter((_, j) => j !== i) } })}><X size={12} aria-hidden="true" /></button></li>)}
          </ul>
        )}

        <p className="m-0 mt-1 text-[12px] font-semibold text-slate-700">EXCEPT <span className="font-normal text-slate-500">(any excludes)</span></p>
        <ul className="m-0 grid list-none gap-1 p-0">
          {draft.outside.map((p, i) => <ConditionRow key={i} testId={`except-${i}`} predicate={p} options={options} caseData={caseData} report={conditionReport(draft.outside, "outside_scope", i)}
            onChange={(next) => setWhen("outside", i, next)} onRemove={() => setWhen("outside", i, null)} />)}
        </ul>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" data-testid="add-except" className={quietExampleBuilder} onClick={() => addCondition("outside")}><Plus size={12} aria-hidden="true" className="mr-0.5" />exclusion</button>
          <button type="button" data-testid="except-checked" className={quietExampleBuilder} disabled={!checked.size}
            title="Name the checked occurrences as exceptions (by their stable ids)"
            onClick={() => setDraft((d) => ({ ...d, exceptions: [...d.exceptions, ...[...checked].filter((id) => !d.exceptions.some((e) => e.occurrence_id === id)).map((id) => ({ occurrence_id: id, reason: "named by the reviewer as an exception", origin: "example" }))] }))}>
            name checked as exceptions</button>
        </div>
        {draft.exceptions.length > 0 && (
          <ul data-testid="named-exceptions" className="m-0 flex list-none flex-wrap gap-1 p-0">
            {draft.exceptions.map((e) => <li key={e.occurrence_id} className="inline-flex items-center gap-1 rounded bg-white px-1 text-[11px] text-slate-600 ring-1 ring-slate-200" title={`${e.occurrence_id}: ${e.reason}`}>
              {surfaceOf(e.occurrence_id)} <span className="font-mono text-slate-400">{e.occurrence_id.split(":").slice(-2).join(":")}</span>
              <button type="button" aria-label={`Remove exception ${e.occurrence_id}`} className="text-slate-400 hover:text-[#b42318]" onClick={() => setDraft((d) => ({ ...d, exceptions: d.exceptions.filter((x) => x.occurrence_id !== e.occurrence_id) }))}><X size={11} aria-hidden="true" /></button>
            </li>)}
          </ul>
        )}

        <details className="group" onToggle={(event) => setAdvanced((event.target as HTMLDetailsElement).open ? JSON.stringify(composed.body, null, 2) : null)}>
          <Summary className="!py-0.5 text-[11.5px] !font-normal text-slate-500">Advanced: edit the reading as text</Summary>
          {advanced !== null && <div className="grid gap-1">
            <textarea aria-label="Interpretation (JSON)" rows={10} value={advanced} spellCheck={false} onChange={(event) => setAdvanced(event.target.value)}
              className="w-full rounded-md border border-slate-300 bg-white p-1.5 font-mono text-[11px] focus:border-[#176ca6] focus:outline-none" />
            <button type="button" className={cx(quietExampleBuilder, "justify-self-end font-semibold")}
              onClick={() => { try { setDraft((d) => fromBody(JSON.parse(advanced), d)); setError(""); } catch (parse) { setError(`Not valid JSON: ${String(parse)}`); } }}>
              Apply to the structure</button>
          </div>}
        </details>
          </div>
          </div>}
        </div>
      )}

      {stage >= 1 && shownBlocked.length > 0 && <ul data-testid="example-blocked" className="m-0 list-none p-0 text-[11.5px] text-[#8a4b0a]">{shownBlocked.map((b) => <li key={b}>{b}</li>)}</ul>}
      {stage >= 2 && (
        <div className="grid gap-2" data-testid="consequence-handoff">
          <button type="button" data-testid="preview-example-convention" className={cx(primary, "inline-flex min-h-9 items-center justify-center gap-2 py-2 text-[13px]")} disabled={blocked.length > 0 || run.isPending}
            title={`Show in View 4 what this reading would repair${contextualOn ? ", reading each occurrence in its own context" : ""}, without authorizing or applying anything.`}
            onClick={() => run.mutate()}>
            {run.isPending ? "Computing…" : preview && !current ? "Update the consequences" : "Explore consequences in View 4"}<ArrowRight size={14} aria-hidden="true" />
          </button>
          {preview && <ExampleBuilderPreviewSummary preview={preview.compilation} current={current} caseData={caseData} onSelect={(id) => governance.selectOccurrence(id)} />}
          {preview && <details data-testid="example-authorize" className="group rounded-lg border border-slate-200 bg-white px-2.5 py-1.5">
            <Summary className="!py-0.5 text-[12.5px]">Adopt this convention <span className="font-normal text-slate-500">authorize its text, then approve its reading</span></Summary>
            <div className="grid gap-2 pt-2">
              <details className="group">
                <Summary className="!py-0.5 text-[11.5px] !font-normal text-slate-500">The text you would authorize</Summary>
                <dl data-testid="composed-convention" className="m-0 grid grid-cols-[5.5rem_minmax(0,1fr)] gap-x-2 text-[11.5px] text-slate-700">
                  <dt className="text-slate-500">Convention</dt><dd className="m-0">{composed.convention.statement || "—"}</dd>
                  <dt className="text-slate-500">Applies when</dt><dd className="m-0">{composed.convention.applies_when || "—"}</dd>
                  <dt className="text-slate-500">Target</dt><dd className="m-0">{composed.convention.granularity || "—"}</dd>
                  <dt className="text-slate-500">Exceptions</dt><dd className="m-0">{composed.convention.exceptions || "none"}</dd>
                  <dt className="text-slate-500">Examples</dt><dd className="m-0">{examples.length} marked, kept as provenance</dd>
                </dl>
              </details>
              <input aria-label="Authority" className={cx(fieldExampleBuilder, "w-full")} placeholder="Authority, e.g. project guideline §2 (optional)" value={draft.authority}
                onChange={(event) => setDraft({ ...draft, authority: event.target.value })} />
              <input aria-label="Authorization reason" className={cx(fieldExampleBuilder, "w-full")} placeholder="Why you authorize it (required)" value={reason} onChange={(event) => setReason(event.target.value)} />
              <span className="flex flex-wrap items-center gap-2">
                <button type="button" data-testid="authorize-example-convention" className={primary} disabled={!current || !reason.trim() || authorize.isPending}
                  title={!current ? "It changed since the preview: explore its consequences again" : !reason.trim() ? "Give a reason" : "Records and authorizes this text and proposes its reading; you approve the reading next."}
                  onClick={() => authorize.mutate()}>Authorize convention</button>
                <span className={cx(ui.meta, "text-[11.5px]")}>Next: approve its reading. Nothing is applied.</span>
              </span>
            </div>
          </details>}
        </div>
      )}

      <details data-testid="optional-examples" className="group border-t border-slate-100 pt-1.5">
        <Summary className="!py-0.5 text-[12px] !font-normal text-slate-600">Teach with examples <span className="text-slate-400">optional{marks.size ? ` · ${marks.size} marked` : ""}</span></Summary>
        <div data-testid="example-chips" className="flex flex-wrap items-center gap-1 pt-1 text-[12px]">
          {selected && <>
            <button type="button" data-testid="mark-selected-applies" className={cx("rounded border px-1.5 font-semibold", JUDGMENTS.applies.tone)}
              title={`Mark the selected occurrence (${selected.id}) as one the convention applies to`} onClick={() => mark([selected.id], "applies")}>+ Applies</button>
            <button type="button" data-testid="mark-selected-does_not_apply" className={cx("rounded border px-1.5 font-semibold", JUDGMENTS.does_not_apply.tone)}
              title={`Mark the selected occurrence (${selected.id}) as one it does not apply to`} onClick={() => mark([selected.id], "does_not_apply")}>− Does not apply</button>
            <span className="max-w-[10rem] truncate text-slate-500" title={selected.id}>for “{selected.surface}” ({where(selected)})</span>
          </>}
          <button type="button" data-testid="import-selection" className={quietExampleBuilder} disabled={!selection} onClick={() => { importSelection(); setBrowse(true); }}
            title={selection ? `Check the occurrences selected in Views 1, 2 or 4 (${selection.label}) to mark them` : "Select occurrences in View 1 or View 4 (Shift-click to add) or a mention in View 2"}>
            Use selection{selection ? ` (${selection.ids.length})` : ""}
          </button>
          <button type="button" data-testid="browse-examples" aria-expanded={browse} className={quietExampleBuilder} onClick={() => setBrowse(!browse)}>{browse ? "Hide occurrences" : `Browse all ${caseData.occurrences.length}`}</button>
        </div>
        {marks.size > 0 && (
          <ul data-testid="example-chip-list" aria-label="Marked examples" className="m-0 mt-1 flex list-none flex-wrap gap-1 p-0">
            {[...marks].map(([id, m]) => {
              const o = caseData.occurrences.find((item) => item.id === id);
              const a = agreement.get(id);
              return (
                <li key={id} data-testid="example-chip" data-occurrence={id} data-judgment={m.judgment} title={`${id} · marked from ${m.origin}`}
                  className={cx("inline-flex max-w-full items-center gap-1 rounded border px-1 text-[11.5px]", JUDGMENTS[m.judgment].tone, a?.agreement === "disagrees" && "ring-2 ring-[#b42318]/60")}>
                  <button type="button" className="min-w-0 truncate text-left" onClick={() => governance.selectOccurrence(id)}>
                    {m.judgment === "applies" ? "+" : m.judgment === "does_not_apply" ? "−" : "?"} {o?.surface} <span className="opacity-70">{o ? where(o) : ""}</span>
                  </button>
                  {a?.agreement === "disagrees" && <span className="font-semibold text-[#b42318]" title="The current scope disagrees with this mark">!</span>}
                  <button type="button" aria-label={`Remove example ${id}`} className="opacity-60 hover:opacity-100" onClick={() => mark([id], null)}><X size={11} aria-hidden="true" /></button>
                </li>
              );
            })}
          </ul>
        )}
        {browse && (
          <div data-testid="example-marking" className="mt-1 grid gap-1 rounded-md border border-slate-200 bg-white/70 p-1.5">
            <div className="flex flex-wrap items-center gap-1 text-[12px]">
              <select aria-label="Show" className={fieldExampleBuilder} value={filter} onChange={(event) => { setFilter(event.target.value as Filter); setLimit(PAGE); }}>
                <option value="all">All {caseData.occurrences.length}</option>
                <option value="checked">Checked ({checked.size})</option>
                <option value="marked">Marked ({marks.size})</option>
                <option value="unmarked">Not marked</option>
                <option value="in_scope">In the draft's scope{inScope ? ` (${inScope.size})` : ""}</option>
              </select>
              <span className="ml-auto tabular-nums text-slate-500" data-testid="example-counts">{counts.map(([j, n]) => `${n} ${JUDGMENTS[j].label.toLowerCase()}`).join(" · ")}</span>
            </div>
            {checked.size > 0 && (
              <div data-testid="bulk-marks" className="flex flex-wrap items-center gap-1 text-[12px]">
                <span className="text-slate-600">{checked.size} checked: mark as</span>
                {(Object.keys(JUDGMENTS) as Judgment[]).map((j) => (
                  <button key={j} type="button" data-testid={`bulk-${j}`} className={cx("rounded border px-1.5 text-[11.5px] font-semibold", JUDGMENTS[j].tone)} onClick={() => mark([...checked], j)}>{JUDGMENTS[j].label}</button>
                ))}
                <button type="button" className={quietExampleBuilder} onClick={() => mark([...checked], null)}>clear marks</button>
                <button type="button" className={quietExampleBuilder} onClick={() => setChecked(new Set())}>uncheck</button>
              </div>
            )}
            <ul data-testid="example-list" aria-label="Occurrences to mark" className={cx("m-0 grid max-h-[300px] list-none gap-0.5 overflow-auto p-0", scrollThin)}>
              {occurrences.slice(0, limit).map((o) => {
                const m = marks.get(o.id);
                const a = agreement.get(o.id);
                return (
                  <li key={o.id} data-testid="example-row" data-occurrence={o.id} data-judgment={m?.judgment ?? ""} data-in-scope={inScope ? inScope.has(o.id) : undefined}
                    className={cx("grid grid-cols-[auto_minmax(0,1fr)_auto] items-start gap-1.5 rounded-md border bg-white px-1.5 py-1 text-[12px]",
                      governance.selectedOccurrenceId === o.id ? "border-[#1f5fb0]" : "border-slate-200")}>
                    <input type="checkbox" aria-label={`Check ${o.surface} (${o.id})`} className="mt-1" checked={checked.has(o.id)}
                      onChange={() => setChecked((now) => { const next = new Set(now); if (next.has(o.id)) next.delete(o.id); else next.add(o.id); return next; })} />
                    <button type="button" className="min-w-0 text-left text-slate-700 hover:text-slate-900" title="Show it in Views 2 and 4" onClick={() => governance.selectOccurrence(o.id)}>
                      <OccurrenceContext occurrence={o} />
                      <span className="mt-0.5 flex flex-wrap gap-x-2 text-[11px]">
                        {inScope && <span className={inScope.has(o.id) ? "text-[#0f6b5f]" : "text-slate-400"}>{inScope.has(o.id) ? "in the draft's scope" : "outside the draft's scope"}</span>}
                        {a?.agreement === "disagrees" && <span data-testid="row-disagrees" className="font-semibold text-[#b42318]">disagrees with your mark</span>}
                        {m && m.origin !== ORIGIN && <span className="text-slate-400">marked from {m.origin}</span>}
                      </span>
                    </button>
                    <JudgmentButtons mark={m} onMark={(j) => mark([o.id], j)} />
                  </li>
                );
              })}
            </ul>
            {occurrences.length > limit && <button type="button" className={cx(quietExampleBuilder, "justify-self-start")} onClick={() => setLimit(limit + PAGE)}>Show {Math.min(PAGE, occurrences.length - limit)} more of {occurrences.length - limit}</button>}
            {occurrences.length === 0 && <p className={cx("m-0", ui.meta, "text-[12px]")}>No occurrence in this view.</p>}
          </div>
        )}
      </details>
      {error && <p role="alert" data-testid="example-error" className="m-0 text-[12px] text-[#b42318]">{error}</p>}
    </section>
  );
}

// ── InterpretationPanel.tsx ───────────────────────────────────────────────────────────────────
const quietInterpretationPanel =
  "inline-flex items-center px-0.5 text-[12px] text-[#155d8d] hover:underline disabled:text-slate-300 disabled:no-underline";
const primaryInterpretationPanel = cx(
  "rounded-md bg-[#1f5fb0] px-2.5 py-1 text-[12px] font-semibold text-white hover:bg-[#184f94] disabled:cursor-not-allowed disabled:bg-slate-200 disabled:text-slate-500",
  ui.focus,
);
const LIST = 8;

/** The convention words an element quotes, or a mark that it is the agent's inference. */
function Clause({
  interpretation,
  element,
}: {
  interpretation: Interpretation;
  element: string;
}) {
  const mark = groundingOf(interpretation, element);
  if (!mark) return null;
  if (!mark.grounded && mark.origin)
    return (
      <span
        data-testid="clause-origin"
        title="Added by a reviewer's challenge in View 4, not quoted from the convention"
        className="ml-1 rounded bg-sky-50 px-1 text-[11px] font-semibold text-[#155d8d]"
      >
        from {mark.origin}
      </span>
    );
  return mark.grounded ? (
    <span
      data-testid="clause-grounded"
      title="Quoted from your convention"
      className="ml-1 text-[11px] text-slate-400"
    >
      <Check size={10} aria-hidden="true" className="mr-0.5 inline" />“
      {mark.clause}”
    </span>
  ) : (
    <span
      data-testid="clause-ungrounded"
      title="Not quoted from your convention: an inference to check"
      className="ml-1 rounded bg-amber-50 px-1 text-[11px] font-semibold text-[#8a4b0a]"
    >
      not in your text
    </span>
  );
}

/** The examples the reviewer marked when authoring it: provenance, by stable occurrence id. */
function Examples({ interpretation }: { interpretation: Interpretation }) {
  const governance = useGovernance()!;
  const examples = interpretation.examples ?? [];
  const count = (judgment: string) =>
    examples.filter((e) => e.judgment === judgment).length;
  const surface = (id: string) =>
    governance.caseData?.occurrences.find((o) => o.id === id)?.surface ?? id;
  return (
    <details data-testid="interpretation-examples" className="group">
      <Summary className="!py-0 text-[12px] !font-normal">
        {examples.length} marked examples · {count("applies")} applies ·{" "}
        {count("does_not_apply")} does not apply · {count("unsure")} unsure
      </Summary>
      <ul className="m-0 list-none p-0 text-[11.5px] text-slate-600">
        {examples.map((e) => (
          <li key={e.occurrence_id}>
            <button
              type="button"
              className="text-left hover:text-[#155d8d] hover:underline"
              onClick={() => governance.selectOccurrence(e.occurrence_id)}
            >
              <b className="font-semibold">{e.judgment.replaceAll("_", " ")}</b>{" "}
              · {surface(e.occurrence_id)}{" "}
              <span className="font-mono text-[10.5px] text-slate-400">
                {e.occurrence_id}
              </span>
              {e.origin && (
                <span className="text-slate-400"> · {e.origin}</span>
              )}
            </button>
          </li>
        ))}
      </ul>
    </details>
  );
}

function Badge({
  tone,
  testId,
  state,
}: {
  tone: { label: string; color: string; meaning: string };
  testId: string;
  state: string;
}) {
  return (
    <span
      data-testid={testId}
      data-state={state}
      title={tone.meaning}
      className="shrink-0 font-semibold"
      style={{ color: tone.color }}
    >
      {tone.label}
    </span>
  );
}

/** One occurrence: its eligibility, obligations and evidence on one line; every assessment on demand. */
function AssessmentRow({ item }: { item: Assessment }) {
  const governance = useGovernance()!;
  const occurrence = governance.caseData?.occurrences.find(
    (o) => o.id === item.occurrence_id,
  );
  const parts = occurrence ? contextParts(occurrence) : null;
  const proposes = item.proposal && item.proposal.id !== item.current.id;
  const evidence = EVIDENCE[item.evidence.status];
  return (
    <li
      data-testid={`assessment-${item.occurrence_id}`}
      data-eligibility={item.eligibility.status}
      data-obligations={item.obligations_status}
      className="border-t border-slate-100 py-1 first:border-t-0"
    >
      <details className="group">
        <Summary className="!py-0 text-[12px] !font-normal">
          <span
            aria-hidden="true"
            className="h-2 w-2 shrink-0 rounded-full"
            style={{ background: ELIGIBILITY[item.eligibility.status].color }}
          />
          <span className="min-w-0 flex-1 truncate">
            <Badge
              tone={ELIGIBILITY[item.eligibility.status]}
              testId="eligibility"
              state={item.eligibility.status}
            />
            {item.obligations_status !== "not_applicable" && (
              <span className="text-slate-500">
                {" "}
                ·{" "}
                <span
                  style={{ color: OBLIGATIONS[item.obligations_status].color }}
                >
                  {OBLIGATIONS[item.obligations_status].label.toLowerCase()}
                </span>
              </span>
            )}
            {evidence.label && item.evidence.status !== "sufficient" && (
              <span style={{ color: evidence.color }}>
                {" "}
                · {evidence.label.toLowerCase()}
              </span>
            )}
            <span className="text-slate-500"> · </span>
            {proposes ? (
              <>
                {labelText(item.current)} →{" "}
                <b className="text-slate-800">{labelText(item.proposal)}</b>
              </>
            ) : (
              labelText(item.current)
            )}
            {item.retrieved && (
              <span
                title="Retrieved from Wikidata; not among the linkers' candidates"
                className="ml-1 rounded bg-sky-50 px-1 text-[10.5px] font-semibold text-[#155d8d]"
              >
                retrieved
              </span>
            )}
          </span>
        </Summary>
        <div
          data-testid="assessment-detail"
          className="grid min-w-0 grid-cols-[minmax(0,1fr)] gap-0.5 break-words pl-5 text-[11.5px] text-slate-600"
        >
          <button
            type="button"
            className="block max-w-full truncate text-left text-slate-500 hover:text-[#155d8d] hover:underline"
            onClick={() => governance.selectOccurrence(item.occurrence_id)}
          >
            …{parts?.before.slice(-40)}{" "}
            <b className="text-slate-700">{occurrence?.surface}</b>{" "}
            {parts?.after.slice(0, 40)}…
          </button>
          <p className="m-0">
            <b className="text-slate-700">
              {APPLICABILITY[item.applicability.status]}
            </b>
            {item.applicability.reasons.length > 0 && (
              <>: {item.applicability.reasons.join("; ")}</>
            )}
          </p>
          {item.eligibility.reasons.map((reason) => (
            <p key={reason} className="m-0">
              {ELIGIBILITY[item.eligibility.status].label}: {reason}
            </p>
          ))}
          {item.obligations.length > 0 && (
            <ul aria-label="Obligations" className="m-0 list-none p-0">
              {item.obligations.map((o, i) => (
                <li
                  key={i}
                  data-testid="obligation"
                  data-kind={o.kind}
                  data-status={o.status}
                  className="flex gap-1.5"
                >
                  <span
                    className="shrink-0 font-semibold"
                    style={{ color: OBLIGATIONS[o.status].color }}
                  >
                    {o.status}
                  </span>
                  <span className="min-w-0">
                    {o.detail}
                    {o.clause && (
                      <span className="text-slate-400"> · “{o.clause}”</span>
                    )}{" "}
                    <span className="text-slate-400">· {BASIS[o.basis]}</span>
                  </span>
                </li>
              ))}
              {item.assessed === "human_decision" && (
                <li className="text-slate-500">
                  checked on the label a saved human decision keeps
                </li>
              )}
            </ul>
          )}
          {item.conflicts.map((c, i) => (
            <p
              key={i}
              data-testid="conflict"
              data-kind={c.kind}
              data-resolution={c.resolution}
              className="m-0"
            >
              <b className="text-slate-700">{c.kind.replace("_", " ")}</b>:{" "}
              {c.detail} · <i>{RESOLUTION[c.resolution]}</i>
            </p>
          ))}
          {item.evidence.items
            .filter((e) => e.kind !== "context")
            .map((e, i) => (
              <p
                key={i}
                data-testid="evidence-item"
                data-kind={e.kind}
                data-stance={e.stance}
                className="m-0"
              >
                <span
                  className={
                    e.stance === "contradicts"
                      ? "font-semibold text-[#b42318]"
                      : "text-slate-500"
                  }
                >
                  {e.stance}
                </span>{" "}
                · {e.source}: {e.detail}
              </p>
            ))}
          {item.contextual && (
            <p data-testid="assessment-contextual" data-status={item.contextual.status} data-selection={item.contextual.selection} className="m-0">
              <b className="text-slate-700">In context</b>: {item.contextual.status.replaceAll("_", " ")}
              {item.contextual.meaning ? ` — ${item.contextual.meaning}` : ""}
              {item.contextual.evidence.length > 0 && <> · <i>“{item.contextual.evidence[0]}”</i></>}
              {item.contextual.selection !== "not_run" && <> · target: {item.contextual.selection.replaceAll("_", " ")}{item.contextual.selected ? ` ${item.contextual.selected}` : ""}
                {item.contextual.selection_reason ? ` (${item.contextual.selection_reason})` : ""} among {item.contextual.candidates.length} verified candidate{item.contextual.candidates.length === 1 ? "" : "s"}
                {item.contextual.candidates.length > 0 && ` (${item.contextual.candidates.map((c) => `${c.label} ${c.id}`).slice(0, 6).join(", ")}${item.contextual.candidates.length > 6 ? ", …" : ""})`}</>}
              {item.contextual.unverified_evidence > 0 && <span className="text-[#8a4b0a]"> · {item.contextual.unverified_evidence} quotation(s) not in the source were dropped</span>}
              <span className="text-slate-400"> · {item.contextual.model}, model-supported, not verified</span>
            </p>
          )}
          {item.applicability.status !== "out_of_scope" && (
            <p data-testid="semantic" className="m-0 italic text-slate-500">
              {item.semantic.note}
            </p>
          )}
        </div>
      </details>
    </li>
  );
}

/** The compiled proposal's assessment: eligibility against obligations, precedence, then the occurrences. */
function CompilationResult({ compilation }: { compilation: Compilation }) {
  const governance = useGovernance()!;
  const [cell, setCell] = useState<{
    eligibility: EligibilityStatus;
    obligations: Assessment["obligations_status"];
  } | null>(null);
  const [all, setAll] = useState(false);
  const { summary } = compilation;
  const rows = ELIGIBILITY_ORDER.filter(
    (status) => summary.by_eligibility[status],
  );
  const columns = OBLIGATION_ORDER.filter((c) =>
    rows.some((r) => summary.by_eligibility[r]?.[c]),
  );
  // What needs a human first: review, then what is held back, then the eligible proposals.
  const order: Record<EligibilityStatus, number> = {
    needs_review: 0,
    not_eligible: 1,
    eligible: 2,
    no_change: 3,
    not_applicable: 4,
  };
  const rank = (a: Assessment) => order[a.eligibility.status];
  const shown = (
    cell
      ? compilation.assessments.filter(
          (a) =>
            a.eligibility.status === cell.eligibility &&
            a.obligations_status === cell.obligations,
        )
      : compilation.assessments.filter(
          (a) => a.applicability.status !== "out_of_scope",
        )
  )
    .slice()
    .sort((a, b) => rank(a) - rank(b));
  const pick = (
    eligibility: EligibilityStatus,
    obligations: Assessment["obligations_status"],
  ) => {
    const same =
      cell?.eligibility === eligibility && cell.obligations === obligations;
    setCell(same ? null : { eligibility, obligations });
    const ids = compilation.assessments
      .filter(
        (a) =>
          a.eligibility.status === eligibility &&
          a.obligations_status === obligations,
      )
      .map((a) => a.occurrence_id);
    governance.setHighlight(
      same
        ? null
        : {
            label: `${ELIGIBILITY[eligibility].label.toLowerCase()} · ${OBLIGATIONS[obligations].label.toLowerCase()} (compiled convention)`,
            ids,
          },
    );
  };
  const count = (status: EligibilityStatus) => summary.eligibility[status] ?? 0;
  return (
    <div
      data-testid="compilation-result"
      className="mt-2 min-w-0 break-words rounded-md bg-slate-50 px-2 py-1.5 text-[12px]"
    >
      <p className="m-0 text-slate-700">
        <b className="tabular-nums">{summary.applicability.in_scope ?? 0}</b> in
        scope
        {summary.applicability.indeterminate ? (
          <>
            {" "}
            ·{" "}
            <b className="tabular-nums">
              {summary.applicability.indeterminate}
            </b>{" "}
            indeterminate
          </>
        ) : null}{" "}
        · <b className="tabular-nums">{summary.proposed_changes}</b> eligible
        proposals
        {summary.retrieved > 0 && (
          <> ({summary.retrieved} retrieved beyond the linkers' candidates)</>
        )}{" "}
        · <b className="tabular-nums">{count("needs_review")}</b> need review ·{" "}
        <b className="tabular-nums">{count("not_eligible")}</b> not eligible ·{" "}
        <b className="tabular-nums">{count("no_change")}</b> no change
      </p>
      <p className={cx("m-0", ui.meta, "text-[11px]")}>
        Compiled against {compilation.kg_source} · interpretation v
        {compilation.interpretation_version} · obligations checked on each
        entity's own statements
      </p>
      {compilation.contextual && <p data-testid="compilation-contextual" data-status={compilation.contextual.status} className={cx("m-0", ui.meta, "text-[11px]")}>
        {compilation.contextual.status === "run"
          ? `Contextual inference (${compilation.contextual.model}): ${summary.contextual?.assessed ?? 0} read in context · ${summary.contextual?.applies ?? 0} apply · ${summary.contextual?.does_not_apply ?? 0} do not apply · ${summary.contextual?.uncertain ?? 0} uncertain · ${summary.contextual?.selected ?? 0} targets selected among verified candidates · ${summary.contextual?.abstained ?? 0} abstained · ${compilation.contextual.calls} calls, ${compilation.contextual.cached} reused`
          : `Contextual inference not run: ${compilation.contextual.reason}`}
        {(compilation.contextual.kg_gaps ?? []).length > 0 && ` · ${compilation.contextual.kg_gaps!.length} occurrence(s) had an unrecorded Wikidata answer (reported, not guessed)`}
      </p>}
      {summary.proposed_changes === 0 && (summary.why_no_repairs ?? []).length > 0 && <div className="mt-1">
        <WhyNoRepairs reasons={summary.why_no_repairs!} inScope={summary.applicability.in_scope ?? 0}
          onHighlight={(label, ids) => governance.setHighlight({ label: `${label} (compiled convention)`, ids })}
          next="Next: challenge an occurrence in View 4, or revise the convention above." />
      </div>}
      <p
        data-testid="precedence"
        data-preserved={compilation.precedence.preserved}
        className={cx(
          "m-0 mt-0.5 text-[11.5px]",
          compilation.precedence.preserved
            ? "text-slate-600"
            : "font-semibold text-[#b42318]",
        )}
      >
        {compilation.precedence.preserved
          ? "Saved human decisions prevail: in the preview, only the eligible proposals change; every other outcome equals the saved plan."
          : `Precedence check failed: ${compilation.precedence.changed_outside_proposal.join(", ")} would change outside the eligible proposals.`}
      </p>
      <p
        data-testid="semantic-caveat"
        className="m-0 mt-0.5 text-[11.5px] italic text-slate-600"
      >
        {SEMANTIC_NOTE}
      </p>
      {compilation.stale.map((reason) => (
        <p
          key={reason}
          data-testid="compilation-stale"
          className="m-0 mt-0.5 flex items-center gap-1 text-[#8a4b0a]"
        >
          <CircleAlert size={12} aria-hidden="true" />
          {reason}
        </p>
      ))}
      {compilation.entity_checks
        .filter((check) => !check.ok)
        .map((check) => (
          <p
            key={check.id}
            data-testid="entity-mismatch"
            className="m-0 mt-0.5 text-[#b42318]"
          >
            {check.id} is “{check.actual ?? "not found"}” in Wikidata, not “
            {check.claimed}”
          </p>
        ))}
      <table
        data-testid="eligibility-table"
        className="mt-1.5 border-collapse text-[11.5px]"
      >
        <thead>
          <tr>
            <th className="pr-2 text-left font-normal text-slate-500">
              Eligibility
            </th>
            {columns.map((c) => (
              <th
                key={c}
                title={OBLIGATIONS[c].meaning}
                className="px-1.5 text-right font-semibold"
                style={{ color: OBLIGATIONS[c].color }}
              >
                {OBLIGATIONS[c].label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((status) => (
            <tr key={status}>
              <td
                className="pr-2"
                title={ELIGIBILITY[status].meaning}
                style={{ color: ELIGIBILITY[status].color }}
              >
                {ELIGIBILITY[status].label}
              </td>
              {columns.map((c) => {
                const n = summary.by_eligibility[status]?.[c] ?? 0;
                const on =
                  cell?.eligibility === status && cell.obligations === c;
                return (
                  <td key={c} className="px-0.5 text-right">
                    {n > 0 && (
                      <button
                        type="button"
                        data-testid={`eligibility-${status}-${c}`}
                        aria-pressed={on}
                        onClick={() => pick(status, c)}
                        className={cx(
                          "rounded px-1.5 tabular-nums",
                          ui.focus,
                          on ? "bg-slate-800 text-white" : "hover:bg-white",
                        )}
                      >
                        {n}
                      </button>
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <ul aria-label="Assessed occurrences" className="m-0 mt-1 list-none p-0">
        {(all ? shown : shown.slice(0, LIST)).map((item) => (
          <AssessmentRow key={item.occurrence_id} item={item} />
        ))}
      </ul>
      {shown.length > LIST && (
        <button
          type="button"
          className={quietInterpretationPanel}
          onClick={() => setAll(!all)}
        >
          {all ? `Show the first ${LIST}` : `Show all ${shown.length}`}
        </button>
      )}
      <p className={cx("m-0 mt-1", ui.meta, "text-[11px]")}>
        Nothing is saved or applied; approving and executing a plan is not
        available yet.
      </p>
    </div>
  );
}

/**
 * View 3 A, under an authorized convention: the structured interpretation (proposed by the compiler
 * agent or written by the reviewer), its approval, and Compile & verify, which resolves targets in
 * Wikidata, previews the planner's consequences and verifies them. Approving a convention never
 * approves an interpretation; nothing here saves a decision or changes an annotation.
 */
/** One line on what the contextual stage did (counts from the backend), or why it did not run, with the one action. */
function ContextualStatus({ run, summary, available, busy, onRun }: {
  run: ContextualRun | null; summary: Compilation["summary"]; available: boolean; busy: boolean; onRun: () => void;
}) {
  const counts = summary.contextual ?? {};
  if (run?.status === "run") {
    const parts = [counts.applies ? `${counts.applies} apply` : "", counts.does_not_apply ? `${counts.does_not_apply} do not apply` : "", counts.uncertain ? `${counts.uncertain} uncertain` : ""].filter(Boolean);
    return <span data-testid="contextual-status" data-status="run" className="text-[12px] text-slate-600" title={`Each in-scope occurrence was read in its own context by ${run.model} (${run.calls} call${run.calls === 1 ? "" : "s"}, ${run.cached} reused). Model-supported evidence for the planner, never verification.`}>
      · read in context: {parts.join(", ") || `${counts.assessed ?? 0} assessed`}{counts.abstained ? `, ${counts.abstained} abstained` : ""}</span>;
  }
  return <span data-testid="contextual-status" data-status={run?.status ?? "none"} className="inline-flex items-center gap-1.5 text-[12px] text-slate-500" title={run?.reason}>
    · not read in context{run?.status === "unavailable" ? `: ${run.reason}` : ""}
    {available && <button type="button" data-testid="read-in-context" className={quietInterpretationPanel} disabled={busy} onClick={onRun}
      title="Recompute with each in-scope occurrence read in its own context (an explicit call to the configured model). Writes no decision.">Read in context</button>}
  </span>;
}


export function InterpretationPanel({ convention, footer }: { convention: Convention; footer?: ReactNode }) {
  const governance = useGovernance()!;
  const client = useQueryClient();
  const key = [...governanceKey(governance.caseId), "interpretations", convention.id];
  const compiler = useQuery({ queryKey: ["reference-plan", "compiler", governance.caseId], queryFn: () => referencePlanApi.compilerStatus(governance.caseId), staleTime: Infinity });
  // Contextual inference (each in-scope occurrence read in its own context) runs with the compile when a provider
  // is configured and the dataset's licensing allows; otherwise the deterministic pipeline alone.
  const contextualOn = Boolean(compiler.data?.contextual?.available);
  const list = useQuery({ queryKey: key, queryFn: () => referencePlanApi.interpretations(convention.id) });
  const items = list.data ?? [];
  const current = [...items].reverse().find((item) => item.status !== "rejected") ?? items[items.length - 1] ?? null;
  const compilationKey = [...governanceKey(governance.caseId), "compilation", current?.id ?? "", current?.version ?? 0];
  const compilation = useQuery({ queryKey: compilationKey, queryFn: () => referencePlanApi.latestCompilation(current!.id), enabled: Boolean(current) });
  // Publish the compiled proposal to View 4: when none is shown, or to refresh the one shown.
  const { compiled, setCompiled } = governance;
  useEffect(() => {
    const data = compilation.data;
    if (data && (!compiled || compiled.interpretation_id === data.interpretation_id) && compiled?.id !== data.id) setCompiled(data);
  }, [compilation.data, compiled, setCompiled]);
  const [editing, setEditing] = useState<string | null>(null);
  const [error, setError] = useState("");
  const done = () => { setError(""); void client.invalidateQueries({ queryKey: key }); };
  const fail = (failure: unknown) => setError(failure instanceof Error ? failure.message : String(failure));
  const act = useMutation({
    mutationFn: (run: () => Promise<unknown>) => run(),
    onSuccess: () => { setEditing(null); done(); },
    onError: fail,
  });
  const publish = (result: Compilation) => {
    client.setQueryData([...governanceKey(governance.caseId), "compilation", result.interpretation_id, result.interpretation_version], result);
    setCompiled(result);
  };
  const compile = useMutation({
    mutationFn: (id: string) => (contextualOn ? referencePlanApi.compile(id, true) : referencePlanApi.compile(id)),
    onSuccess: (result) => { setError(""); publish(result); },
    onError: fail,
  });
  // Approving is the reviewer's explicit step; compiling the approved version (KG checks, contextual
  // inference when available, the planner's proposal) follows so View 4 shows its repairs. It saves no
  // decision and changes no annotation.
  const approve = useMutation({
    mutationFn: async (interpretation: Interpretation) => {
      await referencePlanApi.approveInterpretation(interpretation.id, { expected_version: interpretation.version, reason: "matches my intent" });
      return contextualOn ? referencePlanApi.compile(interpretation.id, true) : referencePlanApi.compile(interpretation.id);
    },
    onSuccess: (result) => { publish(result); done(); },
    onError: (failure) => { fail(failure); void client.invalidateQueries({ queryKey: key }); },
  });
  const saveEdit = () => {
    let body: InterpretationBody;
    try { body = JSON.parse(editing ?? ""); } catch (parse) { setError(`Not valid JSON: ${String(parse)}`); return; }
    act.mutate(() => current && editing !== null && current.status !== "rejected"
      ? referencePlanApi.reviseInterpretation(current.id, { expected_version: current.version, body, reason: "edited by reviewer" })
      : referencePlanApi.writeInterpretation(convention.id, body));
  };
  const surface = governance.caseData?.occurrences[0]?.surface ?? "";
  const state = current ? INTERPRETATION_STATE[current.state] : null;
  const live = current && current.state !== "stale" && current.status !== "rejected";
  const busy = act.isPending || compile.isPending || approve.isPending;
  const eligible = compilation.data?.summary.eligibility.eligible ?? 0;
  return (
    <div data-testid={`interpretation-${convention.id}`} className="grid min-w-0 gap-1.5">
      {/* The reading's lifecycle state is carried by the status line below; this label is for assistive technology. */}
      {state && <span title={state.meaning} data-testid="interpretation-state" data-state={current!.state} className="sr-only">{state.label}</span>}
      {!current && editing === null && (
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" data-testid="propose-interpretation" className={primaryInterpretationPanel} disabled={!compiler.data?.available || act.isPending}
            title={compiler.data?.available ? `Asks ${compiler.data.model}; its answer is stored as a proposal for you to approve` : compiler.data?.reason}
            onClick={() => act.mutate(() => referencePlanApi.proposeInterpretation(convention.id))}>
            <Bot size={12} aria-hidden="true" className="mr-1 inline" />{act.isPending ? "Interpreting…" : "Ask the AI for a reading"}
          </button>
          <button type="button" data-testid="write-interpretation" className={quietInterpretationPanel} onClick={() => setEditing(JSON.stringify(skeleton(surface), null, 2))}>Write it myself</button>
          {compiler.data && !compiler.data.available && <span className={cx(ui.meta, "text-[11px]")}>{compiler.data.reason}</span>}
        </div>
      )}
      {current && editing === null && (
        <>
          <Reading body={current.body} interpretation={current} />
          {(current.proposed_by.unsupported ?? []).length > 0 && current.status !== "rejected" && <Ungrounded issues={current.proposed_by.unsupported!} busy={act.isPending}
            onRevise={() => act.mutate(() => referencePlanApi.proposeInterpretation(convention.id))} />}
          {current.stale_reason && <p data-testid="interpretation-stale" className="m-0 text-[12px] text-[#8a4b0a]">{current.stale_reason}</p>}
          <div data-testid="interpretation-next" className="flex flex-wrap items-center gap-x-2.5 gap-y-1 pt-0.5">
            {current.state === "proposed" && <>
              <button type="button" data-testid="approve-interpretation" className={primaryInterpretationPanel} disabled={busy}
                title="Approve this exact reading; the planner then proposes repairs under it. It saves no decision and applies nothing."
                onClick={() => approve.mutate(current)}>{approve.isPending ? "Approving…" : "Approve this reading"}</button>
              <span className={cx(ui.meta, "text-[11.5px]")}>if it matches your intent</span>
            </>}
            {current.state === "approved" && compilation.data && <span data-testid="interpretation-live" className="inline-flex items-center gap-1 text-[12px] text-[#0f6b5f]">
              <Check size={13} aria-hidden="true" />Approved · {eligible} repair{eligible === 1 ? "" : "s"} proposed in View 4</span>}
            {current.state === "approved" && compilation.data && <ContextualStatus run={compilation.data.contextual ?? null} summary={compilation.data.summary}
              available={contextualOn} busy={busy} onRun={() => compile.mutate(current.id)} />}
            {live && (current.state !== "proposed") && !compilation.data && (
              <button type="button" data-testid="compile-interpretation" className={compilation.data ? quietInterpretationPanel : primaryInterpretationPanel} disabled={busy}
                title={`Resolve targets in Wikidata${contextualOn ? ", read each occurrence in context" : ""} and compute the planner's proposal. Writes no decision and changes no annotation.`}
                onClick={() => compile.mutate(current.id)}>{compile.isPending ? "Computing…" : compilation.data ? "Recompute" : "Show its repairs"}</button>
            )}
            {(current.state === "stale" || current.status === "rejected") && (
              <button type="button" data-testid="propose-interpretation" className={quietInterpretationPanel} disabled={!compiler.data?.available || act.isPending} title={compiler.data?.reason}
                onClick={() => act.mutate(() => referencePlanApi.proposeInterpretation(convention.id))}>Ask the AI again</button>
            )}
          </div>
          <details data-testid="interpretation-details" className="group">
            <Summary className="!py-0.5 text-[11.5px] !font-normal text-slate-500">Details</Summary>
            <div className="grid gap-1.5 pt-1">
              <Reading body={current.body} interpretation={current} testId="reading-full" full />
              <p className={cx("m-0", ui.meta, "text-[11.5px]")}>
                v{current.version} · {current.proposed_by.kind === "agent" ? `proposed by ${current.proposed_by.model}` : current.proposed_by.edited_from === "agent" ? "the AI's proposal, edited by you" : "written by you"} · reads convention v{current.convention_version}
              </p>
              {(current.examples ?? []).length > 0 && <Examples interpretation={current} />}
              <div className="flex flex-wrap items-center gap-2">
                {current.status !== "rejected"
                  ? <button type="button" data-testid="edit-interpretation" className={quietInterpretationPanel} onClick={() => setEditing(JSON.stringify(current.body, null, 2))}>Edit</button>
                  : <button type="button" data-testid="write-interpretation" className={quietInterpretationPanel} onClick={() => setEditing(JSON.stringify(current.body, null, 2))}>Write a new one</button>}
                {current.status !== "rejected" && <button type="button" data-testid="reject-interpretation" className={quietInterpretationPanel} disabled={busy}
                  onClick={() => act.mutate(() => referencePlanApi.rejectInterpretation(current.id, { expected_version: current.version, reason: "does not match my intent" }))}>Reject</button>}
                <button type="button" aria-label={`Undo last change to ${current.id}`} className={quietInterpretationPanel} disabled={current.version < 2 || act.isPending}
                  onClick={() => act.mutate(() => referencePlanApi.revertInterpretation(current.id, { expected_version: current.version, reason: "undo" }))}>Undo</button>
                {live && current.state !== "proposed" && compilation.data && <button type="button" data-testid="compile-interpretation" className={quietInterpretationPanel} disabled={busy}
                  title="Resolve targets in Wikidata and compute the planner's proposal again. Writes no decision and changes no annotation."
                  onClick={() => compile.mutate(current.id)}>{compile.isPending ? "Computing…" : "Recompute"}</button>}
              </div>
              {footer}
              {compilation.data && <CompilationResult compilation={compilation.data} />}
            </div>
          </details>
        </>
      )}
      {editing !== null && (
        <div data-testid="interpretation-editor">
          <textarea aria-label="Interpretation (JSON)" rows={12} value={editing} onChange={(event) => setEditing(event.target.value)} spellCheck={false}
            className="w-full rounded-md border border-slate-300 bg-white p-1.5 font-mono text-[11px] focus:border-[#176ca6] focus:outline-none" />
          <p className={cx("m-0", ui.meta, "text-[11px]")}>Saved as a new version proposed by you; it must be approved before it carries your authority.</p>
          <div className="mt-1 flex justify-end gap-2">
            <button type="button" className={quietInterpretationPanel} onClick={() => { setEditing(null); setError(""); }}>Cancel</button>
            <button type="button" data-testid="save-interpretation" className={primaryInterpretationPanel} disabled={act.isPending} onClick={saveEdit}>Save as proposal</button>
          </div>
        </div>
      )}
      {error && <p role="alert" data-testid="interpretation-error" className="m-0 text-[12px] text-[#b42318]">{error}</p>}
      {/* Before a reading exists (or while one is edited), the convention's own details sit in the same restrained disclosure. */}
      {footer && !(current && editing === null) && <details className="group">
        <Summary className="!py-0.5 text-[11.5px] !font-normal text-slate-500">Details</Summary>
        <div className="pt-1">{footer}</div>
      </details>}
    </div>
  );
}

// ── RefinementReview.tsx ──────────────────────────────────────────────────────────────────────
const primaryRefinementReview = cx(
  "rounded-md bg-[#1f5fb0] px-2.5 py-1 text-[12px] font-semibold text-white hover:bg-[#184f94] disabled:cursor-not-allowed disabled:bg-slate-200 disabled:text-slate-500",
  ui.focus,
);
const quietRefinementReview =
  "inline-flex items-center px-0.5 text-[12px] text-[#155d8d] hover:underline disabled:text-slate-300";

/**
 * View 3, when View 4 hands over a refinement: the challenge's provenance, the exact structured
 * change, the predicted impact from the non-destructive preview, and the one explicit step that
 * makes it active. An interpretation refinement becomes a new interpretation version (proposed by
 * the reviewer, answering the challenge) that is then approved and recompiled; a decision
 * refinement becomes saved, versioned decisions. Nothing is applied to annotations.
 */
export function RefinementReview() {
  const governance = useGovernance();
  const client = useQueryClient();
  const [busy, setBusy] = useState(false);
  const [step, setStep] = useState("");
  const [error, setError] = useState("");
  // The challenge whose additionally affected occurrences the reviewer has acknowledged.
  const [acknowledged, setAcknowledged] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const refinement = governance?.refinement;
  const box = useRef<HTMLElement>(null);
  const handed = refinement?.review ? refinement.challenge.id : null;
  // Bring the review to the top of View 3's own scroll area (never the page: scrollIntoView would move every ancestor).
  useEffect(() => { if (handed) { const scroller = box.current?.closest<HTMLElement>(".overflow-auto"); if (scroller) scroller.scrollTop = 0; } }, [handed]);
  const conventionId = refinement?.challenge.convention_id ?? "";
  // The reading the challenge was raised on: the original, unchanged until an authorization.
  const readings = useQuery({ queryKey: [...governanceKey(governance?.caseId ?? ""), "interpretations", conventionId], queryFn: () => referencePlanApi.interpretations(conventionId), enabled: Boolean(handed) });
  if (!governance || !refinement?.review) return null;
  const { challenge, action, preview } = refinement;
  const body = action.body;
  const convention = governance.conventions.find((item) => item.id === challenge.convention_id);
  const original = readings.data?.find((item) => item.id === challenge.interpretation_id);
  // What the preview changes beyond the challenged occurrences (e.g. a restriction's wider reach).
  const beyond = (preview.diffs ?? []).filter((diff) => !challenge.occurrence_ids.includes(diff.occurrence_id));
  const needsAck = beyond.length > 0 && acknowledged !== challenge.id;
  const occurrenceOf = (id: string) => governance.caseData?.occurrences.find((o) => o.id === id);
  const surfaceOf = (id: string) => occurrenceOf(id)?.surface ?? id;
  const refresh = () => client.invalidateQueries({ queryKey: governanceKey(governance.caseId) });
  const why = reason.trim();
  const authorize = async () => {
    setBusy(true); setError("");
    try {
      if (body) {
        setStep("Saving the refined reading as a new version…");
        const current = (await referencePlanApi.interpretations(challenge.convention_id)).find((item) => item.id === challenge.interpretation_id);
        if (!current) throw new Error("The interpretation no longer exists");
        const revised = await referencePlanApi.reviseInterpretation(current.id, { expected_version: current.version, body, reason: `${why} (refinement from challenge ${challenge.id})`, challenge_ids: [challenge.id], suggestion_id: action.suggestion_id ?? null });
        setStep("Approving it…");
        await referencePlanApi.approveInterpretation(revised.id, { expected_version: revised.version, reason: `${why} (authorized refinement, challenge ${challenge.id})` });
      } else {
        setStep("Saving the decisions…");
        const saved = [];
        for (const draft of action.decisions ?? []) saved.push(await referencePlanApi.createDecision(governance.caseId, { ...draft, rationale: `${draft.rationale} · ${why}` }));
        await referencePlanApi.resolveChallenge(challenge.id, { expected_version: challenge.version, status: "authorized", reference: `decision ${saved.map((d) => d.id).join(", ")}` });
      }
      setStep("Recomputing the repairs…");
      // The same pipeline the refinement was previewed on: contextual when the baseline was read in context.
      const compiled = governance.compiled?.contextual?.status === "run"
        ? await referencePlanApi.compile(challenge.interpretation_id, true) : await referencePlanApi.compile(challenge.interpretation_id);
      governance.setCompiled(compiled);
      governance.setRefinement(null);
      await refresh();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : String(failure));
      await refresh();
    } finally {
      setBusy(false); setStep("");
    }
  };
  const withdraw = async () => {
    try { await referencePlanApi.resolveChallenge(challenge.id, { expected_version: challenge.version, status: "withdrawn", reference: "withdrawn in View 3" }); } catch { /* already resolved */ }
    governance.setRefinement(null);
  };
  const added = body ? {
    exceptions: new Set((body.exceptions ?? []).filter((e) => e.origin === `challenge ${challenge.id}`).map((e) => e.occurrence_id)),
    restrictions: new Set(body.outside_scope.flatMap((p, i) => (p.origin === `challenge ${challenge.id}` ? [i] : []))),
  } : undefined;
  const words = (status: string) => status.replace("_", " ");
  const heading = "m-0 text-[11px] font-semibold uppercase tracking-[0.08em] text-slate-500";
  const first = occurrenceOf(challenge.occurrence_ids[0]);
  // The proposed change in words: each addition this refinement makes to the reading.
  const changeLines = body ? [
    ...body.outside_scope.filter((_, i) => added?.restrictions.has(i)).map((p) => `Not when ${conditionPhrase(p)}`),
    ...(body.semantic_requirements ?? []).filter((r) => r.origin === `challenge ${challenge.id}`).map((r) => `In context: ${r.text}`),
    ...(body.exceptions ?? []).filter((e) => added?.exceptions.has(e.occurrence_id)).map((e) => `Exception: “${surfaceOf(e.occurrence_id)}” (this occurrence only)`),
  ] : (action.decisions ?? []).map((d) => describeDecision(d));
  // The impact in one line, from the backend's diffs: repair changes and scope-only changes kept apart.
  const kinds = new Map<string, number>();
  for (const diff of preview.diffs ?? []) { const kind = changeKind(diff); kinds.set(kind, (kinds.get(kind) ?? 0) + 1); }
  const repairs = (kinds.get("leaves") ?? 0) + (kinds.get("enters") ?? 0) + (kinds.get("retargeted") ?? 0);
  const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;
  const impact = [
    kinds.get("leaves") ? plural(kinds.get("leaves")!, "repair prevented", "repairs prevented") : "",
    kinds.get("enters") ? plural(kinds.get("enters")!, "new repair", "new repairs") : "",
    kinds.get("retargeted") ? `${kinds.get("retargeted")} repaired differently` : "",
    kinds.get("unscoped") ? `${kinds.get("unscoped")} ${repairs ? "more " : ""}outside scope${repairs ? "" : ", no repair changes"}` : "",
    kinds.get("status") ? plural(kinds.get("status")!, "status change only", "status changes only") : "",
  ].filter(Boolean);
  return (
    <section ref={box} data-testid="refinement-review" aria-label="Review the refinement" className="grid gap-3">
      {/* What changes: the original intent and the one proposed change. */}
      <div data-testid="original-intent" className="grid gap-0.5">
        <div className="flex items-baseline gap-2"><p className={heading}>Your convention</p>
          <span className="ml-auto rounded-full bg-amber-50 px-2 py-px text-[11px] font-semibold text-[#8a4b0a]">Not authorized yet</span></div>
        {convention && <p className="m-0 text-[13px] leading-snug text-slate-700">“{convention.statement}”</p>}
      </div>
      <div data-testid="refinement-change" className="grid gap-1 rounded-xl border border-slate-200 bg-white px-3 py-2.5">
        <p className={heading}>Proposed change</p>
        {changeLines.length > 0
          ? changeLines.map((text) => <p key={text} className="m-0 justify-self-start rounded bg-emerald-50 px-1.5 text-[13.5px] font-semibold text-emerald-900 ring-1 ring-emerald-200">+ {text}</p>)
          : <p className="m-0 text-[13px] font-semibold text-slate-900">{action.description}</p>}
        {refinement.option.distinction && <p data-testid="refinement-distinction" title={refinement.option.distinction} className="m-0 line-clamp-2 text-[12.5px] text-slate-700"><span className="text-slate-500">Why: </span>{refinement.option.distinction}</p>}
        {refinement.option.constraints && <p data-testid="refinement-constraints" data-supported={refinement.option.constraints.supported} className={cx("m-0 text-[12px]", refinement.option.constraints.supported ? "text-[#0f6b5f]" : "text-[#8a4b0a]")}>
          {refinement.option.constraints.supported
            ? `Addresses the counterexample${refinement.option.constraints.positives.length ? ` · keeps your ${refinement.option.constraints.positives.length} accepted example${refinement.option.constraints.positives.length === 1 ? "" : "s"}` : ""} · grounded and executable (model-proposed, your authorization decides)`
            : `Not supported by the check: ${refinement.option.constraints.reasons.join("; ")}`}</p>}
        {/* A suggested condition is shared context, not a reason: said before it can be authorized. */}
        {refinement.option.basis && refinement.option.predicate && <p data-testid="refinement-basis" data-basis={refinement.option.basis} className="m-0 text-[12px] text-[#8a4b0a]">
          {CONDITION_BASIS[refinement.option.basis].short[0].toUpperCase() + CONDITION_BASIS[refinement.option.basis].short.slice(1)}: authorize it only if it is why the repair is wrong.</p>}
        <p data-testid="refinement-why" className="m-0 line-clamp-2 text-[12px] text-slate-600">
          You challenged “{challenge.occurrence_ids.map((id) => surfaceOf(id)).join("”, “")}” in View 4{challenge.feedback && <> (“{challenge.feedback}”)</>}{first && <>: <span className="font-serif italic">…{contextParts(first).before.slice(-60)} <b className="not-italic text-slate-900">{first.surface}</b> {contextParts(first).after.slice(0, 50)}…</span></>}</p>
      </div>
      {/* Why it matters: the planner's exact preview, with scope-only changes never counted as repairs. */}
      <div data-testid="refinement-impact" className="grid gap-1.5">
        {preview.complete && preview.summary ? <p data-testid="refinement-preview" data-complete="true" className="m-0 text-[13px] text-slate-800">
          {impact.length ? impact.join(" · ") : "No annotation changes"}
          {(preview.partition?.unresolved.length ?? 0) > 0 && <span className="text-[#b45309]"> · {preview.partition!.unresolved.length} unresolved or in conflict</span>}
          {beyond.length > 0 && <span className="text-slate-500"> · {beyond.length} of them you did not challenge</span>}
          {!preview.summary.precedence_preserved && <b className="text-[#b42318]"> · precedence check failed</b>}
        </p> : <p data-testid="refinement-preview" data-complete="false" className="m-0 text-[12.5px] text-[#8a4b0a]">Preview not available: {preview.reason}</p>}
        {beyond.length > 0 && <div data-testid="refinement-beyond" className="grid gap-1">
          <details className="group text-[12px]">
            <summary className="cursor-pointer text-[12px] font-medium text-[#155d8d]">Show the {beyond.length} other occurrence{beyond.length === 1 ? "" : "s"}</summary>
            <ul className="m-0 mt-1 grid max-h-[8.5rem] list-none gap-0.5 overflow-auto p-0 text-[12px] text-slate-700">
              {beyond.map((diff) => <li key={diff.occurrence_id} className="min-w-0 truncate" title={diff.because.join("; ")}>
                <button type="button" className="text-left hover:underline" onClick={() => governance.selectOccurrence(diff.occurrence_id)}>{surfaceOf(diff.occurrence_id)} ({diff.occurrence_id}): {words(diff.before.eligibility)} → {words(diff.after.eligibility)}</button>
              </li>)}
            </ul>
          </details>
          <label className="flex items-center gap-1.5 text-[12.5px] text-slate-800">
            <input type="checkbox" data-testid="acknowledge-beyond" checked={acknowledged === challenge.id} onChange={(event) => setAcknowledged(event.target.checked ? challenge.id : null)} />
            I reviewed the {beyond.length} other occurrence{beyond.length === 1 ? "" : "s"} this changes
          </label>
        </div>}
      </div>
      {/* What to do next: one explicit authorization, with a reason. */}
      <div data-testid="refinement-authorize" className="grid gap-1.5 border-t border-slate-200 pt-2.5">
        <input aria-label="Why you authorize this refinement" data-testid="authorization-reason" value={reason} onChange={(event) => setReason(event.target.value)}
          placeholder="Why you authorize it (required)" className="w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-[13px] focus:border-[#176ca6] focus:outline-none" />
        <div className="flex flex-wrap items-center gap-3">
          <button type="button" data-testid="authorize-refinement" className={primaryRefinementReview} disabled={busy || !preview.complete || needsAck || !why}
            title={needsAck ? "Acknowledge the occurrences it also changes first" : !why ? "Give a reason" : undefined} onClick={authorize}>
            {busy ? step || "Authorizing…" : "Authorize refinement"}
          </button>
          <button type="button" data-testid="back-to-view4" className={quietRefinementReview} disabled={busy} onClick={() => governance.setRefinement({ ...refinement, review: false })}>Back to View 4</button>
          <button type="button" data-testid="withdraw-refinement" className={cx(quietRefinementReview, "ml-auto text-slate-500")} disabled={busy} onClick={withdraw}>Withdraw</button>
        </div>
        {error && <p role="alert" className="m-0 text-[12px] text-[#b42318]">{error}</p>}
      </div>
      <details data-testid="refinement-details" className="group">
        <Summary className="!py-0.5 text-[11.5px] !font-normal text-slate-500">Details</Summary>
        <div className="grid gap-2 pt-1 text-[12px]">
          <div className="grid gap-1"><p className={heading}>Refined reading</p>
            {body ? <Reading body={body} added={added} testId="refined-reading" full /> : <ul className="m-0 list-disc pl-4 text-[12.5px] text-slate-700">{action.decisions?.map((d, i) => <li key={i}>{describeDecision(d)} <span className="text-slate-500">(a reviewer's decision, saved to the ledger)</span></li>)}</ul>}</div>
          <div data-testid="original-convention" className="grid gap-1"><p className={heading}>Original reading · v{challenge.baseline.interpretation_version}, unchanged until you authorize</p>
            {original ? <Reading body={original.body} interpretation={original} testId="original-reading" full /> : <p className={ui.meta}>Loading the reading…</p>}</div>
          {refinement.option.basis && refinement.option.predicate && <p className="m-0 text-slate-600">The condition “{conditionPhrase(refinement.option.predicate)}” is {CONDITION_BASIS[refinement.option.basis].label} the challenged occurrence shares, suggested from context, not from meaning. {CONDITION_BASIS[refinement.option.basis].caution}</p>}
          {preview.summary && <p className="m-0 text-slate-600">Eligible repairs {preview.summary.proposals_before} → {preview.summary.proposals_after} · challenge {challenge.id} · compilation {challenge.baseline.compilation_id}</p>}
          <p className="m-0 text-slate-500">{body ? "Authorizing saves the refined reading as a new version, approves it and recomputes the repairs." : "Authorizing saves these decisions (versioned; undo and retract stay available) and recomputes; a saved human decision prevails."} Nothing is applied to annotations.</p>
        </div>
      </details>
    </section>
  );
}

// ── AuthorityDecisionPanel.tsx ────────────────────────────────────────────────────────────────
const fieldAuthorityDecisionPanel =
  "w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-[13.5px] font-normal focus:border-[#176ca6] focus:outline-none";
const chip = (active: boolean) =>
  cx(
    "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[12.5px]",
    ui.focus,
    active
      ? "border-[#1f5fb0] bg-[#e8f1fa] font-semibold text-[#123f73]"
      : "border-slate-200 bg-white text-slate-700 hover:border-slate-400",
  );
const quietAuthorityDecisionPanel =
  "inline-flex items-center px-0.5 text-[12px] text-[#155d8d] hover:underline disabled:text-slate-300 disabled:no-underline";
const PREVIEW_ROWS = 6;
const SHOWN_CANDIDATES = 5;
/** At most this many entity cards; further entities are under "Other entity". */
const CARDS = 3;
/** A decision reaching at least this many mentions is called out as broad before it is saved. */
const BROAD = 10;
const POLICY_KINDS: KindId[] = [
  "select_reference",
  "nil_policy",
  "forbid_label",
];

/** The planner's five outcomes for a plan, as counts (zeros muted). */
function Counts({ plan, testId }: { plan?: RepairPlan; testId: string }) {
  if (!plan) return null;
  return (
    <span
      data-testid={testId}
      className="inline-flex flex-wrap gap-x-2.5 gap-y-0.5 text-[12px]"
    >
      {OUTCOME_ORDER.map((status) => (
        <span
          key={status}
          data-testid={`${testId}-${status}`}
          data-count={plan.counts[status]}
          title={OUTCOME[status].help}
          className={cx(
            "inline-flex items-center gap-1",
            plan.counts[status]
              ? "font-semibold text-slate-700"
              : "text-slate-400",
          )}
        >
          <span
            className="h-1.5 w-1.5 rounded-full"
            style={{ background: OUTCOME[status].color }}
            aria-hidden="true"
          />
          {OUTCOME[status].label} {plan.counts[status]}
        </span>
      ))}
    </span>
  );
}

function History({ decision }: { decision: ReferenceDecision }) {
  const versions = useQuery({
    queryKey: ["reference-plan", "versions", decision.id, decision.version],
    queryFn: () => referencePlanApi.versions(decision.id),
  });
  return (
    <ol
      data-testid={`decision-history-${decision.id}`}
      className="m-0 mt-0.5 list-none space-y-0.5 p-0 text-[12px] text-slate-500"
    >
      {(versions.data ?? []).map((version) => (
        <li key={version.version}>
          v{version.version} · {version.action} · {version.status} ·{" "}
          {version.actor}: {version.reason}
        </li>
      ))}
    </ol>
  );
}

/** Who supports an entity, as glyphs: a person for a human source, a bot for an AI, a panel's count as pips. */
function Support({
  support,
  names,
  panelSize,
}: {
  support?: TargetSupport;
  names: (source: string) => string;
  panelSize?: number;
}) {
  if (!support?.sources.length && !support?.annotators)
    return <span className="text-slate-400">no source</span>;
  return (
    <span className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
      {support.sources.map((source) => {
        const Icon = source.ai ? Bot : UserRound;
        return (
          <span
            key={source.source}
            data-testid="card-source"
            data-source={source.source}
            className="inline-flex min-w-0 items-center gap-1"
          >
            <Icon
              size={12}
              aria-hidden="true"
              className="shrink-0 text-slate-400"
            />
            <span className="truncate">{names(source.source)}</span>
          </span>
        );
      })}
      {support.annotators > 0 && panelSize && (
        <span
          data-testid="card-annotators"
          className="inline-flex items-center gap-1"
        >
          <UsersRound size={12} aria-hidden="true" className="text-slate-400" />
          <Pips
            n={support.annotators}
            size={panelSize}
            label={`${support.annotators} of ${panelSize} annotators chose it`}
          />
          {support.annotators}/{panelSize}
        </span>
      )}
    </span>
  );
}

/** The evidence is categorical, not a probability: sources are distinct marks and anonymous
 * annotator votes are shown separately. The exact source names remain available on hover. */
function EvidenceFootprint({
  target,
  names,
  panelSize,
}: {
  target: TargetSupport;
  names: (source: string) => string;
  panelSize?: number;
}) {
  const ai = target.sources.filter((source) => source.ai);
  const human = target.sources.filter((source) => !source.ai);
  const detail = target.sources
    .map(
      (source) =>
        `${source.ai ? "AI" : "Human reference"}: ${names(source.source)}`,
    )
    .join(" · ");
  return (
    <div
      className="flex min-h-5 flex-wrap items-center gap-x-2.5 gap-y-1 text-[11.5px] text-slate-600"
      title={detail || undefined}
    >
      {ai.length > 0 && (
        <span
          className="inline-flex items-center gap-1"
          aria-label={`${ai.length} AI source${ai.length === 1 ? "" : "s"} supports this target`}
        >
          <Bot size={13} aria-hidden="true" className="text-[#486a9a]" />
          <span className="font-medium">{ai.length} AI</span>
        </span>
      )}
      {human.length > 0 && (
        <span
          className="inline-flex items-center gap-1"
          aria-label={`${human.length} human reference${human.length === 1 ? "" : "s"} supports this target`}
        >
          <UserRound size={13} aria-hidden="true" className="text-[#3a786a]" />
          <span className="font-medium">
            {human.length} reference{human.length === 1 ? "" : "s"}
          </span>
        </span>
      )}
      {panelSize !== undefined && panelSize > 0 && target.annotators > 0 && (
        <span
          className="inline-flex items-center gap-1"
          aria-label={`${target.annotators} of ${panelSize} annotators selected this target`}
        >
          <Pips
            n={target.annotators}
            size={panelSize}
            label={`${target.annotators} of ${panelSize} annotators selected this target`}
          />
          <span className="tabular-nums">
            {target.annotators}/{panelSize} annotators
          </span>
        </span>
      )}
      {!ai.length && !human.length && !target.annotators && (
        <span className="text-slate-400">
          No supporting source in this case
        </span>
      )}
    </div>
  );
}

/** All visual lengths reflect the number of same-surface occurrences, never model confidence. */
function ReachTrack({
  count,
  total,
  unknown = false,
}: {
  count: number;
  total: number;
  unknown?: boolean;
}) {
  const portion = Math.max(
    0,
    Math.min(100, (100 * count) / Math.max(1, total)),
  );
  return (
    <span
      aria-hidden="true"
      className="block h-1 w-full overflow-hidden rounded-full bg-slate-100"
    >
      {unknown ? (
        <span className="block h-full w-full bg-[repeating-linear-gradient(90deg,#94a3b8_0_3px,transparent_3px_7px)]" />
      ) : (
        <span
          className="block h-full rounded-full bg-[#4e85bc]"
          style={{ width: `${portion}%` }}
        />
      )}
    </span>
  );
}

type Candidate = {
  key: string;
  label: PlanLabel;
  support?: TargetSupport;
  ai?: { source: string; score: number };
  /** Where a target beyond this mention's own sources comes from (sibling mentions, a Wikidata search). */
  origin?: string;
};

/** Further entities (the AI's other candidates, other labels) and a target missing from the KB, searchable. */
function CandidatePicker({
  candidates,
  selected,
  onPick,
  legend,
  names,
  panelSize,
  allowMissing,
  missingDescription,
  onMissing,
  ariaLabel,
  current,
  onSearch,
  searching,
  searchNote,
  lastSearch,
}: {
  candidates: Candidate[];
  selected: string;
  onPick: (key: string) => void;
  legend: Map<string, OverlayTarget>;
  names: (source: string) => string;
  panelSize?: number;
  allowMissing: boolean;
  missingDescription: string;
  onMissing: (text: string) => void;
  ariaLabel: string;
  current?: PlanLabel;
  /** An explicit Wikidata search for a target no source offered (results join the candidates). */
  onSearch?: (query: string) => void;
  searching?: boolean;
  searchNote?: string;
  lastSearch?: { query: string; keys: string[] } | null;
}) {
  // Two entities with the same name (or the current one's name) are told apart by their KB id.
  const nameCounts = new Map<string, number>();
  for (const name of [
    ...candidates.map((item) => entityName(item.label)),
    ...(current ? [entityName(current)] : []),
  ])
    nameCounts.set(name, (nameCounts.get(name) ?? 0) + 1);
  const display = (label: PlanLabel) =>
    (nameCounts.get(entityName(label)) ?? 0) > 1 && label.id
      ? `${entityName(label)} (${label.id})`
      : entityName(label);
  const [query, setQuery] = useState("");
  const [all, setAll] = useState(false);
  const needle = query.trim().toLowerCase();
  const searched =
    lastSearch?.query === needle ? new Set(lastSearch.keys) : null;
  const matching = candidates.filter(
    (item) =>
      !needle ||
      entityName(item.label).toLowerCase().includes(needle) ||
      (item.label.id ?? "").toLowerCase() === needle ||
      Boolean(searched?.has(item.key)),
  );
  const shown = all || needle ? matching : matching.slice(0, SHOWN_CANDIDATES);
  const row = (key: string, body: ReactNode, testId = "candidate-card") => {
    const on = selected === key;
    return (
      <button
        key={key}
        type="button"
        role="radio"
        aria-checked={on}
        data-testid={testId}
        data-key={key}
        onClick={() => onPick(key)}
        className={cx(
          "flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-[13px]",
          ui.focus,
          on
            ? "bg-[#e8f1fa] shadow-[inset_0_0_0_1.5px_#1f5fb0]"
            : "hover:bg-slate-50",
        )}
      >
        {body}
        {on && (
          <Check
            size={14}
            aria-hidden="true"
            className="ml-auto shrink-0 text-[#1f5fb0]"
          />
        )}
      </button>
    );
  };
  return (
    <div
      role="radiogroup"
      aria-label={ariaLabel}
      className="mt-1.5 rounded-lg border border-slate-200 p-1"
    >
      {(candidates.length > SHOWN_CANDIDATES || onSearch) && (
        <label className="mb-1 flex items-center gap-2 rounded-md px-2 py-1 shadow-[inset_0_0_0_1px_#e2e8f0]">
          <Search size={14} className="text-slate-400" aria-hidden="true" />
          <input
            data-testid="candidate-search"
            aria-label="Search candidate entities"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={onSearch ? "Filter, or search Wikidata" : "Search"}
            onKeyDown={(event) => {
              if (
                event.key === "Enter" &&
                onSearch &&
                query.trim().length >= 2
              ) {
                event.preventDefault();
                onSearch(query.trim());
              }
            }}
            className="min-w-0 flex-1 bg-transparent text-[13px] outline-none"
          />
        </label>
      )}
      {shown.map((item) =>
        row(
          item.key,
          <>
            <TargetSwatch target={legend.get(item.key)} size={15} />
            <span
              className="min-w-0 truncate font-medium text-slate-800"
              title={labelText(item.label)}
            >
              {display(item.label)}
            </span>
            <span className="ml-1 min-w-0 truncate text-[12px] text-slate-500">
              {item.origin ? (
                <span data-testid="candidate-origin">{item.origin}</span>
              ) : item.ai ? (
                <span title="The model's own ranking score, not a probability">
                  {names(item.ai.source)} {item.ai.score.toFixed(2)}
                </span>
              ) : (
                <Support
                  support={item.support}
                  names={names}
                  panelSize={panelSize}
                />
              )}
            </span>
          </>,
        ),
      )}
      {!needle && matching.length > SHOWN_CANDIDATES && (
        <button
          type="button"
          data-testid="candidate-more"
          className={cx("px-2 py-1 text-[12.5px]", ui.link)}
          onClick={() => setAll(!all)}
        >
          {all ? "Fewer" : `${matching.length - SHOWN_CANDIDATES} more`}
        </button>
      )}
      {needle && !matching.length && (
        <p className={cx("m-0 px-2 py-1", ui.meta)}>
          No candidate matches “{query}”.
        </p>
      )}
      {onSearch && query.trim().length >= 2 && (
        <button
          type="button"
          data-testid="search-wikidata"
          disabled={searching}
          className={cx("px-2 py-1 text-left text-[12.5px]", ui.link)}
          onClick={() => onSearch(query.trim())}
          title="Search Wikidata for an entity no source offered (an explicit request; nothing is saved)"
        >
          {searching
            ? "Searching Wikidata…"
            : `Search Wikidata for “${query.trim()}”`}
        </button>
      )}
      {searchNote && (
        <p data-testid="search-note" className={cx("m-0 px-2 py-0.5", ui.meta)}>
          {searchNote}
        </p>
      )}
      {allowMissing &&
        row(
          MISSING,
          <>
            <TargetSwatch size={15} />
            <span className="font-medium text-slate-800">
              Not in the knowledge base…
            </span>
          </>,
          "candidate-missing",
        )}
      {allowMissing && selected === MISSING && (
        <input
          aria-label="Describe the missing target"
          className={cx(fieldAuthorityDecisionPanel, "mt-1")}
          value={missingDescription}
          onChange={(event) => onMissing(event.target.value)}
          placeholder="The entity this mention means"
        />
      )}
    </div>
  );
}

function DecisionForm({
  caseData,
  occurrence,
  onSpecifyConvention,
}: {
  caseData: PlanCase;
  occurrence: PlanOccurrence;
  /** A broad one-off decision offers to write a context-dependent convention instead (text only). */
  onSpecifyConvention?: (statement: string) => void;
}) {
  const governance = useGovernance()!;
  // Memoised: a fresh grouping each render would rebuild the candidate draft every render.
  const grouping = useMemo(
    () => groupingByKey(caseData, governance.groupingKey),
    [caseData, governance.groupingKey],
  );
  const group: GroupScope = useMemo(() => {
    const value = groupOf(grouping, occurrence);
    return {
      feature: grouping.feature,
      value: value.value,
      label: `${grouping.label}: ${value.label}`,
      grouping: grouping.key,
    };
  }, [grouping, occurrence]);
  // Nothing is chosen until the reviewer picks: leaving the annotation as it is needs no action.
  const fresh = (): DecisionForm => ({
    ...emptyForm(caseData),
    kind: "confirm_current",
  });
  const [form, setForm] = useState<DecisionForm>(fresh);
  const [picked, setPicked] = useState(false);
  const [other, setOther] = useState(false);
  const [moreScopes, setMoreScopes] = useState(false);
  const [guideline, setGuideline] = useState(false);
  const names = useSourceNames();
  const [allRows, setAllRows] = useState(false);
  const update = (patch: Partial<DecisionForm>) =>
    setForm((current) => ({ ...current, ...patch }));
  const choose = (next: (current: DecisionForm) => DecisionForm) => {
    setForm(next);
    setPicked(true);
  };

  const legend = useMemo(
    () =>
      targetLegend(
        caseData,
        occurrence.panel?.votes.map((vote) => vote.label) ?? [],
      ),
    [caseData, occurrence],
  );
  const targets = useMemo(
    () => interpretationTargets(caseData, occurrence),
    [caseData, occurrence],
  );
  const current = currentLabel(caseData, occurrence);
  const currentKey = labelKey(current);
  // Entities the reviewer found by an explicit Wikidata search (offered for any mention of this case).
  const [found, setFound] = useState<Array<LabelOption & { origin: string }>>(
    [],
  );
  const [searching, setSearching] = useState(false);
  const [searchNote, setSearchNote] = useState("");
  const [lastSearch, setLastSearch] = useState<{
    query: string;
    keys: string[];
  } | null>(null);
  const searchWikidata = async (query: string) => {
    setSearching(true);
    setSearchNote("");
    setLastSearch(null);
    try {
      const { results, source } = await referencePlanApi.entitySearch(query);
      const fresh = results.map((r) => ({
        key: labelKey({ kind: "entity", id: r.id }),
        label: {
          kind: "entity" as const,
          id: r.id,
          title: r.label,
          description: r.description,
        },
        sources: [],
        origin: `Wikidata search${r.description ? ` · ${r.description}` : ""}`,
      }));
      setFound((now) => [
        ...now.filter((item) => !fresh.some((f) => f.key === item.key)),
        ...fresh,
      ]);
      setLastSearch({
        query: query.trim().toLowerCase(),
        keys: fresh.map((item) => item.key),
      });
      setSearchNote(
        results.length
          ? `${results.length} Wikidata item(s) for “${query}” (${source}); listed above.`
          : `No Wikidata item for “${query}”.`,
      );
    } catch (failure) {
      setSearchNote(
        failure instanceof Error ? failure.message : String(failure),
      );
    } finally {
      setSearching(false);
    }
  };
  // Valid targets beyond the sources' own labels: the AI's other candidates and entities only annotators chose.
  const extraOptions = useMemo(() => {
    const own = new Set(
      labelOptions(caseData, occurrence).map((option) => option.key),
    );
    const extra = new Map<
      string,
      LabelOption & { source?: string; score?: number; origin?: string }
    >();
    for (const target of targets)
      if (!own.has(target.key))
        extra.set(target.key, {
          key: target.key,
          label: target.label,
          sources: [],
        });
    // Targets other mentions of this population are linked to (label-blind to correctness: just used here).
    const siblings = new Map<string, { label: PlanLabel; count: number }>();
    for (const other of caseData.occurrences) {
      if (other.id === occurrence.id) continue;
      const label = currentLabel(caseData, other);
      if (label.kind !== "entity") continue;
      const key = labelKey(label);
      siblings.set(key, { label, count: (siblings.get(key)?.count ?? 0) + 1 });
    }
    for (const [key, item] of siblings)
      if (!own.has(key) && !extra.has(key))
        extra.set(key, {
          key,
          label: item.label,
          sources: [],
          origin: `linked on ${item.count} other mention${item.count === 1 ? "" : "s"} here`,
        });
    for (const item of found)
      if (!own.has(item.key) && !extra.has(item.key)) extra.set(item.key, item);
    for (const candidate of candidateLabels(occurrence)) {
      const key = labelKey(candidate.label);
      if (!own.has(key) && !extra.has(key))
        extra.set(key, {
          key,
          label: candidate.label,
          sources: [],
          source: candidate.source,
          score: candidate.score,
        });
    }
    return [...extra.values()];
  }, [caseData, occurrence, targets, found]);
  const sources = useMemo(() => sourceNames(caseData), [caseData]);
  const linkable = useMemo(() => otherSources(caseData), [caseData]);
  const roles = useMemo(
    () => new Map(sourceRoles(caseData).map((role) => [role.name, role])),
    [caseData],
  );
  const built = useMemo(
    () =>
      buildDraft(form, caseData, occurrence, "reviewer", group, extraOptions),
    [form, caseData, occurrence, group, extraOptions],
  );
  const candidate = picked ? built.draft : null;
  const errors = picked ? built.errors : [];
  // Why "Preview changes" is disabled, said beside it: the target is chosen first (a scope or a
  // justification alone is not a decision), then the form's own requirements (e.g. a rationale).
  const missing = candidate
    ? []
    : !picked
      ? [
          `Choose what “${occurrence.surface}” should refer to: an entity card above, NIL, or a policy.`,
        ]
      : built.errors;
  const {
    draft,
    setDraft,
    setFormDirty,
    delta,
    previewPending,
    previewError,
    plan,
    save,
    setHighlight,
    selectOccurrence,
  } = governance;

  // The first preview is an explicit step. After it, an edit that still makes a complete decision
  // re-previews it (read-only, so View 4 follows the edit); an incomplete one withdraws the preview.
  // Save always saves exactly the draft that is previewed.
  const candidateKey = JSON.stringify(candidate);
  const previewed = Boolean(draft) && JSON.stringify(draft) === candidateKey;
  const lastCandidate = useRef(candidateKey);
  const liveDraft = useRef(draft);
  liveDraft.current = draft;
  const latest = useRef(candidate);
  latest.current = candidate;
  useEffect(() => {
    if (lastCandidate.current === candidateKey) return;
    lastCandidate.current = candidateKey;
    setDraft(liveDraft.current && latest.current ? latest.current : null);
  }, [candidateKey, setDraft]);
  useEffect(() => () => setDraft(null), [setDraft]);
  // EXPERIMENTAL: an answer chosen in View 4 edits this form, never the draft directly; the edit is
  // re-previewed like any other (and a scope needing a justification waits for the reviewer's).
  const amend = governance.amendRequest;
  const applied = useRef(amend?.nonce ?? 0);
  useEffect(() => {
    if (
      !amend ||
      amend.nonce === applied.current ||
      amend.anchor !== occurrence.id
    )
      return;
    applied.current = amend.nonce;
    const change = amend.amendment;
    if (change.kind === "exceptions")
      setForm((now) => ({
        ...now,
        exceptions: [...new Set([...now.exceptions, ...change.add])],
      }));
    else {
      if (change.grouping_key) governance.setGroupingKey(change.grouping_key);
      setForm((now) => ({ ...now, scope: change.scope }));
    }
  }, [amend, occurrence.id, governance]);
  // A cited convention that is no longer authorized (edited back to draft, retracted) is dropped.
  const citableIds = citable(governance.conventions)
    .map((item) => item.id)
    .join(",");
  useEffect(() => {
    setForm((now) =>
      now.conventionId && !citableIds.split(",").includes(now.conventionId)
        ? { ...now, conventionId: "" }
        : now,
    );
  }, [citableIds]);
  // Typed text counts as unsaved work, previewed or not, so leaving asks first.
  const dirty = Boolean(
    form.rationale.trim() ||
    form.justification.trim() ||
    form.contextText.trim() ||
    form.missingDescription.trim(),
  );
  useEffect(() => {
    setFormDirty(dirty);
  }, [dirty, setFormDirty]);
  useEffect(() => () => setFormDirty(false), [setFormDirty]);
  const reset = () => {
    setForm(fresh());
    setPicked(false);
    setOther(false);
    setGuideline(false);
    setDraft(null);
  };
  const previewBox = useRef<HTMLDivElement>(null);
  const previewReady = previewed && Boolean(plan) && !previewPending;
  useEffect(() => {
    if (previewReady)
      previewBox.current?.scrollIntoView?.({
        block: "nearest",
        behavior: "smooth",
      });
  }, [previewReady]);

  // A broader saved decision reaching this mention makes a choice here an exception to it.
  const reaching = governance.savedPlan?.outcomes.find(
    (outcome) => outcome.occurrence_id === occurrence.id,
  );
  const broader = [
    ...new Set([
      ...(reaching?.decided_by ?? []),
      ...(reaching?.blocked.map((block) => block.decision_id) ?? []),
    ]),
  ]
    .map((id) =>
      governance.decisions.find(
        (decision) => decision.id === id && decision.status === "active",
      ),
    )
    .filter(
      (decision): decision is ReferenceDecision =>
        Boolean(decision) && decision!.scope.kind !== "annotation",
    );
  const surfaceOf = (item: PlanOccurrence) => item.surface.trim().toLowerCase();
  const sameText = caseData.occurrences.filter(
    (item) => surfaceOf(item) === surfaceOf(occurrence),
  );
  /** The mentions a scope reaches, as far as the browser can tell (similar contexts: at preview). */
  const reachOf = (choice: ScopeChoice): PlanOccurrence[] | null => {
    if (choice === "annotation") return [occurrence];
    if (choice === "document")
      return sameText.filter(
        (item) => item.document_id === occurrence.document_id,
      );
    if (choice === "group")
      return sameText.filter(
        (item) => groupOf(grouping, item).value === group.value,
      );
    if (choice === "corpus") return sameText;
    if (choice === "context")
      return form.contextText.trim()
        ? sameText.filter((item) =>
            conditionText(item)
              .toLowerCase()
              .includes(form.contextText.trim().toLowerCase()),
          )
        : null;
    return null;
  };
  const scopeChoices: Array<{
    id: ScopeChoice;
    label: string;
    icon: typeof Target;
    more?: boolean;
  }> = [
    { id: "annotation", label: "This mention", icon: Target },
    { id: "document", label: `This ${unitOf(caseData).one}`, icon: FileText },
    ...(group.feature
      ? [{ id: "group" as const, label: `This ${group.label}`, icon: Layers }]
      : []),
    { id: "corpus", label: `Every “${occurrence.surface}”`, icon: Globe2 },
    { id: "context", label: "Context contains…", icon: Search, more: true },
    { id: "similar", label: "Similar contexts", icon: Layers, more: true },
  ];
  const reach =
    reachOf(form.scope)?.filter((item) => !form.exceptions.includes(item.id)) ??
    null;
  const inScope = reachOf(form.scope) ?? sameText;
  const kindId = kindIdOf(form);
  const conflicts = (plan?.outcomes ?? []).filter(
    (outcome) => outcome.status === "conflicting",
  );
  const changed = delta.filter(({ after }) => after.status === "changed");
  const policyKinds = actionKinds("policy", caseData);
  const policy = picked && POLICY_KINDS.includes(kindId);

  // Entity cards: the current entity and the best-supported alternatives; the rest under "Other entity".
  const cards = targets.slice(0, CARDS);
  const shownKeys = new Set(cards.map((target) => target.key));
  const others: Candidate[] = [
    ...labelOptions(caseData, occurrence)
      .filter((option) => !shownKeys.has(option.key) && option.key !== NIL_KEY)
      .map((option) => ({
        key: option.key,
        label: option.label,
        support: targets.find((target) => target.key === option.key),
      })),
    ...extraOptions
      .filter((option) => !shownKeys.has(option.key))
      .map((option) => ({
        key: option.key,
        label: option.label,
        support: targets.find((target) => target.key === option.key),
        ai:
          option.source && option.score !== undefined
            ? { source: option.source, score: option.score }
            : undefined,
        origin: option.origin,
      })),
  ];
  const entityKey =
    !picked || policy
      ? ""
      : kindId === "confirm_current"
        ? currentKey
        : kindId === "nil"
          ? NIL_KEY
          : form.labelKey;
  const pickEntity = (key: string) =>
    choose((currentForm) =>
      key === currentKey
        ? withKind(currentForm, "confirm_current")
        : key === NIL_KEY
          ? withKind(currentForm, "nil")
          : { ...withKind(currentForm, "explicit_label"), labelKey: key },
    );
  const unmarked = occurrence.panel
    ? occurrence.panel.size - occurrence.panel.marked_by
    : 0;

  // A policy question only where human sources genuinely disagree on this mention.
  const disputing = humansDisagree(caseData, occurrence)
    ? Object.keys(caseData.references).filter(
        (name) => occurrence.references[name],
      )
    : [];

  /** One-click reasons from the evidence of the reviewer's choice; the reviewer can edit them. */
  const reasons = (() => {
    if (kindId === "select_reference" && form.reference)
      return [`${names(form.reference)} is the authority for this text`];
    const support = targets.find((target) => target.key === entityKey);
    return [
      ...(support?.sources
        .filter(
          (source) =>
            source.source !== caseData.working_reference ||
            kindId === "confirm_current",
        )
        .map((source) => `Agrees with ${names(source.source)}`) ?? []),
      ...(support?.annotators && occurrence.panel
        ? [
            `${support.annotators} of ${occurrence.panel.size} annotators chose it`,
          ]
        : []),
      "The context names it",
    ].slice(0, 3);
  })();

  const sentence = (() => {
    const labelFor = (key: string) =>
      [
        ...cards.map((target) => target.label),
        ...others.map((item) => item.label),
      ].find((label) => labelKey(label) === key);
    const what: Record<KindId, ReactNode> = {
      confirm_current: (
        <>
          Keep <strong>{entityName(current)}</strong>
        </>
      ),
      explicit_label:
        form.labelKey === MISSING ? (
          <>Mark as missing from the knowledge base</>
        ) : (
          <>
            Change to <strong>{entityName(labelFor(form.labelKey))}</strong>
          </>
        ),
      nil: (
        <>
          Mark <strong>NIL</strong>
        </>
      ),
      select_reference: (
        <>
          Follow{" "}
          <strong>{form.reference ? names(form.reference) : "a source"}</strong>
        </>
      ),
      nil_policy:
        form.nilPolicy === "keep_nil" ? (
          <>
            Keep NIL mentions as <strong>NIL</strong>
          </>
        ) : (
          <>
            Link NIL mentions from{" "}
            <strong>
              {form.sources.length
                ? form.sources.map(names).join(" → ")
                : "chosen sources"}
            </strong>
          </>
        ),
      forbid_label: (
        <>
          Rule out{" "}
          <strong>
            {form.labelKey ? entityName(labelFor(form.labelKey)) : "an entity"}
          </strong>
        </>
      ),
      defer: (
        <>
          Leave <strong>unresolved</strong>
        </>
      ),
    };
    const where =
      form.scope === "annotation"
        ? "this mention"
        : scopeText(scopeOf(form, occurrence, group), caseData);
    return (
      <>
        {what[kindId]}{" "}
        <span className="text-slate-500">
          · {where}
          {form.exceptions.length ? `, except ${form.exceptions.length}` : ""}
        </span>
      </>
    );
  })();

  const entityCard = (target: TargetSupport) => {
    const on = entityKey === target.key;
    const nil = target.label.kind === "nil";
    return (
      <button
        key={target.key}
        type="button"
        role="radio"
        aria-checked={on}
        data-testid="entity-card"
        data-key={target.key}
        data-current={target.current || undefined}
        title={
          nil
            ? "NIL means a mention without a suitable linked entity; it is not removal of a mention"
            : labelText(target.label)
        }
        onClick={() => pickEntity(target.key)}
        className={cx(
          "group relative flex min-w-0 flex-col justify-between gap-2 rounded-xl border px-3 py-2.5 text-left transition-[border-color,background-color,box-shadow]",
          ui.focus,
          on
            ? "border-[#2b6da9] bg-[#eff6fd] shadow-[inset_0_0_0_1px_#2b6da9]"
            : "border-slate-200 bg-white hover:border-[#95b6d5] hover:bg-slate-50",
        )}
      >
        <span className="flex min-w-0 items-start gap-2">
          <TargetSwatch target={legend.get(target.key)} size={24} />
          <span className="min-w-0 flex-1">
            <span className="block min-w-0 line-clamp-2 text-[14px] font-semibold leading-[1.3] text-slate-900">
              {nil ? "No suitable entity (NIL)" : entityName(target.label)}
            </span>
            {target.current && (
              <span className="mt-0.5 inline-flex items-center gap-1 text-[11px] font-semibold text-[#345e89]">
                <span className="h-1.5 w-1.5 rounded-full bg-[#345e89]" />
                Current link
              </span>
            )}
          </span>
          <span
            aria-hidden="true"
            className={cx(
              "grid h-5 w-5 shrink-0 place-items-center rounded-full border",
              on
                ? "border-[#2b6da9] bg-[#2b6da9] text-white"
                : "border-slate-300 bg-white text-transparent group-hover:border-[#2b6da9]",
            )}
          >
            <Check size={12} />
          </span>
        </span>
        <EvidenceFootprint
          target={target}
          names={names}
          panelSize={occurrence.panel?.size}
        />
      </button>
    );
  };

  const policyControls = (
    <>
      {kindId === "select_reference" && (
        <div
          className="mt-2 flex flex-wrap gap-1.5"
          role="radiogroup"
          aria-label="Source to follow"
        >
          {[...sources]
            .sort((a, b) => Number(roles.get(a)?.ai) - Number(roles.get(b)?.ai))
            .map((name) => {
              const role = roles.get(name);
              const Icon = role?.ai ? Bot : UserRound;
              return (
                <button
                  key={name}
                  type="button"
                  role="radio"
                  data-testid={`source-chip-${name}`}
                  aria-checked={form.reference === name}
                  title={
                    role
                      ? `${roleName(role)}${role.description ? ` — ${role.description}` : ""}`
                      : undefined
                  }
                  className={chip(form.reference === name)}
                  onClick={() => update({ reference: name })}
                >
                  <Icon
                    size={13}
                    aria-hidden="true"
                    className="text-slate-500"
                  />
                  {names(name)}
                </button>
              );
            })}
        </div>
      )}
      {kindId === "nil_policy" && (
        <div className="mt-2 flex flex-wrap items-center gap-1.5">
          <span role="radiogroup" aria-label="NIL policy" className="contents">
            <button
              type="button"
              role="radio"
              aria-checked={form.nilPolicy === "keep_nil"}
              className={chip(form.nilPolicy === "keep_nil")}
              onClick={() => update({ nilPolicy: "keep_nil" })}
            >
              Keep NIL
            </button>
            {linkable.length > 0 && (
              <button
                type="button"
                role="radio"
                aria-checked={form.nilPolicy === "link_from_sources"}
                className={chip(form.nilPolicy === "link_from_sources")}
                onClick={() => update({ nilPolicy: "link_from_sources" })}
              >
                Link from
              </button>
            )}
          </span>
          {form.nilPolicy === "link_from_sources" && (
            <span className="contents" aria-label="Sources in order">
              {linkable.map((name) => {
                const position = form.sources.indexOf(name);
                const Icon = roles.get(name)?.ai ? Bot : UserRound;
                return (
                  <button
                    key={name}
                    type="button"
                    aria-pressed={position >= 0}
                    title={
                      roles.get(name) ? roleName(roles.get(name)!) : undefined
                    }
                    className={chip(position >= 0)}
                    onClick={() =>
                      update({
                        sources:
                          position >= 0
                            ? form.sources.filter((item) => item !== name)
                            : [...form.sources, name],
                      })
                    }
                  >
                    {position >= 0 ? (
                      <span className="tabular-nums">{position + 1}.</span>
                    ) : (
                      <Icon
                        size={13}
                        aria-hidden="true"
                        className="text-slate-500"
                      />
                    )}
                    {names(name)}
                  </button>
                );
              })}
            </span>
          )}
        </div>
      )}
      {kindId === "forbid_label" && (
        <CandidatePicker
          ariaLabel="Entity to rule out"
          current={current}
          legend={legend}
          names={names}
          panelSize={occurrence.panel?.size}
          candidates={[
            ...cards
              .filter((target) => target.label.kind === "entity")
              .map((target) => ({
                key: target.key,
                label: target.label,
                support: target,
              })),
            ...others,
          ]}
          selected={form.labelKey}
          onPick={(key) => update({ labelKey: key })}
          allowMissing={false}
          missingDescription=""
          onMissing={() => undefined}
        />
      )}
    </>
  );

  const stage = !candidate
    ? "incomplete"
    : !previewed
      ? "ready"
      : previewPending
        ? "previewing"
        : previewError
          ? "error"
          : "previewed";
  return (
    <div
      data-testid="authority-decision-form"
      data-stage={stage}
      className={ui.body}
    >
      {disputing.length >= 2 && (
        <div
          data-testid="policy-question"
          className="mb-2.5 rounded-lg bg-amber-50/70 px-3 py-2 shadow-[inset_0_0_0_1px_#f5e3c0]"
        >
          <p className="m-0 flex items-center gap-1.5 text-[13px] font-semibold text-slate-800">
            <Scale size={14} aria-hidden="true" className="text-amber-700" />
            {disputing.map(names).join(" and ")} disagree. Which source governs
            “{occurrence.surface}”?
          </p>
          <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
            {disputing.map((name) => {
              const on =
                picked &&
                kindId === "select_reference" &&
                form.reference === name;
              const label = occurrence.references[name];
              return (
                <button
                  key={name}
                  type="button"
                  aria-pressed={on}
                  data-testid={`policy-choice-${name}`}
                  className={chip(on)}
                  onClick={() =>
                    choose((currentForm) => ({
                      ...withKind(currentForm, "select_reference"),
                      reference: name,
                    }))
                  }
                >
                  <UserRound
                    size={13}
                    aria-hidden="true"
                    className="text-slate-500"
                  />
                  Follow {names(name)}
                  <span className="inline-flex items-center gap-1 font-normal text-slate-500">
                    <TargetSwatch
                      target={legend.get(labelKey(label))}
                      size={12}
                    />
                    {entityName(label)}
                  </span>
                </button>
              );
            })}
            <button
              type="button"
              data-testid="policy-guideline"
              aria-pressed={guideline}
              className={cx(quietAuthorityDecisionPanel, "ml-1")}
              onClick={() => setGuideline(true)}
            >
              <Plus size={12} aria-hidden="true" className="mr-0.5" />
              Cite a guideline
            </button>
          </div>
        </div>
      )}

      <div className="mb-2 flex items-center justify-between gap-2">
        <div className="min-w-0">
          <h3 className="m-0 text-[14px] font-semibold tracking-[-0.01em] text-slate-900">
            What should “{occurrence.surface}” refer to?
          </h3>
          <p className="m-0 mt-0.5 text-[11.5px] text-slate-500">
            Compare the interpretations below. Source support is evidence, not a
            correctness score.
          </p>
        </div>
        <span
          aria-label={picked ? "Decision selected" : "No decision selected"}
          className={cx(
            "shrink-0 rounded-full px-2 py-0.5 text-[11px] font-medium",
            picked
              ? "bg-[#e6f1fb] text-[#245d96]"
              : "bg-slate-100 text-slate-500",
          )}
        >
          {picked ? "Selected" : "Reviewing"}
        </span>
      </div>
      {broader.length > 0 && (
        <p
          data-testid="exception-context"
          className={cx("m-0 mb-1 flex items-start gap-1.5", ui.meta)}
        >
          <Split size={13} aria-hidden="true" className="mt-0.5 shrink-0" />
          <span>
            A choice here is an exception to:{" "}
            {broader.map((decision) => (
              <span
                key={decision.id}
                className="mr-1 inline-block rounded bg-slate-100 px-1.5 text-slate-700"
              >
                {describeDecision(decision, caseData)}
              </span>
            ))}
          </span>
        </p>
      )}
      <div
        role="radiogroup"
        aria-label="Entity"
        className="grid grid-cols-1 gap-1.5"
      >
        {cards.map(entityCard)}
      </div>
      <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
        {!shownKeys.has(NIL_KEY) && (
          <button
            type="button"
            role="radio"
            aria-checked={entityKey === NIL_KEY}
            data-testid="entity-nil"
            className={chip(entityKey === NIL_KEY)}
            title="NIL: a mention with no entity in the knowledge base; the mention stays"
            onClick={() => pickEntity(NIL_KEY)}
          >
            <CircleSlash size={13} aria-hidden="true" />
            NIL
          </button>
        )}
        <button
          type="button"
          data-testid="other-entity"
          aria-expanded={other}
          className={chip(
            other ||
              (Boolean(entityKey) &&
                !shownKeys.has(entityKey) &&
                entityKey !== NIL_KEY),
          )}
          onClick={() => setOther(!other)}
        >
          <Plus size={13} aria-hidden="true" />
          Other entity
          {others.length > 0 && (
            <span className="tabular-nums text-slate-400">{others.length}</span>
          )}
        </button>
        {unmarked > 0 && occurrence.panel && (
          <span
            data-testid="card-no-mention"
            className="ml-auto inline-flex items-center gap-1.5 rounded-md bg-slate-50 px-2 py-1 text-[11.5px] text-slate-600"
            title="These annotators did not mark this span as an entity mention. This is different from NIL, and the editor cannot remove a mention."
          >
            <UsersRound size={13} aria-hidden="true" />
            {unmarked}/{occurrence.panel.size} did not mark a mention{" "}
            <Info size={12} className="text-slate-400" aria-hidden="true" />
          </span>
        )}
      </div>
      {other && (
        <CandidatePicker
          ariaLabel="Other entity"
          current={current}
          legend={legend}
          names={names}
          panelSize={occurrence.panel?.size}
          candidates={others}
          selected={policy ? "" : form.labelKey}
          onPick={pickEntity}
          onSearch={(query) => void searchWikidata(query)}
          searching={searching}
          searchNote={searchNote}
          lastSearch={lastSearch}
          allowMissing
          missingDescription={form.missingDescription}
          onMissing={(text) => update({ missingDescription: text })}
        />
      )}

      <div className="mt-3 flex items-center justify-between gap-2">
        <h3 className="m-0 text-[13px] font-semibold text-slate-800">
          Where should it apply?
        </h3>
        <span className="text-[11.5px] text-slate-500">
          Potential reach, not guaranteed changes
        </span>
      </div>
      <div
        className="mt-1.5 grid grid-cols-2 gap-1.5"
        role="radiogroup"
        aria-label="Scope"
      >
        {scopeChoices
          .filter((item) => !item.more || moreScopes || form.scope === item.id)
          .map((item) => {
            const count = reachOf(item.id)?.length;
            const share =
              count !== undefined ? count / Math.max(1, sameText.length) : null;
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                type="button"
                role="radio"
                aria-checked={form.scope === item.id}
                aria-label={item.label}
                data-testid={`scope-choice-${item.id}`}
                data-share={share?.toFixed(2)}
                title={
                  count !== undefined
                    ? `${count} of ${sameText.length} mentions of “${occurrence.surface}”`
                    : "Reach computed at preview"
                }
                className={cx(
                  "flex min-w-0 flex-col items-stretch gap-1 rounded-lg border px-2.5 py-2 text-left text-[12px] transition-colors",
                  ui.focus,
                  form.scope === item.id
                    ? "border-[#2b6da9] bg-[#eff6fd] text-[#194a80]"
                    : "border-slate-200 bg-white text-slate-700 hover:border-slate-400",
                )}
                onClick={() => update({ scope: item.id, exceptions: [] })}
              >
                <span className="flex min-w-0 items-center gap-1.5">
                  <Icon
                    size={14}
                    aria-hidden="true"
                    className="shrink-0 opacity-70"
                  />
                  <span className="min-w-0 flex-1 truncate font-medium">
                    {item.label}
                  </span>
                  <span className="shrink-0 tabular-nums font-semibold text-slate-600">
                    {count === undefined ? "?" : count}
                  </span>
                </span>
                <ReachTrack
                  count={count ?? 0}
                  total={sameText.length}
                  unknown={count === undefined}
                />
              </button>
            );
          })}
        {!moreScopes && (
          <button
            type="button"
            data-testid="scope-more"
            className={cx(
              "col-span-2 justify-self-start py-0.5",
              quietAuthorityDecisionPanel,
            )}
            onClick={() => setMoreScopes(true)}
          >
            <Plus size={12} aria-hidden="true" className="mr-1" />
            More scope options
          </button>
        )}
      </div>
      {form.scope === "context" && (
        <input
          aria-label="Context text"
          placeholder="Text that must appear around the mention"
          className={cx(fieldAuthorityDecisionPanel, "mt-1.5")}
          value={form.contextText}
          onChange={(event) => update({ contextText: event.target.value })}
        />
      )}
      {form.scope === "corpus" && (
        <textarea
          aria-label="Justification for applying to every mention"
          placeholder={`Why one decision should govern every “${occurrence.surface}” (required)`}
          className={cx(fieldAuthorityDecisionPanel, "mt-1.5")}
          rows={2}
          value={form.justification}
          onChange={(event) => update({ justification: event.target.value })}
        />
      )}
      {form.scope !== "annotation" && (
        <div
          data-testid="scope-reach"
          data-reach={reach?.length ?? ""}
          data-broad={reach && reach.length >= BROAD ? "true" : undefined}
          className={cx(
            "m-0 mt-1 flex flex-wrap items-center gap-x-2",
            ui.meta,
          )}
        >
          {reach ? (
            <span
              className={
                reach.length >= BROAD
                  ? "font-semibold text-amber-800"
                  : "text-slate-500"
              }
            >
              Reaches {reach.length} of {sameText.length} same-text mentions
              {reach.length >= BROAD ? " · verify before saving" : ""}
            </span>
          ) : (
            <span>Reach calculated after preview</span>
          )}
          {reach && reach.length > 1 && (
            <button
              type="button"
              data-testid="show-reach"
              className={cx("inline-flex items-center gap-1", ui.link)}
              onClick={() =>
                setHighlight({
                  label: "within the scope",
                  ids: reach.map((item) => item.id),
                })
              }
            >
              <Eye size={13} aria-hidden="true" />
              Show
            </button>
          )}
          <details data-testid="scope-exclusions" className="group">
            <summary
              className={cx(
                quietAuthorityDecisionPanel,
                "cursor-pointer list-none [&::-webkit-details-marker]:hidden",
              )}
            >
              Leave out
              {form.exceptions.length ? ` (${form.exceptions.length})` : "…"}
            </summary>
            <div
              className="mt-1 flex flex-wrap gap-1.5"
              aria-label="Exceptions"
            >
              {inScope.map((item) => {
                const on = form.exceptions.includes(item.id);
                return (
                  <button
                    key={item.id}
                    type="button"
                    aria-pressed={on}
                    title={item.id}
                    className={chip(on)}
                    onClick={() =>
                      update({
                        exceptions: on
                          ? form.exceptions.filter((id) => id !== item.id)
                          : [...form.exceptions, item.id],
                      })
                    }
                  >
                    <span className="max-w-[14rem] truncate">
                      …{contextParts(item).before.slice(-16)}{" "}
                      <strong>{item.surface}</strong>{" "}
                      {contextParts(item).after.slice(0, 16)}…
                    </span>
                  </button>
                );
              })}
            </div>
          </details>
        </div>
      )}

      <details
        data-testid="governance-controls"
        open={policy || undefined}
        className="group mt-2.5 rounded-lg border border-slate-200 bg-slate-50/60 px-2.5"
      >
        <Summary className="py-2 text-[12.5px] font-semibold text-slate-700">
          <Scale size={14} aria-hidden="true" />
          Policy &amp; authority{" "}
          <span className="ml-auto font-normal text-slate-500">
            Add guidance / restrictions
          </span>
        </Summary>
        <div
          className="inline-flex flex-wrap rounded-lg bg-slate-100 p-0.5"
          role="group"
          aria-label="Decision kind"
        >
          {policyKinds.map((id) => (
            <button
              key={id}
              type="button"
              aria-pressed={policy && kindId === id}
              onClick={() => choose((currentForm) => withKind(currentForm, id))}
              className={cx(
                "rounded-md px-2.5 py-1 text-[12.5px] font-semibold",
                ui.focus,
                policy && kindId === id
                  ? "bg-white text-slate-900 shadow-sm"
                  : "text-slate-500 hover:text-slate-800",
              )}
            >
              {KIND_CHOICE[id]}
            </button>
          ))}
        </div>
        {policy && policyControls}
      </details>

      {(picked || guideline) && (
        <div className="mt-2.5 rounded-xl border border-[#cbddec] bg-[#f5f9fd] px-3 py-2.5">
          {picked && (
            <div
              data-testid="decision-sentence"
              className="flex items-start gap-2 text-[13px] text-slate-800"
            >
              <span
                aria-hidden="true"
                className="mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full bg-[#e0edfa] text-[#24649e]"
              >
                <ArrowRight size={13} />
              </span>
              <span className="min-w-0 leading-snug">
                {sentence}
                {form.conventionId && (
                  <span
                    data-testid="decision-implements"
                    className="block text-[12px] text-slate-500"
                  >
                    implements “
                    {conventionShort(
                      governance.conventions.find(
                        (item) => item.id === form.conventionId,
                      ) ?? { statement: form.conventionId },
                    )}
                    ”
                  </span>
                )}
              </span>
            </div>
          )}
          <div className="mt-2 flex flex-wrap items-center gap-1.5">
            <label
              htmlFor="governance-rationale"
              className="mr-1 text-[12px] font-semibold text-slate-700"
            >
              Supporting reason
            </label>
            {picked &&
              !form.rationale &&
              reasons.map((reason) => (
                <button
                  key={reason}
                  type="button"
                  data-testid="rationale-suggestion"
                  className={cx(
                    "rounded-full border border-[#cfdeeb] bg-white px-2 py-1 text-[11.5px] text-[#365b7c] hover:border-[#7daccd] hover:bg-[#eff7ff]",
                    ui.focus,
                  )}
                  onClick={() => update({ rationale: reason })}
                >
                  <Check
                    size={12}
                    aria-hidden="true"
                    className="mr-0.5 inline"
                  />
                  {reason}
                </button>
              ))}
          </div>
          <input
            id="governance-rationale"
            aria-label="Rationale"
            className={cx(
              fieldAuthorityDecisionPanel,
              "mt-1.5 !border-[#cbddec] !bg-white",
            )}
            value={form.rationale}
            onChange={(event) => update({ rationale: event.target.value })}
            placeholder={
              guideline
                ? "Guideline, source or evidence supporting this choice"
                : "Choose a reason above or write your own (required)"
            }
          />
          {picked &&
            governance.conventions.some(
              (item) => item.status !== "retracted",
            ) && (
              <div
                data-testid="decision-convention"
                className="mt-2 flex flex-wrap items-center gap-1.5"
              >
                <label
                  htmlFor="governance-convention"
                  className="text-[12px] font-semibold text-slate-700"
                >
                  Implements
                </label>
                <select
                  id="governance-convention"
                  aria-label="Convention this decision implements"
                  value={form.conventionId}
                  onChange={(event) =>
                    update({ conventionId: event.target.value })
                  }
                  className="min-w-0 max-w-full flex-1 rounded-md border border-[#cbddec] bg-white px-1.5 py-1 text-[12.5px]"
                >
                  <option value="">No convention: a one-off decision</option>
                  {citable(governance.conventions).map((item) => (
                    <option key={item.id} value={item.id}>
                      “{conventionShort(item)}”
                    </option>
                  ))}
                </select>
                <span className={cx("w-full", ui.meta, "text-[11.5px]")}>
                  {citable(governance.conventions).length === 0
                    ? "Only an authorized convention can be cited; authorize one in A first."
                    : "Citing records which convention this decision implements. The planner plans the decision, not the convention's text."}
                </span>
              </div>
            )}
        </div>
      )}

      {dirty && errors.length > 0 && (
        <ul
          data-testid="decision-form-errors"
          aria-live="polite"
          className="m-0 mt-1.5 list-disc pl-4 text-[12.5px] text-[#7a4a00]"
        >
          {errors.map((error) => (
            <li key={error}>{error}</li>
          ))}
        </ul>
      )}

      {previewed && (
        <div
          ref={previewBox}
          data-testid="reference-preview"
          aria-busy={previewPending || undefined}
          className="mt-2.5 rounded-xl border border-[#cbddec] bg-[#f6f9fc] px-3 py-2.5"
        >
          {previewError ? (
            <p
              role="alert"
              data-testid="reference-preview-error"
              className="m-0 text-red-700"
            >
              {previewError}
            </p>
          ) : (
            plan && (
              <>
                <p
                  data-testid="preview-delta-count"
                  className="m-0 text-[13px] text-slate-800"
                >
                  <strong className="tabular-nums">{changed.length}</strong>{" "}
                  {changed.length === 1
                    ? "mention would change"
                    : "mentions would change"}
                  {changed.length === 0 && !previewPending && (
                    <span
                      data-testid="preview-no-change"
                      className="ml-1 text-slate-600"
                    >
                      · no annotation would change: the planner reports no
                      changed mention for this decision (any blocks or conflicts
                      are listed below)
                    </span>
                  )}
                  {changed.length >= BROAD && (
                    <span
                      data-testid="preview-broad"
                      className="ml-1.5 font-semibold"
                    >
                      · broad, check before saving
                    </span>
                  )}
                  {previewPending ? (
                    <span className={ui.meta}> · updating…</span>
                  ) : null}
                  {delta.length > 0 && (
                    <button
                      type="button"
                      data-testid="show-affected"
                      className={cx(
                        "ml-2 inline-flex items-center gap-1 text-[12.5px]",
                        ui.link,
                      )}
                      onClick={() =>
                        setHighlight({
                          label: "affected by the draft",
                          ids: delta.map(({ after }) => after.occurrence_id),
                        })
                      }
                    >
                      <Eye size={13} aria-hidden="true" />
                      Show in Views 2 and 4
                    </button>
                  )}
                </p>
                {/* A one-off decision over many mentions is an override without conditions. Say so, and offer the
                    convention path; the decision keeps its own versioned semantics and is never converted. */}
                {form.scope !== "annotation" && (reach?.length ?? 0) > 1 && changed.length > 0 && (() => {
                  const contexts = new Set((reach ?? []).map((item) => groupOf(grouping, item).value)).size;
                  const chosen = [...cards.map((item) => item.label), ...others.map((item) => item.label)].find((label) => labelKey(label) === form.labelKey);
                  const target = chosen ? entityName(chosen) : "the chosen target";
                  return (
                    <div data-testid="preview-broad-override" className="mt-1.5 rounded-md bg-amber-50 px-2.5 py-1.5 text-[12px] leading-snug text-[#7a4a0b]">
                      <b>A one-off override, not a convention.</b> It sets {reach!.length} “{occurrence.surface}” mentions to {target}
                      {contexts > 1 ? ` in ${contexts} ${grouping.label.toLowerCase()}s` : ""}, whatever their context.
                      {onSpecifyConvention && (
                        <button type="button" data-testid="specify-convention" className={cx("ml-1.5 font-semibold", ui.link)}
                          title="Discard this unsaved draft and write a convention that says when the target applies. Nothing is saved or converted."
                          onClick={() => {
                            const statement = `“${occurrence.surface}” links to ${target} when `;
                            reset();
                            governance.setDraft(null);
                            setFormDirty(false);
                            onSpecifyConvention(statement);
                          }}>
                          Specify when it applies instead →
                        </button>
                      )}
                    </div>
                  );
                })()}
                <ConsequenceSummary
                  saved={governance.savedPlan}
                  plan={plan}
                  delta={delta}
                  legend={legend}
                  onShow={(label, ids) => setHighlight({ label, ids })}
                >
                  <div className="pl-[5rem]">
                    <Counts plan={plan} testId="preview-counts" />
                  </div>
                </ConsequenceSummary>
                {conflicts.length > 0 && (
                  <div
                    data-testid="preview-conflicts"
                    className="mt-1 text-[12px] text-[#7a4a00]"
                  >
                    {conflicts.map((outcome) => (
                      <p key={outcome.occurrence_id} className="m-0">
                        Conflict at {outcome.occurrence_id}:{" "}
                        {outcome.conflicting
                          .map(
                            (c) =>
                              `${c.decision_id} wants ${labelText(c.proposed)}${c.contradicted_by ? ` (forbidden by ${c.contradicted_by.join(", ")})` : ""}`,
                          )
                          .join(" vs ")}
                      </p>
                    ))}
                  </div>
                )}
                {plan.warnings.length > 0 && (
                  <ul className={cx("m-0 mt-1 list-disc pl-4", ui.meta)}>
                    {plan.warnings.map((warning) => (
                      <li key={warning}>{warning}</li>
                    ))}
                  </ul>
                )}
                <details data-testid="preview-list" className="group">
                  <Summary className="py-1 text-[12.5px]">
                    Which mentions{" "}
                    <span className="font-normal text-slate-500">
                      {delta.length}
                    </span>
                  </Summary>
                  <ul
                    className="m-0 list-none space-y-1 p-0 text-[12.5px]"
                    aria-label="Previewed consequences"
                  >
                    {(allRows ? delta : delta.slice(0, PREVIEW_ROWS)).map(
                      ({ before, after }) => {
                        const member = caseData.occurrences.find(
                          (item) => item.id === after.occurrence_id,
                        );
                        return (
                          <li
                            key={after.occurrence_id}
                            data-testid={`preview-delta-${after.occurrence_id}`}
                            data-status={after.status}
                            className="flex flex-wrap items-center gap-x-1.5"
                            title={after.reason}
                          >
                            <TargetSwatch
                              target={legend.get(labelKey(after.current))}
                              size={13}
                            />
                            {after.proposed &&
                            after.status !== "retained" &&
                            after.status !== "blocked" ? (
                              <>
                                <span
                                  aria-hidden="true"
                                  className="text-slate-400"
                                >
                                  →
                                </span>
                                <TargetSwatch
                                  target={legend.get(labelKey(after.proposed))}
                                  size={13}
                                />
                                <span
                                  data-testid="preview-delta-target"
                                  className="font-semibold text-slate-800"
                                >
                                  {labelText(after.proposed)}
                                </span>
                              </>
                            ) : (
                              <strong
                                style={{ color: OUTCOME[after.status].color }}
                              >
                                {OUTCOME[after.status].label}
                              </strong>
                            )}
                            {before && before.status !== "retained" && (
                              <span className="text-slate-400">
                                (was{" "}
                                {OUTCOME[before.status].label.toLowerCase()})
                              </span>
                            )}
                            <button
                              type="button"
                              className={cx(
                                "min-w-0 max-w-full truncate text-slate-500 hover:text-[#155d8d] hover:underline",
                                ui.focus,
                              )}
                              onClick={() =>
                                selectOccurrence(after.occurrence_id)
                              }
                            >
                              …
                              {member
                                ? contextParts(member).before.slice(-16)
                                : ""}{" "}
                              <strong className="text-slate-700">
                                {member?.surface}
                              </strong>{" "}
                              {member
                                ? contextParts(member).after.slice(0, 16)
                                : ""}
                              …
                            </button>
                          </li>
                        );
                      },
                    )}
                  </ul>
                  {delta.length > PREVIEW_ROWS && (
                    <button
                      type="button"
                      className={cx("mt-1 text-[12.5px]", ui.link)}
                      onClick={() => setAllRows(!allRows)}
                    >
                      {allRows
                        ? `Show the first ${PREVIEW_ROWS}`
                        : `Show all ${delta.length}`}
                    </button>
                  )}
                </details>
              </>
            )
          )}
        </div>
      )}

      <div className="sticky bottom-0 z-[1] -mx-4 mt-2.5 flex items-center gap-2 bg-white/95 px-4 pb-1 pt-2 shadow-[0_-1px_0_#eef2f6] backdrop-blur-sm">
        <span
          data-testid="decision-status-note"
          className={cx(
            "min-w-0 text-[12px] leading-snug",
            missing.length ? "text-[#8a4b0a]" : "truncate text-slate-500",
          )}
          title="Saving records a versioned decision you can undo; it never changes an annotation. Applying repairs is not available in this prototype."
        >
          {missing.length > 0 ? (
            <span data-testid="preview-blocked-reason" role="status">
              To preview: {missing.join(" ")}
            </span>
          ) : previewed ? (
            "Saving records a decision; annotations stay unchanged"
          ) : (
            "Preview shows the planner's impact here and in View 4; nothing is saved"
          )}
        </span>
        <span className="ml-auto" />
        {picked && (
          <button
            type="button"
            aria-label="Clear"
            title="Clear"
            onClick={reset}
            className={cx(
              "grid h-8 w-8 place-items-center rounded-md text-slate-500 hover:bg-slate-100",
              ui.focus,
            )}
          >
            <RotateCcw size={15} aria-hidden="true" />
          </button>
        )}
        <button
          type="button"
          data-testid="preview-reference-decision"
          disabled={!candidate}
          hidden={previewed}
          onClick={() => {
            if (candidate) setDraft(candidate);
          }}
          className={cx(
            "rounded-md bg-[#1f5fb0] px-3.5 py-1.5 text-[13.5px] font-semibold text-white hover:bg-[#184f94] disabled:cursor-not-allowed disabled:bg-slate-200 disabled:text-slate-500",
            ui.focus,
          )}
        >
          Preview changes
        </button>
        <button
          type="button"
          data-testid="save-reference-decision"
          disabled={
            !previewed ||
            previewPending ||
            Boolean(previewError) ||
            save.isPending
          }
          hidden={!previewed}
          onClick={() => draft && save.mutate(draft, { onSuccess: reset })}
          className={cx(
            "rounded-md bg-[#1f5fb0] px-3.5 py-1.5 text-[13.5px] font-semibold text-white hover:bg-[#184f94] disabled:cursor-not-allowed disabled:bg-slate-200 disabled:text-slate-500",
            ui.focus,
          )}
        >
          Save decision
        </button>
      </div>
    </div>
  );
}

/**
 * View 3 for a bridged planner case, as one decision card: pick the entity (or a policy), where it
 * applies, and why; preview the planner's consequences (never saved); then save a versioned decision
 * that can be undone or retracted. Saved decisions define the plan; nothing here edits annotations
 * or the entity-correction boundary. Leaving an annotation as it is needs no action.
 */
export function AuthorityDecisionPanel({ onSpecifyConvention }: { onSpecifyConvention?: (statement: string) => void } = {}) {
  const governance = useGovernance();
  const [historyOpen, setHistoryOpen] = useState<string | null>(null);
  // Saved decisions stay out of the way until asked for, or until one is saved here.
  const [savedOpen, setSavedOpen] = useState(false);
  const count = governance?.decisions.length ?? 0;
  const seen = useRef(count);
  useEffect(() => {
    if (count > seen.current) setSavedOpen(true);
    seen.current = count;
  }, [count]);
  // While a draft is previewed, the form stays on the mention it was authored on, so selecting
  // other mentions (to read their evidence in View 2, or from View 4) never discards the preview.
  const [authoredOn, setAuthoredOn] = useState<string | null>(null);
  const hasDraft = Boolean(governance?.draft);
  const selectedNow = governance?.selectedOccurrenceId ?? null;
  useEffect(() => {
    if (!hasDraft) setAuthoredOn(null);
    else setAuthoredOn((current) => current ?? selectedNow);
  }, [hasDraft, selectedNow]);
  // Other views (View 4's experimental verification) anchor their questions on the draft's mention.
  const setDraftAnchor = governance?.setDraftAnchor;
  const anchor = hasDraft ? (authoredOn ?? selectedNow) : null;
  useEffect(() => {
    setDraftAnchor?.(anchor);
  }, [anchor, setDraftAnchor]);
  if (!governance) return null;
  const {
    caseData,
    selectedOccurrenceId,
    decisions,
    savedPlan,
    undo,
    retract,
    notice,
    clearNotice,
    error,
  } = governance;
  if (error)
    return (
      <p role="alert" className="p-3 text-[13px] text-red-700">
        Reference planner unavailable: {String(error)}
      </p>
    );
  if (!caseData)
    return (
      <p className="p-3 text-[13px] text-slate-500">
        Loading reference planner…
      </p>
    );
  const formId = (governance.draft && authoredOn) || selectedOccurrenceId;
  const occurrence = caseData.occurrences.find((item) => item.id === formId);
  const elsewhere =
    formId !== selectedOccurrenceId
      ? caseData.occurrences.find((item) => item.id === selectedOccurrenceId)
      : undefined;
  const active = decisions.filter(
    (decision) => decision.status === "active",
  ).length;
  return (
    <div data-testid="authority-decision-panel" className="pb-1">
      {occurrence && elsewhere && (
        <p
          data-testid="draft-elsewhere"
          className="m-0 mb-1.5 flex flex-wrap items-baseline gap-x-2 rounded-md bg-sky-50 px-2.5 py-1 text-[12px] text-slate-700"
        >
          <span>
            Previewing a draft for this mention; you are inspecting another “
            {elsewhere.surface}”.
          </span>
          <button
            type="button"
            data-testid="discard-draft"
            className="font-semibold text-[#155d8d] underline underline-offset-2"
            onClick={() => governance.setDraft(null)}
          >
            Discard draft
          </button>
        </p>
      )}
      {occurrence ? (
        <DecisionForm
          key={occurrence.id}
          caseData={caseData}
          occurrence={occurrence}
          onSpecifyConvention={onSpecifyConvention}
        />
      ) : (
        <p className="text-[13px] text-slate-500">Select a mention.</p>
      )}
      {notice && (
        <p
          role="status"
          data-testid="governance-notice"
          className="m-0 mt-2 rounded-md bg-slate-100 px-2.5 py-1.5 text-[12.5px] text-slate-700"
        >
          {notice}{" "}
          <button type="button" className={ui.link} onClick={clearNotice}>
            dismiss
          </button>
        </p>
      )}
      <details
        data-testid="saved-decisions"
        open={savedOpen}
        onToggle={(event) =>
          setSavedOpen((event.target as HTMLDetailsElement).open)
        }
        aria-label="Saved decisions"
        className="group mt-1"
      >
        <Summary className="py-1.5">
          Saved decisions{" "}
          <span className="font-normal text-slate-500">{active} active</span>
        </Summary>
        {savedPlan && (
          <p className="m-0 flex flex-wrap items-center gap-x-1.5 text-[12px] text-slate-500">
            With them: <Counts plan={savedPlan} testId="saved-counts" />
          </p>
        )}
        {decisions.length === 0 && (
          <p className={cx("m-0 mt-0.5", ui.meta)}>None yet.</p>
        )}
        <ul className="m-0 mt-1.5 list-none space-y-1 p-0">
          {decisions.map((decision) => (
            <li
              key={decision.id}
              data-testid={`saved-decision-${decision.id}`}
              data-status={decision.status}
              data-version={decision.version}
              className={cx(
                "rounded-md bg-slate-50 px-2.5 py-1.5 text-[13px]",
                decision.status === "retracted" && "opacity-60",
              )}
            >
              <div className="flex items-start justify-between gap-2">
                <span className="min-w-0 leading-snug">
                  <span className="text-slate-800">
                    {describeDecision(decision, caseData)}
                  </span>
                  <span className="text-slate-500">
                    {" "}
                    · v{decision.version}
                    {decision.status === "active"
                      ? ""
                      : ` · ${decision.status}`}
                  </span>
                  {decision.convention_id && (
                    <span
                      data-testid="cites-convention"
                      className="block text-[12px] text-slate-500"
                    >
                      implements “
                      {conventionShort(
                        conventionOf(decision, governance.conventions) ?? {
                          statement: decision.convention_id,
                        },
                      )}
                      ”
                    </span>
                  )}
                </span>
                <span className="flex shrink-0 gap-1.5">
                  <button
                    type="button"
                    aria-label={`Undo last change to ${decision.id}`}
                    disabled={decision.version < 2 || undo.isPending}
                    onClick={() => undo.mutate(decision)}
                    className={quietAuthorityDecisionPanel}
                  >
                    Undo
                  </button>
                  <button
                    type="button"
                    aria-label={`Retract ${decision.id}`}
                    disabled={
                      decision.status === "retracted" || retract.isPending
                    }
                    onClick={() =>
                      retract.mutate({
                        decision,
                        reason: "retracted by reviewer",
                      })
                    }
                    className={quietAuthorityDecisionPanel}
                  >
                    <CircleSlash
                      size={12}
                      className="mr-0.5"
                      aria-hidden="true"
                    />
                    Retract
                  </button>
                  <button
                    type="button"
                    aria-expanded={historyOpen === decision.id}
                    onClick={() =>
                      setHistoryOpen(
                        historyOpen === decision.id ? null : decision.id,
                      )
                    }
                    className={quietAuthorityDecisionPanel}
                  >
                    History
                  </button>
                </span>
              </div>
              {historyOpen === decision.id && (
                <div className="mt-1 pt-1">
                  <p className="m-0 text-[12px] text-slate-600">
                    {decision.id} · by {decision.actor}: {decision.rationale}
                  </p>
                  <History decision={decision} />
                </div>
              )}
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}

// ── ConsequenceSummary.tsx ────────────────────────────────────────────────────────────────────
type Props = {
  saved?: RepairPlan | null;
  plan: RepairPlan;
  delta: Array<{ before?: PlanOutcome; after: PlanOutcome }>;
  legend: Map<string, OverlayTarget>;
  /** Highlight mentions in Views 2 and 4. */
  onShow: (label: string, ids: string[]) => void;
  /** The bars' legend (outcome counts), shown under them. */
  children?: ReactNode;
};

/** One plan's outcomes as a stacked bar (outcome colours as in View 4's dock); a segment highlights its mentions. */
function OutcomeBar({
  plan,
  label,
  onShow,
  testId,
}: {
  plan: RepairPlan;
  label: string;
  onShow: Props["onShow"];
  testId: string;
}) {
  const total = Math.max(1, plan.outcomes.length);
  const ids = (status: OutcomeStatus) =>
    plan.outcomes
      .filter((outcome) => outcome.status === status)
      .map((outcome) => outcome.occurrence_id);
  return (
    <div className="grid grid-cols-[4.5rem_minmax(0,1fr)] items-center gap-2">
      <span className="text-[12px] text-slate-500">{label}</span>
      <div
        data-testid={testId}
        className="flex h-2.5 gap-[2px] overflow-hidden rounded-sm"
        role="group"
        aria-label={`${label}: outcomes`}
      >
        {OUTCOME_ORDER.filter((status) => plan.counts[status] > 0).map(
          (status) => (
            <button
              key={status}
              type="button"
              data-status={status}
              data-count={plan.counts[status]}
              title={`${OUTCOME[status].label} ${plan.counts[status]} · show in Views 2 and 4`}
              aria-label={`${OUTCOME[status].label} ${plan.counts[status]}: show in Views 2 and 4`}
              onClick={() =>
                onShow(
                  `${OUTCOME[status].label.toLowerCase()} (${label.toLowerCase()})`,
                  ids(status),
                )
              }
              className={cx("h-full hover:opacity-80", ui.focus)}
              style={{
                width: `${(100 * plan.counts[status]) / total}%`,
                background: OUTCOME[status].color,
              }}
            />
          ),
        )}
      </div>
    </div>
  );
}

/**
 * What the previewed draft would do, at a glance: the item's outcomes before (saved plan) and with
 * the draft as two aligned stacked bars, then the changes grouped by from → to entity (View 4's
 * marks), most frequent first. Every part highlights its mentions in Views 2 and 4.
 */
export function ConsequenceSummary({
  saved,
  plan,
  delta,
  legend,
  onShow,
  children,
}: Props) {
  const changes = new Map<
    string,
    { from: PlanOutcome["current"]; to: PlanOutcome["proposed"]; ids: string[] }
  >();
  for (const { after } of delta) {
    if (after.status !== "changed" || !after.proposed) continue;
    const key = `${labelKey(after.current)}>${labelKey(after.proposed)}`;
    const entry = changes.get(key) ?? {
      from: after.current,
      to: after.proposed,
      ids: [],
    };
    entry.ids.push(after.occurrence_id);
    changes.set(key, entry);
  }
  const rows = [...changes.values()].sort(
    (a, b) => b.ids.length - a.ids.length,
  );
  return (
    <div data-testid="consequence-summary" className="mt-2 space-y-1">
      {saved && (
        <OutcomeBar
          plan={saved}
          label="Saved"
          onShow={onShow}
          testId="outcome-bar-saved"
        />
      )}
      <OutcomeBar
        plan={plan}
        label="With draft"
        onShow={onShow}
        testId="outcome-bar-draft"
      />
      {children}
      {rows.length > 0 && (
        <ul
          aria-label="Changes by entity"
          className="m-0 list-none space-y-0.5 p-0 pt-1"
        >
          {rows.slice(0, 3).map((row) => (
            <li
              key={`${labelKey(row.from)}>${labelKey(row.to!)}`}
              data-testid="consequence-transition"
              data-count={row.ids.length}
            >
              <button
                type="button"
                onClick={() =>
                  onShow(
                    `${entityName(row.from)} → ${entityName(row.to!)}`,
                    row.ids,
                  )
                }
                title={`${labelText(row.from)} → ${labelText(row.to!)}: show in Views 2 and 4`}
                className={cx(
                  "flex w-full items-center gap-1.5 rounded px-1 py-0.5 text-left text-[13px] text-slate-700 hover:bg-white",
                  ui.focus,
                )}
              >
                <TargetSwatch
                  target={legend.get(labelKey(row.from))}
                  size={13}
                />
                <span className="min-w-0 truncate">{entityName(row.from)}</span>
                <span aria-hidden="true" className="text-slate-400">
                  →
                </span>
                <TargetSwatch
                  target={legend.get(labelKey(row.to!))}
                  size={13}
                />
                <span className="min-w-0 truncate font-semibold">
                  {entityName(row.to!)}
                </span>
                <span className="ml-auto shrink-0 tabular-nums text-slate-500">
                  ×{row.ids.length}
                </span>
              </button>
            </li>
          ))}
          {rows.length > 3 && (
            <li className={ui.meta}>+{rows.length - 3} more kinds of change</li>
          )}
        </ul>
      )}
    </div>
  );
}

// ── EntityDiagnosisView.tsx ───────────────────────────────────────────────────────────────────
type LinkedEntity = RuntimeEntity | RuntimeCandidate | Entity;
type EntityDiagnosisViewProps = {
  /** Inside a governed region's View 3 the panel already has a header; omit this one. */
  headerless?: boolean;
  item: AnnotationCase | null;
  correction: BoundaryCorrection | null | undefined;
  readOnly: boolean;
  onCorrection: (
    decision: "keep" | "replace" | "nil",
    entity: LinkedEntity,
    source: CorrectionSelectionSource,
  ) => void;
  onSourceFocus?: (indices: number[]) => void;
  /** The detective's coordinated highlight: source cells in View 2 and candidates here. */
  onEvidenceFocus?: (indices: number[], candidateIds: string[]) => void;
  onHypothesis?: (hypothesis: BoundaryHypothesis | null) => void;
  highlightedCandidateIds?: string[];
  linkedCells?: LinkedCellContext;
  seedSupporting?: boolean;
  seedNote?: string | null;
};
const keyOf = (
  entity: { uri?: string | null; entity_id?: string } | null | undefined,
) => entity?.uri || entity?.entity_id || "NIL";
const labelOf = (
  entity:
    | {
        label?: string | null;
        text?: string;
        uri?: string | null;
        entity_id?: string;
      }
    | null
    | undefined,
) =>
  entity?.label ||
  entity?.text ||
  keyOf(entity).match(/Q\d+$/)?.[0] ||
  keyOf(entity);

export function EntityDiagnosisView({
  headerless = false,
  item,
  correction,
  readOnly,
  onCorrection,
  onSourceFocus,
  onEvidenceFocus,
  onHypothesis,
  highlightedCandidateIds = [],
  linkedCells,
  seedSupporting = false,
  seedNote = null,
}: EntityDiagnosisViewProps) {
  const [query, setQuery] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [details, setDetails] = useState(false);
  const [selected, setSelected] = useState<{
    caseId: string;
    entity: LinkedEntity;
    source: CorrectionSelectionSource;
  } | null>(null);
  const search = useMutation({
    mutationFn: (term: string) => api.entities(term),
  });
  if (!item)
    return (
      <div className="grid h-full place-items-center text-xs text-slate-500">
        Select a source cell.
      </div>
    );
  const current = item.current_predicted_entity;
  // A bridged reference-planner case's label under repair is a reference annotation, not an AI
  // prediction; say which (TECHNICAL_DESIGN.md, "What current means").
  const currentRole =
    typeof item.dataset_metadata.working_annotation_label === "string"
      ? item.dataset_metadata.working_annotation_label
      : "Current";
  const candidates = item.candidate_entities.filter(
    (candidate) => keyOf(candidate) !== keyOf(current),
  );
  const proposed = correction?.proposed_entity;
  const proposedKey = proposed ? keyOf(proposed) : null;
  const proposedCandidate = [
    ...item.candidate_entities,
    ...(search.data ?? []),
  ].find((candidate) => keyOf(candidate) === proposedKey);
  const proposedRecord =
    proposed &&
    (typeof proposed.uri === "string" || typeof proposed.entity_id === "string")
      ? ({
          entity_id: String(proposed.entity_id || proposed.uri),
          uri: typeof proposed.uri === "string" ? proposed.uri : null,
          label:
            correction?.selection_source === "search" &&
            typeof proposed.label === "string"
              ? proposed.label
              : String(proposed.uri || proposed.entity_id).match(
                  /Q\d+$/,
                )?.[0] || String(proposed.uri || proposed.entity_id),
          description:
            typeof proposed.description === "string"
              ? proposed.description
              : null,
          kg_source:
            typeof proposed.kg_source === "string"
              ? proposed.kg_source
              : "unknown",
        } satisfies RuntimeEntity)
      : null;
  const inspected = selected?.caseId === item.annotation_id ? selected : null;
  const compared =
    inspected?.entity ??
    proposedCandidate ??
    proposedRecord ??
    candidates.find((candidate) => keyOf(candidate) !== "NIL") ??
    null;
  const alternative =
    compared && keyOf(compared) !== keyOf(current) ? compared : null;
  const comparedSource =
    inspected?.source ??
    (proposedCandidate ? "candidate" : proposedRecord ? "search" : "candidate");
  const inspect = (entity: LinkedEntity, source: CorrectionSelectionSource) => {
    setSelected({ caseId: item.annotation_id, entity, source });
    if (source === "search") setSearchOpen(false);
  };
  return (
    <section
      data-testid="entity-diagnosis"
      data-selected-case-id={item.annotation_id}
      className="flex h-full min-h-0 flex-col overflow-hidden bg-white"
    >
      {!headerless && (
        <header
          className={cx(
            "flex items-center justify-between px-3 py-2",
            ui.viewStrip,
          )}
        >
          <h2
            className={cx(
              "m-0 text-[14.5px] font-semibold text-slate-900",
              ui.viewFont,
            )}
          >
            <span className="mr-1.5 inline-grid h-5 w-5 place-items-center rounded-full bg-[#1f5fb0] text-[10px] text-white">
              3
            </span>
            Entity Diagnosis<StepTag>Decide</StepTag>
          </h2>
        </header>
      )}
      <div className="min-h-0 flex-1 overflow-auto px-2.5 pb-2 pt-2">
        <EntityEvidenceCanvas
          key={item.annotation_id}
          item={item}
          inspectedId={
            alternative ? candidateKey({ entity_id: keyOf(alternative) }) : null
          }
          highlightedCandidateIds={highlightedCandidateIds}
          linkedCells={linkedCells}
          onInspect={(candidate) => {
            const listed = item.candidate_entities.find(
              (source) => keyOf(source) === keyOf(candidate),
            );
            inspect(listed ?? candidate, listed ? "candidate" : "search");
          }}
          onSourceFocus={(indices) => onSourceFocus?.(indices)}
          onEvidenceFocus={(indices, candidateIds) =>
            onEvidenceFocus?.(indices, candidateIds)
          }
          onHypothesis={onHypothesis}
        />
        <div className="diagnosis-decision" aria-label="Annotation decision">
          <div className="diagnosis-compare">
            <span className="diagnosis-role">
              <i
                className="diagnosis-dot diagnosis-dot-current"
                aria-hidden="true"
              />
              {currentRole}
            </span>
            <strong
              title={
                current
                  ? `${labelOf(current)} · ${current.description || "no description"}`
                  : undefined
              }
            >
              {current ? labelOf(current) : "No link"}
            </strong>
            <span className="diagnosis-role">
              <i className="diagnosis-dot" aria-hidden="true" />
              {proposed ? "Intended" : "Compare"}
            </span>
            {alternative ? (
              <strong
                title={`${labelOf(alternative)} · ${"description" in alternative && alternative.description ? alternative.description : "no description"}`}
              >
                {labelOf(alternative)}
                {"description" in alternative && alternative.description && (
                  <small> · {alternative.description}</small>
                )}
              </strong>
            ) : (
              <span className="diagnosis-none">Select a candidate above</span>
            )}
            {proposed && seedSupporting && (
              <span className="diagnosis-seed" title={seedNote || undefined}>
                seed supports
              </span>
            )}
          </div>
          {seedNote && (
            <span data-testid="seed-note" className="sr-only">
              {seedNote}
            </span>
          )}
          {proposed && !seedNote && (
            <span data-testid="seed-teaching-status" className="sr-only">
              {seedSupporting
                ? "Seed · supporting example"
                : "Seed · not used as an example"}
            </span>
          )}
          {proposed && (
            <span className="sr-only">Intended: {labelOf(proposed)}</span>
          )}
          <div className="diagnosis-actions">
            <button
              type="button"
              aria-label="Keep current"
              disabled={readOnly || !current}
              onClick={() =>
                current && onCorrection("keep", current, "current")
              }
            >
              Keep
            </button>
            <button
              type="button"
              className="diagnosis-use"
              disabled={readOnly || !alternative}
              onClick={() =>
                alternative &&
                onCorrection("replace", alternative, comparedSource)
              }
            >
              Use this entity
            </button>
            <button
              type="button"
              aria-label="No matching entity (NIL)"
              disabled={readOnly}
              onClick={() =>
                onCorrection(
                  "nil",
                  {
                    entity_id: "NIL",
                    uri: "NIL",
                    label: "NIL",
                    kg_source: "none",
                  },
                  "nil",
                )
              }
            >
              NIL
            </button>
            <button
              type="button"
              aria-expanded={searchOpen}
              onClick={() => setSearchOpen((value) => !value)}
            >
              Search
            </button>
            <button
              type="button"
              className="diagnosis-info"
              aria-label={details ? "Hide provenance" : "Show provenance"}
              aria-expanded={details}
              onClick={() => setDetails((value) => !value)}
            >
              <Info size={15} />
            </button>
          </div>
        </div>
        {searchOpen && (
          <form
            className="mt-1.5 flex gap-1"
            onSubmit={(event) => {
              event.preventDefault();
              if (query.trim()) search.mutate(query.trim());
            }}
          >
            <input
              aria-label="Search for an entity"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Entity name or ID"
              className="min-w-0 flex-1 border border-slate-300 px-2 py-1 text-[10px]"
            />
            <button
              type="submit"
              aria-label="Find entities"
              disabled={!query.trim() || search.isPending}
              className="bg-[#176ca6] px-2 text-[10px] font-semibold text-white disabled:opacity-40"
            >
              Find
            </button>
          </form>
        )}
        {searchOpen && search.error && (
          <p role="alert" className="text-[10px] text-red-700">
            Entity search failed.
          </p>
        )}
        {searchOpen && search.data && (
          <div
            className="mt-1 flex max-h-[54px] flex-wrap gap-1 overflow-auto"
            aria-label="Entity search results"
          >
            {search.data.map((entity) => (
              <button
                key={entity.uri}
                type="button"
                onClick={() => inspect(entity, "search")}
                className="max-w-full truncate rounded border border-slate-200 px-1.5 py-0.5 text-[9.5px] hover:border-[#176ca6]"
              >
                {labelOf(entity)}
              </button>
            ))}
          </div>
        )}
        {details && (
          <div
            data-testid="entity-provenance"
            className="mt-1 space-y-0.5 border-t border-slate-200 pt-1 text-[9.5px] text-slate-600"
          >
            <div>
              Source: {item.table_id} · row {item.row_index} · column{" "}
              {item.column_index}
            </div>
            <div>
              Current: {keyOf(current)} ·{" "}
              {current?.kg_source || "source unavailable"}
            </div>
            {compared && (
              <div>
                Alternative: {keyOf(compared)} ·{" "}
                {"kg_source" in compared
                  ? compared.kg_source
                  : "source unavailable"}
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  );
}

// ── EntityEvidenceCanvas.tsx ──────────────────────────────────────────────────────────────────
type EntityEvidenceCanvasProps = {
  item: AnnotationCase;
  /** Key of the candidate inspected for "Use this entity". */
  inspectedId: string | null;
  highlightedCandidateIds?: string[];
  linkedCells?: LinkedCellContext;
  onInspect: (candidate: PartitionCandidate) => void;
  onSourceFocus: (indices: number[]) => void;
  /** Highlight from the workspace: View 2 cells and candidates here. */
  onEvidenceFocus: (indices: number[], candidateIds: string[]) => void;
  /** The Enquiry Lens' boundary hypothesis for this cell, when it has one. */
  onHypothesis?: (hypothesis: BoundaryHypothesis | null) => void;
};

/**
 * View 3's one evidence visualization: the Enquiry Lens forks the selected mention into its
 * competing interpretations, from the recorded checks at once and the AI's validated findings when
 * they arrive.
 */
export function EntityEvidenceCanvas({
  item,
  inspectedId,
  highlightedCandidateIds = [],
  linkedCells,
  onInspect,
  onSourceFocus,
  onEvidenceFocus,
  onHypothesis,
}: EntityEvidenceCanvasProps) {
  const candidates = useMemo(() => partitionCandidates(item), [item]);
  return (
    <div className="evidence-canvas" data-testid="candidate-partition">
      <div className="canvas-body">
        <AiEvidenceDetective
          item={item}
          candidates={candidates}
          inspectedId={inspectedId}
          linkedCells={linkedCells}
          onInspect={onInspect}
          onFocus={onEvidenceFocus}
          onHypothesis={onHypothesis}
          onSourceFocus={onSourceFocus}
          highlightedCandidateIds={highlightedCandidateIds}
        />
      </div>
    </div>
  );
}

// ── AiEvidenceDetective.tsx ───────────────────────────────────────────────────────────────────
type AiEvidenceDetectiveProps = {
  item: AnnotationCase;
  candidates: PartitionCandidate[];
  inspectedId: string | null;
  onInspect: (candidate: PartitionCandidate) => void;
  /** Highlights source cells (View 2) and candidates; empty arrays clear it. */
  onFocus: (sourceIndices: number[], candidateIds: string[]) => void;
  /** Highlights the mention or a context cell in View 2. */
  onSourceFocus?: (indices: number[]) => void;
  /** Candidates the reviewer's current highlight points at. */
  highlightedCandidateIds?: string[];
  linkedCells?: LinkedCellContext;
  /** Reports the validated boundary hypothesis of the active question (or null) for View 4. */
  onHypothesis?: (hypothesis: BoundaryHypothesis | null) => void;
};

type Effect = LensWorkspace["candidate_effect"][number];
type Tone = "conflict" | "agree" | "names" | "reading" | "missing";
/** One finding: every relationship that starts from the same source cell, whatever check or KG property produced it. */
type Finding = {
  key: string;
  label: string;
  value: string;
  column: number | null;
  source: LensRelationship["left"]["source"];
  relations: LensRelationship[];
};
type Selection =
  | { kind: "finding"; key: string; candidate: string | null }
  | { kind: "candidate"; id: string }
  | { kind: "excluded" }
  | null;
type Phase = "waiting" | "investigating" | "ready" | "abstained" | "failed";

// One status per finding and candidate. A check marks facts that agree, never a correct entity.
const toneView: Record<Tone, { label: string; icon: ReactNode }> = {
  agree: { label: "Agrees", icon: <CircleCheck size={15} /> },
  conflict: { label: "Contradicts", icon: <CircleX size={15} /> },
  names: { label: "Names it", icon: <ArrowRight size={16} /> },
  reading: { label: "AI reading", icon: <Sparkles size={13} /> },
  missing: { label: "Unknown", icon: <Circle size={13} /> },
};
const priority: Tone[] = ["conflict", "agree", "names", "reading", "missing"];
const toneOf = (relation: LensRelationship): Tone =>
  relation.comparator === "reading"
    ? "reading"
    : relation.comparator === "names_this"
      ? "names"
      : ["differs", "rank_differs", "names_other", "check_conflict"].includes(
            relation.comparator,
          )
        ? "conflict"
        : "agree";
const ruleWords: Record<LensRelationship["comparator"], string> = {
  equal: "Source year matches the candidate's dated property",
  differs: "Source year differs from the candidate's dated property",
  same_name: "The name matches exactly",
  rank_match: "Taxon rank matches the column header",
  rank_differs: "Taxon rank differs from the column header",
  names_this: "The retrieved fact names this candidate",
  names_other: "The retrieved fact names another entity",
  check_match: "Recorded check matches",
  check_conflict: "Recorded check conflicts",
  reading: "AI interpretation only; no rule verifies this pair",
};
const challengeReasons: {
  reason: EvidenceChallenge["reason"];
  label: string;
}[] = [
  { reason: "misread_source", label: "Source misread" },
  { reason: "irrelevant_relationship", label: "Not relevant" },
  { reason: "different_evidence", label: "Other evidence" },
];
const wikidata = (id: string) => `https://www.wikidata.org/wiki/${id}`;
const short = (text: string) => text.split(/[,(;]/)[0].trim();
const overlapTerms = (value: string) =>
  new Set(
    value
      .toLowerCase()
      .match(/[a-z]{5,}/g)
      ?.map((word) => word.replace(/(?:ers?|ing|ed|s)$/, ""))
      .filter(
        (word) =>
          ![
            "americ",
            "canada",
            "quebec",
            "france",
            "compani",
            "former",
            "state",
            "nation",
            "district",
            "league",
            "season",
            "football",
            "japan",
            "japanese",
            "second",
            "level",
            "association",
          ].includes(word),
      ) ?? [],
  );

/** Seconds since the investigation started: real elapsed time, not invented backend progress. */
function useElapsed(running: boolean) {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    if (!running) return;
    const started = Date.now();
    setSeconds(0);
    const timer = window.setInterval(
      () => setSeconds(Math.floor((Date.now() - started) / 1000)),
      1000,
    );
    return () => window.clearInterval(timer);
  }, [running]);
  return seconds;
}

/**
 * View 3's evidence comparison: a compact categorical matrix. Rows are the same 2-3 evidence
 * dimensions (findings merged by source cell and named by what they compare); columns are the two
 * open interpretations under short names; each cell is one of four glyphs: agrees, contradicts,
 * no evidence, AI reading. A cell opens the source-to-Wikidata relation; one sentence sums up.
 * It renders at once from the recorded checks and takes the AI's validated findings when they arrive.
 */
export function AiEvidenceDetective({
  item,
  candidates,
  inspectedId,
  onInspect,
  onFocus,
  onSourceFocus,
  highlightedCandidateIds = [],
  linkedCells,
  onHypothesis,
}: AiEvidenceDetectiveProps) {
  const [chosenId, setChosenId] = useState<string | null>(null);
  const [challenging, setChallenging] = useState(false);
  const [challenge, setChallenge] = useState<EvidenceChallenge | null>(null);
  const [selection, setSelection] = useState<Selection>(null);
  const [disputed, setDisputed] = useState<Set<string>>(new Set());
  const [compareWith, setCompareWith] = useState<string | null>(null);
  const { data, isFetching, isError, refetch } = useEvidenceQuestions(
    item,
    candidates,
    challenge,
    linkedCells,
  );
  const questions = data?.questions ?? [];
  const active =
    questions.find((question) => question.id === chosenId) ?? questions[0];
  const baseline = useMemo(
    () => baselineWorkspace(item, candidates),
    [item, candidates],
  );
  const aiWorkspace = active?.workspace ?? null;
  // The hypothesis travels to View 4 only as a clue to test; it decides nothing here.
  const hypothesisKey = JSON.stringify(active?.boundary_hypothesis ?? null);
  useEffect(() => {
    onHypothesis?.(active?.boundary_hypothesis ?? null);
  }, [hypothesisKey]); // eslint-disable-line react-hooks/exhaustive-deps
  // Until (or unless) the AI answers, the same fork shows the recorded checks.
  const workspace = aiWorkspace
    ? withRecordedChecks(aiWorkspace, baseline)
    : baseline;
  const phase: Phase = aiWorkspace
    ? "ready"
    : isFetching
      ? "investigating"
      : isError || data?.mode === "unavailable"
        ? "failed"
        : data
          ? "abstained"
          : "waiting";
  const searching = phase === "waiting" || phase === "investigating";
  const elapsed = useElapsed(phase === "investigating");

  const found = new Map(
    (active?.found_candidates ?? []).map((facts) => [
      facts.id,
      {
        entity_id: facts.id,
        uri: `http://www.wikidata.org/entity/${facts.id}`,
        label: facts.label,
        description: facts.description,
        aliases: [],
        types: [],
        evidence: {},
        kg_source: "Wikidata (found by lookup)",
        isCurrent: false,
      } satisfies PartitionCandidate,
    ]),
  );
  const candidateOf = (id: string) =>
    candidates.find((candidate) => candidateKey(candidate) === id) ??
    found.get(id);
  const effects = workspace.candidate_effect;
  const relations = workspace.relationships ?? [];
  const isExcluded = (effect: Effect) =>
    effect.group === "ruled_out" && !disputed.has(effect.candidate_id);
  const excluded = effects.filter(isExcluded);
  const excludedIds = new Set(excluded.map((effect) => effect.candidate_id));
  const statusesOf = (id: string) =>
    relations.flatMap((relation) =>
      relation.members
        .filter((member) => member.candidate_id === id)
        .map((member) => member.status),
    );
  // Interpretations the evidence speaks to come first; a supported fact pair is not a verdict.
  const rank = (effect: Effect) => {
    const statuses = statusesOf(effect.candidate_id);
    return aiWorkspace?.assessment?.favored_candidate_id === effect.candidate_id
      ? -1
      : statuses.includes("supported")
        ? 0
        : statuses.length
          ? 1
          : effect.current
            ? 2
            : 3;
  };
  // Before the investigation returns, prefer a second interpretation whose description shares
  // specific vocabulary with the current link. This orders stored candidates; it proves nothing.
  const currentRecord = candidates.find((candidate) => candidate.isCurrent);
  const currentTerms = overlapTerms(
    `${currentRecord?.label ?? ""} ${currentRecord?.description ?? ""}`,
  );
  const relevance = (effect: Effect) => {
    if (aiWorkspace || effect.current || !currentRecord) return 0;
    const description = candidateOf(effect.candidate_id)?.description ?? "";
    return [...overlapTerms(description)].filter((term) =>
      currentTerms.has(term),
    ).length;
  };
  const remaining = effects
    .filter((effect) => !isExcluded(effect))
    .map((effect, index) => ({ effect, index }))
    .sort(
      (a, b) =>
        Number(b.effect.current) - Number(a.effect.current) ||
        rank(a.effect) - rank(b.effect) ||
        relevance(b.effect) - relevance(a.effect) ||
        a.index - b.index,
    )
    .map(({ effect }) => effect);

  // The two unresolved interpretations (the reviewer can swap the second).
  const picked = compareWith
    ? remaining.find((effect) => effect.candidate_id === compareWith)
    : undefined;
  const lead =
    picked && remaining[0]?.candidate_id === picked.candidate_id
      ? remaining[1]
      : remaining[0];
  const second =
    picked ??
    remaining.find((effect) => effect.candidate_id !== lead?.candidate_id);
  const branches = [lead, second].filter(
    (effect, index, all): effect is Effect =>
      Boolean(effect) &&
      all.findIndex((other) => other?.candidate_id === effect?.candidate_id) ===
        index,
  );
  const branchIds = new Set(branches.map((effect) => effect.candidate_id));

  // Findings: relationships merged by the source cell they start from, so a recorded name check and
  // the AI's name comparison of the same cell are one finding.
  const rowValues = Array.isArray(item.row_context.values)
    ? item.row_context.values.map((value) =>
        String(value ?? "")
          .trim()
          .toLowerCase(),
      )
    : [];
  // A recorded check without a column compares the row cell that holds its value.
  const columnOf = (end: LensRelationship["left"]) =>
    end.column ??
    (end.source === "existing_check" && end.value
      ? rowValues.indexOf(end.value.trim().toLowerCase())
      : -1);
  const findingMap = new Map<string, Finding>();
  for (const relation of relations) {
    const column = columnOf(relation.left);
    const key =
      column !== null && column >= 0
        ? `col:${column}`
        : `${relation.left.source}:${relation.left.label}:${relation.left.value}`;
    const finding = findingMap.get(key) ?? {
      key,
      label:
        column !== null && column >= 0
          ? headerOf(item, column)
          : relation.left.label,
      value: relation.left.value,
      column: column !== null && column >= 0 ? column : null,
      source: relation.left.source,
      relations: [],
    };
    if (relation.left.source === "row_cell" && relation.left.value)
      finding.value = relation.left.value;
    finding.relations.push(relation);
    findingMap.set(key, finding);
  }
  const findings = [...findingMap.values()];
  const verdict = (finding: Finding, ids: Set<string>) => {
    const hits = finding.relations.flatMap((relation) =>
      relation.members
        .filter((member) => ids.has(member.candidate_id))
        .map((member) => ({ relation, member })),
    );
    // A conflict outranks agreement; an AI reading never outranks a checked fact.
    const tone = hits.reduce<Tone>(
      (best, hit) =>
        priority.indexOf(toneOf(hit.relation)) < priority.indexOf(best)
          ? toneOf(hit.relation)
          : best,
      "missing",
    );
    return { tone, hits };
  };
  const toneFor = (finding: Finding, effect: Effect) =>
    verdict(finding, new Set([effect.candidate_id]));
  const isReading = (finding: Finding) =>
    finding.relations.every((relation) => relation.comparator === "reading");
  const readingOf = (finding: Finding, effect: Effect) =>
    toneFor(finding, effect).hits.find(
      (hit) => toneOf(hit.relation) === "reading",
    )?.member.value ?? "";
  // A finding discriminates when its status differs between the branches, or when the AI reads them differently.
  const discriminates = (finding: Finding) =>
    branches.length > 1
      ? new Set(branches.map((effect) => toneFor(finding, effect).tone)).size >
          1 ||
        (branches.every(
          (effect) => toneFor(finding, effect).tone === "reading",
        ) &&
          new Set(branches.map((effect) => readingOf(finding, effect))).size >
            1)
      : branches.length === 1 &&
        toneFor(finding, branches[0]).tone !== "missing";
  const shared = findings.filter(
    (finding) =>
      !discriminates(finding) &&
      branches.length > 1 &&
      branches.every((effect) => toneFor(finding, effect).tone !== "missing"),
  );
  // Checked facts first, AI readings after; findings that do not tell the branches apart stay folded.
  const contrastWeight = (finding: Finding) => {
    const tones = branches.map((effect) => toneFor(finding, effect).tone);
    if (tones.includes("conflict")) return 0;
    if (tones.includes("names")) return 1;
    if (tones.includes("agree")) return 2;
    return 3;
  };
  const contrast = findings
    .filter(discriminates)
    .sort((a, b) => contrastWeight(a) - contrastWeight(b));
  const factContrast = contrast.filter((finding) => !isReading(finding));
  const baselineQuestion =
    branches.length === 1
      ? `Does this row refer to “${item.surface_value}”?`
      : `Which entity does “${item.surface_value}” refer to?`;
  // The source line names the cells behind the leading findings.
  const shown = contrast.slice(0, 3);

  // Excluded candidates stay in one summary row until the reviewer opens its details.

  const tagOf = (effect: Effect) => {
    const description =
      candidateOf(effect.candidate_id)?.description?.toLowerCase() ?? "";
    const kind = /australian.+broadcast|broadcast.+australia/.test(description)
      ? "Australian broadcaster"
      : /american.+(?:broadcast|television network)/.test(description)
        ? "US network"
        : /electoral district/.test(description)
          ? "district"
          : /commune/.test(description)
            ? "commune"
            : /car brand|vehicle brand/.test(description)
              ? "car brand"
              : /broadcast|television network/.test(description)
                ? "broadcaster"
                : /automotive company|motor company/.test(description)
                  ? "company"
                  : /(?:league|football) season|season of/.test(description)
                    ? "season"
                    : /association football|football league|sports league/.test(
                          description,
                        )
                      ? "league"
                      : /family name|surname/.test(description)
                        ? "surname"
                        : short(description).split(/\s+/).slice(0, 2).join(" ");
    return effect.current
      ? `Current${kind ? ` · ${kind}` : ""}`
      : effect.group === "search_suggested"
        ? `Found${kind ? ` · ${kind}` : ""}`
        : kind || "Candidate";
  };
  const status = (effect: Effect) =>
    excludedIds.has(effect.candidate_id)
      ? effect.basis === "fact"
        ? "excluded by a checked fact"
        : "excluded by AI reading · open to question"
      : disputed.has(effect.candidate_id)
        ? "reinstated by you · not verified"
        : "not ruled out · not verified";

  const columnsOf = (effect: Effect) => [
    ...new Set(
      relations
        .filter((relation) =>
          relation.members.some(
            (member) => member.candidate_id === effect.candidate_id,
          ),
        )
        .flatMap((relation) =>
          relation.left.column !== null ? [relation.left.column] : [],
        ),
    ),
  ];
  const targetHeader = headerOf(item, item.column_index);
  const proposed = aiWorkspace?.assessment;
  const assessmentRelation = relations.find((relation) =>
    proposed?.relation_ids.includes(relation.id),
  );
  const favored =
    proposed?.outcome === "favors" && assessmentRelation && !disputed.size
      ? remaining.find(
          (effect) => effect.candidate_id === proposed.favored_candidate_id,
        )
      : undefined;
  // These are AI outcomes only after a validated workspace arrives. Pending, unavailable and
  // abstained results still show recorded checks, but cannot be called "insufficient evidence".
  const outcome =
    phase !== "ready"
      ? phase
      : favored
        ? "favors"
        : proposed?.outcome === "competing" ||
            (proposed?.outcome === "favors" && disputed.size > 0) ||
            (!proposed && contrast.length > 0)
          ? "competing"
          : "insufficient";
  const assessmentFinding = assessmentRelation
    ? findings.find((finding) =>
        finding.relations.some(
          (relation) => relation.id === assessmentRelation.id,
        ),
      )
    : undefined;
  const assumption = active && proposed?.assumption ? proposed.assumption : "";

  // Root: the mention and the context cells the shown findings rest on.
  const cited = shown.flatMap((finding) =>
    finding.column !== null && finding.column !== item.column_index
      ? [finding.column]
      : [],
  );
  const context = contextCells(item, cited);

  const selectFinding = (finding: Finding, effect: Effect | null) => {
    setSelection({
      kind: "finding",
      key: finding.key,
      candidate: effect?.candidate_id ?? null,
    });
    const hits = effect
      ? toneFor(finding, effect).hits
      : finding.relations.flatMap((relation) =>
          relation.members.map((member) => ({ relation, member })),
        );
    onFocus(
      finding.column !== null ? [finding.column] : [item.column_index],
      hits
        .map((hit) => hit.member.candidate_id)
        .concat(effect && !hits.length ? [effect.candidate_id] : []),
    );
  };
  const selectBranch = (effect: Effect) => {
    setSelection({ kind: "candidate", id: effect.candidate_id });
    const candidate = candidateOf(effect.candidate_id);
    if (candidate && !effect.current && !isExcluded(effect))
      onInspect(candidate);
    onFocus([...columnsOf(effect), item.column_index], [effect.candidate_id]);
  };
  const compare = (effect: Effect) => {
    setCompareWith(effect.candidate_id);
    selectBranch(effect);
  };
  const dispute = (reason: EvidenceChallenge["reason"]) => {
    if (!active) return;
    setChallenge({
      reason,
      previous_headline: active.headline,
      previous_relation: active.relation,
      previous_columns: active.source_indices,
    });
    setChosenId(null);
    setChallenging(false);
    setSelection(null);
    setDisputed(new Set());
    setCompareWith(null);
    onFocus([], []);
  };
  const toggleDisputed = (id: string) =>
    setDisputed((previous) => {
      const updated = new Set(previous);
      if (updated.has(id)) updated.delete(id);
      else updated.add(id);
      return updated;
    });
  const choose = (question: EvidenceQuestion) => {
    setChosenId(question.id);
    setCompareWith(null);
    onFocus(
      [...new Set([...question.source_indices, item.column_index])],
      question.candidate_ids,
    );
  };

  const shortFinding = (finding: Finding, tone: Tone) =>
    `${dimensionName(finding)} · ${tone === "missing" ? "no evidence" : tone === "conflict" ? "contradicts" : tone === "reading" ? "AI reading" : "agrees"}`;
  // Evidence dimensions: the same 2-3 findings for both candidates, named by what they compare.
  const DATING =
    /point in time|start time|end time|publication date|inception|date/i;
  const dimensionName = (finding: Finding) => {
    const comparators = finding.relations.map(
      (relation) => relation.comparator,
    );
    if (
      finding.column === item.column_index ||
      comparators.includes("same_name")
    )
      return "Name";
    if (
      comparators.some(
        (comparator) =>
          comparator === "rank_match" || comparator === "rank_differs",
      )
    )
      return "Taxon rank";
    const retrieved = finding.relations.find(
      (relation) =>
        (relation.right.source === "wikidata" ||
          relation.right.source === "related_entity") &&
        !/^(label|description|instance of|aliases?)$/i.test(
          relation.right.label,
        ),
    );
    if (retrieved)
      return DATING.test(retrieved.right.label)
        ? `${finding.label} year`
        : retrieved.right.label.replace(/^./, (letter) => letter.toUpperCase());
    return finding.label.replace(/\s+check$/i, "");
  };
  const dimensions = [
    ...contrast,
    ...shared,
    ...findings.filter(
      (finding) =>
        !contrast.includes(finding) &&
        !shared.includes(finding) &&
        branches.some((effect) => toneFor(finding, effect).tone !== "missing"),
    ),
  ].slice(0, 3);
  // Four states, one glyph each. "Names it" is verified agreement too.
  const stateOf = (finding: Finding, effect: Effect): Tone => {
    const tone = toneFor(finding, effect).tone;
    return tone === "names" ? "agree" : tone;
  };
  const glyph: Record<
    Exclude<Tone, "names">,
    { label: string; icon: ReactNode }
  > = {
    agree: { label: "Agrees", icon: <Check size={15} strokeWidth={2.6} /> },
    conflict: { label: "Contradicts", icon: <X size={15} strokeWidth={2.6} /> },
    missing: { label: "No evidence", icon: <CircleDashed size={14} /> },
    reading: { label: "AI reading", icon: <Sparkles size={14} /> },
  };
  const statesShown = new Set(
    dimensions.flatMap((finding) =>
      branches.map((effect) => stateOf(finding, effect)),
    ),
  );
  const cellButton = (finding: Finding, effect: Effect) => {
    const state = stateOf(finding, effect) as Exclude<Tone, "names">;
    const selected =
      selection?.kind === "finding" &&
      selection.key === finding.key &&
      selection.candidate === effect.candidate_id;
    return (
      <button
        type="button"
        className="ev-cell"
        data-state={state}
        data-active={selected}
        onClick={() => selectFinding(finding, effect)}
        aria-label={`${dimensionName(finding)} → ${effect.label}: ${glyph[state].label}`}
        title={`${dimensionName(finding)} · ${glyph[state].label}`}
      >
        {glyph[state].icon}
      </button>
    );
  };
  // Short column names, as in "American ABC" / "Australian ABC"; the full record is in the tooltip and detail.
  const kindOf = (effect: Effect) =>
    tagOf(effect)
      .replace(/^(Current|Found)( · )?/, "")
      .replace(/^Candidate$/, "");
  const shortName = (effect: Effect) => {
    const label = effect.label;
    const twin = branches.some(
      (other) =>
        other.candidate_id !== effect.candidate_id &&
        (other.label === label || other.label.startsWith(`${label} `)),
    );
    if (!twin && label.length <= 18) return label;
    const description = (
      candidateOf(effect.candidate_id)?.description ?? ""
    ).toLowerCase();
    const nation =
      description.match(
        /\b(american|australian|canadian|japanese|french|british)\b/,
      )?.[1] ??
      (
        {
          australia: "australian",
          "united states": "american",
          canada: "canadian",
          japan: "japanese",
          france: "french",
        } as Record<string, string>
      )[
        Object.keys({
          australia: 1,
          "united states": 1,
          canada: 1,
          japan: 1,
          france: 1,
        }).find((country) => description.includes(country)) ?? ""
      ];
    if (nation && label.length > 18)
      return `${nation[0].toUpperCase()}${nation.slice(1)} ${item.surface_value}`;
    const year = label.match(/\b(?:1[5-9]|20)\d{2}\b/)?.[0];
    const kind = kindOf(effect);
    if (year) return `${year} ${kind || "edition"}`;
    if (kind && `${label} ${kind}`.length <= 24) return `${label} ${kind}`;
    return kind ? `${kind[0].toUpperCase()}${kind.slice(1)}` : label;
  };
  const candidateHead = (effect: Effect) => (
    <button
      type="button"
      className="ev-candidate"
      data-active={
        (selectedCandidate?.candidate_id ?? inspectedId) === effect.candidate_id
      }
      data-cited={
        highlightedCandidateIds.includes(effect.candidate_id) || undefined
      }
      onClick={() => selectBranch(effect)}
      aria-label={`${effect.label}, ${status(effect)}`}
      title={`${effect.label}${candidateOf(effect.candidate_id)?.description ? ` · ${candidateOf(effect.candidate_id)?.description}` : ""}${effect.current ? " · current link" : ""}`}
    >
      {shortName(effect)}
      {favored?.candidate_id === effect.candidate_id && (
        <Sparkles
          className="ev-favored"
          size={12}
          aria-label="Better supported by this AI assessment"
        />
      )}
    </button>
  );
  const dimensionHead = (finding: Finding) => (
    <button
      type="button"
      className="ev-dimension"
      data-reading={isReading(finding)}
      onClick={() => selectFinding(finding, null)}
      title={`${finding.label} ${finding.value}`}
    >
      {dimensionName(finding)}
    </button>
  );
  // One short synthesis sentence; the assessment's own evidence links to its exact relation.
  const synthesis =
    !active && candidates.length === 1
      ? `One stored candidate; still unverified.${searching ? " Checking for alternatives." : ""}`
      : searching
        ? "Recorded checks shown while the AI investigates."
        : phase === "failed"
          ? "Recorded checks shown."
          : phase === "abstained"
            ? `${challenge ? "No different grounded AI question" : "No grounded AI question"}; recorded checks shown.`
            : remaining.length === 0
              ? "No candidate remains; try Search."
              : remaining.length === 1
                ? "One candidate remains; still unverified."
                : factContrast.length
                  ? "Competing interpretations; neither is verified."
                  : contrast.length
                    ? "Only an AI reading separates them."
                    : "No checked evidence separates them.";

  const selectedFinding =
    selection?.kind === "finding" ? findingMap.get(selection.key) : undefined;
  const selectedFor =
    selection?.kind === "finding" && selection.candidate
      ? effects.find((effect) => effect.candidate_id === selection.candidate)
      : undefined;
  const selectedCandidate =
    selection?.kind === "candidate"
      ? effects.find((effect) => effect.candidate_id === selection.id)
      : undefined;

  return (
    <section
      className="investigation contrast"
      data-testid="ai-evidence-detective"
      aria-label="Evidence comparison"
      data-mode={data?.mode}
      data-phase={phase}
    >
      {(searching || phase === "failed") && (
        <div className="inv-mode">
          <span className="inv-status" data-phase={phase} role="status">
            {searching ? (
              <>
                <i className="inv-spinner" aria-hidden="true" />
                Investigating
                {phase === "investigating" && elapsed > 0
                  ? ` · ${elapsed}s`
                  : ""}
              </>
            ) : data?.unavailable_reason === "policy" ||
              data?.unavailable_reason === "not_configured" ? (
              // Intentionally off: a quiet note, not an error with a Retry that cannot succeed.
              <span
                data-testid="ai-off-note"
                className="font-normal text-slate-500"
              >
                {data.unavailable_reason === "policy"
                  ? "AI assistant off for this source (not sent to a provider)"
                  : "AI assistant not configured"}
              </span>
            ) : (
              <>
                AI unavailable
                <button type="button" onClick={() => void refetch()}>
                  <RefreshCw size={13} />
                  Retry
                </button>
              </>
            )}
          </span>
        </div>
      )}
      {challenge && (
        <div className="inv-revised">
          Revised after your challenge{" "}
          <button
            type="button"
            onClick={() => {
              setChallenge(null);
              setChosenId(null);
              setSelection(null);
              onFocus([], []);
            }}
          >
            Back to original
          </button>
        </div>
      )}
      {/* The icon is the speaker; the bubble tail points back to it. */}
      <div
        className="inv-question"
        data-ai={Boolean(active)}
        role="group"
        aria-label={active ? "AI investigative question" : "Review question"}
      >
        {active ? (
          <BotMessageSquare
            size={17}
            className="inv-bot"
            aria-label="AI-drafted question"
          />
        ) : (
          <CircleHelp
            size={17}
            className="inv-bot"
            aria-label="Question based on recorded checks"
          />
        )}
        <div className="inv-question-bubble">
          {active ? (
            <>
              <button
                type="button"
                className="inv-headline"
                onClick={() => choose(active)}
                title={active.why}
              >
                {workspace.summary_status.headline}
              </button>
              {questions.length > 1 && (
                <span
                  className="inv-alts"
                  role="group"
                  aria-label="Investigative questions"
                >
                  {questions.map((question, index) => (
                    <button
                      key={question.id}
                      type="button"
                      aria-label={`Question ${index + 1}`}
                      aria-pressed={active?.id === question.id}
                      title={question.headline}
                      onClick={() => choose(question)}
                    >
                      {index + 1}
                    </button>
                  ))}
                </span>
              )}
            </>
          ) : (
            <p className="inv-headline" data-baseline="true">
              {baselineQuestion}
            </p>
          )}
        </div>
      </div>

      {/* Source, in one line. */}
      <p className="ev-source" aria-label="Source context">
        <span>Source:</span>
        <button
          type="button"
          onClick={() => onSourceFocus?.([item.column_index])}
        >
          {item.surface_value} · {targetHeader}
        </button>
        {context.slice(0, 1).map((cell) => (
          <button
            key={cell.index}
            type="button"
            onClick={() => onSourceFocus?.([cell.index])}
            title={`${cell.header}: ${cell.value}`}
          >
            · {cell.header}: {cell.value}
          </button>
        ))}
      </p>

      {branches.length === 0 ? (
        <p className="fork-empty">
          No candidate is stored for this cell
          {searching
            ? `; searching for entities named “${item.surface_value}”`
            : ""}
          .
        </p>
      ) : (
        <table className="ev-matrix" aria-label="Competing interpretations">
          <thead>
            <tr>
              <th scope="col" className="ev-corner">
                Evidence
              </th>
              {branches.map((effect) => (
                <th scope="col" key={effect.candidate_id}>
                  {candidateHead(effect)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {dimensions.map((finding) => (
              <tr key={finding.key}>
                <th scope="row">{dimensionHead(finding)}</th>
                {branches.map((effect) => (
                  <td key={effect.candidate_id}>
                    {cellButton(finding, effect)}
                  </td>
                ))}
              </tr>
            ))}
            {dimensions.length === 0 && (
              <tr>
                <td colSpan={branches.length + 1} className="ev-none">
                  No evidence relates them yet.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      )}
      {dimensions.length > 0 && (
        <div className="ev-legend" aria-hidden="true">
          <span className="ev-legend-title">Key</span>
          {(["agree", "conflict", "missing", "reading"] as const)
            .filter((state) => statesShown.has(state))
            .map((state) => (
              <span key={state} data-state={state}>
                {glyph[state].icon}
                {glyph[state].label}
              </span>
            ))}
        </div>
      )}

      <div
        className="ev-synthesis"
        data-outcome={outcome}
        aria-label={phase === "ready" ? "AI assessment" : "Evidence status"}
        aria-live="polite"
      >
        {searching ? (
          <LoaderCircle
            size={15}
            className="fork-open-icon-loading"
            aria-hidden="true"
          />
        ) : (
          <Sparkles size={15} aria-hidden="true" />
        )}
        {outcome === "favors" && favored ? (
          <div className="ev-synthesis-copy">
            <strong>Evidence favors {shortName(favored)}</strong>
            {assessmentFinding && (
              <span>
                Based on{" "}
                <button
                  type="button"
                  className="ev-synthesis-link"
                  onClick={() => selectFinding(assessmentFinding, favored)}
                >
                  {dimensionName(assessmentFinding).toLowerCase()}
                </button>
              </span>
            )}
            {assumption && <small>Assumption · {assumption}</small>}
          </div>
        ) : (
          <p>{synthesis}</p>
        )}
      </div>

      {(excluded.length > 0 || disputed.size > 0 || active) && (
        <div className="ev-footer">
          {challenging ? (
            <span
              className="inv-challenge-menu"
              role="group"
              aria-label="Question this check"
            >
              <span
                className="inv-challenge-claim"
                title="The interpretation this assessment depends on"
              >
                {workspace.challengeable_claim}
              </span>
              {challengeReasons.map((entry) => (
                <button
                  key={entry.reason}
                  type="button"
                  onClick={() => dispute(entry.reason)}
                >
                  {entry.label}
                </button>
              ))}
              <button
                type="button"
                className="inv-challenge-cancel"
                aria-label="Cancel"
                onClick={() => setChallenging(false)}
              >
                <X size={13} />
              </button>
            </span>
          ) : (
            <>
              {excluded.length > 0 && (
                <button
                  type="button"
                  className="ev-excluded"
                  onClick={() => setSelection({ kind: "excluded" })}
                  aria-label={`${excluded.length} excluded candidates`}
                >
                  {excluded.length} excluded
                </button>
              )}
              {disputed.size > 0 && (
                <button
                  type="button"
                  className="ev-excluded"
                  onClick={() => setDisputed(new Set())}
                >
                  <Undo2 size={12} />
                  Undo reinstatements
                </button>
              )}
              {active && (
                <Tooltip
                  arrow
                  describeChild
                  title={`Claim: ${workspace.challengeable_claim}`}
                >
                  <button
                    type="button"
                    className="inv-challenge-open"
                    onClick={() => setChallenging(true)}
                  >
                    <MessageSquareText size={14} />
                    Question this check
                  </button>
                </Tooltip>
              )}
            </>
          )}
        </div>
      )}

      {/* One detail view: exact properties, QIDs, provenance and the comparison rule. */}
      {selection && (
        <div className="lens-detail" aria-live="polite">
          <button
            type="button"
            className="lens-detail-close"
            aria-label="Close details"
            onClick={() => setSelection(null)}
          >
            <X size={14} />
          </button>
          {selectedCandidate &&
            (() => {
              const effect = selectedCandidate;
              const record = candidateOf(effect.candidate_id);
              return (
                <>
                  <p className="lens-detail-head">
                    <i
                      className="lens-mark"
                      data-kind={
                        excludedIds.has(effect.candidate_id)
                          ? effect.basis === "fact"
                            ? "fact"
                            : "ai"
                          : "open"
                      }
                      aria-hidden="true"
                    />
                    <strong>{effect.label}</strong>
                    <span>{status(effect)}</span>
                  </p>
                  {record?.description && (
                    <p className="lens-detail-text">{record.description}</p>
                  )}
                  {(effect.rule ||
                    (effect.reason &&
                      effect.reason !== "Recorded checks only")) && (
                    <p className="lens-detail-rule">
                      {effect.basis === "fact" && effect.rule
                        ? effect.rule
                        : effect.reason}
                    </p>
                  )}
                  <p className="lens-detail-source">
                    <a
                      href={wikidata(effect.candidate_id)}
                      target="_blank"
                      rel="noreferrer"
                    >
                      {effect.candidate_id}
                      <ExternalLink size={11} />
                    </a>{" "}
                    · {record?.kg_source || "source unknown"}
                    {record?.types?.length
                      ? ` · ${record.types.slice(0, 3).join(", ")}`
                      : ""}
                  </p>
                  {findings
                    .filter(
                      (finding) => toneFor(finding, effect).tone !== "missing",
                    )
                    .slice(0, 4).length > 0 && (
                    <div
                      className="lens-detail-candidate-evidence"
                      aria-label={`Evidence for ${effect.label}`}
                    >
                      {findings
                        .filter(
                          (finding) =>
                            toneFor(finding, effect).tone !== "missing",
                        )
                        .slice(0, 4)
                        .map((finding) => {
                          const tone = toneFor(finding, effect).tone;
                          return (
                            <button
                              key={finding.key}
                              type="button"
                              data-tone={tone}
                              onClick={() => selectFinding(finding, effect)}
                            >
                              {toneView[tone].icon}
                              <span>{shortFinding(finding, tone)}</span>
                              <ChevronRight size={12} />
                            </button>
                          );
                        })}
                    </div>
                  )}
                  {(effect.group === "ruled_out" ||
                    (!branchIds.has(effect.candidate_id) &&
                      !excludedIds.has(effect.candidate_id))) && (
                    <div className="lens-detail-actions">
                      {effect.group === "ruled_out" && (
                        <button
                          type="button"
                          onClick={() => toggleDisputed(effect.candidate_id)}
                        >
                          {disputed.has(effect.candidate_id) ? (
                            <>
                              <Undo2 size={13} />
                              Restore the exclusion
                            </>
                          ) : (
                            <>
                              <MessageSquareText size={13} />
                              Dispute this exclusion
                            </>
                          )}
                        </button>
                      )}
                      {!branchIds.has(effect.candidate_id) &&
                        !excludedIds.has(effect.candidate_id) && (
                          <button type="button" onClick={() => compare(effect)}>
                            Compare this one
                          </button>
                        )}
                    </div>
                  )}
                </>
              );
            })()}
          {selection.kind === "excluded" && (
            <>
              <p className="lens-detail-head">
                <i className="lens-mark" data-kind="fact" aria-hidden="true" />
                <strong>{excluded.length} excluded</strong>
                <span>each open to dispute</span>
              </p>
              <ul className="lens-detail-list">
                {excluded.map((effect) => (
                  <li key={effect.candidate_id}>
                    <button
                      type="button"
                      onClick={() =>
                        setSelection({
                          kind: "candidate",
                          id: effect.candidate_id,
                        })
                      }
                    >
                      <i
                        className="lens-mark"
                        data-kind={effect.basis === "fact" ? "fact" : "ai"}
                        aria-hidden="true"
                      />
                      <strong>{effect.label}</strong>
                      <span>
                        {effect.basis === "fact"
                          ? effect.rule || effect.reason
                          : effect.reason}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
          {selectedFinding && (
            <>
              <p className="lens-detail-head">
                <strong>
                  {selectedFinding.label} {selectedFinding.value}
                </strong>
                <span>
                  {selectedFinding.column !== null
                    ? "this row"
                    : selectedFinding.source === "existing_check"
                      ? "recorded check"
                      : "adjacent rows"}
                  {selectedFor ? ` → ${selectedFor.label}` : ""}
                </span>
              </p>
              {selectedFinding.relations.map((relation) => {
                const members = relation.members.filter(
                  (member) =>
                    !selectedFor ||
                    member.candidate_id === selectedFor.candidate_id,
                );
                if (!members.length) return null;
                const via =
                  relation.left.source === "existing_check"
                    ? "recorded check"
                    : relation.right.source === "wikidata"
                      ? "Wikidata, retrieved live"
                      : relation.right.source === "candidate_record"
                        ? "stored candidate record"
                        : relation.right.source === "related_entity"
                          ? "related entity, retrieved live"
                          : "";
                return (
                  <div
                    key={relation.id}
                    className="lens-detail-relation"
                    data-tone={toneOf(relation)}
                  >
                    <p className="lens-detail-rule">
                      {toneView[toneOf(relation)].icon}
                      {ruleWords[relation.comparator]}
                      {via && <span className="lens-detail-via">· {via}</span>}
                      {relation.right.entity_id ? (
                        <a
                          href={wikidata(relation.right.entity_id)}
                          target="_blank"
                          rel="noreferrer"
                        >
                          {relation.right.entity_label}{" "}
                          {relation.right.entity_id}
                          <ExternalLink size={11} />
                        </a>
                      ) : null}
                    </p>
                    <dl>
                      {members.map((member) => (
                        <div key={member.candidate_id}>
                          <dt>{member.label}</dt>
                          <dd>
                            <span>{relation.right.label}</span> {member.value}
                          </dd>
                          <a
                            href={wikidata(member.candidate_id)}
                            target="_blank"
                            rel="noreferrer"
                          >
                            {member.candidate_id}
                            <ExternalLink size={11} />
                          </a>
                        </div>
                      ))}
                    </dl>
                  </div>
                );
              })}
              {selectedFor &&
                toneFor(selectedFinding, selectedFor).tone === "missing" && (
                  <>
                    <p className="lens-detail-rule">
                      No retrieved or recorded fact relates {selectedFor.label}{" "}
                      to {selectedFinding.label}. Unknown: not agreement, not a
                      contradiction.
                    </p>
                    <p className="lens-detail-source">
                      Candidate:{" "}
                      <a
                        href={wikidata(selectedFor.candidate_id)}
                        target="_blank"
                        rel="noreferrer"
                      >
                        {selectedFor.candidate_id}
                        <ExternalLink size={11} />
                      </a>{" "}
                      ·{" "}
                      {candidateOf(selectedFor.candidate_id)?.kg_source ||
                        "source unknown"}
                    </p>
                  </>
                )}
            </>
          )}
        </div>
      )}
    </section>
  );
}
