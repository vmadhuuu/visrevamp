# Phase 3.5: conservative graph-inference refinement

Phase 3.5 is implemented. The active candidate is **graph + conservative support/connection/local
agreement gates**, selected on development populations and frozen before held-out evaluation.
Phase 2 features, encoder, graph edges and k=15 are unchanged. Phase 3 hard-clamped propagation
is unchanged. Views 5 and 6 still receive the same persisted inference object. No frontend files,
visualization, Phase 4, Teach Next, sensitivity or automatic authorization were implemented here.

On the new held-out sample, precision improves from margin's 57.06% to 69.59%, recall from
39.95% to 42.60%, and hypothetical damage decreases from 18 to 10. This recovers **11.33% of
the original graph's recall gain** over margin. The improvement is modest and differs substantially
by subgroup. These baselines are measured on new disjoint populations, so they are not the prior
Phase 3 sample's 75.99% margin result.

The graph representation remains the source of truth. For each untaught original graph include
candidate, all these conditions must pass:

| Signal | Two-sided inclusion | Supporting-only inclusion |
| --- | ---: | ---: |
| Absolute include support | ≥ .30 | ≥ .60 |
| Include minus exclude support | ≥ .35 | ≥ .35 |
| Include share of available evidence | ≥ .90 | ≥ .90 |
| Maximum-product path to supporting teaching | ≥ .75 | ≥ .85 |
| Weighted positive neighborhood agreement | ≥ .80 | ≥ .80 |
| Eligible existing graph neighbors | ≥ 1 | ≥ 1 |

The mapping can only retain graph candidates or demote them to unresolved; it cannot promote
original graph unresolved cases. Clamped human supporting/counterexample evidence remains fixed,
even for isolated teachers, and still grants no authorization. No teachers/non-convergence retain
the original abstention rules. Supporting-only inference never creates exclusion evidence.
Counterexample-only behavior has the same stricter one-sided support/connection gates.
Exclusion retains the original negative dominance/balance checks and adds support ≥.30,
connection ≥.75, weighted negative agreement ≥.50, and an existing eligible neighbor.

Local agreement uses at most the **15 strongest existing incident edges** after eligibility masking;
canonical case IDs resolve ties. Union graph degree can exceed 15; no edges are invented.
A neighbor contributes to a class only with class support ≥.30, signed balance ≥.15 and class
dominance ≥.90. Agreement is class-neighbor edge weight divided by **all selected edge weight**.
Weak/uncertain neighbors count against agreement. These neighborhood classes are computed from
clamped propagated evidence, not gold, authorization or final machine suggestions. This avoids a
recursive final-label rule but does not make the signal independent of diffusion: a consistently
wrong cluster can still pass. These are uncalibrated evidence scores, not confidence probabilities.

Four decision families are available and compared offline: conservative graph alone; graph with a
veto whenever the original margin method says likely-exclude; graph with explicit positive-similarity
and positive-negative margin thresholds; and strict intersection with original margin likely-include.
Each hybrid starts with the conservative graph gates. Supporting-only explicit margin gating never
uses a threshold below the original .62; .62/.70 were tested. Strict intersection cannot recover
members outside margin's original include set. Hybrids change only machine inclusion, never human
state or graph edges. Their auxiliary original TF-IDF/multi-signal scores use exact N×teachers
semantic cosines instead of dense N×N storage, preserving the legitimate-input heuristic decisions.
Only explicit scalar runtime fields enter this auxiliary representation; nested evaluation metadata
is not stringified. The selected graph-only runtime variant does not compute margin scores.

Development and held-out sets contain **whole normalized mention populations**, not scenarios.
All 60 previously exposed Phase 3 populations plus the three latency-profile mentions are assigned
to development. Fresh runtime mentions are SHA256 ordered with `phase35-population-split-v1`
within small (5–29), medium (30–99), large (≥100); up to 60 fresh mentions per stratum alternate
development/held-out. Only 17 fresh large populations remain after earlier exposure. The manifest
was saved before gold access: **131 development / 68 held-out**, with zero mention overlap.
Held-out contains 30 small, 30 medium and eight large populations. Error-bearing populations are
74 development / 36 held-out, covering 6,474 / 2,452 distinct cases. Populations with no error seed
(57 / 32) are listed and excluded from repair scenarios, rather than credited with success.

