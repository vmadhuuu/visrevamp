# W1a: does choosing *which* items a reviewer verifies change repair outcomes?

Free methods only (no paid LLM calls). Five references:
- S2abEL (scientific tables);
- AIDA;
- AIDA scored against CleanCoNLL (`aidaclean`);
- WNED-CWEB;
- WNED-WIKI.

The reviewer is **simulated** from reference labels. Code: `src/selection.py`,
`src/selection_summary.py`. Outputs: `outputs/selection/` (`summary.csv`, `paired.csv`,
`llm_pool_vs_E.csv`, `runs_*.csv`, `error_model.json`).

## Design

**Selection and propagation are crossed.**
- Every selection strategy produces one ordered verification list per trial. Budget N uses its
  first N items, at budgets 2, 5, 10, 20 and 50.
- The **same list** is scored with eight propagation methods, and every strategy is scored with
  the **same** eight.
- Every judgment costs one unit, whether it confirms, corrects or defers.
- Each condition has 10 trial seeds.

**Pools.**
- **Full:** every test mention in a population of size 2 or more (1.6k–4.9k mentions).
- **LLM:** the 20-population pool on which the paid LLM arms were run earlier (73–111 mentions).

**Selection strategies.** None reads gold for selection. Adaptive strategies see only the answers
to items they already picked.

| Strategy | Picks next |
|---|---|
| random | uniform |
| pps_roundrobin | the order used in every earlier run |
| uncertainty_margin | lowest linker margin |
| diversity_kcenter | farthest-first in MiniLM space |
| degree / degree_one_per_pop | most neighbours with cosine ≥ τ (the second takes one per population, largest population first) |
| error_x_size_one_per_pop | one per population, populations ranked by (mean estimated error × size). A static, model-free shortcut. |
| **boundary** | the item with the largest one-step expected net gain under a nearest-neighbour boundary model (below) |
| boundary − uncertainty / − impact / − risk | ablations |

**Boundary selector.**
- For each candidate x, with q(x) the estimated chance that x's current link is wrong:
  `EV(x) = q(x)·V(x corrected) + (1−q(x))·V(x confirmed) − V(now)`.
- **V** counts direct fixes, plus, for every propagation the model would schedule, q − (1 − q):
  an expected repair minus an expected damage.
- **Propagation model:** within a population, a mention takes the fix of its nearest corrected
  item if cosine ≥ τ and that item is nearer than any confirmed item. Implemented as the new arm
  **D1n**.
- **q** starts from an error estimate q0 and is updated by a similarity kernel over judged
  members, so items near both a correction and a confirmation sit near 0.5 (conflicting
  interpretations).
- **q0** is a logistic regression on label-blind features: linker margin, link source, population
  size, cosine to the population centroid, population cohesion.
  - It is fitted on the **dev split** and frozen, a heuristic score and not calibrated.
  - Dev AUC 0.78–0.85. Test AUC, a diagnostic only, is 0.64–0.84, weakest on S2abEL.
- **τ** is the frozen dev threshold of D1p.
- **Ablations:**
  - −uncertainty: q0 replaced by the dev base error rate;
  - −impact: V counts x itself only;
  - −risk: V ignores expected damage.

**Propagation methods** (unchanged from the earlier study, plus D1n):
- B direct only;
- D0 blanket same surface;
- D1p embedding threshold;
- D1n nearest-neighbour with negatives;
- D2n k-NN label spreading;
- C2/C3 HarmonyGNN (C3 adds scope);
- Cx the same gates without the GNN.

## Results

### 1. Selection matters far more than propagation

Full pool, D1n propagation. Each cell is mean net gain (mean damage). n = 10 trials; the
boundary and error × size orders are deterministic apart from ties.

