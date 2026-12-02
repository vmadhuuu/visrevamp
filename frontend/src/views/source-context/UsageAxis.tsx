// ── UsageAxis.tsx ────────────────────────────────────────────────────────────────────────────────
/**
 * View 2's "Usages V2" tab (decision 301): a semantic axis, set beside the clustergram (decision 300) so one can be kept.
 *
 * The axis is a direction in the label-blind MiniLM space, as in concept activation vectors (Kim et al., ICML 2018),
 * SemAxis (An et al., ACL 2018) and POLAR (Mathew et al., WWW 2020), explored as in Latent Space Cartography (Liu et
 * al., EuroVis 2019) and DimBridge (Montambault et al., VIS 2023), whose regions are explained by predicates: here, the
 * context words. Each mention sits at (its mean cosine to the mentions currently linked like the selected one) minus
 * (its mean cosine to the rest), never counting itself: right is "context like this entity's", left "like the others'".
 * With a single entity the axis is plain similarity to the selected mention.
 *
 * - Top: a two-sided beeswarm with density ridges: the selected mention's entity above the line, the rest below. The
 *   dashed boundary is midway between the two sides' medians; a mention past it is ringed: its context reads like the
 *   other side's, the "except when …".
 * - Below: each context word as a distribution on the same axis (range, middle half, median, one dot per mention),
 *   ranked by median like LLM Comparator's rationale groups (Kahng et al., VIS 2024): words at the right are "when …"
 *   conditions for this entity, words at the left for the others.
 *
 * Only the words are written; names and sentences are on hover; no axis numbers. The similarities never read labels;
 * the poles are the current (working) annotation, never gold. Read-only: brushing the swarm or clicking a word
 * highlights mentions across views; a dot selects its mention (and so re-poles the axis).
 */
import { useEffect, useMemo, useRef, useState } from "react";
import * as d3 from "d3";
import { useQuery } from "@tanstack/react-query";
import { referencePlanApi, type CaseUsages } from "../../services/referencePlanApi";
import { currentLabel } from "../../governance/model";
import { labelKey } from "../../governance/decisionForm";
import { cx } from "../../styles/boundaryUi";
import { ui } from "../../governance/ui";
import { useSvgSize } from "../../hooks/useSvgSize";
import { Tooltip } from "./UsageMap";
import type { PlanCase } from "../../types";
import type { OverlayTarget } from "../petal-graph/consequence/consequenceModel";

type Props = {
  caseId: string; caseData: PlanCase; selectedId: string; legend: Map<string, OverlayTarget>; highlighted: Set<string>;
  onSelect: (occurrenceId: string) => void; onPick: (label: string, ids: string[] | null) => void;
};

const LABEL = 96, RIGHT = 18, TOP = 22, MIN_ROW = 20, MAX_ROW = 34;
const INK = "#0f172a", MUTED = "#64748b", NEUTRAL = "#a3b1c2";

export function UsageAxis({ caseId, caseData, selectedId, legend, highlighted, onSelect, onPick }: Props) {
  const query = useQuery({ queryKey: ["reference-plan", "usages", caseId], queryFn: () => referencePlanApi.usages(caseId), staleTime: Infinity, retry: false });
  const { svgRef, width, height } = useSvgSize();
  const data = query.data;
  const model = useMemo(() => (data?.basis && data.order?.length && data.similarity ? project(data, caseData, selectedId) : null), [data, caseData, selectedId]);
  const ready = !query.isLoading && model;
  return (
    <div data-testid="usages-v2" className="relative mt-2 min-h-[18rem] min-w-0 flex-1">
      {query.isLoading && <p className={cx("m-0", ui.meta)}>Reading the contexts…</p>}
      {!query.isLoading && !model && <p data-testid="usages-v2-unavailable" className="m-0 text-[12.5px] text-slate-500">No contextual vectors for this dataset ({data?.reason ?? (query.error ? "unavailable" : "none")}).</p>}
      <svg ref={svgRef} data-testid="usage-axis-map" className={cx("absolute inset-0 h-full w-full", !ready && "invisible")} role="img"
        aria-label="Semantic axis: each mention placed by how much its context resembles the selected entity's contexts versus the others'">
        {ready && <Axis model={model} width={width} height={height} selectedId={selectedId} legend={legend} highlighted={highlighted}
          onSelect={onSelect} onPick={onPick} svg={svgRef} />}
      </svg>
    </div>
  );
}

