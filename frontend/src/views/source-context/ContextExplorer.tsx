import { useState } from "react";
import { Summary } from "../../components/Disclosure";
import { labelKey, labelText } from "../../governance/decisionForm";
import { currentLabel, evidenceRows, groupingByKey, groupingOptions, interpretations } from "../../governance/model";
import { ui } from "../../governance/ui";
import { entityName } from "../../governance/vocabulary";
import { cx } from "../../styles/boundaryUi";
import type { PlanCase, PlanOccurrence, PlanOutcome } from "../../types";
import type { OverlayTarget } from "../petal-graph/consequence/consequenceModel";
import { StatusChip } from "./DocumentReader";
import { TargetSwatch } from "./marks";
import { PhraseTree } from "./PhraseTree";

/** Below this many mentions a list says as much as a tree. */
const TREE_MIN = 6;

type Props = {
  caseData: PlanCase;
  occurrence: PlanOccurrence;
  outcomes: Map<string, PlanOutcome>;
  legend: Map<string, OverlayTarget>;
  names: (source: string) => string;
  groupingKey: string;
  setGroupingKey: (key: string) => void;
  highlight: { label: string; ids: string[] } | null;
  setHighlight: (highlight: { label: string; ids: string[] } | null) => void;
  open: boolean;
  setOpen: (open: boolean) => void;
  onSelect: (occurrenceId: string) => void;
};

type LineOrder = "text" | "after" | "before";
/** The words a line is sorted on (KWIC): lower-cased, the left side read outward from the mention. */
const sortKey = (member: PlanOccurrence, order: LineOrder) => order === "after"
  ? (member.context.right ?? "").trim().toLowerCase()
  : (member.context.left ?? "").trim().toLowerCase().split(/\s+/).reverse().join(" ");

/** One side of a keyword-in-context line: the left side clips at its start, so the words next to
 *  the mention always show. */
const Excerpt = ({ text, side }: { text: string; side: "left" | "right" }) => side === "left"
  ? <span className="block overflow-hidden text-ellipsis whitespace-nowrap text-slate-500" style={{ direction: "rtl" }}><bdi>{text.slice(-90)}</bdi></span>
  : <span className="block truncate text-slate-500">{text.slice(0, 90)}</span>;

/**
 * Distant reading of the same text across the population (NEREx's distant view; the Word Tree's
 * keyword-in-context): every mention as one line aligned on the mention, grouped by a label-free
 * context feature, each with its current target (View 4's colour and letter) and planned outcome;
 * or, for larger populations, a phrase tree of the words around it. Optional and collapsed by
 * default. Every line and branch links back to the source text and the selection.
 */
