import { useState } from "react";
import { labelText } from "../../governance/decisionForm";
import { sourceRoles } from "../../governance/model";
import { interpretationTargets } from "../../governance/textModel";
import { ui } from "../../governance/ui";
import { entityName, roleName } from "../../governance/vocabulary";
import { cx } from "../../styles/boundaryUi";
import type { PlanCase, PlanLabel, PlanOccurrence } from "../../types";
import type { OverlayTarget } from "../petal-graph/consequence/consequenceModel";
import { Pips, SourceMark, TargetSwatch } from "./marks";

type Props = { caseData: PlanCase; occurrence: PlanOccurrence; legend: Map<string, OverlayTarget>; names: (source: string) => string };

/**
 * The interpretations of one mention, grouped by proposed target rather than listed per source
 * (after AnnoXplorer's comparison of aligned annotator bands): one card per target with the
 * sources that choose it, so agreement reads as several marks on one card and disagreement as
 * marks split across cards. The target under review comes first. Source kind is the mark's shape
 * (circle = human, diamond = AI); anonymous annotators are pips. A card opens its provenance.
 * Support says who chose a target, not which is right.
 *
 * For an annotator panel, whether there is a mention at all is shown apart from which entity:
 * marking nothing is "not a mention", which is not NIL.
 */
