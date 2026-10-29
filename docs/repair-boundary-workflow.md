# Repair-boundary workflow audit and Phase 1

This audit records the implementation inspected before the redesign on 2026-09-17.
The intended contribution is human-governed, action-specific scope teaching. Similarity and
machine suggestions organize evidence; only human authorization permits consequential scope.

## Existing architecture and data flow

`frontend/src/features/repair-boundary/BoundaryEditorPage.tsx` coordinates the selected dataset,
region, case, concrete correction, draft, baseline, undo stack, machine proposal, and history.
`EntityCandidatesView` and `CandidateEvidenceAtlas` implement entity comparison, Keep/Choose,
NIL, additional-evidence deferral, and user-triggered entity search. Candidate evidence adapters
use stored retrieval and row/schema evidence, not calibrated correctness estimates.

`frontend/src/api/client.ts` -> `backend/app/api/routes.py` ->
`backend/app/repair_boundaries/service.py` handles boundary creation, revision, transitions,
history, and provenance. SQLAlchemy models store `RiskRegion`, runtime `AnnotationCaseRecord`,
`ProvisionalPattern`, `RepairBoundary`, `RepairBoundaryVersion`, `RepairBoundaryProvenance`,
`BoundaryProposal`, and interaction events. Boundary identity points to a latest immutable
snapshot. Revision/transition checks the expected version; the database enforces unique version
numbers. This does not yet provide a complete concurrent-writer conflict response for every race.

The runtime adapters in `backend/app/real_data/discovery.py` assemble source-backed cases and
normalized-mention populations from corpus artifacts. Raw records use Parquet/DuckDB. Runtime
snapshots and source evidence are distinct from evaluation labels.

Proposal requests call `backend/app/real_data/proposals.py`. Consequence requests call
`backend/app/consequences.py`, sharing observable metric/scope definitions with `sim/metrics.py`
and `sim/scope.py`. Correction execution remains a separate API path: correction preview creates
pending candidates; explicit decisions precede version-checked apply; undo records provenance.
No inspected execution route binds its affected IDs to an exact saved repair-boundary version.
Saving or transitioning a boundary does not execute a repair.

## State and inference before Phase 1

Teaching positives and explicit includes were unioned into included membership; counterexamples
and explicit excludes into excluded membership. Every remaining case was called deferred, with
`explicitly_deferred_ids` distinguishing reviewed deferrals from untouched cases. Authorization
changes could clear teaching roles. Selecting an intended entity automatically included the seed.

Proposal generation also unioned authorization with teaching. Its deterministic representation
used TF-IDF (unigrams/bigrams), header/mention lexical overlap, structural agreement, shared
candidate IDs, and current prediction agreement. Configured weights combined available channels.
For each case, the strongest positive match and strongest negative match determined a margin;
fixed conservative thresholds produced likely include, likely exclude, or unresolved. Conditions
supported a limited set of header/type/surface/table comparisons; unsupported fields/operators
could be ignored. Natural-language feedback was stored as advisory data, not parsed into policy.
The proposal did not test sensitivity or teaching sufficiency.

`MultiSignalSimilarity` computes a dense cosine matrix, so population-scale graph work must
replace that dependency with reusable sparse neighbor queries. The current heuristic operates on
the full normalized-mention population, while the interactive region and saved membership are
capped. Full-population inspection and explicit authorization need a deliberate API extension;
IDs outside the saved region must not be silently accepted.

## Visualization before Phase 1

View 2 uses a contextual projection with corpus density, neighborhood halos, recurrence, and
record-comparison links. It independently computed a Gaussian field in 2D from teaching examples,
with an isoline and a separate bulk-inclusion candidate set. Projection distance could disagree
with original-feature inference. View 5's orbit aligned authorization, teaching, and proposal
marks per case; its state counts inherited the coupled semantics. View 6 displayed exact scope
composition, observable label/NIL/disagreement/context evidence, coverage, and optional resource
estimates. It did not estimate correctness or benefit/damage at runtime.

## Runtime gold access and evaluation gaps

