import { useEffect, useMemo, useRef, useState } from "react";
import { brush as d3brush, forceCollide, forceSimulation, forceX, forceY, select, type BrushBehavior } from "d3";
import { hexbin } from "d3-hexbin";
import { Info, SquareDashedMousePointer } from "lucide-react";
import { ui } from "../../governance/ui";
import { cx } from "../../styles/boundaryUi";
import type { ContextMap, ContextMapPoint } from "../../types";
import { useMapZoom } from "./useMapZoom";
import { ZoomControls } from "./ZoomControls";

/** Which review mentions a hexagon counts: all, or only those with the queue's chosen problem. */
export type MapFilter = "all" | "disputed" | "splits";

type Props = {
  map: ContextMap;
  /** Review items currently listed (search and filter applied): only their mentions are counted. */
  visibleCaseIds: Set<string>;
  titles: Map<string, string>;
  openCaseId: string;
  filter: MapFilter;
  /** The open item's mention being read in View 2, drawn as a ringed dot. */
  selectedOccurrenceId?: string | null;
  onSelectOccurrence?: (occurrenceId: string) => void;
  /** Mentions in a clicked hexagon or a brushed area, or null to clear. */
  onArea: (points: ContextMapPoint[] | null) => void;
  /** Mentions of the current area (clicked hexagon or brush); the rest of the map recedes. */
  areaIds?: Set<string> | null;
};

// The table map's encoding (MentionHexMap): one blue for review mentions, a faint corpus, dark dots.
const W = 260, H = 196, PAD = 6, R = 6;
const BLUE = "#246ea8", FAINT = "#e7edf2", POINT = "#0d4f7a", MUTED = "#d8e1e8";
const counts = (filter: MapFilter) => (p: ContextMapPoint) => filter === "all" || (filter === "disputed" ? p.disputed : Boolean(p.split));

type Bin = { x: number; y: number; points: ContextMapPoint[]; weight: number };

/**
 * View 1's context map for a text dataset, drawn like the table map (MentionHexMap) over a
 * label-blind MiniLM + UMAP layout of every corpus mention: nearby hexagons hold mentions whose
 * sentences read alike. A faint grey hexagon is the corpus (darker = more mentions); a blue one
 * holds review mentions (darker = more of them, counting only the queue's chosen problem); dark
 * dots are the open item's own mentions (click one to read it in View 2; the ringed one is being
 * read). Click a hexagon, or brush an area, to narrow the queue and highlight its mentions.
 */
