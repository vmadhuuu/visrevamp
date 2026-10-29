# Failure taxonomy

**Read this first: what the categories are.**
- These are the errors of a context-free prior linker, the "initial annotations" being repaired,
  plus the residual errors of the repair arms. They are measured on the test split.
- Sources: `outputs/taxonomy.json` (`src/taxonomy.py`), `outputs/runs/A_residual_errors.json`,
  `outputs/c_gate_diagnostic.json` and `qualitative_cases.jsonl`.

**Evidentiary status.**
- Nothing here is human-verified. Every label is a *disagreement with the benchmark reference*.
- We distinguish four statuses:
  - **reference-confirmed error**: the initial link disagrees with a reference that is plausibly
    right;
  - **model disagreement**: an LLM disagrees with the reference;
  - **potentially valid alternative**: both readings are defensible under different conventions;
  - **unresolved**.
- Because no adjudication has been done, the first category cannot be separated from the last
  two by measurement. Examples are assigned to them below only by reading the logged evidence.

## 1. Prevalence of initial-link failure categories (test split)

Categories overlap (an error can be in a heterogeneous population *and* a missed link).
`AIDA-C` is AIDA scored against CleanCoNLL's expert-corrected links.

| Category | S2abEL (1,217) | AIDA (2,217) | AIDA-C (2,384) | CWEB (2,415) | WNED-WIKI (1,217) |
|---|---|---|---|---|---|
| Missed link (NIL → entity) | 824 | 1,593 | 1,735 | 520 | 97 |
| Wrong entity | 308 | 573 | 621 | 1,895 | 1,120 |
| … of which granularity / version family (`pascal-voc` vs `pascal-voc-2007`, `deeplab` vs `deeplabv2`) | 141 | not measurable from opaque IDs | — | — | — |
| Spurious link (entity → NIL / out-of-KB) | 85 | 51 | 28 | 0 (no NIL gold) | 0 (no NIL gold) |
| In a contextually heterogeneous population (homonym, metonymy, column role) | 325 | 559 | 634 | 620 | 495 |
| In a population that also has correct links (a fix valid for one subpopulation only) | 180 | 333 | 390 | 359 | 256 |
| Reference target not retrieved by candidate generation (missing evidence) | 704 | 1,305 | 1,429 | 1,331 | 378 |
| Reference target missing from the KB snapshot (outdated KB) | 135 | n/a (live Wikidata) | n/a | n/a (ZELDA inventory) | n/a |

## 2. Are the failures systematic and repeated?

A *pattern* is (surface, wrong initial label, reference label).

| | S2abEL | AIDA | AIDA-C | CWEB | WNED-WIKI |
|---|---|---|---|---|---|
| Errors in patterns with ≥ 2 instances | 837 (69%) | 1,476 (67%) | 1,601 (67%) | 1,631 (68%) | **274 (23%)** |
| Errors in patterns with ≥ 5 instances | 384 (32%) | 517 (23%) | 569 (24%) | 998 (41%) | 55 (5%) |
| Distinct repeated patterns | 223 (107 cross-paper) | 440 (256 cross-doc) | 475 | 349 (114 cross-doc) | 102 (50 cross-doc) |
| Mean instances per repeated pattern (upper bound on repairs per judgment if one judgment resolved a pattern) | 3.75 | 3.35 | 3.37 | 4.67 | 2.69 |
| Wrong-entity errors that are in repeated patterns | 90% | 88% | 87% | 73% | 24% |
| Mixed-population errors that are in repeated patterns | 93% | 88% | 87% | 84% | 44% |

**Interpretation.**
- On S2abEL, AIDA and CWEB the failures are systematic: two-thirds of errors share a fix with at
  least one other mention.
- **WNED-WIKI is the exception.** Its errors are mostly one-offs, which matches its weak
  propagation results.
- The ceiling is modest even where errors repeat: about 3.4–4.7 instances per pattern. One
  representative decision realistically resolves a handful of mentions, not dozens.
