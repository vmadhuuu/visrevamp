# Condition E: agent-initiated policy clarification

## Procedure

- **Instruction.** E receives A's prompt plus an instruction: when a choice depends on an
  annotation convention that neither the context nor Wikidata settles, raise a `policy_question`
  (question, competing interpretations, affected ids, materiality) and defer the affected
  occurrences.
- **No human answers.** Questions were *recorded*, never answered by a person.
- **E+oracle** is a **policy-oracle diagnostic**, not a human study. For populations where E
  raised a material question, C's links (the explicit policy) are substituted, as if each
  question had been answered with that policy.

**Diagnostic labels** (gold-based, so evaluation-only):
- *useful*: a material question whose affected occurrences A got wrong;
- *unnecessary*: a material question where A was already right on every affected occurrence;
- *missed*: an A error that the explicit policy fixes but no E question covered.

## Results (confirmatory)

| | Value |
|---|---|
| Questions raised (all marked material) | 18, in 16 of 26 populations |
| Useful / unnecessary | 9 / 9 |
| A errors that C fixes | 7 |
| … covered by an E question | 2 |
| **Missed clarification opportunities** | **5**: all `yugoslavia` |
| Deferred occurrences | 46 (28% of the sample) |
| Net gold gain | **−4** (5 fixed, 9 broken). The 9 breaks are `yugoslavia` 5 and `nagorno-karabakh` 4, neither questioned. |
| Explicit-policy violations | 6, plus 18 deferrals left where the policy would change the link |
| E+oracle (diagnostic) | net +5, identical to C |
| Cost / latency | $2.13 / 18.2 s, the most expensive condition |

### The decisive miss

On `yugoslavia`, E asked a good question about the *one* "former Yugoslavia" mention:
*"broad historical-country item or the specific socialist-state item?"* It relinked the five
contemporary 1996 mentions to *FR Yugoslavia* without asking. To the agent, 1996 Yugoslavia is
FR Yugoslavia, which is a fact rather than a convention. The benchmark's convention contradicts
that fact. **An agent cannot ask about a convention it does not know conflicts with its
knowledge.**

### What it asked

- **Useful questions** that are real dataset choices:
  - national team vs country for international competitors (`sweden`, `czech republic`,
    `bulgaria`);
  - Oakland-era Athletics vs the continuing franchise;
  - "BOSTON AT OAKLAND" as home team vs host city;
  - capital-for-government metonymy (`moscow`);
  - town vs cricket ground for a match location (`tunbridge wells`);
  - Haitai Tigers vs Kia Tigers;
  - fans and crowds → team vs country (`turkish`).
- **Unnecessary questions**: these asked about choices A already got right. Examples are country
  vs national team in `benin` and `el salvador`, demonym grounding in `libyan`, `panamanian` and
  `rwandan`, and pre-handover Hong Kong.

## Exploratory (testb)

- 8 material questions in 5 populations; they covered all 5 errors the policy fixes (0 missed).
  E broke **nothing** (net +9; A was +11).
- E deferred `zairean`, the Phase 1 failure, instead of breaking it.

## Answers

- **Does the agent recognise unspecified policy?** Often. Half of its questions target real,
  dataset-specific choices, and it phrases the alternatives well. But it is **uncalibrated**:
  half its questions are unnecessary.
- **It misses exactly the dangerous case:** a convention that contradicts world knowledge. There
  it sees fact, not choice.
- **Clarification without answers costs repairs.** Deferral blocks fixes (net −4 here).
- **With answers drawn from the policy (diagnostic)** it reaches C's result. That is the ceiling
  of the ask-then-apply loop, and it only reaches it if the answers encode the right convention.
- **Unmeasured:** whether real reviewers can answer these questions quickly and correctly. That
  needs a human-subjects study.
