# Can reviewer feedback improve where the next judgment goes?

**Phase 41. Controlled offline diagnostic, not an interface implementation.** The frozen
propagation mechanism, multi-repair behaviour and the interface are unchanged. The Phase 40
development/held-out split and the stricter 2-judgments-per-population-opened effort model
are carried over unmodified.

## Question

Phase 40 established that static pre-review ranking can tell *whether* a population contains a
repairable error (held-out AUC 0.906) but not *how much* it is worth (Spearman 0.410), and that
this fails precisely at 3–5 opportunities. So:

> Can a small number of reviewer decisions serve two purposes at once — repairing annotations,
> and improving where the remaining budget is allocated?

## Answer

**Yes, but only for the very next decision, and the benefit reverses by five populations.**

| k | Static | Adaptive | Paired difference over 500 held-out subsamples |
|---|---|---|---|
| 1 | 0 | 0 | 0.00 — identical by construction, no feedback yet |
| 2 | 0 | **19** | **+13.76**, better in **362/500** subsamples, worse in **0** |
| 3 | 0 | **19** | **+7.70**, better in 203, worse in **1**, tied 296 |
| 5 | 19 | 19 | −0.84, better in 13, worse in 45 |
| 10 | 40 | **26** | **−5.79**, better in 84, worse in **343** |
| 25 | 107 | **98** | **−3.17**, better in 177, worse in 309 |

Reviewer feedback carries real, transferable signal, and at two and three populations it is
close to unambiguous — in 500 subsamples of held-out it never once made k=2 worse. Applied
persistently it becomes harmful: by ten populations it degrades allocation in 69% of subsamples.

---

## 1. What the reviewer is allowed to observe

This is the load-bearing design decision, so it is stated exactly. Opening a population costs
2 judgments, which in the simulated interaction are:

1. inspect the first wrong prediction in the population and supply the corrected entity;
2. judge one further case as supporting or contradicting that correction.

After authorization the reviewer therefore observes:

| Observable | Used by the adaptive selector |
|---|---|
| Whether the inspected prediction was wrong (a repair session formed at all) | ✓ |
| The reviewer-supplied replacement entity | available, not used by the frozen method |
| Whether the second case supported or contradicted propagation | available, not used |
| **The size of the resulting repair region** (cells the authorized repair changed) | ✓ **frozen signal** |

The reviewer does **not** observe `helped`, `hurt` or net benefit, because those require gold on
every affected cell. Those remain evaluation-only and are never fed back. Nothing whatsoever is
revealed about unopened populations.

## 2. The adaptive method

Deliberately simple and interpretable: **nearest-neighbour residual correction on top of the
frozen Phase 40 score.**

```
score(j) = static_score(j) + α · ( Σ_{i opened} 1[j ∈ kNN(i)] · residual_i ) / Σ_{i opened} 1[j ∈ kNN(i)]

residual_i  = log1p(observed region size of i) − model-expected log1p region size of i
```

In words: when an opened population produces a smaller repair region than its features
predicted, its nearest unopened lookalikes are demoted; when it produces a larger one, they are
promoted. Neighbours are the k nearest populations in the standardized 38-feature Phase 40
space. `α = 0` reproduces the static policy exactly.

The expected-region model predicts an **observable** quantity, so a deployed system could fit it
the same way. It is fit on development only.

## 3. Selecting the method on development only

A grid over α ∈ {0, 0.5, 1, 2, 4}, neighbours ∈ {5, 15, 50} and signal ∈ {wrong, region, both},
scored on **200 independent development pools of held-out size (1,105)**.

**Two corrections were necessary for this comparison to mean anything.**

*Out-of-fold scoring.* A first attempt scored development pools with a static model fit on those
same populations. That is in-sample: it reported 93 net cells at k=3 where held-out gives 0, and
left no room for any adaptive effect to appear. All development static scores are now 5-fold
out-of-fold.

*Repeated pools.* Phase 40's central weakness was that a single k=3 number is a three-population
sample. Averaging over 200 pools makes the development comparison resolvable.