The development sweep evaluates 1,512 configurations: support .30/.45/.60, balance
.20/.35/.50, dominance .90/.95, connection .75/.85, local agreement .50/.80, crossed with the
four families; explicit hybrid thresholds additionally use positive similarity .45/.52/.60,
margin 0/.09/.18, and supporting-only similarity .62/.70. Neighborhood evidence thresholds,
neighbor count and exclusion gates are fixed, not swept. One-sided support is at least .60 and
connection at least .85. Propagation/representation/baseline thresholds are not tuned.

The pre-held-out selection rule requires both all-case **and nonteacher** precision at least
margin's, damage no greater than margin's, and recovery of ≥10% of the raw graph nonteacher
recall gain. Then maximize nonteacher recall, minimize damage, maximize precision, prefer the
simpler family on exact ties, and resolve remaining ties by config hash. Development has 1,480
safety-feasible points, 128 meeting the recall target. The simpler support variant wins a tie with
margin veto. The initial development selection and final simplicity tie-break selection are both
retained; both precede held-out evaluation. Runtime YAML was frozen from that selection.
Held-out validates selection/split hashes; no held-out threshold sweep or post-result retuning occurs.

Development outcomes for the selected points:

| Method | Precision | Recall | Benefit | Damage | Unresolved | Likely-includes | Median ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Existing margin | 72.87% | 27.19% | 1,190 | 105 | 91.39% | 2,179 | 3.94 |
| Original graph | 53.16% | 57.03% | 2,496 | 525 | 77.04% | 7,723 | 5.33 |
| Conservative graph | 81.67% | 34.20% | 1,497 | 57 | 90.75% | 2,987 | — |
| Graph + margin veto | 81.67% | 34.20% | 1,497 | 57 | 90.75% | 2,987 | — |
| Graph + margin gate | 84.12% | 18.64% | 816 | 14 | 94.99% | 1,204 | — |
| Graph ∩ margin include | 96.97% | 16.82% | 736 | 8 | 95.51% | 986 | — |

The active support/veto development point retains 23.51% of raw graph's recall gain. Excluding
teachers, selected precision/recall are 74.41%/25.33% versus margin's 60.20%/17.37% and raw
graph's 47.33%/51.23%. The explicit hybrid gate and intersection are development safety-feasible
but miss the specified recall-gain target. They are retained as frozen comparators, not chosen on
held-out results. Development comprises 151 action seeds × nested 1/2/3 teaching = 453 scenarios.

Held-out results comprise 62 action seeds × nested 1/2/3 teaching = **186 paired scenarios**.
Published GRASP predictions and available cached ranker candidates are the same observable input
types as Phase 3. Up to one seed per wrong-QID/over-link/under-link per population is selected by
fixed ordering. Concrete correct repairs and additional randomly ordered teaching labels are oracle
supplied **only in the evaluator**. All accepted entity URIs are honored; explicit NIL is required,
and missing gold fails. This evaluates correct repair/teaching, not fallible users or Teach Next.

Precision/recall refer to **changed predictions** among likely-includes and the initially wrong
cases repairable by the exact selected correction. Benefit is wrong→correct; damage is
correct→wrong. Wrong→another wrong lowers precision without being counted as damage.
Likely-includes can also contain unchanged predictions. Counts repeat cases across teaching/action
scenarios; they are not unique corpus repairs. No acceptance, authorization or repair was executed.
Unresolved fraction is across evaluated cases, not only the repairable set.

All-case held-out outcomes (15,186 case-scenario observations):

| Method | Precision | Recall | Benefit | Damage | Unresolved | Likely-includes | Median ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Existing margin | 57.06% | 39.95% | 513 | 18 | 85.40% | 1,541 | 2.92 |
| Original graph | 54.34% | 63.32% | 813 | 129 | 73.55% | 3,201 | 4.34 |
| Conservative graph | 69.59% | 42.60% | 547 | 10 | 87.44% | 1,364 | 5.08 |
| Graph + margin veto | 69.59% | 42.60% | 547 | 10 | 87.44% | 1,364 | 7.89 |
| Graph + margin gate | 70.97% | 29.13% | 374 | 0 | 90.94% | 832 | 8.10 |
| Graph ∩ margin include | 70.86% | 28.97% | 372 | 0 | 91.23% | 788 | 7.92 |

Teachers excluded (14,814 observations; primary operating-point selection perspective):