/** Each mention's position on the axis: contrast between the selected entity's contexts and the rest (leave-one-out). */
function project(data: CaseUsages, caseData: PlanCase, selectedId: string) {
  const byId = new Map(caseData.occurrences.map((o) => [o.id, o]));
  const all = data.order!;
  const keep = all.map((id, i) => [id, i] as const).filter(([id]) => byId.has(id));
  const order = keep.map(([id]) => id);
  const sim = (a: number, b: number) => data.similarity![keep[a][1]][keep[b][1]];
  const keyOf = new Map(order.map((id) => [id, labelKey(currentLabel(caseData, byId.get(id)!))]));
  const totals = d3.rollup(order, (v) => v.length, (id) => keyOf.get(id)!);
  const keys = [...totals.keys()].sort((a, b) => totals.get(b)! - totals.get(a)! || a.localeCompare(b));
  const anchor = order.includes(selectedId) ? selectedId : order[0];
  const pole = keyOf.get(anchor)!;
  const contrast = keys.length > 1;
  const inA = order.map((id) => keyOf.get(id) === pole);
  const x = order.map((_, i) => {
    if (!contrast) return sim(i, order.indexOf(anchor));
    const a = order.map((_, j) => j).filter((j) => inA[j] && (j !== i || totals.get(pole) === 1));
    const b = order.map((_, j) => j).filter((j) => !inA[j] && j !== i);
    return d3.mean(a, (j) => sim(i, j))! - (b.length ? d3.mean(b, (j) => sim(i, j))! : 0);
  });
  const xOf = new Map(order.map((id, i) => [id, x[i]]));
  const words = (data.words ?? []).map((w) => ({ word: w.word, members: w.members.filter((id) => xOf.has(id)) })).filter((w) => w.members.length >= 2);
  return { byId, order, keyOf, keys, pole, contrast, inA: new Map(order.map((id, i) => [id, inA[i]])), xOf, words, anchor };
}

type Model = NonNullable<ReturnType<typeof project>>;

