# Pre-review population selection: can a non-gold selector recover oracle headroom?

**Phase 40. Diagnostic and predictive, not a mechanism change.** The frozen propagation
operating point (`docs/benchmarks/phase36-authorization/frozen-operating-point.json`) was
neither modified nor retuned. No interface change was made.

## Question

The multi-repair diagnostic (`docs/research-log/multi-repair-region-diagnostic.md`) showed a large gap
between the order a reviewer would actually work in and the order an oracle would choose.
That gap is only interesting if something achievable can close it. So:

> How much of the oracle-selection headroom can a selector that sees **no gold labels, no
> realized repair yield and no oracle net benefit** recover under 3–5 repair opportunities?

## Answer

**At 3 opportunities, none that this experiment can demonstrate. At 5 opportunities, about
12%. At 25 opportunities, about 25%.**

The selector is strong at deciding *whether* a population contains a repairable error
(held-out AUC **0.906**) and weak at deciding *how much* it is worth (Spearman **0.410**
among populations that yield anything). At small budgets only magnitude matters, so the
part the selector is good at does not help.

---

## 1. Setup

### Population universe and accounting

| | |
|---|---|
| Mention populations with ≥5 occurrences | 2,838 |
| Development / held-out | 1,733 / 1,105 |
| Held-out populations yielding any repair | 362 (32.8%) |
| Held-out populations that do net harm | 6 |
| Total held-out net available | 1,054 cells |
| Judgments charged per population opened | **2, whether or not anything is found** |

**The 2-judgments-always rule is stricter than earlier documents.** `docs/research-log/end-to-end-repair-evaluation.md`
and `docs/research-log/multi-repair-region-diagnostic.md` charged effort only for populations that produced
a repair session. That accounting lets a selector rank empty populations highly at no cost,
which would make this experiment vacuous, since avoiding empty populations is a large part of
what a selector is for. Numbers here are therefore **not directly comparable** to those
documents and are slightly less favourable by construction. Every one of the 923 corpus-wide
sessions cost exactly 2 judgments, so budget in judgments is exactly twice populations opened.

### Split

A fresh deterministic split (sha1 of the mention, 60/40) over all 2,838 populations, because
the phase35 199-mention split is too small to fit on. **Every phase35 held-out mention is
forced to stay held-out and every phase35 development mention is forced to stay development**,
so the frozen-mechanism confirmation is not compromised. Session rates are comparable across
the two sides (32.0% development, 33.3% held-out).

### Target

`y` = realized net benefit of the **first** repair region under the frozen mechanism, 0 where
the mechanism produced no session. Gold enters only through this target during development
fitting, and through the evaluation. **No gold-derived quantity is a feature.**

---

## 2. Feature audit — several proposed signals do not exist

The experiment was specified to consider model confidence and candidate-set features. Most of
them are not populated in this pipeline.

| Signal | Status |
|---|---|
| `model_confidence`, `uncertainty`, `propagation_confidence` | **0% populated — unusable** |
| `candidate_list`, `alternatives`, `conflicting_evidence` | Empty for every cell |
| `requires_review` | Constant `False` — no signal |
| VisRevamp `risk_signals.risk_priority` | ~5% of corpus cells — not usable at scale |
| `context_homogeneity` | 100%, 744 distinct population means ✓ |
| `prediction_agreement` | 100%, 117 distinct ✓ |
| `safe_to_propagate`, `group_size`, `expected_blast_radius`, `excluded_member_count` | 100% ✓ |
| `safety_reasons` | 100%, 23 categories ✓ |

GRASP's *confidence* is unavailable; GRASP's *propagation-safety* signals are fully populated.
The latter therefore stand in as the "existing risk score" baseline.

### Five feature families (38 features)

1. **Structure** — size, log size, table/header/column counts and per-cell rates
2. **Prediction diversity** — distinct predicted URIs, entropy, dominant share, NIL rate
3. **GRASP safety** — context homogeneity (mean/min/sd), prediction agreement (mean/min),
   safe-to-propagate rate, group size, blast radius, exclusions, safety-reason categories
4. **Surface form** — mention length, token count, is-numeric
5. **Graph** — node count, components, largest-component fraction, density, degree and
   edge-weight statistics, isolated fraction

---

## 3. Model selection — development only

Four scorers, compared by 5-fold cross-validation **within development**, scored on cumulative
net at k=3 and k=5 specifically rather than on overall prediction accuracy, because the goal is
ranking at the very top of the queue.

| Scorer | Development CV |
|---|---|
| Ridge on log net | 29.90 |
| Gradient boosting on log net | 32.00 |
| Linear two-stage | 23.70 |
| **Gradient boosting two-stage, P(repair exists) × E[net \| exists]** | **38.10** |

The two-stage form was chosen and **frozen**: feature set, architecture, hyperparameters and
random seed. It was then fit once on all 1,733 development populations and applied once to
held-out.