| Method | Precision | Recall | Benefit | Damage | Unresolved | Likely-includes | Median ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Existing margin | 43.40% | 27.74% | 296 | 18 | 87.55% | 1,284 | 2.92 |
| Original graph | 46.60% | 55.86% | 596 | 129 | 75.39% | 2,944 | 4.34 |
| Conservative graph | 58.00% | 30.93% | 330 | 10 | 89.63% | 1,107 | 5.08 |
| Graph + margin veto | 58.00% | 30.93% | 330 | 10 | 89.63% | 1,107 | 7.89 |
| Graph + margin gate | 50.65% | 14.71% | 157 | 0 | 93.22% | 575 | 8.10 |
| Graph ∩ margin include | 50.32% | 14.53% | 155 | 0 | 93.52% | 531 | 7.92 |

The veto yields identical decisions on development and held-out, so its extra computation provides
no measured safety/recall benefit. Explicit margin gate/intersection have zero measured damage,
but lower nonteacher precision and recall than the selected graph gate. Their all-case precision is
slightly higher, reflecting the influence of fixed teachers; they do not meet the recall objective.
All propagation runs converged. Additional teaching is not assumed to improve every metric.

Population size, all-case held-out results. There are nine small, 20 medium and seven large
error-bearing populations, producing 42/102/42 scenarios respectively:

| Group | Method | Precision | Recall | Benefit | Damage | Unresolved | Likely-includes | Median ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| large | Existing margin | 27.00% | 47.94% | 128 | 13 | 88.37% | 782 | 7.00 |
| large | Original graph | 34.76% | 54.68% | 146 | 5 | 81.43% | 1,245 | 10.60 |
| large | Conservative graph | 33.02% | 26.59% | 71 | 1 | 93.15% | 315 | 12.77 |
| medium | Existing margin | 92.60% | 32.54% | 288 | 3 | 82.45% | 597 | 2.85 |
| medium | Original graph | 60.77% | 60.90% | 539 | 97 | 61.54% | 1,680 | 4.22 |
| medium | Conservative graph | 83.83% | 41.02% | 363 | 5 | 79.82% | 835 | 5.08 |
| small | Existing margin | 85.09% | 73.48% | 97 | 2 | 56.77% | 162 | 1.19 |
| small | Original graph | 67.72% | 96.97% | 128 | 27 | 39.39% | 276 | 1.57 |
| small | Conservative graph | 81.88% | 85.61% | 113 | 4 | 51.92% | 214 | 1.91 |

Homogeneous versus exception-bearing, all-case held-out results. Homogeneous means **every
population gold label accepts this exact scenario correction**, not a runtime available field:

| Group | Method | Precision | Recall | Benefit | Damage | Unresolved | Likely-includes | Median ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| exception bearing | Existing margin | 44.06% | 33.44% | 304 | 18 | 87.27% | 984 | 3.29 |
| exception bearing | Original graph | 39.07% | 48.18% | 438 | 129 | 81.58% | 1,586 | 4.72 |
| exception bearing | Conservative graph | 49.79% | 26.07% | 237 | 10 | 91.54% | 559 | 5.36 |
| homogeneous | Existing margin | 100.00% | 55.73% | 209 | 0 | 74.07% | 557 | 2.44 |
| homogeneous | Original graph | 100.00% | 100.00% | 375 | 0 | 24.81% | 1,615 | 3.65 |
| homogeneous | Conservative graph | 100.00% | 82.67% | 310 | 0 | 62.52% | 805 | 4.68 |

Wrong-QID / over-link / under-link, all-case held-out results:

| Group | Method | Precision | Recall | Benefit | Damage | Unresolved | Likely-includes | Median ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| over link | Existing margin | 95.53% | 48.72% | 171 | 0 | 86.24% | 432 | 3.40 |
| over link | Original graph | 56.30% | 54.70% | 192 | 7 | 78.68% | 632 | 4.55 |
| over link | Conservative graph | 80.61% | 22.51% | 79 | 1 | 93.16% | 182 | 5.16 |
| under link | Existing margin | 39.58% | 31.00% | 133 | 8 | 85.90% | 580 | 2.44 |
| under link | Original graph | 52.77% | 62.24% | 267 | 58 | 70.51% | 1,474 | 4.38 |
| under link | Conservative graph | 68.00% | 43.59% | 187 | 0 | 87.97% | 552 | 5.26 |
| wrong qid | Existing margin | 54.43% | 41.47% | 209 | 10 | 84.29% | 529 | 2.95 |
| wrong qid | Original graph | 54.55% | 70.24% | 354 | 64 | 73.27% | 1,095 | 4.24 |
| wrong qid | Conservative graph | 68.04% | 55.75% | 281 | 9 | 82.92% | 630 | 4.74 |

