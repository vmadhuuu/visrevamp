import { forceCollide, forceSimulation, forceX, forceY, scaleLinear, type SimulationNodeDatum } from "d3";
import { useMemo } from "react";
import type { CandidateEvidenceRow } from "../logic/candidateEvidence";
import { useSvgSize } from "../../../hooks/useSvgSize";
import { channelColors, entityId, entityLabel } from "./atlasShared";

export function CandidateEvidenceField({
  rows,
  focusedId,
  storedLabel,
  onFocus,
}: {
  rows: CandidateEvidenceRow[];
  focusedId: string;
  storedLabel: string;
  onFocus: (id: string) => void;
}) {
  const { svgRef, width, height } = useSvgSize();
  const plotLeft = 54;
  const plotRight = Math.max(plotLeft + 150, width - 18);
  const plotTop = 16;
  const plotBottom = Math.max(plotTop + 92, height - 49);
  const unavailableY = height - 24;
  const xMid = (plotLeft + plotRight) / 2;
  const yMid = (plotTop + plotBottom) / 2;
  // Every candidate gets a point — no top-N cutoff — so a case with a large candidate list never
  // silently hides evidence past some arbitrary rank. Marker size backs off as the field gets
  // crowded so dozens of points stay legible instead of piling into an overlapping blob.
  const markerRadius = rows.length > 24 ? 7 : rows.length > 14 ? 9 : 12.5;
  const scale = markerRadius / 12.5;
  const scoreRingRadius = 9 * scale;
  const nodes = useMemo(() => {
    type LayoutNode = SimulationNodeDatum & {
      row: CandidateEvidenceRow;
      anchorX: number;
      anchorY: number;
      x: number;
      y: number;
    };
    const xScale = scaleLinear()
      .domain([0, 1])
      .range([plotLeft, plotRight])
      .clamp(true);
    const yScale = scaleLinear()
      .domain([0, 1])
      .range([plotBottom, plotTop])
      .clamp(true);
    const placed: LayoutNode[] = rows.map((row) => {
      const anchorX = xScale(row.nameOverlap);
      const anchorY =
        row.contextOverlap === null ? unavailableY : yScale(row.contextOverlap);
      return { row, anchorX, anchorY, x: anchorX, y: anchorY };
    });
    const simulation = forceSimulation<LayoutNode>(placed)
      .force("x", forceX<LayoutNode>((node) => node.anchorX).strength(0.2))
      .force("y", forceY<LayoutNode>((node) => node.anchorY).strength(0.92))
      .force(
        "collision",
        forceCollide<LayoutNode>(markerRadius + 2).iterations(3),
      )
      .stop();
    for (let index = 0; index < 120; index += 1) simulation.tick();
    return placed.map((node) => ({
      ...node,
      x: Math.max(plotLeft - 5, Math.min(plotRight + 5, node.x)),
      y:
        node.row.contextOverlap === null
          ? Math.max(unavailableY - 5, Math.min(unavailableY + 5, node.y))
          : Math.max(plotTop - 2, Math.min(plotBottom + 1, node.y)),
    }));
  }, [markerRadius, plotBottom, plotRight, rows, unavailableY]);
  const circumference = 2 * Math.PI * scoreRingRadius;
  return (
    <section
      className="h-full min-h-0 border-r border-slate-200/80 bg-white"
      aria-label="Candidate evidence field"
    >
      <svg
        ref={svgRef}
        data-testid="candidate-evidence-field"
        viewBox={`0 0 ${width} ${height}`}
        className="h-full min-h-[180px] w-full"
        role="img"
        aria-label={`Candidate evidence field: name fit by row context, with ${storedLabel} encoded as an outer arc`}
        preserveAspectRatio="none"
      >
        <title>
          Name fit and row-context fit use fixed diagnostic axes; the violet
          outer arc shows {storedLabel}. Inspecting a point does not choose it.
        </title>
        <defs>
          <clipPath id="evidence-field-clip">
            <rect
              x={plotLeft}
              y={plotTop}
              width={plotRight - plotLeft}
              height={plotBottom - plotTop}
              rx="8"
            />
          </clipPath>
          <linearGradient id="joint-region" x1="0" y1="1" x2="1" y2="0">
            <stop stopColor="#f3faf7" />
            <stop offset="1" stopColor="#e7f5ef" />
          </linearGradient>
          <linearGradient id="name-region" x1="0" y1="0" x2="1" y2="0">
            <stop stopColor="#f6fafe" />
            <stop offset="1" stopColor="#eaf4fb" />
          </linearGradient>
          <filter
            id="candidate-node-shadow"
            x="-70%"
            y="-70%"
            width="240%"
            height="240%"
          >
            <feDropShadow
              dx="0"
              dy="1.2"
              stdDeviation="1.2"
              floodColor="#334155"
              floodOpacity=".18"
            />
          </filter>
        </defs>
        <g clipPath="url(#evidence-field-clip)">
          <rect
            x={plotLeft}
            y={plotTop}
            width={xMid - plotLeft}
            height={yMid - plotTop}
            fill="#fff8f1"
          />
          <rect
            x={xMid}
            y={plotTop}
            width={plotRight - xMid}
            height={yMid - plotTop}
            fill="url(#joint-region)"
          />
          <rect
            x={plotLeft}
            y={yMid}
            width={xMid - plotLeft}
            height={plotBottom - yMid}
            fill="#f7f8fa"
          />
          <rect
            x={xMid}
            y={yMid}
            width={plotRight - xMid}
            height={plotBottom - yMid}
            fill="url(#name-region)"
          />
          <text
            x={plotLeft + 10}
            y={plotTop + 13}
            fontSize="7.5"
            fontWeight="800"
            fill="#b66f32"
            opacity=".72"
          >
            CONTEXT-LED
          </text>
          <text
            x={plotRight - 10}
            y={plotTop + 13}
            textAnchor="end"
            fontSize="7.5"
            fontWeight="800"
            fill="#278161"
            opacity=".72"
          >
            NAME + CONTEXT
          </text>
          <text
            x={plotLeft + 10}
            y={plotBottom - 8}
            fontSize="7.5"
            fontWeight="800"
            fill="#94a3b8"
            opacity=".82"
          >
            LITTLE OVERLAP
          </text>
          <text
            x={plotRight - 10}
            y={plotBottom - 8}
            textAnchor="end"
            fontSize="7.5"
            fontWeight="800"
            fill="#2f67a9"
            opacity=".72"
          >
            NAME-LED
          </text>
        </g>
        <rect
          x={plotLeft}
          y={plotTop}
          width={plotRight - plotLeft}
          height={plotBottom - plotTop}
          rx="8"
          fill="none"
          stroke="#d9e2ea"
        />
        {[0, 0.5, 1].map((tick) => {
          const x = plotLeft + tick * (plotRight - plotLeft);
          const y = plotBottom - tick * (plotBottom - plotTop);
          return (
            <g key={tick}>
              <line
                x1={x}
                x2={x}
                y1={plotTop}
                y2={plotBottom}
                stroke="#e4ebf1"
                strokeDasharray={tick === 0.5 ? "3 4" : undefined}
              />
              <line
                x1={plotLeft}
                x2={plotRight}
                y1={y}
                y2={y}
                stroke="#e4ebf1"
                strokeDasharray={tick === 0.5 ? "3 4" : undefined}
              />
              <text
                x={x}
                y={plotBottom + 14}
                textAnchor="middle"
                fontSize="7.5"
                fill="#8ea0b2"
              >
                {Math.round(tick * 100)}
              </text>
              <text
                x={plotLeft - 9}
                y={y + 2.5}
                textAnchor="end"
                fontSize="7.5"
                fill="#8ea0b2"
              >
                {Math.round(tick * 100)}
              </text>
            </g>
          );
        })}
        <text
          x={xMid}
          y={height - 5}
          textAnchor="middle"
          fontSize="8"
          fontWeight="800"
          fill={channelColors.name}
        >
          NAME FIT →
        </text>
        <text
          x="13"
          y={yMid}
          textAnchor="middle"
          fontSize="8"
          fontWeight="800"
          fill={channelColors.context}
          transform={`rotate(-90 13 ${yMid})`}
        >
          ROW CONTEXT →
        </text>
        <line
          x1={plotLeft}
          x2={plotRight}
          y1={unavailableY}
          y2={unavailableY}
          stroke="#cbd5e1"
          strokeDasharray="4 4"
        />
        <text
          x={plotLeft - 9}
          y={unavailableY + 2.5}
          textAnchor="end"
          fontSize="7.5"
          fontWeight="700"
          fill="#94a3b8"
        >
          N/A
        </text>
        {nodes.map(({ row, anchorX, anchorY, x, y }) => {
          const id = entityId(row);
          const focused = id === focusedId;
          const moved = Math.hypot(x - anchorX, y - anchorY) > 1;
          const label = entityLabel(row);
          return (
            <g
              key={id}
              role="button"
              tabIndex={0}
              aria-label={`Inspect candidate ${row.rank}: ${label}`}
              className="cursor-pointer outline-none"
              onClick={() => onFocus(id)}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  onFocus(id);
                }
              }}
            >
              {moved && (
                <>
                  <circle cx={anchorX} cy={anchorY} r="1.5" fill="#94a3b8" />
                  <line
                    x1={anchorX}
                    y1={anchorY}
                    x2={x}
                    y2={y}
                    stroke="#94a3b8"
                    strokeWidth=".7"
                  />
                </>
              )}
              <circle
                cx={x}
                cy={y}
                r={markerRadius}
                fill={focused ? "#e8f3fb" : "#fff"}
                stroke={
                  focused ? "#176ca6" : row.isCurrent ? "#15996d" : "#b8c4cf"
                }
                strokeWidth={focused ? "2" : "1.2"}
                filter="url(#candidate-node-shadow)"
              />
              <circle
                cx={x}
                cy={y}
                r={scoreRingRadius}
                fill="none"
                stroke="#ece8f1"
                strokeWidth={2.3 * scale}
              />
              {row.score === null ? (
                <>
                  <circle
                    cx={x}
                    cy={y}
                    r={scoreRingRadius}
                    fill="none"
                    stroke={channelColors.stored}
                    strokeWidth={1.2 * scale}
                    strokeDasharray="2 2"
                  />
                  <line
                    x1={x + scoreRingRadius * 0.56}
                    x2={x + scoreRingRadius * 1.11}
                    y1={y + scoreRingRadius * 0.67}
                    y2={y + scoreRingRadius * 1.22}
                    stroke={channelColors.stored}
                    strokeWidth={1.2 * scale}
                  />
                </>
              ) : (
                <circle
                  cx={x}
                  cy={y}
                  r={scoreRingRadius}
                  fill="none"
                  stroke={channelColors.stored}
                  strokeWidth={2.3 * scale}
                  strokeLinecap="round"
                  strokeDasharray={`${row.score * circumference} ${circumference}`}
                  transform={`rotate(-90 ${x} ${y})`}
                />
              )}
              <text
                x={x}
                y={y + 2.5 * scale}
                textAnchor="middle"
                fontSize={7 * scale}
                fontWeight="900"
                fill="#334155"
              >
                {row.rank}
              </text>
              {row.isCurrent && (
                <circle
                  cx={x + markerRadius * 0.8}
                  cy={y - markerRadius * 0.72}
                  r={3.1 * scale}
                  fill="#15996d"
                  stroke="#fff"
                  strokeWidth="1"
                />
              )}
              <title>
                #{row.rank} {label}: name {Math.round(row.nameOverlap * 100)},
                row context{" "}
                {row.contextOverlap === null
                  ? "not available"
                  : Math.round(row.contextOverlap * 100)}
                , {storedLabel}{" "}
                {row.score === null
                  ? "not stored"
                  : Math.round(row.score * 100)}
              </title>
            </g>
          );
        })}
      </svg>
    </section>
  );
}