export function InterpretationAlignment({ caseData, occurrence, legend, names }: Props) {
  const [open, setOpen] = useState<string | null>(null);
  const targets = interpretationTargets(caseData, occurrence);
  const roles = sourceRoles(caseData);
  const references = Object.keys(caseData.references).filter((name) => name !== caseData.working_reference && !roles.find((role) => role.name === name)?.ai);
  const unlabelled = references.filter((name) => !occurrence.references[name]);
  const panel = occurrence.panel;
  const unmarked = panel ? panel.size - panel.marked_by : 0;
  const spans = new Map<string, number>();
  for (const vote of panel?.votes ?? []) spans.set(vote.surface, (spans.get(vote.surface) ?? 0) + vote.annotators);
  const current = targets.find((target) => target.current);

  return (
    <section data-testid="evidence-comparison" aria-label="Interpretations of this mention" className="mt-3">
      <h4 className={cx("m-0 mb-2", ui.label)}>Entity interpretations <span className="ml-1 font-normal text-slate-500">(who suggests what)</span></h4>

      {panel && <div data-testid="annotator-panel" data-disagreement={panel.disagreement}
        className="mb-3 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <span className="text-[13px] font-semibold text-slate-800">Did reviewers mark this as an entity?</span>
          <Pips n={panel.marked_by} size={panel.size} label={`${panel.marked_by} of ${panel.size} annotators marked a mention`} />
        </div>
        <p data-testid="annotator-detection" data-unmarked={unmarked} className="m-0 mt-1 text-[13px] leading-relaxed text-slate-700">
          <strong>{panel.marked_by} of {panel.size} marked it</strong> as an entity mention.
          {unmarked > 0 && <> <strong className="text-amber-800">{unmarked} did not select this span.</strong></>}
        </p>
        {spans.size > 1 && <p data-testid="annotator-span" className="m-0 mt-1 text-[12px] text-slate-600">
          Different text spans were selected: {[...spans.entries()].map(([text, n]) => <span key={text} className="mr-2 inline-block">“{text}” ({n})</span>)}
        </p>}
        {unmarked > 0 && <details className="group mt-1.5 text-[12px] text-slate-600">
          <summary className="cursor-pointer font-medium text-[#155d8d]">What does this disagreement mean?</summary>
          <p data-testid="nil-vs-mention-note" className="m-0 mt-1 leading-relaxed">
            Not marking a span means the reviewer did not identify it as an entity mention. This is different from NIL: a mention that was identified, but has no suitable entity link. This editor cannot remove a mention.
          </p>
        </details>}
      </div>}

      <ul aria-label="Who proposes which entity" className="m-0 list-none space-y-1 p-0">
        {targets.map((target) => {
          const isOpen = open === target.key;
          return <li key={target.key} data-testid="interpretation-target" data-current={target.current || undefined} data-sources={target.sources.map((s) => s.source).join(",")}
            data-annotators={target.annotators}
            className={cx("rounded-lg px-3 py-2", target.current ? "bg-[#eef5fc] shadow-[inset_3px_0_0_#1f5fb0]" : "bg-slate-50")}>
            <button type="button" aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : target.key)}
              className={cx("flex w-full items-start gap-2.5 text-left", ui.focus)}>
              <TargetSwatch target={legend.get(target.key)} />
              <span className="flex min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-0.5">
                <span className="inline-flex flex-wrap items-baseline gap-x-2">
                  <strong data-testid={target.current ? "evidence-current" : undefined} title={labelText(target.label)}
                    className={cx("text-[14px] leading-snug", target.current ? "font-semibold text-slate-900" : "font-semibold text-slate-800")}>{entityName(target.label)}</strong>
                  {target.current && <span className="text-[12px] font-medium text-[#1f5fb0]">Current annotation</span>}
                </span>
                <span className="inline-flex flex-wrap items-center gap-x-3 gap-y-0.5">
                  {target.sources.map((source) => {
                    const role = roles.find((item) => item.name === source.source);
                    return <span key={source.source} data-testid="target-source" data-source={source.source} title={role ? roleName(role) : undefined}
                      className="inline-flex items-center gap-1 text-[12.5px] text-slate-600"><SourceMark ai={source.ai} size={9} />{names(source.source)}</span>;
                  })}
                  {target.annotators > 0 && panel && <span data-testid="annotator-vote" data-annotators={target.annotators} className="inline-flex items-center gap-1.5 text-[12.5px] text-slate-600">
                    <Pips n={target.annotators} size={panel.size} label={`${target.annotators} of ${panel.size} annotators chose this`} />{target.annotators} of {panel.size} annotators</span>}
                </span>
              </span>
            </button>
            {isOpen && <Provenance target={target} roles={roles} names={names} panelSize={panel?.size} />}
          </li>;
        })}
      </ul>

      <div className={cx("mt-1.5 space-y-0.5", ui.meta)}>
        {unlabelled.map((name) => <p key={name} data-testid="evidence-unlabelled" className="m-0">{names(name)} (human reference): no label for this mention.</p>)}
        {references.length === 0 && <p data-testid="evidence-no-reference" className="m-0">No human reference in this dataset{targets.length > 1 || current?.sources.length !== 1 ? "." : "; corrections can come from the AI's other candidates."}</p>}
        {targets.length > 1 && <p className="m-0">Marks show who chose each entity, not which one is correct.</p>}
      </div>
    </section>
  );
}

function Provenance({ target, roles, names, panelSize }: {
  target: { label: PlanLabel; sources: Array<{ source: string; ai: boolean; score: number | null }>; annotators: number };
  roles: ReturnType<typeof sourceRoles>; names: (source: string) => string; panelSize?: number;
}) {
  return <ul data-testid="target-provenance" className={cx("m-0 mt-1.5 ml-7 list-none space-y-0.5 pl-0.5", ui.meta)}>
    <li className="text-slate-600">{labelText(target.label)}</li>
    {target.sources.map((source) => {
      const role = roles.find((item) => item.name === source.source);
      return <li key={source.source} className="flex items-center gap-1.5"><SourceMark ai={source.ai} size={8} />
        <span><span className="text-slate-700">{role ? roleName(role) : "Source"}: {names(source.source)}</span>
          {source.score !== null && <> · model score {source.score.toFixed(2)} (not a probability)</>}
          {role?.description ? ` — ${role.description}` : ""}</span></li>;
    })}
    {target.annotators > 0 && <li>{target.annotators} of {panelSize} anonymous annotators chose it</li>}
  </ul>;
}
