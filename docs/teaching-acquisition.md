# Can uncertainty-aware coverage buy more repair at 2–5 judgments?

**Phase 44.** Two parts: the pre-declared held-out confirmation of R1 from Phase 43, and an
offline benchmark of teaching-example acquisition policies. No production code is changed.

---

# Part 1 — R1 confirmation (held-out, one pass, no retuning)

R1 = apply `local_consistency` and `relative_support` only when the reviewer's evidence is
two-sided; authorize one-sided (clamped) evidence on the structural gates alone. **Declared
before running:** if R1's held-out harm rate exceeds frozen, stop and report unmodified.

368 held-out populations, 216 of them one-sided.

| | Newly correct | Broken | Net | Harm rate | Precision | Recall | Corpus F1 |
|---|---|---|---|---|---|---|---|
| Frozen Phase 36 | 1,083 | 29 | 1,054 | 0.0257 | 0.9610 | 0.7703 | 0.7694 |
| **R1** | **1,140** | 30 | **1,110** | **0.0251** | 0.9556 | **0.8108** | **0.7700** |

## **R1 PASSES.**

+56 net repairs, one additional broken cell, and the harm rate **fell** — the direction
development predicted. 20 populations improved, 1 worsened (`1997-98`, −1). Largest gains: `aut`
(+11), `hayward` (+8), `john taylor` (+6), `stanhope` (+5), `somerset` (+4), `sep` (+4).

R1's recall of recoverable cells (0.8108) exceeds the best Phase 42 operator alternative
(gated propagation, 0.8001) at lower damage — confirming Phase 42's conclusion that the
authorization layer, not the propagation operator, was the binding constraint.

**R1 is frozen for Part 2.** An implementation proposal follows in §7.

---

# Part 2 — Teaching acquisition

## Question

> Can uncertainty-aware coverage recover substantially more multi-repair benefit than the
> current selector at the same 2–5 judgment budget, without increasing collateral damage?

## Answer

**No on benefit. Yes on damage. And it does not move corpus F1.**

| At 3 judgments | Net | Corpus F1 | Ceiling | Harm rate | Query hub percentile |
|---|---|---|---|---|---|
| Teach Next (current) | 1,138 | 0.7704 | 82.3% | 0.0160 | **0.733** |
| **UHerding** | **1,139** | 0.7704 | 81.8% | **0.0094** | **0.496** |
| Oracle | 1,373 | 0.7731 | 98.4% | 0.0067 | 0.518 |

UHerding beats the current selector by **one cell** at 3 judgments and **loses by 18** at 5. It
does cut the harm rate by 41%, and it does eliminate the hub bias completely. Neither changes
corpus F1 in the fourth decimal place.

---

## 1. Setup

923 repair populations (555 development / 368 held-out), R1 frozen. The reviewer's first
judgment is fixed — correct the seed cell — and every policy chooses the **subsequent**
judgments. A queried cell becomes a positive example if the correction is accepted there and a
counterexample otherwise; that answer is revealed only after the query and is never used to
choose it.

**Acquisition uses no gold.** Inputs are the graph, the current propagation state, and the
existing Teach Next signals. The `oracle` policy is the sole exception and exists only as an
upper bound.

Budgets are 2, 3 and 5 judgments per session = 1, 2 and 4 queries after the seed.

### The acquisition family

One rule with two knobs, so the baselines are special cases rather than separate heuristics:

```
gain(s | S) = Σ_x [ max(K[x,s], cover_S(x)) − cover_S(x) ] · u(x)^α
```

- `α = 0` → **MaxHerding**, pure coverage (Bae et al., ICLR 2025)
- `α > 0` → **UHerding**, uncertainty-weighted coverage
- `K = I` → **uncertainty-only** selection

`K` is built from the existing k-NN graph, and `u` is the existing Teach Next uncertainty
(`weak + conflict`, clipped). **`α` and the kernel hop depth were selected on development only**
(grid α ∈ {0.5, 1, 2} × hops ∈ {1, 2}, chosen by net benefit at budget 3) and frozen at
**α = 2.0, hops = 2** before held-out was touched.

