import { Tooltip } from "@mui/material";
import { Bot, CircleDashed, Info, UserRound, UsersRound } from "lucide-react";
import type { ReactNode } from "react";
import { Summary } from "../../components/Disclosure";
import { labelKey, labelText } from "../../governance/decisionForm";
import { compareSource, panelSupport } from "../../governance/inspection";
import { candidateLabels, evidenceRows, sourceRoles, type SourceRole } from "../../governance/model";
import { ui } from "../../governance/ui";
import { entityName, roleName } from "../../governance/vocabulary";
import { cx } from "../../styles/boundaryUi";
import type { PlanCase, PlanLabel, PlanOccurrence } from "../../types";
import type { OverlayTarget } from "../petal-graph/consequence/consequenceModel";
import { TargetSwatch } from "./marks";

type Props = { caseData: PlanCase; occurrence: PlanOccurrence; legend: Map<string, OverlayTarget>; names: (source: string) => string };

const ROW = "grid grid-cols-[minmax(0,2fr)_minmax(0,3fr)] items-center gap-3 px-2.5 py-1";

/**
 * One mention's annotations side by side: one row per source (the annotation under review first,
 * then human references, the annotator panel's published counts, then other AI suggestions). An
 * entity is its View 4 swatch and name; the same letter means the same entity. NIL, no label and
 * (for a panel) no mention stay distinct. Definitions sit behind the info button; model scores, KB
 * ids and the AI's other candidates behind "Model details". Read-only.
 */
export function AnnotationComparison({ caseData, occurrence, legend, names }: Props) {
  const roles = sourceRoles(caseData);
  const rows = roles.filter((role) => role.kind !== "prediction").map((role) => ({ role, ...compareSource(caseData, occurrence, role) }));
  const suggestions = roles.filter((role) => role.kind === "prediction").map((role) => ({ role, ...compareSource(caseData, occurrence, role) })).filter((row) => row.label);
  const noReference = !roles.some((role) => role.kind === "reference");
  const support = panelSupport(caseData, occurrence);
  const spans = new Map<string, number>();
  for (const vote of occurrence.panel?.votes ?? []) spans.set(vote.surface, (spans.get(vote.surface) ?? 0) + vote.annotators);
  const states = new Set([...rows, ...suggestions].map((row) => row.state));

  const entity = (label: PlanLabel, testId?: string) => <span className="inline-flex min-w-0 items-center gap-2">
    <TargetSwatch target={legend.get(labelKey(label))} size={16} />
    <span data-testid={testId} title={labelText(label)} className="truncate text-[13.5px] font-semibold text-slate-800">{label.kind === "nil" ? "NIL" : entityName(label)}</span>
  </span>;
  const row = (item: { role: SourceRole; state: string; label: PlanLabel | null }) => (
    <li key={item.role.name} data-testid="comparison-row" data-source={item.role.name} data-state={item.state} data-current={item.state === "current" || undefined}
      className={cx(ROW, "rounded-md", item.state === "current" && "bg-[#eef5fc]")}>
      <SourceName icon={item.role.ai ? Bot : UserRound} title={`${roleName(item.role)}: ${names(item.role.name)}${item.role.description ? `\n${item.role.description}` : ""}`}>
        {names(item.role.name)}{item.state === "current" && <span className="ml-1.5 font-normal text-[#1f5fb0]">current</span>}
      </SourceName>
      {item.label ? entity(item.label, item.state === "current" ? "evidence-current" : "comparison-entity")
        : <span data-testid="evidence-unlabelled" className="inline-flex items-center gap-2 text-[13px] text-slate-500"><CircleDashed size={16} aria-hidden="true" className="text-slate-400" />No label</span>}
    </li>
  );

  return (
    <section data-testid="annotation-comparison" aria-label="Annotation comparison" className="mt-2">
      <div className="mb-1 flex items-center gap-1.5">
        <h4 className={cx("m-0", ui.label)}>Annotation comparison</h4>
        <Tooltip arrow placement="top" title={<HowToRead missing={states.has("missing")} nil={states.has("nil") || Boolean(support?.labels.some((entry) => entry.label.kind === "nil"))}
          noMention={Boolean(support?.unmarked)} panel={Boolean(support)} />}>
          <button type="button" data-testid="comparison-info" aria-label="How to read this comparison" className={cx("grid h-6 w-6 place-items-center rounded-full text-slate-400 hover:text-slate-700", ui.focus)}>
            <Info size={15} aria-hidden="true" />
          </button>
        </Tooltip>
      </div>
      <ul aria-label="What each source says about this mention" className="m-0 list-none space-y-0.5 p-0">
        {rows.slice(0, 1).map(row)}
        {noReference && <li data-testid="evidence-no-reference" className={cx(ROW, "text-[13px] text-slate-500")}>
          <SourceName icon={UserRound} muted>Human reference</SourceName><span>No human reference in this dataset</span>
        </li>}
        {rows.slice(1).map(row)}
        {support && <li data-testid="annotator-panel" data-disagreement={occurrence.panel!.disagreement} className={cx(ROW, "items-start")}>
          <SourceName icon={UsersRound} title={`${support.size} anonymous annotators; only their counts per label are published`}>Annotators</SourceName>
          <span className="flex min-w-0 flex-col gap-1">
            {support.labels.map((entry) => <span key={entry.key} data-testid="annotator-vote" data-annotators={entry.annotators} className="inline-flex min-w-0 items-center gap-2">
              <Count n={entry.annotators} size={support.size} color={legend.get(entry.key)?.color} />
              {entity(entry.label)}
            </span>)}
            {support.unmarked > 0 && <span data-testid="annotator-detection" data-unmarked={support.unmarked} className="inline-flex items-center gap-2 text-[13px] text-slate-600">
              <Count n={support.unmarked} size={support.size} hollow />No mention marked
            </span>}
            {spans.size > 1 && <span data-testid="annotator-span" className={ui.meta}>
              Spans differ: {[...spans.entries()].map(([text, n]) => `“${text}” ${n}`).join(" · ")}
            </span>}
          </span>
        </li>}
        {suggestions.map(row)}
      </ul>
      <ModelDetails caseData={caseData} occurrence={occurrence} names={names} />
    </section>
  );
}

