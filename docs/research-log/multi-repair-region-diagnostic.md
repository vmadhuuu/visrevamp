# Multi-repair regions — ORACLE diagnostic

**Hypothesis tested.** That the principal limitation is the assumption of *one correction per
recurring mention population*, and that allowing multiple independent repair regions inside a
heterogeneous population would materially increase repair value per reviewer judgment.

**Verdict: supported at full coverage, not supported under a low reviewer budget.**

## Status of these numbers

Gold labels are used to construct **ideal semantic subregions** — occurrences grouped by the gold
entity that would correct them. Every figure below is an **ORACLE upper bound**, not achievable
system performance. Damage is **zero by construction**, because a perfect boundary changes only
cells whose gold accepts the correction. The frozen mechanism was not modified, retuned or re-run;
its achieved result (net +2,803, F1 0.7900) appears only as a reference line.

## Method

For each freq ≥ 5 population containing an error, corrections are extracted greedily: the
correction fixing the most remaining errors becomes region 1, the best correction for what remains
becomes region 2, and so on (cap: 8 regions). A method "k = n" may use at most n regions per
population.

**Reviewer cost model, applied identically to every method:** each repair region costs
**2 judgments** — one to initiate and correct it, one teaching label. An additional region inside an
already-open population costs the same 2 judgments as opening a new population. No method receives
free effort.

## Full-coverage results

| method | regions | judgments | net corrections | F1 |
|---|---|---|---|---|
| reference: achieved frozen mechanism | 923 | 1,846 | 2,803 | 0.7900 |
| *k = 1 (current formulation)* | *998* | *1,996* | *4,600* | *0.8111* |
| *k = 2* | *1,359* | *2,718* | *5,592* | *0.8228* |
| *k = 3* | *1,627* | *3,254* | *6,244* | *0.8305* |
| *up to 8 regions* | *2,349* | *4,698* | *7,702* | *0.8477* |

Against the unlimited-correction Ceiling 2 from the previous diagnostic (net +9,141, F1 0.8646),
the gap above k = 1 is **4,541 corrections**:

| | corrections recovered | share of the Ceiling 1 → Ceiling 2 gap |
|---|---|---|
| k = 2 | 992 | **21.8%** |
| k = 3 | 1,644 | **36.2%** |
| up to 8 regions | 3,102 | 68.3% |

At full coverage the hypothesis holds: a second region is worth **+0.0117 F1** and a third a further
**+0.0077 F1**, both at proportionate judgment cost.

## Low-budget results — the primary comparison

Net corrections at a fixed judgment budget. `k = 1 breadth-first` is the current formulation.

| judgments | k = 1 breadth | k = 3 global-greedy | Δ | k = 3 depth-first | Δ |
|---|---|---|---|---|---|
| 2 | 55 | 55 | 0.0% | 55 | 0.0% |
| 4 | 110 | 110 | 0.0% | 70 | **−36.4%** |
| 6 | 162 | 162 | 0.0% | 77 | **−52.5%** |
| 10 | 248 | 248 | 0.0% | 184 | **−25.8%** |
| 20 | 411 | 423 | +2.9% | 344 | −16.3% |
| 30 | 541 | 565 | +4.4% | 485 | −10.4% |
| 50 | 754 | 787 | +4.4% | 666 | −11.7% |

Corresponding F1 at 50 judgments: k = 1 breadth **0.7658**, k = 3 global-greedy **0.7662**,
k = 3 depth-first **0.7648**.

**Up to 10 judgments, multi-repair adds exactly nothing.** An unconstrained optimiser allowed up to
8 regions per population chooses, every time, to open a fresh population rather than take a second
region in one already open. At 20–50 judgments it begins taking a few second regions, worth
**+2.9% to +4.4%**.

## Required ablation: breadth-first versus depth-first

**Breadth-first wins decisively at every budget tested.**

Spending the next 2 judgments on a **new** population beats spending them on **another region inside
an open** population by 10–52% across the range. The penalty is largest at the smallest budgets.

The reason is visible in the greedy decomposition: marginal yield decays sharply within a
population. The *first* region of a fresh population almost always yields more than the *second*
region of one already opened. Depth-first commits to the declining tail of one population while
untouched first regions remain available.

## Answers to the stated questions

1. **Does a second repair inside a heterogeneous population beat moving to a new population?**
   **No**, at every budget from 2 to 50 judgments. Moving on is better, by 10–52%.
