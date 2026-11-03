import { useEffect, useMemo, useRef, useState } from "react";
import { brush as d3brush, forceCollide, forceSimulation, forceX, forceY, interpolateLab, select, type BrushBehavior } from "d3";
import { hexbin } from "d3-hexbin";
import { Info, SquareDashedMousePointer } from "lucide-react";
import { ui } from "../../governance/ui";
import { cx } from "../../styles/boundaryUi";
import type { ContextMap, ContextMapPoint } from "../../types";
import { useMapZoom } from "./useMapZoom";
import { ZoomControls } from "./ZoomControls";

/** What a review hexagon's colour shows; size always shows how many review mentions it holds. */
export type MapMetric = "disputed" | "split" | "targets" | "reviewed";

/** Each colour metric: a one-hue light-to-dark ramp, matching the queue's bars where it has one. */
const METRICS: Record<MapMetric, { label: string; legend: string; hue: string; value: (points: ContextMapPoint[], reviewed: Set<string>) => number; low: string; high: string }> = {
  disputed: { label: "Disagree", legend: "Sources disagree", hue: ui.disagree, low: "0%", high: "100%",
    value: (points) => points.filter((p) => p.disputed).length / points.length },
  split: { label: "Annotators", legend: "Annotators differ", hue: "#475569", low: "0%", high: "100%",
    value: (points) => points.filter((p) => p.split).length / points.length },
  // Annotation diversity: distinct targets proposed per mention, 1 (all agree) to 3 or more.
  targets: { label: "Targets", legend: "Targets per mention", hue: "#5b4bb7", low: "1", high: "3+",
    value: (points) => Math.min(1, (points.reduce((sum, p) => sum + p.targets, 0) / points.length - 1) / 2) },
  reviewed: { label: "Reviewed", legend: "Reviewed (decision saved)", hue: "#0f766e", low: "0%", high: "100%",
    value: (points, reviewed) => points.filter((p) => reviewed.has(p.case_id)).length / points.length },
};
const ramp = (hue: string) => interpolateLab("#eef1f5", hue);

type Props = {
  map: ContextMap;
  /** Review items currently listed (search and filter applied): only their mentions are coloured. */
  visibleCaseIds: Set<string>;
  titles: Map<string, string>;
  openCaseId: string;
  /** A queue row under the pointer: its hexagons are outlined. */
  hoverCaseId?: string | null;
  reviewed: Set<string>;
  metric: MapMetric;
  metrics: MapMetric[];
  onMetric: (metric: MapMetric) => void;
  selectedOccurrenceId?: string | null;
  highlightIds?: string[];
  onSelectOccurrence: (id: string) => void;
  /** Mentions in a clicked hexagon or a brushed area, or null to clear. */
  onArea: (points: ContextMapPoint[] | null) => void;
  /** Mentions of the current area (clicked hexagon or brush); the rest of the map recedes. */
  areaIds?: Set<string> | null;
};

const W = 260, H = 196, PAD = 6, R = 6;
const OPEN = "#1f5fb0";

type Bin = { x: number; y: number; points: ContextMapPoint[] };

/**
 * View 1's context map for a text dataset: the table map's hexmap (MentionHexMap) over a label-blind
 * MiniLM + UMAP layout of every corpus mention, so nearby hexagons hold mentions whose sentences read
 * alike. Grey hexagons are corpus density; the review items' mentions are binned on the same grid,
 * sized by count and coloured by one chosen measure; the open item is outlined and its mentions are
 * points. Click a hexagon, or brush an area, to narrow the queue and highlight its mentions.
 */
