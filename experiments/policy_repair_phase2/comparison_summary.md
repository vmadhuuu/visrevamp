# Comparison summary: conditions A–F

## Setup

- **Data.** Confirmatory AIDA testa: 26 label-blind populations, 165 occurrences, frozen REL
  links. REL starts at 81.8% gold accuracy.
- **Runs.** One run per condition; A and C were replicated with identical final links.
- **Scoring.** Gold accuracy and policy compliance are reported separately. Compliance is judged
  against the explicit policy (C's text) and was labelled by hand for every gold-disagreeing
  outcome ([outputs/eval/aida_testa.compliance_labels.csv](outputs/eval/aida_testa.compliance_labels.csv));
  gold-agreeing outcomes count as compliant.

## Results

| | A autonomous | B inferred policy | C explicit policy | D examples | E clarify | F rules (no LLM) | E+oracle † |
|---|---|---|---|---|---|---|---|
| Final gold accuracy | 0.830 | 0.836 | **0.848** | 0.824 | 0.794 | 0.830 | 0.848 |
| Fixed / broken | 11 / 9 | 13 / 10 | 13 / 8 | 13 / 12 | 5 / 9 | 2 / 0 | 13 / 8 |
| Net vs REL | +2 | +3 | **+5** | +1 | −4 | +2 | +5 |
| Harmful-change rate | 0.31 | 0.29 | 0.24 | 0.32 | 0.60 | 0 | 0.24 |
| Deferred occurrences | 16 | 4 | 0 | 4 | 46 | 0 | 0 |
| **Violations of the explicit policy** | 6 | 6 | **0** | 5 | 6 (+18 deferred) | 23 (coverage gaps) | 0 |
| Gold-disagreeing but policy-compliant | 18 | 21 | 24 | 24 | 10 | 5 | 24 |
| Cost (LLM) | $1.98 | $1.67 + $0.43 inference | $1.45 | $1.54 | $2.13 | $0 | — |
| Tool calls / mean latency | 70 / 15.7 s | 53 / 11.8 s | 47 / 12.5 s | 50 / 14.5 s | 80 / 18.2 s | — | — |
| Cost per net repair | $0.99 | $0.56 | $0.29 | $1.54 | — | $0 | — |

† Policy-oracle diagnostic: where E raised a material question, C's links are substituted. These
are not human answers.

**Replication.** A and C were re-run independently: 0/165 final-link disagreements each. C − A
= +3 net in both replicates.

## Where the differences come from

The categories are from [cross_population_transfer.md](cross_population_transfer.md).
- **The whole C vs A advantage is one population.** `yugoslavia` (+5): A, B, D and E relinked
  1996 "Yugoslavia" to the *Federal Republic of Yugoslavia*; C's rule kept the gold item.
  C then gives back 3 through over-application of its weakest rules: `panamanian` demonym → NIL,
  `turkish` → country, and a `moscow` modifier → club.
- **Sports metonymy is already solved without a policy.** A, B, C and D fix the same competitor
  cases (Benin, Montreal, Oakland, Bulgaria, Sarajevo).
- **`nagorno-karabakh` (−4) is broken by every LLM condition.** The agents prefer the region item
  over the de facto state item the gold uses. Nothing written from train evidence prevented it.
- **Controls** (amsterdam, federal reserve, rugby union) were untouched by every condition: no
  overreach.

## Exploratory testb replication

6 Phase 1 populations, 50 occurrences, *not confirmatory*
([outputs/eval/aida_testb_exploratory.summary.json](outputs/eval/aida_testb_exploratory.summary.json)).

| | A | B | C | D | E | F | E+oracle |
|---|---|---|---|---|---|---|---|
| Net | +11 | +7 | +11 | +6 | +9 | +5 | +11 |
| Broken | 1 | 6 | 6 | 5 | **0** | 0 | 6 |

- **`zairean`.** A, D and E *deferred*; B and C relinked to *Zaire* (5 broken). C's
  geopolitical rule ("link the article the name resolves to") points to the separate *Zaire*
  article that English Wikipedia has today, not the 2010 redirect the gold reflects.
- **Conflict probe X.** A policy that deliberately contradicts gold ("use the period-specific
  state") was followed on 5/5: compliance 1.0, gold accuracy 0.0. The agent follows explicit
  policy even against benchmark convention.

## Bottom line

- An explicit policy makes the agent **policy-compliant**: 0 violations, against 5–6 for every
  other LLM condition.
- **It improves gold accuracy only where the policy encodes the benchmark's convention
  correctly.** On this sample that is one population (+5). The weakly evidenced rules cost 3.
- Inferred policy (B) and examples (D) did **not** carry the one convention that mattered.
- The cheapest condition, rules (F), is safe (0 broken) but nearly inert (+2).
- Clarification (E) is cautious and over-asks. Its questions missed the decisive case, which the
  agent saw as fact rather than convention.
- All differences are small in absolute terms (≤ 5 links of 165), and the policy effects
  concentrate in 2–3 populations. Treat them as directional.
