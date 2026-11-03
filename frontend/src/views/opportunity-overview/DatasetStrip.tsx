import { Info } from "lucide-react";
import { ui } from "../../governance/ui";
import { cx } from "../../styles/boundaryUi";

/**
 * The active dataset at the top of View 1 (table and text datasets alike), as one quiet line:
 * its name and what is reviewed against what; for a precomputed subset, that the queue is a
 * selection. Model names, source descriptions, the dataset's notes and its status open from
 * "About", so metadata never dominates the queue.
 */
export type DatasetIdentity = {
  name: string;
  /** e.g. "text · dev split" or "official SemTab 2025 evaluation subset". */
  scope: string;
  status?: "integrated" | "prototype";
  /** What is under review, e.g. "AI-generated links (ReFinED)". */
  working: string;
  /** Human references and AI models it is compared with, by display name. */
  references: string[];
  ai: string[];
  /** An anonymous annotator panel the dataset publishes, e.g. "3 anonymous annotators per text". */
  panel?: string | null;
  /** Set when the queue holds a precomputed selection, not the whole corpus. */
  subset?: string | null;
  /** The number of items in that selection, for the one-line summary. */
  subsetCount?: number;
  /** Shown under "About". */
  sources?: Array<{ role: string; name: string; description: string }>;
  note?: string | null;
};

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

export function DatasetStrip({ dataset }: { dataset: DatasetIdentity }) {
  const compared = [
    ...(dataset.references.length ? [`${dataset.references.length === 1 ? "human reference" : "human references"}: ${dataset.references.join(", ")}`] : []),
    ...(dataset.ai.length ? [`${dataset.ai.length === 1 ? "AI model" : "AI models"}: ${dataset.ai.join(", ")}`] : []),
    ...(dataset.panel ? [dataset.panel] : []),
  ];
  const short = [
    dataset.working.startsWith("AI") ? "AI links" : "human annotation",
    dataset.references.length ? `vs ${plural(dataset.references.length, "human reference", "human references")}` : dataset.panel ? "" : "no reference",
    dataset.panel ? "annotator counts" : "",
  ].filter(Boolean).join(" · ");
  return (
    <details data-testid="dataset-strip" className="group px-4 pb-2">
      <summary className={cx("flex cursor-pointer list-none items-start gap-2 rounded-md [&::-webkit-details-marker]:hidden", ui.focus)}>
        <span className="min-w-0 flex-1">
          <strong data-testid="dataset-strip-name" className="text-[13.5px] font-semibold text-slate-900">{dataset.name}</strong>
          <span className={cx("block", ui.meta)}>{short}{dataset.subset && <> · <span title={dataset.subset}>{dataset.subsetCount !== undefined ? `${dataset.subsetCount} precomputed items` : "precomputed"}</span></>}</span>
        </span>
        <span className="mt-0.5 inline-flex shrink-0 items-center gap-1 text-[12px] font-semibold text-slate-500 hover:text-[#155d8d] group-open:text-[#155d8d]"><Info size={14} aria-hidden="true" />About</span>
      </summary>
      <div className={cx("mt-2 space-y-1.5 rounded-lg bg-slate-50 px-3 py-2.5", ui.meta)}>
        <dl className="m-0 grid grid-cols-[auto_minmax(0,1fr)] gap-x-2 gap-y-0.5">
          <dt>Reviewing</dt>
          <dd data-testid="dataset-strip-working" className="m-0 font-semibold text-slate-700">{dataset.working}</dd>
          <dt>Compared with</dt>
          <dd data-testid="dataset-strip-compared" className="m-0 text-slate-700">{compared.length ? compared.join(" · ") : "nothing else; corrections come from the AI's own candidates"}</dd>
        </dl>
        {dataset.subset && <p data-testid="dataset-strip-subset" className="m-0 text-[#6b4204]">{dataset.subset}</p>}
        <div data-testid="dataset-strip-about">
          <p className="m-0">{dataset.scope}{dataset.status === "prototype" ? " · prototype" : ""}{dataset.note ? `. ${dataset.note}` : ""}</p>
          {dataset.sources && <ul className="m-0 mt-1 list-none space-y-0.5 p-0">
            {dataset.sources.map((source) => <li key={`${source.role}:${source.name}`}><span className="font-semibold text-slate-700">{source.role}: {source.name}</span>{source.description ? ` — ${source.description}` : ""}</li>)}
          </ul>}
        </div>
      </div>
    </details>
  );
}
