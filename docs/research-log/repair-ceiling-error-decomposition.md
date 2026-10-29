# Repair ceiling and error decomposition — diagnostic

**Purpose.** Determine whether the gap between the frozen mechanism's F1 = 0.7900 and further
improvement is caused by the **quality of graph propagation** or by the **scope of what VisRevamp
treats as repairable**, before any new mechanism is built.

**Status of the numbers here.** This analysis **inspects gold labels for diagnosis only**. Every
ceiling is an *oracle* quantity — a hypothetical upper bound, never an achieved result and never
used to tune anything. The frozen operating point is untouched and the 0.7900 result stands
unchanged (`end-to-end-repair-evaluation.md`). Nothing in this document was used to select a
threshold, and no ceiling should be reported as system performance.

| quantity | kind |
|---|---|
| GRASP 0.7570, VisRevamp 0.7900 | **achieved**, measured |
| Ceilings 1–3 | **oracle / hypothetical** |
| Recovery ratio, unrealized benefit | **diagnostic**, derived from oracle |

---

## A. Error accounting

All 20,635 GRASP errors assigned to exactly one category. Categories are mutually exclusive and
sum to the total.

| # | category | errors | share |
|---|---|---|---|
| 1 | **In scope, homogeneous** — freq ≥ 5, population has a single distinct gold entity | 2,221 | 10.8% |
| 2 | **In scope, heterogeneous** — freq ≥ 5, population maps to multiple gold entities | **6,920** | **33.5%** |
| 3a | **Gold is NIL** — correct outcome is "no entity"; not expressible in the simulated action space | 2,095 | 10.2% |
| 4a | **Singleton mention** — surface form occurs exactly once; no group to propagate across | **6,600** | **32.0%** |
| 4b | **Low recurrence** — mention occurs 2–4 times; below the freq ≥ 5 cutoff | 2,799 | 13.6% |
| | **total** | **20,635** | 100% |

**45.6% of all GRASP errors (9,399) are structurally outside the current scope** — they occur in
mentions appearing fewer than 5 times. No improvement to propagation can reach them.

A further **33.5% sit in heterogeneous populations**, where the same surface string maps to several
different gold entities, so a single correction cannot be right for all of them.

---

## B. Oracle ceilings

Each ceiling assumes a perfect propagation boundary and **zero damage** by construction.

| | net corrections | corpus correct | F1 | vs GRASP |
|---|---|---|---|---|
| GRASP baseline | — | 64,272 | 0.7570 | — |
| **VisRevamp, frozen (achieved)** | **+2,803** | **67,075** | **0.7900** | +0.0330 |
| *Ceiling 1* — one correction per freq ≥ 5 population (**current action space**) | *+4,600* | *68,872* | *0.8111* | *+0.0541* |
| *Ceiling 2* — unlimited corrections per freq ≥ 5 population | *+9,141* | *73,413* | *0.8646* | *+0.1076* |
| *Ceiling 3* — unlimited corrections, freq ≥ 2 (**scope expansion**) | *+10,914* | *75,186* | *0.8855* | *+0.1285* |

**Ceiling 1** is the key number: it is the most the current repair *formulation* could ever achieve
— one non-NIL correction per mention population, applied with a perfect boundary.

**Ceiling 2 differs from Ceiling 1** by relaxing the one-correction-per-population restriction,
allowing a population to receive several different corrections for its several gold entities. It
does not assume better graph construction; it assumes a different **action space**.

**Ceiling 3** further relaxes the frequency cutoff to 2. Exploratory only — VisRevamp does not
currently support these populations.

### The three gaps

| gap | corrections | F1 | what it represents |
|---|---|---|---|
| current → Ceiling 1 | +1,797 | **+0.0212** | **propagation quality** within the current formulation |
| Ceiling 1 → Ceiling 2 | +4,541 | **+0.0535** | **action space**: multiple corrections per population |
| Ceiling 2 → Ceiling 3 | +1,773 | **+0.0209** | **scope**: extending to 2–4 occurrence mentions |

**The action-space gap is 2.5× larger than the propagation-quality gap.**

---

## C. Recovery ratio and where benefit is lost

Across the 1,107 freq ≥ 5 populations containing at least one error:

| | value |
|---|---|
| Ceiling-1 oracle net | 4,600 |
| current achieved net | 2,803 |
| **recovery ratio** | **60.9%** |
| unrealized benefit | 1,797 |

The mechanism already recovers **61% of what its own formulation permits**. It is not badly broken
within its design.

### Decomposition of the 1,797 unrealized corrections

