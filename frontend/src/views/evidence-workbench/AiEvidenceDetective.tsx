import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Tooltip } from "@mui/material";
import {
  ArrowRight, BotMessageSquare, Sparkles, Check, CircleDashed, CircleX, CircleCheck, CircleHelp, X, ExternalLink, ChevronRight,
  Circle, LoaderCircle, MessageSquareText, RefreshCw, Undo2,
} from "lucide-react";
import type { AnnotationCase, BoundaryHypothesis, EvidenceChallenge, EvidenceQuestion, LensRelationship, LensWorkspace, LinkedCellContext } from "../../types";
import { candidateKey, type PartitionCandidate } from "./logic/entityPartition";
import { useEvidenceQuestions } from "./logic/evidenceQuestions";
import { baselineWorkspace, withRecordedChecks } from "./logic/lensBaseline";
import { contextCells, headerOf } from "./logic/sourceContext";
import "./AiEvidenceDetective.css";

type Props = {
  item: AnnotationCase;
  candidates: PartitionCandidate[];
  inspectedId: string | null;
  onInspect: (candidate: PartitionCandidate) => void;
  /** Highlights source cells (View 2) and candidates; empty arrays clear it. */
  onFocus: (sourceIndices: number[], candidateIds: string[]) => void;
  /** Highlights the mention or a context cell in View 2. */
  onSourceFocus?: (indices: number[]) => void;
  /** Candidates the reviewer's current highlight points at. */
  highlightedCandidateIds?: string[];
  linkedCells?: LinkedCellContext;
  /** Reports the validated boundary hypothesis of the active question (or null) for View 4. */
  onHypothesis?: (hypothesis: BoundaryHypothesis | null) => void;
};

type Effect = LensWorkspace["candidate_effect"][number];
type Tone = "conflict" | "agree" | "names" | "reading" | "missing";
/** One finding: every relationship that starts from the same source cell, whatever check or KG property produced it. */
type Finding = { key: string; label: string; value: string; column: number | null; source: LensRelationship["left"]["source"]; relations: LensRelationship[] };
type Selection = { kind: "finding"; key: string; candidate: string | null } | { kind: "candidate"; id: string } | { kind: "excluded" } | null;
type Phase = "waiting" | "investigating" | "ready" | "abstained" | "failed";

// One status per finding and candidate. A check marks facts that agree, never a correct entity.
const toneView: Record<Tone, { label: string; icon: ReactNode }> = {
  agree: { label: "Agrees", icon: <CircleCheck size={15} /> },
  conflict: { label: "Contradicts", icon: <CircleX size={15} /> },
  names: { label: "Names it", icon: <ArrowRight size={16} /> },
  reading: { label: "AI reading", icon: <Sparkles size={13} /> },
  missing: { label: "Unknown", icon: <Circle size={13} /> },
};
const priority: Tone[] = ["conflict", "agree", "names", "reading", "missing"];
const toneOf = (relation: LensRelationship): Tone =>
  relation.comparator === "reading" ? "reading"
    : relation.comparator === "names_this" ? "names"
    : ["differs", "rank_differs", "names_other", "check_conflict"].includes(relation.comparator) ? "conflict" : "agree";
const ruleWords: Record<LensRelationship["comparator"], string> = {
  equal: "Source year matches the candidate's dated property", differs: "Source year differs from the candidate's dated property", same_name: "The name matches exactly",
  rank_match: "Taxon rank matches the column header", rank_differs: "Taxon rank differs from the column header",
  names_this: "The retrieved fact names this candidate", names_other: "The retrieved fact names another entity",
  check_match: "Recorded check matches", check_conflict: "Recorded check conflicts",
  reading: "AI interpretation only; no rule verifies this pair",
};
const challengeReasons: { reason: EvidenceChallenge["reason"]; label: string }[] = [
  { reason: "misread_source", label: "Source misread" },
  { reason: "irrelevant_relationship", label: "Not relevant" },
  { reason: "different_evidence", label: "Other evidence" },
];
const wikidata = (id: string) => `https://www.wikidata.org/wiki/${id}`;
const short = (text: string) => text.split(/[,(;]/)[0].trim();
const overlapTerms = (value: string) => new Set(value.toLowerCase().match(/[a-z]{5,}/g)?.map(word => word.replace(/(?:ers?|ing|ed|s)$/, ""))
  .filter(word => !["americ", "canada", "quebec", "france", "compani", "former", "state", "nation", "district", "league", "season", "football", "japan", "japanese", "second", "level", "association"].includes(word)) ?? []);

/** Seconds since the investigation started: real elapsed time, not invented backend progress. */
function useElapsed(running: boolean) {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    if (!running) return;
    const started = Date.now();
    setSeconds(0);
    const timer = window.setInterval(() => setSeconds(Math.floor((Date.now() - started) / 1000)), 1000);
    return () => window.clearInterval(timer);
  }, [running]);
  return seconds;
}

