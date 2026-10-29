# Phase 3: boundary inference

This report records the original Phase 3 operating point. The active evidence-to-state mapping is
now refined by [Phase 3.5](phase35-boundary-refinement.md), while propagation, graph representation,
shared result persistence and authorization remain as described here. Its thresholds/results below
are historical baseline measurements, not the current runtime decision configuration.

Phase 3 is implemented. The Phase 2 sparse contextual graph is the only live inference source.
Views 5 and 6 consume the same persisted inference object. View 5 currently shows a compact
result summary and research details; Boundary Spectrum is Phase 4. Teach Next, counterfactual
teaching, sensitivity, stability, and stopping/sufficiency claims are not implemented.

## Algorithm

The foundation is hard-clamped graph semi-supervised propagation, following
[Zhu, Ghahramani, and Lafferty (2003)](https://www.cs.cmu.edu/~zhuxj/pub/zgl.pdf), adapted with
discounting and explicit abstention. This is a research assumption, not a safety or calibration claim.

Let W be the existing Phase 2 symmetric weighted CSR adjacency and P = D⁻¹W. Supporting
teachers have fixed evidence (1,0); counterexamples have fixed evidence (0,1). Start all other
nodes at (0,0). For untaught nodes, iterate:

```text
F_U(t+1) = alpha * (P_UU F_U(t) + P_UL Y_L)
F_L(t+1) = Y_L
alpha = .98
```

The two columns remain separate include/exclude support. They are never normalized to sum to
one: missing evidence mass and distance decay remain observable. The support balance is
include minus exclude. Scores are uncalibrated evidence, not confidence or calibrated probabilities.

Stop when the largest absolute update is ≤1e-8, up to 1,000 iterations. Untaught cases abstain
on non-convergence; teachers remain fixed. Isolated/disconnected cases have zero support.
With no teaching, every case is unresolved. Sparse multiplication uses O(E) per iteration and
O(E+N) storage, with no dense all-pairs similarity computation in live inference.

Connection strength is the maximum product of existing graph edge weights along a path to
that teaching class, computed by multi-source Dijkstra over negative log weights. A path cannot
cross an opposite-class teacher. This guards against row normalization making a single weak
edge appear overwhelmingly supportive; it is not a second classifier or a feature recomputation.

The following defaults were fixed **before evaluation** in `inference_config.yaml` and were
not changed after seeing gold-derived results:

| Rule | Threshold |
| --- | ---: |
| Minimum winning support, two-sided | .20 |
| Minimum absolute support balance, two-sided | .15 |
| Include share of total available evidence | .90 |
| Exclude share of total available evidence | .85 |
| Winning-class graph connection, two-sided | .60 |
| Support, one-sided | .30 |
| Graph connection, one-sided | .75 |

All relevant checks must pass. Include uses stricter dominance because false inclusion can
change correct annotations. Supporting-only inference can suggest inclusion or abstain and
always has zero exclude support. Counterexample-only inference is symmetric. Opposing
support without sufficient dominance remains unresolved. These rules provide conservative
abstention structurally; the evaluation below does **not** establish acceptable false-inclusion rates.

Structured header/task/surface/table conditions remove ineligible nodes and their edges before
propagation, without changing the cached Phase 2 graph. Teachers conflicting with conditions
are rejected. Unsupported structured fields/operators fail explicitly. Natural-language conditions
remain stored advisory intent and never execute, even if they contain a recognized field name.

Teaching IDs must belong to the graph's dataset/task/normalized-mention population. The old
heuristic accepted out-of-population teachers from the review region; the live endpoint now
rejects that transfer. Repair/task/seed and saved-boundary version are checked. No lexical expansion
or cross-mention authorization is introduced. The graph remains k=15 with Phase 2 weights/gates.

## Shared result, persistence, and governance

`BoundaryInference` contains nodes, independent support columns, balance, evidence mass,
connection strengths, suggestion/reason/teaching role, eligibility, full population IDs, teaching IDs,
conditions, exact repair binding, convergence information, runtime, and model/feature/encoder/
representation/graph versions and parameters. Its content key binds graph, repair, teaching,
conditions/eligibility, and decision configuration. Boundary IDs/versions remain proposal metadata.

The existing immutable `BoundaryProposal.parameters` JSON stores the complete inference;
the API exposes it as one typed top-level object. Legacy suggestions are a compatibility projection
of that object; old similarity scores are null rather than relabeling propagation as pairwise
similarity. The frontend reads inference nodes for Views 2/5/6 and machine consequence inputs.
It never falls back to a second margin result. Proposal responses stale against repair, teaching,
conditions, region/boundary version, or generation are hidden. Authorization edits do not retrain
the model. No teachers are derived from include/exclude/defer/undecided states.

Suggestions and even clamped teaching do not authorize membership. Existing explicit case
acceptance, previewed bulk acceptance, protected include/exclude/defer decisions, local undo,
versioned saves/history, optimistic locking, and transactional correction apply/undo remain.
Saving still executes no repair. Full-population suggestions may exceed the capped review region;
this phase does not expand the existing authorization API beyond that region.

An optional `inference_proposal_id` on save links the exact immutable proposal to append-only
boundary provenance, validated against repair, teaching, conditions, region and boundary version.
Provenance records model/feature/encoder versions, graph/representation keys/configuration,
parameters and full population IDs. Authorization/status-only revisions carry the reference forward;
changed teaching/repair/conditions require a new reference and retain earlier events. No migration
is needed because existing proposal/event JSON columns hold this data. Reconstructing old
representations still requires retaining Phase 2 cache/source artifacts; their hashes alone cannot
recover deleted context. The existing execution path still lacks an exact saved-boundary binding.

Embeddings, representations, and adjacency reuse Phase 2 persistent caches. Inference is
recomputed for changed teaching; there is no additional inference cache or provider/network call.
The existing process-shared preparation lock and manual eviction policy remain.

## Offline comparison

The old `MultiSignalSimilarity` strongest-example/margin implementation was extracted unchanged
into `margin_baseline.py`: original TF-IDF/lexical/structural/candidate/prediction channels and
original YAML weights and thresholds. Runtime proposal generation no longer imports this baseline.
The evaluation script never fits or searches parameters.

Runtime-only SHA256 ordering selected 20 complete populations per size stratum (small 5–29,
medium 30–99, large ≥100) before gold access. Of 60 sampled populations, 37 contained error
seeds and contributed 3,802 distinct cases; 23 had no error seed and are listed in raw results.
There were 77 concrete oracle-correct repair scenarios, up to one per wrong-entity/over-link/
under-link error type per population. Each was evaluated with nested k=1/2/3 teaching, making
231 paired comparisons. Here **k means number of teachers; graph k remains 15**.
Additional teachers were chosen by deterministic random ordering, not uncertainty or Teach Next.
Their labels simulate a correct human oracle and remain inside the offline harness.

Inputs were published GRASP predictions plus available per-case cached ranker candidates,
raw rows and schemas, using the same Phase 2 representation/builder. Live candidate-cache and
prediction edits can differ from this snapshot. Gold is read only from `ground_truth/cea.parquet`
inside the evaluation script. All accepted URIs are honored; NIL requires an explicit NIL label.
Missing/unsupported labels fail instead of silently becoming NIL.

Metrics simulate **explicit acceptance of every likely-include**, without authorizing/executing
anything. Affected IDs have a changed prediction. The gold affected scope is initially incorrect
cases that this exact entity/NIL would repair. Benefit is incorrect→correct; damage is
correct→incorrect. False inclusion of an already incorrect case still reduces precision, even when
it creates no counted damage. Unresolved is measured across all cases, with held-out values
excluding teachers. Counts are across repeated scenarios, not unique corpus corrections.

| Algorithm | Affected precision | Recall | Benefit | Damage | Unresolved | Median inference | p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original margin | 75.99% | 27.55% | 652 | 81 | 92.20% | 4.79 ms | 17.51 ms |
| Clamped graph | 52.14% | 61.85% | 1,464 | 267 | 78.37% | 6.25 ms | 22.96 ms |

Across 25,152 case-scenario evaluations. Excluding teaching cases (24,690 evaluations):

| Algorithm | Affected precision | Recall | Benefit | Damage | Unresolved |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original margin | 65.44% | 18.53% | 390 | 81 | 93.92% |
| Clamped graph | 47.21% | 57.10% | 1,202 | 267 | 79.84% |

One-sided behavior and additional teaching:

| Algorithm | Teachers | Precision | Recall | Benefit | Damage | Unresolved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Margin | 1 | 62.95% | 24.33% | 192 | 21 | 96.11% |
| Margin | 2 | 81.23% | 26.87% | 212 | 30 | 92.18% |
| Margin | 3 | 84.93% | 31.43% | 248 | 30 | 88.31% |
| Graph | 1 | 40.47% | 70.22% | 554 | 130 | 80.19% |
| Graph | 2 | 56.13% | 61.47% | 485 | 70 | 79.25% |
| Graph | 3 | 73.91% | 53.87% | 425 | 67 | 75.68% |

Unexpected behavior: graph inference recovered substantially more repairs but caused more
hypothetical damage and lower precision. Under-link scenarios were particularly weak (26.29%
precision, 167 damage versus margin 59.20%, zero damage). Homogeneous graph scenarios had
100% precision and zero damage; exceptions caused all graph damage. Increasing teachers
improved graph precision/damage aggregates but reduced recall/benefit; individual outcomes are
not monotonic. All 231 graph runs converged. These results do not reproduce or supersede earlier
oracle-conditional k=1 claims from a different evaluation mechanism/sample.

This is one fixed sample/seed/dataset with oracle-correct repair/teaching, not a held-out parameter
selection study, production safety evidence, or the Phase 7 A–G ablation suite. Parameters stayed
unchanged after these results. Future research could test action-specific compatibility and better
contextual exception separation on a separate development split. Teach Next/sensitivity remain
future phases, without implementation here.

## Runtime profile

CPU macOS 26.3 arm64; local ONNX configuration unchanged from Phase 2. Ten one-supporting-example
runs per complete population, with the first canonical case as teacher and no gold access:

| Population | N | Graph inference median/max | Old margin median | Warm disk graph/representation preparation | Empty-cache preparation | Source load |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 12 years a slave | 13 | 2.05 / 3.28 ms | 1.00 ms | 5.13 ms | 1,034.60 ms | 721.78 ms |
| labour | 209 | 14.91 / 16.36 ms | 5.99 ms | 11.62 ms | 1,527.08 ms | 438.91 ms |
| united states | 561 | 31.27 / 33.85 ms | 19.44 ms | 30.27 ms | 5,190.26 ms | 736.12 ms |

First-population preparation includes 860.85 ms model setup. Inference took 153/553/565
iterations. The 561-case one-sided profile suggested only its teacher: a large graph does not
guarantee sufficient evidence from one arbitrary example. The comparison sample used actual
error teachers and therefore has different scope behavior.

Graph timing reuses prepared adjacency; the original margin rebuilds its TF-IDF/dense similarities
per call, matching the previous endpoint. These are component measurements, not HTTP/render
latency. Source loading, database materialization/condition checks, 400-ms frontend debounce,
preparation locks, and cold encoding can dominate interaction time. The live endpoint currently
retrieves source population twice; no sub-100-ms end-to-end claim is made.

Raw measured results: [comparison JSON](benchmarks/phase3-boundary-inference.json) and
[latency JSON](benchmarks/phase3-boundary-latency.json). Repeat from `backend/`:

```bash
.venv/bin/python scripts/evaluate_boundary_inference.py
.venv/bin/python scripts/profile_boundary_inference.py
```

## Validation

Required backend Ruff/full pytest, frontend lint/unit/build, and browser workflow were run.
Final results: 174 backend tests and 30 frontend tests passed; Ruff, frontend lint/build, and the
one browser workflow passed. The build retains its existing bundle-size warning. New coverage checks clamping, multi-hop
support, two-sided conflict/dominance, stricter include decisions, weak-edge normalization,
isolation, no/counter-only/supporting-only teaching, empty populations, non-convergence,
condition masks, invalid teaching/configuration, deterministic result identity, forbidden gold/
authorization fields, immutable graph provenance and stale proposal versions. Offline tests verify
benefit/damage/affected/held-out formulas and the preserved baseline. Frontend tests deliberately
make compatibility suggestions disagree with graph nodes and check shared keys/counts and
independent authorization. The browser verifies layout bounds, previewed bulk acceptance,
protected exclusions and saving without execution. A preexisting async entity-control test now
waits for the button, avoiding a race; a new evidence label was moved into a tooltip after the
browser detected horizontal overflow.

Runtime inference accepts only the whitelisted Phase 2 graph plus explicit human teaching/action/
conditions; no gold/correctness/oracle/risk channel is accessible. It reads only case IDs from graph
features. The evaluation module is under `scripts/`, never imported by the application. Runtime
schemas reject extra authorization/evaluation keys and Phase 2 poison-field/Parquet isolation
tests continue to run. This is field and code-path isolation; it does not mean the server filesystem
has no offline gold artifacts or that offline simulated teaching labels were not oracle-derived.

## Files changed

Backend:

- `app/boundary_graph/inference.py`, `inference_config.yaml` (new), `__init__.py`, `service.py`.
- `app/real_data/proposals.py`, `margin_baseline.py` (new).
- `app/schemas.py`, `app/api/routes.py`, `app/repair_boundaries/service.py`.
- `scripts/evaluate_boundary_inference.py`, `profile_boundary_inference.py` (new), `profile_boundary_graph.py`.
- `tests/test_boundary_inference.py`, `test_boundary_inference_evaluation.py` (new), `test_real_data_boundary.py`.

Frontend:

- `src/types/index.ts`, `src/api/client.ts`.
- `src/components/BoundaryInspectionView.tsx`, `RepairBoundaryView.tsx`.
- `src/features/repair-boundary/BoundaryEditorPage.tsx`, `BoundaryEditorPage.test.tsx`, `RealBoundaryEditorPage.test.tsx`.
- `src/test/boundaryInferenceFixture.ts` (new), `e2e/boundary-editor.spec.ts`.

Documentation/artifacts:

- `README.md`, `docs/decisions.md`, `docs/repair-boundary-workflow.md`, `docs/research-log/phase2-boundary-graph.md`.
- `docs/research-log/phase3-boundary-inference.md`, `docs/research-log/benchmarks/phase3-boundary-inference.json`, `phase3-boundary-latency.json` (new).
- Browser-refreshed `docs/screenshots/repair-boundary-editor/{region-view,contextual-inspection,boundary-editing,saved-boundary}.png`.