export function ContextHexMap({ map, visibleCaseIds, titles, openCaseId, hoverCaseId = null, reviewed, metric, metrics, onMetric, selectedOccurrenceId = null, highlightIds = [], onSelectOccurrence, onArea, areaIds = null }: Props) {
  const [brushing, setBrushing] = useState(false);
  const [hover, setHover] = useState<string | null>(null);
  const { svgRef, view, zoomBy, resetZoom } = useMapZoom(W, H, () => !brushing);
  const sx = (x: number) => PAD + x * (W - 2 * PAD);
  const sy = (y: number) => PAD + y * (H - 2 * PAD);
  const layout = useMemo(() => hexbin<[number, number]>().radius(R).extent([[0, 0], [W, H]]), []);
  const corpus = useMemo(() => {
    const xs = map.corpus?.xs ?? [], ys = map.corpus?.ys ?? [];
    const bins = layout(xs.map((x, i) => [sx(x), sy(ys[i])] as [number, number]));
    const max = Math.max(1, ...bins.map((bin) => bin.length));
    return bins.map((bin) => ({ x: bin.x, y: bin.y, density: Math.sqrt(bin.length / max) }));
  }, [map, layout]);
  const points = useMemo(() => (map.review ?? []).filter((point) => visibleCaseIds.has(point.case_id)), [map, visibleCaseIds]);
  const bins = useMemo<Bin[]>(() => {
    // The corpus grid's radius and extent, so review hexagons sit exactly on corpus hexagons.
    const grouped = hexbin<ContextMapPoint>().x((p) => sx(p.x)).y((p) => sy(p.y)).radius(R).extent([[0, 0], [W, H]])(points);
    return grouped.map((bin) => ({ x: bin.x, y: bin.y, points: [...bin] }));
  }, [points]);
  const maxCount = Math.max(1, ...bins.map((bin) => bin.points.length));
  const color = ramp(METRICS[metric].hue);
  const hexPath = (radius: number) => hexbin().radius(radius).hexagon();
  // The open item's own mentions, nudged apart where sentences are near-identical (as in the table map).
  const own = useMemo(() => {
    const anchored = (map.review ?? []).filter((p) => p.case_id === openCaseId).map((p) => ({ id: p.id, x: sx(p.x), y: sy(p.y), ax: sx(p.x), ay: sy(p.y) }));
    const simulation = forceSimulation(anchored).force("x", forceX<(typeof anchored)[number]>((p) => p.ax).strength(0.35))
      .force("y", forceY<(typeof anchored)[number]>((p) => p.ay).strength(0.35)).force("collide", forceCollide(2.2)).stop();
    for (let tick = 0; tick < 80; tick += 1) simulation.tick();
    return anchored;
  }, [map, openCaseId]);
  const highlighted = new Set(highlightIds);
  const describe = (bin: Bin) => {
    const byItem = new Map<string, number>();
    for (const p of bin.points) byItem.set(p.case_id, (byItem.get(p.case_id) ?? 0) + 1);
    const names = [...byItem].sort((a, b) => b[1] - a[1]).map(([id]) => titles.get(id) ?? id);
    const share = METRICS[metric].value(bin.points, reviewed);
    const measure = metric === "targets" ? `${(bin.points.reduce((s, p) => s + p.targets, 0) / bin.points.length).toFixed(1)} targets per mention` : `${Math.round(share * 100)}% ${METRICS[metric].legend.toLowerCase()}`;
    return `${bin.points.length} ${bin.points.length === 1 ? "mention" : "mentions"} · ${names.slice(0, 3).join(", ")}${names.length > 3 ? ` +${names.length - 3}` : ""} · ${measure}`;
  };
  // An area brush (toggle): the drag selects instead of panning; the result narrows the queue.
  const brushLayer = useRef<SVGGElement>(null);
  const brushRef = useRef<BrushBehavior<unknown> | null>(null);
  const transform = useRef(view);
  transform.current = view;
  const pointsRef = useRef(points);
  pointsRef.current = points;
  useEffect(() => {
    if (!brushing || !brushLayer.current) return;
    const layer = select(brushLayer.current);
    const behaviour = d3brush().extent([[0, 0], [W, H]]).on("end", (event) => {
      if (!event.selection) return;
      const [[x0, y0], [x1, y1]] = event.selection as [[number, number], [number, number]];
      const { x, y, k } = transform.current;
      const inside = pointsRef.current.filter((p) => { const px = sx(p.x) * k + x, py = sy(p.y) * k + y; return px >= x0 && px <= x1 && py >= y0 && py <= y1; });
      onArea(inside.length ? inside : null);
      layer.call(behaviour.move, null);
      setBrushing(false);
    });
    brushRef.current = behaviour;
    layer.call(behaviour);
    return () => { layer.on(".brush", null); layer.selectAll("*").remove(); };
  }, [brushing, onArea]);
  // Mentions of a large open item would bury the hexagons: they appear once zoomed in.
  const showOwn = own.length <= 40 || view.k >= 2;

  return <div data-testid="context-hexmap" className="relative px-2 pb-1">
    <div className="relative">
    <svg ref={svgRef} viewBox={`0 0 ${W} ${H}`} className={cx("block h-auto w-full touch-none rounded-md bg-slate-50/60", brushing ? "cursor-crosshair" : view.k > 1 ? "cursor-grab active:cursor-grabbing" : "")}
      role="img" aria-label="Context map of the review items' mentions" onMouseLeave={() => setHover(null)}>
      <g transform={`translate(${view.x},${view.y}) scale(${view.k})`}>
        {corpus.map((bin, index) => <path key={index} d={hexPath(R)} transform={`translate(${bin.x},${bin.y})`} fill="#cbd5e1" fillOpacity={0.12 + 0.5 * bin.density} />)}
        {bins.map((bin) => {
          const value = METRICS[metric].value(bin.points, reviewed);
          const isOpen = bin.points.some((p) => p.case_id === openCaseId);
          const isHover = hoverCaseId ? bin.points.some((p) => p.case_id === hoverCaseId) : false;
          const inArea = !areaIds || bin.points.some((p) => areaIds.has(p.id));
          const radius = R * (0.5 + 0.5 * Math.sqrt(bin.points.length / maxCount));
          return <path key={`${bin.x}:${bin.y}`} data-testid="map-hex" data-count={bin.points.length} data-value={value.toFixed(2)} data-open={isOpen || undefined}
            d={hexPath(radius)} transform={`translate(${bin.x},${bin.y})`} fill={color(0.15 + 0.85 * value)} fillOpacity={inArea ? 1 : 0.3}
            stroke={isHover ? "#0f172a" : isOpen ? OPEN : "#ffffff"} strokeWidth={(isHover || isOpen ? 1.3 : 0.5) / view.k}
            className="cursor-pointer" onMouseEnter={() => setHover(describe(bin))} onClick={() => onArea(bin.points)}>
            <title>{describe(bin)}</title>
          </path>;
        })}
        {own.filter((point) => showOwn || point.id === selectedOccurrenceId).map((point) => {
          const selected = point.id === selectedOccurrenceId;
          const lit = highlighted.has(point.id);
          return <circle key={point.id} data-testid="map-mention" data-selected={selected || undefined} cx={point.x} cy={point.y} r={(selected ? 3.2 : 1.9) / Math.sqrt(view.k)}
            fill={selected ? "#ffffff" : OPEN} stroke={selected ? OPEN : lit ? ui.disagree : "#ffffff"} strokeWidth={(selected || lit ? 1.5 : 0.6) / view.k} className="cursor-pointer"
            onMouseEnter={() => setHover(`${titles.get(openCaseId) ?? "This item"} · open this mention`)} onClick={(event) => { event.stopPropagation(); onSelectOccurrence(point.id); }}>
            <title>Open this mention</title>
          </circle>;
        })}
      </g>
      <g ref={brushLayer} />
    </svg>
    {(hover || Boolean(areaIds)) && <div className="pointer-events-none absolute inset-x-1 bottom-1 flex items-center justify-between gap-2 rounded bg-white/90 px-1.5 py-0.5 text-[12px] text-slate-600 shadow-sm">
      <span data-testid="map-caption" className="min-w-0 truncate">{hover ?? "Queue narrowed to the selected area"}</span>
      {Boolean(areaIds) && <button type="button" data-testid="map-clear-area" onClick={() => onArea(null)} className={cx(ui.link, "pointer-events-auto shrink-0")}>Clear area</button>}
    </div>}
    </div>
    <ZoomControls zoomBy={zoomBy} resetZoom={resetZoom} zoomed={view.k > 1.01}>
      <button type="button" aria-label="Select an area" aria-pressed={brushing} title="Select an area (drag)" onClick={() => setBrushing(!brushing)}
        className={cx("grid h-5 w-5 place-items-center border-b border-slate-200", brushing ? "bg-slate-800 text-white" : "text-slate-600 hover:bg-slate-100")}><SquareDashedMousePointer size={12} /></button>
    </ZoomControls>
    <MapLegend map={map} metric={metric} metrics={metrics} onMetric={onMetric} maxCount={maxCount} reviewCount={(map.review ?? []).length} />
  </div>;
}

