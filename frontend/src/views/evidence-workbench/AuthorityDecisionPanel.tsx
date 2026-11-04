import { conditionText, contextParts, unitOf } from "../../governance/medium";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  Bot,
  Check,
  CircleSlash,
  Eye,
  FileText,
  Globe2,
  Info,
  Layers,
  Plus,
  RotateCcw,
  Scale,
  Search,
  Split,
  Target,
  UserRound,
  UsersRound,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Summary } from "../../components/Disclosure";
import { useGovernance } from "../../governance/context";
import {
  actionKinds,
  buildDraft,
  describeDecision,
  emptyForm,
  KIND_CHOICE,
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
  type DecisionForm,
  type GroupScope,
  type KindId,
  type LabelOption,
  type ScopeChoice,
} from "../../governance/decisionForm";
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
import { ui } from "../../governance/ui";
import {
  entityName,
  roleName,
  useSourceNames,
} from "../../governance/vocabulary";
import { referencePlanApi } from "../../services/referencePlanApi";
import { cx } from "../../styles/boundaryUi";
import type {
  PlanCase,
  PlanLabel,
  PlanOccurrence,
  ReferenceDecision,
  RepairPlan,
} from "../../types";
import {
  targetLegend,
  type OverlayTarget,
} from "../petal-graph/consequence/consequenceModel";
import { Pips, TargetSwatch } from "../source-context/marks";
import { ConsequenceSummary } from "./ConsequenceSummary";

const field =
  "w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-[13.5px] font-normal focus:border-[#176ca6] focus:outline-none";
const chip = (active: boolean) =>
  cx(
    "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[12.5px]",
    ui.focus,
    active
      ? "border-[#1f5fb0] bg-[#e8f1fa] font-semibold text-[#123f73]"
      : "border-slate-200 bg-white text-slate-700 hover:border-slate-400",
  );
const quiet =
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
  const matching = candidates.filter(
    (item) =>
      !needle ||
      entityName(item.label).toLowerCase().includes(needle) ||
      (item.label.id ?? "").toLowerCase() === needle,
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
      {candidates.length > SHOWN_CANDIDATES && (
        <label className="mb-1 flex items-center gap-2 rounded-md px-2 py-1 shadow-[inset_0_0_0_1px_#e2e8f0]">
          <Search size={14} className="text-slate-400" aria-hidden="true" />
          <input
            data-testid="candidate-search"
            aria-label="Search candidate entities"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search"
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
              {item.ai ? (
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
          className={cx(field, "mt-1")}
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
}: {
  caseData: PlanCase;
  occurrence: PlanOccurrence;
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
  // Valid targets beyond the sources' own labels: the AI's other candidates and entities only annotators chose.
  const extraOptions = useMemo(() => {
    const own = new Set(
      labelOptions(caseData, occurrence).map((option) => option.key),
    );
    const extra = new Map<
      string,
      LabelOption & { source?: string; score?: number }
    >();
    for (const target of targets)
      if (!own.has(target.key))
        extra.set(target.key, {
          key: target.key,
          label: target.label,
          sources: [],
        });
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
  }, [caseData, occurrence, targets]);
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
    if (!amend || amend.nonce === applied.current || amend.anchor !== occurrence.id) return;
    applied.current = amend.nonce;
    const change = amend.amendment;
    if (change.kind === "exceptions")
      setForm((now) => ({ ...now, exceptions: [...new Set([...now.exceptions, ...change.add])] }));
    else {
      if (change.grouping_key) governance.setGroupingKey(change.grouping_key);
      setForm((now) => ({ ...now, scope: change.scope }));
    }
  }, [amend, occurrence.id, governance]);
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
              className={cx(quiet, "ml-1")}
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
            className={cx("col-span-2 justify-self-start py-0.5", quiet)}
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
          className={cx(field, "mt-1.5")}
          value={form.contextText}
          onChange={(event) => update({ contextText: event.target.value })}
        />
      )}
      {form.scope === "corpus" && (
        <textarea
          aria-label="Justification for applying to every mention"
          placeholder={`Why one decision should govern every “${occurrence.surface}” (required)`}
          className={cx(field, "mt-1.5")}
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
                quiet,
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
              <span className="min-w-0 leading-snug">{sentence}</span>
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
            className={cx(field, "mt-1.5 !border-[#cbddec] !bg-white")}
            value={form.rationale}
            onChange={(event) => update({ rationale: event.target.value })}
            placeholder={
              guideline
                ? "Guideline, source or evidence supporting this choice"
                : "Choose a reason above or write your own (required)"
            }
          />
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
                              …{member ? contextParts(member).before.slice(-16) : ""}{" "}
                              <strong className="text-slate-700">
                                {member?.surface}
                              </strong>{" "}
                              {member ? contextParts(member).after.slice(0, 16) : ""}…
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
          className="min-w-0 truncate text-[12px] text-slate-500"
          title="Saving records a versioned decision you can undo; it never changes an annotation. Applying repairs is not available in this prototype."
        >
          {previewed
            ? "Saving records a decision; annotations stay unchanged"
            : ""}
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
export function AuthorityDecisionPanel() {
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
  useEffect(() => { setDraftAnchor?.(anchor); }, [anchor, setDraftAnchor]);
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
  const elsewhere = formId !== selectedOccurrenceId ? caseData.occurrences.find((item) => item.id === selectedOccurrenceId) : undefined;
  const active = decisions.filter(
    (decision) => decision.status === "active",
  ).length;
  return (
    <div data-testid="authority-decision-panel" className="pb-1">
      {occurrence && elsewhere && (
        <p data-testid="draft-elsewhere" className="m-0 mb-1.5 flex flex-wrap items-baseline gap-x-2 rounded-md bg-sky-50 px-2.5 py-1 text-[12px] text-slate-700">
          <span>Previewing a draft for this mention; you are inspecting another “{elsewhere.surface}”.</span>
          <button type="button" data-testid="discard-draft" className="font-semibold text-[#155d8d] underline underline-offset-2" onClick={() => governance.setDraft(null)}>
            Discard draft
          </button>
        </p>
      )}
      {occurrence ? (
        <DecisionForm
          key={occurrence.id}
          caseData={caseData}
          occurrence={occurrence}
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
                </span>
                <span className="flex shrink-0 gap-1.5">
                  <button
                    type="button"
                    aria-label={`Undo last change to ${decision.id}`}
                    disabled={decision.version < 2 || undo.isPending}
                    onClick={() => undo.mutate(decision)}
                    className={quiet}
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
                    className={quiet}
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
                    className={quiet}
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