function SourceName({ icon: Icon, title, muted = false, children }: { icon: typeof Bot; title?: string; muted?: boolean; children: ReactNode }) {
  return <span title={title} className={cx("inline-flex min-w-0 items-center gap-2 text-[13px]", muted ? "text-slate-500" : "font-medium text-slate-700")}>
    <Icon size={15} aria-hidden="true" className="shrink-0 text-slate-400" /><span className="truncate">{children}</span>
  </span>;
}

/** n of `size` as a short bar of cells and "n/size": counts only, never individual annotators. */
function Count({ n, size, color, hollow = false }: { n: number; size: number; color?: string; hollow?: boolean }) {
  return <span role="img" aria-label={`${n} of ${size} annotators`} className="inline-flex shrink-0 items-center gap-1.5">
    <span className="inline-flex gap-[2px]" aria-hidden="true">
      {Array.from({ length: size }, (_, index) => <span key={index} className={cx("h-3 w-1.5 rounded-[1px]", index >= n ? "bg-slate-200" : hollow && "border border-dashed border-slate-500")}
        style={index < n && !hollow ? { background: color ?? "#475569" } : undefined} />)}
    </span>
    <span className="w-7 text-[12px] tabular-nums text-slate-500">{n}/{size}</span>
  </span>;
}

/** Definitions, shown on demand and only those this mention needs. */
function HowToRead({ missing, nil, noMention, panel }: { missing: boolean; nil: boolean; noMention: boolean; panel: boolean }) {
  return <span className="block max-w-[19rem] space-y-1 text-[12.5px] leading-snug">
    <span className="block">The same letter and colour mean the same entity. Rows show who chose what, not which is correct.</span>
    {(noMention || nil) && <span data-testid="nil-vs-mention-note" className="block">
      {noMention && "No mention marked: those annotators did not select this span as an entity. "}
      NIL is different: the span is a mention, but no knowledge-base entity fits it.</span>}
    {missing && <span className="block">No label: that reference did not annotate this span.</span>}
    {panel && <span className="block">Annotator counts are the dataset's published totals; who chose what is not recorded.</span>}
  </span>;
}

/** Scores, KB ids and the AI's other candidates, closed by default. */
function ModelDetails({ caseData, occurrence, names }: Omit<Props, "legend">) {
  const rows = evidenceRows(caseData, occurrence);
  const candidates = candidateLabels(occurrence).filter((candidate) => !rows.some((row) => labelKey(row.label) === labelKey(candidate.label)));
  return <details data-testid="reference-sources-details" className="group">
    <Summary className="py-1.5">Model details{candidates.length > 0 && " · other candidates"} <span className="font-normal text-slate-500">{candidates.length > 0 && candidates.length}</span></Summary>
    <table className="w-full border-collapse text-[12.5px]" aria-label="Each source's label with its id and model score">
      <tbody>
        {rows.map((row) => (
          <tr key={`${row.kind}:${row.source}`} data-testid={`reference-label-${row.source}`} data-kind={row.kind} data-disagrees={row.differs || undefined}>
            <th scope="row" className="w-[42%] py-0.5 pr-2 text-left align-top font-medium text-slate-700">{names(row.source)} <span className="font-normal text-slate-500">{row.kind === "working" ? "current" : roleName(row).toLowerCase()}</span></th>
            <td className="py-0.5 align-top text-slate-700">{labelText(row.label)}{row.score !== null && <span className="ml-1.5 tabular-nums text-slate-500">score {row.score.toFixed(2)}</span>}</td>
          </tr>
        ))}
      </tbody>
    </table>
    {candidates.length > 0 && <div data-testid="reference-candidates" className={cx("mt-1.5", ui.meta)}>
      <p className="m-0">Other entities the AI considered:</p>
      <ul className="m-0 list-none p-0 text-slate-600">{candidates.slice(0, 8).map((candidate) => <li key={labelKey(candidate.label)}>{labelText(candidate.label)} <span className="tabular-nums text-slate-500">{names(candidate.source)} {candidate.score.toFixed(2)}</span></li>)}</ul>
      {candidates.length > 8 && <p className="m-0">and {candidates.length - 8} more</p>}
    </div>}
    {rows.some((row) => row.score !== null) && <p className={cx("m-0 mt-1.5", ui.meta)}>Scores are the model's own ranking scores, not calibrated probabilities.</p>}
  </details>;
}
