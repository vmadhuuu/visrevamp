import { interpolateLab } from "d3";

/**
 * One colour grammar for the repair views (decision 152). Hue carries only the repair direction,
 * on one diverging pair: blue = apply the correction (machine Change, human Include, consequence
 * Repair), green = keep the current link (machine Keep, human Exclude, consequence Preserve), warm
 * neutral = no direction. Three clearly separate hues carry the three directions everywhere, so a
 * group and its threads always match: blue = Change, gold = no lean / Review, green = Keep. Keep is
 * green, not red, because keeping a correct link is a good outcome, not an error. The deep green
 * was checked against blue and gold for protan, deutan and tritan vision (OKLab ΔE×100 ≥ 12 for the
 * machine step, ≥ 6 for the pale step, which petals pair with letter badges). Defer stays grey.
 * Evidence paths are a deep navy from the interface's blue family. The channel, not the hue, says who is speaking:
 *  · machine proposal → an outline ring in the mid step;
 *  · human decision   → a solid fill in the dark step;
 *  · areas (layout lean, consequence ribbons) → the pale steps of the same diverging scale.
 * Teaching roles are shape only (square = supporting example, diamond = counterexample) in ink,
 * selection is ink, the occurrence hovered in another view is outlined in ink, evidence
 * paths are navy, previewed changes are amber and
 * neighbourhood agreement is violet, so none of them borrows a direction hue.
 */
export const direction = {
  change: { pale: "#cbdef7", line: "#97bbea", machine: "#2a78d6", human: "#1c5cab", text: "#1c5cab" },
  keep: { pale: "#a9d6b4", line: "#5fa676", machine: "#1f6f3a", human: "#14532d", text: "#14532d" },
  // No-lean areas are a tint of the very gold the Review threads use, outlined in that gold.
  neutral: { pale: "#e9d48c", line: "#cca21e", machine: "#cca21e", human: "#7d7c76", text: "#6b5004" },
} as const;

export const ink = { primary: "#0b0b0b", secondary: "#52514e", muted: "#898781", grid: "#e4e3ee", surface: "#ffffff" } as const;

/** Selection and focus: ink, so a selected occurrence never reads as a direction. */
export const selection = "#1d1d1f";
/** Linked hover: the occurrence a decision thread (or another view) is pointing at. */
export const hoverFocus = "#1f2937";
/** Evidence paths (witness edges) in the field. */
export const evidencePath = "#1e3a8a";
/** Attention: an occurrence whose state the pending preview would change. */
export const attention = "#b45309";
/** Neighbourhood agreement (an evidence-quality gate, not a direction). */
export const agreement = { mark: "#a15ad8", track: "#efebf5" } as const;

/** Machine proposal colours (outline rings, thread lines). */
export const machineColor = { likely_include: direction.change.machine, unresolved: direction.neutral.machine, likely_exclude: direction.keep.machine } as const;

/** Human decision colours (solid cores, hexes, blocks). Undecided is hollow. */
export const humanColor = { included: direction.change.human, excluded: direction.keep.human, deferred: direction.neutral.human, undecided: "#ffffff" } as const;
export const undecidedStroke = "#a9a8a1";

/** Consequence colours for View 6: authorized repair, preserved link, deferred, not authorized. */
export const consequenceColor = { repair: direction.change.human, preserve: direction.keep.human, defer: direction.neutral.human, unauthorized: "#e7e6e1" } as const;

/**
 * The diverging scale for a context's lean, from −1 (all Keep) through 0 (no lean) to +1 (all
 * Change), interpolated in Lab so both arms change lightness evenly. `step` picks the pale fill,
 * the outline or the label ink.
 */
export function divergingLean(lean: number, step: "pale" | "line" | "text" = "pale") {
  const t = Math.max(-1, Math.min(1, lean));
  const arm = t < 0 ? direction.keep : direction.change;
  return interpolateLab(direction.neutral[step], arm[step])(Math.abs(t));
}
