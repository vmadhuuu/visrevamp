# Condition D: example-based policy teaching

## Procedure

- **Examples.** 13 corrected AIDA **train** examples: mention, a mention-centred sentence, and
  the correct target. They cover the same sub-rules as C's supporting examples:
  - 4 competitor → team;
  - 1 dateline → place;
  - 2 nationality parentheticals → country;
  - 2 demonym → country;
  - 1 demonym for an unnamed person → NIL;
  - 1 "federal [[Yugoslavia]]" → *Yugoslavia*;
  - 2 surname-only → NIL.
- **No rule text.** The prompt tells the agent to infer the conventions the examples illustrate
  ([prompts/repair_D_v1.txt](prompts/repair_D_v1.txt), `policies/examples_v3.json`). This is the
  computational analogue of VisRevamp's teaching-example interaction. The examples are simulated
  reviewer corrections taken from train gold, **not real reviewer input**.
- **Leakage control.** Example contexts were re-selected to exclude evaluation surfaces, including
  incidental co-mentions, except the flagged `yugoslavia`.

## Results (confirmatory, 165 occurrences)

| | A | C (rule) | **D (examples)** |
|---|---|---|---|
| Final gold accuracy | 0.830 | 0.848 | 0.824 |
| Fixed / broken | 11 / 9 | 13 / 8 | 13 / 12 |
| Net | +2 | +5 | **+1** |
| Explicit-policy violations | 6 | 0 | 5 |
| Cost | $1.98 | $1.45 | $1.54 |

- **Yugoslavia, the decisive case.** D saw an example linking Yugoslavia to the *Yugoslavia* item,
  and still relinked all 5 testa "Yugoslavia" mentions to *FR Yugoslavia* (5 broken, the same as
  A). The example ("secession from **federal** Yugoslavia") reads as a *historical* reference, so
  the agent did not generalise it to *contemporary* 1996 mentions. The written rule (C) states
  that generalisation explicitly, and it held.
- **Over-applied exceptions.** D copied C's two weak exceptions: `panamanian` → NIL and
  `turkish` → country, each −1. It learned the demonym-person NIL from one example as readily as
  from the rule.
- **Sports metonymy.** D fixed the same cases as A, B and C, so the examples added nothing.
- **Exploratory testb:** net +6, the lowest LLM result. D broke 4 `costa` mentions (gold: the
  footballer) by extending the surname-only → NIL example. It also, unlike B and C, *deferred*
  on `zairean`.

## Answer: examples vs natural-language instructions

- On this sample **the written policy communicated the convention better than examples** (net +5
  vs +1; violations 0 vs 5).
- **Examples transmit surface patterns, not scope.** The agent generalised "surname-only → NIL"
  too far (`costa`) and "Yugoslavia → Yugoslavia" not far enough (contemporary use).
- A single example does not tell the agent *which feature* made it correct. A rule states that
  directly ("do not pick a period-specific state by date").
- This is evidence against relying on corrected examples alone to convey policy. It favours
  pairing an example with an explicit statement of the scope it is meant to cover.
