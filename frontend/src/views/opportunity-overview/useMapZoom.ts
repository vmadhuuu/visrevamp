import { useEffect, useRef, useState } from "react";
import { select, zoom, zoomIdentity, type ZoomBehavior } from "d3";

/**
 * The hexmaps' shared pan and zoom (from the table map, MentionHexMap): drag to pan, pinch (or
 * ctrl/⌘ + scroll) to zoom; plain scrolling still scrolls View 1. `panning` lets a map hand drags
 * to another gesture (an area brush) without losing its zoom.
 */
export function useMapZoom(width: number, height: number, panning: () => boolean = () => true) {
  const svgRef = useRef<SVGSVGElement>(null);
  const zoomRef = useRef<ZoomBehavior<SVGSVGElement, unknown> | null>(null);
  const panningRef = useRef(panning);
  panningRef.current = panning;
  const [view, setView] = useState({ x: 0, y: 0, k: 1 });
  useEffect(() => {
    if (!svgRef.current) return;
    const behaviour = zoom<SVGSVGElement, unknown>().scaleExtent([1, 8])
      // A gentle pinch: d3's default multiplies ctrl-wheel (pinch) deltas by ten.
      .wheelDelta((event: WheelEvent) => -event.deltaY * (event.deltaMode === 1 ? 0.05 : 0.004)).extent([[0, 0], [width, height]]).translateExtent([[0, 0], [width, height]])
      .filter((event: Event) => (event.type === "wheel" ? (event as WheelEvent).ctrlKey || (event as WheelEvent).metaKey : !(event as MouseEvent).button && panningRef.current()))
      .on("zoom", (event) => setView({ x: event.transform.x, y: event.transform.y, k: event.transform.k }));
    zoomRef.current = behaviour;
    const svg = select(svgRef.current).call(behaviour);
    return () => { svg.on(".zoom", null); };
  }, [width, height]);
  const zoomBy = (factor: number) => { if (svgRef.current && zoomRef.current) select(svgRef.current).transition().duration(200).call(zoomRef.current.scaleBy, factor); };
  const resetZoom = () => { if (svgRef.current && zoomRef.current) select(svgRef.current).transition().duration(200).call(zoomRef.current.transform, zoomIdentity); };
  return { svgRef, view, zoomBy, resetZoom };
}

