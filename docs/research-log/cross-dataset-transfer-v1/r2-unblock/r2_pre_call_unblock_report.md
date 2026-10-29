# R2 pre-call unblock checkpoint

Decision: **NO-GO** for submitting the 1,850-target Luna pilot  
No model, embedding, retrieval, repair or other provider call was made.

## Licensing and research use

The Zenodo record is open, identifies Wikidata as the source, and includes an as-is disclaimer, but its structured license field is blank. Wikidata structured data are CC0. The frozen operational policy permits internal academic analysis, preprocessing and request preparation with citation and provenance. It does not permit this project to redistribute the original benchmark archive, extracted tables, raw contexts or reconstructable derivatives without organizer clarification. Code, hashes and non-reconstructive aggregate results may be shared. See `licensing_and_redistribution.md`.

## Frozen candidate-source design

The selected source is the organizer-recommended **Wikidata Truthy Dump from March 20, 2024, v5** (`10.5281/zenodo.12588085`, authoritative MD5 `0536c6bfe7fcba784a6070eb73e804e0`). It is the only located source with the correct snapshot date and the required QIDs, multilingual labels, aliases, descriptions and truthy types.

The frozen retriever `visrevamp-wd20240320-lexical-v1` uses only a local index: normalized exact label, exact alias, then SQLite FTS5 BM25, with a stable QID tie-break and no embeddings or live retrieval. The index must store per-entity provenance and hashes.

The source is 39 GB compressed while only 6.8 GB was available locally. It was not downloaded or indexed. Therefore no target has frozen candidate evidence and an executable candidate-bearing Luna JSONL was **not** generated. Live/current Wikidata, R1 gold mappings and fabricated evidence were rejected as leakage or snapshot-incompatible substitutes.

## R1 overlap and components

The official 55.6 MB R1 archive was downloaded to `/private/tmp`; its MD5 `aa0d8dc1dcc6b9e84df15de54f4f8397` matches Zenodo and its SHA-256 is `b61a13714f89672d3c288ce66687e0f887e1a486d2305d0da0c6346b5019edbc`.

Label-blind comparison covered 30,000 R1 Test tables, 500 R1 Valid tables and all 78,745 R2 tables. It found 45 exact and nine near pairs, involving 51 R2 and 53 R1 tables. R1-linked R2 components were excluded and the component-disjoint sample was regenerated. The resulting 18,500-target sample contains zero R1-linked targets; the pilot remains exactly 1,850 targets.

All 14 previously oversized LSH buckets contain only the padding sentinel in the relevant band, so those bands provide no shared content hash. They are now deterministically discarded as non-candidate bands; any small sentinel bucket is still verified normally. There are zero unresolved informative oversized buckets. `oversized_bucket_component_assignments.csv` records every retained component and split assignment.

## Label isolation

The active runtime root `/private/tmp/wdt-r2-runtime` exposes only tables and coordinate-only targets. Gold files and the R2 source archive were moved to `/private/tmp/visrevamp-r2-label-vault` and locked with mode `000`; all six vault files are unreadable to the ordinary process. The preparation entry point now rejects any dataset root exposing `gt`, `gold` or `labels`. This is an ordinary-process control, not protection against an administrator deliberately changing permissions or reacquiring the archive.

## Pilot readiness and cost

The internal context-readiness artifact validates 1,850 unique pilot targets, 1,850 table contexts, 1,850 coordinate-provenance records and exactly 1,850 prediction slots. It would group into 155 Luna Batch requests of at most 12 targets. Candidate evidence coverage is 0/1,850, so executable request count is zero.

The current public OpenAI documentation lists Luna at $0.20/M input and $1.20/M output; Batch is 50% lower, or $0.10/M and $0.60/M. The authenticated account settings page is not accessible in this workspace, so no account-specific price is claimed. Using 2,885 frozen Luna requests (mean 10,529.299 input and 3,534.389 output tokens; p95 14,206/4,233), the 155-request pilot is provisionally $0.5681 expected including the 15% attempt reserve and $0.7089 at p95 tokens/179 attempts. Exact cost remains unavailable until the candidate-bearing payload exists. Both estimates are below $45, but that does not authorize spending.

## Submission decision

The licensing policy, R1 exclusion, oversized buckets and ordinary-process label isolation are resolved. Submission remains **NO-GO** because the snapshot-faithful candidate index is not materialized, the exact candidate-bearing JSONL does not exist, exact token counts are unavailable, and authenticated account pricing could not be verified. Terra IDs following Luna ranking are an expected later dependency and are not a pilot blocker.

Single next action: provision at least 50 GB of temporary external storage, materialize and hash `wikidata-20240320-truthy-BETA.nt.bz2` plus the frozen lexical index, then generate and review the exact 155-request pilot JSONL. Do not submit it without separate approval.