- This ceiling holds when patterns are keyed by surface. Cross-surface conventions (e.g. "link
  all GLUE task cells to GLUE") could raise it; we did not measure those.

## 3. Failures that survive the autonomous agent (arm A, label-blind 20-population pools)

Source: `outputs/runs/A_residual_errors.json`. The pools hold 76 (S2abEL), 29 (AIDA, both
references), 50 (CWEB) and 28 (WNED-WIKI) initial errors.

| Residual reason | S2abEL | AIDA (= AIDA-C) | CWEB | WNED-WIKI |
|---|---|---|---|---|
| Fixed by the conservative, verified agent | 18 | 8 | 19 | 6 |
| **Reference target not among the agent's candidates** | **32** | **11** | 0 | 3 |
| Abstained (target not in candidates) | 3 | 3 | **19** | 1 |
| Abstained (target offered) | 0 | 0 | 0 | 3 |
| Kept the wrong label although the reference target was offered | 14 | 1 | 2 | **7** |
| Proposed a different wrong label | 7 | 6 | 10 | 7 |
| Right fix proposed but filtered by verifier/confidence | 1 | 0 | 0 | 1 |

- CleanCoNLL changes none of the AIDA pool's 29 initial errors, so the AIDA and AIDA-C residuals
  coincide.
- On CWEB the missing-target cases show up as abstentions, not as wrong picks.

**Caveat that favours the agent.**
- Arm A had no search tool; it saw only the retrieved candidates.
- In several AIDA cases it *named* the right referent but had no candidate to point to:
  - "acronym explicitly expands to South Lebanon Army, absent from candidates";
  - "NHL standings refer to the Hartford Whalers … no team candidate".
- A search-capable agent would likely close part of the "not in candidates" gap. This residual
  is therefore partly an artefact of our agent design, not a capability limit.

## 4. The agent's high-confidence disagreements with the reference

Verbal confidence on all agent decisions in the pools:

| | S2abEL | AIDA (= AIDA-C) | CWEB | WNED-WIKI |
|---|---|---|---|---|
| "high", agrees with reference | 41 | 67 | 76 | 46 |
| "high", **disagrees** with reference | **51** | **25** | **15** | **21** |
| "medium" agrees / disagrees | 1 / 5 | 0 / 0 | 0 / 1 | 1 / 1 |
| abstain | 4 | 3 | 19 | 4 |

Verbal confidence carries little information. On S2abEL most "high" decisions disagree with the
reference.

Reading the logged cases, the disagreements fall into three groups:

- **NIL policy and demonym convention (AIDA).** The 7 links the AIDA agent "damaged":
  - `Kim Do Hoon` (×3) and `Tallinna Pank` (×3) are NIL in the reference, but entities exist in
    Wikidata today (Kim Do-hoon, Tallinn Bank).
  - `Portuguese` (hosts of a qualifier) is linked to the country by AIDA's demonym convention,
    while the agent picked the national team.
  - **CleanCoNLL's expert re-check kept all seven as they are** (NIL, NIL, country). The earlier
    reading of the NIL cases as "reference staleness" is therefore withdrawn. They are a NIL
    policy that an expert relabeling upheld, and the agent overrode it.
- **Wikipedia linking convention (WNED-WIKI).** `medium pace` (cricket bowling style, ×5) links
  to *Seam bowling* in the editors' hyperlinks; the agent chose *Fast bowling*. Both are
  defensible, and only a convention decides.
- **Genuine agent errors (CWEB).** `A329` (×2; the A329 road) and `SC` (South Carolina, in
  "ACLU/SC") were unlinked to NIL.
- **Unstated conventions (S2abEL).**
  - `SST-2 (acc)` and `QNLI (acc)` are linked to **GLUE** in the reference; the agent kept SST-2
    and QNLI.
  - `Li-GRU` (the paper's own Light GRU) is linked to **GRU**; the agent kept NIL as a new method.
  - `RGB` (an input modality column) is linked to **NYUv2**; the agent kept NIL.
  - In each case the agent's reading is defensible. The reference encodes a convention that
    appears nowhere in the evidence.
- **Granularity inconsistency in the reference itself.** VOC class-name cells (`boat`, `table`)
  are linked to `pascal-voc-2007` in one paper and `pascal-voc` in another. Neither the agent nor
  any propagation method can be "right" for both.

## 5. Corrections that look plausible because of embedding similarity

The test: cross-surface propagation (D1g, threshold frozen on dev: 0.95 S2abEL, 0.75 AIDA,
0.7 AIDA-C, 0.6 CWEB and WNED-WIKI) at 20 judgments, trial 11, full test pool.

| | S2abEL | AIDA | AIDA-C | CWEB | WNED-WIKI |
|---|---|---|---|---|---|
| Propagated to *other* surfaces | 19 | 135 | 129 | 0 | 0 |
| … correct per reference | 15 | **0** | **0** | — | — |
| … overwrote a correct link | 4 | **49** | **39** | — | — |

- On CWEB and WNED-WIKI the dev-calibrated threshold never crossed surfaces at this budget.
- In those two datasets the population boundary is therefore not what limits damage; blanket
  same-surface propagation is the risky arm (`research_decision.md`, Q4).

Examples:
- S2abEL: a `Res50 → ResNet` correction leaked to `RefineNet [13]` and `OCNet` cells in
  backbone-like columns.
- AIDA: corrections leaked onto `Turkey` and `Mushtaq Ahmad` mentions whose reference is NIL.

In text, embedding-similar context is a poor proxy for "same referent". Everything outside the
seed's surface population is high-risk.

## 6. Corrections valid for one subpopulation, harmful for another

**Prevalence.**
- AIDA has 84 test populations that mix wrong and correct initial links (475 correct mentions at
  risk), and 109 within-document groups where one surface has different reference targets.
- Examples: `england` (country vs. cricket team), `milan` (city vs. AC Milan), `hartford` (city
  vs. Whalers), `newcastle` (port vs. Newcastle United).
- S2abEL has 29 such populations (75 at risk), mostly legitimate column roles: `en→de` as WMT
  2015 vs. 2016 test sets, `test` as SICK vs. SNLI.
- CWEB has 96 mixed populations (422 at risk) but only 14 within-document conflict groups.
- WNED-WIKI has 144 mixed populations (268 at risk) and 83 within-document groups, e.g. `haifa`
  as city vs. club, and `hungary` as country vs. speedway team in one article.

**Measured consequence (full test pools, 50 judgments, mean of 5 trials).**

Correct links overwritten:

| Arm | S2abEL | AIDA | AIDA-C | CWEB | WNED-WIKI |
|---|---|---|---|---|---|
| Same-surface blanket (D0) | 3.6 | 31.8 | 30.4 | 33.4 | 19.2 |
| Cross-surface embedding (D1g) | 11.4 | 44.4 | 44.0 | 2.4 | 3.0 |
| k-NN label spreading (D2n) | 53.4 | 13.4 | 10.2 | 3.4 | 3.0 |
| VisRevamp C (any variant) | 0.0 | 2.0 | 0.4 | 0.2 | 1.6 |
| Same-surface embedding threshold (D1p) | 0.8 | 7.2 | 6.8 | 2.6 | 6.2 |

**Can a representative human decision resolve these?**
- In the LLM pools, arm E turned a few seeds into explicit, correct subpopulation rules.
  Examples:
  - `milan`: "correct to the city when it is a newsroom location; keep AC Milan in football
    contexts";
  - `hartford`: "NHL-team correction; geographic mentions are outside it".
- Arm E made 0 damaging changes at every budget on both AIDA references, and at 20 judgments on
  CWEB and WNED-WIKI.
- So yes. But the decision that needs a human is *which target is right for which use*; drawing
  the line once that is known is something both C and an LLM did.

## 7. Missing, insufficient or contradictory evidence

- **Missing.**
  - Test errors with the reference target outside the retrieved candidates: S2abEL 58%, AIDA
    59%, CWEB 55%, WNED-WIKI 31%.
  - For S2abEL, 135 errors point to targets absent from the archived KB: Papers with Code shut
    down, and 40 of 277 gold targets are missing from the archive.
  - A reviewer's correction supplies such a target directly. This is the clearest mechanism by
    which human seeds beat the autonomous agent here (§3).
- **Contradictory.** See the VOC granularity inconsistency (§4) and AIDA's within-document
  `england` / `wigan` / `israel` splits. These are contradictory only if one assumes one target
  per surface per document; most are legitimate metonymy.

## 8. Where human decisions could plausibly resolve many instances

| Decision type | Example | Instances touched (test) | Could the agent make it alone? |
|---|---|---|---|
| Convention: link task cells to the benchmark suite | `SST-2 (acc)`, `QNLI (acc)` → GLUE | 3 + 3 cells (one paper) | No: absent from the evidence |
| Convention: variants link to parent method | `Li-GRU` → GRU, `Res50` → ResNet | 10 `Li-GRU` cells in 2 papers | No: the agent called it a new method |
| Policy: NIL relative to which KB snapshot | `Kim Do Hoon`, `Tallinna Pank` | 6 in the AIDA pool | It is a choice, not a fact (CleanCoNLL kept NIL) |
| Target supply when retrieval fails | `SLA` → South Lebanon Army; `Hartford` → Whalers | 7 + 6 mentions | Partly (with a search tool) |
| Reference authority | VOC 2007 vs. VOC class cells | 2 tables | No: needs correction authority |
| Convention: which article a style term links to | `medium pace` → Seam bowling (WNED-WIKI) | 5 in the pool | No: both readings defensible |

**Not observed:** cases where a human-drawn boundary was needed after the target was known. Both
the propagation arms and the LLM rule arm handled scope once a seed supplied the target (see
`boundary_ablation.csv` and `research_decision.md`).
