/**
 * The active dataset in one compact line pair: what it is, and which annotation is under review
 * against which other sources. Shown at the top of View 1 for table and text datasets alike.
 */
export type DatasetIdentity = {
  name: string;
  /** e.g. "text · dev split" or "official SemTab 2025 evaluation subset". */
  scope: string;
  status?: "integrated" | "prototype";
  working: string;
  references: string[];
  ai: string[];
  /** An anonymous annotator panel the dataset publishes, e.g. "3 annotators per text". */
  panel?: string | null;
};

export function DatasetStrip({ dataset }: { dataset: DatasetIdentity }) {
  const others = [
    dataset.references.length ? `References: ${dataset.references.join(", ")}` : "",
    dataset.ai.length ? `AI: ${dataset.ai.join(", ")}` : "",
    dataset.panel ? `Annotator panel: ${dataset.panel}` : "",
  ].filter(Boolean).join(" · ");
  return (
    <div data-testid="dataset-strip" className="border-b border-slate-200 px-3 py-1.5 text-[11px] leading-snug text-slate-600">
      <p className="m-0 flex flex-wrap items-baseline gap-x-1.5">
        <strong data-testid="dataset-strip-name" className="text-[12px] text-slate-800">{dataset.name}</strong>
        {dataset.status === "prototype" && <span title="Prepared subset for the prototype; not the full corpus" className="rounded-sm bg-amber-50 px-1 text-[10px] font-semibold text-[#7c3d06]">prototype</span>}
      </p>
      <p className="m-0 text-slate-500">{dataset.scope}</p>
      <p className="m-0 mt-0.5">
        Under review: <span data-testid="dataset-strip-working" className="font-semibold text-slate-700">{dataset.working}</span>{others ? <span className="text-slate-500"> · {others}</span> : <span className="text-slate-500"> · no other source</span>}
      </p>
    </div>
  );
}
