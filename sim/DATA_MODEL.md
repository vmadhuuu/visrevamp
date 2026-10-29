# MAmmoTab25 simulation data model (Phase 0)

This inventory was measured from the checked-in/local artifacts on 2026-09-15. The simulation
population named `mammotab25` in the requested harness is the official SemTab 2025 evaluation
subset, not the much larger normalized MAmmoTab corpus. The subset has 84,907 CEA targets in 826
targeted tables (870 physical tables are present). The full corpus has 41,921,484 CEA targets and
838,930 tables and is not the population described below.

## Annotation

The canonical initial annotations are the 84,907 rows of
`backend/data/mammotab25/external_baselines/adfr_grasp_published/evaluation/targets.parquet`.
Their stable key is `target_id: string`; coordinates are `table_id: string`, `row_index: int64`,
and `column_index: int64`. Mention/context fields are `raw_value: string`,
`normalized_value: string`, `normalized_header: string`, `row_context: string`, and
`schema_context: string`. Prediction fields are `status: string`, `predicted_entity_uri: string`,
`predicted_entity_label: string`, `kg_source: string`, `model_confidence: int32/null`,
`uncertainty: int32/null`, `requires_review: bool`, `model_identifier: string`,
`annotation_source: string`, `candidate_list: string` (JSON), `group_id: string`,
`group_size: int64`, `context_homogeneity: double`, `prediction_agreement: double`, and
`safe_to_propagate: bool`. Evaluation-only fields are `official_label: string`,
`accepted_uris: list<string>`, `label_state: string`, and `correct: bool`; the file also carries
the exact `luna_predicted_entity_uri`, `luna_predicted_entity_label`, `luna_status`,
`luna_annotation_source`, `luna_propagation_status`, `luna_correct`, and `system_disagreement`
fields. The remaining provenance/accounting fields are preserved in the Parquet schema but are
not simulation signals.

Counts: 84,907 unique targets, 29,770 distinct predicted entity URIs, 64,272 initially correct
and 20,635 initially incorrect. GRASP predicts explicit `NIL` for 10,687 targets. All 84,907
GRASP `model_confidence` and `uncertainty` values are missing and every GRASP `candidate_list` is
`[]`. Eight normalized mentions are blank and 4,938 row-context strings are blank (none of these
columns is SQL/Arrow null). The published source has no missing predictions or coordinates.

The application also defines a SQLAlchemy `annotations` table (`Annotation` in
`backend/app/db/models.py`) for ordinary table runs, but the 84,907-row GRASP corpus is loaded
directly from Parquet by `CorpusStore`; it is not duplicated into that SQL table. Corpus run
metadata and append-preserving corrections live in SQL as `corpus_annotation_runs` and
`corpus_corrections`.

## Candidate

The published GRASP file contains no candidates. Target-aligned cached candidates are instead in
the `candidate_list: string` JSON field of
`backend/data/mammotab25/annotation_runs/mcr-b430012d-fe99-4c24-90ab-44fc9a38e623/predictions/part-ranker.parquet`.
There are 393,828 candidate records attached to 84,907 targets: 71,127 targets have candidates,
13,780 have none, the range is 0--8, and the median is 6. Every candidate has
`uri: string`, `label: string`, `description: string`, `aliases: list<string>`,
`types: list<string>`, `kg_source: string`, `retrieval_score: float`,
`retrieval_method: string`, `ranker_score: float`, `semantic_similarity: float`, and
`ranker_signals: object`. Every `ranker_signals` object has float fields
`exact_label_or_alias`, `sequence_similarity`, `token_jaccard`, `retrieval_score`,
`lexical_ranker_score`, and `semantic_similarity`; none of these fields is absent or null in the
393,828 records.

The target-level derived signals in `analysis/grasp-verification-risk-v1/pattern_features.parquet`
are `surface_entity_similarity: double` (name fit), `predicted_context_agreement: double` and
`predicted_context_token_agreement: double` (row/schema-context fit),
`predicted_candidate_score: double`, `predicted_candidate_margin: double`,
`predicted_candidate_rank: int64`, and `heuristic_risk_score: double`. This file has one row per
GRASP context group (75,547), not one row per annotation. It reports 12,896 groups with zero
candidates, 26,568 with missing name fit, 26,554 with missing context fit, and 26,554 with the
predicted entity absent from candidates. `learned_risk_score` is complete but is label-trained
evaluation output and must not be treated as a stored observable confidence. GRASP confidence is
entirely unavailable. The alternate Luna/ranker prediction file has non-null
`model_confidence: double` on all targets, but only 27,061 are `predicted`; 57,846 are
`unresolved`. These scores belong to the alternate run, not GRASP.

There is also a shared SQL `kg_candidate_cache` keyed by `cache_key`, with
`normalized_query`, `context_hash`, `provider`, `candidates: JSON`, `status`, `error`, and
`cached_at`. It has no dataset or target foreign key, so it is not a complete reproducible join
for the simulation. The local SQLite database currently contains 36,784 cache rows (34,302
complete), across all datasets.

## Region

The only complete, target-aligned region-like artifact is
`external_baselines/adfr_grasp_published/groups.parquet`: 84,907 membership rows in 75,547
independently constructed context groups. Fields are `target_id: string`, `group_id: string`,
`group_size: int64`, `representative_target_id: string`, `is_representative: bool`,
`context_similarity: double`, `context_homogeneity: double`, `prediction_agreement: double`,
`safe_to_propagate: bool`, `safe_member_count: int64`, `excluded_member_count: int64`, and
`safety_reasons: string` (JSON list). There are 5,886 multi-member groups covering 15,246
annotations and 3,310 safe groups. No membership or similarity value is null. These groups bucket
by normalized mention, normalized header, and schema context and then cluster at a fixed 0.65
pairwise context-similarity threshold; `context_similarity` is mean similarity to other group
members, not similarity to an arbitrary repair seed.

