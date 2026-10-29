# Phase 0.5 measurements

Measured on 2026-09-15 from the 84,907-row published GRASP evaluation artifact joined one-to-one
with the official MAmmoTab SemTab 2025 CEA ground truth. A gold decision is the literal `NIL` when
`label_state == "NIL"`; otherwise it is the sole URI in `accepted_uris`. Mention populations group
all rows corpus-wide by the exact stored `normalized_value`. The eight blank normalized values are
retained as one population but remain propagation-ineligible by decision.

## A. Mention-population sizes

There are **36,639 distinct normalized mentions**. The largest population contains **561
annotations**.

| Minimum population size | Mention populations | Annotations in those populations | Fraction of all annotations |
|---:|---:|---:|---:|
| 2 | 10,256 | 58,524 | 68.9272% |
| 5 | 2,838 | 39,764 | 46.8324% |
| 10 | 1,068 | 28,540 | 33.6132% |
| 50 | 107 | 11,437 | 13.4700% |
| 100 | 38 | 6,737 | 7.9346% |

Under the approved rule `population size >= 2`, **58,524 / 84,907 = 68.9272%** of annotations
are propagation-eligible before excluding the eight blank-mention occurrences. Because all eight
blanks share one stored normalized value, applying the blank exclusion yields **58,516 / 84,907 =
68.9178%** operationally eligible annotations.

Histogram: [mention_population_histogram.pdf](./mention_population_histogram.pdf). It uses
log-spaced size bins and logarithmic axes so the singleton mass and the long tail remain visible.

## B. Incorrect-GRASP error types

The three classes are exhaustive over the **20,635** incorrect initial annotations.

| Error class | Count | Percentage of incorrect annotations |
|---|---:|---:|
| (i) Predicted a QID; gold is a different QID | 8,448 | 40.9402% |
| (ii) Predicted a QID; gold is NIL | 8,160 | 39.5445% |
| (iii) Predicted NIL; gold is a QID | 4,027 | 19.5154% |
| **Total** | **20,635** | **100.0000%** |

For exact exhaustiveness, classes (i) and (ii) treat every non-`NIL` GRASP Wikidata identifier as
the requested “predicted a QID” branch. A source-data validity check found that 74 of those
predictions are actually Wikidata property identifiers (`P...`), not entity identifiers (`Q...`).
All 74 are incorrect: 15 are included in class (i), and 59 whose gold is NIL are included in class
(ii). Creating a fourth malformed-identifier class would contradict the requested exactly-three-
class partition. Gold non-NIL identifiers are all valid Wikidata QIDs.

## C. Gold homogeneity within recurring mentions

For each of the 10,256 populations of size at least two, homogeneity was computed as
`count(distinct gold_decision) == 1`.

| Population type | Mention populations | Fraction of recurring populations | Annotations | Fraction of annotations in recurring populations |
|---|---:|---:|---:|---:|
| Gold-homogeneous | 9,132 | 89.0406% | 42,335 | 72.3378% |
| Gold-heterogeneous | 1,124 | 10.9594% | 16,189 | 27.6622% |
| **Total recurring** | **10,256** | **100.0000%** | **58,524** | **100.0000%** |

The most heterogeneous normalized-mention population contains **191 distinct gold decisions**.
Thus only about 11% of recurring mention populations are exception-bearing, but they contain
more than a quarter of all annotations exposed to propagation. This is the central damage-risk
population for scope evaluation.

## Appendix: loader-derived measurements

These measurements were recomputed through the Phase 1 loader after its policy-column whitelist
was applied. Gold was attached only to a separate analysis frame returned through the loader's
oracle/metric interface; it was never added to the policy observation frame.

### D. Error concentration

| Mention-population size | Incorrect annotations | Share of 20,635 errors | Distinct populations containing errors |
|---:|---:|---:|---:|
| 1 | 6,600 | 31.9845% | 6,600 |
| 2–4 | 2,799 | 13.5643% | 1,465 |
| 5–9 | 2,097 | 10.1623% | 552 |
| 10–49 | 4,530 | 21.9530% | 471 |
| 50+ | 4,609 | 22.3358% | 84 |
| **Total** | **20,635** | **100.0000%** | — |

The 20 normalized-mention populations containing the most GRASP errors are:

| Rank | Mention | Population size | Errors | Gold structure |
|---:|---|---:|---:|---|
| 1 | `x` | 557 | 217 | heterogeneous |
| 2 | `→` | 184 | 182 | heterogeneous |
| 3 | `athletics` | 169 | 157 | heterogeneous |
| 4 | `2015` | 291 | 142 | heterogeneous |
| 5 | `2016` | 146 | 140 | heterogeneous |
| 6 | `2010` | 305 | 139 | heterogeneous |
| 7 | `2017` | 176 | 134 | heterogeneous |
| 8 | `labor` | 167 | 128 | heterogeneous |
| 9 | `2012` | 125 | 124 | heterogeneous |
| 10 | `2013` | 125 | 123 | heterogeneous |
| 11 | `2019` | 156 | 122 | heterogeneous |
| 12 | `2018` | 131 | 120 | heterogeneous |
| 13 | `2011` | 115 | 114 | heterogeneous |
| 14 | `2014` | 110 | 103 | heterogeneous |
| 15 | `2008` | 101 | 99 | heterogeneous |
| 16 | `q1` | 99 | 99 | heterogeneous |
| 17 | `q2` | 96 | 96 | heterogeneous |
| 18 | `liberal` | 322 | 85 | heterogeneous |
| 19 | `2004` | 86 | 82 | heterogeneous |
| 20 | `2005` | 139 | 79 | heterogeneous |

All top-20 error populations are gold-heterogeneous. Size supplies leverage, but the largest
error concentrations are precisely the populations for which copying one correction everywhere
is unsafe.

### E. Correct annotations at risk

Of the 16,189 annotations in recurring gold-heterogeneous populations, **7,254 are currently
correct (44.8082%)**. This is the damage ceiling for indiscriminate full-population propagation
within the exception-bearing populations. The other 8,935 are current errors.

### F. Heterogeneity by population size

| Population size | All populations | Heterogeneous populations | Fraction heterogeneous |
|---:|---:|---:|---:|
| 2–4 | 7,418 | 475 | 6.4033% |
| 5–9 | 1,770 | 310 | 17.5141% |
| 10–49 | 961 | 275 | 28.6160% |
| 50–99 | 69 | 39 | 56.5217% |
| 100+ | 38 | 25 | 65.7895% |

Plot: [heterogeneity_by_population_size.pdf](./heterogeneity_by_population_size.pdf).

The size–heterogeneity relationship is strongly positive in these descriptive buckets. The Phase
0.5 averages are confirmed directly: recurring heterogeneous populations average **14.4030**
annotations, versus **4.6359** for recurring homogeneous populations. This is descriptive rather
than a causal or calibrated probability claim.

### G. Oracle-reachable benefit ceiling by population structure

| Gold population structure | Current errors | Share of all errors |
|---|---:|---:|
| Homogeneous | 11,700 | 56.6998% |
| Heterogeneous | 8,935 | 43.3002% |
| **Total** | **20,635** | **100.0000%** |

The homogeneous total includes 6,600 singleton errors, which are safe but have no propagation
leverage; the remaining 5,100 homogeneous errors occur in recurring populations. The 8,935
heterogeneous-population errors require an exception-aware boundary to realize their benefit
without exposing the 7,254 currently correct annotations in those populations to damage.
