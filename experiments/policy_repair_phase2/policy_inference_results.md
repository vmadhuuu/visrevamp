# Condition B: autonomous policy inference

## Procedure

- **Inference.** One `gpt-6-astra` call, at most 8 tool calls
  ([prompts/infer_policy_v1.txt](prompts/infer_policy_v1.txt)). Input:
  - 51 annotated AIDA **train** occurrences (stratified: place-vs-team 24, NIL-vs-linked 18,
    event-edition 8, historical 4), each a mention-centred sentence plus gold label and
    description;
  - corpus metadata: Reuters 1996; references made against Wikipedia/YAGO around 2010 and mapped
    to Wikidata; NIL = no reference-KB entity.
- **Classification.** The agent classified every convention as a factual linking rule, a dataset
  convention, unresolved, or insufficient reference.
- **Freeze.** The output was frozen as 19 versioned policy objects (`policies/inferred_v2/`,
  `source: inferred`, `approval_state: proposed` or `unresolved`).
- **Cost.** $0.43. Inference v1 ($0.39) used truncated sentences that dropped some mentions,
  which the agent pointed out itself. It was rebuilt before any evaluation and is kept unused.

## What it inferred (19 conventions)

| Type | n | Highlights |
|---|---|---|
| Factual linking rule | 5 | Place names denote places in datelines, venues and geography. Competitor slots denote the club or national team. Athlete nationality → country. Resolve surnames by discourse identity. |
| Dataset convention | 7 | Demonyms → country. A renamed franchise links to its current item. Party members → party. Olympics → series. World Cup → 1998 edition. Component spans keep their own target. NIL = absent from the historical reference KB. |
| Unresolved | 2 | Country rankings of unclear meaning; ideological adjectives (Islamists, Nazi). |
| Insufficient reference | 5 | National-team links on club-origin parentheticals (Croatia, Switzerland) flagged as reference errors. Also flagged: Toronto as a city in a baseball score line; "French" → France for the language; "Foreign Ministry" → a generic class; NIL for Florida and St Louis. |

## Agreement with the explicit policies written by the experimenter

| Explicit policy (C) | Inferred (B) | Agreement |
|---|---|---|
| sports-metonymy (team for competitors; place for datelines, venues, nationality) | 3 factual rules covering the same split | **Same rule**, including all four exceptions |
| demonym-nationality (country; unnamed individual → NIL) | demonym → country; "a demonym referring to an unnamed person" → **country** | **Conflict** on the individual case. Train evidence for C's NIL exception was weak (4/93). B's version is closer to AIDA on testa (`panamanian`). |
| geopolitical-name-resolution | Classified as **insufficient reference**: Yugoslavia 1996 → an item "ending in 1992" is flagged as temporally suspect, not adopted as a convention | **Opposite stance.** B treats the convention as a possible error; C adopts it. |
| nil-reference-kb (link only items with an English Wikipedia article) | NIL = absent from the historical KB (definitional) | Same definition, but B gives **no operational test** |
| event granularity (left unresolved by the experimenter) | Olympics → series *and* World Cup → edition, both stated as conventions with caveats | B states two local conventions where C states none |

## Effect on repair (confirmatory)

| | Net | Fixed / broken | Policy violations | Deferred |
|---|---|---|---|---|
| A (no policy) | +2 | 11 / 9 | 6 | 16 |
| **B (inferred)** | +3 | 13 / 10 | 6 | 4 |
| C (explicit) | +5 | 13 / 8 | 0 | 0 |

- B matched A almost exactly. It broke `yugoslavia` (5) and `nagorno-karabakh` (4) like A did.
- B made the agent *more decisive*: 4 deferrals vs A's 16, at no measurable gain.
- **Exploratory testb:** B was the worst LLM condition (net +7 vs A's +11). It relinked `zairean`
  (5 broken) and broke 1 in `england`.

## Answer: can AI infer the policy without human input?

- **Mostly, yes, for conventions that are well attested in the sample.** It recovered the sports
  metonymy rule with all its exceptions, and the demonym rule. It also did something the
  experimenter didn't: it flagged probable reference errors instead of encoding them.
- **No, for the one convention that mattered here.** Historical names follow Wikipedia article
  resolution. The agent treated the only training evidence (Yugoslavia) as a likely annotation
  mistake, which is a principled reading. It is still the wrong call for reproducing AIDA. **The
  missing information is a decision about intent ("follow the benchmark's convention even when
  it looks anachronistic"), not more evidence.**
- Inferred conventions are also often *non-operational*: the NIL definition comes with no test.
  That makes them hard to apply consistently.
