export type ProposalDelta = { entered: string[]; left: string[]; changed: string[] };

/** How the latest backend proposal moved cells relative to the previous one; each count filters. */
export function ProposalDeltaBar({
  delta,
  onFilter,
  onInspect,
}: {
  delta: ProposalDelta;
  onFilter: (key: string, label: string, ids: string[]) => void;
  onInspect: () => void;
}) {
  return (
    <div className="flex gap-1.5 text-[10px] text-slate-600"><span>Proposal:</span><button type="button" disabled={!delta.entered.length} onClick={() => onFilter("entered", "Newly proposed", delta.entered)} className="font-semibold text-[#176ca6] disabled:text-slate-400">+{delta.entered.length} cells</button><button type="button" disabled={!delta.left.length} onClick={() => onFilter("left", "No longer proposed", delta.left)} className="font-semibold text-amber-700 disabled:text-slate-400">−{delta.left.length} cells</button>{delta.changed.length > 0 && <button type="button" onClick={() => onFilter("changed", "Changed proposed status", delta.changed)} className="text-slate-500 hover:text-[#176ca6]">{delta.changed.length} changed status</button>}<button type="button" onClick={onInspect} className="text-[#176ca6] hover:underline">Inspect links</button></div>
  );
}
