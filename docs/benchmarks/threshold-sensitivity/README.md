# Sensitivity of the one-sided thresholds (connection gate 0.85, model similarity τ 0.9)

Post-hoc analysis. Nothing in the frozen system was changed or retuned. Script:
[`reproduce/sensitivity_thresholds.py`](../../../reproduce/sensitivity_thresholds.py); raw grid:
[`sensitivity.json`](sensitivity.json).

**Scope.** Both thresholds apply only to *one-sided* sessions (a supporting example, no
counterexample): 550 of the 923 mention populations. Two-sided sessions use neither gate and are
held at the frozen decision in every row. All other settings (graph, HarmonyGNN checkpoint, R1,
session protocol) are the frozen ones. The frozen point reproduces the published result exactly
(3,185 repairs, 3,054 fixed, 85 broken, net +2,969). Outcomes use the oracle-reviewer simulation of
the final evaluation; "fixed" = wrong → correct, "broken" = correct → wrong.

## Connection gate (τ held at 0.9)

| Connection ≥ | Repairs | Fixed | Broken | **Net** | Harm rate | Dev net (broken) | Held-out net (broken) |
|---|---|---|---|---|---|---|---|
| 0.60 | 3,568 | 3,173 | 220 | 2,953 | 6.2% | 1,836 (135) | 1,117 (85) |
| 0.70 | 3,508 | 3,164 | 191 | 2,973 | 5.4% | 1,843 (123) | 1,130 (68) |
| 0.75 | 3,428 | 3,158 | 150 | 3,008 | 4.4% | 1,860 (103) | 1,148 (47) |
| 0.80 | 3,323 | 3,131 | 111 | **3,020** | 3.3% | 1,871 (78) | 1,149 (33) |
| **0.85 (frozen)** | **3,185** | **3,054** | **85** | **2,969** | **2.7%** | **1,847 (61)** | **1,122 (24)** |
| 0.90 | 2,891 | 2,798 | 68 | 2,730 | 2.4% | 1,700 (48) | 1,030 (20) |
| 0.95 | 2,397 | 2,354 | 29 | 2,325 | 1.2% | 1,447 (18) | 878 (11) |

Marginal trade-offs from the frozen point:

- **0.85 → 0.80:** +77 fixed, +26 broken (about 3 fixes per extra break); net +51 (+1.7%), harm
  2.7% → 3.3%.
- **0.80 → 0.75:** +27 fixed, +39 broken. Past this point each step breaks more correct links than
  it fixes.
- **0.85 → 0.90:** −256 fixed for −17 broken (about 15 fixes given up per break avoided).

Net peaks at 0.80 on development and held-out alike; 0.85 is the most conservative setting that
keeps 98% of that peak net with 23% fewer broken cells.

## Model similarity τ (connection held at 0.85)

| τ ≥ | Repairs | Fixed | Broken | Net | Harm rate | Held-out net (broken) |
|---|---|---|---|---|---|---|
| 0 (no model gate) | 3,187 | 3,055 | 86 | 2,969 | 2.7% | 1,123 (24) |
| 0.5 – 0.8 | 3,187 | 3,055 | 86 | 2,969 | 2.7% | 1,123 (24) |
| **0.9 (frozen)** | **3,185** | **3,054** | **85** | **2,969** | **2.7%** | **1,122 (24)** |
| 0.95 | 3,172 | 3,048 | 79 | 2,969 | 2.5% | 1,124 (20) |
| 0.99 | 2,979 | 2,892 | 55 | 2,837 | 1.8% | 1,067 (12) |

At the frozen connection gate τ is almost inert for τ ≤ 0.95 (net within ±1). It matters when the
connection gate is loose: at connection 0.60, τ = 0.9 cuts broken cells from 290 to 220 and raises
net from 2,889 to 2,953. τ = 0.95 is equally defensible (same net, 6 fewer broken); it was not
chosen because τ was frozen on development before held-out was opened, and is not retuned here.

## Reading for the design rationale

- The connection gate sits at the knee of the fix/break curve. It is placed on the conservative
  side deliberately: a broken link silently corrupts a correct annotation, while a missed fix stays
  visible in Review for the reviewer.
- τ is insurance: free at the chosen gate, protective if the gate is relaxed.
- Limits: oracle-reviewer simulation (an upper bound), one session protocol (two judgments), and
  one-sided sessions only.
