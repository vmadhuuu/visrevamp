# Does a modern graph propagation operator beat frozen `poisson_hybrid`?

**Phase 42. Offline operator benchmark.** Queue selection, multi-repair behaviour, reviewer
budget accounting and the interface are unchanged. The frozen Phase 36 operating point is the
baseline and was not retuned.

## Question

> Can a modern graph propagation mechanism recover more of the known propagation headroom than
> the current frozen `poisson_hybrid` method, without increasing collateral damage?

## Answer

**Marginally yes, and the margin is not where it was expected.**

Selective (gated) message passing recovers **+42 net cells on held-out, +3.0 points of recall,
at a slightly *lower* harm rate** — a real but modest gain, 95% CI [+2, +93]. Heterophily-aware
signed propagation gives the lowest damage of any method but its net gain is not statistically
distinguishable from zero. A stronger learned multi-track operator is **decisively worse**.

More importantly, the diagnostic that motivated the phase does not survive contact with the
data: **propagation is never the sole reason a recoverable cell goes unrepaired.** Of the 939
recoverable cells the frozen mechanism leaves unrepaired, **0** are blocked by the propagation
layer alone, while 414 (44%) are blocked by an authorization gate that rejects a cell the
propagation layer was already willing to include.

---

## 1. Setup

### Scope

The benchmark runs over the **923 populations where the frozen reviewer evidence actually
produces a repair**, not all 2,838. On the remaining 1,915 there is no error for the seed
judgment to find, so no operator has anything to propagate. Split follows Phase 40:
**555 development / 368 held-out**.

Every operator sees an identical graph, identical reviewer evidence (same seed cell, same
correction, same second judgment) and identical downstream decision gates. Only the support
computation — and, for the gated variant, the edge weights — changes.

### Correctness gate

Before any alternative was trusted, the transcription of `inference.py` and `refinement.py`
was validated against the recorded corpus scan:

> **net 2,803 vs 2,803 recorded; 0 per-population mismatches across all 923 populations.**

### Metrics

*Recoverable* means a cell that is currently wrong and for which the reviewer's single
correction is accepted by gold — the cells this repair could fix. Recall against that set is
also the **current-scope oracle ceiling recovery**, since perfect propagation under the same
reviewer evidence would repair exactly those cells.

## 2. The three alternatives

| | Mechanism | Motivation |
|---|---|---|
| **Gated** | A logistic model over the five channel similarities plus the fused weight estimates P(endpoints share a gold entity), trained on development edges only. Edges below threshold are blocked. Everything downstream is unchanged. | Selective message passing — decide whether an edge should propagate at all (DropEdge, Rong et al. ICLR 2020; learned edge sparsification) |
| **Signed heterophily** | `A_signed = A · (2p − 1)`, solved on the signed Laplacian `D̄ − A_signed` with `D̄ = diag(Σ|A_signed|)`, which stays PSD. Compatible neighbours attract, incompatible ones repel. Reachability still uses the unsigned graph, isolating the support change. | Explicitly separate compatible from incompatible neighbours (Kunegis et al. SDM 2010; H2GCN, Zhu et al. NeurIPS 2020) |
| **Two-track adaptive order** | Positive and negative mass are propagated on separate tracks across 4 hops; the 8 resulting quantities are recombined by coefficients learned on development. Drops in as a support replacement so the same gates apply. | Multi-track / adaptive-order propagation with sign-free coefficients (GPR-GNN, Chien et al. ICLR 2021) |

### Selection rule, declared before held-out was opened

> Maximize development net benefit **subject to harm rate ≤ baseline harm rate.**

This operationalizes "without increasing collateral damage" as a hard constraint rather than a
trade-off resolved after seeing results.

### Development grid

Baseline on development: net 1,749, harm rate 0.0377, recall 0.7472.

| Method | Config | Net | Harm | Recall |
|---|---|---|---|---|
| Gated | hard, τ=0.3 | 1,796 | 0.0388 ✗ | 0.7686 |
| **Gated** | **hard, τ=0.5** ← frozen | **1,805** | **0.0322** | **0.7665** |
| Gated | hard, τ=0.7 | 1,760 | 0.0283 | 0.7439 |
| Gated | soft (weight by p) | 1,275 | 0.0016 | 0.5240 |
| **Signed** | **any scale** ← frozen | **1,763** | **0.0301** | **0.7468** |
| Two-track | dominance 0.50–0.90 | 1,359 | 0.0455 ✗ | 0.5860 |
| **Two-track** | **dominance 0.95** ← frozen | **1,201** | **0.0316** | **0.5096** |

Two configurations exceeded the baseline harm rate and were excluded by the rule.

**The signed variant's `scale` parameter is a no-op**, and this is structural rather than a bug:
`poisson_support` normalizes the signed solution by its own spread over untaught nodes, so
scaling the Laplacian by *c* scales the potential by *1/c* and cancels exactly. All three scale
values produce byte-identical results.

## 3. Held-out results

