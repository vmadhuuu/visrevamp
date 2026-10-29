# Phase 2: context representation and sparse graph

This records the accepted Phase 2 milestone. The current Phase 3 implementation and evaluation
are documented in [phase3-boundary-inference.md](phase3-boundary-inference.md).

This milestone prepares contextual representations and graphs. The existing margin proposal
algorithm remains active. Propagation, Boundary Spectrum, Teach Next, sensitivity, and graph-based
suggestions have not started. Frontend behavior remains unchanged.

## Phase 1 verification

Teaching and explicit authorization are independent in React state, request/response schemas,
backend membership calculation, and versioned SQL snapshots. All twelve role/authorization
combinations are tested. Historical v1 snapshots retain their recorded meaning/provenance; subsequent
v2 revisions preserve recorded authorization without recomputing it from teaching.

Views 4–5 remain permanently adjacent; teaching/authorization is View 6 and consequences View 7.
The 1440×900 browser regression verifies panel widths/bounds, previews, protected exclusions,
independent roles, and saving without execution. Existing tests cover version increments,
immutable history/provenance, stale-save rejection, local undo, and transactional apply/undo.
The existing locking mechanism is preserved; this phase introduces no new concurrency protocol.

## Representation

The whitelist and immutable DTOs are in `backend/app/boundary_graph/features.py`. Only specified
nested context/candidate fields are read. Generic metadata/risk dictionaries, gold/correctness/oracle
values, authorization, and teaching are absent. Nested cell dictionaries are never stringified.
Stored runtime edits override source prediction/candidate snapshots. Legacy task names normalize
to CEA/CTA; different datasets/tasks/normalized mentions cannot share a graph.

| Channel | Encoding | Default weight |
| --- | --- | ---: |
| Semantic row context | Local MiniLM, 384 dimensions, masked mean pooling, L2 normalization | .50 |
| Schema/context | Word unigram/bigram TF-IDF of meaningful headers, plus task/column-count indicators, combined .8/.2 | .20 |
| Runtime candidate/entity evidence | Sparse entity/type IDs, label/description/alias tokens, available ranker/retrieval scores clipped to [0,1] | .15 |
| Current prediction | Sparse current entity ID and explicit linked/NIL/unknown state | .10 |
| Mention/lexical | Character 2–4-gram TF-IDF | .05 |

Channels normalize independently. Weighted concatenation multiplies channels by the square root
of each weight, then normalizes the fused vector. Missing candidate evidence remains absent.
Missing prediction alone means unknown. Ranking scores are evidence, not calibrated confidence.
Feature values/names and per-edge channel similarities are inspectable.

Semantic text uses only mention, target column, surrounding column:value pairs, caption, and
display name. It excludes annotation/table IDs, predictions, teaching, authorization, and evaluation
metadata. Example:

```text
Mention: Triumph
Column: manufacturer
industry: automobile
country: England
Table caption: Manufacturers
Table name: Vehicle manufacturers
```

Individual context fields are bounded to 240 characters, row/schema lists to 64 entries, and the
tokenizer to 256 wordpieces. Wide/verbose tables may lose relevant context; later ablations should
check this limitation. The full normalized mention is preserved for population membership.

The pinned Apache-2.0 [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2)
encoder runs on CPU through ONNX Runtime, with batches of 32 and two CPU threads. Its model card
specifies normalized 384-D mean-pooled embeddings and the 256-wordpiece limit. Model/tokenizer
hashes identify the encoder and are checked at initialization. Only the explicit setup script
downloads files. Runtime encoding uses local files and never calls a model provider or downloads
models. Model absence gives an explicit setup error/HTTP 503. The explicit `semantic_mode="tfidf"`
baseline works without a neural model; there is no silent fallback.

## Population and graph

Population adapters retrieve the full source population independently of review-task caps.
MAmmoTab's mention index reads runtime benchmark targets rather than the mixed risk/evaluation
artifact. Source path, modification time, and size invalidate the index. Stored occurrences/current
edits are included. Lexical/spelling variants remain a future retrieval extension and are not added.

