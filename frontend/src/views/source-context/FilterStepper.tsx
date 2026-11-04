import { ChevronLeft, ChevronRight, X } from "lucide-react";

/** Steps through the cells of an active View 4 group filter, or the shared highlight, from View 2's header. */
export function FilterStepper({
  label,
  count,
  position,
  onStep,
  onClear,
  noun = "filtered cell",
  testId = "source-filter-stepper",
}: {
  label: string;
  count: number;
  /** Index of the inspected cell within the filter, or -1. */
  position: number;
  onStep: (delta: number) => void;
  onClear: () => void;
  /** What one step lands on, for the buttons' names. */
  noun?: string;
  testId?: string;
}) {
  return (
    <div data-testid={testId} className="flex min-w-0 items-center gap-0.5 rounded-full border border-slate-200 bg-slate-50 py-0.5 pl-2 pr-0.5 text-[10px] text-slate-600">
      <span className="truncate font-semibold" title={label}>{label}</span>
      <span className="shrink-0 tabular-nums text-slate-500">{position >= 0 ? position + 1 : "–"}/{count}</span>
      <button type="button" aria-label={`Previous ${noun}`} onClick={() => onStep(-1)} disabled={count < 2} className="grid h-4 w-4 place-items-center rounded-full hover:bg-slate-200 disabled:opacity-40"><ChevronLeft size={14} /></button>
      <button type="button" aria-label={`Next ${noun}`} onClick={() => onStep(1)} disabled={count < 2} className="grid h-4 w-4 place-items-center rounded-full hover:bg-slate-200 disabled:opacity-40"><ChevronRight size={14} /></button>
      <button type="button" aria-label={noun === "filtered cell" ? "Clear cell filter" : "Clear highlight"} onClick={onClear} className="grid h-4 w-4 place-items-center rounded-full hover:bg-slate-200"><X size={12} /></button>
    </div>
  );
}