Runtime request/response models reject listed evaluation-only keys recursively. Feature extraction
reads explicit context/candidate/prediction fields, but generic metadata dictionaries and source
adapters are not yet protected by a complete allowed-feature whitelist.

A concrete isolation gap exists: `consequences.mammotab_runtime()` calls
`sim.loaders.mammotab25.load()`. Although the consequence formulas use the whitelisted observation
frame, that loader reads accepted URIs, gold NIL labels, learned gold-derived risk, and pilot
correctness, retaining them in `SimulationDataset`. Separate a runtime-only loader before claiming
that deployed paths cannot access gold. Phase 1 adds additional forbidden oracle/NIL field names;
this is not a substitute for the Phase 2 whitelist and loader isolation.

`sim/runner.py`, `sim/scope.py`, `sim/metrics.py`, and `sim/analysis/validate_consequence_estimator.py`
contain offline evaluation and oracle-taught scopes. The simulation's taught decision tree and the
runtime margin heuristic are different mechanisms. Existing results cannot establish graph-model
performance. Decision 83 explains why the excellent corpus k=1 row is oracle-conditional; it must
not be claimed as deployed behavior or as evidence that extra teaching is always beneficial.
Existing trusted coverage counts include/exclude authorization; whether explicit defer belongs in
that metric requires a named evaluation variant, not an unannounced denominator change.

## Phase 1 decisions and files

The existing two-row workspace remains. Its central lower cell permanently contains View 4
(Decide Intended Entity) and View 5 (Inspect repair boundary). The right column becomes View 6
(Teach & authorize boundary) and View 7 (Consequence & progress). View 5 is an honest inactive/
reserved spectrum slot until the shared graph result exists; no provisional second model is drawn.
The demo viewport is 1440 x 900. The central split has 420px and 300px minima; queue/right-column
widths are rebalanced to fit. View 4 retains all candidate evidence and actions, with profile and
context details spanning its width internally.

New snapshots use state semantics version 2:

- Teaching: supporting example, counterexample, or none. Mutually exclusive roles.
- Authorization: included, excluded, deferred, or undecided. Mutually exclusive decisions.
- Suggestion: likely include, likely exclude, or unresolved. Never an authorization.

Teaching changes preserve authorization; authorization changes preserve teaching. The lists are
independent even when a supporting example is excluded. Such disagreement is evidence for later
explanation, not a state contradiction. New unassigned cases are undecided. Both defer lists in
new snapshots represent explicit human deferral (the duplicate list is retained for compatibility).
The consequence API retains its old unresolved-set parameter; the page derives that set as all
not-included/not-excluded cases and supplies explicit deferrals separately.

Entity choice establishes WHAT, without authorizing WHERE. Need-more-evidence in View 4 reports
entity-decision deferral without changing boundary authorization. Proposals consume only teaching
roles. Bulk suggestion acceptance previews its include/exclude counts before confirmation. Accepted
suggestions change authorization only for undecided region cases; explicit
include/exclude/defer states and hard exclusions cannot be overwritten through proposal acceptance.
The independent 2D field and its acceptance action are removed; contextual density remains.

Migration `0012` labels existing snapshots semantics version 1 without rewriting snapshots or
provenance. Reading v1 uses its recorded included/excluded membership and explicit deferrals.
A subsequent revision materializes that effective authorization into independent v2 lists.
Transitions copy the original semantics version. Original snapshots remain readable and unchanged.

Primary changed modules: boundary page/state/types; `BoundaryInspectionView`; entity evidence
layout; boundary orbit/controls; consequence labels; API schemas; SQLAlchemy version model;
service and migration; synthetic fixture and frontend/backend/browser regression tests.

## Remaining phases

2. **Completed:** Runtime-only allowed-feature representations, local/cached semantic embeddings, reusable sparse
   kNN graph, and measured latency. TF-IDF remains an explicit baseline.
3. **Completed:** Clamped graph evidence propagation, conservative abstention, one-sided evidence handling, and
   one versioned inference result shared by runtime and offline evaluation.