On development, **α barely mattered** (net 1,828 / 1,828 / 1,829) while hop depth mattered a lot
(1,716 → 1,828). The tunable that helps is the coverage radius, not the uncertainty weighting.

## 2. Held-out results

368 populations, 1,406 recoverable cells.

| Policy | B2 net | B3 net | B5 net | B3 F1 | B3 ceiling | B3 harm | Net/judgment |
|---|---|---|---|---|---|---|---|
| **Oracle** *(upper bound)* | 1,327 | 1,373 | 1,389 | 0.7731 | 98.4% | 0.0067 | 1.244 |
| Teach Next (current) | **1,124** | 1,138 | **1,166** | 0.7704 | 82.3% | 0.0160 | 1.031 |
| UHerding | 1,117 | **1,139** | 1,148 | 0.7704 | 81.8% | **0.0094** | **1.032** |
| MaxHerding | 1,117 | **1,139** | 1,148 | 0.7704 | 81.8% | **0.0094** | **1.032** |
| Hash order *(prior phases)* | 1,110 | 1,124 | 1,158 | 0.7702 | 81.0% | 0.0129 | 1.018 |
| Random (10 seeds) | 1,102 | 1,117 | 1,161 | 0.7701 | 80.4% | 0.0121 | 1.012 |
| Uncertainty-only | 1,026 | 1,066 | 1,123 | 0.7695 | 76.4% | 0.0073 | 0.966 |

![Teaching acquisition](benchmarks/phase44-teaching/teaching-acquisition.png)

**Every observable policy sits within 4% of every other**, and all of them within ~2% of random.
The spread from worst to best is 1,066 → 1,139 at budget 3; random alone gets 1,117.

**Extra judgments buy almost nothing.** Teach Next goes 1,124 → 1,166 between budgets 2 and 5.
That is 42 additional net repairs for 1,104 additional judgments — **0.038 net per extra
judgment**, against 1.03 for the session as a whole.

### Corpus F1 — the scale that matters

| | F1 |
|---|---|
| GRASP baseline | 0.7570 |
| Worst policy, budget 2 (uncertainty-only) | 0.7691 |
| Current selector, budget 3 | 0.7704 |
| UHerding, budget 3 | 0.7704 |
| Best achievable policy, budget 5 | 0.7707 |
| Oracle, budget 5 | 0.7733 |

**The entire acquisition question is worth at most +0.0033 F1, and the realistically achievable
part is +0.0003.** The repair system as a whole is worth +0.013 over GRASP. Acquisition policy
is not where the remaining value is, and this should not be framed as if it were.

## 3. Why UHerding cannot beat MaxHerding here

**They are byte-identical at every budget.** That is not a bug — the uncertainty term has
nothing to work with:

- Across candidate cells within a population, uncertainty has **standard deviation 0.016**
  (mean range 0.210–0.258).
- In **296 of 368** populations the spread is below 0.01.
- Weighting coverage by `u²` changes the greedy argmax in **1 of 368 populations**.

After one positive seed, uncertainty is a smooth function of graph distance from that seed, and
in a k=15 graph nearly every cell is within 1–2 hops. This is the harmonic-flatness problem that
motivated the Poisson operator in the first place, reappearing in the acquisition signal. It also
matches Phase 40's audit finding that VisRevamp's uncertainty-style signals carry little
information.

**Uncertainty-only selection is the worst policy tested**, below random at every budget — it
concentrates queries on low-degree peripheral cells (query hub percentile 0.370) that teach the
propagation very little.

## 4. The hub bias is real, and herding removes it

Production Teach Next scores
`0.35·uncertainty + 0.35·influence + 0.20·representativeness + 0.10·diversity`, where
`influence` is a degree-weighted uncertainty sum and `representativeness` is normalized degree —
**55% of the weight is degree-derived.**

