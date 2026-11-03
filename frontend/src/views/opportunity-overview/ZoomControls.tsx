import type { ReactNode } from "react";
import { Maximize2, Minus, Plus } from "lucide-react";

const control = "grid h-5 w-5 place-items-center text-slate-600 hover:bg-slate-100";

/** Zoom in / out / reset, the same as pinching; extra controls (e.g. a brush toggle) go first. */
export function ZoomControls({ zoomBy, resetZoom, zoomed, children }: { zoomBy: (factor: number) => void; resetZoom: () => void; zoomed: boolean; children?: ReactNode }) {
  return <div className="absolute right-3 top-2 flex flex-col overflow-hidden rounded border border-slate-200 bg-white/90 shadow-sm">
    {children}
    <button type="button" aria-label="Zoom in" onClick={() => zoomBy(1.6)} className={control}><Plus size={12} /></button>
    <button type="button" aria-label="Zoom out" onClick={() => zoomBy(1 / 1.6)} className={`${control} border-t border-slate-200`}><Minus size={12} /></button>
    {zoomed && <button type="button" aria-label="Reset zoom" onClick={resetZoom} className={`${control} border-t border-slate-200`}><Maximize2 size={11} /></button>}
  </div>;
}
