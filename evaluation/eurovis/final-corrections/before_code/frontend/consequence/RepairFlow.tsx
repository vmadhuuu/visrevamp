import { useLayoutEffect, useMemo, useRef, useState } from "react";
import { easeCubicOut, select } from "d3";
import { useSvgSize } from "../../../hooks/useSvgSize";
import { layoutFlow, OTHER_SOURCES, OTHER_TARGETS, ribbonPath, withCount, wrapWords, type FlowColumn, type FlowItem, type FlowNode, type FlowRibbon } from "./flowModel";

// ── RepairFlow.tsx ────────────────────────────────────────────────────────────────────────────
/**
 * The repair flow: each occurrence's path left to right through a few columns (context group → current entity →
 * what the shown plan does → resulting entity; only the first two before anything is proposed). A ribbon's width is
 * its exact occurrence count; saturated ribbons carry occurrences whose entity differs between A and B, so a change
 * can be followed from its context to its result. Hover names a ribbon's two ends and its count; a click highlights
 * exactly its occurrences on the field (again to release), and highlighted occurrences are traced through every
 * column; a click on empty space clears. Switching A/B re-flows the same keyed ribbons with a short transition.
 */

const DURATION = 450;
const BAR = 5;
const LINE = 10.5; // label line height

const plain = (text: string) => text.replace(/ \(Q\d+\)$/, "").replace(/ · no entity$/, "");
const reduced = () => typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const clamp = (value: number, low: number, high: number) => Math.min(high, Math.max(low, value));

function Dot({ color, hollow, size = 9 }: { color: string; hollow: boolean; size?: number }) {
  return <svg width={size} height={size} aria-hidden="true" className="shrink-0"><circle cx={size / 2} cy={size / 2} r={size / 2 - 1} fill={hollow ? "#fff" : color} stroke={hollow ? "#898781" : "none"} strokeWidth="1" /></svg>;
}