| Dataset | random @20 | boundary @20 | random @50 | error×size @50 | **boundary @50** |
|---|---|---|---|---|---|
| S2abEL | 42.5 (3.8) | 103 (2) | 99.9 (7.9) | 223 (15) | **240 (14)** |
| AIDA | 35.9 (2.2) | 121 (0) | 82.6 (6.4) | **229 (11)** | 227 (1) |
| AIDA→CleanCoNLL | 38.8 (3.1) | 141 (10) | 87.8 (7.0) | 229 (18) | **258 (12)** |
| CWEB | 44.0 (0.2) | 237 (1) | 101.9 (2.6) | 361 (11) | **412 (1)** |
| WNED-WIKI | 11.5 (1.4) | 49 (8) | 32.6 (3.7) | 71 (10) | **94 (15)** |

- **Boundary vs random:** 2.3–5× the net gain at the same budget. It beats random in all
  10/10 trials on every dataset at budgets 20 and 50.
- **Damage rises in absolute terms but far less than repairs.** At @50 it goes up by at most
  +11 (WNED-WIKI 15 vs 3.7), against +61 to +310 net.
- **Boundary vs least-confident first:** better everywhere, by +31 to +282 net. Least-confident
  sampling spends the budget inside one population, because the linker margin is per surface, so
  nothing is left to propagate.
- **Net repairs per judgment @50:** boundary 1.9–8.2 vs random 0.65–2.0.

**Propagation, holding the selection fixed** (boundary order, @50):
- D1n ≈ D1p ≈ D0 blanket.
- HarmonyGNN C2/C3 nets less (e.g. CWEB 225 vs 412) at equal or higher propagation precision
  (CWEB 0.989 vs 0.987; S2abEL 0.968 vs 0.856).
- **The GNN still has no effect:** C2 and Cx (no GNN) differ in 3 of 550 cells, by at most 0.8.

### 2. Most of the gain comes from a simple rule

The static rule `error_x_size_one_per_pop` (verify one member of each large, likely-wrong
population) captures most of the gain over random. The boundary model adds:

| | S2abEL | AIDA | CleanCoNLL | CWEB | WNED-WIKI |
|---|---|---|---|---|---|
| boundary − error×size, net @50 (D1n) | +17 | −2 | +29 | +51 | +23 |
| same @20 | −1 | −13 | +20 | +31 | +12 |

The boundary model's own contribution is real on 3–4 of 5 references, at +8% to +32%. It is
negative on AIDA.

**Caveat:** both orders are deterministic, so the "10/10 wins" in `paired.csv` are effectively
**one** comparison per dataset, not ten.

### 3. Ablations: what drives the boundary selector

Full pool, D1n, net gain @50 (D0 damage @50 in brackets).

| Variant | S2abEL | AIDA | CleanCoNLL | CWEB | WNED-WIKI |
|---|---|---|---|---|---|
| boundary (all parts) | 240 (14) | 227 (3) | 258 (13) | 412 (26) | 94 (22) |
| − uncertainty (q0 := base rate) | 239 | 139 | 140 | 402 | 61 |
| − impact | 174 | 55 | 64 | 174 | 59 |
| − risk | 240 (22) | 238 (35) | 259 (30) | 420 (59) | 93 (21) |
| degree_one_per_pop (connectivity only) | 218 | 119 | 126 | 364 | 60 |

- **Expected impact (coverage) is the largest factor.** Without it, the selector is roughly
  error-hunting and loses 27–76%.
- **The error estimate matters where errors are not obvious from structure** (AIDA, CleanCoNLL,
  WNED-WIKI: −35% to −46% without it). It hardly matters on S2abEL and CWEB.
- **Risk awareness barely changes net gain but halves or more the damage under blanket
  propagation** (AIDA 35→3, CWEB 59→26). That is a safety effect, not a coverage effect.
- **Connectivity alone is decent** on S2abEL and CWEB. Under blanket propagation it causes the
  most damage of any strategy: AIDA @50 damage 100, net 68.

### 4. LLM rules with the same selection (paid, run 2026-10-28)

The LLM-rules arm (E) was run on the small LLM pool with the boundary and error×size orders,
receiving exactly the judgments the free arms receive.
- 50 runs, 195 calls, 0 errors, **$2.39**. Total study spend is now $11.79.
- Script: `src/selection_llm.py`. Results: `outputs/selection/llm_E_by_strategy.csv`.
- One trial per cell, since the orders are deterministic.

Net gain (damage); the cached pps column is the mean of 5 seeds.