Supporting-only versus two-sided, all-case held-out results (not equivalent to exactly one teacher):

| Group | Method | Precision | Recall | Benefit | Damage | Unresolved | Likely-includes | Median ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| supporting only | Existing margin | 72.21% | 42.58% | 330 | 5 | 87.03% | 987 | 2.77 |
| supporting only | Original graph | 54.88% | 89.16% | 691 | 128 | 62.36% | 2,863 | 4.41 |
| supporting only | Conservative graph | 76.50% | 55.87% | 433 | 9 | 85.80% | 1,080 | 5.23 |
| two sided | Existing margin | 41.40% | 35.95% | 183 | 13 | 83.77% | 554 | 3.44 |
| two sided | Original graph | 51.48% | 23.97% | 122 | 1 | 84.77% | 338 | 4.16 |
| two sided | Conservative graph | 51.82% | 22.40% | 114 | 1 | 89.08% | 284 | 4.74 |

The aggregate target is met, but small/medium precision is below margin's, and exception-bearing
recall falls from 33.44% to 26.07%. Large precision remains low (33.02%) despite low measured
damage: many false positives replace an already wrong annotation with another wrong entity.
Over-link precision/recall is worse than margin. Supporting-only damage decreases from original
graph's 128 to nine, but still exceeds margin's five. Wrong-QID accounts for nine of the selected
ten damaging repairs. These are material limits to safe-boundary claims, not reasons to retune on
the final set. The data cover one dataset/ordering with repeated, correlated scenarios and only
seven error-bearing held-out large populations; further claims need new untouched populations.

Raw graph recall gains are **primarily coverage gains**. Excluding teachers, raw graph has 2,944
likely-includes versus margin's 1,284; unresolved drops from 87.55% to 75.39%, while affected
members grow from 682 to 1,279. It recovers 596 versus 296 correct repairs, but damage rises
from 18 to 129. Graph-only affected additions number 874, containing 365 correct repairs and
127 damaging repairs; margin-only has 277, 65 correct repairs and 16 damaging repairs.
The shared 405 affected members contain 231 correct repairs and two damaging repairs.

For a coverage-controlled check, each identical scenario is limited to min(graph affected count,
margin affected count), omitting teachers. Ranking uses graph include support/balance or margin
positive-similarity/margin, with canonical-ID ties and no gold ranking. Both have **406 affected
members**: graph finds 227 correct repairs (55.91% precision, three damage), margin finds 232
(57.14%, two damage). Thus this check shows no graph quality gain at equal budget. It is descriptive,
not a causal proof or the only possible ranking. Algebraically recall = precision × affected/gold-scope;
raw graph's nonteacher recall doubles with 1.88× affected coverage and only 1.07× precision.
In contrast, the refined graph has fewer likely-includes and **higher** unresolved than margin,
yet more correct repairs: the modest retained gain reflects selection, not merely more decisions.

Measured precision–recall–damage operating points are available as
[all-case curves](benchmarks/phase35/operating-points.svg) and
[nonteacher curves](benchmarks/phase35/operating-points-nonteacher.svg), with PNG/PDF exports
beside them. Development panels show nondominated measured configurations, and held-out panels
show only frozen points. The full 1,512-point sweep is retained, including dominated points.

Runtime is measured on macOS 26.3 arm64 using a prepared Phase 2 graph. Selected variants time
the actual shared-result wrapper, including propagation, nearest-neighborhood evidence, hybrid
scores when needed, config validation/hashing and DTO construction. Source loading, cold encoding,
DB/HTTP and rendering are excluded. Overall selected median/p95 are **5.08 / 17.43 ms**, versus
margin's 2.92 / 15.49 ms and original graph's 4.34 / 12.41 ms. Size-specific medians are in the
table above. Margin's optimized N×teachers implementation means these latency figures should
not be directly equated with the historical dense baseline timings. A repeat held-out run after
scalar-field isolation/check improvements preserved every decision with the same frozen config.
Phase 2 persistent embedding/representation/graph caches are reused unchanged. Inference and
local agreement recompute per proposal; there is no new inference cache or provider/network call.

