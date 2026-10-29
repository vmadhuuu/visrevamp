# End-to-end repair evaluation — official SemTab CEA metrics

System-level evaluation of the frozen repair mechanism, scored the way the challenge scores
GRASP: over **all 84,907 CEA targets** of SemTab 2025 Round 1 on MammoTab. This is distinct from
`boundary-mechanism-experiments.md`, which evaluates the mechanism on a 199-mention sample. That
record is closed; nothing here retunes it.

## Setup

**Baseline.** The published AD Freiburg **GRASP** predictions (`adfr_grasp_published`), one
prediction for every target. Because GRASP never abstains, submitted = total, so
**precision = recall = F1 = accuracy** throughout. Measured baseline: **64,272 / 84,907 = 0.7570**,
which reproduces GRASP's published figure.

**Mechanism.** The frozen operating point, unmodified:
`operator = poisson_hybrid`, `connection ≥ 0.75`, `local ≥ 0.95`, `relative_support ≥ 0.94`
(see `benchmarks/phase36-authorization/frozen-operating-point.json`).

**Simulated repair session.** One per mention population, costing **2 reviewer judgments** — the
measured k = 2 optimum from Experiment 1:

1. the reviewer opens the population, finds a cell GRASP got wrong, and corrects it (the View 4
   entity decision);
2. the reviewer labels one further case as supporting or counterexample.

The frozen mechanism then proposes changes and **every authorized change is applied** to the
prediction set. The corpus is then rescored.

**Scope.** All **2,838** mentions occurring 5+ times were scanned. Mentions occurring 1–4 times are
excluded: there is no group to propagate across. Of the 2,838, **923 yielded a repair session** —
the rest either contained no GRASP error or no valid non-NIL correction.

## Headline result

| | correct | precision = recall = F1 |
|---|---|---|
| GRASP | 64,272 | **0.7570** |
| GRASP + VisRevamp, all 923 sessions | 67,075 | **0.7900** |

**+3.3 F1 points for 1,846 reviewer judgments.**

| | count |
|---|---|
| reviewer judgments | 1,846 (923 corrections + 923 teaching labels) |
| cells changed | 3,039 |
| newly correct | 2,904 |
| **broken** | **101** |
| net | +2,803 |
| harm rate | 101 / 3,039 = **3.3%** |

## Reviewer-budget curve

Net corrections at a fixed judgment budget, under three ways of ordering which populations the
reviewer works through:

| ordering | 92 j | 184 j | 368 j | 922 j | 1,846 j |
|---|---|---|---|---|---|
| size-descending (naive queue) | 69 | 261 | 636 | 1,655 | 2,803 |
| hash order (neutral) | 174 | 334 | 648 | 1,390 | 2,803 |
| **best-first (oracle ceiling)** | **831** | **1,260** | **1,802** | **2,392** | 2,803 |

The same, as F1:

| ordering | 92 j | 184 j | 368 j | 922 j | 1,846 j |
|---|---|---|---|---|---|
| size-descending | 0.7578 | 0.7600 | 0.7645 | 0.7765 | 0.7900 |
| hash order | 0.7590 | 0.7609 | 0.7646 | 0.7733 | 0.7900 |
| **best-first** | **0.7668** | **0.7718** | **0.7782** | **0.7851** | 0.7900 |

Return per judgment at a 184-judgment budget:

| ordering | net per judgment |
|---|---|
| size-descending | 1.42 |
| hash order | 1.82 |
| **best-first** | **6.85** |

Two findings here:

- **Session selection is worth about 4× at a fixed budget.** Best-first returns 6.85 net
  corrections per judgment against 1.82 for a neutral ordering.
- **Sorting by population size is *worse than random* at low budgets** — 69 net against 174 at 92
  judgments. The intuitive "biggest group first" queue is actively counterproductive.

## Yield distribution — why selection matters so much

| | value |
|---|---|
| median net corrections per session | **1** |
| mean | 3.04 |
| maximum | 50 |
| sessions returning exactly 1 | 560 (61%) |
| sessions returning 10 or more | 65 (7%) |
| sessions net ≤ 0 | 12 (1.3%) |

**61% of sessions return a single correction** — the reviewer spends 2 judgments to fix 1 cell,
no better than working manually. Almost all value sits in a small minority of sessions.

Highest-yield sessions:

| mention | occurrences | net corrections |
|---|---|---|
| rep | 53 | 50 |
| walgett | 43 | 34 |
| labor | 167 | 33 |
| west point | 32 | 32 |
| villanova | 28 | 27 |
| south antrim | 26 | 25 |
| cycling | 36 | 24 |
| rpi | 68 | 23 |
| north antrim | 22 | 22 |
| abraham edwards | 20 | 20 |