368 populations, 1,406 recoverable cells. Frozen, single pass, no retuning.

| Operator | Newly correct | Broken | Net | Harm rate | Precision | Recall / ceiling recovery | ms/pop |
|---|---|---|---|---|---|---|---|
| Frozen `poisson_hybrid` | 1,083 | 29 | 1,054 | 0.0257 | 0.9610 | 0.7703 | 1.8 |
| **Gated** | **1,125** | 29 | **1,096** | **0.0249** | **0.9640** | **0.8001** | 2.1 |
| Signed heterophily | 1,098 | **23** | 1,075 | **0.0202** | **0.9665** | 0.7809 | 2.5 |
| Two-track adaptive order | 822 | 24 | 798 | 0.0277 | 0.9492 | 0.5846 | 0.9 |

### Is the gain real?

Paired bootstrap over held-out populations, 2,000 resamples:

| Operator | Net difference | 95% CI | P(no gain) | Populations better / worse |
|---|---|---|---|---|
| **Gated** | **+42** | **[+2, +93]** | **0.022** | 18 / 7 |
| Signed heterophily | +21 | [0, +57] | 0.133 | 2 / 0 |
| Two-track adaptive order | −256 | [−393, −130] | 1.000 | 22 / 44 |

Gated is distinguishable from the baseline; signed is not. Note the gated effect rests on 25
populations out of 368 — it is a narrow effect, not a broad lift.

### Corpus F1

| | F1 |
|---|---|
| GRASP baseline | 0.7570 |
| Repairing held-out populations only, frozen operator | 0.7694 |
| Repairing held-out populations only, gated | 0.7699 |
| All 923 populations, frozen operator (1,846 judgments) | 0.7900 |
| All 923 populations, gated (development component threshold-selected) | 0.7911 |

**The operator change is worth about +0.001 F1.** Stated plainly so it is not oversold.

![Operator comparison](benchmarks/phase42-operators/operator-comparison.png)

## 4. Critical subsets — does it fix the actual failure modes?

### Homogeneous populations: no

175 held-out populations where every cell shares one gold entity, 835 recoverable cells.

| Operator | Newly correct | Broken | Recall | Missed |
|---|---|---|---|---|
| Frozen | 773 | 0 | 0.9257 | 62 |
| Gated | 770 | 0 | 0.9222 | 65 |
| Signed | 773 | 0 | 0.9257 | 62 |
| Two-track | 542 | 0 | 0.6491 | 293 |

On the 20 populations the baseline specifically **under-propagates** (184 recoverable cells),
the frozen operator recovers 0.6630 and **no alternative improves it** — gated is slightly
worse at 0.6522, signed is identical.

### Heterogeneous populations: yes, this is the entire gain

193 held-out populations with multiple gold entities, 571 recoverable cells.

| Operator | Newly correct | Broken | Net | Harm rate | Recall | Missed |
|---|---|---|---|---|---|---|
| Frozen | 310 | 29 | 281 | 0.0819 | 0.5429 | 261 |
| **Gated** | **355** | 29 | **326** | **0.0730** | **0.6217** | **216** |
| Signed | 325 | **23** | 302 | **0.0634** | 0.5692 | 246 |
| Two-track | 280 | 24 | 256 | 0.0741 | 0.4904 | 291 |

Gated adds **+45 net here** against **−3 on homogeneous populations**, which is the whole +42.
This is exactly the predicted heterophily effect and it is the one prediction that held.

### Damage cases: signed wins

The 8 held-out populations where the baseline breaks something (47 recoverable cells):

| Operator | Newly correct | Broken | Net | Recall |
|---|---|---|---|---|
| Frozen | 43 | 29 | 14 | 0.9149 |
| Gated | 38 | 23 | 15 | 0.8085 |
| **Signed** | **43** | **23** | **20** | **0.9149** |

**Signed propagation removes 6 of 29 broken cells while losing no recall at all.** Gated
achieves the same damage reduction but pays 5 correct repairs for it. If the objective were
damage minimization rather than net yield, signed would be the right choice.

### Weak / disconnected components: no

22 held-out populations, 69 recoverable cells. Recall is 0.3623 (frozen), 0.3913 (gated),
0.3623 (signed), 0.3913 (two-track). Essentially unchanged. Disconnection is a graph-construction
problem, not an operator problem.

## 5. What actually blocks a recoverable cell

Across all 923 populations the frozen mechanism leaves **939 recoverable cells unrepaired**.
Attributing each to the gates it fails (a cell may fail several):

| Gate | Fails it | Share | **Sole cause** | Share |
|---|---|---|---|---|
| `local_consistency` ≥ 0.95 | 810 | 86.3% | **302** | **32.2%** |
| `relative_support` ≥ 0.94 | 499 | 53.1% | 50 | 5.3% |
| **propagation (`base_include`)** | 462 | 49.2% | **0** | **0.0%** |
| `connection` | 289 | 30.8% | 62 | 6.6% |
| `has_neighbors` | 75 | 8.0% | 0 | 0.0% |

