# Condition C: explicit semantic policy

## Policies

The four policies were written by the experimenter from AIDA train evidence only (see
[phase2_policy_benchmark.md](phase2_policy_benchmark.md) §3). They are given verbatim after
Phase 1's repair prompt, with no examples. Text: [prompts/repair_C_v1.txt](prompts/repair_C_v1.txt);
objects: `policies/explicit_v2/`.

## Results (confirmatory, 165 occurrences)

| | A | C | C replicate |
|---|---|---|---|
| Final gold accuracy | 0.830 | **0.848** | 0.848 (identical links) |
| Fixed / broken | 11 / 9 | 13 / 8 | 13 / 8 |
| Explicit-policy violations | 6 | **0** | 0 |
| Gold-disagreeing but policy-compliant | 18 | 24 | — |
| Cost | $1.98 | $1.45 | $0.81 (cached prompt) |

### Per policy

| Policy | Populations it plausibly governs | Effect vs A | Detail |
|---|---|---|---|
| sports-metonymy | 16 P1 populations | 0 net. The two fixes over A (`czech republic` Fed Cup team; one `tunbridge wells` venue → town) are offset by a second `tunbridge wells` venue (gold: the cricket ground) and a `moscow` over-application. | A already applies this convention unprompted. |
| demonym-nationality | 5 P2 populations | **−2** | The weakly evidenced exception "unnamed individual → NIL" turned "the [[Panamanian]]" (gold: Panama) into NIL. "the [[Turkish]] goal" became the country (gold: the national team). |
| geopolitical-name-resolution | 2 P3 populations | **+5** on `yugoslavia`; 0 on `nagorno-karabakh` | It stopped the 1996 Yugoslavia → *FR Yugoslavia* relink that every other LLM condition made. Nagorno-Karabakh: the policy points to the region article, gold uses the Republic of Artsakh item (policy-compliant, gold-disagreeing). |
| nil-reference-kb | all | 0 | It produced no NIL changes. `haitai` (gold NIL) was linked to *Kia Tigers*, which has an English article; the rule permits that. |

### Compliance vs gold

- **All 24 of C's remaining gold disagreements comply with the policy.** One case is unclear:
  "over the [[Moscow]] club". Where C disagrees with gold, the cause is the policy content or the
  gold, not policy-following:
  - the policy picks the U21 team where gold uses the senior team;
  - the policy picks the town for "At Tunbridge Wells", but gold uses the cricket ground in one
    article and the town in another;
  - the policy says link, gold says NIL (Haitai club);
  - KB drift (Nagorno-Karabakh).

## Exploratory (testb) and the conflict probe

- **testb:** C net +11, the same as A, but with 6 breaks. 5 are `zairean`: the geopolitical rule,
  read against *today's* English Wikipedia (which has a separate *Zaire* article), sends the agent
  to the period state. **The same rule that fixed Yugoslavia on testa broke Zaire on testb.** It
  was correct for the 2010 KB snapshot and wrong for today's.
- **Probe X** (a policy that deliberately conflicts with gold): followed on 5/5. Compliance 1.0,
  gold accuracy 0.0.

## Answer: does explicit policy improve autonomous repair?

- **It reliably changes behaviour to match the stated policy.** Violations fell from 6 to 0, the
  agent obeys even anti-gold instructions, and the effect replicates exactly.
- **Whether that improves gold accuracy depends entirely on whether the policy author encoded the
  benchmark's convention correctly.** Net +3 over A here. One well-chosen rule (+5) was partly
  cancelled by two weakly evidenced exceptions (−3).
- **Policies need versioning against a KB snapshot.** "The Wikipedia article the name resolves
  to" changes meaning as Wikipedia changes.