The runtime UI model is separate: SQL `risk_regions` stores `id`, `dataset_id`, `name`,
`description`, `case_ids: JSON`, `risk_signals: JSON`, `related_region_ids: JSON`,
`metadata_json: JSON`, `semantic_map_points: JSON`, `created_at`, and `updated_at`.
`annotation_cases` stores the corresponding cases. Regions are generated label-blind on demand
from normalized-mention aggregations, restricted to 5--150 cases, and only the top review tasks
per situation are persisted. The local SQLite snapshot currently has 90 MAmmoTab region rows and
1,332 MAmmoTab case rows, including cached generations; these are a UI review queue, not a
partition of all 84,907 targets and therefore are not sufficient as the simulation corpus.

## Table

`benchmark/semtab-2025-round-1/tables.parquet` has 870 rows with exact fields
`table_id: string`, `display_name: string`, `row_count: int64`, `column_count: int32`, and
`target_count: int64`; no field is null. Of these, 826 tables contain the 84,907 CEA targets.
`rows.parquet` has 36,950 rows with `table_id: string`, `row_index: int64`,
`challenge_row_index: int64`, and `values: list<string>`. `columns.parquet` has 5,252 rows with
`table_id: string`, `column_index: int32`, and `display_name: string`. None of those fields is
null. The challenge CSV counts its header as row 0, while internal `row_index` is
`challenge_row_index - 1`.

For the full corpus, tables/columns/rows/targets are normalized to partitioned Parquet and exposed
through `backend/data/mammotab25/mammotab.duckdb`; SQL `datasets` stores the root and DuckDB
locations. SQL `semantic_tables`/`semantic_columns` are the application model, but the benchmark
subset loader reads its Parquet files directly.

## Mention

A mention is not persisted as its own entity. It is an annotation projection keyed by
`target_id`, with exact source fields `raw_value: string`, `normalized_value: string`,
`normalized_header: string`, `row_context: string`, and `schema_context: string` from
`benchmark/semtab-2025-round-1/targets.parquet`. There are 84,907 mention occurrences and 36,639
distinct `normalized_value` strings. All fields are non-null, but eight normalized strings and
4,938 row-context strings are blank. Normalization is case-folding plus the repository's surface
normalizer; regions/groups retain the occurrence IDs rather than assigning a separate mention ID.

## Gold coverage

Gold CEA labels live in
`benchmark/semtab-2025-round-1/ground_truth/cea.parquet`. They join one-to-one to the GRASP
annotations by `target_id`: 84,907/84,907 targets join (100.0000%). Exactly 70,087 targets have a
non-empty `accepted_uris` list containing one valid Wikidata entity URI, so resolvable Wikidata
QID coverage is **70,087/84,907 = 82.5456087%** (27,176 distinct QIDs). The remaining
14,820/84,907 = 17.4543913% are explicitly labeled `NIL`; there are zero `UNKNOWN`, blank, or
malformed gold rows. Consequently, gold *decision* coverage for an oracle that supports NIL is
**100.0000%**, while gold *QID* coverage is **82.5456087%**.

## Cached reannotation and NIL data

Cached alternate/reannotation output exists. The Luna/ranker Parquet covers all 84,907 targets
but resolves only 27,061; it explicitly predicts `NIL` on 13,815 and marks 57,846 as
`unresolved`. A stronger-model repair pilot using `gpt-5.6-terra` also exists under
`analysis/grasp-agentic-repair-pilot-v1`: 116 targeted first-pass outputs, 116 uniform-random
first-pass outputs, and 116 independent verifier outputs. Its joined evaluation contains 348
rows, but only 116 unique quarantined annotations were verified; it is not corpus-wide cached
verification. Both the reannotation and verifier schemas explicitly support `predict_nil` and
`unresolved`. Gold NIL is explicit through `label_state == "NIL"`; GRASP and Luna predictions use
the literal entity URI `NIL`.

## Assumptions surfaced in Phase 0 and resolved for Phase 1

1. The simulation's initial state is the published GRASP prediction, rather than the mostly
   unresolved Luna/ranker run.
2. Gold NIL is a fully resolvable oracle decision and participates in accuracy, even though it has
   no Wikidata QID.
3. Candidate/ranker signals from the alternate Luna pipeline are joined to GRASP targets as
   label-blind evidence; `learned_risk_score`, correctness fields, and all other label-derived
   audit outputs may not be used by a policy.
4. A simulation `region` is the corpus-wide normalized-mention population, independently of the
   partial SQL UI queue. The 75,547 GRASP context groups are retained only as the separate
   `grasp_safe_propagate` scope baseline.
5. Seed-to-target similarity is computed as TF-IDF cosine over normalized header, row context,
   and schema context. Stored group-average `context_similarity` is not reused.
6. Blank normalized mentions are retained as distinct occurrences but are ineligible for
   propagation unless explicitly authorized.
7. Main-run verification is uniformly stochastic with `p_strong_correct` calibrated from the
   116-target random-control arm. Cached targeted/verifier results are supplemental only.
8. The confidence policy uses a label-blind risk score based on system disagreement and Luna
   candidate top-1/margin evidence. Learned risk remains a gold-leaking plotting reference only.
9. Multiple accepted gold URIs would count as equivalent if encountered. The current subset has
   exactly one accepted URI for every non-NIL target.
10. Teaching features for `boundary_taught` will be derived from target-aligned candidate signals
    and text/row context; group-level learned evaluation features are excluded.