**Not one of the 939 cells is blocked by propagation alone.** Every cell the propagation layer
declines to include is also rejected by at least one authorization gate. Conversely 414 cells
(44%) are blocked purely by authorization thresholds on cells propagation already accepted.

This does not make the operator irrelevant — `local_consistency` is computed from the
propagation layer's own labels, so the two are coupled, and that coupling is precisely how
gated propagation earned its +42. But it does bound what any operator change can achieve.

### The named case: `rpi`

`rpi` is in **development**, so it is not in the held-out figures above. It is a clean example
of the pattern.

- 68 cells, **all sharing one gold entity**; 55 currently wrong; the correction is accepted for
  **all 68**.
- Frozen operator repairs **23 of 55**. Gated repairs 23. Signed repairs 23.
- Of the 32 blocked recoverable cells: `base_include` is **True** for all 32,
  `local_consistency` is **1.000** for all 32, connection passes for 31.
- **All 32 are blocked solely by `relative_support ≥ 0.94`** — their relative support is
  0.853–0.900.

`rpi` is one-sided teaching, so clamped propagation applies and support decays with population
size; on a 68-cell population the ratio to peak lands just under the threshold. **This is a
threshold calibration failure, not a propagation failure**, which is why all three modern
operators return exactly 23.

## 6. Conclusions

1. **Selective message passing gives a real but small improvement**: +42 net, +3.0 points of
   recall, at a lower harm rate, 95% CI [+2, +93], P(no gain) = 0.022. It satisfies the
   no-added-damage constraint.
2. **The gain is entirely on heterogeneous populations** (+45) and is slightly negative on
   homogeneous ones (−3). The heterophily hypothesis was correct about *where* the problem is.
3. **Signed heterophily propagation is the better damage-reducer**: 29 → 23 broken cells with
   identical recall on the damage cases, and the lowest harm rate overall. Its net gain is not
   statistically distinguishable from zero.
4. **The stronger learned operator is much worse** (−256 net, recall 0.585 vs 0.770). Replacing
   a scale-free propagation rule with a supervised node classifier lost more than it gained,
   and it lost most on the homogeneous populations the current method handles well.
5. **No operator fixes homogeneous under-propagation or weak-component recall.** Those were two
   of the three named failure modes and both are untouched.
6. **Propagation is never the sole blocker.** 0 of 939 unrepaired recoverable cells; 44% are
   blocked purely by authorization thresholds. Within current scope, the binding constraint is
   the decision layer, not the operator.
7. **Answering the main question directly**: replacing the classical Poisson operator with a
   modern heterophily-aware mechanism improves repair recall by about 3 points and does preserve
   low collateral damage — but it is not material at the corpus level (+0.001 F1), and it does
   not address the failure modes that account for most of the remaining within-scope headroom.

## 7. What this suggests next — not tested here

The gate attribution points at `local_consistency` (sole cause for 32.2% of blocked cells) and
`relative_support` (the entire `rpi` failure). Both are thresholds frozen in Phase 36 against a
different operator.

**Re-tuning them was not attempted.** Doing so now, having seen held-out, would be selection on
held-out. It needs a fresh split, and it should be framed as authorization calibration rather
than as a propagation change.

## 8. Caveats

1. **The alternatives received development-selected thresholds; the baseline stayed frozen**,
   per the instruction to use it unchanged. This favours the alternatives. That gated wins only
   narrowly, and two-track loses badly, should be read with that advantage in mind.
2. **Oracle-reviewer simulation throughout** (`docs/decisions.md` entry 120).
3. **Single held-out pass per frozen operator.** The bootstrap is an uncertainty estimate on
   that measurement, not model selection.
4. **The gated effect rests on 25 of 368 populations** (18 better, 7 worse).
5. **Edge compatibility is trained on gold-derived labels** (do two endpoints share a gold
   entity). This is legitimate development-time supervision, but a deployed system would need
   that model to transfer to unseen mention populations, which is what the held-out pass tests.
6. **Populations with fewer than 5 occurrences and multi-repair scenarios are excluded**, as
   instructed.
7. **Runtime differences are immaterial** at this scale: 0.9–2.5 ms per population.

## Artifacts

- `docs/research-log/benchmarks/phase42-operators/operator-comparison.{png,svg,pdf}`
- `docs/research-log/benchmarks/phase42-operators/operator-results.json` — development grid, frozen
  configurations, held-out metrics, per-population outcomes for every operator
- `docs/research-log/benchmarks/phase42-operators/critical-subsets.json` — subset tables and paired bootstrap
- `docs/research-log/benchmarks/phase42-operators/gate-attribution.json` — the 939-cell blocking analysis
- `docs/research-log/benchmarks/phase42-operators/scripts/` — `phase42_cache` (graph and evidence cache),
  `phase42_methods` (validated transcription of the frozen mechanism), `phase42_variants`
  (the three alternatives), `phase42_run`, `phase42_subsets`, `phase42_gates`
