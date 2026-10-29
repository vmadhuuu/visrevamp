import type { ReviewEvidence } from "./reviewEvidence";
import { assignmentRibbons, evidenceMetrics } from "./reviewEvidence";

export function UnknownMark({ name }: { name: string }) {
  return <svg role="img" aria-label={`${name}: evidence unavailable`} viewBox="0 0 56 60" className="h-[60px] w-full"><path d="M10 24h36" stroke="#cbd5e1" strokeDasharray="2 3" /><text x="28" y="29" textAnchor="middle" fill="#64748b" fontSize="15" stroke="white" strokeWidth="4" paintOrder="stroke">?</text></svg>;
}

export function AssignmentGlyph({ evidence }: { evidence?: ReviewEvidence }) {
  const metrics = evidenceMetrics(evidence);
  if (!metrics || !evidence) return <UnknownMark name="Assigned entities" />;
  const ribbons = assignmentRibbons(evidence);
  const colors = ["#b8a2d6", "#cbb9e2", "#ddd0ed", "#e9e1f3"];
  const noLink = evidence.nil_count + evidence.missing_prediction_count;
  const description = `Assigned entities: ${metrics.links.length} entities across ${metrics.linkedCount} linked cells${noLink ? `, plus ${noLink} with no link, ${metrics.linkedCount + noLink} cells in all` : ""}. Ribbon thickness is each link's share of all cells; the dashed ribbon is cells with no link. Branches follow frequency; a plus marks the combined tail. Shades indicate frequency within this row, not entity identity across rows. ${metrics.links.map(link => `${link.label}: ${link.count}`).join("; ")}`;
  return <span className="block">
    <svg role="img" aria-label={description} viewBox="0 0 56 60" className="h-[60px] w-full">
      <title>{description}</title>
      {ribbons.length > 0 && <rect x="4" y="14" width="4" height="20" fill="#6d4ab1" />}
      {ribbons.map(ribbon => {
        const { sourceY, targetY, height } = ribbon;
        return <g key={ribbon.id} data-assignment-count={ribbon.count} data-assignment-share={ribbon.share}>
          <title>{ribbon.label}: {ribbon.count} of {metrics.linkedCount + noLink} cells ({(ribbon.share * 100).toFixed(1)}%).{ribbon.aggregate ? " Combined tail, not a single entity." : ""}</title>
          <path data-assignment-ribbon={ribbon.id} d={`M8 ${sourceY}C24 ${sourceY} 31 ${targetY} 47 ${targetY}V${targetY + height}C31 ${targetY + height} 24 ${sourceY + height} 8 ${sourceY + height}Z`} fill={ribbon.noLink ? "#ffffff" : colors[Math.min(ribbon.rank, colors.length - 1)]} stroke={ribbon.noLink ? "#6d4ab1" : "none"} strokeWidth={ribbon.noLink ? 0.6 : 0} strokeDasharray={ribbon.noLink ? "1.5 1" : undefined} />
          <rect x="47" y={targetY} width="4" height={height} fill={ribbon.noLink ? "#ffffff" : "#6d4ab1"} stroke={ribbon.noLink ? "#6d4ab1" : "none"} strokeWidth={ribbon.noLink ? 0.6 : 0} />
          {ribbon.aggregate && <text x="53" y={targetY + height / 2 + 2} fontSize="7" fill="#6d4ab1" textAnchor="middle">+</text>}
        </g>;
      })}
      {!ribbons.length && <text x="29" y="29" textAnchor="middle" fill="#94a3b8" fontSize="17">∅</text>}
    </svg>
    <span className="block text-center text-[9px] tabular-nums text-violet-900">{metrics.links.length} {metrics.links.length === 1 ? "entity" : "entities"}{noLink ? ` · ${noLink} NIL` : ""}</span>
  </span>;
}

export function CandidateGlyph({ evidence, domain = 8 }: { evidence?: ReviewEvidence; domain?: number }) {
  const metrics = evidenceMetrics(evidence);
  if (!metrics || !evidence) return <UnknownMark name="Candidates from a Wikidata search" />;
  const assigned = new Set(metrics.links.map(link => link.id));
  const used = evidence.candidates.filter(candidate => assigned.has(candidate.id)).length;
  const other = evidence.candidates.length - used;
  const max = Math.max(domain, evidence.candidates.length, evidence.candidate_limit ?? 0, 1);
  const xAt = (count: number) => 5 + 43 * count / max;
  const limit = evidence.candidate_limit;
  const description = `Candidates from a Wikidata search for this text: ${evidence.candidates.length} found; ${used} linked by the annotator, ${other} not used. Bar length is entity count on a shared 0–${max} axis, not probability. ${limit ? `Loading limit: ${limit} per mention; the size of the original candidate pool is unknown.` : "Loading limit unavailable."} ${evidence.candidates.map(candidate => candidate.label).join("; ")}`;
  return <span className="block">
    <svg role="img" aria-label={description} viewBox="0 0 56 60" className="h-[60px] w-full">
      <title>{description}</title>
      <text x="5" y="8" fontSize="8" fill="#c2410c">linked</text><text x="5" y="28" fontSize="8" fill="#9a6515">unused</text>
      <path d="M5 14H48M5 34H48" stroke="#e2e8f0" strokeWidth="6" />
      <rect data-candidate-used={used} x="5" y="11" width={xAt(used) - 5} height="6" fill="#c2410c" />
      <rect data-candidate-other={other} x="5" y="31" width={xAt(other) - 5} height="6" fill="#fef3c7" stroke={other ? "#b7801d" : "none"} />
      <text x="44" y="8" fontSize="8" textAnchor="end" fill="#c2410c">{used}</text>
      <text x="44" y="28" fontSize="8" textAnchor="end" fill="#865d16">{other}</text>
    </svg>
    <span className="block text-center text-[9px] tabular-nums text-amber-900">{evidence.candidates.length}{limit && evidence.candidates.length >= limit ? "+" : ""} found</span>
  </span>;
}

const SPREAD_INK = "#0f766e";

/** How widely the mention is spread: its source tables on a shared square-root scale. More tables
 * means a broader repair boundary to judge. A count, never correctness. */
export function SpreadGlyph({ tables, domain = 8 }: { tables: number; domain?: number }) {
  const max = Math.max(domain, tables, 1);
  const width = 43 * Math.sqrt(tables / max);
  const description = `Spread: ${tables} source ${tables === 1 ? "table" : "tables"}. Bar length is the table count on a shared square-root 0–${max} axis.`;
  return <span className="block">
    <svg role="img" aria-label={description} viewBox="0 0 56 60" className="h-[60px] w-full">
      <title>{description}</title>
      <text x="5" y="18" fontSize="8" fill={SPREAD_INK}>tables</text>
      <path d="M5 24H48" stroke="#e2e8f0" strokeWidth="6" />
      <rect data-spread-tables={tables} x="5" y="21" width={Math.max(tables ? 1.5 : 0, width)} height="6" fill={SPREAD_INK} />
      <text x="48" y="18" fontSize="8" textAnchor="end" fill={SPREAD_INK}>{tables}</text>
    </svg>
    <span className="block text-center text-[9px] tabular-nums text-teal-900">{tables} {tables === 1 ? "table" : "tables"}</span>
  </span>;
}
