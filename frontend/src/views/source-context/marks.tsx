import type { OverlayTarget } from "../petal-graph/consequence/consequenceModel";
import { cx } from "../../styles/boundaryUi";

/**
 * Small marks shared by Views 2 and 3. Source kind is encoded by shape, never by colour alone:
 * a filled circle for a human source (reference or the human annotation under review), a diamond
 * for an AI source. Target identity reuses View 4's legend (colour + letter), so the same entity
 * looks the same in the text views and in the petal field.
 */
export function SourceMark({ ai, muted = false, size = 10, title }: { ai: boolean; muted?: boolean; size?: number; title?: string }) {
  const fill = muted ? "#cbd5e1" : "#334155";
  return (
    <svg width={size} height={size} viewBox="0 0 10 10" role={title ? "img" : undefined} aria-label={title} aria-hidden={title ? undefined : true} className="inline-block shrink-0">
      {title && <title>{title}</title>}
      {ai ? <rect x="1.8" y="1.8" width="6.4" height="6.4" transform="rotate(45 5 5)" fill={fill} /> : <circle cx="5" cy="5" r="4" fill={fill} />}
    </svg>
  );
}

/** A target's identity: View 4's colour and letter (∅ for NIL). Text never takes the hue. */
export function TargetSwatch({ target, size = 18 }: { target?: OverlayTarget; size?: number }) {
  if (!target) return <span style={{ width: size, height: size }} className="inline-block shrink-0 rounded border border-dashed border-slate-300" aria-hidden="true" />;
  const light = target.kind !== "entity";
  return (
    <span aria-hidden="true" style={{ width: size, height: size, background: target.color, fontSize: size * 0.6 }}
      className={cx("inline-grid shrink-0 place-items-center rounded font-bold leading-none", light ? "border border-slate-400 text-slate-600" : "text-white")}>
      {target.letter}
    </span>
  );
}

/** n of `size` anonymous annotators, as filled pips. */
export function Pips({ n, size, label }: { n: number; size: number; label: string }) {
  return (
    <span role="img" aria-label={label} title={label} className="inline-flex items-center gap-[3px]">
      {Array.from({ length: size }, (_, index) => (
        <span key={index} className={cx("h-2.5 w-1.5 rounded-[1px]", index < n ? "bg-slate-600" : "border border-slate-300 bg-white")} />
      ))}
    </span>
  );
}