| reason | populations | corrections lost | share |
|---|---|---|---|
| **Heterogeneous population** — one correction cannot cover multiple golds | 272 | **1,398** | **77.8%** |
| No repair session — seed rule found no error, or gold was NIL-only | 184 | 239 | 13.3% |
| Homogeneous but under-propagated — mechanism conservatism | 56 | 160 | 8.9% |
| Oracle already reached | 595 | 0 | 0% |

**Only 8.9% of the unrealized benefit is attributable to the propagation mechanism being too
conservative.** 77.8% is the action space.

### Waterfall

```
20,635  GRASP errors
 -6,600  singleton mentions              (no group to propagate across)
 -2,799  2-4 occurrence mentions         (below the freq>=5 cutoff)
 -2,095  gold is NIL                     (not expressible in the simulated action space)
 =9,141  errors inside freq>=5 populations with a non-NIL gold   [Ceiling 2]
 -4,541  unreachable with ONE correction per population          (heterogeneity)
 =4,600  reachable under the current action space                [Ceiling 1]
 -1,398  lost to heterogeneity within attempted populations
   -239  lost to populations never opened
   -160  lost to mechanism conservatism
 =2,803  net corrections achieved  (2,904 newly correct - 101 broken)
```

---

## D. Top 25 populations by unrealized benefit

| mention | freq | errors | distinct golds | current net | oracle net | gap | reason |
|---|---|---|---|---|---|---|---|
| liberal | 322 | 85 | 7 | 1 | 55 | **54** | heterogeneous |
| conservative | 376 | 48 | 3 | 1 | 47 | **46** | heterogeneous |
| swimming | 55 | 54 | 2 | 0 | 35 | 35 | no session opened |
| 1992 | 80 | 57 | 20 | −14 | 20 | 34 | heterogeneous |
| rpi | 68 | 55 | 1 | 23 | 55 | 32 | **under-propagated** |
| athletics | 169 | 157 | 10 | 1 | 31 | 30 | heterogeneous |
| 2012 | 125 | 124 | 32 | 1 | 28 | 27 | heterogeneous |
| 2013 | 125 | 123 | 34 | 1 | 24 | 23 | heterogeneous |
| 2008 | 101 | 99 | 27 | 0 | 22 | 22 | no session opened |
| buenos aires | 57 | 23 | 2 | 1 | 23 | 22 | heterogeneous |
| 2011 | 115 | 114 | 24 | 1 | 21 | 20 | heterogeneous |
| 2017 | 176 | 134 | 37 | 1 | 21 | 20 | heterogeneous |
| 1993 | 58 | 54 | 15 | 0 | 20 | 20 | no session opened |
| 2010 | 305 | 139 | 28 | 1 | 20 | 19 | heterogeneous |
| 2015 | 291 | 142 | 35 | 1 | 20 | 19 | heterogeneous |
| 2016 | 146 | 140 | 36 | 1 | 20 | 19 | heterogeneous |
| 1998 | 69 | 65 | 21 | 1 | 20 | 19 | heterogeneous |
| 1994 | 57 | 49 | 16 | 1 | 20 | 19 | heterogeneous |
| 1995 | 50 | 47 | 14 | 1 | 20 | 19 | heterogeneous |
| 1996 | 67 | 65 | 23 | 1 | 20 | 19 | heterogeneous |
| 1999 | 66 | 61 | 20 | 1 | 20 | 19 | heterogeneous |
| 1990 | 44 | 43 | 8 | 1 | 20 | 19 | heterogeneous |
| 2014 | 110 | 103 | 33 | 1 | 19 | 18 | heterogeneous |
| 2009 | 80 | 77 | 25 | 1 | 19 | 18 | heterogeneous |
| 2018 | 131 | 120 | 39 | 1 | 18 | 17 | heterogeneous |

**The loss is broad, not dominated by a few pathological cases** — 272 populations contribute to the
heterogeneity gap, and the largest single population accounts for only 3% of it.

**Bare years dominate the list.** `"2012"` has 125 occurrences and **32 distinct gold entities** —
each year string refers to a different season, edition or event. A single correction is structurally
wrong for such a population. `"liberal"` and `"conservative"` are the same phenomenon: the same word
denoting different political parties in different countries.

**One clear mechanism failure is visible:** `"rpi"` has 68 occurrences, **1 distinct gold entity**,
55 recoverable errors — and the mechanism recovered 23. A homogeneous population, under-propagated.
That is the kind of case a better propagation mechanism would fix, and it is the minority.

