# WikidataTables 2024 R2 no-call feasibility audit

Audit updated: 2026-08-16  
Decision: **NO-GO at the pre-call checkpoint**  
Canonical experiment: `wikidatatables2024_r2_experiment_contract.md`  
Detailed current checkpoint: `../cross-dataset-transfer-v1/r2_precall_go_no_go.md`

## Verified archive facts

The 43.5 MB public archive was downloaded to `/private/tmp` for format inspection and was not added to the repository. MD5 `d8c182519abdc642dd99250cfdf550c6` matches Zenodo.

| Item | Verified result |
|---|---|
| Tables | 78,745 |
| CEA targets | 1,237,548 unique rows; no header |
| CEA gold | 1,237,548 rows; no header; one-to-one coordinate match |
| Target SHA-256 | `85e9f33ce912aaa03766a4630f7e69ac39a97639323fb489b7cb5026ab7e476d` |
| Coordinate order | table, row, column |
| Row basis | CSV header is row 0; first data row is 1; internal row = external row - 1 |
| Column basis | zero-based |
| Tasks/KG | CEA/CTA/CPA against Wikidata; this study is CEA-only |
| Use/redistribution | internal academic analysis permitted; raw/reconstructable benchmark redistribution not cleared |

This corrects the prior unverified assumption that the physical order was table/column/row.

The format audit structurally read the gold file and printed eight leading rows. It did not use those QIDs for components, sampling, features, targeting, or thresholds. Gold is now outside the runtime root in a mode-`000` vault; all six vault files are unreadable to the ordinary process, and preparation rejects any runtime root exposing `gt`, `gold`, or `labels`.

## Label-blind preparation

The tested adapter has no gold-path parameter. A separate audit-only function reconciles target and gold coordinates. The frozen 18,500-target sample uses PCG64 seed `20260917` and has 1,850/5,550/5,550/5,550 pilot/development/calibration/final targets. Its split component counts are 1,688/4,638/4,592/4,536, with no component crossing splits.

From 78,745 R2 tables, label-blind normalized-content analysis produced 78,604 components, 90 exact-duplicate groups (184 tables), 148 thresholded near-duplicate edges, and a largest component of five. All 14 oversized buckets are padding-only sentinel bands and are discarded; zero informative buckets remain unresolved. The same method found no exact or thresholded near match to the 870 local MAmmoTab25 tables. Against all 30,500 R1 Test/Valid tables it found 45 exact and nine near pairs, involving 51 R2 tables; linked components were excluded, leaving zero R1-linked sampled targets.

R2 maps to the common CEA schema after the row transform and needs no dataset-specific repair logic. The selected candidate design is the organizer-recommended March 20, 2024 Wikidata truthy dump v5 plus deterministic local lexical retriever `visrevamp-wd20240320-lexical-v1`; it uses no embeddings or live API. The 39 GB source/index is not materialized, so candidate coverage is 0/1,850 and no exact candidate-bearing pilot JSONL exists. Targeted/random Terra IDs necessarily materialize at a second gate after label-blind Luna output and risk ranking; that dependency is expected rather than a pre-Luna blocker.

## Current cash API projection

Using current public Luna prices ($0.20/$1.20 per million input/output tokens) and the official 50% Batch discount, the 1,850-target pilot projects to **$0.5681 expected** and **$0.7089 upper**, including a 15% attempt reserve. The corresponding full primary-study API projection, with local lexical retrieval and no embedding call, is **$11.3324 expected** and **$25.8703 upper**. Candidate local infrastructure is unpriced and authenticated account pricing remains unverified.

Both totals are below the $45 provisional stop, $250 target, and $300 hard cap, but budget fit does not clear the missing candidate index/payload or authorize spending.

## Required gates

1. Materialize and hash the frozen March 20, 2024 Wikidata candidate source and deterministic lexical index on adequate storage.
2. Generate and token-count the exact 155-request candidate-bearing pilot JSONL and verify account-visible pricing.
3. Approve that Luna payload separately; exact Terra target/random manifests remain a later post-Luna, pre-Terra freeze.

No model, embedding, retrieval, or annotation API call is authorized.