function Axis({ model, width, height, selectedId, legend, highlighted, onSelect, onPick, svg }: {
  model: Model; width: number; height: number; selectedId: string; legend: Map<string, OverlayTarget>; highlighted: Set<string>;
  onSelect: Props["onSelect"]; onPick: Props["onPick"]; svg: React.RefObject<SVGSVGElement | null>;
}) {
  const { byId, order, keyOf, keys, pole, contrast, inA, xOf, words } = model;
  const [hover, setHover] = useState<{ id: string; x: number; y: number } | null>(null);
  const [row, setRow] = useState<string | null>(null);
  const brushRef = useRef<SVGGElement>(null);
  const pick = useRef(onPick); pick.current = onPick;
  const isEntity = (key: string) => legend.get(key)?.kind === "entity";
  const fill = (key: string) => (isEntity(key) ? legend.get(key)!.color : NEUTRAL);
  const name = (key: string) => legend.get(key)?.text ?? key;
  const others = keys.filter((key) => key !== pole);
  const otherFill = others.length === 1 ? fill(others[0]) : NEUTRAL;

  const left = LABEL, right = width - RIGHT;
  const values = [...xOf.values()];
  // The data's own extent (keeping the zero line in view when contrasting), padded a little.
  const [lo, hi] = d3.extent(values) as [number, number];
  const span = Math.max(1e-3, (contrast ? Math.max(hi, 0.005) - Math.min(lo, -0.005) : 1 - lo));
  const x = d3.scaleLinear().domain(contrast ? [Math.min(lo, -0.005) - span * 0.05, Math.max(hi, 0.005) + span * 0.05] : [lo - span * 0.05, 1]).range([left, right]);
  const m = span;

  // Two-sided beeswarm (deterministic dodge): the selected entity upward, the rest downward; as tall as it needs.
  const swarm = useMemo(() => {
    const place = (ids: string[], r: number) => {
      const lanes: number[][] = [];
      const at = new Map<string, number>();
      for (const id of [...ids].sort((a, b) => xOf.get(a)! - xOf.get(b)! || a.localeCompare(b))) {
        const px = x(xOf.get(id)!);
        let k = 0;
        while (lanes[k]?.some((q) => Math.abs(q - px) < 2 * r + 1)) k++;
        (lanes[k] ??= []).push(px);
        at.set(id, k);
      }
      return { at, lanes: lanes.length };
    };
    const up = order.filter((id) => inA.get(id)), down = order.filter((id) => !inA.get(id));
    const limit = Math.max(40, height * 0.2);
    let r = 4.2;
    for (; r > 2; r -= 0.4) if (Math.max(place(up, r).lanes, place(down, r).lanes) * (2 * r + 1) <= limit) break;
    const a = place(up, r), b = place(down, r);
    const upH = Math.max(26, a.lanes * (2 * r + 1) + r + 6), downH = down.length ? Math.max(26, b.lanes * (2 * r + 1) + r + 6) : 8;
    const yc = TOP + upH;
    const y = new Map<string, number>();
    for (const id of up) y.set(id, yc - (r + 2) - a.at.get(id)! * (2 * r + 1));
    for (const id of down) y.set(id, yc + (r + 2) + b.at.get(id)! * (2 * r + 1));
    return { y, r, yc, upH, downH, bottom: yc + downH };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [order, inA, xOf, left, right, height, contrast]);
  const { yc } = swarm;
  const swarmH = swarm.upH + swarm.downH;

  // Density ridges behind the swarm (Gaussian, bandwidth a twelfth of the axis), each as tall as its half.
  const ridges = useMemo(() => {
    const xs = d3.range(left, right + 1, 3);
    const bw = (right - left) / 12;
    const dens = (ids: string[]) => xs.map((px) => d3.sum(ids, (id) => Math.exp(-0.5 * ((px - x(xOf.get(id)!)) / bw) ** 2)));
    const up = dens(order.filter((id) => inA.get(id))), down = dens(order.filter((id) => !inA.get(id)));
    const area = (vals: number[], sign: number, room: number) => {
      const s = (room - 4) / Math.max(1, d3.max(vals)!);
      return d3.area<number>().x((_, i) => xs[i]).y0(yc).y1((v) => yc + sign * v * s).curve(d3.curveBasis)(vals) ?? "";
    };
    return { up: area(up, -1, swarm.upH), down: area(down, 1, swarm.downH) };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [order, inA, xOf, left, right, swarm, contrast]);

  // Word rows: as many as fit; the selected mention's words, then those lying furthest to either side (weighted by
  // support), ranked by median so the selected entity's conditions are on top and the others' at the bottom.
  const rowsTop = swarm.bottom + 14;
  const capacity = Math.max(3, Math.min(26, Math.floor((height - rowsTop - 4) / MIN_ROW)));
  const rows = useMemo(() => {
    const centre = d3.median(values)!;
    const stats = words.map((w) => {
      const xs = w.members.map((id) => xOf.get(id)!).sort(d3.ascending);
      return { ...w, xs, median: d3.quantile(xs, 0.5)!, q1: d3.quantile(xs, 0.25)!, q3: d3.quantile(xs, 0.75)! };
    });
    const seen = new Set<string>();
    const unique = stats.filter((w) => { const key = [...w.members].sort().join("|"); if (seen.has(key)) return false; seen.add(key); return true; });
    const score = (w: (typeof unique)[number]) => (Math.abs(w.median - centre) / m) * Math.log(1 + w.members.length) / (1 + (w.q3 - w.q1) / m);
    const ranked = [...unique].sort((a, b) => score(b) - score(a) || b.members.length - a.members.length || a.word.localeCompare(b.word));
    const own = ranked.filter((w) => w.members.includes(selectedId)).slice(0, 2);
    // Alternate the two sides of the overall median, so both ends of the axis get their words.
    const sides = [ranked.filter((w) => !own.includes(w) && w.median >= centre), ranked.filter((w) => !own.includes(w) && w.median < centre)];
    const chosen = [...own];
    for (let i = 0; chosen.length < capacity && (sides[0].length || sides[1].length); i++) { const next = sides[i % 2].shift() ?? sides[(i + 1) % 2].shift(); if (next) chosen.push(next); }
    return chosen.sort((a, b) => b.median - a.median || a.word.localeCompare(b.word));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [words, xOf, selectedId, capacity, contrast, m]);
  const rowH = Math.max(MIN_ROW, Math.min(MAX_ROW, (height - rowsTop - 4) / Math.max(1, rows.length)));
  const bottom = rowsTop + rows.length * rowH;

  // Brush the swarm: the mentions whose contexts fall in that band of the axis.
  useEffect(() => {
    const node = brushRef.current;
    if (!node) return;
    const brush = d3.brushX<unknown>().extent([[left, TOP], [right, TOP + swarmH]]).on("end", (event: d3.D3BrushEvent<unknown>) => {
      if (!event.sourceEvent || !event.selection) return;
      const [x0, x1] = event.selection as [number, number];
      const ids = order.filter((id) => x(xOf.get(id)!) >= x0 && x(xOf.get(id)!) <= x1);
      if (ids.length) pick.current(`${ids.length} contexts in this band`, ids);
      d3.select(node).call(brush.move, null);
    });
    d3.select(node).call(brush);
    d3.select(node).selectAll(".selection").attr("fill", INK).attr("fill-opacity", 0.07).attr("stroke", INK).attr("stroke-opacity", 0.35);
    return () => { d3.select(node).on(".brush", null).selectAll("*").remove(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [order, xOf, left, right, swarmH]);

  const point = (event: React.PointerEvent, id: string) => {
    const b = svg.current?.getBoundingClientRect();
    setHover({ id, x: (event.clientX || 0) - (b?.left ?? 0), y: (event.clientY || 0) - (b?.top ?? 0) });
  };
  const lit = highlighted.size > 0;
  const rowSet = row ? new Set(rows.find((w) => w.word === row)?.members ?? []) : null;
  const off = (id: string) => (lit && !highlighted.has(id)) || (rowSet !== null && !rowSet.has(id));
  // The boundary: midway between the two sides' medians (balanced, however unequal the sides). A mention past it, on
  // the other side's half, is ringed.
  const boundary = contrast ? (d3.median(order.filter((id) => inA.get(id)), (id) => xOf.get(id)!)! + d3.median(order.filter((id) => !inA.get(id)), (id) => xOf.get(id)!)!) / 2 : null;
  const exception = (id: string) => boundary !== null && (inA.get(id) ? xOf.get(id)! < boundary : xOf.get(id)! > boundary);
  const zero = boundary === null ? null : x(boundary);
  const dot = (id: string, cxp: number, cyp: number, r: number, testid: string) => {
    const key = keyOf.get(id)!, selected = id === selectedId, ex = exception(id);
    return <circle key={testid} data-testid={testid} data-exception={ex || undefined} cx={cxp} cy={cyp} r={selected ? r + 1.4 : r}
      fill={isEntity(key) ? fill(key) : "#ffffff"} stroke={selected || ex ? INK : isEntity(key) ? "#ffffff" : MUTED} strokeWidth={selected ? 1.8 : ex ? 1.4 : 1}
      opacity={off(id) ? 0.22 : 1} className="cursor-pointer"
      onPointerEnter={(event) => point(event, id)} onPointerMove={(event) => point(event, id)} onPointerLeave={() => setHover(null)} onClick={() => onSelect(id)} />;
  };

  return (
    <g data-testid="usage-axis" data-mode={contrast ? "contrast" : "similarity"} data-pole={pole} data-rows={rows.length}
      data-exceptions={order.filter(exception).length} fontSize="11.5">
      <defs>
        <linearGradient id="usage-axis-wash" x1="0" x2="1" y1="0" y2="0">
          <stop offset="0" stopColor={contrast ? otherFill : "#ffffff"} stopOpacity={contrast ? 0.13 : 0} />
          <stop offset={zero === null ? 0.5 : (zero - left) / (right - left)} stopColor="#ffffff" stopOpacity={0} />
          <stop offset="1" stopColor={fill(pole)} stopOpacity={0.13} />
        </linearGradient>
      </defs>
      <rect x={left} y={TOP - 6} width={right - left} height={bottom - TOP + 10} rx={6} fill="url(#usage-axis-wash)" />

      {/* poles: the selected entity at the right, the others at the left (names on hover) */}
      <g data-testid="usage-axis-pole-a"><title>{contrast ? `Context like “${name(pole)}”` : "Context like the selected mention"}</title>
        <circle cx={right - 6} cy={TOP - 12} r={5} fill={isEntity(pole) ? fill(pole) : "#ffffff"} stroke={isEntity(pole) ? "#ffffff" : MUTED} />
        <path d={`M${right - 18},${TOP - 12}h-14m4,-3l4,3l-4,3`} stroke={MUTED} fill="none" strokeLinecap="round" />
      </g>
      {contrast && <g data-testid="usage-axis-pole-b"><title>{`Context like ${others.map((key) => `“${name(key)}”`).join(", ")}`}</title>
        {others.slice(0, 4).map((key, i) => <circle key={key} cx={left + 6 + i * 7} cy={TOP - 12} r={5} fill={isEntity(key) ? fill(key) : "#ffffff"} stroke={isEntity(key) ? "#ffffff" : MUTED} />)}
        <path d={`M${left + 18 + Math.min(4, others.length) * 7},${TOP - 12}h14m-4,-3l-4,3l4,3`} stroke={MUTED} fill="none" strokeLinecap="round" />
      </g>}

      {/* density ridges and the axis */}
      <path d={ridges.up} fill={isEntity(pole) ? fill(pole) : NEUTRAL} fillOpacity={0.2} />
      <path d={ridges.down} fill={otherFill} fillOpacity={0.2} />
      <line x1={left} x2={right} y1={yc} y2={yc} stroke="#cbd5e1" />
      {zero !== null && <line x1={zero} x2={zero} y1={TOP - 4} y2={bottom} stroke={MUTED} strokeOpacity={0.45} strokeDasharray="3 3" />}
      <g ref={brushRef} />

      {/* the swarm */}
      <g data-testid="usage-axis-swarm">
        {order.map((id) => dot(id, x(xOf.get(id)!), swarm.y.get(id)!, swarm.r, `usage-axis-dot-${id}`))}
      </g>

      {/* word distributions on the same axis */}
      {rows.map((w, i) => {
        const cy = rowsTop + i * rowH + rowH / 2;
        const mine = w.members.includes(selectedId);
        const pickWord = () => onPick(`“${w.word}”`, w.members);
        return <g key={w.word} data-testid={`usage-axis-row-${w.word}`} onPointerEnter={() => setRow(w.word)} onPointerLeave={() => setRow(null)}>
          <rect x={0} y={cy - rowH / 2} width={width} height={rowH} fill={row === w.word ? "#eef2f7" : "transparent"} fillOpacity={0.7} />
          <text data-testid={`usage-axis-word-${w.word}`} x={left - 10} y={cy + 4} textAnchor="end" fontWeight={mine ? 700 : 500} fill={mine ? INK : "#475569"}
            className="cursor-pointer" tabIndex={0} role="button" onClick={pickWord} onKeyDown={(event) => event.key === "Enter" && pickWord()}>
            {w.word.length > 11 ? `${w.word.slice(0, 10)}…` : w.word}</text>
          <line x1={x(w.xs[0])} x2={x(w.xs[w.xs.length - 1])} y1={cy} y2={cy} stroke={MUTED} strokeOpacity={0.45} strokeWidth={1.2} />
          <rect x={x(w.q1) - 1} y={cy - 4.5} width={Math.max(2, x(w.q3) - x(w.q1) + 2)} height={9} rx={4.5} fill={MUTED} fillOpacity={0.16} />
          <line x1={x(w.median)} x2={x(w.median)} y1={cy - 7} y2={cy + 7} stroke={INK} strokeWidth={2} strokeLinecap="round" />
          {w.members.map((id) => dot(id, x(xOf.get(id)!), cy, 3.2, `usage-axis-rowdot-${w.word}-${id}`))}
        </g>;
      })}

      {hover && <Tooltip occurrence={byId.get(hover.id)!} entity={keyOf.get(hover.id)!} name={name} fill={fill} at={hover} width={width} height={height} />}
    </g>
  );
}