| Config (α, neighbours, signal) | k=2 | k=3 | k=5 | k=10 | k=25 | Δ vs static at k=3 |
|---|---|---|---|---|---|---|
| **(1.0, 5, region)** ← frozen | 6.13 | **22.41** | **62.55** | 90.97 | 180.22 | **+6.67** |
| (1.0, 5, both) | 6.13 | 22.41 | 62.49 | 90.69 | 183.54 | +6.67 |
| (1.0, 15, region) | 6.13 | 22.41 | 60.85 | 90.22 | 175.86 | +6.67 |
| (2.0, 5, region) | 5.96 | 21.55 | 56.23 | 95.00 | 176.57 | +5.80 |
| (0.0, —, —) **static** | 4.72 | 15.74 | 52.73 | 89.33 | 188.17 | 0.00 |

Development preferred adaptive, and preferred the **graded** signal (repair-region size) over the
binary one (was it wrong). `α = 1.0`, 5 neighbours, region signal was frozen and held-out was
then opened once.

## 4. Held-out results

Held-out is 1,105 populations. Random is 2,000 permutations. Nothing below was tuned.

### Cumulative net repair yield

| k | Budget | Random | Size desc. | Static | **Adaptive** | Oracle |
|---|---|---|---|---|---|---|
| 1 | 2 | 0.9 | 1 | 0 | **0** | 34 |
| 2 | 4 | 1.8 | 3 | 0 | **19** | 66 |
| 3 | 6 | 2.7 | 3 | 0 | **19** | 85 |
| 5 | 10 | 4.7 | 10 | 19 | **19** | 119 |
| 10 | 20 | 9.7 | 14 | 40 | **26** | 195 |
| 25 | 50 | 23.9 | 18 | 107 | **98** | 358 |

### Net corrections per judgment

| k | 1 | 2 | 3 | 5 | 10 | 25 |
|---|---|---|---|---|---|---|
| Size descending | 0.500 | 0.750 | 0.500 | 1.000 | 0.700 | 0.360 |
| Static | 0.000 | 0.000 | 0.000 | 1.900 | 2.000 | 2.140 |
| **Adaptive** | 0.000 | **4.750** | **3.167** | 1.900 | 1.300 | 1.960 |
| Oracle | 17.000 | 16.500 | 14.167 | 11.900 | 9.750 | 7.160 |

At four judgments the adaptive policy returns **4.75 net corrections per judgment**, its best
efficiency anywhere, and more than twice the static policy's best at any budget.

### Oracle-headroom recovery

| k | 1 | 2 | 3 | 5 | 10 | 25 |
|---|---|---|---|---|---|---|
| **Adaptive** | −2.8% | **26.7%** | **19.8%** | 12.5% | 8.8% | 22.2% |
| Static | −2.8% | −2.9% | −3.3% | 12.5% | **16.4%** | **24.9%** |
| Size descending | 0.2% | 1.8% | 0.4% | 4.6% | 2.3% | −1.8% |

### Resulting CEA F1 over all 84,907 targets

| k | Static | Adaptive | Oracle |
|---|---|---|---|
| 3 | 0.7570 | 0.7572 | 0.7580 |
| 5 | 0.7572 | 0.7572 | 0.7584 |
| 25 | 0.7582 | 0.7581 | 0.7612 |

GRASP baseline is 0.7570. **These budgets do not move corpus F1 in any practically meaningful
way, and that should be stated plainly rather than dressed up.** Twenty-five populations is 50
judgments against 84,907 targets. The contribution of this phase is about how the first few
decisions are allocated, not about the benchmark number.

![Adaptive curves](benchmarks/phase41-adaptive/adaptive-curves.png)

## 5. Does reranking actually change the choices?

Yes, immediately. The adaptive and static sequences diverge at **step 2**, and overlap only
21 of 25 populations by k=25.

| Step | Static pick | Net | Adaptive pick | Net |
|---|---|---|---|---|
| 1 | `c100 mk ii` | 0 | `c100 mk ii` | 0 |
| 2 | `1d c` | 0 | **`north down`** | **19** |
| 3 | `tolentino` | 0 | `start` | 0 |
| 4 | `north down` | 19 | `marcos` | 0 |
| 5 | `start` | 0 | `1d c` | 0 |
| 8 | `janata dal` | **14** | `the entrance` | 0 |

## 6. Why it helps early and hurts late

The mechanism is directly inspectable. `c100 mk ii` is the first pick under both policies. The
region model expected `log1p(region) = 1.10`; the reviewer opened it and observed a region of
**0**. Residual = **−1.10**, which demotes its five nearest neighbours:

| `c100 mk ii`'s 5 nearest held-out populations | Size | Region | Net |
|---|---|---|---|
| `1d c` | 14 | 0 | 0 |
| `tolentino` | 16 | 0 | 0 |
| `estrada` | 19 | 0 | 0 |
| `fernando lopez, sr.` | 13 | 0 | 0 |
| `lopez` | 18 | 1 | 1 |

