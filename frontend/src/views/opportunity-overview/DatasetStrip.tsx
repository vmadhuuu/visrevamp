import { Summary } from "../../components/Disclosure";
import { ui } from "../../governance/ui";
import { cx } from "../../styles/boundaryUi";

/**
 * The active dataset in plain words, at the top of View 1 (table and text datasets alike): what
 * the reviewer is checking, what it is compared with, and, for a precomputed subset, that the queue
 * is not the whole corpus. Source descriptions and the dataset's own notes open on demand.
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
  /** Shown under "About this dataset". */
  sources?: Array<{ role: string; name: string; description: string }>;
  note?: string | null;
};

export function DatasetStrip({ dataset }: { dataset: DatasetIdentity }) {
  const compared = [
    ...(dataset.references.length ? [`${dataset.references.length === 1 ? "human reference" : "human references"}: ${dataset.references.join(", ")}`] : []),
    ...(dataset.ai.length ? [`${dataset.ai.length === 1 ? "AI model" : "AI models"}: ${dataset.ai.join(", ")}`] : []),
    ...(dataset.panel ? [dataset.panel] : []),
  ];
  return (
    <div data-testid="dataset-strip" className="border-b border-slate-200 px-3 py-2">
      <p className="m-0 flex flex-wrap items-baseline gap-x-1.5">
        <strong data-testid="dataset-strip-name" className="text-[12.5px] text-slate-900">{dataset.name}</strong>
        {dataset.status === "prototype" && <span title="Prepared for this prototype; not the full corpus" className="rounded-sm bg-amber-50 px-1 text-[10.5px] font-semibold text-[#7c3d06]">prototype</span>}
      </p>
      <dl className={cx("m-0 mt-1 grid grid-cols-[auto_minmax(0,1fr)] gap-x-2 gap-y-0.5", ui.meta)}>
        <dt>Reviewing</dt>
        <dd data-testid="dataset-strip-working" className="m-0 font-semibold text-slate-700">{dataset.working}</dd>
        <dt>Compared with</dt>
        <dd data-testid="dataset-strip-compared" className="m-0 text-slate-700">{compared.length ? compared.join(" · ") : "nothing else; corrections come from the AI's own candidates"}</dd>
      </dl>
      {dataset.subset && <p data-testid="dataset-strip-subset" className="m-0 mt-1.5 rounded bg-amber-50/70 px-2 py-1 text-[11.5px] leading-snug text-[#6b4204]">{dataset.subset}</p>}
      {(dataset.sources?.length || dataset.note) && <details data-testid="dataset-strip-about" className={cx("group", ui.meta)}>
        <Summary className="pb-0">About this dataset</Summary>
        <p className="m-0 mt-1">{dataset.scope}{dataset.note ? `. ${dataset.note}` : ""}</p>
        {dataset.sources && <ul className="m-0 mt-1 list-none space-y-0.5 p-0">
          {dataset.sources.map((source) => <li key={`${source.role}:${source.name}`}><span className="font-semibold text-slate-700">{source.role}: {source.name}</span>{source.description ? ` — ${source.description}` : ""}</li>)}
        </ul>}
      </details>}
    </div>
  );
}
