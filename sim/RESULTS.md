# Offline policy simulation results

## Experiment and ceilings

The corrected full sweep ran on all 84,907 MAmmoTab25 annotations with five seeds, human-effort
budgets 2, 5, 10, 15, 25, 40, 75, 150, 300, and 600, and compute budgets 0, 100, 500, and 2,000.
No annotations were subsampled. Published GRASP is the initial state: **64,272 correct and 20,635
incorrect annotations (75.697%)**. The absolute **benefit ceiling is 20,635** and absolute
**damage ceiling is 64,272**.

Human effort uses unequal configured costs. AI verification is only a proposal: a reviewer must
inspect and authorize any state change. Gold NIL participates in accuracy, oracle decisions,
repairs, and affected-set precision/recall. A scoped NIL correction uses repair authorization and
teaching costs; `nil()` remains the cheaper single-cell action. The decision log and `summary.json`
separately count `actions_nil` and `actions_scoped_nil_repair` for every policy, human budget,
compute budget, and seed.

The main verifier probability remains the random-control Terra calibration, **29/116 = 0.25**.
The 116 cached targeted outputs are supplemental only: the targeted first pass was correct on
10/116 and targeted-plus-verifier on 20/116. They are not mixed into the main runs.

## Corrected headline result

Values are means over five seeds and the four compute panels. The winner is the same in each
compute panel.

| Effort | Winner | Net benefit | Next-best deployable policy |
|---:|---|---:|---|
| 5 | Label-blind risk (`confidence`) | **1.0** | Random, 0.8 |
| 15 | `size_greedy` | **39.0** | Label-blind risk, 4.0 |
| 40 | `size_greedy` | **44.0** | Label-blind risk, 10.0 |

The policies do **not converge** through 600 effort units. At 600, mean net benefit is 272.0 for
size-greedy, 180.0 for confidence, 89.6 for random, 67.0 for uniform reannotation, and -6.0 for
adaptive.

### Fixes per effort unit

This table uses benefit divided by actual effort spent. The leverage ratio divides that rate by
the requested cell-only reference of 0.5 fixes per effort unit (one inspect plus one authorization).

| Effort | Policy | Fixes/effort | Leverage vs 0.5× reference |
|---:|---|---:|---:|
| 5 | Adaptive | 0.500 | 1.000× |
| 5 | Confidence | 0.200 | 0.400× |
| 5 | Random | 0.167 | 0.333× |
| 5 | Size greedy | 0.000 | 0.000× |
| 5 | Uniform reannotate | 0.000 | 0.000× |
| 15 | Adaptive | 0.400 | 0.800× |
| 15 | Confidence | 0.276 | 0.552× |
| 15 | Random | 0.125 | 0.250× |
| 15 | Size greedy | **2.600** | **5.200×** |
| 15 | Uniform reannotate | 0.052 | 0.103× |
| 40 | Adaptive | 0.177 | 0.354× |
| 40 | Confidence | 0.256 | 0.513× |
| 40 | Random | 0.141 | 0.283× |
| 40 | Size greedy | **1.107** | **2.214×** |
| 40 | Uniform reannotate | 0.172 | 0.344× |

Adaptive's positive fix rate does not imply positive net benefit: scope damage makes its net
benefit -4, 3, and -18 at efforts 5, 15, and 40.

## NIL reachability and three-class outcomes

All repair-capable policies now accept an oracle NIL decision. A dedicated all-over-link corpus
test establishes nonzero benefit for random, confidence, uniform reannotation, adaptive, and
size-greedy. In the real low-budget sweep, selection still matters: adaptive happened not to
select an over-link by effort 40, while size-greedy authorized one scoped NIL repair by effort 15.
Confidence's new over-link-aware ordering uses seven single-cell NIL actions and fixes seven
over-links by effort 40. Zero observed adaptive NIL actions is therefore an empirical selection
result, not an unreachable action type.