export function ContextHexMap({ map, visibleCaseIds, titles, openCaseId, filter, selectedOccurrenceId = null, onSelectOccurrence, onArea, areaIds = null }: Props) {
  const [brushing, setBrushing] = useState(false);
  const [hover, setHover] = useState<string | null>(null);
  const { svgRef, view, zoomBy, resetZoom } = useMapZoom(W, H, () => !brushing);
  const sx = (x: number) => PAD + x * (W - 2 * PAD);
  const sy = (y: number) => PAD + y * (H - 2 * PAD);
  const corpus = useMemo(() => {
    const xs = map.corpus?.xs ?? [], ys = map.corpus?.ys ?? [];
    const bins = hexbin<[number, number]>().radius(R).extent([[0, 0], [W, H]])(xs.map((x, i) => [sx(x), sy(ys[i])] as [number, number]));
    const max = Math.max(1, ...bins.map((bin) => bin.length));
    return bins.map((bin) => ({ x: bin.x, y: bin.y, density: bin.length / max }));
  }, [map]);
  const points = useMemo(() => (map.review ?? []).filter((point) => visibleCaseIds.has(point.case_id)), [map, visibleCaseIds]);
  const bins = useMemo<Bin[]>(() => {
    // The corpus grid's radius and extent, so review hexagons sit exactly on corpus hexagons.
    const grouped = hexbin<ContextMapPoint>().x((p) => sx(p.x)).y((p) => sy(p.y)).radius(R).extent([[0, 0], [W, H]])(points);
    return grouped.map((bin) => ({ x: bin.x, y: bin.y, points: [...bin], weight: bin.filter(counts(filter)).length }));
  }, [points, filter]);
  const maxWeight = Math.max(1, ...bins.map((bin) => bin.weight));
  // The open item's mentions, where the map places them; near-identical sentences would stack, so a
  // short collision pass keeps every dot visible and clickable close to its position.
  const dots = useMemo(() => {
    const anchored = (map.review ?? []).filter((p) => p.case_id === openCaseId).map((p) => ({ id: p.id, x: sx(p.x), y: sy(p.y), ax: sx(p.x), ay: sy(p.y) }));
    const simulation = forceSimulation(anchored).force("x", forceX<(typeof anchored)[number]>((d) => d.ax).strength(0.35))
      .force("y", forceY<(typeof anchored)[number]>((d) => d.ay).strength(0.35)).force("collide", forceCollide(2.5)).stop();
    for (let tick = 0; tick < 80; tick += 1) simulation.tick();
    return anchored.map((d) => ({ id: d.id, x: Math.max(2, Math.min(W - 2, d.x)), y: Math.max(2, Math.min(H - 2, d.y)) }));
  }, [map, openCaseId]);
  const hexPath = hexbin().radius(R).hexagon();
  const openTitle = titles.get(openCaseId) ?? "the open item";
  const what = filter === "all" ? "" : filter === "disputed" ? " where sources disagree" : " where annotators differ";
  const describe = (bin: Bin) => {
    const byItem = new Map<string, number>();
    for (const p of bin.points) byItem.set(p.case_id, (byItem.get(p.case_id) ?? 0) + 1);
    const names = [...byItem].sort((a, b) => b[1] - a[1]).map(([id]) => titles.get(id) ?? id);
    const count = filter === "all" ? `${bin.points.length} ${bin.points.length === 1 ? "mention" : "mentions"}` : `${bin.weight} of ${bin.points.length} mentions${what}`;
    return `${count} · ${names.slice(0, 3).join(", ")}${names.length > 3 ? ` +${names.length - 3}` : ""}`;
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

  return <div data-testid="context-hexmap" className="relative border-b border-slate-200 px-2 pb-1">
    <div className="relative">
    <svg ref={svgRef} viewBox={`0 0 ${W} ${H}`} className={cx("block h-auto w-full touch-none", brushing ? "cursor-crosshair" : view.k > 1 ? "cursor-grab active:cursor-grabbing" : "")}
      role="img" aria-label="Context map of the review items' mentions" onMouseLeave={() => setHover(null)}>
      <g transform={`translate(${view.x},${view.y}) scale(${view.k})`}>
        {corpus.map((bin, index) => <path key={index} d={hexPath} transform={`translate(${bin.x},${bin.y})`} fill={FAINT} fillOpacity={0.25 + 0.6 * Math.sqrt(bin.density)} />)}
        {bins.map((bin) => {
          const on = bin.weight > 0;
          const inArea = !areaIds || bin.points.some((p) => areaIds.has(p.id));
          return <path key={`${bin.x}:${bin.y}`} data-testid="map-hex" data-count={bin.points.length} data-weight={bin.weight}
            data-open={bin.points.some((p) => p.case_id === openCaseId) || undefined}
            d={hexPath} transform={`translate(${bin.x},${bin.y})`} fill={on ? BLUE : MUTED}
            fillOpacity={(on ? 0.12 + 0.88 * Math.sqrt(bin.weight / maxWeight) : 0.35) * (inArea ? 1 : 0.3)} stroke="#ffffff" strokeWidth={0.6 / view.k}
            className="cursor-pointer" onMouseEnter={() => setHover(describe(bin))} onClick={() => onArea(bin.points)}>
            <title>{describe(bin)}</title>
          </path>;
        })}
        {dots.map((dot) => {
          const selected = dot.id === selectedOccurrenceId;
          return <circle key={dot.id} data-testid="map-mention" data-occurrence={dot.id} data-selected={selected || undefined} cx={dot.x} cy={dot.y}
            r={(selected ? 3.2 : 2.1) / Math.sqrt(view.k)} fill={selected ? "#ffffff" : POINT} stroke={selected ? POINT : "#ffffff"} strokeWidth={(selected ? 1.6 : 0.6) / view.k}
            className="cursor-pointer" onMouseEnter={() => setHover(`${openTitle} · ${selected ? "the mention you're reading" : "click to read this mention"}`)}
            onClick={(event) => { event.stopPropagation(); onSelectOccurrence?.(dot.id); }}>
            <title>{selected ? `The ${openTitle} mention you're reading` : `Read this mention of ${openTitle}`}</title>
          </circle>;
        })}
      </g>
      <g ref={brushLayer} />
    </svg>
    </div>
    <ZoomControls zoomBy={zoomBy} resetZoom={resetZoom} zoomed={view.k > 1.01}>
      <button type="button" aria-label="Select an area" aria-pressed={brushing} title="Select an area (drag)" onClick={() => setBrushing(!brushing)}
        className={cx("grid h-5 w-5 place-items-center border-b border-slate-200", brushing ? "bg-slate-800 text-white" : "text-slate-600 hover:bg-slate-100")}><SquareDashedMousePointer size={12} /></button>
    </ZoomControls>
    <div className="flex min-h-[18px] items-center justify-between gap-2 text-[12px] text-slate-500">
      <span data-testid="map-caption" className="min-w-0 truncate">{hover ?? (areaIds ? "Queue narrowed to the selected area"
        : dots.length ? `● ${dots.length} mentions of ${openTitle} · click a dot to read it` : "Hexagons: review mentions by context")}</span>
      {areaIds && <button type="button" data-testid="map-clear-area" onClick={() => onArea(null)} className={cx(ui.link, "shrink-0")}>Clear area</button>}
    </div>
    <MapLegend map={map} filter={filter} reviewCount={(map.review ?? []).length} />
  </div>;
}

/** Every mark on the map, with what it means; how positions are made opens from "About". */
function MapLegend({ map, filter, reviewCount }: { map: ContextMap; filter: MapFilter; reviewCount: number }) {
  const hex = (fill: string, opacity = 1) => <svg width={12} height={12} viewBox="-7 -7 14 14" aria-hidden="true" className="shrink-0"><path d={hexbin().radius(6.5).hexagon()} fill={fill} fillOpacity={opacity} /></svg>;
  const evaluation = map.evaluation ?? {};
  return <div data-testid="map-legend" className="flex flex-wrap items-center gap-x-2.5 gap-y-0.5 text-[12px] text-slate-500">
    <span className="inline-flex items-center gap-1" title={`Darker = more review mentions in the hexagon${filter === "all" ? "" : filter === "disputed" ? " where sources disagree" : " where annotators differ"}`}>{hex(BLUE, 0.2)}{hex(BLUE, 0.6)}{hex(BLUE)}
      {filter === "all" ? "mentions" : filter === "disputed" ? "disagree" : "differ"}</span>
    <span className="inline-flex items-center gap-1"><span aria-hidden="true" className="h-2 w-2 rounded-full" style={{ background: POINT }} />open item</span>
    <span className="inline-flex items-center gap-1" title={`Where the dataset's other ${(map.corpus_count ?? 0).toLocaleString()} mentions are`}>{hex(FAINT)}corpus</span>
    <details className="group relative ml-auto">
      <summary className={cx("inline-flex cursor-pointer list-none items-center gap-1 [&::-webkit-details-marker]:hidden hover:text-[#155d8d]", ui.focus)}><Info size={14} aria-label="About this map" /></summary>
      <div data-testid="map-about" className="absolute right-0 z-20 mt-1 w-64 rounded-md bg-white p-2.5 text-[12px] leading-snug text-slate-600 shadow-lg ring-1 ring-slate-200">
        <p className="m-0">Position: each mention's sentence, embedded with MiniLM and laid out with UMAP. Nearby means similar wording and context. Labels, references and outcomes are not used to place mentions.</p>
        <p className="m-0 mt-1">Blue hexagons: the {reviewCount} mentions of this dataset's review items; darker holds more (only the chosen problem, when a filter is on). Dots: the open item's mentions. Click a hexagon, or drag an area with the select tool, to narrow the queue.</p>
        <p className="m-0 mt-1">{(map.corpus_count ?? 0).toLocaleString()} corpus mentions ({map.corpus_source}).{typeof evaluation.trustworthiness_k10 === "number" ? ` Neighbourhood trustworthiness ${evaluation.trustworthiness_k10.toFixed(2)};` : ""}{typeof evaluation.shuffled_knn10_overlap === "number" ? ` ${Math.round(evaluation.shuffled_knn10_overlap * 100)}% of near neighbours stay together when the input order changes, so read regions, not exact spots.` : ""}</p>
      </div>
    </details>
  </div>;
}
