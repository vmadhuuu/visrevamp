import type { PlanCase, PlanLabel, PlanOccurrence } from "../types";
import { labelKey } from "./decisionForm";
import { currentLabel, evidenceRows, type SourceKind } from "./model";

/**
 * Text-side models for View 2, pure and dataset-agnostic.
 *
 * - documentExcerpt: the real text a case holds for one document. Each occurrence carries only a
 *   window of its source text; windows of mentions in the same document that overlap verbatim are
 *   joined, so several mentions can be read in one passage with their exact positions. Windows that
 *   do not overlap stay separate segments: the gap between them is never filled in.
 * - sentenceAround: the sentence holding a mention, to read it first.
 * - interpretationTargets: the evidence for one mention grouped by proposed target (which sources
 *   and how many annotators chose it), rather than one row per source.
 * - phraseTree: a word tree (Wattenberg & Viégas 2008) of the words before or after every mention
 *   of the case, for spotting the contexts in which interpretations differ.
 */

export type ExcerptMention = { id: string; start: number; end: number };
export type ExcerptSegment = { text: string; mentions: ExcerptMention[] };

const MIN_OVERLAP = 20;

/** Reading order: the trailing mention index of an occurrence id, if it has one. */
const position = (occurrence: PlanOccurrence) => {
  const last = occurrence.id.split(":").pop() ?? "";
  return /^\d+$/.test(last) ? Number(last) : Number.MAX_SAFE_INTEGER;
};

export function documentExcerpt(caseData: PlanCase, documentId: string): ExcerptSegment[] {
  const occurrences = caseData.occurrences.filter((item) => item.document_id === documentId)
    .sort((a, b) => position(a) - position(b) || a.id.localeCompare(b.id));
  const segments: ExcerptSegment[] = [];
  for (const occurrence of occurrences) {
    const left = occurrence.context.left ?? "";
    const window = `${left}${occurrence.surface}${occurrence.context.right ?? ""}`;
    const mention = { id: occurrence.id, start: left.length, end: left.length + occurrence.surface.length };
    const last = segments[segments.length - 1];
    if (last) {
      const inside = last.text.indexOf(window);
      if (inside >= 0) {
        last.mentions.push({ ...mention, start: inside + mention.start, end: inside + mention.end });
        continue;
      }
      let overlap = 0;
      for (let k = Math.min(last.text.length, window.length); k >= MIN_OVERLAP; k -= 1)
        if (last.text.endsWith(window.slice(0, k))) { overlap = k; break; }
      if (overlap) {
        const offset = last.text.length - overlap;
        last.text += window.slice(overlap);
        last.mentions.push({ ...mention, start: offset + mention.start, end: offset + mention.end });
        continue;
      }
    }
    segments.push({ text: window, mentions: [mention] });
  }
  return segments;
}