| Effort | Policy | Wrong-QID benefit | Over-link benefit | Under-link benefit | Damage: gold QID | Damage: gold NIL |
|---:|---|---:|---:|---:|---:|---:|
| 5 | Adaptive | 1.0 | 0.0 | 1.0 | 0.0 | 6.0 |
| 5 | Confidence | 1.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 5 | Random | 0.4 | 0.2 | 0.2 | 0.0 | 0.0 |
| 5 | Size greedy | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 5 | Uniform reannotate | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 15 | Adaptive | 3.0 | 0.0 | 3.0 | 3.0 | 0.0 |
| 15 | Confidence | 2.0 | 2.0 | 0.0 | 0.0 | 0.0 |
| 15 | Random | 1.0 | 0.6 | 0.2 | 0.0 | 0.0 |
| 15 | Size greedy | 18.0 | 1.0 | 20.0 | 0.0 | 0.0 |
| 15 | Uniform reannotate | 0.55 | 0.0 | 0.0 | 0.0 | 0.0 |
| 40 | Adaptive | 3.0 | 0.0 | 4.0 | 3.0 | 22.0 |
| 40 | Confidence | 3.0 | 7.0 | 0.0 | 0.0 | 0.0 |
| 40 | Random | 2.8 | 2.0 | 0.8 | 0.0 | 0.0 |
| 40 | Size greedy | 20.0 | 1.0 | 23.0 | 0.0 | 0.0 |
| 40 | Uniform reannotate | 2.25 | 1.5 | 1.4 | 0.0 | 0.0 |

Metric damage applies to initially correct annotations, so it cannot itself be assigned to one of
the three initial-error classes. It is instead broken down by the damaged annotation's gold
decision.

## Confidence fairness fix and remaining blind spot

The added label-blind over-link term applies only to non-NIL GRASP predictions and combines Luna
predicting NIL, Luna being unresolved, and an empty candidate set. It uses no gold-derived field.
The fairness fix changes the confidence baseline as follows:

| Effort | Net before | Net after | Over-link benefit before | Over-link benefit after |
|---:|---:|---:|---:|---:|
| 2 | 1 | 1 | 0 | 0 |
| 5 | 2 | 1 | 0 | 0 |
| 10 | 4 | 3 | 0 | 1 |
| 15 | 6 | 4 | 0 | 2 |
| 25 | 8 | 4 | 0 | 2 |
| 40 | 11 | 10 | 0 | 7 |

This is a fairness/correctness trade rather than a performance improvement: the scorer reaches
over-links but slightly reduces total net benefit on this budget grid. No coefficient was tuned
against these outcomes.

| Error class | Count | Mean risk percentile | Median percentile | Fraction in top decile |
|---|---:|---:|---:|---:|
| Wrong-QID | 8,448 | 0.657 | 0.678 | 0.135 |
| Over-link | 8,160 | 0.658 | 0.811 | 0.389 |
| Under-link | 4,027 | 0.685 | 0.712 | 0.000 |

The term repairs the original over-link blind spot, but the percentile audit exposes a different
one: no under-link falls in the top risk decile despite the class having the highest mean
percentile. The full distribution is plotted in `risk_score_percentiles_by_error_class.pdf`.

## Stratified scope benchmark

The benchmark samples 100 erroneous annotations from each of eight non-empty cells crossing
population size (2–4, 5–9, 10–49, 50+) with gold homogeneity, for 800 unique annotations at fixed
seed 20260915. `scope_benchmark.csv` reports per-cell precision and recall for cell-only,
propagate-all at every τ, GRASP safe propagation, and boundary teaching at every τ/k.

The critical **50+ heterogeneous** cell is:

| Scope | Parameters | Precision | Recall |
|---|---|---:|---:|
| Propagate all | τ=0.80 | 0.865 | 0.307 |
| Propagate all | τ=0.90 | 0.891 | 0.298 |
| Propagate all | τ=0.95 | 0.905 | 0.296 |
| Propagate all | τ=1.00 | 0.674 | 0.175 |
| GRASP safe propagate | published flag | 0.988 | 0.216 |
| Boundary taught | τ=0.90, k=1 | 1.000 | 0.262 |
| Boundary taught | τ=0.90, k=3 | 0.909 | 0.320 |
| Boundary taught | τ=0.90, k=5 | 0.909 | 0.320 |
| Boundary taught | τ=0.90, k=8 | 0.901 | 0.322 |