export function RepairFlow({ items, headings, columns, onHighlight, onClear, activeLabel, highlighted, scopeIds = [], testId = "repair-flow" }: {
  items: FlowItem[];
  /** One heading per column. */
  headings: string[];
  columns?: FlowColumn[];
  onHighlight: (label: string, ids: string[]) => void;
  onClear: () => void;
  activeLabel?: string | null;
  /** Occurrences highlighted anywhere (field, other views): traced through the flow; ribbons without any recede. */
  highlighted?: Set<string> | null;
  /** Occurrences whose outcome changes without an entity change: a small note, shown only when there are some. */
  scopeIds?: string[];
  testId?: string;
}) {
  const { svgRef, width, height } = useSvgSize();
  const count = Math.max(2, headings.length);
  // The first and last names get only the margin they need (up to ~14 characters on a line; longer names wrap), so
  // the ribbons take the rest of the width.
  const need = (labels: string[], char: number) => Math.max(0, ...labels.map((text) => Math.min(text.length, 14))) * char + 8;
  const firstNames = [...new Set(items.map((item) => `${plain(item.steps[0]?.label ?? "")} 000`))];
  const lastNames = [...new Set(items.map((item) => `${plain(item.steps[count - 1]?.label ?? "")} 000`))];
  const leftLabel = clamp(need(firstNames, 5.4), 34, width * 0.2);
  const rightLabel = clamp(need(lastNames, 5.9), 40, width * 0.2);
  const xs = Array.from({ length: count }, (_, column) => leftLabel + (column * (width - leftLabel - rightLabel - BAR)) / (count - 1));
  const span = count > 1 ? xs[1] - xs[0] : width;
  const middleRoom = clamp(span * 0.7, 54, 150);
  // Headings wrap above their columns: the first from the left edge, the last to the right edge, the others from their bar.
  const headingRoom = (column: number) => (column === 0 || column === count - 1 ? Math.max(80, span * 0.85) : span - 12);
  const headingLines = headings.map((heading, column) => wrapWords(heading, headingRoom(column), 2));
  const headTop = Math.max(1, ...headingLines.map((lines) => lines.length)) * LINE + 5;
  const flow = useMemo(() => layoutFlow(items, { height, top: headTop + 2, bottom: 3, gap: 4, columns }), [items, height, headTop, columns]);
  const [hover, setHover] = useState<{ ribbon: FlowRibbon; x: number; y: number } | null>(null);
  const nodeOf = useMemo(() => new Map(flow.columns.flatMap((list) => list.map((node) => [`${node.column}:${node.key}`, node] as const))), [flow]);
  const ends = (ribbon: FlowRibbon) => [nodeOf.get(`${ribbon.column}:${ribbon.source}`)!, nodeOf.get(`${ribbon.column + 1}:${ribbon.target}`)!] as const;
  const label = (ribbon: FlowRibbon) => { const [a, b] = ends(ribbon); return `${plain(a.label)} → ${plain(b.label)}`; };
  const changed = items.filter((item) => item.change === "entity").length;
  const lastColumn = flow.columns.length - 1;

  // A/B (or a refinement) re-flows the same keyed ribbons and nodes: each element moves from where it was. Only a change
  // of the data animates (never a resize), and a running transition is only ever replaced by a new one, so no element
  // can stop between two layouts.
  const previous = useRef(new Map<string, string>());
  const shownData = useRef<string | null>(null);
  // The flow's content, not the array's identity (the caller rebuilds the array on every render).
  const signature = useMemo(() => items.map((item) => `${item.id}:${item.steps.map((step) => step.key).join(">")}:${item.change ?? ""}`).join("|"), [items]);
  const root = useRef<SVGGElement>(null);
  useLayoutEffect(() => {
    const node = root.current;
    if (!node) return;
    const animate = !reduced() && shownData.current !== null && shownData.current !== signature;
    shownData.current = signature;
    const next = new Map<string, string>();
    node.querySelectorAll<SVGPathElement>("[data-flow-key]").forEach((element) => {
      // The intended geometry comes from the data (data-d), never from the DOM: mid-transition the "d" attribute is an
      // intermediate shape, and React does not rewrite an attribute whose value did not change.
      const key = element.getAttribute("data-flow-key")!, d = element.getAttribute("data-d")!;
      next.set(key, d);
      const before = previous.current.get(key);
      const target = select(element);
      if (!animate) {
        if (before !== d || element.getAttribute("d") !== d) { target.interrupt(); target.attr("d", d).style("opacity", null); }
        return;
      }
      // Ends exactly on the intended string (d3's string interpolation reformats numbers).
      if (before && before !== d) { target.interrupt(); target.attr("d", before).transition().duration(DURATION).ease(easeCubicOut).attr("d", d).on("end", () => element.setAttribute("d", d)); }
      else if (!before) { target.interrupt(); target.style("opacity", 0).transition().duration(DURATION).ease(easeCubicOut).style("opacity", null); }
    });
    previous.current = next;
  }, [signature, flow, width]);

  const lit = (ids: string[]) => !highlighted || ids.some((id) => highlighted.has(id));
  const tracing = Boolean(highlighted && highlighted.size > 0);
  const nodeRect = (node: FlowNode) => `M${xs[node.column].toFixed(2)},${node.y0.toFixed(2)}h${BAR}v${Math.max(1, node.y1 - node.y0).toFixed(2)}h${-BAR}Z`;
  const isEntityColumn = (column: number) => column > 0;
  // Two different entities with one name (a taxon at two ranks) keep their identifiers, so they never read as one.
  const clashing = new Set(flow.columns.flatMap((list) => {
    const seen = new Map<string, Set<string>>();
    for (const node of list) if (node.key.startsWith("target:")) seen.set(plain(node.label), (seen.get(plain(node.label)) ?? new Set()).add(node.key));
    return [...seen.entries()].filter(([, keys]) => keys.size > 1).map(([name]) => name);
  }));
  const idOf = (node: FlowNode) => node.key.split(":").pop() ?? "";
  const nodeName = (node: FlowNode) => (isEntityColumn(node.column) && node.key.startsWith("target:") && clashing.has(plain(node.label)) ? `${plain(node.label)} (${idOf(node)})` : plain(node.label));
  /** Each node's label lines, shown only where they do not overlap the previous label (otherwise named on hover). */
  const labelsOf = (nodes: FlowNode[], room: number) => {
    let bottom = -Infinity;
    return nodes.map((node) => {
      const text = withCount(nodeName(node), node.ids.length, room);
      const rows = text.lines.length + (text.own ? 1 : 0);
      const mid = (node.y0 + node.y1) / 2;
      let top = Math.max(headTop, mid - (rows * LINE) / 2);
      // A crowded label moves down a little rather than vanish; if it would drift away from its bar, it is named on hover.
      if (top < bottom + 1) { top = bottom + 1; if (top + (rows * LINE) / 2 - node.y1 > LINE * 1.2 || top + rows * LINE > height + 2) return null; }
      bottom = top + rows * LINE;
      return { text, top };
    });
  };
  const hovered = hover ? ends(hover.ribbon) : null;
  const ribbonColor = (ribbon: FlowRibbon) => {
    // Into an entity, a ribbon takes that entity's colour; into an outcome, the colour of the entity it leaves.
    const [a, b] = ends(ribbon);
    const node = b.key.startsWith("outcome:") || b.column === 0 ? a : b;
    return node.hollow || node.column === 0 ? "#64748b" : node.color;
  };
  const labelText = (node: FlowNode, text: ReturnType<typeof withCount>, top: number, x: number, anchor: "start" | "end", halo: boolean) => {
    const other = node.key === OTHER_SOURCES || node.key === OTHER_TARGETS;
    const count = <tspan fill="#94a3b8" fontWeight={400}>{text.count}</tspan>;
    return <text key={`${node.column}:${node.key}`} data-testid={`flow-label-${node.column === 0 ? "source" : node.column === lastColumn ? "target" : "mid"}`} x={x} y={top + 8} textAnchor={anchor}
      fill={other || node.key.startsWith("status:") ? "#64748b" : node.column === 0 ? "#334155" : "#1e293b"} fontWeight={node.key.startsWith("target:") || node.key.startsWith("outcome:") ? 600 : 400}
      fontStyle={other ? "italic" : undefined} stroke={halo ? "#ffffff" : undefined} strokeWidth={halo ? 3 : undefined} strokeLinejoin="round" paintOrder="stroke">
      {text.lines.map((line, i) => <tspan key={i} x={x} dy={i ? LINE : 0}>{line}{i === text.lines.length - 1 && !text.own && <> {count}</>}</tspan>)}
      {text.own && <tspan x={x} dy={LINE}>{count}</tspan>}</text>;
  };

  return (
    <div data-testid={testId} data-total={flow.total} data-changed={changed} data-columns={flow.columns.length} className="relative grid h-full min-h-[118px] grid-rows-[minmax(0,1fr)_auto] gap-0.5">
      <svg ref={svgRef} role="img" aria-label={`${headings.join(" → ")}: ${flow.total} occurrences`} className="h-full w-full overflow-visible">
        <rect data-testid="flow-background" width={width} height={height} fill="transparent" onClick={() => { setHover(null); onClear(); }} />
        <g pointerEvents="none" fontSize="11" fill="#64748b">
          {headingLines.map((lines, column) => {
            const anchor = column === count - 1 ? "end" : "start";
            const x = column === 0 ? 0 : column === count - 1 ? width : xs[column];
            return <text key={column} data-testid="flow-heading" x={x} y={10} textAnchor={anchor}>{lines.map((line, i) => <tspan key={i} x={x} dy={i ? LINE : 0}>{line}</tspan>)}</text>;
          })}
        </g>
        <g ref={root}>
          {flow.ribbons.map((ribbon) => {
            const name = label(ribbon);
            const active = activeLabel === name;
            const color = ribbonColor(ribbon);
            const d = ribbonPath(ribbon, xs[ribbon.column] + BAR, xs[ribbon.column + 1]);
            return <path key={ribbon.key} data-flow-key={`ribbon:${ribbon.key}`} data-testid="flow-ribbon" data-column={ribbon.column} data-last={ribbon.column + 1 === lastColumn}
              data-source={ribbon.source} data-target={ribbon.target}
              data-changed={ribbon.changed} data-count={ribbon.ids.length} data-ids={ribbon.ids.join("|")} aria-pressed={active} role="button" tabIndex={0}
              aria-label={`${name}: ${ribbon.ids.length}${ribbon.changed ? ", entity changes" : ""}`}
              d={d} data-d={d} fill={color} fillOpacity={(ribbon.changed ? 0.55 : 0.16) * (lit(ribbon.ids) ? (tracing ? 0.5 : 1) : 0.25)}
              stroke={active ? "#0f172a" : ribbon.changed ? color : "none"} strokeOpacity={active ? 0.9 : 0.4} strokeWidth={active ? 1.4 : 0.6}
              className="cursor-pointer outline-none transition-[fill-opacity] duration-200 hover:fill-opacity-80 focus-visible:stroke-slate-900"
              onMouseMove={(event) => { const box = svgRef.current!.getBoundingClientRect(); setHover({ ribbon, x: event.clientX - box.left, y: event.clientY - box.top }); }}
              onMouseLeave={() => setHover(null)}
              onClick={() => onHighlight(name, ribbon.ids)}
              onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); onHighlight(name, ribbon.ids); } }} />;
          })}
          {/* The highlighted occurrences, traced through every column: an exact band of their count inside each ribbon. */}
          {tracing && flow.ribbons.map((ribbon) => {
            const n = ribbon.ids.filter((id) => highlighted!.has(id)).length;
            if (!n) return null;
            const band = { sy0: ribbon.sy0, sy1: ribbon.sy0 + n * flow.unit, ty0: ribbon.ty0, ty1: ribbon.ty0 + n * flow.unit };
            const d = ribbonPath(band, xs[ribbon.column] + BAR, xs[ribbon.column + 1]);
            return <path key={`trace:${ribbon.key}`} data-flow-key={`trace:${ribbon.key}`} data-testid="flow-trace" data-column={ribbon.column} data-count={n} d={d} data-d={d}
              fill={ribbonColor(ribbon)} fillOpacity={0.85} stroke="#0f172a" strokeOpacity={0.55} strokeWidth={0.7} pointerEvents="none" />;
          })}
          {flow.columns.flat().map((node) => {
            const name = `${headings[node.column] ?? ""}: ${plain(node.label)}`;
            const side = node.column === 0 ? "source" : node.column === lastColumn ? "target" : "mid";
            const filled = node.column === 0 ? "#94a3b8" : node.hollow ? "#ffffff" : node.color;
            return <path key={`${node.column}:${node.key}`} data-flow-key={`node:${node.column}:${node.key}`} data-testid={`flow-node-${side}`} data-column={node.column} data-key={node.key} data-count={node.ids.length}
              data-folds={node.folds > 1 ? node.folds : undefined} d={nodeRect(node)} data-d={nodeRect(node)} role="button" tabIndex={0} aria-label={`${name}: ${node.ids.length}`} aria-pressed={activeLabel === name}
              fill={filled} stroke={node.column > 0 && node.hollow ? "#898781" : "none"} strokeWidth=".8"
              opacity={lit(node.ids) ? 1 : 0.35} className="cursor-pointer outline-none" onClick={() => onHighlight(name, node.ids)}
              onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); onHighlight(name, node.ids); } }}>
              <title>{nodeName(node)} · {node.ids.length}{node.help ? `: ${node.help}` : ""}</title></path>;
          })}
        </g>
        <g pointerEvents="none" fontSize="10.5">
          {/* Names wrap beside their bar; the count closes the last line. Names inside the flow sit on a white halo. */}
          {flow.columns.map((nodes, column) => {
            const room = column === 0 ? leftLabel - 6 : column === lastColumn ? rightLabel - 6 : middleRoom;
            const labels = labelsOf(nodes, room);
            return nodes.map((node, index) => {
              const label = labels[index];
              if (!label) return null;
              return column === 0 ? labelText(node, label.text, label.top, xs[0] - 3, "end", false)
                : labelText(node, label.text, label.top, xs[column] + BAR + 3, "start", column !== lastColumn);
            });
          })}
        </g>
      </svg>
      <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-0.5 text-[11px] text-slate-500">
        {changed > 0 && <span data-testid="flow-key" className="flex items-center gap-1" title="A saturated ribbon carries occurrences whose entity differs between A and B">
          <span aria-hidden="true" className="inline-block h-2 w-3.5 rounded-[2px] bg-slate-500/60" />entity changes <b className="tabular-nums text-slate-700">{changed}</b>
          <span aria-hidden="true" className="ml-1.5 inline-block h-2 w-3.5 rounded-[2px] bg-slate-400/20" />unchanged</span>}
        {scopeIds.length > 0 && <button type="button" data-testid="flow-scope-note" data-count={scopeIds.length} aria-pressed={activeLabel === "scope only (View 4)"}
          className="inline-flex items-center gap-1 rounded px-1 text-[11px] text-slate-500 hover:text-slate-800"
          title="Their outcome changes (held back, conflict, unresolved or out of scope) but their entity does not; these are inside the faint ribbons"
          onClick={() => onHighlight("scope only (View 4)", scopeIds)}>
          <svg width="10" height="10" aria-hidden="true"><circle cx="5" cy="5" r="3.8" fill="none" stroke="#7c3aed" strokeWidth="1.1" strokeDasharray="1.6 1.2" /></svg>
          <b className="tabular-nums text-slate-700">{scopeIds.length}</b> scope only</button>}
        {tracing && <span data-testid="flow-trace-key" className="flex items-center gap-1">
          <span aria-hidden="true" className="inline-block h-2 w-3.5 rounded-[2px] border border-slate-800/60 bg-slate-500/80" />highlighted <b className="tabular-nums text-slate-700">{items.filter((item) => highlighted!.has(item.id)).length}</b></span>}
      </div>
      {hover && hovered && <div data-testid="flow-tooltip" role="status" className="pointer-events-none absolute z-20 rounded-md border border-slate-200 bg-white/95 px-2 py-1 text-[11.5px] shadow-md"
        style={{ left: Math.min(Math.max(4, hover.x + 12), width - 250), top: Math.max(14, hover.y - 8) }}>
        <div className="flex max-w-[240px] items-center gap-1.5">
          {hovered[0].column > 0 && <Dot color={hovered[0].color} hollow={hovered[0].hollow} />}
          <span className="min-w-0 break-words text-slate-600">{nodeName(hovered[0])}</span>
          <span aria-hidden="true" className="text-slate-400">→</span>
          <Dot color={hovered[1].color} hollow={hovered[1].hollow} />
          <span className="min-w-0 break-words font-semibold text-slate-900">{nodeName(hovered[1])}</span>
        </div>
        <div className="flex items-baseline gap-1.5"><b className="text-[15px] tabular-nums text-slate-900">{hover.ribbon.ids.length}</b>
          {hover.ribbon.changed && <span className="rounded bg-slate-100 px-1 text-[10.5px] font-semibold text-slate-600">A ≠ B</span>}</div>
      </div>}
    </div>
  );
}
