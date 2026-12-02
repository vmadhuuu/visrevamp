// ── UsageMap.tsx ─────────────────────────────────────────────────────────────────────────────────
/**
 * View 2's "Usages" tab (decision 300): a context clustergram that fills the panel, for building a View 3 convention
 * ("link X when …, except when …").
 *
 * - Columns are the item's mentions in the leaf order of a label-blind MiniLM Ward tree (backend), so similar contexts
 *   sit side by side; the tree is drawn on top (click a branch: those contexts) and its best cut shades the groups.
 * - The strip under the tree is each mention's current entity (brush it to pick a run; click a tick to open it).
 * - Each row is a context word: a stream along the same axis, stacked by current entity, swells wherever the word
 *   occurs. A row in one colour under one branch is a "when …"; a different colour inside a run is an "except when …".
 * - On the right, a LineUp-style bar per word: its mentions by entity, length = how many (click a segment).
 *
 * Only the words are written; names and sentences are on hover. Which words are shown reads the current annotation
 * (those whose mentions lean most away from the overall mix, plus the selected mention's); the order, the tree and
 * the words' mentions never read labels. Read-only: picks highlight across views, nothing is written.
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
import type { PlanCase, PlanOccurrence } from "../../types";
import type { OverlayTarget } from "../petal-graph/consequence/consequenceModel";

type Props = {
  caseId: string; caseData: PlanCase; selectedId: string; legend: Map<string, OverlayTarget>; highlighted: Set<string>;
  onSelect: (occurrenceId: string) => void; onPick: (label: string, ids: string[] | null) => void;
};

const LABEL = 80, BAR = 58, TREE_TOP = 6, TREE_BOTTOM = 58, STRIP_Y = 64, STRIP_H = 14, ROWS_Y = 90, MIN_ROW = 22, MAX_ROW = 44;
const INK = "#0f172a", MUTED = "#64748b", RULE = "#e2e8f0", NEUTRAL = "#a3b1c2", BAND = "#f5f7fa";

export function UsageMap({ caseId, caseData, selectedId, legend, highlighted, onSelect, onPick }: Props) {
  const query = useQuery({ queryKey: ["reference-plan", "usages", caseId], queryFn: () => referencePlanApi.usages(caseId), staleTime: Infinity, retry: false });
  const { svgRef, width, height } = useSvgSize();
  const data = query.data;
  const model = useMemo(() => (data?.basis && data.order?.length ? prepare(data, caseData) : null), [data, caseData]);
  const ready = !query.isLoading && model;
  return (
    <div data-testid="usages" className="relative mt-2 min-h-[18rem] min-w-0 flex-1">
      {query.isLoading && <p className={cx("m-0", ui.meta)}>Reading the contexts…</p>}
      {!query.isLoading && !model && <p data-testid="usages-unavailable" className="m-0 text-[12.5px] text-slate-500">No contextual vectors for this dataset ({data?.reason ?? (query.error ? "unavailable" : "none")}).</p>}
      <svg ref={svgRef} data-testid="usage-map" className={cx("absolute inset-0 h-full w-full", !ready && "invisible")} role="img"
        aria-label="Context clustergram: mentions ordered by similar context, their current entity, and the context words around them">
        {ready && <Clustergram model={model} width={width} height={height} selectedId={selectedId} legend={legend}
          highlighted={highlighted} onSelect={onSelect} onPick={onPick} svg={svgRef} />}
      </svg>
    </div>
  );
}

type Model = ReturnType<typeof prepare>;

/** Positions, entity keys (most frequent first; colour follows the entity, never its rank), subtrees and candidate rows. */
function prepare(data: CaseUsages, caseData: PlanCase) {
  const byId = new Map(caseData.occurrences.map((o) => [o.id, o]));
  const order = data.order!.filter((id) => byId.has(id));
  const pos = new Map(order.map((id, i) => [id, i]));
  const keyOf = new Map(order.map((id) => [id, labelKey(currentLabel(caseData, byId.get(id)!))]));
  const totals = d3.rollup(order, (v) => v.length, (id) => keyOf.get(id)!);
  const keys = [...totals.keys()].sort((a, b) => totals.get(b)! - totals.get(a)! || a.localeCompare(b));
  const n = data.order!.length;
  const leaves: number[][] = [];
  const of = (node: number) => (node < n ? [node] : leaves[node - n]);
  const tree = (data.tree ?? []).map(([a, b, h], k) => { leaves[k] = [...of(a), ...of(b)].sort((x, y) => x - y); return { a, b, h, k }; });
  const groups = data.groups ?? order.map(() => 0);
  const words = (data.words ?? []).map((w) => ({ word: w.word, members: w.members.filter((id) => pos.has(id)) })).filter((w) => w.members.length);
  return { byId, order, pos, keyOf, keys, totals, tree, leaves, groups, words, n };
}