2. **How much does a third repair add after the second?** At full coverage, +652 corrections
   (+0.0077 F1). At low budgets, nothing — the optimiser does not select third regions at all below
   50 judgments.
3. **Where do within-population returns start diminishing?** Immediately. The decay is steep enough
   that a second region is not competitive with a fresh first region until roughly 20 judgments, and
   even then contributes only a few percent.
4. **How much of the Ceiling 1 → Ceiling 2 gap do 2 or 3 repairs recover?** k = 2 recovers 21.8%,
   k = 3 recovers 36.2% — but only **at full coverage**. At budgets ≤ 50 judgments, effectively none.
5. **Are gains concentrated?** Moderately. Of the 1,644-correction k = 1 → k = 3 gain, the top 10
   populations hold 22.1%, top 25 hold 38.9%, top 100 hold 70.3%. **361 of 1,107 populations (33%)
   gain anything at all**; the remaining two thirds are homogeneous enough that one correction
   already exhausts them.
6. **Which populations benefit most?**

| mention | freq | errors | distinct golds | k=1 | k=2 | k=3 | up to 8 |
|---|---|---|---|---|---|---|---|
| 2012 | 125 | 124 | 32 | 28 | 48 | 63 | 87 |
| 2017 | 176 | 134 | 37 | 21 | 36 | 48 | 83 |
| liberal | 322 | 85 | 7 | 55 | 70 | 77 | 85 |
| athletics | 169 | 157 | 10 | 31 | 39 | 47 | 63 |
| 1992 | 80 | 57 | 20 | 20 | 24 | 28 | 40 |
| conservative | 376 | 48 | 3 | 47 | 48 | 48 | 48 |
| rpi | 68 | 55 | 1 | 55 | 55 | 55 | 55 |
| swimming | 55 | 54 | 2 | 35 | 35 | 35 | 35 |

Bare years benefit most — `"2012"` triples from 28 to 87 across 32 distinct gold entities.
`"conservative"` barely moves despite 3 gold entities, because one correction already covers 47 of
its 48 errors. `"rpi"` and `"swimming"` gain nothing: they are homogeneous, and their shortfall is a
propagation problem, not a decomposition problem.

## Conclusion

**Does supporting multiple independently repairable semantic regions meaningfully increase net
corrections per judgment and corpus F1 compared with one-repair-per-population?**

**At full coverage, yes** — +0.0117 F1 for k = 2 and +0.0194 for k = 3, recovering 22–36% of the
action-space gap identified in the previous diagnostic.

**Under a small reviewer budget, no.** Below 10 judgments the benefit is exactly zero; at 20–50
judgments it is 3–4%. And the naive way of using it — working deeper into an open population —
is **actively worse** than the current formulation by 10–52%.

This qualifies rather than overturns the previous diagnostic. The action space *is* where the
largest total headroom sits, but that headroom is only reachable with thousands of judgments. In the
low-budget regime VisRevamp actually targets, the binding constraint is **which population to open
next**, not how many corrections a population can carry.

**Suggested operating point if multi-repair is pursued: k = 2**, and only with a selection rule that
chooses between "new population" and "second region here" on expected yield. A fixed policy of
always taking a second region is worse than the status quo. k = 3 adds little at realistic budgets
and needs 63% more judgments at full coverage.

## Outputs

- `benchmarks/phase39-multi-repair/multi-repair-results.json` — full-coverage totals, every
  budget × method × strategy row, concentration statistics.
- `benchmarks/phase39-multi-repair/multi-repair-per-population.csv` — per population: frequency,
  errors, distinct gold entities, oracle net at k = 1/2/3/8, gain from each additional region,
  regions available. Ranked by k = 1 → k = 3 gain.

## Caveats

- **Oracle subregions throughout.** Regions are defined by gold. A real system would have to infer
  them, and inference error would reduce every figure here.
- **Zero damage by construction.** A real multi-repair mechanism operating on heterogeneous
  populations would risk cross-region damage; the current mechanism already records net −14 on
  `"1992"`.
- **Region cap of 8** for tractability; the "up to 8" row understates true unlimited repair
  (net 7,702 against Ceiling 2's 9,141).
- **Ordering is oracle-ranked** in every strategy, so the breadth/depth comparison isolates
  allocation shape, not selection ability.
- No claim is made about human reviewer behaviour.
