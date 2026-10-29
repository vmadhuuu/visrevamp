import type { AnnotationCase, RuntimeCandidate } from "../../../types";
import type { CandidateSignalRow } from "./candidateSignals";

/**
 * Does the cell's own row support what makes this candidate different from the others? "match":
 * the row mentions one of its distinguishing terms. "conflict": the candidate's name carries a
 * year and the row states a different one. "none": nothing to check. A label-blind check on the
 * stored context, never calibrated confidence.
 */
export type CandidateRowCheck = { state: "match" | "conflict" | "none"; term: string | null; rowTerm: string | null };

export type CandidateEvidenceRow = CandidateSignalRow & {
  nameOverlap: number;
  rowCheck: CandidateRowCheck;
  contextOverlap: number | null;
  sharedContextTerms: string[];
  sourceContextTerms: string[];
  candidateContextTerms: string[];
  levels: {
    name: CandidateEvidenceLevel;
    context: CandidateEvidenceLevel;
    stored: CandidateEvidenceLevel;
  };
  signalSpread: number | null;
  pattern: CandidateEvidencePattern;
};

export type CandidateEvidenceLevel = 0 | 1 | 2 | null;
export type CandidateEvidencePattern = "all-high" | "all-low" | "aligned" | "name-led" | "context-led" | "retrieval-led" | "split" | "mixed" | "partial";

export type CandidateEvidenceModel = {
  rows: CandidateEvidenceRow[];
  binCounts: {
    name: [number, number, number];
    context: [number, number, number];
    stored: [number, number, number];
  };
};

const STOP_WORDS = new Set([
  "and", "are", "but", "for", "from", "has", "have", "into", "not", "of", "on", "or", "the", "this", "to", "was", "were", "with",
  "entity", "record", "row", "table", "value", "wikidata",
]);

function normalizedText(value: string) {
  return value.normalize("NFKD").replace(/\p{Diacritic}/gu, "").toLocaleLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();
}

function trigrams(value: string) {
  const normalized = `  ${normalizedText(value)}  `;
  if (!normalized.trim()) return new Set<string>();
  return new Set(Array.from({ length: Math.max(0, normalized.length - 2) }, (_, index) => normalized.slice(index, index + 3)));
}

function dice(left: Set<string>, right: Set<string>) {
  if (!left.size || !right.size) return 0;
  let common = 0;
  left.forEach((value) => { if (right.has(value)) common += 1; });
  return (2 * common) / (left.size + right.size);
}

// Light, conservative stemming so plural/verb-form variants of the same word count as a match
// (e.g. "planet"/"planets", "orbit"/"orbiting") — length guards keep it from mangling short words.
function stem(word: string) {
  if (word.length > 6 && word.endsWith("ing")) return word.slice(0, -3);
  if (word.length > 5 && word.endsWith("ies")) return `${word.slice(0, -3)}y`;
  if (word.length > 5 && word.endsWith("es") && !word.endsWith("ss")) return word.slice(0, -2);
  if (word.length > 4 && word.endsWith("s") && !word.endsWith("ss")) return word.slice(0, -1);
  return word;
}

function tokens(value: string) {
  return new Set(normalizedText(value).split(/\s+/).filter((term) => term.length >= 3 && !STOP_WORDS.has(term)).map(stem));
}

function collectText(value: unknown, output: string[], depth = 0) {
  if (depth > 4 || value === null || value === undefined) return;
  if (typeof value === "string" || typeof value === "number") {
    output.push(String(value));
    return;
  }
  if (Array.isArray(value)) {
    value.forEach((item) => collectText(item, output, depth + 1));
    return;
  }
  if (typeof value === "object") Object.values(value as Record<string, unknown>).forEach((item) => collectText(item, output, depth + 1));
}

function candidateNames(candidate: RuntimeCandidate) {
  return [candidate.label ?? "", ...candidate.aliases].filter(Boolean);
}

function nameOverlap(surface: string, candidate: RuntimeCandidate) {
  const mention = trigrams(surface);
  return Math.max(0, ...candidateNames(candidate).map((name) => dice(mention, trigrams(name))));
}

function candidateContextTerms(candidate: RuntimeCandidate, mentionTerms: Set<string>) {
  const terms = tokens([candidate.label, ...candidate.aliases, candidate.description, ...candidate.types].filter(Boolean).join(" "));
  mentionTerms.forEach((term) => terms.delete(term));
  return terms;
}

function contextEvidence(item: AnnotationCase, candidate: RuntimeCandidate) {
  const values: string[] = [];
  collectText(item.row_context, values);
  collectText(item.column_context, values);
  collectText(item.table_context, values);
  const mentionTerms = tokens(item.surface_value);
  const contextTerms = tokens(values.join(" "));
  mentionTerms.forEach((term) => contextTerms.delete(term));
  const semanticTerms = candidateContextTerms(candidate, mentionTerms);
  const source = [...contextTerms].sort();
  const candidateTerms = [...semanticTerms].sort();
  if (!contextTerms.size || !semanticTerms.size) return { overlap: null, shared: [] as string[], source: source.slice(0, 8), candidate: candidateTerms.slice(0, 8) };
  const shared = [...semanticTerms].filter((term) => contextTerms.has(term)).sort();
  // Dice, not Jaccard: matches how nameOverlap scores name/alias fit, so both channels sit on the
  // same generosity scale instead of context permanently reading lower for the same match quality.
  const overlap = dice(contextTerms, semanticTerms);
  const prioritizeShared = (terms: string[]) => [...shared, ...terms.filter((term) => !shared.includes(term))].slice(0, 8);
  return { overlap, shared: shared.slice(0, 6), source: prioritizeShared(source), candidate: prioritizeShared(candidateTerms) };
}

