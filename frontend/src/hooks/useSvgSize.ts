import { useEffect, useRef, useState } from "react";

export function useSvgSize() {
  const svgRef = useRef<SVGSVGElement>(null);
  const [size, setSize] = useState({ width: 420, height: 250, measured: false });
  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    const update = () => {
      const bounds = svg.getBoundingClientRect();
      if (bounds.width < 1 || bounds.height < 1) return;
      setSize((current) =>
        Math.abs(current.width - bounds.width) < 1 &&
        Math.abs(current.height - bounds.height) < 1
          ? current.measured ? current : { ...current, measured: true }
          : { width: bounds.width, height: bounds.height, measured: true },
      );
    };
    update();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(update);
    observer.observe(svg);
    return () => observer.disconnect();
  }, []);
  return { svgRef, ...size };
}

/**
 * The size a layout is computed at, held stable while panels open and close (decision 309). It follows the measured
 * frame until the first real measurement, then changes only when the browser window itself changes size; any other
 * change of the frame (an inspector opening beside it) is absorbed by a viewport transform (fitTransform), so the
 * semantic layout, its groups and its relative positions stay exactly as they were.
 */
export function useStableLayoutSize(frame: { width: number; height: number }, measured: boolean) {
  const held = useRef<{ width: number; height: number; window: string } | null>(null);
  const windowKey = typeof window === "undefined" ? "" : `${window.innerWidth}x${window.innerHeight}`;
  if (!measured) return frame;
  if (!held.current || held.current.window !== windowKey) held.current = { ...frame, window: windowKey };
  return { width: held.current.width, height: held.current.height };
}