/** Every encoding on the map, with what it means; how positions are made opens from "About". */
function MapLegend({ map, metric, metrics, onMetric, maxCount, reviewCount }: { map: ContextMap; metric: MapMetric; metrics: MapMetric[]; onMetric: (metric: MapMetric) => void; maxCount: number; reviewCount: number }) {
  const color = ramp(METRICS[metric].hue);
  const hex = (radius: number, fill: string, stroke = "none") => <svg width={14} height={14} viewBox="-7 -7 14 14" aria-hidden="true" className="shrink-0"><path d={hexbin().radius(radius).hexagon()} fill={fill} stroke={stroke} strokeWidth={1.3} /></svg>;
  const evaluation = map.evaluation ?? {};
  return <div data-testid="map-legend" className="space-y-0.5 px-2 pt-1 text-[12px] text-slate-500">
    <div className="flex items-center gap-1.5">
      {/* The colour's meaning is the selector itself: one measure at a time. */}
      <select aria-label="Colour hexagons by" data-testid="map-metric" value={metric} onChange={(event) => onMetric(event.target.value as MapMetric)}
        className={cx("min-w-0 flex-1 truncate rounded bg-transparent py-0.5 text-[12.5px] font-semibold text-slate-700 hover:bg-slate-100", ui.focus)}>
        {metrics.map((key) => <option key={key} value={key}>{METRICS[key].legend}</option>)}
      </select>
      <span className="inline-flex shrink-0 items-center gap-1 tabular-nums">{METRICS[metric].low}<span aria-hidden="true" className="h-2 w-9 rounded-sm" style={{ background: `linear-gradient(90deg, ${color(0.15)}, ${color(1)})` }} />{METRICS[metric].high}</span>
    </div>
    <div className="flex flex-wrap items-center gap-x-2.5 gap-y-0.5">
    <span className="inline-flex items-center gap-0.5" title="Hexagon size: review mentions in it">{hex(3.2, "#94a3b8")}{hex(6, "#94a3b8")}<span className="tabular-nums">1–{maxCount}</span></span>
    <span className="inline-flex items-center gap-1" title={`All ${(map.corpus_count ?? 0).toLocaleString()} mentions in the corpus, as density`}>{hex(5, "#cbd5e1")}corpus</span>
    <span className="inline-flex items-center gap-1">{hex(5, "none", OPEN)}open</span>
    <details className="group relative ml-auto">
      <summary className={cx("inline-flex cursor-pointer list-none items-center gap-1 [&::-webkit-details-marker]:hidden hover:text-[#155d8d]", ui.focus)}><Info size={14} aria-label="About this map" /></summary>
      <div data-testid="map-about" className="absolute right-0 z-20 mt-1 w-64 rounded-md bg-white p-2.5 text-[12px] leading-snug text-slate-600 shadow-lg ring-1 ring-slate-200">
        <p className="m-0">Position: each mention's sentence, embedded with MiniLM and laid out with UMAP. Nearby means similar wording and context. Labels, references and outcomes are not used to place mentions.</p>
        <p className="m-0 mt-1">Coloured hexagons: the {reviewCount} mentions of this dataset's review items, sized by count. Click one, or drag an area with the select tool, to narrow the queue.</p>
        <p className="m-0 mt-1">{(map.corpus_count ?? 0).toLocaleString()} corpus mentions ({map.corpus_source}).{typeof evaluation.trustworthiness_k10 === "number" ? ` Neighbourhood trustworthiness ${evaluation.trustworthiness_k10.toFixed(2)};` : ""}{typeof evaluation.shuffled_knn10_overlap === "number" ? ` ${Math.round(evaluation.shuffled_knn10_overlap * 100)}% of near neighbours stay together when the input order changes, so read regions, not exact spots.` : ""}</p>
      </div>
    </details>
    </div>
  </div>;
}