**`"1992"` has current net −14**: the one-correction formulation actively damaged a population with
20 distinct golds.

---

## E. Associations with unrealized benefit

Spearman rank correlation across populations that received a repair session:

| population characteristic | ρ |
|---|---|
| **distinct gold entities** | **+0.574** |
| **gold-label entropy (bits)** | **+0.571** |
| **dominant-gold share** | **−0.459** |
| GRASP errors in population | +0.407 |
| frequency (population size) | +0.248 |
| error rate within population | +0.230 |

Unrealized benefit is most strongly associated with **semantic heterogeneity** — the number of
distinct gold entities and the entropy of the gold distribution — and *negatively* with how
concentrated the population is on one dominant entity. Population size is only weakly associated,
consistent with the earlier finding that size does not predict yield.

These are **associations, not causal claims**. They are consistent with the decomposition in
section C, which attributes the loss directly rather than by correlation.

---

## F. Diagnosis: scope problem, not primarily an algorithm problem

The evidence supports **Case B** as stated in the brief, with a qualification.

**The current-scope ceiling is 0.8111.** Replacing the graph propagation mechanism — even with a
perfect one — cannot exceed that under the present formulation. That is **+2.1 F1** over the
achieved 0.7900, and only **8.9% of the unrealized benefit** is attributable to mechanism
conservatism.

**The larger gains are structural:**

- **+5.4 F1** from allowing multiple corrections per population (heterogeneity)
- **+2.1 F1** from extending below the freq ≥ 5 cutoff
- A further **2,095 errors** require NIL as an expressible outcome
- **6,600 errors (32%)** are in singleton mentions and are permanently out of reach of any
  recurrence-based repair method

**Qualification.** The 2.1 F1 of propagation headroom is real and not trivial, and at least one
clear instance exists (`"rpi"`: 32 corrections left on the table in a homogeneous population).
A better mechanism is worth something. It is simply worth substantially less than changing what
counts as a repair opportunity.

---

## Implications for the next propagation mechanism

Stated as required properties with quantified stakes, not as an algorithm recommendation.

1. **Support multiple semantic subgroups inside one mention population.** Largest single
   opportunity: **4,541 corrections, +5.4 F1**. 538 populations carry more than one gold entity,
   median 4 and maximum 190. The current formulation — one correction per population — cannot
   express this regardless of propagation quality.

2. **Recognize heterophilic structure / counterexample edges.** 5,521 already-correct cells are
   mixed into multi-gold populations. A mechanism that assumes within-population homogeneity will
   either under-propagate or damage them; `"1992"` at net −14 is an instance.

3. **Reduce over-conservative abstention, but expect modest returns.** Worth **160 corrections,
   ~8.9% of the unrealized benefit**. `"rpi"` shows individual cases can be significant, but in
   aggregate this is the smallest of the three levers.

4. **Make NIL an expressible repair outcome.** **2,095 errors** have NIL as the correct answer and
   are currently unreachable.

5. **Extend beyond exact normalized-mention recurrence.** Reaching 2–4 occurrence mentions is worth
   **+2.1 F1**; the 6,600 singleton errors would need cross-mention semantic relations rather than
   exact string recurrence, and are outside any current formulation.

**Priority implied by the numbers:** heterogeneity-aware repair (1, 2) > scope extension (4, 5) >
propagation quality (3).

---

## Follow-up

The action-space hypothesis implied by section F was tested in `multi-repair-region-diagnostic.md`.
Result: allowing 2–3 repair regions per population recovers 22–36% of the Ceiling 1 → Ceiling 2 gap
**at full coverage**, but adds nothing below 10 reviewer judgments and only 3–4% at 20–50. Under a
low budget the binding constraint remains which population to open next.

## Outputs

- `benchmarks/phase38-repair-ceiling/ceiling-summary.json` — all counts, ceilings and the loss
  decomposition, machine-readable.
- `benchmarks/phase38-repair-ceiling/per-opportunity-ceiling.csv` — one row per freq ≥ 5 population
  with an error: mention, frequency, GRASP errors, distinct gold entities, gold entropy,
  dominant-gold share, error rate, theoretically recoverable, current newly correct, current broken,
  current net, oracle net, unrealized benefit, primary gap reason.

## Methodological safeguards observed

- The frozen mechanism was not modified, retuned or re-run for this analysis.
- No threshold was selected using any quantity in this document.
- Oracle ceilings are labelled as hypothetical throughout and are not comparable to held-out
  performance.
- Category assignment is mutually exclusive and verified to sum to 20,635.
