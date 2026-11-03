/**
 * One visual language for Views 1-3 of a text dataset (the review queue, the document reader and
 * the decision workbench), built on the type scale in styles/boundaryUi.ts: three text sizes, one
 * accent, one soft surface, disclosure rows that look the same everywhere.
 */
export const ui = {
  viewHeader: "flex items-center justify-between gap-2 border-b border-slate-200 px-3 py-2",
  viewTitle: "m-0 text-[13px] font-semibold text-slate-900",
  viewNumber: "mr-1.5 inline-grid h-5 w-5 place-items-center rounded-full bg-[#1f5fb0] text-[10px] text-white",
  /** Reading text: documents, values. */
  body: "text-[12.5px] leading-relaxed text-slate-700",
  /** Secondary facts: counts, ids, provenance. */
  meta: "text-[11.5px] leading-snug text-slate-500",
  /** A field or row label. */
  label: "text-[11.5px] font-semibold text-slate-700",
  link: "font-semibold text-[#155d8d] underline underline-offset-2",
  /** The summary row of a <details> (progressive disclosure). */
  disclosure: "cursor-pointer select-none py-1.5 text-[12px] font-semibold text-[#155d8d]",
  /** A soft box for a compact comparison or note. */
  soft: "rounded-md bg-slate-50 px-3 py-2",
  /** A value that differs from the label under review. */
  differs: "font-semibold text-[#6b5004]",
} as const;