4. Graph-derived Boundary Spectrum, independent visual encodings, full-population source-context
   coordination, and compact influential-example/channel explanations.
5. Boundary-impact Teach Next with reasons and non-persistent counterfactual teaching computation.
6. Perturbation sensitivity and teaching sufficiency grounded in estimated boundary change.
7. Shared-model offline comparisons A-G, k=1/2/3+ strata, benefit/damage/effort/scope metrics,
   timing/provenance checks, and UI regressions. No fabricated performance claims.

Execution binding to the exact saved boundary version, feature/model/graph provenance, and a
previewable full-population authorization workflow remain necessary integration work. They are
not provided by the Phase 1 layout/state change.

## Phase 1 validation and changed-file inventory

Backend Ruff passes. The full backend suite passed 109 tests and failed seven existing MAmmoTab
corpus ingestion tests because available disk space was below the enforced 5 GiB minimum. The
boundary-specific suite, including the subsequently added migration regression, passes 23 tests.
The current configured development database was upgraded from 0011 to 0012 successfully. An
attempt to replay all old migrations into a fresh SQLite database encountered the pre-existing
0003 column-order circular dependency; the new migration is independently exercised on old
snapshot content by a regression test.

Frontend ESLint, TypeScript/build, and 29 unit tests pass. The browser workflow at 1440 x 900
checks both permanent panel minima, inactive/active continuity, independent teaching, explicit
bulk acceptance preview/cancel/confirm, protected exclusions, bounded panel geometry, saving,
and absence of apply/undo requests. Its deterministic mock proposals are UI test fixtures, not
benchmark results. Screenshots under `docs/screenshots/repair-boundary-editor` show Phase 1.

Changed/new source files:

- `backend/app/db/models.py`
- `backend/app/schemas.py`
- `backend/app/repair_boundaries/service.py`
- `backend/app/datasets/fixtures.py`
- `backend/migrations/versions/0012_boundary_state_semantics.py` (new)
- `backend/tests/test_repair_boundaries.py`
- `frontend/src/types/index.ts`
- `frontend/src/features/repair-boundary/BoundaryEditorPage.tsx`
- `frontend/src/features/repair-boundary/boundaryState.ts`
- `frontend/src/features/repair-boundary/boundaryUi.ts`
- `frontend/src/features/repair-boundary/boundaryState.test.ts`
- `frontend/src/features/repair-boundary/BoundaryEditorPage.test.tsx`
- `frontend/src/features/repair-boundary/RealBoundaryEditorPage.test.tsx`
- `frontend/src/components/BoundaryInspectionView.tsx` (new)
- `frontend/src/components/RepairBoundaryView.tsx`
- `frontend/src/components/BoundaryScopeOrbit.tsx`
- `frontend/src/components/RepairContextMapView.tsx`
- `frontend/src/components/CandidateEvidenceAtlas.tsx`
- `frontend/src/components/ConsequenceProgressView.tsx`
- `frontend/src/components/ConsequenceProgressView.test.tsx`
- `frontend/src/components/ReviewQueueView.tsx` (numbering comment)
- `frontend/e2e/boundary-editor.spec.ts`
- `README.md`, `docs/decisions.md`, and this audit (new)

Removed: `frontend/src/features/repair-boundary/confidenceField.ts` and its formula tests.
They implemented the independent 2D inference that is no longer used.

Assumptions affecting later research: old recorded membership is preserved as historical human
scope; explicit human authorization can disagree with teaching; current saving is region-limited;
current cost accounting predates the WHAT/WHERE split and needs action-level instrumentation
before comparing effort; the new graph/sensitivity/Teach Next and A-G evaluation are not yet
implemented. No existing benchmark artifacts or numerical research results were modified.

## Phase 2 milestone

Phase 2 now implements/caches runtime multi-view features, local semantic embeddings, and a sparse
contextual kNN graph. It also removes gold-bearing consequence loading and uses runtime targets
for full mention lookup. Phase 3 propagation/suggestions and the later visualization/query phases
have not started. The existing heuristic remains active.

