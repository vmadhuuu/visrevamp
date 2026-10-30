/** View 3 Enquiry Lens: evidence questions, relationships and challenges. */
import type { BoundaryHypothesis } from "./workspace";

export type EvidenceQuestion = {
  id: string;
  /** The whole question in a few words, e.g. "Which network aired it?". */
  headline: string;
  why: string;
  /** existing_evidence: answerable from this table; missing_context: absent from the row; external_relationship: needs a sourced record. */
  kind: "existing_evidence" | "missing_context" | "external_relationship";
  /** Observed row cells, each with what it records (relevance, not mere presence). */
  source_facts: { column: number; relevance: string }[];
  source_indices: number[];
  /** The proposed, unverified relationship: from relation_subject's cell to the candidates. */
  relation: string;
  relation_subject: number;
  /** Candidates the answer would tell apart. */
  candidate_ids: string[];
  /** Recorded candidate metadata that bears on the question; may be empty. */
  candidate_clues: { candidate_id: string; field: "label" | "description" | "types" | "aliases"; quote: string }[];
  /** What the row lacks (missing_context only). */
  missing_information: string | null;
  inspection: { kind: "remaining_candidates" | "row_cells" | "table_column" | "neighbor_rows" | "external_record" | "source_provenance"; target: string };
  /** ready_to_decide: the cited evidence narrowed the candidates; in_table / needs_lookup: where to look next. */
  verification: "ready_to_decide" | "in_table" | "needs_lookup";
  /** Validated assessments; a candidate without one is unresolved. */
  findings?: { candidate_id: string; status: "supported" | "contradicted" | "unresolved"; reason: string; evidence: EvidenceRef[] }[];
  /** Categorical rule over the findings, never a model score. */
  sufficiency?: "distinguishes" | "narrows" | "not_distinguished" | "none_fits";
  /** The one lookup that ran, and what the reassessment changed. */
  investigation?: { kind: "related_entity" | "missing_entity"; column: number | null; queries: string[]; why: string; status: "found" | "no_results" | "unavailable"; retrieved: string[] } | null;
  workspace?: LensWorkspace | null;
  challengeable_claim?: string;
  /** A row cell of this case whose value separated the candidates; a local clue View 4 can test, never a rule. */
  boundary_hypothesis?: BoundaryHypothesis | null;
  changes?: { candidate_id: string; before: "supported" | "contradicted" | "unresolved"; after: "supported" | "contradicted" | "unresolved"; reason: string }[];
  /** Computed on the server from validated findings (never by the model). */
  remaining_candidate_ids?: string[];
  /** Entities found by a live Wikidata search that are not among the listed candidates. */
  found_candidates?: EntityFacts[];
  /** Retrieved facts about entities named in row cells, matched by search. */
  related_facts?: { column: number; facts: EntityFacts }[];
};

/** The assessment reorganised by the server for the lens, from validated findings only. */
export type LensWorkspace = {
  summary_status: { headline: string; sufficiency: "distinguishes" | "narrows" | "not_distinguished" | "none_fits"; remaining: number; total: number;
    excluded_by_fact: number; excluded_by_interpretation: number;
    /** How far the candidates were narrowed; a candidate left is not ruled out, never verified. */
    readiness: "narrowed_to_one" | "narrowed" | "not_narrowed" | "none_left"; records: number; lookups: number };
  evidence_used: { id: string; kind: "row_fact" | "table_clue" | "retrieved_fact" | "gap"; label: string; value: string; detail: string; columns: number[]; entity_id?: string | null }[];
  candidate_effect: { candidate_id: string; label: string; group: "plausible" | "ruled_out" | "search_suggested"; status: "supported" | "contradicted" | "unresolved";
    chip: string; reason: string; evidence_ids: string[]; before: "supported" | "contradicted" | "unresolved" | null; current: boolean;
    /** fact: rests on a checked comparison (shown as rule); interpretation: rests on the AI's reading. */
    basis: "fact" | "interpretation" | "none"; rule: string; relation_ids?: string[] }[];
  next_step: { kind: "compare_remaining" | "inspect_column" | "inspect_cells" | "outside_lookup" | "search"; label: string; columns: number[] };
  challengeable_claim: string;
  /** Grounded relationships: a cited table fact compared with a cited candidate fact by an explicit rule. */
  relationships?: LensRelationship[];
  /** Server categorization of validated AI findings; never authorizes a correction. */
  assessment?: { outcome: "favors" | "competing" | "insufficient"; favored_candidate_id: string | null; relation_ids: string[]; assumption: string } | null;
};

export type LensRelationEnd = { source: "row_cell" | "neighbor_rows" | "candidate_record" | "wikidata" | "related_entity" | "existing_check"; label: string; value: string; column: number | null; entity_id: string | null; entity_label: string };
export type LensRelationship = {
  id: string;
  comparator: "equal" | "differs" | "same_name" | "rank_match" | "rank_differs" | "names_this" | "names_other" | "check_match" | "check_conflict" | "reading";
  left: LensRelationEnd;
  right: LensRelationEnd;
  members: { candidate_id: string; label: string; value: string; status: "supported" | "contradicted" | "unresolved" }[];
};

/** Existing View 1 assignments for this review population; counts are observations, not labels. */
export type LinkedCellContext = { total_count: number; observed_count: number; current_links: Array<{ id: string; label: string; count: number }> };

export type EntityFacts = { id: string; label: string; description: string; properties: Record<string, string[]>; source: string };
export type EvidenceRef = { source: "row_cell" | "neighbor_rows" | "candidate_record" | "wikidata" | "related_entity" | "existing_check"; column: number | null; candidate_id: string | null; property: string | null; value: string };

export type EvidenceChallenge = {
  reason: "misread_source" | "irrelevant_relationship" | "different_evidence";
  previous_headline: string;
  previous_relation: string;
  previous_columns: number[];
};

export type EvidenceQuestionResponse = {
  annotation_id: string;
  evidence_version: string;
  mode: "ai" | "abstained" | "unavailable";
  /** policy: this source is never sent to a provider; not_configured: no provider set up; failed: retry may help. */
  unavailable_reason?: "policy" | "not_configured" | "failed" | null;
  questions: EvidenceQuestion[];
  rejected: number;
  regenerated?: boolean;
  rejection_reasons?: string[];
  lookup?: "done" | "unavailable" | "not_needed";
  searched?: string | null;
  candidate_facts?: Record<string, EntityFacts>;
};
