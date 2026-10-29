# WikidataTables 2024 R2 pre-call checkpoint

Audit date: 2026-08-16  
Decision: **NO-GO**  
Calls made: none

## Concrete dataset and format evidence

The public Zenodo archive `WikidataTables2024R2.tar.gz` was acquired to `/private/tmp` for this audit only. Its MD5 is `d8c182519abdc642dd99250cfdf550c6`, matching the Zenodo record. It contains:

- 78,745 CSV tables;
- 1,237,548 CEA target rows, all unique, in `DataSets/Test/targets/cea_targets.csv`;
- 1,237,548 CEA gold rows in `DataSets/Test/gt/cea_gt.csv`;
- a one-to-one coordinate reconciliation (zero target-only and zero gold-only coordinates);
- no header rows in target or gold files; and
- one canonical Wikidata entity URI per inspected/validated gold row (zero malformed or noncanonical label rows).

The exact physical coordinate contract is `table_id,row_index,column_index`. The row index counts the table CSV header as row 0, so the first data row is 1; columns are zero-based. The adapter maps `internal_row = external_row - 1`. All 1,237,548 coordinates map in bounds. This corrects the earlier feasibility report’s mistaken `table,column,row` assumption.

The archive has no package license file and the Zenodo Rights field is blank. Wikidata structured data are CC0, but that does not establish a package-wide redistribution grant for generated benchmark tables. The frozen operational policy permits cited internal academic analysis and preprocessing. It does not permit redistribution of raw tables, archives, raw contexts, or reconstructable derivatives without organizer clarification; non-reconstructive aggregates, hashes, and code may be shared. See `r2-unblock/licensing_and_redistribution.md`.

The audit process opened the gold file for structural reconciliation and printed eight leading rows while checking its format. It did not use those QIDs to construct components, sample coordinates, features, policies, or thresholds. Gold and the source archive now live in `/private/tmp/visrevamp-r2-label-vault`; all six vault files have mode `000` and are unreadable to the ordinary process. The runtime root exposes only tables and coordinate-only targets, and the preparation entry point rejects any root containing `gt`, `gold`, or `labels`. This is a technical ordinary-process boundary, not protection from an administrator deliberately changing permissions or reacquiring the public archive.

## Label-blind preparation and overlap

The adapter built 78,604 label-blind R2 components from exact normalized row hashes plus thresholded near-duplicate edges. It found 90 exact duplicate groups (184 tables), 148 verified near-duplicate edges, and a largest component of five tables. All 14 formerly oversized LSH buckets are padding-only sentinel bands: they assert no shared content hash and are now deterministically discarded. Every retained component/split assignment is recorded, and zero informative oversized buckets remain unresolved.

Against the 870 local MAmmoTab25 benchmark tables, the same method found zero exact and zero thresholded near matches. Label-blind comparison against 30,000 R1 Test and 500 R1 Valid tables found 45 exact and nine near pairs, involving 51 R2 and 53 R1 tables. All linked R2 components are excluded before sampling; the regenerated 18,500-target sample contains zero R1-linked targets. This does not rule out entity, fact, template, or foundation-model exposure.

Using PCG64 seed `20260917`, the regenerated 18,500 coordinate-only sample has 1,850 pilot, 5,550 development, 5,550 calibration, and 5,550 final-test targets. Its represented component counts are 1,688, 4,638, 4,592, and 4,536 respectively. No sampled component crosses a split.

## Candidate and request compatibility

R2 maps cleanly to the common CEA trace schema after the row-basis transform. The selected source is the organizer-recommended March 20, 2024 truthy Wikidata dump v5. The frozen local retriever `visrevamp-wd20240320-lexical-v1` indexes QIDs, labels, aliases, descriptions, and P31 types and ranks by exact label, exact alias, then SQLite FTS5 BM25 with a QID tie-break; it uses no embeddings or live API. The 39 GB source could not be acquired on the 6.8 GB available filesystem, so its local SHA-256, index hash, per-entity hashes, and candidate projection do not yet exist.