**Population size does not predict yield.** `"labor"` has 167 occurrences and returns 33;
`"west point"` has 32 and returns 32; `"x"` has 557 and returns 1. What determines payoff is
whether the group is homogeneous enough that one correction genuinely applies throughout — a
judgment about meaning, not about counts. That is consistent with Experiment 5's finding that
high-recurrence mentions are the weakest region.

## Low-review-budget analysis

The section above characterises **capacity**: what the mechanism achieves when every eligible
opportunity is reviewed. This section characterises **behaviour under a realistic budget**, using
the same 923 opportunities, the same frozen operating point and the same k = 2 judgments per
opportunity. Nothing is retuned; these are the already-recorded per-opportunity yields
re-aggregated under budget constraints.

Populations are disjoint — one per normalized mention — so per-opportunity yields compose
additively and the cumulative curves are exact rather than estimated.

**Random ordering** is the mean over **2,000 deterministic permutations** (seed 20260924), reported
with the 95% confidence interval of that mean. **Oracle best-first** ranks opportunities by their
realized net yield and is an **upper bound, not an achievable strategy** — it requires knowing each
outcome in advance.

### Budget table

| judgments | strategy | opps | cells changed | newly correct | broken | net | net / judgment | F1 | % of oracle |
|---|---|---|---|---|---|---|---|---|---|
| 2 | size-descending | 1 | 1 | 1 | 0 | 1 | 0.50 | 0.7570 | 2.0% |
| 2 | random | 1 | 3.2 | 3.1 | 0.1 | 3.0 ±0.2 | 1.49 | 0.7570 | 5.9% |
| 2 | *oracle (ceiling)* | 1 | 50 | 50 | 0 | *50* | *25.00* | *0.7576* | 100% |
| 4 | size-descending | 2 | 2 | 2 | 0 | 2 | 0.50 | 0.7570 | 2.4% |
| 4 | random | 2 | 6.5 | 6.2 | 0.2 | 6.0 ±0.3 | 1.50 | 0.7570 | 7.1% |
| 4 | *oracle (ceiling)* | 2 | 84 | 84 | 0 | *84* | *21.00* | *0.7580* | 100% |
| 6 | size-descending | 3 | 3 | 3 | 0 | 3 | 0.50 | 0.7570 | 2.6% |
| 6 | random | 3 | 9.7 | 9.3 | 0.3 | 9.0 ±0.3 | 1.50 | 0.7571 | 7.7% |
| 6 | *oracle (ceiling)* | 3 | 121 | 119 | 2 | *117* | *19.50* | *0.7583* | 100% |
| 10 | size-descending | 5 | 6 | 5 | 0 | 5 | 0.50 | 0.7570 | 2.8% |
| 10 | random | 5 | 16.2 | 15.4 | 0.5 | 14.9 ±0.4 | 1.49 | 0.7571 | 8.5% |
| 10 | *oracle (ceiling)* | 5 | 180 | 178 | 2 | *176* | *17.60* | *0.7590* | 100% |
| 20 | size-descending | 10 | 18 | 11 | 0 | 11 | 0.55 | 0.7571 | 3.8% |
| 20 | random | 10 | 32.9 | 31.5 | 1.0 | 30.4 ±0.6 | 1.52 | 0.7573 | 10.5% |
| 20 | *oracle (ceiling)* | 10 | 294 | 292 | 2 | *290* | *14.50* | *0.7604* | 100% |
| 30 | size-descending | 15 | 64 | 55 | 2 | 53 | 1.77 | 0.7576 | 13.9% |
| 30 | random | 15 | 49.4 | 47.2 | 1.7 | 45.5 ±0.8 | 1.52 | 0.7575 | 12.0% |
| 30 | *oracle (ceiling)* | 15 | 384 | 382 | 2 | *380* | *12.67* | *0.7614* | 100% |
| 50 | size-descending | 25 | 75 | 66 | 2 | 64 | 1.28 | 0.7577 | 11.7% |
| 50 | random | 25 | 82.1 | 78.4 | 2.8 | 75.6 ±1.0 | 1.51 | 0.7579 | 13.9% |
| 50 | *oracle (ceiling)* | 25 | 555 | 548 | 3 | *545* | *10.90* | *0.7634* | 100% |

Precision = recall = F1 throughout, as in the full-coverage result.

### Findings