---

## 4. Held-out results

Cumulative net repair yield after opening the top *k* populations. Random is 2,000 permutations.

| k | Budget | Random (mean ± sd) | Size desc. | GRASP risk | Simple rule | **Learned** | Oracle |
|---|---|---|---|---|---|---|---|
| 1 | 2 | 1.0 ± 2.7 | 1 | 0 | 1 | **0** | 34 |
| 2 | 4 | 1.9 ± 4.0 | 3 | 0 | 3 | **0** | 66 |
| 3 | 6 | 2.9 ± 4.8 | 3 | 1 | 7 | **0** | 85 |
| 5 | 10 | 4.8 ± 6.2 | 10 | 1 | 9 | **19** | 119 |
| 10 | 20 | 9.7 ± 8.8 | 14 | 4 | 27 | **40** | 195 |
| 15 | 30 | 14.5 ± 10.6 | 9 | 10 | 29 | **51** | 261 |
| 25 | 50 | 23.9 ± 13.3 | 18 | 17 | 37 | **107** | 358 |

Standard deviations against random:

| k | 1 | 2 | 3 | 5 | 10 | 15 | 25 |
|---|---|---|---|---|---|---|---|
| Learned | −0.4 | −0.5 | −0.6 | **+2.3** | **+3.4** | **+3.4** | **+6.2** |
| Size descending | 0.0 | +0.3 | 0.0 | +0.8 | +0.5 | −0.5 | −0.4 |
| GRASP risk | −0.4 | −0.5 | −0.4 | −0.6 | −0.7 | −0.4 | −0.5 |
| Simple rule | 0.0 | +0.3 | +0.9 | +0.7 | +2.0 | +1.4 | +1.0 |

Recovery of oracle headroom, `(selector − random mean) / (oracle − random mean)`:

| k | 1 | 2 | 3 | 5 | 10 | 15 | 25 |
|---|---|---|---|---|---|---|---|
| Headroom (cells) | 33.0 | 64.1 | 82.1 | 114.2 | 185.3 | 246.5 | 334.1 |
| **Learned** | −2.9% | −3.0% | −3.5% | **12.4%** | **16.3%** | **14.8%** | **24.9%** |
| Simple rule | 0.1% | 1.7% | 5.0% | 3.7% | 9.3% | 5.9% | 3.9% |

![Selector curves](benchmarks/phase40-selector/selector-curves.png)

### Baselines, read honestly

**Population size descending is not significantly better than random at any budget.** Larger
populations are not more repairable per opportunity.

**GRASP's propagation-risk ordering is no better than random, and this is an artifact worth
naming.** `safe_to_propagate_rate` is exactly 0 for 1,938 of 2,838 populations (68%), so
"riskiest first" is an almost entirely tied ordering broken by mention string. It is not a
meaningful ranking and should not be reported as evidence that GRASP's safety signals are
uninformative in general — only that this particular one cannot order populations.

**The simple rule frozen by development was `n_headers` descending.** It beats random
modestly at k=10 (+2.0 sd) and not significantly elsewhere.

---

## 5. Why the small-budget regime fails

### The selector knows where errors are, not how many

| Held-out discrimination | |
|---|---|
| AUC, does this population contain a repairable error (classifier stage) | **0.906** |
| AUC, same, from the full expected-utility score | 0.834 |
| Spearman, score vs net, all populations | 0.542 (p ≈ 2e-85) |
| Spearman, score vs net, **yielding populations only** | **0.410** (p ≈ 4e-16) |

Yield is highly concentrated: the top 5 held-out populations hold 11.1% of all positive yield
and the top 25 hold 33.5%. At k=3 a selector must find one of a handful of specific
populations; ranking well on "contains at least one error" is nearly useless for that.

### The failure mode, concretely

18 of the frozen selector's top 50 held-out picks returned nothing or did harm. The top three:

| Rank | Mention | Size | Distinct predictions | Context homogeneity | Net |
|---|---|---|---|---|---|
| 1 | `c100 mk ii` | 16 | 1 | 1.00 | **0** |
| 2 | `1d c` | 14 | 1 | 1.00 | **0** |
| 3 | `tolentino` | 16 | 1 | 1.00 | **0** |
| 4 | `north down` | 22 | 3 | 0.88 | **19** |

Compare `catholicism`: one predicted entity, context homogeneity 0.70, yields **16**. And the
two best held-out populations, `walgett` (34) and `west point` (32), were ranked 131st and
111th.

**A population where the baseline is uniformly confident and internally consistent is either
the most valuable case in the corpus or completely worthless, and before review those two look
identical.** Uniform confidence is exactly what a systematic, propagatable error produces.
This is the central obstacle, and it is a property of the signal available, not of the model
class.

---

## 6. Feature ablations