| Dataset | Budget | E, pps order (cached) | E + error×size | E + boundary | D1n + error×size | D1n + boundary |
|---|---|---|---|---|---|---|
| S2abEL | 5 | 19.2 | 28 (0) | 26 (0) | 26 (2) | 25 (1) |
| | 20 | 57.6 | **63** (0) | 50 (0) | 59 (2) | 48 (2) |
| AIDA | 5 | 6.6 | 9 (0) | 9 (0) | 12 (0) | 12 (0) |
| | 50 | 22.8 | 20 (0) | **26** (0) | 20 (0) | 24 (0) |
| CleanCoNLL | 5 | 5.6 | 9 (0) | 9 (0) | 12 (0) | 12 (0) |
| | 50 | 22.2 | 19 (0) | 24 (0) | 19 (0) | **27** (0) |
| CWEB | 5 | — | **32** (0) | 30 (0) | 29 (0) | 28 (0) |
| | 20 | 47.0 | 50 (0) | 50 (0) | 47 (0) | 50 (0) |
| WNED-WIKI | 5 | — | 9 (0) | 11 (0) | 8 (1) | 10 (1) |
| | 20 | 15.2 | 16 (0) | **22** (0) | 15 (1) | 21 (1) |

All budgets are in the CSV.

- **Selection helps the LLM as much as it helps the free arms.** At small budgets, E with either
  active order beats E with the old random order: S2abEL @5 26–28 vs 19.2; AIDA @2 8 vs 1.6.
- **Given the same selection, LLM rules ≈ the simple nearest-neighbour rule (D1n).** Most cells
  differ by 3 or less.
  - E damages at most 1 correct link per run; D1n damages 0–2.
  - E is a little behind on AIDA and CleanCoNLL at small budgets (9 vs 12).
- **Boundary vs error×size has no consistent winner under E either.** Boundary is ahead on
  WNED-WIKI @20 (+6) and AIDA @50 (+6). Error×size is ahead on S2abEL @20 (+13) and CWEB at
  small budgets.
- **The 20-population pool limits what this can show.** CWEB reaches its ceiling (50) by 20
  judgments under every arm.

## Assessment

**Supported:**
- Choosing what to verify changes net repairs by 2–5× at equal budget, on all five references.
  Damage grows much less than repairs.
- This effect is larger than any difference between propagation methods measured in this study.

**Not supported yet:**
- **That the boundary model is the reason.** A simple "one item per large, likely-wrong
  population" rule gets 75–100% of the way.
- **That HarmonyGNN contributes anything.**
- **That any propagation method, LLM included, matters once the selection is good.** With
  the same selection, LLM rules and the nearest-neighbour rule tie within about 3 net. The
  benefit belongs to the selection, and it carries over to whichever propagator is used.

**Mechanism.** The gain depends on errors repeating within same-surface populations. The prior
linker links by surface, so whole populations are wrong together. WNED-WIKI, where errors rarely
repeat, gains least in absolute terms. Any new dataset (MedMentions) must first be checked for
this structure.

**Limits.**
- Reviewer answers are simulated from reference labels; CWEB and WNED-WIKI references are
  themselves automatic.
- q0 is fitted on labelled dev data, which a real deployment would need to provide.
- The deterministic strategies have effectively one trial each.
- D1n is the propagation model the boundary selector assumes, which favours that pairing. The
  ranking holds under D0, D1p and C3 too.

## Next steps

1. **MedMentions (W1b): go, conditionally.** The selection effect is consistent across five
   references and two data types. Before any modelling, measure on MedMentions with a standard
   biomedical linker whether its errors repeat within surface populations. If they repeat about
   as rarely as on WNED-WIKI, expect small absolute gains.
2. **Context-aware starting links (ReFinED): blocked on installation permission.** The script is
   ready (`src/refined_links.py`). This is the decisive test of whether boundary selection beats
   error×size once errors no longer come in whole same-text groups. About $8 of the approved
   paid budget remains for running E on those links.
3. **Keep HarmonyGNN only as a comparison.** Nothing here gives a reason to develop it further.
