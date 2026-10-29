# Case review: 50 diagnostic cases and 38 proposed changes

These are 88 distinct targets. The diagnostic tables were drawn from outside the main sample, so
the two sets cannot overlap. Each case has **one** primary type. Per-case answers and evidence are
in `data/case_review_88.csv`.

**How the answers were made.**
- Questions 1, 3 and 4 are the analyst's (Claude's) judgement from the row, the headers, the
  agent's evidence and the reference label. **No human reviewer has checked them.**
- Question 2 uses the measured Condition 2 outcome where headers existed. Page titles and section
  text were never available, so any statement about them is a prediction.
- Question 5 is measured from the corpus. "Within column" counts the other cells with the same
  text in the same table column, and how many share this case's reference answer. "Other tables"
  counts the cells elsewhere with the same text and the same GRASP link, and how many share it.

## Primary types

| Type | Diagnostic | Main changes | All |
|---|---|---|---|
| **T1** Correct after review (fixed, or correct link kept) | 16 | 20 | **36** |
| **T2** Year / date / code / stage cell, where the reference uses an unstated convention (an event edition, or NIL) | 22 | 6 | **28** |
| **T3b** Reference NIL is questionable: an exactly matching Wikidata item exists | 5 | 7 | **12** |
| **T3a** Reference NIL is plausible: a non-matching item, or a non-entity cell, was linked | 3 | 2 | **5** |
| **T4** Granularity convention (brand vs company, team vs organisation, series vs franchise) | 1 | 3 | **4** |
| **T5** The entity exists but wasn't retrieved (homonym, surname only) | 2 | 0 | **2** |
| **T6** The reference label itself looks wrong (not NIL) | 1 | 0 | **1** |
| Total | 50 | 38 | 88 |

## The five questions, for the 52 failures

| Type (n) | 1. Human from displayed context? | 2. Source metadata resolves? | 3. Stated convention resolves? | 4. AI could apply it? | 5. Legit propagation? |
|---|---|---|---|---|---|
| T2 (28) | No 19 · partly 9 | Page title likely (16), not in local data. Headers: no | Yes 6 · partly (needs the title too) 15 · no, the reference is inconsistent, 6 · unclear 1 | Likely 21 (untested) · no 6 · unlikely 1 | **Within the column yes** (identical cells); **across tables mostly no** |
| T3b (12) | The entity yes, **the reference NIL no** | No | Only "unlinked in the source = NIL", which depends on hidden source hyperlinks | No | Within column where the whole column is NIL (5 cases) |
| T3a (5) | Yes 4 · partly 1 | Yes 1 ("File" header) · partly 2 · no 2 | Yes 5 ("template and file names are NIL") | Likely 4 · yes 1 | None |
| T4 (4) | Partly: both readings are defensible | No ("Make" even supports the brand) | Yes 4 | Likely 4 (untested) | **Yes, widely**: Ford is 10/10 in column and 83/83 elsewhere |
| T5 (2) | Yes, with search | No | No | n/a: needs better retrieval | None |
| T6 (1) | Yes (the character, who has no item) | No | No | n/a | None |

## What this says

1. **Half of the failures (28 of 52) are year, date, code or stage cells whose answer depends on
   an unstated convention.** In 19 of those 28 a competent human couldn't recover the reference
   from the displayed table either. The awards body, competition or election isn't named in the
   rows, and the original headers only say "Year". The context most likely to help is the source
   **page title**, which this data doesn't contain.

   The agent already applies the convention correctly whenever the event *is* identifiable: the
   2021 Daytona 500, the 2012 presidential election in Alabama, the 2014 United SportsCar
   Championship, the 2018 Japan Football League. That suggests convention plus title would fix
   most of these, but **this is untested**.
2. **For 6 code and year cells the reference is internally inconsistent.** "WGL" is labelled with
   the event edition, while "ELK", "NZL" and "POR" in the same kind of results grid are labelled
   NIL. No stated rule could satisfy both, so these are scoring artefacts more than repair
   failures.
3. **12 failures (T3b) are reference NILs where an exact Wikidata item exists.** A human would
   find the entity too. These can only be "fixed" by a rule tied to hidden source hyperlinks, so
   they argue for **reporting a second, adjudicated score**, not for more automation. The scores
   were not changed.
4. **Genuinely human-shaped problems are few here:** 2 retrieval failures (T5) where a person with
   search would succeed, and 4 granularity choices (T4) that need a project decision more than
   case-by-case judgement. **This is a sample, and the judgements are unverified.**
5. **Propagation must be scoped by column and table, not by mention.**
   - Inside a column, identical cells nearly always share the answer. The year/code failures with
     in-column duplicates propagate within the column in 15 of 28 cases.
   - Across tables, the same text with the same GRASP link usually needs a *different* answer.
     For example, the "2012" fix (→ the 2012 presidential election in Alabama) applies to **0 of
     77** other "2012" cells linked to the year, and "2011" (→ 2011 MTV Movie Awards) to 9 of 69.
   - The exceptions are **convention-level** corrections, which propagate legitimately across
     tables: Ford → Ford Motor Company (83 of 83 other cells agree), RPI → Republican Party of Iowa
     (22 of 22), rally code "NZL" → NIL (22 of 22).

   This suggests a VisRevamp-style scoped decision is valuable mainly for **conventions and
   within-table repeats**. This pilot doesn't test that.

## Caveats
- One analyst's judgement, with no second rater. Question 4 is a prediction, not a measurement.
- The prompt allowed NIL only with "positive evidence of absence". That may have made the agent
  abstain where NIL was right (for example the Ohio Valley Conference navbox).
- These 88 cases aren't a random sample of failures: 50 were chosen to be hard.