Refit on development with one family removed, then evaluated on held-out. **Secondary and
diagnostic** — each ablation is a separate held-out look, and at small k the measurement is
dominated by noise.

| Dropped family | k=3 | k=5 | k=10 | k=25 |
|---|---|---|---|---|
| None (frozen) | 0 | 19 | 40 | 107 |
| Structure | 0 | 30 | 59 | **118** |
| Prediction diversity | 20 | 20 | 20 | **68** |
| GRASP safety | 20 | 25 | 67 | 114 |
| Surface form | 19 | 19 | 51 | 91 |
| Graph | 12 | 12 | 31 | 117 |

At k=25, where the measurement is most stable, **prediction diversity is the load-bearing
family** (107 → 68 without it) and structure is mildly harmful (107 → 118 without it). The
frozen model is therefore not the best configuration in this space, but identifying a better
one from these numbers would be selection on held-out and is not claimed.

---

## 7. Two rescues that development refused

Both were tested on development *before* being allowed into any claim. Both failed that test,
so neither is reported as a result.

**Seed averaging.** Re-running the frozen architecture across 20 random seeds gives k=3 values
ranging **0 to 33**, median 19, mean 12.6. The pre-specified seed-0 run landed at the bottom of
that range. Rank-averaging 20 seeds scores 107 at k=25 and 19 at k=2–5 on held-out — better at
the top of the queue. But scored on development, 20-seed averaging (34.30) was **worse** than a
single seed (38.10), so it was not adopted.

**A better single feature.** `prediction_agreement` ascending reaches 17 / 20 / 48 at k=3 / 5 /
25 on held-out, beating the full model at the top of the queue. But development ranked it
second (11.60) behind `n_headers` descending (14.00), so development would not have chosen it.
It is reported here only as evidence that a top-of-queue signal plausibly exists, not as a
validated selector.

Both cases point the same way: **the k≤3 measurement is barely resolvable.** Random's sd at
k=3 is 4.8 against a mean of 2.9, and any single frozen ranking at k=3 is a three-population
sample. The honest statement is not "the selector fails at k=3" but "at k=3 this experiment
cannot distinguish the selector from random, and the seed spread is larger than the effect
being measured."

---

## 8. Conclusions

1. **A non-gold pre-review selector recovers roughly a quarter of oracle-selection headroom at
   25 opportunities and about 12% at 5, both well outside random.** Prioritization is real and
   achievable; it is not a gold-only phenomenon.
2. **At 3 opportunities nothing can be demonstrated**, and the measurement noise exceeds the
   effect. Claims about the 3-opportunity regime should not be made from this experiment.
3. **The binding constraint is magnitude estimation, not error detection.** AUC 0.906 for
   "contains an error" versus Spearman 0.410 for "how much."
4. **Population size is not a useful priority signal** — indistinguishable from random at every
   budget.
5. **GRASP's `safe_to_propagate` cannot order populations**, being identically zero for 68% of
   them. This is a coverage artifact, not a finding about the signal's quality.
6. **Prediction diversity is the most useful family available**, and the confidence-style
   features the experiment was designed around do not exist in this pipeline.
7. **Consistent, confident, wrong is the valuable case and is pre-review invisible.** Closing
   the remaining headroom likely needs a signal that is not a function of the baseline's own
   output — external evidence, cross-table contradiction, or a small amount of reviewer
   feedback fed back into the ranking.

## 9. Caveats

1. **Oracle-reviewer simulation throughout.** Every repair assumes a reviewer who supplies the
   gold entity immediately and correctly. No claim about human reviewer performance is made or
   supported.
2. **Effort accounting differs from earlier phases** (§1) and the numbers are not directly
   comparable to them.
3. **Held-out was opened once for the frozen model.** The ablations, single-feature scan, seed
   sweep and post-hoc rule are additional looks and are labelled diagnostic throughout.
4. **k=1, 2 and 3 rest on 1–3 populations.** Treat them as unresolved, not as zero.
5. **Target is first-region net only.** A selector optimized for multi-region yield could rank
   differently.
6. **Populations with fewer than 5 occurrences are excluded**, as in all prior phases.
7. **The split is new to this phase.** It respects but does not reuse the phase35 split, so
   held-out here is not the phase35 held-out set.

## Artifacts

- `docs/research-log/benchmarks/phase40-selector/selector-curves.{png,svg,pdf}` — budget curves
- `docs/research-log/benchmarks/phase40-selector/heldout-ranked.csv` — all 1,105 held-out populations in
  frozen selector order with score, realized net, and the features cited above
- `docs/research-log/benchmarks/phase40-selector/selector-results.json` — every number in this document
- `docs/research-log/benchmarks/phase40-selector/scripts/` — the eight scripts that produced these numbers,
  in run order: `selector_features` → `selector_split` → `selector_run` → `selector_diag` →
  `selector_simple` → `selector_final` → `selector_plot` (`selector_fit` is the shared module)
