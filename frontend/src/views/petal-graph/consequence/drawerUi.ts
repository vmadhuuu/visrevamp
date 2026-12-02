import { Ban, CircleHelp, Crosshair, MessageSquareWarning } from "lucide-react";
import type { ChallengeKind } from "../../../types";

// ── drawerUi.ts ───────────────────────────────────────────────────────────────────────────────
/** View 4 drawer's visual tokens and the three concerns a challenge can raise. */

/** The drawer's visual tokens (a system sidebar: hairlines, inset groups, one accent). */
export const mac = {
  group: "overflow-hidden rounded-[10px] bg-white shadow-[0_0_0_0.5px_rgba(15,23,42,0.12),0_1px_2px_rgba(15,23,42,0.05)]",
  rows: "divide-y divide-[rgba(15,23,42,0.07)]",
  label: "px-1 text-[10.5px] font-semibold uppercase tracking-[0.07em] text-slate-400",
  primary: "inline-flex h-7 items-center justify-center gap-1.5 rounded-[7px] bg-[#0a64d6] px-3 text-[12.5px] font-medium text-white shadow-[inset_0_0.5px_0_rgba(255,255,255,0.3),0_0.5px_1.5px_rgba(15,23,42,0.25)] transition-colors hover:bg-[#0857bb] disabled:cursor-not-allowed disabled:bg-[#e4e6ea] disabled:text-slate-400 disabled:shadow-none",
  secondary: "inline-flex h-6 items-center justify-center gap-1 rounded-[6px] bg-white px-2 text-[12px] font-medium text-slate-700 shadow-[0_0_0_0.5px_rgba(15,23,42,0.18),0_0.5px_1px_rgba(15,23,42,0.08)] transition-colors hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40",
  quiet: "inline-flex items-center gap-1 rounded-[5px] px-1 text-[12px] font-medium text-[#0a64d6] hover:bg-[#0a64d6]/[0.07] disabled:text-slate-300 disabled:hover:bg-transparent",
  field: "w-full rounded-[7px] bg-white px-2 py-1 text-[12.5px] text-slate-900 shadow-[inset_0_0_0_0.5px_rgba(15,23,42,0.22)] placeholder:text-slate-400 focus:shadow-[inset_0_0_0_1px_#0a64d6,0_0_0_3px_rgba(10,100,214,0.16)] focus:outline-none disabled:opacity-60",
  meta: "text-[11.5px] text-slate-500",
};

export const CONCERNS: Array<{ kind: ChallengeKind; label: string; help: string; Icon: typeof Ban }> = [
  { kind: "outside_scope", label: "Out of scope", help: "Shouldn't be repaired: the convention should not govern this occurrence", Icon: Ban },
  { kind: "wrong_target", label: "Wrong entity", help: "The convention applies, but the proposed entity is wrong", Icon: Crosshair },
  { kind: "insufficient_evidence", label: "Weak evidence", help: "Plausible, but its support is inadequate: withhold it", Icon: CircleHelp },
  { kind: "misread_intent", label: "Misreads my convention", help: "The reading of your words is wrong, not just this outcome: revise it in View 3", Icon: MessageSquareWarning },
];

/** Where the system locates a challenged outcome's failure (backend refinement.diagnose, decision 308), in words. */
export const SOURCES: Record<string, { label: string; route: string }> = {
  semantic_applicability: { label: "a boundary of the convention's meaning", route: "Refine the convention" },
  incorrect_target: { label: "the wrong candidate was chosen", route: "Set the right entity" },
  retrieval: { label: "the right entity was never retrieved", route: "Search again in context" },
  insufficient_evidence: { label: "the evidence does not settle it", route: "Withhold the proposal" },
  intent_misinterpretation: { label: "the reading misrepresents your words", route: "Revise the reading in View 3" },
  execution: { label: "the convention already covers it; applying it failed here", route: "Correct this occurrence" },
  no_discrepancy: { label: "the plan already does what you expect", route: "Nothing to repair" },
  mixed: { label: "different for each occurrence", route: "Fix each occurrence" },
};
export const concernLabel = (kind: ChallengeKind) => CONCERNS.find((item) => item.kind === kind)!.label;

