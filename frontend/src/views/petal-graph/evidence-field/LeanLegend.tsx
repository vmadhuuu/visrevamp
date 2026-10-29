import { leanFill, leanInk, leanText, type ContextRow } from "../layout/evidenceField";
import { GATE_RING, INK, INK_2 } from "./fieldConstants";

/**
 * Petal-colour legend: the lean colour bar between its two end words, with each layout's letter
 * badge placed at its own value (badges that would overlap are stacked side by side).
 */
export function LeanLegend({
  x0,
  y0,
  rows,
  leans,
  leanSpan,
  leanEnds,
  leanExplain,
  gradientId,
}: {
  x0: number;
  y0: number;
  rows: ContextRow[];
  leans: number[];
  leanSpan: number[];
  leanEnds: string[];
  leanExplain: string;
  /** Id of the lean gradient defined in the field's <defs>. */
  gradientId: string;
}) {
  // "Petals", then the low-end word ("Review" is the longest), then the bar.
  const barX = x0 + 72,
    barW = 92,
    badge = 11;
  const at = (lean: number) =>
    barX +
    Math.max(
      0,
      Math.min(1, (lean - leanSpan[0]) / (leanSpan[1] - leanSpan[0])),
    ) *
      barW;
  const marks: Array<{ x: number; rows: number[] }> = [];
  for (const index of rows
    .map((_, i) => i)
    .sort((a, b) => at(leans[a]) - at(leans[b]) || a - b)) {
    const x = at(leans[index]),
      last = marks[marks.length - 1];
    if (last && x - last.x < badge * (last.rows.length + 1) * 0.6)
      last.rows.push(index);
    else marks.push({ x, rows: [index] });
  }
  return (
    <g
      data-testid="field-lean-legend"
      fontSize="10"
      fill={INK_2}
      pointerEvents="none"
    >
      <title>{leanExplain}</title>
      <text x={x0} y={y0 + 9} fontWeight="700" fill={INK}>
        Petals
      </text>
      <text x={barX - 4} y={y0 + 9} textAnchor="end">
        {leanEnds[0]}
      </text>
      <rect
        x={barX}
        y={y0}
        width={barW}
        height="10"
        rx="2.5"
        fill={`url(#${gradientId})`}
        stroke={GATE_RING}
        strokeWidth=".6"
      />
      <text x={barX + barW + 4} y={y0 + 9}>
        {leanEnds[1]}
      </text>
      {marks.map((mark) => {
        const w = mark.rows.length * (badge + 1) - 1;
        const left = Math.max(
          barX - 4,
          Math.min(barX + barW + 4 - w, mark.x - w / 2),
        );
        return (
          <g key={mark.rows.join("-")} data-testid="field-lean-mark">
            <path d={`M${mark.x},${y0 + 10.5}l-2,2.5h4z`} fill={INK_2} />
            {mark.rows.map((index, k) => (
              <g
                key={index}
                transform={`translate(${left + k * (badge + 1)} ${y0 + 14})`}
              >
                <rect
                  width={badge}
                  height={badge}
                  rx="2"
                  fill={leanFill(leans[index])}
                  stroke={leanInk(leans[index])}
                  strokeWidth=".8"
                />
                <text
                  x={badge / 2}
                  y="8.5"
                  textAnchor="middle"
                  fontSize="8"
                  fontWeight="800"
                  fill={leanText(leans[index])}
                >
                  {rows[index].letter}
                </text>
              </g>
            ))}
          </g>
        );
      })}
    </g>
  );
}
