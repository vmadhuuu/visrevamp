# Repair-boundary comparison: LLM judge vs blanket vs simple context filter

This separates **where a correction applies** from **what the correction is**.

## Methods

Each method gets an identical seed: one occurrence plus a corrected target.
- **B3 LLM judge.** `gpt-6-astra` with the boundary prompt
  ([prompts/boundary_v1.txt](prompts/boundary_v1.txt)). It labels every other occurrence
  INCLUDE / EXCLUDE / DEFER with a reason and the evidence it would need. Tools: occurrence
  context, Wikidata search and inspection.
- **B4 blanket.** Apply the correction to every other occurrence of the normalized string.
- **B5 context filter (no LLM).** Rules fixed before any held-out result was seen
  ([src/adapters.py](src/adapters.py)):
  - tables: same real column header, or the same table and column when headers are anonymized;
  - text: same news-desk topic (headline prefix, e.g. `SOCCER`) and same NER tag.
- **Agent's own boundary.** For B2, the affected set the repair agent chose for each target it
  proposed.

## Seed conditions

Kept strictly separate.
- **Oracle seed** (controlled diagnostic, *not* autonomous performance). In each challenge
  population, the seed is an occurrence whose initial link is wrong, and the target is the gold
  QID shared by the most wrongly-linked occurrences.
- **Agent-proposed seed** (autonomous). Each target the B2 repair agent proposed, with its
  members merged across groups.

## Scoring

- Scored over the other occurrences whose current link differs from the target; only those can
  change.
- Truth INCLUDE iff the target is gold-acceptable for that occurrence.
- *Broken* = included although the current link was correct. *Fixed* = included and the
  current link was wrong.
- Micro-averaged within a dataset only.

## Oracle-seed results (held-out challenge populations)

| | Seeds | Method | Precision | Recall | F1 | Incorrect incl. | Incorrect excl. | Fixed | **Broken** | Net |
|---|---|---|---|---|---|---|---|---|---|---|
| 2T | 6 | **LLM judge** | **1.00** | **1.00** | **1.00** | 0 | 0 | 52 | **0** | 52 |
| | | blanket | 0.48 | 1.00 | 0.65 | 56 | 0 | 52 | 7 | 45 |
| | | context filter | 0.58 | 0.21 | 0.31 | 8 | 41 | 11 | 0 | 11 |
| BioDivTab | 4 | **LLM judge** | 0.88 | 0.98 | **0.93** | 6 | 1 | 45 | 6 | 39 |
| | | blanket | 0.47 | 1.00 | 0.64 | 52 | 0 | 46 | 24 | 22 |
| | | context filter | 0.58 | 1.00 | 0.73 | 34 | 0 | 46 | 6 | 40 |
| AIDA | 5 | **LLM judge** | 0.89 | 1.00 | **0.94** | 1 | 0 | 8 | **0** | 8 |
| | | blanket | 0.47 | 1.00 | 0.64 | 9 | 0 | 8 | 6 | 2 |
| | | context filter | 0.80 | 1.00 | 0.89 | 2 | 0 | 8 | 1 | 7 |

- Scored occurrences: 2T 108, BioDivTab 98, **AIDA only 17** (REL had already linked most
  AIDA population members to the seed target; St Louis contributes none). AIDA boundary numbers
  are therefore anecdotal.
- The LLM judge never deferred and never omitted an occurrence ID.
- B3 cost: $0.73 (2T), $0.85 (BioDivTab), $0.45 (AIDA), i.e. $0.09–0.21 per population.
  Latency 10–23 s.
- **All 6 of the judge's BioDivTab breaks are `DC-9-30`.** The gold assigns *DC-9* to record
  207369 and *DC-9-30* to record 202076: identical cell text, identical column, copied into
  6 augmented tables. Every method "breaks" the same 6. No context distinguishes them, so this
  is a gold inconsistency, not a boundary error.
- **The context filter is competitive on AIDA but fails on 2T.** On AIDA, desk topic tracks the
  team-vs-place distinction. On 2T the filter is limited by anonymized headers and by homonyms
  sharing one column, which only the row's state/country cell separates. On AIDA its one break
  is the "SIALKOT, Pakistan" dateline (the country) in a cricket story whose headline lacks a
  `CRICKET -` prefix, so topic gives no signal there.

## Agent-proposed seeds (autonomous)

| | Seeds | Method | Precision | Recall | F1 | Fixed | Broken | Net |
|---|---|---|---|---|---|---|---|---|
| 2T | 16 | agent's own boundary | 0.91 | 1.00 | 0.96 | 107 | **0** | **107** |
| | | blanket | 0.39 | 1.00 | 0.56 | 107 | 7 | 100 |
| | | context filter | 0.33 | 0.14 | 0.20 | 15 | 0 | 15 |
| BioDivTab | 3 | agent's own boundary | 0.39 | 1.00 | 0.56 | 17 | 0 | 17 |
| | | blanket | 0.27 | 1.00 | 0.43 | 17 | 18 | −1 |
| | | context filter | 0.39 | 1.00 | 0.56 | 17 | 0 | 17 |
| AIDA | 10 | agent's own boundary | 0.50 | 1.00 | 0.67 | 6 | **4** | 2 |
| | | blanket | 0.11 | 1.00 | 0.20 | 6 | 32 | **−26** |
| | | context filter | 0.32 | 1.00 | 0.48 | 6 | 11 | −5 |

- The precision losses are almost entirely **seeds whose target itself departs from gold
  convention**:
  - 2T `voicee`: 10;
  - BioDivTab `Delaware` drainage basin: 27;
  - AIDA `Zairean`: 4 broken.
- In those cases the boundary was internally consistent; the target was the problem.

## Reading

1. **Given the right target, the strong agent's boundary judgment is near-oracle on all three
   datasets.** F1 is 0.93–1.00 and no correct link was broken outside the gold inconsistency. It
   wrote explicit, checkable rules, e.g. *"Apply Q21 where England identifies a country,
   including a player's country designation, but not where it denotes a national side as a match
   opponent or an explicitly age-qualified team."*
2. **Blanket propagation is clearly harmful.** On agent-proposed AIDA seeds it would turn a +6
   repair into −26. Contextual scoping is necessary, but a strong model already provides it.
3. **The cheap context filter is a strong baseline for text** (AIDA F1 0.89) **and a weak one
   for tables** with anonymized headers or same-column homonyms. Any VisRevamp evaluation must
   beat this filter, not just blanket propagation.
4. **The autonomous failure mode is the target, not the scope.** Small n (5–16 seeds per
   dataset): treat the judge's advantage over the filter on AIDA (8 vs 7 net) as a tie.
