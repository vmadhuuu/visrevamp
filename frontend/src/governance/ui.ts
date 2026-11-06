/**
 * One visual language for Views 1-3 (review queue, source context, decision): a strong type
 * hierarchy with readable sizes (source text 15.5px, body 14px, secondary 12.5px), neutral surfaces,
 * few borders, one accent for selection and interaction, and semantic colour only where it means
 * something (amber = sources disagree; target hues shared with View 4).
 */
export const ui = {
  /** Each view's title strip: a neutral cool grey band. Deliberately not blue: every selection and
   *  highlight inside the views is a blue tint, and a title strip must never read as one. */
  viewStrip: "border-b border-[#cdd3dc] bg-[#e8ebf0]",
  /** The VisRevamp wordmark's face (AppBar), for view titles. */
  viewFont: "font-['Space_Grotesk','Avenir_Next',system-ui,sans-serif] tracking-[-0.01em]",
  viewHeader: "flex items-center justify-between gap-2 border-b border-[#cdd3dc] bg-[#e8ebf0] px-4 py-2",
  viewTitle: "m-0 flex items-center font-['Space_Grotesk','Avenir_Next',system-ui,sans-serif] text-[14.5px] font-semibold tracking-[-0.01em] text-slate-900",
  viewNumber: "mr-2 inline-grid h-5 w-5 place-items-center rounded-full bg-[#1f5fb0] text-[11px] font-semibold text-white",
  /** Source text for close reading. */
  reading: "text-[15.5px] leading-[1.75] text-slate-800",
  /** Body and controls. */
  body: "text-[14px] leading-relaxed text-slate-700",
  /** Secondary facts: counts, ids, provenance. */
  meta: "text-[12.5px] leading-snug text-slate-500",
  /** A field or row label. */
  label: "text-[13px] font-semibold text-slate-700",
  link: "font-semibold text-[#155d8d] underline-offset-2 hover:underline",
  /** The summary row of a <details> (progressive disclosure). */
  disclosure: "flex cursor-pointer select-none list-none items-center gap-1.5 py-2 text-[13px] font-semibold text-slate-700 hover:text-[#155d8d] [&::-webkit-details-marker]:hidden",
  /** A soft surface for a grouped block. */
  soft: "rounded-lg bg-slate-50 px-3 py-2.5",
  /** A value that differs from the label under review. */
  differs: "font-semibold text-[#7a4a00]",
  /** Keyboard focus ring for custom interactive elements. */
  focus: "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-[#176ca6]",
  /** Amber: some source disagrees with the annotation under review. */
  disagree: "#c27803",
  /** The selection accent. */
  accent: "#1f5fb0",
} as const;
