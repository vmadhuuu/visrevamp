import { Sparkles, X } from "lucide-react";
import type { BoundaryClue } from "./logic/boundaryClue";

/**
 * A suggested boundary clue from View 3: inspect its groups, teach from them, or scope explicitly.
 * A local clue from one row, not a rule; only the explicit scope toggle constrains anything.
 */
export function BoundaryClueBar({
  clue,
  why,
  scoped,
  scopeDisabled,
  scopeBlocked,
  onFilter,
  onToggleScope,
  onDismiss,
}: {
  clue: BoundaryClue;
  why: string;
  scoped: boolean;
  /** Read-only workspace (historical version or not repair-ready). */
  scopeDisabled: boolean;
  /** A teaching example lies outside the clue's value, so scoping would exclude it. */
  scopeBlocked: boolean;
  onFilter: (key: string, label: string, ids: string[]) => void;
  onToggleScope: () => void;
  onDismiss: () => void;
}) {
  return (
    <div data-testid="boundary-clue" className="flex basis-full flex-wrap items-center gap-x-2 gap-y-0.5 rounded bg-[#f6f2fb] px-2 py-1 text-[10px] text-slate-600">
      <span className="inline-flex items-center gap-1 font-semibold text-[#6e4a96]" title={`${why} A local clue from one row of View 3, not a rule.`}><Sparkles size={12} aria-hidden="true" />Boundary clue</span>
      <span className="font-semibold text-slate-800">{clue.header} {clue.value}</span>
      {clue.comparable ? <>
        {([["same", `same ${clue.header}`, clue.same, "#246ea8"], ["differ", `other ${clue.header}`, clue.differ, "#c07a1c"], ["missing", `no ${clue.header}`, clue.missing, "#a9b8c4"]] as const).map(([key, label, ids, color]) =>
          <button key={key} type="button" disabled={!ids.length} onClick={() => onFilter(`clue-${key}`, `${clue.header} · ${label}`, [...ids])}
            title={key === "differ" && clue.otherValues.length ? clue.otherValues.map((item) => `${item.value} (${item.count})`).join(", ") : undefined}
            className="inline-flex items-center gap-1 rounded px-1 hover:bg-white disabled:opacity-40">
            <i aria-hidden="true" className="h-2 w-2 rounded-full" style={key === "missing" ? { border: `1.5px solid ${color}` } : { background: color }} />{ids.length} {label}
          </button>)}
        <button type="button" aria-pressed={scoped} disabled={scopeDisabled || (!scoped && scopeBlocked)} onClick={onToggleScope}
          title={!scoped && scopeBlocked ? `A teaching example has another ${clue.header}; scoping would exclude it.` : `Explicit scope: only cells whose own ${clue.header} is ${clue.value} can be proposed. Cells without ${clue.header} stay out.`}
          className={`rounded border px-1.5 font-semibold disabled:opacity-40 ${scoped ? "border-[#6e4a96] bg-white text-[#6e4a96]" : "border-[#d9cde8] text-[#6e4a96] hover:bg-white"}`}>{scoped ? `Scoped to ${clue.header} = ${clue.value} ✕` : `Scope to ${clue.header} = ${clue.value}`}</button>
      </> : <span className="text-slate-500">{clue.header || "This field"} is not comparable across tables</span>}
      <button type="button" aria-label="Dismiss boundary clue" onClick={onDismiss} className="ml-auto grid h-4 w-4 place-items-center rounded text-slate-400 hover:text-slate-700"><X size={12} /></button>
    </div>
  );
}