Gold isolation is preserved: live inference receives the existing whitelisted graph, explicit human
teaching/repair/conditions and fixed thresholds. Neither neighborhood evidence nor decisions read
correctness, accepted URIs, population heterogeneity, gold error type or authorization. Hybrids read
only explicit runtime scalar context/prediction/candidate fields. Gold artifacts and oracle labels are
loaded only by offline scripts and retained only in benchmark reports, never attached to runtime
features, graph caches, inference schemas or runtime config. Thresholds are development-selected
research parameters; they are not per-case gold-derived runtime features or calibrated confidence.
Teaching/authorization persistence, preview, save-without-execute, version locking, provenance and
undo continue through the existing shared-object path with updated model/config identity.

Validation: **201 backend / 30 frontend tests pass**, backend Ruff and frontend ESLint pass, and
frontend production build passes. The 27 added tests cover weak connections despite high diffusion,
absolute support, weighted mixed neighborhoods, deterministic nearest edges, one-sided strictness,
clamps/no-teaching/empty graphs, never promoting unresolved nodes, distinct hybrid gates, exact
sparse/dense margin parity, nested-gold poison isolation, result identity/shared DTO support,
population split disjointness/prior exposure, development precision/damage/nonteacher selection,
unmet-target reporting, and frozen selection/manifest tamper checks. The existing API/provenance
regression uses the new model version. Two default parallel frontend runs timed out in an existing
workflow and the unfinished test interfered with the next test's state. All 30 pass with
`npm test -- --no-file-parallelism`, preserving the default 5-second timeout and every assertion.
The long workflow completes in 3.47 seconds in that run. A preceding serial run with a 15-second
budget also passed; the final run confirms no increased timeout is needed. No frontend test/config
files changed. The production build reports the existing >500-kB chunk advisory.

Changed runtime files: `backend/app/boundary_graph/refinement.py` (new),
`backend/app/boundary_graph/decision_config.yaml` (new), `backend/app/real_data/proposals.py`,
`backend/app/real_data/margin_baseline.py`, and `backend/app/schemas.py`.
Tests: `backend/tests/test_boundary_refinement.py` (new),
`backend/tests/test_boundary_refinement_evaluation.py` (new),
`backend/tests/test_real_data_boundary.py` (model identity assertion).
Offline scripts: `backend/scripts/evaluate_boundary_refinement.py` and
`backend/scripts/plot_boundary_refinement.py` (new).
Documentation: this report, `README.md`, `docs/decisions.md`, `docs/repair-boundary-workflow.md`,
historical Phase 3 report pointer;
artifacts under `docs/research-log/benchmarks/phase35/`: split/development/sweep/initial-selection/frozen-selection/
held-out JSON and six curve exports. No frontend source changes or database migration.

Reproduce evaluation from `backend/` (local encoder and real benchmark files required):

```bash
.venv/bin/python scripts/evaluate_boundary_refinement.py --stage development
# Review/freeze selection.json; changing runtime YAML is a separate implementation decision.
.venv/bin/python scripts/evaluate_boundary_refinement.py --stage held_out
MPLCONFIGDIR=/private/tmp/visrevamp-matplotlib python3 scripts/plot_boundary_refinement.py
```

The plotting script uses local Matplotlib to read aggregate JSON only; it is not a runtime
dependency. Split/selection keys, source signatures, graph/encoder/baseline settings, scenario-level
metrics and all subgroup summaries are recorded in the JSON artifacts. Development/full reruns
recreate selection from development, never held-out, and do not update runtime YAML automatically.

Recommendation: use **conservative graph gating** as the provisional Phase 4 candidate, since it
meets the prespecified aggregate target without the redundant margin veto. Keep support, opposing
evidence, connectivity, local agreement and abstention visible when Phase 4 is authorized. Treat
exceptions, supporting-only teaching and low-precision large populations as research gaps. Future
decision improvements could test stronger direct-teacher corroboration or independent local margin
evidence on new development/final populations; this implementation adds neither those rules nor
visualization, active teaching, sensitivity or a sufficiency claim. **Do not proceed to Phase 4
automatically.**