/** [start, end) of the sentence holding text[from, to): bounded by . ! ? or a line break. */
export function sentenceAround(text: string, from: number, to: number): [number, number] {
  let start = 0;
  for (const match of text.slice(0, from).matchAll(/[.!?]["”’)]?\s+|\n+/g)) start = (match.index ?? 0) + match[0].length;
  const after = /[.!?]["”’)]?(\s|$)|\n/.exec(text.slice(to));
  const end = after ? to + after.index + after[0].trimEnd().length : text.length;
  return [start, Math.max(end, to)];
}

export type TargetSupport = {
  key: string;
  label: PlanLabel;
  current: boolean;
  /** Sources that give this target here (the working source included). */
  sources: Array<{ source: string; kind: SourceKind; ai: boolean; score: number | null }>;
  /** Anonymous annotators who chose it, when the dataset has a panel. */
  annotators: number;
};

export function interpretationTargets(caseData: PlanCase, occurrence: PlanOccurrence): TargetSupport[] {
  const current = labelKey(currentLabel(caseData, occurrence));
  const targets = new Map<string, TargetSupport>();
  const target = (label: PlanLabel) => {
    const key = labelKey(label);
    if (!targets.has(key)) targets.set(key, { key, label, current: key === current, sources: [], annotators: 0 });
    return targets.get(key)!;
  };
  for (const row of evidenceRows(caseData, occurrence)) target(row.label).sources.push({ source: row.source, kind: row.kind, ai: row.ai, score: row.score });
  for (const vote of occurrence.panel?.votes ?? []) target(vote.label).annotators += vote.annotators;
  return [...targets.values()].sort((a, b) => Number(b.current) - Number(a.current)
    || b.sources.length + b.annotators - (a.sources.length + a.annotators) || a.key.localeCompare(b.key));
}

export type PhraseNode = {
  id: string; word: string; occurrenceIds: string[]; children: PhraseNode[]; folded?: boolean;
  /** A fold control: "expand" shows every branch of node `of`, "collapse" folds them again. */
  toggle?: "expand" | "collapse"; of?: string;
};

const tokens = (text: string) => text.match(/[\p{L}\p{N}][\p{L}\p{N}'’.-]*|[^\s\p{L}\p{N}]/gu) ?? [];

/**
 * Word tree rooted at the mention: each branch is the next word after it (or before it), merging
 * mentions that share the words so far, up to `depth` words. As in the Word Tree, a branch holding
 * one mention ends as its remaining phrase. Branches beyond `width` (the root) or `width / 2`
 * (deeper) fold into one "+n more" node, so nothing is dropped; a node listed in `expanded` shows
 * all its branches, then a "show fewer" node that folds them again.
 */
export function phraseTree(occurrences: PlanOccurrence[], direction: "after" | "before", depth = 3, width = 6, expanded: ReadonlySet<string> = new Set()): PhraseNode {
  const words = new Map(occurrences.map((item) => {
    const side = direction === "after" ? tokens(item.context.right ?? "") : tokens(item.context.left ?? "").reverse();
    return [item.id, side.slice(0, depth)];
  }));
  const build = (id: string, word: string, ids: string[], level: number): PhraseNode => {
    if (level > 0 && ids.length === 1) {
      const rest = words.get(ids[0])!.slice(level - 1, depth);
      return { id, word: (direction === "after" ? rest : [...rest].reverse()).join(" "), occurrenceIds: ids, children: [] };
    }
    const node: PhraseNode = { id, word, occurrenceIds: ids, children: [] };
    if (level >= depth) return node;
    const folding = level === 0 ? width : Math.max(2, Math.floor(width / 2));
    const limit = expanded.has(id) ? Infinity : folding;
    const groups = new Map<string, { word: string; ids: string[] }>();
    for (const occurrenceId of ids) {
      const next = words.get(occurrenceId)?.[level];
      if (!next) continue;
      const key = next.toLowerCase();
      const group = groups.get(key) ?? { word: next, ids: [] };
      group.ids.push(occurrenceId);
      groups.set(key, group);
    }
    const ranked = [...groups.entries()].sort((a, b) => b[1].ids.length - a[1].ids.length || a[0].localeCompare(b[0]));
    for (const [key, group] of ranked.slice(0, limit)) node.children.push(build(`${id}/${key}`, group.word, group.ids, level + 1));
    const rest = ranked.slice(limit).flatMap(([, group]) => group.ids);
    if (rest.length) node.children.push({ id: `${id}/+more`, word: `+${ranked.length - limit} more`, occurrenceIds: rest, children: [], folded: true, toggle: "expand", of: id });
    else if (expanded.has(id) && ranked.length > folding) node.children.push({ id: `${id}/-less`, word: "show fewer", occurrenceIds: [], children: [], folded: true, toggle: "collapse", of: id });
    return node;
  };
  const surface = occurrences[0]?.surface ?? "";
  return build("root", surface, occurrences.map((item) => item.id), 0);
}