`NeighborGraphBuilder` permits a future ANN/HNSW backend. The current exact cosine search uses
query blocks of at most 128 rows and never allocates an N×N dense matrix. Its computation is still
quadratic; sparse storage does not imply ANN scalability. Each node retains at most **k=15**
admissible neighbors, with fewer when the population/evidence is insufficient. Directed neighborhoods
are symmetrized by union/max edge weight. Undirected degree can exceed k; adjacency nonzeros are
bounded by 2Nk. There are no self-loops. Canonical case-ID order breaks ties deterministically.
The exact builder has no stochastic step; seed=0 is recorded for interchangeable future builders.

Edges require meaningful context at both endpoints, fused cosine ≥.35, and semantic cosine ≥.45
or meaningful named-schema cosine ≥.65. `col0` placeholders, column counts, and table identifiers
cannot satisfy the schema/context gate alone. Context-free cases stay isolated even with identical
mentions, candidates, and predictions. These defaults select neighborhoods; they do not decide
inclusion/exclusion. Their safety impact awaits inference and offline ablations.

## Caching and inspection

Persistent layers under `BOUNDARY_GRAPH_CACHE_DIR` are:

1. Per-text `.npy` embeddings keyed by text and encoder content/version, reusable across populations
   and nonsemantic edits.
2. Five CSR `.npz` feature matrices/names keyed by canonical whitelisted features, feature version,
   and encoder/baseline version.
3. CSR adjacency/configuration keyed by representation hash, k, weights, thresholds, seed,
   block size, and builder version.

Gold, teaching, and authorization cannot change keys. Runtime context/candidate/prediction/model/
population/config changes invalidate the relevant layer. Writes use temporary files and atomic
replacement. A process-shared lock prevents duplicate preparation jobs. Shape/finiteness/normalization/
symmetry/metadata checks detect invalid caches and rebuild them. A bounded process LRU reuses encoders.
Persistent eviction is manual, and the global lock serializes concurrent preparations; these are
limitations to profile before adding retention/job scheduling.

Explicit read-only preparation/inspection:

```text
GET /api/risk-regions/{region_id}/context-graph?seed_annotation_id={seed}
```

Optional `case_annotation_id` returns the feature DTO, semantic/schema text, neighbors, and channel
similarities. Summaries report population IDs, representation/graph keys, dimensions, edges/isolation,
configuration, cache hits, and timings. The endpoint creates no proposal, version, interaction event,
or repair. The frontend does not call it on render. New model/graph provenance is present in graph
metadata; attaching it to saved boundaries belongs to the phase that actually uses it for inference.
Saved boundary provenance continues to describe the existing proposal algorithm accurately.

## Gold isolation

The graph pipeline receives only `RuntimeCaseFeatures`, with no gold/oracle methods, generic metadata,
risk dictionaries, or `SimulationDataset`. Tests fail on non-whitelisted reads and show that altered
gold/teaching/authorization leaves graph keys unchanged. The old margin representation no longer
retains its unused unrestricted risk dictionary. Runtime schema validation also rejects additional
known correctness/learned-risk fields.

The consequence adapter now loads explicit columns from four runtime-only artifacts: benchmark
targets, published predictions, ranker predictions, and published groups. It no longer opens evaluation
targets, learned-risk features, or pilot correctness. It holds no gold/learned-ceiling/calibration
arrays. Offline evaluation is unchanged. Isolation concerns runtime values, not deletion of offline
evaluation artifacts from the machine.

## Reproduction and measurements

```bash
cd backend
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/python scripts/setup_boundary_encoder.py
.venv/bin/python scripts/profile_boundary_graph.py
```

`BOUNDARY_ENCODER_DIR` configures the runtime model directory; setup `--output` overrides the script
default. Model/cache data stays in ignored `backend/data`. The profiler uses full real populations
of “12 years a slave”, “labour”, and “united states”, raw rows/schema, published current predictions,
and runtime ranker candidates. One empty-cache build and five warm disk reads are measured per
population. The wider timing includes source retrieval and feature extraction. Initialization is
separate; HTTP/SQL region lookup, network transfer, and future propagation/UI work are excluded.
Machine, exact case IDs/configuration, raw timings, and cache sizes are recorded in
[`benchmarks/phase2-boundary-graph.json`](benchmarks/phase2-boundary-graph.json).

Measured on macOS 26.3, arm64, Python 3.12.2. One empty-cache trial and five warm trials per
population; warm values below are medians. The largest measured population is the largest mention
population in this current runtime target artifact. These are preparation timings, not future
propagation or complete browser interaction timings.