**1. Marginal returns are strongly unequal, and the inequality favours early opportunities under a
good ordering.** Oracle net-per-judgment *falls* monotonically as budget grows — 25.0 at 2
judgments, 17.6 at 10, 12.7 at 30, 10.9 at 50, against 1.52 at full coverage. Increasing the budget
does not increase efficiency; it dilutes it. A single opportunity returns 50 net corrections.

**2. Random ordering shows no such structure.** Net-per-judgment sits at 1.49–1.52 at every budget
from 2 to 50 judgments, statistically flat. Without selection, marginal return is constant, and the
concentration of value is unavailable.

**3. Repair benefit is concentrated in a small minority of opportunities.**

| opportunities | judgments | net corrections | share of full-coverage total (2,803) |
|---|---|---|---|
| top 1 | 2 | 50 | 1.8% |
| top 5 | 10 | 176 | 6.3% |
| top 10 | 20 | 290 | 10.3% |
| top 25 | 50 | 545 | **19.4%** |

25 of 923 opportunities (2.7%) hold 19.4% of all available repair benefit.

**4. Ordering by population size is the worst strategy tested at every budget below 30 judgments**,
and is beaten by random ordering throughout except at 30 judgments. It captures 2.0–3.8% of the
oracle at budgets up to 20 judgments, against 5.9–10.5% for random. Selecting by how often a
mention recurs is not merely uninformative — it is worse than not selecting at all.

**5. Corpus-level F1 movement at these budgets is small in absolute terms**, from 0.7570 to at most
0.7634 under the oracle at 50 judgments. Low-budget review shifts corpus accuracy marginally; the
result of interest is the per-judgment return and its distribution, not the aggregate F1.

### Data

- `benchmarks/phase37-low-budget/per-opportunity-yields.csv` — raw yield for all 923 opportunities
  (mention, population size, cells changed, newly correct, broken, net), ranked by net.
- `benchmarks/phase37-low-budget/budget-curves.json` — the budget table plus full cumulative curves
  for all three strategies at every opportunity count, for plotting judgments against cumulative
  net corrections (A) and against net corrections per judgment (B).

### Scope of these claims

All figures come from an **oracle-reviewer simulation**: the simulated reviewer always supplies the
gold answer and never mislabels. Nothing here measures or predicts human reviewer performance, human
ability to identify high-value opportunities, or time on task. The oracle ordering in particular
describes the *structure of the opportunity distribution*, not an attainable workflow.

## Per-split runs (smaller samples, for cross-reference)

| | sessions | judgments | changed | newly correct | broken | F1 |
|---|---|---|---|---|---|---|
| held-out mentions (68 populations) | 31 | 62 | 133 | 118 | 1 | 0.7583 |
| development mentions (131) | 63 | 126 | 237 | 234 | 2 | 0.7597 |

Net per judgment is stable across both (1.89 and 1.84) and consistent with the full-corpus
neutral-ordering figure. The small F1 movement reflects coverage — those samples are 3.9% and 9.5%
of the corpus — not mechanism quality.

## What this implies for the interface

The mechanism propagates **safely**: only 1.3% of sessions are net-negative, and harm is 3.3% of
changes. What it cannot do is tell the reviewer **which repairs are worth their time** — and the
measured gap between a naive queue and perfect selection is roughly 4× at a fixed budget.

That gap is the interface's target, and it is not an algorithmic one: Experiment 3 and Experiment 6
both tried and failed to select good repairs automatically. It is a judgment about whether a
correction's meaning generalizes, which is what Views 5–7 exist to support.

## Related: repair ceiling diagnostic

A diagnostic decomposition of the remaining 20,635 GRASP errors, with oracle ceilings for the
current and expanded repair scope, is in `repair-ceiling-error-decomposition.md`. It establishes
that the current-scope ceiling is F1 0.8111 and that most remaining headroom is in the action space
rather than in propagation quality. Those are oracle quantities; the 0.7900 result here is unchanged.

## Caveats

- **Oracle reviewer.** The simulated reviewer always supplies the gold answer and never mislabels.
  All figures are an upper bound on the human-in-the-loop behaviour they model.
- **Best-first is a ceiling, not an achieved result.** It requires knowing each session's yield in
  advance. The defensible claim is that roughly 4× headroom exists in session selection, not that
  the current system captures it.
- **One session per population, at k = 2.** No population is revisited, and no third teaching
  example is given, following Experiment 1's finding that net benefit declines at k = 3.
- **Mentions occurring fewer than 5 times are out of scope** — 33,801 mentions, 31% of cells.
- **Precision = recall = F1** only because GRASP submits a prediction for every target.
- The reviewer is assumed to find an incorrect cell when one exists in the population; the cost of
  *searching* for it is not modelled, only the judgments themselves.