export function ContextExplorer(props: Props) {
  const { caseData, occurrence, outcomes, legend, names, groupingKey, setGroupingKey, highlight, setHighlight, open, setOpen, onSelect } = props;
  const [mode, setMode] = useState<"lines" | "tree">("lines");
  const [direction, setDirection] = useState<"after" | "before">("after");
  const [showAll, setShowAll] = useState(false);
  // Sorting lines on their neighbouring words puts repeated phrasings next to each other.
  const [order, setOrder] = useState<LineOrder>("text");
  const grouping = groupingByKey(caseData, groupingKey);
  const groups = interpretations(caseData, grouping);
  const lit = new Set(highlight?.ids ?? []);
  const filtering = Boolean(highlight) && !showAll;
  const treeAllowed = caseData.occurrences.length >= TREE_MIN;
  const documents = new Set(caseData.occurrences.map((item) => item.document_id)).size;
  const pick = (ids: string[], phrase: string) => {
    setShowAll(false);
    setHighlight({ label: `“${phrase}”`, ids });
    if (ids[0]) onSelect(ids[0]);
  };
  const segment = (active: boolean) => cx("rounded-md px-2.5 py-1 text-[12.5px] font-semibold", ui.focus, active ? "bg-white text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-800");

  return (
    <details data-testid="reference-across-contexts" open={open} onToggle={(event) => setOpen((event.target as HTMLDetailsElement).open)} className="group mt-3">
      <Summary>Same text elsewhere <span className="font-normal text-slate-500">{caseData.occurrences.length} mentions · {documents} {documents === 1 ? "document" : "documents"}</span></Summary>
      <div className="mt-1 flex flex-wrap items-center gap-2 text-[12.5px] text-slate-600">
        {treeAllowed && <span role="group" aria-label="Show as" className="inline-flex rounded-lg bg-slate-100 p-0.5">
          <button type="button" aria-pressed={mode === "lines"} data-testid="contexts-lines" className={segment(mode === "lines")} onClick={() => setMode("lines")}>Lines</button>
          <button type="button" aria-pressed={mode === "tree"} data-testid="contexts-tree" className={segment(mode === "tree")} onClick={() => setMode("tree")}>Phrase tree</button>
        </span>}
        {mode === "lines" || !treeAllowed ? <label className="inline-flex items-center gap-1.5">Group by
          <select data-testid="grouping-select" aria-label="Group mentions by" value={grouping.key} onChange={(event) => setGroupingKey(event.target.value)}
            className="rounded-md border border-slate-200 bg-white px-1.5 py-1 text-[12.5px]">
            {groupingOptions(caseData).map((option) => <option key={option.key} value={option.key}>{option.label}</option>)}
          </select>
        </label> : null}
        {(mode === "lines" || !treeAllowed) && <label className="inline-flex items-center gap-1.5">Sort
          <select data-testid="line-order" aria-label="Sort lines by" value={order} onChange={(event) => setOrder(event.target.value as LineOrder)}
            className="rounded-md border border-slate-200 bg-white px-1.5 py-1 text-[12.5px]">
            <option value="text">in text order</option>
            <option value="after">by the next words</option>
            <option value="before">by the previous words</option>
          </select>
        </label>}
        {mode === "tree" && treeAllowed && <span role="group" aria-label="Words" className="inline-flex rounded-lg bg-slate-100 p-0.5">
          <button type="button" aria-pressed={direction === "after"} className={segment(direction === "after")} onClick={() => setDirection("after")}>Words after</button>
          <button type="button" aria-pressed={direction === "before"} className={segment(direction === "before")} onClick={() => setDirection("before")}>Words before</button>
        </span>}
        {highlight && <span data-testid="elsewhere-filter" className="inline-flex items-center gap-1.5 text-[#155d8d]">{filtering ? `Showing ${lit.size}: ${highlight.label}` : `Highlighting: ${highlight.label}`}
          <button type="button" className={ui.link} onClick={() => setShowAll(!showAll)}>{filtering ? "show all" : "only these"}</button>
          <button type="button" className={ui.link} onClick={() => setHighlight(null)}>clear</button></span>}
      </div>

      {mode === "tree" && treeAllowed ? <div className="mt-2">
        <PhraseTree caseData={caseData} direction={direction} legend={legend} highlighted={lit} onPick={pick} />
        <p data-testid="tree-legend" className={cx("m-0 mt-1 flex flex-wrap items-center gap-x-3", ui.meta)}>
          <span>Branches: the literal {direction === "after" ? "next" : "previous"} words</span>
          <span className="inline-flex items-center gap-1"><span aria-hidden="true" className="flex h-[4px] w-5 overflow-hidden rounded-full">{[...legend.values()].slice(0, 2).map((target) => <span key={target.key} className="flex-1" style={{ background: target.color }} />)}</span>entities under review</span>
          <span className="inline-flex items-center gap-1"><span aria-hidden="true" className="h-1.5 w-1.5 rounded-full" style={{ background: ui.disagree }} />disagreement</span>
          <span>Pick a branch to highlight it</span>
        </p>
      </div> : <table className="mt-2 w-full table-fixed border-collapse text-[13px]" aria-label="The same text, grouped by context">
        <colgroup><col className="w-6" /><col /><col className="w-[6.5rem]" /><col /><col className="w-[4.75rem]" /></colgroup>
        {groups.map((group) => {
          const shown = group.occurrences.filter((member) => !filtering || lit.has(member.id));
          if (order !== "text") shown.sort((a, b) => sortKey(a, order).localeCompare(sortKey(b, order)));
          if (!shown.length) return null;
          return (
            <tbody key={group.value} data-testid={`context-group-${group.value}`} data-highlighted={group.occurrences.some((member) => lit.has(member.id)) || undefined}>
              <tr>
                <th colSpan={5} scope="rowgroup" className="pb-1 pt-2.5 text-left text-[12.5px] font-semibold text-slate-700">
                  <span className="inline-flex flex-wrap items-center gap-x-2 gap-y-0.5">{group.label}<span className="font-normal text-slate-400">{group.occurrences.length}</span>
                    {group.working.map((count) => <span key={count.key} className="inline-flex items-center gap-1 font-normal text-slate-500" title={labelText(count.label)}>
                      <TargetSwatch target={legend.get(count.key)} size={12} />{count.count}</span>)}
                    {group.sources.filter((source) => source.differs > 0).map((source) => <span key={source.source} data-testid={`context-group-differs-${source.source}`}
                      className="font-normal" style={{ color: ui.disagree }}>{names(source.source)} differs on {source.differs}</span>)}
                  </span>
                </th>
              </tr>
              {shown.map((member) => {
                const selected = member.id === occurrence.id;
                const differs = evidenceRows(caseData, member).some((row) => row.differs);
                const key = labelKey(currentLabel(caseData, member));
                return <tr key={member.id} data-testid={`reference-occurrence-${member.id}`} data-highlighted={lit.has(member.id) || undefined} aria-current={selected || undefined}
                  onClick={() => onSelect(member.id)} className={cx("cursor-pointer", selected ? "bg-[#eef5fc]" : lit.has(member.id) ? "bg-[#fff8eb]" : "hover:bg-slate-50")}>
                  <td className="py-1 pl-1" title={`Now: ${labelText(currentLabel(caseData, member))}`}><TargetSwatch target={legend.get(key)} size={13} /></td>
                  <td className="py-1"><Excerpt text={member.context.left ?? ""} side="left" /></td>
                  <td className="truncate px-1.5 py-1 text-center">
                    <button type="button" title={member.id} aria-label={`Open mention ${member.id}`} onClick={(event) => { event.stopPropagation(); onSelect(member.id); }}
                      className={cx("max-w-full truncate rounded px-0.5 font-semibold text-slate-900 hover:underline", ui.focus)}>{member.surface}</button>
                  </td>
                  <td className="py-1"><Excerpt text={member.context.right ?? ""} side="right" /></td>
                  <td className="py-1 text-right"><span className="inline-flex items-center gap-1.5">
                    {differs && <span className="h-1.5 w-1.5 rounded-full" style={{ background: ui.disagree }} title="A source disagrees" />}
                    {outcomes.get(member.id)?.status !== "retained" && <StatusChip outcome={outcomes.get(member.id)} />}</span></td>
                </tr>;
              })}
            </tbody>
          );
        })}
      </table>}
      <p className="sr-only">Current targets: {[...legend.values()].map((target) => `${target.letter} ${target.text}`).join(", ")}.{` ${entityName(currentLabel(caseData, occurrence))} is under review here.`}</p>
    </details>
  );
}