function Clustergram({ model, width, height, selectedId, legend, highlighted, onSelect, onPick, svg }: {
  model: Model; width: number; height: number; selectedId: string; legend: Map<string, OverlayTarget>; highlighted: Set<string>;
  onSelect: Props["onSelect"]; onPick: Props["onPick"]; svg: React.RefObject<SVGSVGElement | null>;
}) {
  const { order, pos, keyOf, keys, totals, tree, leaves, groups, n } = model;
  const [hover, setHover] = useState<{ p: number; x: number; y: number } | null>(null);
  const [branch, setBranch] = useState<number | null>(null);
  const [row, setRow] = useState<string | null>(null);
  const brushRef = useRef<SVGGElement>(null);
  const pick = useRef(onPick); pick.current = onPick;
  const select = useRef(onSelect); select.current = onSelect;

  const left = LABEL, right = Math.max(left + 120, width - BAR - 14);
  const step = (right - left) / order.length;
  const x = (p: number) => left + (p + 0.5) * step;
  const name = (key: string) => legend.get(key)?.text ?? key;
  const isEntity = (key: string) => legend.get(key)?.kind === "entity";
  const fill = (key: string) => (isEntity(key) ? legend.get(key)!.color : NEUTRAL);
  const lit = highlighted.size > 0;

  // Rows: as many as fit. Words around exactly the same mentions are one row (the others on hover); then greedily the
  // words leaning most away from the overall mix (the selected mention's first), skipping any that mostly repeat a
  // chosen row's mentions, so the rows cover the axis. Drawn in order of where their mentions sit (a diagonal).
  const capacity = Math.max(3, Math.min(30, Math.floor((height - ROWS_Y - 4) / MIN_ROW)));
  const rows = useMemo(() => {
    const share = (key: string) => totals.get(key)! / order.length;
    const merged = new Map<string, { word: string; members: string[]; also: string[]; index: number }>();
    model.words.forEach((w, index) => {
      const key = [...w.members].sort().join("|");
      const seen = merged.get(key);
      if (seen) seen.also.push(w.word); else merged.set(key, { ...w, also: [], index });
    });
    const scored = [...merged.values()].map((w) => {
      const count = d3.rollup(w.members, (v) => v.length, (id) => keyOf.get(id)!);
      const lean = keys.reduce((sum, key) => sum + Math.abs((count.get(key) ?? 0) / w.members.length - share(key)), 0) / 2;
      return { ...w, score: (lean + 0.05) * Math.log(1 + w.members.length) };
    }).sort((a, b) => b.score - a.score || b.members.length - a.members.length || a.index - b.index);
    const chosen: typeof scored = [];
    const overlap = (a: string[], b: string[]) => a.filter((id) => b.includes(id)).length / new Set([...a, ...b]).size;
    for (const w of [...scored.filter((w) => w.members.includes(selectedId)).slice(0, 3), ...scored]) {
      if (chosen.length >= capacity) break;
      if (!chosen.includes(w) && chosen.every((c) => overlap(c.members, w.members) < 0.6)) chosen.push(w);
    }
    for (const w of scored) if (chosen.length < capacity && !chosen.includes(w)) chosen.push(w);
    const centre = (w: { members: string[] }) => d3.median(w.members, (id) => pos.get(id)!)!;
    return chosen.sort((a, b) => centre(a) - centre(b) || b.members.length - a.members.length || a.word.localeCompare(b.word));
  }, [model, totals, order.length, keyOf, keys, pos, selectedId, capacity]);
  const rowH = Math.max(MIN_ROW, Math.min(MAX_ROW, (height - ROWS_Y - 4) / Math.max(1, rows.length)));
  const bottom = ROWS_Y + rows.length * rowH;

  // Streams: a Gaussian bump per mention, stacked by entity and centred on the row (d3 silhouette offset).
  const streams = useMemo(() => {
    const bw = Math.max(6, Math.min(1.1 * step, 18));
    const xs = d3.range(left, right + 1, 2);
    const shapes = rows.map((w) => {
      const values = xs.map((sx) => {
        const v: Record<string, number> = { sx };
        for (const key of keys) v[key] = 0;
        for (const id of w.members) v[keyOf.get(id)!] += Math.exp(-0.5 * ((sx - x(pos.get(id)!)) / bw) ** 2);
        return v;
      });
      return d3.stack<Record<string, number>>().keys(keys).offset(d3.stackOffsetSilhouette)(values);
    });
    const peak = Math.max(1.2, d3.max(shapes, (layers) => d3.max(layers.flat(), (point) => Math.max(Math.abs(point[0]), Math.abs(point[1])))) ?? 1);
    return { shapes, peak, xs };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, keys, keyOf, pos, left, right, step]);
  const amp = (rowH / 2 - 3) / streams.peak;
  const area = (cy: number) => d3.area<d3.SeriesPoint<Record<string, number>>>()
    .x((d) => d.data.sx).y0((d) => cy + d[0] * amp).y1((d) => cy + d[1] * amp).curve(d3.curveBasis);

  // Tree: leaves on the strip, merges up by Ward height (square-root scale spreads the low, fine merges).
  const maxH = d3.max(tree, (t) => t.h) ?? 1;
  const ty = d3.scaleSqrt().domain([0, maxH]).range([TREE_BOTTOM, TREE_TOP]);
  const nodeX: number[] = [];
  const at = (node: number) => (node < n ? { x: x(node), y: TREE_BOTTOM } : { x: nodeX[node - n], y: ty(tree[node - n].h) });
  tree.forEach((t) => { nodeX[t.k] = (at(t.a).x + at(t.b).x) / 2; });
  const within = (k: number) => new Set(leaves[k].map((p) => groups[p])).size === 1;
  const branchLeaves = branch === null ? null : new Set(leaves[branch]);
  const rowMembers = row ? new Set(rows.find((r) => r.word === row)?.members ?? []) : null;

  // Groups: contiguous runs of the order, shaded behind the strip and rows.
  const runs = useMemo(() => {
    const out: Array<{ g: number; from: number; to: number }> = [];
    groups.forEach((g, p) => (out.length && out[out.length - 1].g === g ? (out[out.length - 1].to = p) : out.push({ g, from: p, to: p })));
    return out;
  }, [groups]);

  // Brush the strip to pick a run of contexts; a plain click opens the mention under the pointer.
  useEffect(() => {
    const node = brushRef.current;
    if (!node) return;
    const index = (px: number) => Math.max(0, Math.min(order.length - 1, Math.floor((px - left) / step)));
    const brush = d3.brushX<unknown>().extent([[left, STRIP_Y - 3], [right, STRIP_Y + STRIP_H + 3]])
      .on("end", (event: d3.D3BrushEvent<unknown>) => {
        if (!event.sourceEvent) return;
        if (event.selection) {
          const [x0, x1] = event.selection as [number, number];
          const ids = order.filter((_, p) => x(p) >= x0 && x(p) <= x1);
          if (ids.length) pick.current(ids.length === 1 ? "A context" : `${ids.length} neighbouring contexts`, ids);
          d3.select(node).call(brush.move, null);
        } else if (svg.current) {
          select.current(order[index(d3.pointer(event.sourceEvent, svg.current)[0])]);
        }
      });
    d3.select(node).call(brush);
    d3.select(node).selectAll(".selection").attr("fill", INK).attr("fill-opacity", 0.08).attr("stroke", INK).attr("stroke-opacity", 0.4);
    return () => { d3.select(node).on(".brush", null).selectAll("*").remove(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [order, left, right, step]);

  const point = (event: React.PointerEvent, p: number) => {
    const box = svg.current?.getBoundingClientRect();
    setHover({ p, x: (event.clientX || 0) - (box?.left ?? 0), y: (event.clientY || 0) - (box?.top ?? 0) });
  };
  const sel = pos.get(selectedId);
  const selectedWords = new Set(rows.filter((w) => w.members.includes(selectedId)).map((w) => w.word));
  const maxCount = d3.max(rows, (w) => w.members.length) ?? 1;
  const dim = (id: string) => (lit && !highlighted.has(id)) || (branchLeaves && !branchLeaves.has(pos.get(id)!)) || (rowMembers && !rowMembers.has(id));

  return (
    <g data-testid="usage-clustergram" data-rows={rows.length} data-groups={runs.length} fontSize="11.5">
      {/* group shading */}
      {runs.map((run) => <rect key={`${run.g}-${run.from}`} data-testid={`usage-group-${run.g}`} x={x(run.from) - step / 2 + 1} y={STRIP_Y - 4}
        width={Math.max(1, (run.to - run.from + 1) * step - 2)} height={bottom - STRIP_Y + 6} rx={4} fill={BAND} />)}

      {/* context tree */}
      <g data-testid="usage-tree" fill="none">
        {tree.map((t) => {
          const a = at(t.a), b = at(t.b), y = ty(t.h);
          const on = branch !== null && leaves[branch].length >= leaves[t.k].length && leaves[t.k].every((p) => branchLeaves!.has(p));
          const d = `M${a.x},${a.y}V${y}H${b.x}V${b.y}`;
          return <g key={t.k} data-testid={`usage-node-${t.k}`} className="cursor-pointer"
            onPointerEnter={() => setBranch(t.k)} onPointerLeave={() => setBranch(null)}
            onClick={() => onPick(leaves[t.k].length === n ? "All contexts" : `${leaves[t.k].length} similar contexts`, leaves[t.k].map((p) => order[p]).filter(Boolean))}>
            <path d={d} stroke={on ? INK : within(t.k) ? MUTED : NEUTRAL} strokeWidth={on ? 1.8 : within(t.k) ? 1.3 : 1} strokeLinejoin="round" />
            <path d={d} stroke="transparent" strokeWidth={8} />
          </g>;
        })}
      </g>

      {/* entity strip (each mention's current entity), under a brush */}
      <g data-testid="usage-strip">
        {order.map((id, p) => {
          const key = keyOf.get(id)!;
          return <rect key={id} data-testid={`usage-strip-${id}`} data-entity={key} x={x(p) - step / 2 + (step > 4 ? 1 : 0)} y={STRIP_Y}
            width={Math.max(1, step - (step > 4 ? 2 : 0))} height={STRIP_H} rx={Math.min(3, step / 3)}
            fill={isEntity(key) ? fill(key) : "#ffffff"} stroke={isEntity(key) ? "none" : MUTED} strokeWidth={0.8}
            opacity={dim(id) ? 0.25 : 1} />;
        })}
      </g>
      <g ref={brushRef} onPointerMove={(event) => { const box = svg.current!.getBoundingClientRect(); const p = Math.floor((event.clientX - box.left - left) / step); if (p >= 0 && p < order.length) point(event, p); }}
        onPointerLeave={() => setHover(null)} />

      {/* the selected mention and the hovered one, through every row */}
      {sel !== undefined && <g pointerEvents="none">
        <path d={`M${x(sel) - 4},${STRIP_Y - 9}h8l-4,5z`} fill={INK} />
        <line x1={x(sel)} x2={x(sel)} y1={STRIP_Y + STRIP_H + 2} y2={bottom} stroke={INK} strokeOpacity={0.35} strokeWidth={1.2} />
      </g>}
      {hover && <line pointerEvents="none" x1={x(hover.p)} x2={x(hover.p)} y1={TREE_BOTTOM} y2={bottom} stroke={MUTED} strokeOpacity={0.5} strokeDasharray="2 3" />}

      {/* word rows */}
      {rows.map((w, i) => {
        const cy = ROWS_Y + i * rowH + rowH / 2;
        const mine = selectedWords.has(w.word);
        const pickWord = () => onPick(`“${w.word}”`, w.members);
        const counts = keys.map((key) => ({ key, ids: w.members.filter((id) => keyOf.get(id) === key) })).filter((c) => c.ids.length);
        const barH = Math.min(9, rowH * 0.36);
        let bx = right + 14;
        return <g key={w.word} data-testid={`usage-row-${w.word}`} onPointerEnter={() => setRow(w.word)} onPointerLeave={() => setRow(null)}>
          <rect x={0} y={cy - rowH / 2} width={width} height={rowH} fill={row === w.word ? "#eef2f7" : "transparent"} fillOpacity={0.6} />
          <g className="cursor-pointer" onClick={pickWord}>
            <title>{[w.word, ...w.also].map((word) => `“${word}”`).join(" ")}</title>
            <text data-testid={`usage-word-${w.word}`} x={left - 10} y={cy + 4} textAnchor="end" fontWeight={mine ? 700 : 500} fill={mine ? INK : "#475569"}
              tabIndex={0} role="button" onKeyDown={(event) => event.key === "Enter" && pickWord()}>
              {w.word.length > 12 ? `${w.word.slice(0, 11)}…` : w.word}{w.also.length > 0 && <tspan fill={NEUTRAL}> +</tspan>}
            </text>
          </g>
          <line x1={left} x2={right} y1={cy} y2={cy} stroke={RULE} />
          <g data-testid={`usage-stream-${w.word}`} pointerEvents="none">
            {streams.shapes[i].map((layer) => <path key={layer.key} d={area(cy)(layer) ?? ""} fill={fill(layer.key)} fillOpacity={0.5} stroke="#ffffff" strokeWidth={0.8} />)}
          </g>
          {w.members.map((id) => {
            const p = pos.get(id)!, key = keyOf.get(id)!, on = id === selectedId || hover?.p === p;
            return <circle key={id} data-testid={`usage-dot-${w.word}-${id}`} cx={x(p)} cy={cy} r={on ? 4.4 : 3}
              fill={isEntity(key) ? fill(key) : "#ffffff"} stroke={id === selectedId || (lit && highlighted.has(id)) ? INK : isEntity(key) ? "#ffffff" : MUTED}
              strokeWidth={id === selectedId ? 1.6 : 1.2} opacity={dim(id) && !rowMembers ? 0.3 : 1} className="cursor-pointer"
              onPointerEnter={(event) => point(event, p)} onPointerMove={(event) => point(event, p)} onPointerLeave={() => setHover(null)}
              onClick={() => onSelect(id)} />;
          })}
          {counts.map((c) => {
            const wd = Math.max(2, (BAR * c.ids.length) / maxCount);
            const seg = <rect key={c.key} data-testid={`usage-bar-${w.word}-${c.key}`} data-count={c.ids.length} x={bx} y={cy - barH / 2} width={Math.max(1, wd - 2)} height={barH} rx={2}
              fill={fill(c.key)} className="cursor-pointer" onClick={() => onPick(`“${w.word}” · ${name(c.key)}`, c.ids)}>
              <title>{`“${w.word}” · ${name(c.key)}`}</title>
            </rect>;
            bx += wd;
            return seg;
          })}
        </g>;
      })}

      {/* the overall mix, as the reference for the bars */}
      {(() => {
        let bx = right + 14;
        return keys.map((key) => {
          const wd = (BAR * totals.get(key)!) / order.length;
          const ids = order.filter((id) => keyOf.get(id) === key);
          const seg = <rect key={key} data-testid={`usage-total-${key}`} x={bx} y={STRIP_Y} width={Math.max(1, wd - 2)} height={STRIP_H} rx={3}
            fill={isEntity(key) ? fill(key) : "#ffffff"} stroke={isEntity(key) ? "none" : MUTED} strokeWidth={0.8} className="cursor-pointer"
            onClick={() => onPick(name(key), ids)}><title>{name(key)}</title></rect>;
          bx += wd;
          return seg;
        });
      })()}

      {hover && <Tooltip occurrence={model.byId.get(order[hover.p])!} entity={keyOf.get(order[hover.p])!} name={name} fill={fill} at={hover} width={width} height={height} />}
    </g>
  );
}

export function Tooltip({ occurrence, entity, name, fill, at, width, height }: {
  occurrence: PlanOccurrence; entity: string; name: (key: string) => string; fill: (key: string) => string; at: { x: number; y: number }; width: number; height: number;
}) {
  const left = (occurrence.context?.left ?? "").replace(/\s+/g, " ").slice(-90);
  const right = (occurrence.context?.right ?? "").replace(/\s+/g, " ").slice(0, 90);
  const w = Math.min(280, width - 8);
  return <foreignObject x={Math.max(4, Math.min(at.x + 14, width - w - 4))} y={at.y > height - 150 ? Math.max(0, at.y - 134) : at.y + 14} width={w} height={120} pointerEvents="none">
    <div data-testid="usage-tooltip" className="rounded-md border border-slate-200 bg-white/95 px-2.5 py-1.5 text-[12px] leading-snug text-slate-700 shadow-md">
      <div className="mb-0.5 flex items-center gap-1.5 font-semibold text-slate-900"><span className="h-2 w-2 shrink-0 rounded-full" style={{ background: fill(entity) }} />{name(entity)}</div>
      …{left}<b className="text-slate-900">{occurrence.surface}</b>{right}…
    </div>
  </foreignObject>;
}