| Policy | Mean degree percentile of queried cells |
|---|---|
| Teach Next | **0.733** |
| Oracle | 0.518 |
| Random | 0.511 |
| Hash order | 0.506 |
| **MaxHerding / UHerding** | **0.497** |
| Uncertainty-only | 0.370 |

**Teach Next queries the 73rd-percentile hub; herding queries the median cell, exactly where the
oracle queries.** So the hub bias the phase set out to test is confirmed and fixed — and fixing
it buys no net benefit. It does buy lower damage (§5).

**Mode coverage is not the lever it was hoped to be.** Selected examples span 1.03–1.09 distinct
graph components (populations are essentially single-component) and 1.82–2.00 distinct predicted
entities, with the oracle at the *low* end of both (1.03 and 1.82). Spreading queries across
components or predicted entities is not what the oracle does.

## 5. Where the difference actually shows: damage on heterogeneous populations

Held-out, budget 3:

| Policy | Homogeneous net | Homog. ceiling | Heterogeneous net | Hetero. ceiling | Hetero. harm |
|---|---|---|---|---|---|
| Oracle | 828 | 99.2% | **545** | **97.4%** | 0.0137 |
| Teach Next | 809 | 96.9% | 329 | 60.9% | 0.0500 |
| **UHerding** | 791 | 94.7% | **348** | **62.9%** | **0.0289** |
| Hash order | 797 | 95.4% | 327 | 59.9% | 0.0410 |
| Uncertainty-only | **811** | **97.1%** | 255 | 46.1% | 0.0285 |

**On heterogeneous populations UHerding gets more net benefit than the current selector (348 vs
329) at 42% lower harm (0.0289 vs 0.0500).** That is the one place it genuinely wins, and it is
the regime the multi-repair hypothesis cares about.

**Homogeneous populations are finished.** Every policy recovers 94.7–97.1% of a 99.2% oracle
ceiling. There is nothing left there.

**All remaining headroom is heterogeneous**: ~61–63% recovered against a 97.4% oracle ceiling,
a gap of about 35 points.

## 6. What the oracle actually does — and why copying it fails

The oracle's behaviour is distinctive and observable in aggregate:

| | Counterexamples per population | Evidence stays one-sided |
|---|---|---|
| Oracle | **0.60** | **64.1%** |
| Teach Next | 0.86 | 53.3% |
| UHerding | 0.82 | 52.4% |
| Uncertainty-only | 0.92 | 48.9% |

Under R1, one-sided evidence is **ungated**. So the oracle's strategy is partly to ask questions
that *confirm* rather than contradict, keeping the population in the ungated regime where more
repairs are authorized.

That suggests an observable policy — query the cell the propagation already supports most
(highest `positive_connection`), the opposite of uncertainty sampling. **This was conceived after
seeing held-out, so it was tested on development only and is reported as a hypothesis, not a
result.**

Development, budget 3:

| Policy | Net | Harm | One-sided | Counterex./pop | Heterogeneous ceiling | Heterogeneous harm |
|---|---|---|---|---|---|---|
| Oracle | 2,254 | 0.0133 | 67.9% | 0.55 | 87.2% | 0.0245 |
| **Confirmatory** | 1,822 | **0.0873** | **65.0%** | **0.59** | **73.5%** | **0.1856** |
| Teach Next | 1,870 | 0.0269 | 55.5% | 0.80 | 57.1% | 0.0744 |
| UHerding | 1,829 | 0.0168 | 54.2% | 0.80 | 52.9% | 0.0497 |

**It reproduces the oracle's mechanism almost exactly** — 65.0% one-sided against the oracle's
67.9%, 0.59 counterexamples against 0.55 — and lifts heterogeneous ceiling recovery from 57.1%
to **73.5%**. And it is **worse overall**, because harm explodes to 0.0873 globally and 0.1856 on
heterogeneous populations.

**Keeping the evidence one-sided is necessary but not sufficient.** The oracle both stays
one-sided *and* picks cells where propagation is actually correct. Confirming indiscriminately
over-propagates. This closes off the most obvious remaining idea.

