# Cross-population policy transfer

- **Question.** Does one policy, written or inferred from *development* populations (AIDA train),
  repair *different* evaluation populations (AIDA testa)?
- **Surfaces.** None of the 26 testa surfaces appear in any condition's agent-visible text except
  `yugoslavia`, which appears in B's and D's text but not in C's statements.
- **Scoring.** Net gain per population relative to frozen REL, by condition. "vs A" isolates the
  policy's contribution.

## Per policy

| Policy (category) | Evaluation populations | Populations where the policy beat A | Correct links repaired vs A | Correct links broken vs A | Over-broad? | Exceptions discovered? |
|---|---|---|---|---|---|---|
| **sports-metonymy** (metonymy) | 16 | 1 (`czech republic` Fed Cup tie, +1) | +2 (incl. 1 `tunbridge wells`) | 2 (`moscow` "the Moscow club"; `tunbridge wells` cricket ground) | Mildly | The agent already uses the train exceptions unprompted (datelines, venues, nationality). |
| **demonym-nationality** (metonymy) | 5 | 0 | 0 | **2** (`panamanian` → NIL; "the Turkish goal" → country) | **Yes**: the weak unnamed-individual exception | No |
| **geopolitical-name-resolution** (historical) | 2 | **1** (`yugoslavia`, +5) | +5 prevented breaks | 0 on testa; **5 on testb `zairean`** (exploratory) | Not on testa | It treated "former Yugoslavia" correctly in context. It did not foresee that today's Wikipedia resolves "Zaire" differently from 2010. |
| **nil-reference-kb** (NIL) | all | 0 | 0 | 0 | — | Inert: every candidate item had an English article. |
| *control populations* | 3 | — | 0 | 0 | No overreach | — |

## Transfer by condition (C, B, D vs A on testa)

| | Populations improved vs A | Populations worsened vs A | Net vs A |
|---|---|---|---|
| C explicit | 2 (`yugoslavia` +5, `czech republic` +1) | 3 (`moscow`, `panamanian`, `turkish`, −1 each) | **+3** |
| B inferred | 1 (`czech republic` +1) | 0 | +1 |
| D examples | 1 (`czech republic` +1) | 2 (`panamanian`, `turkish`) | −1 |

## Findings

1. **One policy did transfer to a different population.** `geopolitical-name-resolution`, written
   from one train population, prevented 5 breaks on testa `yugoslavia`. The rule text names no
   test surface. **The number of distinct populations it corrected is one.** The other candidate
   (`nagorno-karabakh`) was not helped, and on exploratory testb the same rule *broke* `zairean`.
2. **The broadly evidenced policy (sports metonymy, 136 train populations) transferred perfectly,
   but redundantly.** The control agent already behaves that way. There is nothing for a human or
   a policy to add there.
3. **Weakly evidenced exceptions generalise harmfully.** The demonym-person NIL exception came
   from 4 train cases and cost 2 links in 2 populations under both C and D.
4. **Run-to-run stability means these are systematic effects, not noise.** Replicates gave
   identical links. They are, however, very few effects: about 3 populations decide every
   comparison.

**Limitations:** 26 populations, 165 occurrences, and P3 has only 2 populations in all of testa.
Historical-entity transfer rests on one success and one exploratory failure.
