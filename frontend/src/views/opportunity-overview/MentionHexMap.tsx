import { useEffect, useMemo, useRef, useState } from "react";
import { forceCollide, forceSimulation, forceX, forceY, select, zoom, zoomIdentity, type ZoomBehavior } from "d3";
import { Maximize2, Minus, Plus } from "lucide-react";
import { hexbin } from "d3-hexbin";
import type { GlobalSemanticMap, ReviewTaskOverview, ReviewType } from "../../types";

type Props = {
  map: GlobalSemanticMap;
  /** Every mention in View 1, with its problem type. */
  tasks: ReviewTaskOverview[];
  /** The selected problem type, or "all". */
  filter: ReviewType | "all";
  selectedRegionId: string;
  /** Annotation ids of the selected mention's cells, drawn as individual points. */
  cellIds?: string[];
  selectedCaseId?: string | null;
  onCellSelect?: (caseId: string) => void;
  /** Region ids of the mentions in the clicked area, or null to clear. */
  onArea: (regionIds: string[] | null) => void;
  activeArea: boolean;
  /** A mention is being opened: the overview fades until it arrives. */
  loading?: boolean;
};

const W = 260, H = 300, PAD = 6, RADIUS = 6.5;
const BLUE = "#246ea8", FAINT = "#e7edf2", POINT = "#0d4f7a";
const norm = (value: string) => value.trim().toLocaleLowerCase();
const targetOf = (caseId: string) => caseId.split(":").slice(1).join(":") || caseId;

type Bin = { x: number; y: number; cells: number; byType: Map<ReviewType, number>; regions: Map<string, ReviewTaskOverview> };

/**
 * View 1's semantic overview. Positions come from the backend's corpus map (MiniLM context
 * embeddings where available, the representation the boundary graph uses). Every occurrence of a
 * View 1 mention is binned into hexagons over a faint corpus-density background; selecting a problem
 * type keeps only hexagons holding that type in colour; the selected mention's cells are drawn as
 * individual points; clicking a hexagon narrows the list, clicking a point opens that cell.
 */
