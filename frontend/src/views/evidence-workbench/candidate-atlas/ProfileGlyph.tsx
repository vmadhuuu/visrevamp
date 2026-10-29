import type { CandidateEvidenceRow } from "../logic/candidateEvidence";
import { channelColors, entityLabel } from "./atlasShared";

export function ProfileGlyph({ row }: { row: CandidateEvidenceRow }) {
  const axes = [
    {
      key: "name" as const,
      label: "NAME",
      value: row.nameOverlap,
      angle: -Math.PI / 2,
    },
    {
      key: "context" as const,
      label: "ROW",
      value: row.contextOverlap,
      angle: Math.PI / 6,
    },
    {
      key: "stored" as const,
      label: "STORED",
      value: row.score,
      angle: (5 * Math.PI) / 6,
    },
  ];
  const center = { x: 72, y: 48 };
  const radius = 33;
  const point = (angle: number, distance: number) => ({
    x: center.x + Math.cos(angle) * distance,
    y: center.y + Math.sin(angle) * distance,
  });
  const available = axes.flatMap((axis) =>
    axis.value === null
      ? []
      : [{ ...axis, point: point(axis.angle, radius * axis.value) }],
  );
  const path = available
    .map((axis) => `${axis.point.x},${axis.point.y}`)
    .join(" ");
  const accessible = axes
    .map(
      (axis) =>
        `${axis.label} ${axis.value === null ? "unavailable" : Math.round(axis.value * 100)}`,
    )
    .join(", ");
  return (
    <div
      className="grid h-full grid-cols-[140px_minmax(0,1fr)] items-center"
      data-testid="candidate-profile-glyph"
      role="img"
      aria-label={`Evidence profile for ${entityLabel(row)}: ${accessible}`}
    >
      <svg viewBox="0 0 144 96" className="h-[88px] w-[133px]">
        <defs>
          <linearGradient id="profile-fill" x1="0" y1="0" x2="1" y2="1">
            <stop stopColor="#2f67a9" stopOpacity=".22" />
            <stop offset=".55" stopColor="#b66f32" stopOpacity=".12" />
            <stop offset="1" stopColor="#755b91" stopOpacity=".2" />
          </linearGradient>
        </defs>
        {[1 / 3, 2 / 3, 1].map((level) => (
          <polygon
            key={level}
            points={axes
              .map((axis) => {
                const p = point(axis.angle, radius * level);
                return `${p.x},${p.y}`;
              })
              .join(" ")}
            fill={level === 1 ? "#f8fafc" : "none"}
            stroke="#dfe6ed"
            strokeWidth="1"
          />
        ))}
        {axes.map((axis) => {
          const end = point(axis.angle, radius);
          const label = point(axis.angle, radius + 12);
          return (
            <g key={axis.key}>
              <line
                x1={center.x}
                y1={center.y}
                x2={end.x}
                y2={end.y}
                stroke={channelColors[axis.key]}
                strokeOpacity=".28"
              />
              <text
                x={label.x}
                y={label.y + 2.5}
                textAnchor="middle"
                fontSize="8.5"
                fontWeight="800"
                fill={channelColors[axis.key]}
              >
                {axis.label}
              </text>
            </g>
          );
        })}
        {available.length === 3 && (
          <polygon
            points={path}
            fill="url(#profile-fill)"
            stroke="#334e68"
            strokeWidth="1.8"
          />
        )}
        {available.length === 2 && (
          <line
            x1={available[0].point.x}
            y1={available[0].point.y}
            x2={available[1].point.x}
            y2={available[1].point.y}
            stroke="#334e68"
            strokeWidth="1.8"
          />
        )}
        {axes.map((axis) => {
          if (axis.value === null) {
            const end = point(axis.angle, radius);
            return (
              <g key={axis.key}>
                <circle
                  cx={end.x}
                  cy={end.y}
                  r="4"
                  fill="#fff"
                  stroke={channelColors[axis.key]}
                  strokeDasharray="2 2"
                />
                <line
                  x1={end.x - 2.6}
                  x2={end.x + 2.6}
                  y1={end.y + 2.6}
                  y2={end.y - 2.6}
                  stroke={channelColors[axis.key]}
                />
              </g>
            );
          }
          const p = point(axis.angle, radius * axis.value);
          return (
            <circle
              key={axis.key}
              cx={p.x}
              cy={p.y}
              r="3.4"
              fill={channelColors[axis.key]}
              stroke="#fff"
              strokeWidth="1"
            />
          );
        })}
      </svg>
      <div className="min-w-0">
        <p className="m-0 truncate text-[11px] font-extrabold text-slate-700">
          #{row.rank} {entityLabel(row)}
        </p>
        <div className="mt-1.5 flex flex-wrap gap-x-2.5 text-[9.5px] font-black">
          <span
            style={{ color: channelColors.name }}
            title="Name fit: label/alias similarity to the mention text"
          >
            N {Math.round(row.nameOverlap * 100)}
          </span>
          <span
            style={{ color: channelColors.context }}
            title="Row context fit: candidate description/types overlap with row, column, and table content"
          >
            R{" "}
            {row.contextOverlap === null
              ? "—"
              : Math.round(row.contextOverlap * 100)}
          </span>
          <span
            style={{ color: channelColors.stored }}
            title="Stored: the cached retrieval/ranking signal for this candidate"
          >
            S {row.score === null ? "—" : Math.round(row.score * 100)}
          </span>
        </div>
      </div>
    </div>
  );
}
