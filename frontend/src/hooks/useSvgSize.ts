import { useEffect, useRef, useState } from "react";

export function useSvgSize() {
  const svgRef = useRef<SVGSVGElement>(null);
  const [size, setSize] = useState({ width: 420, height: 250 });
  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    const update = () => {
      const bounds = svg.getBoundingClientRect();
      if (bounds.width < 1 || bounds.height < 1) return;
      setSize((current) =>
        Math.abs(current.width - bounds.width) < 1 &&
        Math.abs(current.height - bounds.height) < 1
          ? current
          : { width: bounds.width, height: bounds.height },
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
