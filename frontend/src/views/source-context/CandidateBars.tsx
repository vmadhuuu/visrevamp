import { useEffect, useMemo, useState } from "react";
import { Tooltip } from "@mui/material";
import { Info, X } from "lucide-react";
import { scaleLinear } from "d3";
import { labelKey } from "../../governance/decisionForm";
import { currentLabel } from "../../governance/model";
import { ui } from "../../governance/ui";
import { entityName } from "../../governance/vocabulary";
import { cx } from "../../styles/boundaryUi";
import type { PlanCase, PlanLabel, PlanOccurrence } from "../../types";
import { candidateView, type ScoredCandidate } from "./candidateScores";

// ── CandidateBars.tsx ─────────────────────────────────────────────────────────────────────────
/**
 * The entities an AI linker considered for this mention, as a vertical bar chart: one bar per entity,
 * left to right by descending stored score, each bar's height its stored score on the source's own scale from a zero
 * baseline (no rescaling; the axis maximum is printed). The current link is drawn in the interface's
 * blue when it is among the candidates. The bars grow from the baseline on mount (staggered, eased;
 * none under reduced motion). The seven leading candidates are shown; the rest one click away. Clicking
 * (or Enter on) a bar pins its details below the chart: full name, Wikidata id, score, rank, and how many
 * mentions of this case are currently linked to it. When the stored scores are not comparable
 * quantities, the candidates are a compact ranked list instead (candidateScores.ts says when).
 */

const CURRENT = "#1f5fb0";
const BAR = "#64748b";
/** Bars shown before "Show all": the leading candidates carry the comparison, and View 2 should not scroll. */
const COLLAPSED = 7;
const name = (label: PlanLabel) => (label.kind === "nil" ? "NIL" : label.kind === "missing" ? "Not in the KB" : entityName(label));
const abbr = (text: string, chars: number) => (text.length <= chars ? text : `${text.slice(0, Math.max(1, chars - 1)).trimEnd()}…`);
const fmt = (score: number) => (score === 0 ? "0" : Math.abs(score) < 0.01 ? score.toPrecision(2) : score.toFixed(3));