| Population | N | Cold representation | Cold graph construction | Cold source + preparation | Warm preparation | Warm source + preparation |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Small: 12 years a slave | 13 | 157.2 ms | 4.1 ms | 692.4 ms | 4.7 ms | 387.3 ms |
| Medium: labour | 209 | 1279.8 ms | 61.5 ms | 1680.2 ms | 12.7 ms | 371.2 ms |
| Large: united states | 561 | 5725.0 ms | 379.2 ms | 6631.3 ms | 30.1 ms | 455.1 ms |

Model setup adds 673.0 ms once per encoder process. Undirected edges are 78/2449/6137, with
0/0/1 isolated cases. Persistent cache sizes are approximately 57.3 KiB/576.8 KiB/1.73 MiB.
The profiler's peak process RSS was 810.1 MiB, including the model and repeated Arrow source reads;
this is not graph-only memory. The profile includes real runtime candidates (channel dimensions
73/69/60), rather than benchmarking an empty candidate channel. Cold embedding preparation of the
largest population takes about 6.1 seconds with the graph, so preparation should be reused before
interactive teaching. Source reload remains a larger warm-latency cost than graph cache loading.

## Tests

The full backend suite passes **151 tests**. This includes 34 new graph/representation/loader tests
and one new disk-budget rejection test. Coverage includes strict whitelist access, nested-value
isolation, current NIL/unknown state, all channels, persistent reuse/invalidation, independent gold/
teaching/authorization, mixed-population rejection, deterministic ties/sparse bounds/symmetry,
empty/singleton/context-free graphs, placeholder schema guards, explicit model-free TF-IDF baseline,
source-index invalidation, uncapped populations, corruption recovery, read-only API preparation,
runtime loader artifact/column isolation, and an actual offline encoder semantic/determinism check.
The encoder test skips only on installations where the model was not explicitly provisioned; it
ran successfully here. No performance result uses the fixture encoder.

Backend Ruff, frontend ESLint, all **29 frontend unit tests**, TypeScript/build, and the **one browser
workflow regression** pass. Existing nonfatal deprecation/core-detection/build-size warnings remain.
The separate offline simulator suite also passes **13 tests**, using its installed scientific Python
environment with headless plotting:
`MPLBACKEND=Agg MPLCONFIGDIR=/private/tmp/visrevamp-matplotlib python3 -m pytest -q sim/tests`.
The backend virtual environment does not include the simulator's optional Matplotlib dependency.
The seven mini-archive tests that previously depended on host free disk now mock their resource
budget. The production 5-GiB ingestion requirement remains unchanged and has a rejection test.

## Changed files

New: `backend/app/boundary_graph/{__init__,features,cache,representation,graph,service,runtime_observations}.py`,
`backend/scripts/{setup_boundary_encoder,profile_boundary_graph}.py`,
`backend/tests/test_boundary_graph.py`, this report, and `docs/research-log/benchmarks/phase2-boundary-graph.json`.

Updated: `backend/app/api/routes.py`, `backend/app/core/config.py`, `backend/app/consequences.py`,
`backend/app/real_data/discovery.py`, `backend/app/schemas.py`, `backend/pyproject.toml`,
`backend/tests/test_mammotab_corpus.py`, `README.md`, `docs/decisions.md`, and
`docs/repair-boundary-workflow.md`. Browser verification refreshes the four existing screenshots
in `docs/screenshots/repair-boundary-editor`; frontend source/layout/behavior are unchanged.

## Decisions and deviations

No Phase 3 work has started. Encoder, weights, k, symmetry, and edge thresholds were unspecified;
the explicit choices above are research defaults, not empirically tuned claims. ONNX avoids adding
PyTorch or an ANN stack. Exact blocked search meets measured current population needs; cold semantic
encoding is slower than warm reuse and should be prepared before teaching interactions in later phases.
English MiniLM's transfer to multilingual/domain-specific context requires later evaluation.

The requested isolation/verification also requires two supporting fixes: replacing the gold-loading
consequence adapter and isolating mini-archive tests from host disk availability. The ingestion
production gate, inference heuristic, approval/versioning/execution paths, and offline benchmark
results are preserved. Cache metadata provides preparation provenance; graph inference provenance
is intentionally not claimed for existing saved boundaries.