The current full backend suite passes 151 tests. Mini-archive tests now isolate their disk-budget
resource; the production 5-GiB guard remains unchanged and is tested. Frontend lint, 29 unit tests,
build, and the browser workflow pass. Phase 1's earlier environmental failure report above remains
as historical validation, superseded by these current results. Phase 1 state/layout and governance
tests continue to pass. See [phase2-boundary-graph.md](research-log/phase2-boundary-graph.md) for algorithm choices,
gold isolation, cache behavior, complete changed-file inventory, profiling, and remaining limitations.

## Phase 3 milestone

The current proposal endpoint uses discounted hard-clamped propagation over the exact Phase 2
context graph, separate include/exclude support, graph connection guards, and explicit unresolved
abstention. Teaching is independent of authorization. Supporting-only inference never supplies
exclude evidence. Views 5 and 6 read one immutable inference object; compatibility suggestions
cannot override it. Saved versions can retain a validated graph/inference provenance reference.
No Teach Next, sensitivity, stability/sufficiency indicator, or interactive Boundary Spectrum is added.

The required offline comparison is complete. Graph inference increased recall and benefit but reduced
precision and increased hypothetical damage against the original margin baseline; fixed defaults were
not tuned after gold evaluation. Full metrics, held-out/k=1/2/3/size/error strata, timings, design limits,
gold isolation and files changed are in [phase3-boundary-inference.md](research-log/phase3-boundary-inference.md).
The Phase 1/2 sections above record their historical milestone state.

## Phase 3.5 milestone

Conservative support/connection and weighted neighborhood gates now refine the shared graph
result. The Phase 2 graph and Phase 3 propagation remain unchanged. Decision thresholds were
selected only on development mention populations, frozen, then compared with margin and hybrid
variants on disjoint held-out populations. Precision/damage improve overall with a modest retained
recall gain; exception-bearing and size-specific limitations remain. Full results, development curves,
coverage analysis, runtime measurements, validation and changed files are in
[phase35-boundary-refinement.md](research-log/phase35-boundary-refinement.md).
No frontend redesign or Phase 4 work has started.

## Phase 4 milestone

View 5 now presents the shared conservative graph result as a compact Boundary Spectrum:
likely exclude, unresolved, likely include. Backend states determine region membership; normalized
include/exclude evidence balance only orders marks inside each region. Authorization glyphs and
teaching borders remain independent of machine proposals. View 5 contains inspection actions only.
One selected case coordinates Views 2, 3, 5 and 6, including teaching-witness links. View 6 edits
refresh shared evidence without converting suggestions into authorization.

Read-only backend inspection adds strongest teaching-path witnesses and whitelisted source context
without changing the frozen algorithm or its decisions. Full graph populations remain visible;
cases outside the current region open source context but cannot be edited under the existing region
authorization contract. The fixed workspace uses a scrollable mark area at large populations.
See [phase4-boundary-spectrum.md](phase4-boundary-spectrum.md) for the exact mapping, screenshots,
latency measurements, tests and changed files. Phase 5 has not started.

## Phase 5 milestone

View 6 now exposes Teach Next for the current boundary. A fixed modular score uses weak/conflicting
evidence, uncertain-neighbor impact, weighted neighborhood degree and distance from existing
teaching connections. Shared selection reveals the source row and coordinates Views 2/3/5/6.
Two read-only inference runs preview supporting/counterexample teaching without changing any
semantic database state. Real teaching and explicit authorization remain separate. Optional preview
outlines preserve View 5's existing regions, position mapping and layout.

The evaluation extends the previous harness with exactly random, uncertainty-only and Teach Next,
frozen before gold access and evaluated by disjoint mention-population split. Results are mixed:
Teach Next resolves more cases with fewer judgments, but does not uniformly exceed random repair
quality. Full sensitivity, teaching sufficiency and Phase 6 are not implemented. See
[phase5-boundary-teaching.md](phase5-boundary-teaching.md) for the formula, complete comparison,
non-destructive preview tests, measured latency, source changes and interaction limitations.
