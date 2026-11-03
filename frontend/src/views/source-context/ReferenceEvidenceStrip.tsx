import { useEffect, useMemo, useRef, useState } from "react";
import { Summary } from "../../components/Disclosure";
import { labelKey, labelText } from "../../governance/decisionForm";
import { useGovernance } from "../../governance/context";
import { candidateLabels, evidenceRows } from "../../governance/model";
import { ui } from "../../governance/ui";
import { roleName, useSourceNames } from "../../governance/vocabulary";
import { cx, scrollThin } from "../../styles/boundaryUi";
import { targetLegend } from "../petal-graph/consequence/consequenceModel";
import { ContextExplorer } from "./ContextExplorer";
import { DocumentReader } from "./DocumentReader";
import { InterpretationAlignment } from "./InterpretationAlignment";

/**
 * View 2 for a governed text region: what the original context says, and why the annotations
 * disagree. Three layers, from close to distant reading:
 * 1. the document reader (the selected mention in its real text, the population's other mentions
 *    marked, hover to inspect, click to select);
 * 2. the interpretations, grouped by proposed target and aligned by source;
 * 3. on demand, the same text elsewhere: aligned lines or a phrase tree.
 * Advanced provenance (every source's label and score, the AI's other candidates) is in "More
 * evidence". Read-only: decisions are made in View 3; selection and highlights are shared with
 * Views 3 and 4. Works with no, one or several human references and with annotator panels.
 */
export function ReferenceEvidenceStrip() {
  const governance = useGovernance();
  const highlightKey = governance?.highlight?.ids.join("|") ?? "";
  // A pattern (View 1) or petal (View 4) chosen elsewhere opens "Same text elsewhere", filtered to it.
  const [elsewhereOpen, setElsewhereOpen] = useState(false);
  useEffect(() => { if (highlightKey) setElsewhereOpen(true); }, [highlightKey]);
  const names = useSourceNames();
  // A newly selected mention is read from the top of its text.
  const scroller = useRef<HTMLDivElement>(null);
  const selectedId = governance?.selectedOccurrenceId;
  useEffect(() => { if (scroller.current) scroller.current.scrollTop = 0; }, [selectedId]);
  const caseData = governance?.caseData;
  const legend = useMemo(() => (caseData ? targetLegend(caseData) : new Map()), [caseData]);
  if (!governance) return null;
  const { plan, selectOccurrence, groupingKey, setGroupingKey, highlight, setHighlight } = governance;
  if (!caseData) return <div className="px-4 py-3 text-[13px] text-slate-500">Loading the source…</div>;
  const occurrence = caseData.occurrences.find((item) => item.id === selectedId);
  if (!occurrence) return null;
  const outcomes = new Map((plan?.outcomes ?? []).map((outcome) => [outcome.occurrence_id, outcome]));
  const rows = evidenceRows(caseData, occurrence);
  const candidates = candidateLabels(occurrence).filter((candidate) => !rows.some((row) => labelKey(row.label) === labelKey(candidate.label)));
  return (
    <div ref={scroller} data-testid="reference-evidence" className={cx("min-h-0 overflow-auto px-5 pb-4", scrollThin)}>
      <DocumentReader caseData={caseData} occurrence={occurrence} outcomes={outcomes} legend={legend} names={names}
        groupingKey={groupingKey} previewing={governance.previewing} highlighted={new Set(highlight?.ids ?? [])} onSelect={selectOccurrence} />
      <InterpretationAlignment caseData={caseData} occurrence={occurrence} legend={legend} names={names} />
      <ContextExplorer caseData={caseData} occurrence={occurrence} outcomes={outcomes} legend={legend} names={names}
        groupingKey={groupingKey} setGroupingKey={setGroupingKey} highlight={highlight} setHighlight={setHighlight}
        open={elsewhereOpen} setOpen={setElsewhereOpen} onSelect={selectOccurrence} />
      <details data-testid="reference-sources-details" className="group">
        <Summary>More evidence <span className="font-normal text-slate-500">{rows.length} {rows.length === 1 ? "source" : "sources"}{candidates.length ? ` · ${candidates.length} other AI candidates` : ""}</span></Summary>
        <table className="w-full border-collapse text-[13px]" aria-label="What each source says about this mention">
          <tbody>
            {rows.map((row) => (
              <tr key={`${row.kind}:${row.source}`} data-testid={`reference-label-${row.source}`} data-kind={row.kind} data-disagrees={row.differs || undefined}>
                <th scope="row" className="w-[42%] py-1 pr-2 text-left align-top font-semibold text-slate-700">{names(row.source)} <span className="font-normal text-slate-500">{row.kind === "working" ? "under review" : roleName(row).toLowerCase()}</span></th>
                <td className={cx("py-1 align-top", row.differs ? ui.differs : "text-slate-700")}>{labelText(row.label)}{row.score !== null && <span className="ml-1 font-normal text-slate-500">score {row.score.toFixed(2)}</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {candidates.length > 0 && <div data-testid="reference-candidates" className={cx("mt-1.5", ui.meta)}>
          <p className="m-0">Other entities the AI considered (scores are the model's own, not probabilities):</p>
          <ul className="m-0 list-none p-0 text-slate-600">{candidates.slice(0, 8).map((candidate) => <li key={labelKey(candidate.label)}>{labelText(candidate.label)} <span className="text-slate-500">{names(candidate.source)} {candidate.score.toFixed(2)}</span></li>)}</ul>
        </div>}
      </details>
    </div>
  );
}