function levelFor(value: number | null): CandidateEvidenceLevel {
  if (value === null) return null;
  if (value < 1 / 3) return 0;
  if (value < 2 / 3) return 1;
  return 2;
}

function evidencePattern(values: { name: number; context: number | null; stored: number | null }): { spread: number | null; pattern: CandidateEvidencePattern } {
  const available = (["name", "context", "stored"] as const).flatMap((key) => {
    const value = values[key];
    return value === null ? [] : [{ key, value }];
  });
  if (available.length < 2) return { spread: null, pattern: "partial" };
  const ordered = [...available].sort((left, right) => right.value - left.value);
  const spread = ordered[0].value - ordered[ordered.length - 1].value;
  if (available.length < 3) return { spread, pattern: "partial" };
  if (available.every((item) => item.value >= 2 / 3)) return { spread, pattern: "all-high" };
  if (available.every((item) => item.value < 1 / 3)) return { spread, pattern: "all-low" };
  if (spread < 0.2) return { spread, pattern: "aligned" };
  if (ordered[0].value - ordered[1].value >= 0.2) {
    return { spread, pattern: ordered[0].key === "name" ? "name-led" : ordered[0].key === "context" ? "context-led" : "retrieval-led" };
  }
  return { spread, pattern: spread >= 0.5 ? "split" : "mixed" };
}

const YEAR = /^(1[5-9]|20)\d\d$/;

// The cell's own row, column and table: neighbouring rows describe other cells and never count.
function ownRowTerms(item: AnnotationCase, mentionTerms: Set<string>) {
  const values: string[] = [];
  const row = item.row_context;
  if (row && typeof row === "object" && !Array.isArray(row)) {
    Object.entries(row).forEach(([key, value]) => { if (!/neighbo/i.test(key)) collectText(value, values); });
  } else {
    collectText(row, values);
  }
  collectText(item.column_context, values);
  collectText(item.table_context, values);
  const terms = tokens(values.join(" "));
  mentionTerms.forEach((term) => terms.delete(term));
  return terms;
}

export function candidateRowChecks(item: AnnotationCase, candidates: RuntimeCandidate[]): CandidateRowCheck[] {
  const mentionTerms = tokens(item.surface_value);
  const rowTerms = ownRowTerms(item, mentionTerms);
  const rowYears = [...rowTerms].filter((term) => YEAR.test(term)).sort();
  const termSets = candidates.map((candidate) => candidateContextTerms(candidate, mentionTerms));
  const nameSets = candidates.map((candidate) => {
    const terms = tokens(candidateNames(candidate).join(" "));
    mentionTerms.forEach((term) => terms.delete(term));
    return terms;
  });
  // Terms every candidate shares cannot tell them apart.
  const common = termSets.length > 1 ? termSets.reduce((shared, terms) => new Set([...shared].filter((term) => terms.has(term)))) : new Set<string>();
  return candidates.map((_, index): CandidateRowCheck => {
    // Years count only in the name, where they identify the entity (a season, an edition);
    // a year in a description is usually incidental.
    const years = [...nameSets[index]].filter((term) => YEAR.test(term) && !common.has(term)).sort();
    if (years.length && rowYears.length) {
      const hit = years.find((year) => rowTerms.has(year));
      return hit ? { state: "match", term: hit, rowTerm: hit } : { state: "conflict", term: years[0], rowTerm: rowYears[0] };
    }
    const hit = [...termSets[index]].filter((term) => !common.has(term) && !YEAR.test(term)).sort().find((term) => rowTerms.has(term));
    return hit ? { state: "match", term: hit, rowTerm: hit } : { state: "none", term: null, rowTerm: null };
  });
}

export function buildCandidateEvidenceModel(item: AnnotationCase, rows: CandidateSignalRow[]): CandidateEvidenceModel {
  const checks = candidateRowChecks(item, rows.map((row) => row.candidate));
  const measured: CandidateEvidenceRow[] = rows.map((row, index) => {
    const context = contextEvidence(item, row.candidate);
    const name = nameOverlap(item.surface_value, row.candidate);
    const { spread, pattern } = evidencePattern({ name, context: context.overlap, stored: row.score });
    return {
      ...row,
      nameOverlap: name,
      rowCheck: checks[index],
      contextOverlap: context.overlap,
      sharedContextTerms: context.shared,
      sourceContextTerms: context.source,
      candidateContextTerms: context.candidate,
      levels: { name: levelFor(name), context: levelFor(context.overlap), stored: levelFor(row.score) },
      signalSpread: spread,
      pattern,
    };
  });
  const binCounts = {
    name: [0, 0, 0] as [number, number, number],
    context: [0, 0, 0] as [number, number, number],
    stored: [0, 0, 0] as [number, number, number],
  };
  measured.forEach((row) => {
    (["name", "context", "stored"] as const).forEach((key) => {
      const level = row.levels[key];
      if (level !== null) binCounts[key][level] += 1;
    });
  });
  return { rows: measured, binCounts };
}