Four of the five are worthless and the fifth is worth 1. The static policy had `1d c` and
`tolentino` queued at steps 2 and 3. **Two judgments spent on one population correctly wrote off
a whole neighbourhood of lookalikes**, and the adaptive policy reached `north down` (net 19) two
steps earlier. This is exactly the intended behaviour, and it is worth 19 cells at k=2.

The same mechanism is what breaks it later. Residuals accumulate and are never discounted, so a
population that merely resembles an early miss stays suppressed. By step 8 the adaptive policy
has demoted `janata dal` (net 14) — which static picks — in favour of `the entrance` (net 0).
The correction that is informative about the immediate next choice becomes a persistent bias
against a region of feature space that was only ever sampled once.

**Feedback is locally informative and globally over-confident.** One observation justifies
skipping five lookalikes; it does not justify writing off that neighbourhood for the rest of the
session.

## 7. Conclusions

1. **Two reviewer judgments do measurably improve where the third and fourth go.** At k=2 the
   adaptive policy beats static in 362 of 500 held-out subsamples and loses in none.
2. **The transferable signal is repair-region size, not error presence.** Development chose the
   graded observable over the binary one, which fits Phase 40's finding that magnitude — not
   detection — is the binding constraint.
3. **The benefit reverses.** By k=10 adaptive is worse in 69% of subsamples. Reported as found;
   no attempt was made to tune until it stopped reversing.
4. **A negative observation is more actionable than a positive one.** The decisive event was
   learning that a population was *worthless* and writing off its neighbours, not learning that
   one was valuable.
5. **Development transferred at k=3 and failed at k=5.** Development predicted +6.67 at k=3 and
   +9.81 at k=5; held-out subsampling gave +7.70 and −0.84. The k=3 prediction held; the k=5 one
   did not.
6. **The answer to the phase question is a qualified yes.** A small number of reviewer decisions
   can serve both purposes — but on this evidence the second purpose has a horizon of roughly one
   to two subsequent decisions, not a session.
7. **Corpus F1 is untouched at these budgets** (0.7570 → 0.7572 at k=3). Any framing of this work
   should be about reviewer allocation under scarcity, not benchmark improvement.

## 8. What was deliberately not done

The obvious next move is a **decaying or confidence-weighted residual** — trust feedback strongly
for the next one or two choices, then let it fade. The crossover in §4 suggests it directly.

**It was not tested, and testing it now would be contaminated.** The idea is motivated entirely
by having seen the held-out crossover; running a decay grid on development and reporting the
winner would be selection informed by held-out knowledge, which is the exact failure mode the
safeguards exist to prevent. If pursued, it needs a fresh split.

## 9. Caveats

1. **Oracle-reviewer simulation throughout** (`docs/decisions.md` entry 120). Every correction
   assumes a reviewer who supplies the correct gold entity immediately. No claim about human
   reviewer accuracy or speed is made or supported.
2. **The k=2 and k=3 results rest on a small number of decisive events**, principally reaching
   `north down` early. The subsampling spread is one-sided and strong, but it is one-sided about
   a mechanism that fires rarely.
3. **Single frozen configuration, single held-out pass.** The subsampling in §4 is an uncertainty
   estimate on that one measurement, not model selection.
4. **The entity and support/contradict observables were available but unused** by the frozen
   method. A method using them might behave differently.
5. **Effort accounting is the stricter Phase 40 model** — 2 judgments per population opened,
   including zero-yield populations — so figures are not comparable to phases before 40.
6. **Populations with fewer than 5 occurrences are excluded**, as in all prior phases.

## Artifacts

- `docs/research-log/benchmarks/phase41-adaptive/adaptive-curves.{png,svg,pdf}` — budget curves and the
  paired subsampling difference
- `docs/research-log/benchmarks/phase41-adaptive/heldout-results.json` — every held-out number, both full
  selection sequences, and the subsampling distribution
- `docs/research-log/benchmarks/phase41-adaptive/development-selection.json` — the full 37-config development
  grid with paired differences against static
- `docs/research-log/benchmarks/phase41-adaptive/scripts/` — `adaptive_core` (policy and observability
  contract), `adaptive_dev` (development selection), `adaptive_heldout` (frozen evaluation),
  `adaptive_plot`
