import { useMemo } from "react";
import { ChevronDown } from "lucide-react";
import { labelKey } from "../../governance/decisionForm";
import { currentLabel, evidenceRows } from "../../governance/model";
import { ui } from "../../governance/ui";
import { entityName } from "../../governance/vocabulary";
import { cx } from "../../styles/boundaryUi";
import type { PlanCase, PlanOccurrence } from "../../types";
import type { OverlayTarget } from "../petal-graph/consequence/consequenceModel";

type Props = {
  caseData: PlanCase;
  occurrence: PlanOccurrence;
  legend: Map<string, OverlayTarget>;
  highlighted: Set<string>;
  onSelect: (occurrenceId: string) => void;
};

/** A mention's index within its document (ids end in it), for in-text order. */
const indexOf = (item: PlanOccurrence) => Number(item.id.split(":").pop()) || 0;

/**
 * Where this review item's mentions are: one tick per mention, in text order, grouped by document
 * (a document's width is its share of mentions). Tick colour is the entity under review (View 4's
 * colours); an amber dot marks a mention where a source disagrees; the selected mention is tall and
 * outlined; its document is shaded. Click a tick to read that mention.
 */
export function MentionStrip({ caseData, occurrence, legend, highlighted, onSelect }: Props) {
  const documents = useMemo(() => {
    const byDocument = new Map<string, PlanOccurrence[]>();
    for (const item of caseData.occurrences) byDocument.set(item.document_id, [...(byDocument.get(item.document_id) ?? []), item]);
    return [...byDocument].map(([id, items]) => ({ id, title: items[0].document_title || id, items: items.sort((a, b) => indexOf(a) - indexOf(b)) }));
  }, [caseData]);
  const disputed = useMemo(() => new Set(caseData.occurrences.filter((item) => evidenceRows(caseData, item).some((row) => row.differs)).map((item) => item.id)), [caseData]);
  if (caseData.occurrences.length < 2) return null;
  const gap = documents.length > 40 ? "gap-px" : "gap-[3px]";
  return <details data-testid="mention-strip-details" className="group mt-2 rounded-lg border border-slate-200/80 bg-slate-50/70 px-3 py-2">
    <summary className={cx("flex cursor-pointer list-none items-center justify-between gap-2 text-[12.5px] font-medium text-slate-700 [&::-webkit-details-marker]:hidden", ui.focus)}>
      <span>Where else does “{occurrence.surface}” appear? <span className="font-normal text-slate-500">{caseData.occurrences.length} mentions · {documents.length} documents</span></span>
      <ChevronDown size={15} aria-hidden="true" className="shrink-0 text-slate-500 transition-transform group-open:rotate-180" />
    </summary>
    <p className="mb-2 mt-2 text-[12px] leading-snug text-slate-500">Each mark is one mention, grouped by document. The colour is its current entity; an amber dot signals source disagreement. Select a mark to inspect it.</p>
    <div role="group" aria-label="This item's mentions, by document" data-testid="mention-strip" className={cx("flex h-[18px] items-end", gap)}>
      {documents.map((document) => {
        const here = document.id === occurrence.document_id;
        return <div key={document.id} data-testid="strip-document" data-current={here || undefined} title={document.title}
          className={cx("flex h-full min-w-[3px] items-end gap-px rounded-[3px] px-px", here ? "bg-[#dbe7f3]" : "bg-slate-100")} style={{ flexGrow: document.items.length, flexBasis: 0 }}>
          {document.items.map((item) => {
            const selected = item.id === occurrence.id;
            const target = legend.get(labelKey(currentLabel(caseData, item)));
            const differs = disputed.has(item.id);
            return <button key={item.id} type="button" data-testid="strip-mention" data-selected={selected || undefined} data-disputed={differs || undefined} data-highlighted={highlighted.has(item.id) || undefined}
              onClick={() => onSelect(item.id)} title={`${document.title}\n${entityName(currentLabel(caseData, item))}${differs ? " · sources disagree" : ""}`}
              aria-label={`${selected ? "Selected mention" : "Mention"} in ${document.title}: ${entityName(currentLabel(caseData, item))}${differs ? ", sources disagree" : ""}`}
              className={cx("relative min-w-px flex-1 rounded-[1px]", ui.focus, selected ? "h-full shadow-[0_0_0_1.5px_#0f172a]" : "h-[11px] hover:h-[14px]")}
              style={{ background: target?.color ?? "#94a3b8", boxShadow: !selected && highlighted.has(item.id) ? `0 2px 0 ${ui.disagree}` : undefined }}>
              {differs && <span aria-hidden="true" className="absolute -top-[5px] left-1/2 h-[4px] w-[4px] -translate-x-1/2 rounded-full" style={{ background: ui.disagree }} />}
            </button>;
          })}
        </div>;
      })}
    </div>
    <div className={cx("mt-1.5 flex flex-wrap items-center gap-x-3", ui.meta)}>
      <span className="inline-flex items-center gap-1"><span aria-hidden="true" className="inline-block h-2.5 w-1 rounded-[1px] bg-slate-400" />entity under review</span>
      {disputed.size > 0 && <span className="inline-flex items-center gap-1"><span aria-hidden="true" className="h-1 w-1 rounded-full" style={{ background: ui.disagree }} />sources disagree</span>}
    </div>
  </details>;
}
