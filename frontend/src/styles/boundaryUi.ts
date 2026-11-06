
/** Shared chrome and independent authorization/teaching visual tokens. */

import { attention, humanColor } from "./semanticColors";

export function cx(...classes: Array<string | false | null | undefined>) {
  return classes.filter(Boolean).join(" ");
}

// Attention accent for observable conflicts and counterexample evidence.
export const AMBER = attention;

// Authorization colors are consistent across coordinated views (see semanticColors).
export const INCLUDED_COLOR = humanColor.included;
export const EXCLUDED_COLOR = humanColor.excluded;
export const DEFERRED_COLOR = humanColor.deferred;

export const canvasBackground = "bg-[#f4f5f7]";

// Chrome only — deliberately no display/layout opinion here, since panels need different internal
// layouts (a header + minmax(0,1fr) content grid, a single full-height child, an absolute-positioned
// overlay). Each usage site adds its own layout classes alongside this.
export const panelSurface =
  "min-h-0 min-w-0 overflow-hidden rounded-2xl border border-slate-200/70 bg-white shadow-[0_1px_2px_rgba(15,23,42,.04),0_8px_24px_-12px_rgba(15,23,42,.10)]";

/** A view card in the workspace (Views 1-4 and the plan panel): a firmer border and a soft shadow
 *  so each view reads as its own card against the page and its neighbours. Applied after panelSurface. */
export const viewCard =
  "!rounded-md !border-slate-300 !shadow-[0_1px_2px_rgba(15,23,42,.08),0_3px_10px_-4px_rgba(15,23,42,.16)]";

// Type scale — five disciplined steps replacing the arbitrary text-[Npx] values that were
// scattered through every file.
export const microLabel = "text-[10px] font-semibold uppercase tracking-[.09em] text-slate-500";
export const labelText = "text-[11px] font-medium text-slate-500";
export const bodyText = "text-[12.5px] text-slate-700";
export const emphasisText = "text-[13px] font-semibold text-slate-900";
export const metricValue = "text-[21px] font-semibold tabular-nums text-slate-900";

export const badgeCircle =
  "grid h-5 w-5 shrink-0 place-items-center rounded-full bg-slate-900 text-[10px] font-bold text-white";

// A separate shape/type language from `badgeCircle` on purpose: `badgeCircle` marks *view identity*
// (the same "① Repair boundary" badge everywhere in `BoundaryViewHeader`) while `rankBadge` marks a
// *data-derived ordering* (this task is #3 by priority right now, and would renumber if the queue
// changed). A filled circle for one and a rounded square with tabular digits for the other means the
// two numbering systems are never visually confusable, even at a glance.
export const rankBadge =
  "grid h-5 w-5 shrink-0 place-items-center rounded-md text-[10px] font-bold tabular-nums";

export const scrollThin = "[scrollbar-color:#cbd5e1_transparent] [scrollbar-width:thin]";