The precision column above is a macro average over seeds. It must not be interpreted as the
precision of the combined affected set. For boundary-taught τ=.90, k=3 in the 50+ heterogeneous
cell, the corresponding micro precision is **285/794 = 0.359**: 509 selected annotations are
outside their seed's gold scope, and 10/100 seeds have precision below 0.5. A separate hard-case
audit that requires both gold classes inside each τ=.80 teaching pool obtains **98/740 = 0.132**
micro precision at k=3 and **97/710 = 0.137** at k=5. These are different estimands, not
contradictory recomputations of one statistic; member-level safety claims must use the micro
affected-set result.

At matched-or-better mean precision than GRASP safe propagation, boundary teaching's best recall
gain is:

| Size | Gold homogeneity | GRASP precision/recall | Matched boundary setting | Recall gain |
|---|---|---|---|---:|
| 2–4 | Homogeneous | 1.000 / 0.422 | τ=.80, k=1: 1.000 / 0.651 | +0.229 |
| 2–4 | Heterogeneous | .995 / .830 | τ=.80, k=1: 1.000 / .900 | +0.070 |
| 5–9 | Homogeneous | 1.000 / .164 | τ=.80, k=1: 1.000 / .460 | +0.296 |
| 5–9 | Heterogeneous | .997 / .673 | τ=.80, k=1: 1.000 / .767 | +0.094 |
| 10–49 | Homogeneous | 1.000 / .072 | τ=.80, k=1: 1.000 / .184 | +0.112 |
| 10–49 | Heterogeneous | .995 / .385 | τ=.80, k=3: 1.000 / .472 | +0.087 |
| 50+ | Homogeneous | 1.000 / .065 | τ=.80, k=1: 1.000 / .142 | +0.077 |
| 50+ | Heterogeneous | .988 / .216 | τ=.80, k=1: 1.000 / .267 | **+0.051** |

Across the stratified sample, the fraction of precision errors landing on gold-NIL targets is 0%
for cell-only and GRASP safe propagation; propagate-all is 12.3%, 15.9%, 12.4%, and 0% at τ=.80,
.90, .95, and 1.00. Boundary-taught is 0% for k=1; across τ values it ranges 0.8–14.2% for k=3,
0.8–10.6% for k=5, and 0.6–9.7% for k=8. Thus the added NIL-likeness features reduce but do not
eliminate NIL-bearing false inclusions at larger k.

## Corpus-scale damage projection

This analysis is independent of reviewer budget. It authorizes one correct seed repair in every
repairable recurring population, then applies each scope. There are 2,572 such populations.

| Scope | τ | k | Total affected | Benefit | Damage | Damage gold NIL | Damage gold QID | Net |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Cell only | — | 0 | 2,572 | 2,572 | 0 | 0 | 0 | 2,572 |
| Propagate all | .80 | 0 | 5,429 | 4,235 | 40 | 7 | 33 | 4,195 |
| Propagate all | .90 | 0 | 4,991 | 4,100 | 26 | 7 | 19 | 4,074 |
| Propagate all | .95 | 0 | 4,762 | 3,998 | 23 | 7 | 16 | 3,975 |
| Propagate all | 1.00 | 0 | 2,410 | 2,021 | 8 | 0 | 8 | 2,013 |
| GRASP safe propagate | — | 0 | 2,897 | 2,691 | 8 | 0 | 8 | 2,683 |
| Boundary taught | .90 | 1 | 4,760 | 4,063 | 0 | 0 | 0 | 4,063 |
| Boundary taught | .90 | 3 | 5,086 | 4,090 | 152 | 8 | 144 | 3,938 |
| Boundary taught | .90 | 5 | 5,188 | 4,094 | 194 | 8 | 186 | 3,900 |
| Boundary taught | .90 | 8 | 5,261 | 4,094 | 194 | 8 | 186 | 3,900 |