The pilot context audit validates 1,850 unique targets, 1,850 table contexts, 1,850 coordinates, and 1,850 prediction slots. It would require 155 grouped Luna Batch requests of at most 12 targets. Candidate coverage is 0/1,850, so executable request count is zero and no candidate-bearing JSONL was generated. Exact Terra target IDs cannot be known until Luna results and the frozen label-blind risk score exist; this is an expected sequential dependency, not a pre-Luna blocker.

## Current no-call cost estimate

The current public Luna model documentation sets standard API prices at $0.20/$1.20 per million input/output tokens. The official Batch guide states a 50% discount, giving Luna Batch rates of $0.10/$0.60. A final authenticated account-visible price check remains mandatory. Sources: [Luna model documentation](https://developers.openai.com/api/docs/models/gpt-5.6-luna) and [Batch API guide](https://developers.openai.com/api/docs/guides/batch).

| Stage | Targets | Logical calls/inputs | Model | Input tokens/call | Output tokens/call | Passes | Expected | Conservative upper |
|---|---:|---:|---|---:|---:|---:|---:|---:|
| Frozen local candidate lookup | 18,500 | 18,500 local lookups | local 2024 Wikidata index | 0 | 0 | 1 | $0.0000 API | $0.0000 API; local infrastructure unpriced |
| Initial annotation | 18,500 | 1,542 planned; up to 1,774 with 15% retry reserve | `gpt-5.6-luna` Batch | 10,003.427 | 3,360.827 | 1 | $5.3498 | $10.6995 (standard-price fallback) |
| Label-blind risk scoring | 18,500 | 0 API | frozen local rule | 0 | 0 | 1 | $0.0000 | $0.0000 |
| VisRevamp targeted repair | 1,000 | 1,000 planned; up to 1,150 attempts | `gpt-5.6-terra` | 674.543 mean / 1,651 p95 | 104.336 mean / 274.5 p95 | 1 | $2.9913 | $7.5854 |
| Evaluation-only random repair | 1,000 | 1,000 planned; up to 1,150 attempts | `gpt-5.6-terra` | 674.543 mean / 1,651 p95 | 104.336 mean / 274.5 p95 | 1 | $2.9913 | $7.5854 |
| Verifier | 0 | 0 | excluded | 0 | 0 | 0 | $0.0000 | $0.0000 |
| **Total cash API estimate** |  | **3,542 planned LLM requests** |  |  |  |  | **$11.3324** | **$25.8703** |

Expected and upper totals include a 15% failure/retry reserve. The frozen local lexical candidate design has no embedding or retrieval API fee, but local storage and indexing remain unpriced. Actual R2 candidate payloads may change Luna token counts, so these remain no-call projections until the exact payload dry run. For the 1,850-target pilot alone, 155 planned requests and 179 retry-reserved attempts project to $0.5681 at measured mean tokens and $0.7089 using p95 tokens. Even the full-study conservative API upper is below the provisional $45 stop, $250 target, and $300 hard cap. The caps do not authorize extra arms.

## Why execution is NO-GO

Internal use, R1 overlap, oversized buckets, and ordinary-process label isolation are resolved. Submission remains blocked because the snapshot-faithful candidate source is not materialized: the exact candidate-bearing Luna JSONL, actual prompt token count, candidate coverage, source SHA-256, index hash, and per-entity hashes do not exist. Authenticated account-specific Batch pricing is also not visible in this environment; the cost estimate uses current public pricing. Neither the $45 stop nor the public estimate authorizes spending.

## Single next authorized action

Provision sufficient temporary storage, materialize and hash the frozen 2024 candidate source/index, then generate and review the exact 155-request pilot JSONL and account-visible price dry run. Do not call Luna or Terra until that payload receives explicit approval.