/**
 * View 3's evidence comparison: a compact categorical matrix. Rows are the same 2-3 evidence
 * dimensions (findings merged by source cell and named by what they compare); columns are the two
 * open interpretations under short names; each cell is one of four glyphs: agrees, contradicts,
 * no evidence, AI reading. A cell opens the source-to-Wikidata relation; one sentence sums up.
 * It renders at once from the recorded checks and takes the AI's validated findings when they arrive.
 */
export function AiEvidenceDetective({ item, candidates, inspectedId, onInspect, onFocus, onSourceFocus, highlightedCandidateIds = [], linkedCells, onHypothesis }: Props) {
  const [chosenId, setChosenId] = useState<string | null>(null);
  const [challenging, setChallenging] = useState(false);
  const [challenge, setChallenge] = useState<EvidenceChallenge | null>(null);
  const [selection, setSelection] = useState<Selection>(null);
  const [disputed, setDisputed] = useState<Set<string>>(new Set());
  const [compareWith, setCompareWith] = useState<string | null>(null);
  const { data, isFetching, isError, refetch } = useEvidenceQuestions(item, candidates, challenge, linkedCells);
  const questions = data?.questions ?? [];
  const active = questions.find(question => question.id === chosenId) ?? questions[0];
  const baseline = useMemo(() => baselineWorkspace(item, candidates), [item, candidates]);
  const aiWorkspace = active?.workspace ?? null;
  // The hypothesis travels to View 4 only as a clue to test; it decides nothing here.
  const hypothesisKey = JSON.stringify(active?.boundary_hypothesis ?? null);
  useEffect(() => { onHypothesis?.(active?.boundary_hypothesis ?? null); }, [hypothesisKey]); // eslint-disable-line react-hooks/exhaustive-deps
  // Until (or unless) the AI answers, the same fork shows the recorded checks.
  const workspace = aiWorkspace ? withRecordedChecks(aiWorkspace, baseline) : baseline;
  const phase: Phase = aiWorkspace ? "ready" : isFetching ? "investigating" : isError || data?.mode === "unavailable" ? "failed" : data ? "abstained" : "waiting";
  const searching = phase === "waiting" || phase === "investigating";
  const elapsed = useElapsed(phase === "investigating");

  const found = new Map((active?.found_candidates ?? []).map(facts => [facts.id, {
    entity_id: facts.id, uri: `http://www.wikidata.org/entity/${facts.id}`, label: facts.label, description: facts.description,
    aliases: [], types: [], evidence: {}, kg_source: "Wikidata (found by lookup)", isCurrent: false } satisfies PartitionCandidate]));
  const candidateOf = (id: string) => candidates.find(candidate => candidateKey(candidate) === id) ?? found.get(id);
  const effects = workspace.candidate_effect;
  const relations = workspace.relationships ?? [];
  const isExcluded = (effect: Effect) => effect.group === "ruled_out" && !disputed.has(effect.candidate_id);
  const excluded = effects.filter(isExcluded);
  const excludedIds = new Set(excluded.map(effect => effect.candidate_id));
  const statusesOf = (id: string) => relations.flatMap(relation => relation.members.filter(member => member.candidate_id === id).map(member => member.status));
  // Interpretations the evidence speaks to come first; a supported fact pair is not a verdict.
  const rank = (effect: Effect) => { const statuses = statusesOf(effect.candidate_id); return aiWorkspace?.assessment?.favored_candidate_id === effect.candidate_id ? -1 : statuses.includes("supported") ? 0 : statuses.length ? 1 : effect.current ? 2 : 3; };
  // Before the investigation returns, prefer a second interpretation whose description shares
  // specific vocabulary with the current link. This orders stored candidates; it proves nothing.
  const currentRecord = candidates.find(candidate => candidate.isCurrent);
  const currentTerms = overlapTerms(`${currentRecord?.label ?? ""} ${currentRecord?.description ?? ""}`);
  const relevance = (effect: Effect) => {
    if (aiWorkspace || effect.current || !currentRecord) return 0;
    const description = candidateOf(effect.candidate_id)?.description ?? "";
    return [...overlapTerms(description)].filter(term => currentTerms.has(term)).length;
  };
  const remaining = effects.filter(effect => !isExcluded(effect)).map((effect, index) => ({ effect, index }))
    .sort((a, b) => Number(b.effect.current) - Number(a.effect.current)
      || rank(a.effect) - rank(b.effect) || relevance(b.effect) - relevance(a.effect) || a.index - b.index).map(({ effect }) => effect);

  // The two unresolved interpretations (the reviewer can swap the second).
  const picked = compareWith ? remaining.find(effect => effect.candidate_id === compareWith) : undefined;
  const lead = picked && remaining[0]?.candidate_id === picked.candidate_id ? remaining[1] : remaining[0];
  const second = picked ?? remaining.find(effect => effect.candidate_id !== lead?.candidate_id);
  const branches = [lead, second].filter((effect, index, all): effect is Effect => Boolean(effect) && all.findIndex(other => other?.candidate_id === effect?.candidate_id) === index);
  const branchIds = new Set(branches.map(effect => effect.candidate_id));

  // Findings: relationships merged by the source cell they start from, so a recorded name check and
  // the AI's name comparison of the same cell are one finding.
  const rowValues = Array.isArray(item.row_context.values) ? item.row_context.values.map(value => String(value ?? "").trim().toLowerCase()) : [];
  // A recorded check without a column compares the row cell that holds its value.
  const columnOf = (end: LensRelationship["left"]) => end.column ?? (end.source === "existing_check" && end.value ? rowValues.indexOf(end.value.trim().toLowerCase()) : -1);
  const findingMap = new Map<string, Finding>();
  for (const relation of relations) {
    const column = columnOf(relation.left);
    const key = column !== null && column >= 0 ? `col:${column}` : `${relation.left.source}:${relation.left.label}:${relation.left.value}`;
    const finding = findingMap.get(key) ?? { key, label: column !== null && column >= 0 ? headerOf(item, column) : relation.left.label,
      value: relation.left.value, column: column !== null && column >= 0 ? column : null, source: relation.left.source, relations: [] };
    if (relation.left.source === "row_cell" && relation.left.value) finding.value = relation.left.value;
    finding.relations.push(relation);
    findingMap.set(key, finding);
  }
  const findings = [...findingMap.values()];
  const verdict = (finding: Finding, ids: Set<string>) => {
    const hits = finding.relations.flatMap(relation => relation.members.filter(member => ids.has(member.candidate_id)).map(member => ({ relation, member })));
    // A conflict outranks agreement; an AI reading never outranks a checked fact.
    const tone = hits.reduce<Tone>((best, hit) => (priority.indexOf(toneOf(hit.relation)) < priority.indexOf(best) ? toneOf(hit.relation) : best), "missing");
    return { tone, hits };
  };
  const toneFor = (finding: Finding, effect: Effect) => verdict(finding, new Set([effect.candidate_id]));
  const isReading = (finding: Finding) => finding.relations.every(relation => relation.comparator === "reading");
  const readingOf = (finding: Finding, effect: Effect) => toneFor(finding, effect).hits.find(hit => toneOf(hit.relation) === "reading")?.member.value ?? "";
  // A finding discriminates when its status differs between the branches, or when the AI reads them differently.
  const discriminates = (finding: Finding) => branches.length > 1
    ? new Set(branches.map(effect => toneFor(finding, effect).tone)).size > 1
      || (branches.every(effect => toneFor(finding, effect).tone === "reading") && new Set(branches.map(effect => readingOf(finding, effect))).size > 1)
    : branches.length === 1 && toneFor(finding, branches[0]).tone !== "missing";
  const shared = findings.filter(finding => !discriminates(finding) && branches.length > 1 && branches.every(effect => toneFor(finding, effect).tone !== "missing"));
  // Checked facts first, AI readings after; findings that do not tell the branches apart stay folded.
  const contrastWeight = (finding: Finding) => {
    const tones = branches.map(effect => toneFor(finding, effect).tone);
    if (tones.includes("conflict")) return 0;
    if (tones.includes("names")) return 1;
    if (tones.includes("agree")) return 2;
    return 3;
  };
  const contrast = findings.filter(discriminates).sort((a, b) => contrastWeight(a) - contrastWeight(b));
  const factContrast = contrast.filter(finding => !isReading(finding));
  const baselineQuestion = branches.length === 1 ? `Does this row refer to “${item.surface_value}”?`
    : `Which entity does “${item.surface_value}” refer to?`;
  // The source line names the cells behind the leading findings.
  const shown = contrast.slice(0, 3);

  // Excluded candidates stay in one summary row until the reviewer opens its details.

  const tagOf = (effect: Effect) => {
    const description = candidateOf(effect.candidate_id)?.description?.toLowerCase() ?? "";
    const kind = /australian.+broadcast|broadcast.+australia/.test(description) ? "Australian broadcaster"
      : /american.+(?:broadcast|television network)/.test(description) ? "US network"
      : /electoral district/.test(description) ? "district"
      : /commune/.test(description) ? "commune"
      : /car brand|vehicle brand/.test(description) ? "car brand"
      : /broadcast|television network/.test(description) ? "broadcaster"
      : /automotive company|motor company/.test(description) ? "company"
      : /(?:league|football) season|season of/.test(description) ? "season"
      : /association football|football league|sports league/.test(description) ? "league"
      : /family name|surname/.test(description) ? "surname"
      : short(description).split(/\s+/).slice(0, 2).join(" ");
    return effect.current ? `Current${kind ? ` · ${kind}` : ""}`
      : effect.group === "search_suggested" ? `Found${kind ? ` · ${kind}` : ""}` : kind || "Candidate";
  };
  const status = (effect: Effect) => excludedIds.has(effect.candidate_id) ? (effect.basis === "fact" ? "excluded by a checked fact" : "excluded by AI reading · open to question")
    : disputed.has(effect.candidate_id) ? "reinstated by you · not verified" : "not ruled out · not verified";

  const columnsOf = (effect: Effect) => [...new Set(relations.filter(relation => relation.members.some(member => member.candidate_id === effect.candidate_id))
    .flatMap(relation => relation.left.column !== null ? [relation.left.column] : []))];
  const targetHeader = headerOf(item, item.column_index);
  const proposed = aiWorkspace?.assessment;
  const assessmentRelation = relations.find(relation => proposed?.relation_ids.includes(relation.id));
  const favored = proposed?.outcome === "favors" && assessmentRelation && !disputed.size
    ? remaining.find(effect => effect.candidate_id === proposed.favored_candidate_id) : undefined;
  // These are AI outcomes only after a validated workspace arrives. Pending, unavailable and
  // abstained results still show recorded checks, but cannot be called "insufficient evidence".
  const outcome = phase !== "ready" ? phase : favored ? "favors"
    : proposed?.outcome === "competing" || (proposed?.outcome === "favors" && disputed.size > 0) || (!proposed && contrast.length > 0)
      ? "competing" : "insufficient";
  const assessmentFinding = assessmentRelation ? findings.find(finding => finding.relations.some(relation => relation.id === assessmentRelation.id)) : undefined;
  const assumption = active && proposed?.assumption ? proposed.assumption : "";

  // Root: the mention and the context cells the shown findings rest on.
  const cited = shown.flatMap(finding => finding.column !== null && finding.column !== item.column_index ? [finding.column] : []);
  const context = contextCells(item, cited);

  const selectFinding = (finding: Finding, effect: Effect | null) => {
    setSelection({ kind: "finding", key: finding.key, candidate: effect?.candidate_id ?? null });
    const hits = effect ? toneFor(finding, effect).hits : finding.relations.flatMap(relation => relation.members.map(member => ({ relation, member })));
    onFocus(finding.column !== null ? [finding.column] : [item.column_index], hits.map(hit => hit.member.candidate_id).concat(effect && !hits.length ? [effect.candidate_id] : []));
  };
  const selectBranch = (effect: Effect) => {
    setSelection({ kind: "candidate", id: effect.candidate_id });
    const candidate = candidateOf(effect.candidate_id);
    if (candidate && !effect.current && !isExcluded(effect)) onInspect(candidate);
    onFocus([...columnsOf(effect), item.column_index], [effect.candidate_id]);
  };
  const compare = (effect: Effect) => { setCompareWith(effect.candidate_id); selectBranch(effect); };
  const dispute = (reason: EvidenceChallenge["reason"]) => {
    if (!active) return;
    setChallenge({ reason, previous_headline: active.headline, previous_relation: active.relation, previous_columns: active.source_indices });
    setChosenId(null); setChallenging(false); setSelection(null); setDisputed(new Set()); setCompareWith(null); onFocus([], []);
  };
  const toggleDisputed = (id: string) => setDisputed(previous => { const updated = new Set(previous); if (updated.has(id)) updated.delete(id); else updated.add(id); return updated; });
  const choose = (question: EvidenceQuestion) => { setChosenId(question.id); setCompareWith(null); onFocus([...new Set([...question.source_indices, item.column_index])], question.candidate_ids); };

  const shortFinding = (finding: Finding, tone: Tone) => `${dimensionName(finding)} · ${tone === "missing" ? "no evidence" : tone === "conflict" ? "contradicts" : tone === "reading" ? "AI reading" : "agrees"}`;
  // Evidence dimensions: the same 2-3 findings for both candidates, named by what they compare.
  const DATING = /point in time|start time|end time|publication date|inception|date/i;
  const dimensionName = (finding: Finding) => {
    const comparators = finding.relations.map(relation => relation.comparator);
    if (finding.column === item.column_index || comparators.includes("same_name")) return "Name";
    if (comparators.some(comparator => comparator === "rank_match" || comparator === "rank_differs")) return "Taxon rank";
    const retrieved = finding.relations.find(relation => (relation.right.source === "wikidata" || relation.right.source === "related_entity") && !/^(label|description|instance of|aliases?)$/i.test(relation.right.label));
    if (retrieved) return DATING.test(retrieved.right.label) ? `${finding.label} year` : retrieved.right.label.replace(/^./, letter => letter.toUpperCase());
    return finding.label.replace(/\s+check$/i, "");
  };
  const dimensions = [...contrast, ...shared, ...findings.filter(finding => !contrast.includes(finding) && !shared.includes(finding)
    && branches.some(effect => toneFor(finding, effect).tone !== "missing"))].slice(0, 3);
  // Four states, one glyph each. "Names it" is verified agreement too.
  const stateOf = (finding: Finding, effect: Effect): Tone => { const tone = toneFor(finding, effect).tone; return tone === "names" ? "agree" : tone; };
  const glyph: Record<Exclude<Tone, "names">, { label: string; icon: ReactNode }> = {
    agree: { label: "Agrees", icon: <Check size={15} strokeWidth={2.6} /> },
    conflict: { label: "Contradicts", icon: <X size={15} strokeWidth={2.6} /> },
    missing: { label: "No evidence", icon: <CircleDashed size={14} /> },
    reading: { label: "AI reading", icon: <Sparkles size={14} /> },
  };
  const statesShown = new Set(dimensions.flatMap(finding => branches.map(effect => stateOf(finding, effect))));
  const cellButton = (finding: Finding, effect: Effect) => {
    const state = stateOf(finding, effect) as Exclude<Tone, "names">;
    const selected = selection?.kind === "finding" && selection.key === finding.key && selection.candidate === effect.candidate_id;
    return <button type="button" className="ev-cell" data-state={state} data-active={selected} onClick={() => selectFinding(finding, effect)}
      aria-label={`${dimensionName(finding)} → ${effect.label}: ${glyph[state].label}`} title={`${dimensionName(finding)} · ${glyph[state].label}`}>{glyph[state].icon}</button>;
  };
  // Short column names, as in "American ABC" / "Australian ABC"; the full record is in the tooltip and detail.
  const kindOf = (effect: Effect) => tagOf(effect).replace(/^(Current|Found)( · )?/, "").replace(/^Candidate$/, "");
  const shortName = (effect: Effect) => {
    const label = effect.label;
    const twin = branches.some(other => other.candidate_id !== effect.candidate_id && (other.label === label || other.label.startsWith(`${label} `)));
    if (!twin && label.length <= 18) return label;
    const description = (candidateOf(effect.candidate_id)?.description ?? "").toLowerCase();
    const nation = description.match(/\b(american|australian|canadian|japanese|french|british)\b/)?.[1]
      ?? ({ australia: "australian", "united states": "american", canada: "canadian", japan: "japanese", france: "french" } as Record<string, string>)[Object.keys({ australia: 1, "united states": 1, canada: 1, japan: 1, france: 1 }).find(country => description.includes(country)) ?? ""];
    if (nation && label.length > 18) return `${nation[0].toUpperCase()}${nation.slice(1)} ${item.surface_value}`;
    const year = label.match(/\b(?:1[5-9]|20)\d{2}\b/)?.[0];
    const kind = kindOf(effect);
    if (year) return `${year} ${kind || "edition"}`;
    if (kind && `${label} ${kind}`.length <= 24) return `${label} ${kind}`;
    return kind ? `${kind[0].toUpperCase()}${kind.slice(1)}` : label;
  };
  const candidateHead = (effect: Effect) => <button type="button" className="ev-candidate" data-active={(selectedCandidate?.candidate_id ?? inspectedId) === effect.candidate_id}
    data-cited={highlightedCandidateIds.includes(effect.candidate_id) || undefined} onClick={() => selectBranch(effect)} aria-label={`${effect.label}, ${status(effect)}`}
    title={`${effect.label}${candidateOf(effect.candidate_id)?.description ? ` · ${candidateOf(effect.candidate_id)?.description}` : ""}${effect.current ? " · current link" : ""}`}>
    {shortName(effect)}{favored?.candidate_id === effect.candidate_id && <Sparkles className="ev-favored" size={12} aria-label="Better supported by this AI assessment" />}
  </button>;
  const dimensionHead = (finding: Finding) => <button type="button" className="ev-dimension" data-reading={isReading(finding)} onClick={() => selectFinding(finding, null)}
    title={`${finding.label} ${finding.value}`}>{dimensionName(finding)}</button>;
  // One short synthesis sentence; the assessment's own evidence links to its exact relation.
  const synthesis = !active && candidates.length === 1 ? `One stored candidate; still unverified.${searching ? " Checking for alternatives." : ""}`
    : searching ? "Recorded checks shown while the AI investigates."
    : phase === "failed" ? "Recorded checks shown."
    : phase === "abstained" ? `${challenge ? "No different grounded AI question" : "No grounded AI question"}; recorded checks shown.`
    : remaining.length === 0 ? "No candidate remains; try Search."
    : remaining.length === 1 ? "One candidate remains; still unverified."
    : factContrast.length ? "Competing interpretations; neither is verified."
    : contrast.length ? "Only an AI reading separates them."
    : "No checked evidence separates them.";

  const selectedFinding = selection?.kind === "finding" ? findingMap.get(selection.key) : undefined;
  const selectedFor = selection?.kind === "finding" && selection.candidate ? effects.find(effect => effect.candidate_id === selection.candidate) : undefined;
  const selectedCandidate = selection?.kind === "candidate" ? effects.find(effect => effect.candidate_id === selection.id) : undefined;

  return <section className="investigation contrast" data-testid="ai-evidence-detective" aria-label="Evidence comparison" data-mode={data?.mode} data-phase={phase}>
    {(searching || phase === "failed") && <div className="inv-mode">
      <span className="inv-status" data-phase={phase} role="status">
        {searching ? <><i className="inv-spinner" aria-hidden="true" />Investigating{phase === "investigating" && elapsed > 0 ? ` · ${elapsed}s` : ""}</>
          : data?.unavailable_reason === "policy" || data?.unavailable_reason === "not_configured"
            // Intentionally off: a quiet note, not an error with a Retry that cannot succeed.
            ? <span data-testid="ai-off-note" className="font-normal text-slate-500">{data.unavailable_reason === "policy" ? "AI assistant off for this source (not sent to a provider)" : "AI assistant not configured"}</span>
            : <>AI unavailable<button type="button" onClick={() => void refetch()}><RefreshCw size={13} />Retry</button></>}
      </span>
    </div>}
    {challenge && <div className="inv-revised">Revised after your challenge <button type="button" onClick={() => { setChallenge(null); setChosenId(null); setSelection(null); onFocus([], []); }}>Back to original</button></div>}
    {/* The icon is the speaker; the bubble tail points back to it. */}
    <div className="inv-question" data-ai={Boolean(active)} role="group" aria-label={active ? "AI investigative question" : "Review question"}>
      {active ? <BotMessageSquare size={17} className="inv-bot" aria-label="AI-drafted question" />
        : <CircleHelp size={17} className="inv-bot" aria-label="Question based on recorded checks" />}
      <div className="inv-question-bubble">
        {active ? <>
          <button type="button" className="inv-headline" onClick={() => choose(active)} title={active.why}>{workspace.summary_status.headline}</button>
          {questions.length > 1 && <span className="inv-alts" role="group" aria-label="Investigative questions">{questions.map((question, index) => <button key={question.id} type="button" aria-label={`Question ${index + 1}`} aria-pressed={active?.id === question.id} title={question.headline} onClick={() => choose(question)}>{index + 1}</button>)}</span>}
        </> : <p className="inv-headline" data-baseline="true">{baselineQuestion}</p>}
      </div>
    </div>

    {/* Source, in one line. */}
    <p className="ev-source" aria-label="Source context">
      <span>Source:</span>
      <button type="button" onClick={() => onSourceFocus?.([item.column_index])}>{item.surface_value} · {targetHeader}</button>
      {context.slice(0, 1).map(cell => <button key={cell.index} type="button" onClick={() => onSourceFocus?.([cell.index])} title={`${cell.header}: ${cell.value}`}>· {cell.header}: {cell.value}</button>)}
    </p>

    {branches.length === 0 ? <p className="fork-empty">No candidate is stored for this cell{searching ? `; searching for entities named “${item.surface_value}”` : ""}.</p>
      : <table className="ev-matrix" aria-label="Competing interpretations">
        <thead><tr><th scope="col" className="ev-corner">Evidence</th>{branches.map(effect => <th scope="col" key={effect.candidate_id}>{candidateHead(effect)}</th>)}</tr></thead>
        <tbody>{dimensions.map(finding => <tr key={finding.key}><th scope="row">{dimensionHead(finding)}</th>{branches.map(effect => <td key={effect.candidate_id}>{cellButton(finding, effect)}</td>)}</tr>)}
          {dimensions.length === 0 && <tr><td colSpan={branches.length + 1} className="ev-none">No evidence relates them yet.</td></tr>}</tbody>
      </table>}
    {dimensions.length > 0 && <div className="ev-legend" aria-hidden="true"><span className="ev-legend-title">Key</span>{(["agree", "conflict", "missing", "reading"] as const).filter(state => statesShown.has(state)).map(state => <span key={state} data-state={state}>{glyph[state].icon}{glyph[state].label}</span>)}</div>}

    <div className="ev-synthesis" data-outcome={outcome} aria-label={phase === "ready" ? "AI assessment" : "Evidence status"} aria-live="polite">
      {searching ? <LoaderCircle size={15} className="fork-open-icon-loading" aria-hidden="true" /> : <Sparkles size={15} aria-hidden="true" />}
      {outcome === "favors" && favored ? <div className="ev-synthesis-copy">
        <strong>Evidence favors {shortName(favored)}</strong>
        {assessmentFinding && <span>Based on <button type="button" className="ev-synthesis-link" onClick={() => selectFinding(assessmentFinding, favored)}>{dimensionName(assessmentFinding).toLowerCase()}</button></span>}
        {assumption && <small>Assumption · {assumption}</small>}
      </div> : <p>{synthesis}</p>}
    </div>

    {(excluded.length > 0 || disputed.size > 0 || active) && <div className="ev-footer">
      {challenging
        ? <span className="inv-challenge-menu" role="group" aria-label="Question this check"><span className="inv-challenge-claim" title="The interpretation this assessment depends on">{workspace.challengeable_claim}</span>{challengeReasons.map(entry => <button key={entry.reason} type="button" onClick={() => dispute(entry.reason)}>{entry.label}</button>)}<button type="button" className="inv-challenge-cancel" aria-label="Cancel" onClick={() => setChallenging(false)}><X size={13} /></button></span>
        : <>
          {excluded.length > 0 && <button type="button" className="ev-excluded" onClick={() => setSelection({ kind: "excluded" })} aria-label={`${excluded.length} excluded candidates`}>{excluded.length} excluded</button>}
          {disputed.size > 0 && <button type="button" className="ev-excluded" onClick={() => setDisputed(new Set())}><Undo2 size={12} />Undo reinstatements</button>}
          {active && <Tooltip arrow describeChild title={`Claim: ${workspace.challengeable_claim}`}><button type="button" className="inv-challenge-open" onClick={() => setChallenging(true)}><MessageSquareText size={14} />Question this check</button></Tooltip>}
        </>}
    </div>}

    {/* One detail view: exact properties, QIDs, provenance and the comparison rule. */}
    {selection && <div className="lens-detail" aria-live="polite">
      <button type="button" className="lens-detail-close" aria-label="Close details" onClick={() => setSelection(null)}><X size={14} /></button>
      {selectedCandidate && (() => { const effect = selectedCandidate; const record = candidateOf(effect.candidate_id); return <>
        <p className="lens-detail-head"><i className="lens-mark" data-kind={excludedIds.has(effect.candidate_id) ? (effect.basis === "fact" ? "fact" : "ai") : "open"} aria-hidden="true" /><strong>{effect.label}</strong><span>{status(effect)}</span></p>
        {record?.description && <p className="lens-detail-text">{record.description}</p>}
        {(effect.rule || (effect.reason && effect.reason !== "Recorded checks only")) && <p className="lens-detail-rule">{effect.basis === "fact" && effect.rule ? effect.rule : effect.reason}</p>}
        <p className="lens-detail-source"><a href={wikidata(effect.candidate_id)} target="_blank" rel="noreferrer">{effect.candidate_id}<ExternalLink size={11} /></a> · {record?.kg_source || "source unknown"}{record?.types?.length ? ` · ${record.types.slice(0, 3).join(", ")}` : ""}</p>
        {findings.filter(finding => toneFor(finding, effect).tone !== "missing").slice(0, 4).length > 0 && <div className="lens-detail-candidate-evidence" aria-label={`Evidence for ${effect.label}`}>
          {findings.filter(finding => toneFor(finding, effect).tone !== "missing").slice(0, 4).map(finding => { const tone = toneFor(finding, effect).tone; return <button key={finding.key} type="button" data-tone={tone} onClick={() => selectFinding(finding, effect)}>{toneView[tone].icon}<span>{shortFinding(finding, tone)}</span><ChevronRight size={12} /></button>; })}
        </div>}
        {(effect.group === "ruled_out" || (!branchIds.has(effect.candidate_id) && !excludedIds.has(effect.candidate_id))) && <div className="lens-detail-actions">
          {effect.group === "ruled_out" && <button type="button" onClick={() => toggleDisputed(effect.candidate_id)}>{disputed.has(effect.candidate_id) ? <><Undo2 size={13} />Restore the exclusion</> : <><MessageSquareText size={13} />Dispute this exclusion</>}</button>}
          {!branchIds.has(effect.candidate_id) && !excludedIds.has(effect.candidate_id) && <button type="button" onClick={() => compare(effect)}>Compare this one</button>}
        </div>}
      </>; })()}
      {selection.kind === "excluded" && <>
        <p className="lens-detail-head"><i className="lens-mark" data-kind="fact" aria-hidden="true" /><strong>{excluded.length} excluded</strong><span>each open to dispute</span></p>
        <ul className="lens-detail-list">{excluded.map(effect => <li key={effect.candidate_id}><button type="button" onClick={() => setSelection({ kind: "candidate", id: effect.candidate_id })}>
          <i className="lens-mark" data-kind={effect.basis === "fact" ? "fact" : "ai"} aria-hidden="true" /><strong>{effect.label}</strong><span>{effect.basis === "fact" ? effect.rule || effect.reason : effect.reason}</span>
        </button></li>)}</ul>
      </>}
      {selectedFinding && <>
        <p className="lens-detail-head"><strong>{selectedFinding.label} {selectedFinding.value}</strong>
          <span>{selectedFinding.column !== null ? "this row" : selectedFinding.source === "existing_check" ? "recorded check" : "adjacent rows"}{selectedFor ? ` → ${selectedFor.label}` : ""}</span></p>
        {selectedFinding.relations.map(relation => {
          const members = relation.members.filter(member => !selectedFor || member.candidate_id === selectedFor.candidate_id);
          if (!members.length) return null;
          const via = relation.left.source === "existing_check" ? "recorded check" : relation.right.source === "wikidata" ? "Wikidata, retrieved live" : relation.right.source === "candidate_record" ? "stored candidate record" : relation.right.source === "related_entity" ? "related entity, retrieved live" : "";
          return <div key={relation.id} className="lens-detail-relation" data-tone={toneOf(relation)}>
            <p className="lens-detail-rule">{toneView[toneOf(relation)].icon}{ruleWords[relation.comparator]}{via && <span className="lens-detail-via">· {via}</span>}
              {relation.right.entity_id ? <a href={wikidata(relation.right.entity_id)} target="_blank" rel="noreferrer">{relation.right.entity_label} {relation.right.entity_id}<ExternalLink size={11} /></a> : null}</p>
            <dl>{members.map(member => <div key={member.candidate_id}><dt>{member.label}</dt><dd><span>{relation.right.label}</span> {member.value}</dd>
              <a href={wikidata(member.candidate_id)} target="_blank" rel="noreferrer">{member.candidate_id}<ExternalLink size={11} /></a></div>)}</dl>
          </div>;
        })}
        {selectedFor && toneFor(selectedFinding, selectedFor).tone === "missing" && <><p className="lens-detail-rule">No retrieved or recorded fact relates {selectedFor.label} to {selectedFinding.label}. Unknown: not agreement, not a contradiction.</p><p className="lens-detail-source">Candidate: <a href={wikidata(selectedFor.candidate_id)} target="_blank" rel="noreferrer">{selectedFor.candidate_id}<ExternalLink size={11} /></a> · {candidateOf(selectedFor.candidate_id)?.kg_source || "source unknown"}</p></>}
      </>}
    </div>}
  </section>;
}