The k=1 row is an oracle-taught harness result, not evidence that a deployed depth-3 tree is
generally safe. Of 2,572 populations, 2,522 have no gold counterexample in the τ=.90 pool and use
the harness's no-counterexample fallback. In the remaining 50 mixed pools, one positive and one
negative cannot split a tree configured with `min_samples_leaf=2`, so only the forcibly restored
seed is selected. This explains the reproducible 4,063 fixes and zero damage. The row is valid for
that exact oracle setup but must not be used as a runtime-model or general boundary-teaching
headline.

The projection reverses the budget-limited impression that all damage is gold-NIL: corpus-wide,
most collateral damage is to initially correct gold-QID annotations. Teaching with k=1 is the
safe/high-recall point in this implementation; k≥3 expands recall only slightly while admitting
many more false positives.

## Does propagate-all damage grow with effort?

Yes, but only in the supplemental range. Size-greedy, which uses propagate-all at τ=.90, has zero
damage through 150 effort units, then two damaged annotations at 300 and 600. Benefit grows to 194
and 274 respectively, so net benefit remains positive. The corpus projection shows that this
delayed onset is a selection effect, not evidence that propagation is intrinsically safe.

## Adaptive versus size-only targeting

After the NIL correction fix, adaptive selects gold-heterogeneous populations for 2/2, 4/4, and
5/5 unique inspected populations at efforts 5, 15, and 40. Size-greedy selects 3/3, 9/9, and
18/24. Among populations with an authorized scoped repair, adaptive is heterogeneous for 2/2,
4/4, and 4/4; size-greedy is 0/0, 3/3, and 8/8.

Adaptive's corrected net benefits are **-4, 3, and -18** at efforts 5, 15, and 40. The old numbers
are not carried forward. Its label-blind expected-precision estimator still fails to offset the
population-size term early enough: it selects heterogeneous populations even more consistently
than leverage-only ranking, and its scope damage erases its fixes.

## Sensitivity analyses

At effort 40, moving the compute budget from 500 to 2,000 yields no positive improvement at any
tested verifier probability. For uniform reannotation, mean net benefit is 6.8→6.8 at
`p_strong_correct=.25`, 9.2→8.2 at .50, and 13.2→13.2 at .75. The other four policies are unchanged
because their effort-40 result does not benefit from additional verification. The original
compute-saturation finding therefore holds at all three probabilities.

Imperfect-reviewer sensitivity uses compute budget 500 and headline budgets only. With reviewer
error 0%, 5%, and 10%, the winning net benefits at efforts 5/15/40 are confidence 1.0/size-greedy
39.0/size-greedy 44.0; confidence .8/size-greedy 33.4/size-greedy 42.2; and confidence .4/
size-greedy 22.6/size-greedy 39.6. With cannot-decide rates 0%, 10%, and 20%, the same winners
remain; size-greedy is 39.0, 39.0, 38.6 at effort 15 and 44.0, 44.2, 44.0 at effort 40. All policy,
rate, and headline-budget cells are in `reviewer_sensitivity.csv` and `summary.json`.

## Reference line and surprises

The dashed plotting reference is now labeled **“Oracle ranking, cell-only scope”** everywhere. It
uses gold only to rank inspections, is explicitly non-deployable, and is not described as a
ceiling on scoped policies.

Three findings stand out. First, making confidence over-link-aware improves class coverage but
slightly lowers its net benefit, showing why fairness fixes should not be chosen by aggregate gold
performance. Second, the risk score's under-link top-decile rate is zero even though under-links
have the highest mean percentile. Third, additional boundary examples are not monotonically safer:
k=1 is conservative and damage-free in the corpus projection, while k≥3 produces more damage for
little additional benefit. These are simulation findings under configured costs and reviewer
models, not fabricated user-study measurements.
