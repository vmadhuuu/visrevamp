import type { CandidateEvidenceRow } from "../logic/candidateEvidence";

export type EvidenceKey = "name" | "context" | "stored";

export const channelColors: Record<EvidenceKey, string> = {
  name: "#2f67a9",
  context: "#b66f32",
  stored: "#755b91",
};

export function entityId(row: CandidateEvidenceRow) {
  return row.candidate.uri || row.candidate.entity_id;
}

export function entityLabel(row: CandidateEvidenceRow) {
  return row.candidate.label || entityId(row);
}

export function evidenceValue(row: CandidateEvidenceRow, key: EvidenceKey) {
  if (key === "name") return row.nameOverlap;
  if (key === "context") return row.contextOverlap;
  return row.score;
}

// Roles, not focus, set colour: the current link is blue, the candidate compared with it pink.
export const ROLE_COLOR = { current: "#2563b8", other: "#c93d78", rest: "#64748b" } as const;
export const CHECK_INK = { match: "#15803d", conflict: "#b91c1c", none: "#94a3b8" } as const;
// The ledger's channels, in a fixed order and fixed shades of one hue (light → dark), so every
// candidate of every entity reads the same way; contradiction is the one warm colour.
export const LEDGER = [
  { key: "name", label: "Name match", short: "name", color: "#a9c4ea" },
  { key: "context", label: "Context fit", short: "context", color: "#6f9bd6" },
  { key: "consensus", label: "Other cells", short: "other cells", color: "#2f6bbd" },
  { key: "score", label: "Search rank", short: "search rank", color: "#1e3a8a" },
] as const;
export type LedgerKey = (typeof LEDGER)[number]["key"];
export const AGAINST = "#b91c1c";
export type MentionConsensus = { counts: Map<string, number>; total: number };
/** What the other cells of this mention in the same table column are linked to. */
export type ColumnPeers = { column: number; total: number; links: Array<{ key: string; label: string; count: number; matchesCell: boolean }> };
