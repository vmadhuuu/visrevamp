# W1b: does selection still help with a strong, context-aware linker (ReFinED)?

Free methods only: no paid LLM calls and no UI changes. Code:
- `src/refined_links.py` (runs in `.venv-refined`);
- `src/refined_corpus.py`;
- `src/selection.py` (new variants and strata).

Outputs: `outputs/selection/runs_*_rf.csv`, `outputs/audit/*_rf.json`. The reviewer is
**simulated** from reference labels.

## Setup

- **Initial links come from ReFinED** (Ayoola et al., NAACL 2022) for our exact mention spans.
  - Model: `aida_model`, entity set: Wikipedia (6.2M entities).
  - The general Wikipedia model would suit CWEB and WNED-WIKI better, but needed about 4.2 GB
    more disk than was free (about 2.3 GB). The AIDA model was used for all four datasets.
- **Mentions, references, embeddings, budgets (2–50), pools, the 10 trial seeds and the
  propagation methods are unchanged.**
- **Frozen thresholds were re-fitted on each dataset's dev split.**
- **New datasets:** `aida_rf`, `aidaclean_rf`, `cweb_rf`, `wnedwiki_rf`.
- **New selection variants:**
  - **boundary-one_per_pop:** the same expected-value ranking, but never a second judgment in
    the same population. Tests whether any gain comes from probing a boundary inside a
    population.
  - **boundary-linker_q / error_x_size-linker_q:** the error estimate is 1 − ReFinED's margin.
    **No labelled dev data is used.**
- **Strata** (reference labels, scoring only):
  - **hetero:** the population's references contain two or more entities (the ambiguous groups);
  - **recurrent:** some wrong link is repeated two or more times;
  - **low_recurrence:** errors exist but none repeats;
  - **clean:** no errors.

  Hetero overlaps the other two.

## 1. The linker is much stronger, and errors repeat less

Test split, all mentions.

| | Prior linker accuracy | ReFinED accuracy | Errors repeated within the same surface (prior → ReFinED) | Populations mixing right and wrong links |
|---|---|---|---|---|
| AIDA | 0.605 | **0.840** | 67% → 56% | 84 → 99 |
| AIDA→CleanCoNLL | 0.575 | **0.854** | 67% → 52% | 101 → 107 |
| CWEB | 0.670 | 0.719 | 68% → 53% | 96 → 197 |
| WNED-WIKI | 0.747 | 0.836 | 23% → 16% | 144 → 112 |

- **ReFinED's remaining AIDA errors are mostly links to entities the reference marks NIL** (558;
  432 against CleanCoNLL).
- **Many are probably out-of-KB in AIDA's 2011 YAGO snapshot, not ReFinED mistakes.** They are
  scored as errors anyway.
- **More than half of the errors still repeat within a surface,** except on WNED-WIKI.

## 2. Selection still matters, at smaller absolute scale

Full pool, net gain (damage) at 50 judgments.

| Selection → | random | uncertainty (margin) | error×size (dev) | error×size (no labels) | **boundary** (dev) | boundary (no labels) |
|---|---|---|---|---|---|---|
| **D1n** AIDA-rf | 14 (4) | 43 (9) | 61 (6) | 66 (14) | 76 (9) | **85** (11) |
| AIDA→CleanCoNLL-rf | 8 (1) | 40 (1) | 43 (2) | 50 (3) | 76 (2) | **80** (2) |
| CWEB-rf | 44 (1) | 106 (0) | 198 (0) | 218 (0) | **254** (0) | 241 (0) |
| WNED-WIKI-rf | 14 (3) | 35 (10) | 35 (17) | 45 (13) | **49** (16) | 44 (8) |
| **C3 (HarmonyGNN + scope)** AIDA-rf | 14 (4) | 43 (0) | 60 (1) | 73 (1) | 74 (3) | **78** (1) |
| AIDA→CleanCoNLL-rf | 8 (3) | 47 (0) | 57 (1) | 67 (1) | 84 (1) | **89** (1) |
| CWEB-rf | 30 (1) | 62 (0) | 111 (0) | 118 (0) | **145** (0) | 135 (0) |
| WNED-WIKI-rf | 15 (1) | 40 (4) | 38 (5) | 43 (5) | **49** (5) | 44 (4) |

- **Boundary selection beats random by 3.5–10× in net per judgment** (1.0–5.1 vs 0.16–0.87).
- **It beats error×size by +14 to +56 net under D1n,** a larger relative margin than with the
  weak linker: +25% to +77% vs −1% to +32% before.
- **It beats least-confident first by +14 to +148.**
- **No labelled dev data is needed.**
  - The linker-confidence version of the boundary selector is within about ±13 of the
    dev-trained one on the ReFinED data, and better on both AIDA variants.
  - On the weak-linker data it loses more: CWEB 364 vs 412, S2abEL 194 vs 240.
- **Absolute gains are smaller than with the weak linker** because there are fewer errors to fix.
  For example, AIDA @50: 76 net with ReFinED links vs 227 with the prior links.

## 3. Where the gain comes from: ranking groups, not drawing boundaries inside them

Your point 5: is the gain genuine boundary reasoning?