## 7. Conclusions

1. **R1 is confirmed on held-out and is ready to propose**: +56 net, +1 broken, harm rate 0.0257
   → 0.0251, recall 0.7703 → 0.8108.
2. **UHerding does not recover substantially more benefit.** +1 net at budget 3, −18 at budget 5,
   −7 at budget 2 against the current selector. The answer to the phase's key question is no.
3. **It does reduce collateral damage** — 41% lower harm rate at budget 3, and on heterogeneous
   populations it delivers both more net repair and 42% less damage than the current selector.
4. **The uncertainty term in UHerding is inert on this data**, changing the selection in 1 of 368
   populations. The reason is structural: uncertainty is nearly flat across candidates.
5. **The Teach Next hub bias is real (73rd percentile) and herding removes it (50th, matching the
   oracle)** — and removing it does not increase net benefit.
6. **Extra judgments are poor value**: 0.038 net repairs per judgment beyond the second, against
   1.03 for the session overall. The 2-judgment session is close to the efficient point.
7. **The gain is not large enough to materially move corpus F1.** Best achievable acquisition is
   worth +0.0003 F1; the oracle ceiling is +0.0033. Any framing of this work should be about
   damage control and query quality, not benchmark movement.
8. **All remaining headroom is in heterogeneous populations** (61–63% vs a 97.4% oracle ceiling).
   Homogeneous populations are effectively solved at 94.7–97.1% of a 99.2% ceiling.

## 8. Implementation proposal

**Propose implementing R1** (Part 1), which is confirmed on held-out and independently motivated:
in `decision_masks`, apply `local_consistency` and `relative_support` only when `evidence_state`
is two-sided. Required first: propagation-boundary tests covering the one-sided branch per
`AGENTS.md`, and a `docs/decisions.md` entry.

**Do not implement UHerding as the default selector.** It does not improve net benefit and would
be a change with no measurable corpus effect.

**A defensible narrower option**, if damage control is valued for its own sake: use herding
selection **only on populations with multiple distinct predicted entities** — observable at query
time — where it delivers more net repair at lower damage. This was not tested as a conditional
policy and would need its own development fit and held-out confirmation.

**Do not pursue the confirmatory policy** without solving the over-propagation it causes.

## 9. Caveats

1. **Oracle-reviewer simulation throughout** (`docs/decisions.md` entry 120). The reviewer always
   answers correctly and immediately.
2. **The oracle policy is greedy, not globally optimal**, so it is a lower bound on the true
   selection ceiling.
3. **The Teach Next reproduction omits its context-completeness filter**, which needs
   `AnnotationCase` fields absent from the cached graphs. Its scoring, low-impact gate and
   resolved discount are reproduced exactly.
4. **`confirmatory` is development-only and post-hoc**, conceived after held-out was seen. It is
   reported as a closed-off hypothesis, not a candidate.
5. **UHerding's α and hop depth were selected on development**, before held-out. No other
   acquisition parameter was fitted.
6. **Random uses 10 seeds**; all other policies are deterministic.
7. **Single repair region per population.** Multi-repair behaviour is unchanged, so "multi-repair
   benefit" here means repairs reached through better teaching within one region.
8. Populations with fewer than 5 occurrences remain excluded.

## Artifacts

- `docs/benchmarks/phase44-teaching/teaching-acquisition.{png,svg,pdf}`
- `docs/benchmarks/phase44-teaching/r1-confirmation.json` — the held-out R1 pass, per population
- `docs/benchmarks/phase44-teaching/held-out-policies.json` — all policies, all budgets, all
  diagnostics, stratified
- `docs/benchmarks/phase44-teaching/development-policies.json` — the same on development, plus
  the confirmatory policy
- `docs/benchmarks/phase44-teaching/development-uherding-grid.json` — the α × hops selection
- `docs/benchmarks/phase44-teaching/scripts/`