export function MentionHexMap({ map, tasks, filter, selectedRegionId, cellIds = [], selectedCaseId = null, onCellSelect, onArea, activeArea, loading = false }: Props) {
  const [hover, setHover] = useState<string | null>(null);
  // Pan and zoom: drag to pan, pinch (or ctrl/⌘ + scroll) to zoom; plain scrolling still scrolls View 1.
  const svgRef = useRef<SVGSVGElement>(null);
  const zoomRef = useRef<ZoomBehavior<SVGSVGElement, unknown> | null>(null);
  const [view, setView] = useState({ x: 0, y: 0, k: 1 });
  useEffect(() => {
    if (!svgRef.current) return;
    const behaviour = zoom<SVGSVGElement, unknown>().scaleExtent([1, 8])
      // A gentle pinch: d3's default multiplies ctrl-wheel (pinch) deltas by ten.
      .wheelDelta((event: WheelEvent) => -event.deltaY * (event.deltaMode === 1 ? 0.05 : 0.004)).extent([[0, 0], [W, H]]).translateExtent([[0, 0], [W, H]])
      .filter((event: Event) => (event.type === "wheel" ? (event as WheelEvent).ctrlKey || (event as WheelEvent).metaKey : !(event as MouseEvent).button))
      .on("zoom", (event) => setView({ x: event.transform.x, y: event.transform.y, k: event.transform.k }));
    zoomRef.current = behaviour;
    const svg = select(svgRef.current).call(behaviour);
    return () => { svg.on(".zoom", null); };
  }, []);
  const zoomBy = (factor: number) => { if (svgRef.current && zoomRef.current) select(svgRef.current).transition().duration(200).call(zoomRef.current.scaleBy, factor); };
  const resetZoom = () => { if (svgRef.current && zoomRef.current) select(svgRef.current).transition().duration(200).call(zoomRef.current.transform, zoomIdentity); };
  // Every projected cell: the full target corpus when the map carries it, else the review sample.
  const cells = useMemo(() => {
    const corpus = map.target_corpus;
    if (corpus && corpus.target_ids.length) return corpus.target_ids.map((id, index) => ({ id, surface: corpus.surface_values[index] ?? "", x: corpus.xs[index], y: corpus.ys[index] }));
    return map.review_case_points.map((point) => ({ id: targetOf(point.case_id), surface: point.surface_value, x: point.x, y: point.y }));
  }, [map]);
  // The map is fitted to where View 1's mentions actually occur; corpus regions beyond them (islands
  // with no mention cell) would be uninformative and unclickable, so they are not drawn.
  const bounds = useMemo(() => {
    const mentions = new Set(tasks.map((task) => norm(task.surface_mention)));
    const xs: number[] = [], ys: number[] = [];
    for (const cell of cells) if (mentions.has(norm(cell.surface))) { xs.push(cell.x); ys.push(cell.y); }
    if (!xs.length) return { x0: 0, x1: 1, y0: 0, y1: 1 };
    const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    const padX = Math.max(0.01, (x1 - x0) * 0.04), padY = Math.max(0.01, (y1 - y0) * 0.04);
    return { x0: x0 - padX, x1: x1 + padX, y0: y0 - padY, y1: y1 + padY };
  }, [cells, tasks]);
  const scale = useMemo(() => ({
    x: (x: number) => PAD + ((x - bounds.x0) / Math.max(1e-6, bounds.x1 - bounds.x0)) * (W - PAD * 2),
    y: (y: number) => PAD + ((y - bounds.y0) / Math.max(1e-6, bounds.y1 - bounds.y0)) * (H - PAD * 2),
  }), [bounds]);
  const { corpus, bins } = useMemo(() => {
    const corpusLayout = hexbin<[number, number, number]>().radius(RADIUS).extent([[0, 0], [W, H]]);
    const inside = (point: { x: number; y: number }) => point.x >= bounds.x0 && point.x <= bounds.x1 && point.y >= bounds.y0 && point.y <= bounds.y1;
    const corpus = corpusLayout(map.landscape_points.filter(inside).map((point) => [scale.x(point.x), scale.y(point.y), point.annotation_count] as [number, number, number]))
      .map((bin) => ({ x: bin.x, y: bin.y, weight: bin.reduce((sum, point) => sum + point[2], 0) }));
    // Each View 1 mention's occurrences, tied by their text.
    const byMention = new Map(tasks.map((task) => [norm(task.surface_mention), task]));
    const placed = cells.flatMap((cell) => { const task = byMention.get(norm(cell.surface)); return task ? [{ x: scale.x(cell.x), y: scale.y(cell.y), task }] : []; });
    const cellLayout = hexbin<(typeof placed)[number]>().x((item) => item.x).y((item) => item.y).radius(RADIUS).extent([[0, 0], [W, H]]);
    const bins: Bin[] = cellLayout(placed).map((group) => {
      const byType = new Map<ReviewType, number>();
      for (const item of group) byType.set(item.task.review_type, (byType.get(item.task.review_type) ?? 0) + 1);
      return { x: group.x, y: group.y, cells: group.length, byType, regions: new Map(group.map((item) => [item.task.source_risk_region_id, item.task] as const)) };
    });
    return { corpus, bins };
  }, [map, tasks, cells, bounds, scale]);
  // The selected mention's own cells, exactly where the map places them.
  const points = useMemo(() => {
    const index = new Map(cells.map((cell) => [cell.id, cell]));
    const anchored = cellIds.flatMap((caseId) => { const cell = index.get(targetOf(caseId)); return cell ? [{ caseId, x: scale.x(cell.x), y: scale.y(cell.y), ax: scale.x(cell.x), ay: scale.y(cell.y) }] : []; });
    // Cells with near-identical context would stack; a short collision pass keeps every one visible
    // and clickable while each stays close to its projected position.
    const simulation = forceSimulation(anchored).force("x", forceX<(typeof anchored)[number]>((item) => item.ax).strength(0.35))
      .force("y", forceY<(typeof anchored)[number]>((item) => item.ay).strength(0.35)).force("collide", forceCollide(2.5)).stop();
    for (let tick = 0; tick < 80; tick += 1) simulation.tick();
    return anchored.map((item) => ({ caseId: item.caseId, x: Math.max(2, Math.min(W - 2, item.x)), y: Math.max(2, Math.min(H - 2, item.y)) }));
  }, [cells, cellIds, scale]);
  const maxWeight = Math.max(1, ...corpus.map((bin) => bin.weight));
  const hexPath = hexbin().radius(RADIUS).hexagon();
  // A hexagon's weight is its cells of the selected problem type (all cells for "All").
  const weightOf = (bin: Bin) => (filter === "all" ? bin.cells : bin.byType.get(filter) ?? 0);
  const maxWeightOfType = Math.max(1, ...bins.map(weightOf));
  const matches = (bin: Bin) => weightOf(bin) > 0;
  const describe = (bin: Bin) => {
    const mentions = [...bin.regions.values()].sort((a, b) => b.priority_score - a.priority_score);
    const types = new Map<string, number>();
    for (const task of mentions) types.set(task.review_type, (types.get(task.review_type) ?? 0) + 1);
    return `${filter === "all" ? `${bin.cells} cells` : `${bin.byType.get(filter) ?? 0} of ${bin.cells} cells ${filter}`} · ${mentions.slice(0, 3).map((task) => task.surface_mention).join(", ")}${mentions.length > 3 ? ` +${mentions.length - 3}` : ""}`
      + ` · ${[...types].map(([type, count]) => `${type} ${count}`).join(", ")}`;
  };
  const selectedTask = tasks.find((task) => task.source_risk_region_id === selectedRegionId);

  return <div className={`relative border-b border-slate-200 px-2 py-1 transition-opacity ${loading ? "opacity-45" : ""}`} data-testid="mention-hexmap" aria-busy={loading || undefined}>
    <svg ref={svgRef} viewBox={`0 0 ${W} ${H}`} className={`block h-auto w-full touch-none ${view.k > 1 ? "cursor-grab active:cursor-grabbing" : ""}`} role="img" aria-label="Semantic overview of review mentions" onMouseLeave={() => setHover(null)}>
      <g transform={`translate(${view.x},${view.y}) scale(${view.k})`}>
      {corpus.map((bin, index) => <path key={index} d={hexPath} transform={`translate(${bin.x},${bin.y})`} fill={FAINT} fillOpacity={0.25 + 0.6 * Math.sqrt(bin.weight / maxWeight)} />)}
      {bins.map((bin) => {
        const on = matches(bin);
        // Only the selected problem type keeps colour; other mention areas recede almost fully.
        return <path key={`${bin.x}:${bin.y}`} d={hexPath} transform={`translate(${bin.x},${bin.y})`} data-match={on}
          fill={on ? BLUE : "#d8e1e8"} fillOpacity={on ? 0.12 + 0.88 * Math.sqrt(weightOf(bin) / maxWeightOfType) : 0.35} stroke="#ffffff" strokeWidth={0.6 / view.k}
          className="cursor-pointer" onMouseEnter={() => setHover(describe(bin))} onClick={() => onArea([...bin.regions.keys()])}>
          <title>{describe(bin)}</title>
        </path>;
      })}
      {points.map((point) => {
        const selected = point.caseId === selectedCaseId;
        return <circle key={point.caseId} data-testid="hexmap-cell" cx={point.x} cy={point.y} r={(selected ? 3.2 : 2.1) / Math.sqrt(view.k)} fill={selected ? "#ffffff" : POINT}
          stroke={selected ? POINT : "#ffffff"} strokeWidth={(selected ? 1.6 : 0.6) / view.k} className="cursor-pointer"
          onMouseEnter={() => setHover(`${selectedTask?.surface_mention ?? "Cell"} · ${point.caseId.split(":").pop()}`)} onClick={() => onCellSelect?.(point.caseId)}>
          <title>{`Open this cell of ${selectedTask?.surface_mention ?? "the mention"}`}</title>
        </circle>;
      })}
      </g>
    </svg>
    {/* Zoom controls; the same as pinching. */}
    <div className="absolute right-3 top-2 flex flex-col overflow-hidden rounded border border-slate-200 bg-white/90 shadow-sm">
      <button type="button" aria-label="Zoom in" onClick={() => zoomBy(1.6)} className="grid h-5 w-5 place-items-center text-slate-600 hover:bg-slate-100"><Plus size={12} /></button>
      <button type="button" aria-label="Zoom out" onClick={() => zoomBy(1 / 1.6)} className="grid h-5 w-5 place-items-center border-t border-slate-200 text-slate-600 hover:bg-slate-100"><Minus size={12} /></button>
      {view.k > 1.01 && <button type="button" aria-label="Reset zoom" onClick={resetZoom} className="grid h-5 w-5 place-items-center border-t border-slate-200 text-slate-600 hover:bg-slate-100"><Maximize2 size={11} /></button>}
    </div>
    <div className="flex min-h-[14px] items-center justify-between gap-2 text-[9.5px] text-slate-500">
      <span className="min-w-0 truncate">{loading ? <span role="status" className="inline-flex items-center gap-1 font-semibold text-[#1f5fb0]"><i aria-hidden="true" className="h-2.5 w-2.5 animate-spin rounded-full border-[1.5px] border-[#c9dbea] border-t-[#1f5fb0] motion-reduce:animate-none" />Loading {selectedTask?.surface_mention ?? "mention"}…</span> : hover ?? (points.length ? `● ${points.length} cells of ${selectedTask?.surface_mention ?? "the selected mention"} · pinch to zoom, drag to pan` : "Hexagons: mention cells by context · pinch to zoom, drag to pan")}</span>
      {activeArea && <button type="button" onClick={() => onArea(null)} className="shrink-0 font-semibold text-[#176ca6] hover:underline">Clear area</button>}
    </div>
  </div>;
}