- **The boundary selector almost never probes a second item in a group.** Of 50 judgments, 0–6
  go to a group it has already judged.
- **Forbidding that entirely (boundary-one_per_pop) changes nothing.**
  - Identical in 299 of 360 cells.
  - Where they differ, one-per-group is better 37 times and worse 24, with a mean −1 net.
- **What the selector does differently from error × size is how it ranks groups.** It weighs
  how many members are close enough to inherit a fix, and how likely each of those is wrong,
  instead of the group's raw size. That is expected-impact ranking, a cousin of
  expected-error-reduction active learning, not probing a frontier.

**By stratum** (D1n, @50, net (damage); boundary / error×size / uncertainty):

| | Ambiguous (hetero) groups | Recurrent errors | Low-recurrence errors |
|---|---|---|---|
| AIDA-rf | 10 (9) / **24** (6) / 10 (9) | **67** / 56 / 31 | 9 / 5 / **12** |
| AIDA→CleanCoNLL-rf | **42** (2) / 26 (2) / 17 (1) | **67** / 37 / 29 | 9 / 6 / **11** |
| CWEB-rf | 52 (0) / 51 (0) / 29 (0) | **249** / 198 / 93 | 5 / 0 / **13** |
| WNED-WIKI-rf | 28 (16) / 18 (17) / 28 (10) | **33** / 27 / 7 | 16 / 8 / **28** |

- **Recurrent errors:** boundary selection wins on all four datasets. This is where its
  advantage comes from.
- **Ambiguous groups:** no consistent advantage. It loses on AIDA-rf (10 vs 24), wins on
  CleanCoNLL-rf (42 vs 26), and ties on CWEB-rf and WNED-WIKI-rf.
- **Low-recurrence errors:** propagation has little to work with. Least-confident first, i.e.
  plain error hunting, is best everywhere, and every method's gains are small (≤ 33).

## 4. Propagation now matters: stopping rules prevent damage

Unlike the weak-linker data, the propagation method changes the outcome on strong-linker data,
because populations are more mixed. Boundary order, @50, net (damage):

| | D0 blanket (no stopping) | D1n (stops at nearer confirmations) | C3 (HarmonyGNN + negatives + scope) | Cx (same gates, no GNN) |
|---|---|---|---|---|
| AIDA-rf | 54 (32) | 76 (9) | 74 (3) | = C2 |
| AIDA→CleanCoNLL-rf | 44 (49) | 76 (2) | 84 (1) | = C2 |
| WNED-WIKI-rf | 18 (45) | 49 (16) | 49 (5) | = C2 |
| CWEB-rf | **286** (12) | 254 (0) | 145 (0) | = C2 |

- **Using confirmed items as stopping evidence cuts damage 3–25×** relative to blanket
  same-surface propagation, on the three datasets with mixed populations.
- **On ambiguous groups blanket propagation is net-negative or zero** (e.g. AIDA-rf hetero −13
  with 32 damage).
- **The GNN still contributes nothing.** C2 and Cx (no GNN) differ in 7 of 630 cells, by at
  most 4. The gates and negatives do the work.

## Assessment: PIVOT

**GO (supported on both weak and strong linkers, without labelled dev data):**
- **Repair-aware verification selection.** Rank what to verify by expected repair impact, i.e.
  the error likelihood of the members a fix would reach. It beats random, uncertainty, diversity,
  connectivity and the error × group-size rule on recurrent errors.
- **Stop-aware propagation.** Use confirmations as negatives so fixes stop at nearer correct
  items. With a strong linker this is what keeps propagation safe.

**NO-GO, as currently posed:**
- **"Boundary reasoning" as frontier probing inside ambiguous groups.** The selector does not do
  it, removing it changes nothing, and it shows no consistent advantage on ambiguous groups.
- **HarmonyGNN.** It still has no measurable effect, on either linker.

**Implications for the paper framing.**
- **The defensible algorithmic contribution is narrower:** impact-aware selection plus
  negative-aware stopping.
- **It is close to existing ideas:** expected-error-reduction active learning, and data-cleaning
  prioritisation such as ActiveClean.
- **A VIS paper would therefore rest mainly on the interaction contribution.** That needs its
  own study: a visual vs ranked-list comparison with real reviewers.
- **The three-region view is still meaningful:** "batch-fixable" (high-impact recurrent groups),
  "stop region" (confirmations) and a small "frontier". The frontier region is not where the
  measured value comes from.

**Caveats.**
- The reviewer is simulated.
- CWEB and WNED-WIKI references are automatic.
- ReFinED's AIDA model was used on web and Wikipedia text.
- The deterministic strategies are effectively one trial each.
- Strata are defined from references for analysis only.

## Next steps

1. **MedMentions (W1c).** Test whether impact-aware selection and stop-aware propagation
   generalise to a new domain with a strong biomedical linker. First measure recurrence: with
   WNED-WIKI-level recurrence (16–23%), expect small gains.
2. **If the frontier idea is to be kept,** it needs a version that demonstrably probes
   ambiguous groups and wins there, e.g. a selector that values splitting a mixed group.
   Treat that as a new hypothesis, not a finding.
3. **No paid calls are needed for the above.** About $17.60 of the approved $20 remains.
