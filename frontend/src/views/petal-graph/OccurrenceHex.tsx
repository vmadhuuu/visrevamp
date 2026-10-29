import { occurrenceHexPolygon } from "./layout/boundaryFlowGeometry";
import type { CaseBoundaryState } from "../../state/boundaryState";
import { humanColor, ink, selection, undecidedStroke } from "../../styles/semanticColors";

// Human decision = solid fill in the dark step of its direction; teaching = shape outline in ink.
const humanEncoding = {
  included: { glyph: "✓", label: "Include", fill: humanColor.included, stroke: "#134682", ink: "white" },
  excluded: { glyph: "×", label: "Exclude", fill: humanColor.excluded, stroke: "#7f2725", ink: "white" },
  deferred: { glyph: "Ⅱ", label: "Defer", fill: humanColor.deferred, stroke: "#5f5e59", ink: "white" },
  undecided: { glyph: "·", label: "Undecided", fill: "white", stroke: undecidedStroke, ink: ink.secondary },
};

/** Shared occurrence grammar. Proposal background belongs to the caller, human/teaching stay independent. */
export function OccurrenceHex({ x = 0, y = 0, radius, state, selected, fill }: {
  x?: number; y?: number; radius: number; state: CaseBoundaryState; selected?: boolean; fill?: string;
}) {
  const human = humanEncoding[state.membership];
  return <>
    <polygon className="transition-[fill,stroke] duration-200" points={occurrenceHexPolygon(x, y, radius)} fill={fill ?? human.fill} stroke={selected ? selection : human.stroke} strokeWidth={selected ? 2 : 0.8} vectorEffect="non-scaling-stroke" />
    {radius >= 4 && <text x={x} y={y + radius * .38} textAnchor="middle" fontSize={radius * 1.15} fontWeight="800" fill={fill ? ink.secondary : human.ink} pointerEvents="none">{human.glyph}</text>}
    {state.teachingLabel && <polygon points={state.teachingLabel === "positive_example"
      ? `${x-radius*.8},${y-radius*.8} ${x+radius*.8},${y-radius*.8} ${x+radius*.8},${y+radius*.8} ${x-radius*.8},${y+radius*.8}`
      : `${x},${y-radius*.95} ${x+radius*.95},${y} ${x},${y+radius*.95} ${x-radius*.95},${y}`} fill="none" stroke={ink.secondary} strokeWidth="1" vectorEffect="non-scaling-stroke" pointerEvents="none" />}
  </>;
}