export function CandidateBars({ caseData, occurrence, sourceName }: { caseData: PlanCase; occurrence: PlanOccurrence; sourceName: (source: string) => string }) {
  const view = useMemo(() => candidateView(caseData, occurrence), [caseData, occurrence]);
  const [pinned, setPinned] = useState<string | null>(null);
  const [expanded, setExpanded] = useState(false);
  // The bars grow from the baseline once mounted (the component is keyed by occurrence, so each mention replays it).
  const [grown, setGrown] = useState(false);
  useEffect(() => { const frame = requestAnimationFrame(() => requestAnimationFrame(() => setGrown(true))); return () => cancelAnimationFrame(frame); }, []);
  const currentKey = labelKey(currentLabel(caseData, occurrence));
  const linkedHere = useMemo(() => {
    const counts = new Map<string, number>();
    for (const item of caseData.occurrences) { const key = labelKey(currentLabel(caseData, item)); counts.set(key, (counts.get(key) ?? 0) + 1); }
    return counts;
  }, [caseData]);
  if (view.kind === "none") return null;
  const source = sourceName(view.source);
  const all = view.candidates;
  const selected = all.find((candidate) => candidate.key === pinned) ?? null;
  const tip = (c: ScoredCandidate) => `${c.label.kind === "entity" ? `${c.label.title ?? c.label.id} (${c.label.id})` : name(c.label)}\n`
    + `${c.score === null ? "no stored score" : `score ${fmt(c.score)}`} · rank ${c.rank} of ${all.length}${c.key === currentKey ? " · the current link" : ""}`;
  const toggle = (key: string) => setPinned((now) => (now === key ? null : key));

  const header = <div className="flex items-center gap-1.5">
    <h4 className={cx("m-0", ui.label)}>Candidates</h4>
    <span className="text-[11.5px] text-slate-500">{source} · {view.kind === "scatter" ? "stored score" : "ranked"}</span>
    <Tooltip arrow placement="top" title={<span className="block max-w-[19rem] text-[12.5px] leading-snug">
      {view.kind === "scatter"
        ? `Each bar is an entity ${source} considered for this mention, as long as the score it stored for it. These are the model's own ranking scores on its scale, not calibrated probabilities; they compare candidates for this mention only.`
        : `${source}'s candidates in its own order. They are listed, not plotted, because ${view.reason}.`}</span>}>
      <button type="button" data-testid="candidates-info" aria-label="What these scores are" className={cx("grid h-5 w-5 place-items-center rounded-full text-slate-400 hover:text-slate-700", ui.focus)}>
        <Info size={13} aria-hidden="true" />
      </button>
    </Tooltip>
  </div>;

  const detail = selected && <p data-testid="candidate-detail" data-key={selected.key} className="m-0 mt-0.5 flex min-w-0 flex-wrap items-baseline gap-x-2 text-[12px] text-slate-700">
    <b className="text-slate-900">{selected.label.kind === "entity" ? selected.label.title ?? selected.label.id : name(selected.label)}</b>
    {selected.label.kind === "entity" && selected.label.id && <a href={`https://www.wikidata.org/wiki/${selected.label.id}`} target="_blank" rel="noreferrer" className="font-mono text-[11.5px] text-[#155d8d] hover:underline">{selected.label.id}</a>}
    <span className="tabular-nums text-slate-500">{selected.score === null ? "no stored score" : view.kind === "ranked" && /rank/.test(view.reason) ? `stored value ${fmt(selected.score)} (rank only)` : `score ${fmt(selected.score)}`} · rank {selected.rank} of {all.length}</span>
    <span className="text-slate-500">{selected.key === currentKey ? "the current link" : linkedHere.get(selected.key) ? `current link of ${linkedHere.get(selected.key)} mention${linkedHere.get(selected.key) === 1 ? "" : "s"} in this case` : "not linked in this case"}</span>
    <button type="button" aria-label="Close the candidate details" className="ml-auto grid h-4 w-4 place-items-center text-slate-400 hover:text-slate-700" onClick={() => setPinned(null)}><X size={12} /></button>
  </p>;

  if (view.kind === "ranked") {
    return <div data-testid="reference-candidates" data-view="ranked" className="mt-2">
      {header}
      <ol aria-label={`${source}'s candidates, in rank order`} className="m-0 flex list-none flex-wrap gap-x-3 gap-y-0.5 p-0 text-[12px]">
        {all.slice(0, 12).map((c) => <li key={c.key}>
          <button type="button" data-testid="candidate-item" data-key={c.key} aria-pressed={pinned === c.key} title={tip(c)} onClick={() => toggle(c.key)}
            className={cx("inline-flex items-baseline gap-1 rounded px-0.5 hover:bg-slate-100", c.key === currentKey && "font-semibold text-[#1f5fb0]", pinned === c.key && "bg-slate-100")}>
            <span className="tabular-nums text-slate-400">{c.rank}</span>{abbr(name(c.label), 22)}</button>
        </li>)}
        {all.length > 12 && <li className="text-slate-400">+{all.length - 12} more</li>}
      </ol>
      {detail}
    </div>;
  }

  // ── the bars (vertical) ──
  const shown = expanded ? all : all.slice(0, COLLAPSED);
  const max = Math.max(...all.map((c) => c.score!));
  const y = scaleLinear().domain([0, max > 0 ? max : 1]).nice(4);
  const top = y.domain()[1];
  // Different entities often share a title (ReFinED: several “Money”s): those name their Wikidata id too.
  const titles = new Map<string, number>();
  for (const c of all) titles.set(name(c.label), (titles.get(name(c.label)) ?? 0) + 1);
  return <div data-testid="reference-candidates" data-view="bars" className="mt-2">
    <div className="flex items-baseline gap-2">
      {header}
      <span className="ml-auto text-[10.5px] tabular-nums text-slate-400" title="The bars' scale: zero to this stored score">0 – {fmt(top)}</span>
    </div>
    <div className={cx("mt-1", expanded && all.length > COLLAPSED && "overflow-x-auto")}>
      <ol aria-label={`${all.length} candidates by stored score`} data-testid="candidate-bars" className="m-0 grid list-none gap-1 p-0"
        style={{ gridTemplateColumns: `repeat(${shown.length}, minmax(${expanded ? "2.9rem" : "0"}, 1fr))` }}>
        {shown.map((c, index) => {
          const current = c.key === currentKey, isPinned = pinned === c.key;
          const height = Math.max(0, Math.min(1, y(c.score!) as number));
          const delay = `${Math.min(index, 11) * 50}ms`;
          return <li key={c.key} className="min-w-0">
            <Tooltip arrow placement="top" enterDelay={120} disableInteractive title={<span className="block whitespace-pre-line text-[12px] leading-snug">{tip(c)}</span>}>
              <button type="button" data-testid="candidate-bar" data-key={c.key} data-score={c.score} data-current={current || undefined}
                aria-label={tip(c).replace("\n", ": ")} aria-pressed={isPinned} onClick={() => toggle(c.key)}
                className={cx("group flex w-full min-w-0 flex-col items-stretch rounded-[4px] px-0.5 pt-0.5 outline-none transition-colors duration-150",
                  "hover:bg-slate-50 focus-visible:ring-2 focus-visible:ring-slate-800", isPinned && "bg-slate-100 hover:bg-slate-100")}>
                {/* the plot cell: the bar grows up from the shared baseline; its value sits on top of it */}
                <span className="block pt-[13px]"><span className="relative block h-[52px] border-b border-slate-300">
                  <span className={cx("absolute inset-x-0 text-center text-[10px] tabular-nums leading-none text-slate-500 transition-opacity duration-500 motion-reduce:transition-none", grown ? "opacity-100" : "opacity-0")}
                    style={{ bottom: `calc(${height * 100}% + 3px)`, transitionDelay: grown ? `calc(${delay} + 320ms)` : "0ms" }}>{fmt(c.score!)}</span>
                  <span aria-hidden="true"
                    className="absolute bottom-0 left-1/2 w-[min(20px,62%)] rounded-t-[4px] transition-[transform,filter] duration-[800ms] ease-[cubic-bezier(0.22,1,0.36,1)] will-change-transform group-hover:brightness-110 motion-reduce:transition-none"
                    style={{ height: `${height * 100}%`, transformOrigin: "50% 100%", transform: `translateX(-50%) scaleY(${grown ? 1 : 0})`, transitionDelay: grown ? delay : "0ms",
                      background: current ? `linear-gradient(180deg, ${CURRENT}, ${CURRENT}c0)` : `linear-gradient(180deg, ${BAR}, ${BAR}a6)`,
                      boxShadow: isPinned ? "0 0 0 1.5px #0f172a" : undefined }} />
                </span></span>
                <span className={cx("mt-1 line-clamp-2 break-words text-center text-[10.5px] leading-[12px]", current ? "font-semibold text-[#1f5fb0]" : "text-slate-600 group-hover:text-slate-900", isPinned && "font-semibold")}>
                  {name(c.label)}</span>
                {(titles.get(name(c.label)) ?? 0) > 1 && c.label.kind === "entity" && <span className="truncate text-center font-mono text-[9.5px] leading-[11px] text-slate-400">{c.label.id}</span>}
              </button>
            </Tooltip>
          </li>;
        })}
      </ol>
    </div>
    {all.length > COLLAPSED && <button type="button" data-testid="candidates-more" className="mt-0.5 text-[11.5px] text-[#155d8d] hover:underline" onClick={() => setExpanded((v) => !v)}>
      {expanded ? "Show fewer" : `Show all ${all.length} (${all.length - COLLAPSED} lower-scored)`}</button>}
    {detail}
  </div>;
}
