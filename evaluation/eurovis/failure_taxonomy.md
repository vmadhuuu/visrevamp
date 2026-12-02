# Failure taxonomy (held-out B, run 1, plus 6.2)

Each example names its occurrence and the source text that decides it.

- **Counts.** They come from `raw/predictions_B.jsonl`; categories that need gold use `summary/6_1_repair_quality.json`.
- **Not adjudicated.** These categories are the authors' assistant's reading of the source. Where a category needs
  correctness under the convention, its count is provisional until the R-6.1 packet is adjudicated.

## Supported behaviour (for contrast)

- **Column-dependent targets in one table** (MAmmoTab "Los Angeles", `SDQMMGHJ`).
  - In 2008 and 2009 rows the same value goes to the *Angels* under "AL West" and to the *Dodgers* under "NL West".
    Venue and airport rows go to the city.
  - The three proposed repairs (Dodgers → Angels twice, city → Dodgers once) follow the column.
  - They still disagree with the CEA ground truth, which uses season entities (category 6).
- **Pronouns resolved to entities named in the text.**
  - `7qdvn9:2`: "does it never need to speed up?" → *light*.
  - `dxv31yh:2` → *Amazon Reef*.
  - `eghwb8e:2` → *Daniel Day-Lewis*.
  - `dxuu8fc:2` → *George H. W. Bush* (named in the thread title).
- **Idioms recognized.** "lift our game", "in my life" and "make their mark on history" are judged non-referential.
  The last is arguably wrong (S3).
- **Span artefacts refused.** "it" inside "prerequ[it]e" (`emuauks:0`) does not apply.
- **The corrupted row refused.** In `MPMW39DL:25`, "Netherlands" repeats in every field. The CEA ground truth links all
  five cells to the country; B withholds them.

## Unsupported or failed behaviour

| # | Category | Count | Examples (source → outcome) | Where it arises |
|---|---|---|---|---|
| 1 | **Target retrieval failure** | 53 abstentions with "no candidate". Some are correct, because the referent has no Wikidata item (a hypothetical bullet, a statehood bid); some are not | `dsuk4fi:0` "Good for **him** … prove he's not a racist" (thread: Trump administration) → no *Donald Trump* candidate; *Fidel Castro* kept. `b3myct:3` "watch **it**" (*The Prestige* named in the sentence) → not retrieved; *It (Phish video)* kept. `ej0zyay:2` *Nolan* not retrieved | Candidate retrieval: the linker's top-k, the baseline and hint search, bounded at 12 |
| 2 | **Possessor chosen instead of its history** | 2 | `envdwzi:2` "my country's **history**" → *Taiwan*. `a060qq:5` "college football **history**" → *college football* | P2b chose from the candidates it had. The convention's "specific entity it stands for" was read as the possessor |
| 3 | **Context misinterpretation that starts in the intent stage** | 1 proposal (and 7 verb uses that abstain only because no candidate was found) | `e15uj5e:0` "**Love** Lukaku" → *Romelu Lukaku*. The recovered principle reads "Link 'love' to the specific object of affection", against the convention's words "what it refers to". P3 then defended this intent (S6) | Intent recovery (decision 304) overrode the convention's wording. It was never flagged as a conflict |
| 4 | **Applicability inconsistent with the reading's own meaning** | ≥ 8 (examples) | `BP34NCMO:42–45`: the meaning says "Netherlands is the country of …", the judgment says *uncertain*. `ZXDVQ1TN:47:2` (a Dordrecht venue): "does not establish". `e6syg8v:5` "Steve-O … good for **him**" → uncertain. Liberal `LMWTTRPK` rows 29–32 are uncertain while rows 33–36 of the same table apply | P2a. Most of these keep a baseline that is already right, so the outcome often does not change |
| 5 | **Withholding keeps a link the convention removes** | 3 seen in 6.2 (`egvhmuy:4`, `dth8ass:3`, `dynbghx:1`); others are possible | "lift our **game**" keeps *game*; "in my **life**" keeps *Personal life* | Planner semantics. A contextual "does not apply" means "not governed", so the current link stands. "Stays unlinked" cannot be executed as unlinking, and P3 cannot repair this (S1, S5) |
| 6 | **Granularity divergence from table gold** | Of 40 table baseline errors, B retains 21 as "already the target", abstains on 8, withholds 4 and proposes 7 (2 of them correct) | The CEA ground truth uses *2004 Los Angeles Dodgers season* (LA: 18 errors), *Victorian Liberal Party* (Liberal: 16) and *Kingdom of the Netherlands*. The frozen convention ("the specific entity the row describes") did not elicit this granularity | The convention and the benchmark policy differ. The predeclared "compatible" judgment for tables was wrong in practice |
| 7 | **Policy divergence (not counted as error)** | 6 | *movie* → *The Lego Movie*, *John Wick: Chapter 3*, *Edge of Tomorrow* … where the Reddit majority links *film*. The convention asks for the specific work | The benchmark policy differs from the convention. Gold cannot decide these; the adjudication packet can |
| 8 | **Run-to-run variance** | 27 of 315 applicability flips; 37 outcome flips; 13 final labels differ; 0 target differences among 207 occurrences selected in both runs | Reddit "him": 6 → 10 proposals between identical runs. MAmmoTab Liberal: 8 flips | P2a. Selection is stable; applicability is not |
| 9 | **Example-conditioned re-reads** | 2 of 6 scenarios affected | S2: the challenged occurrence moved from abstaining to *Trump* once examples were added. S3: accepted example `b1k11o:6` was no longer proposed | Accepted examples are part of P2's dependency key |
| 10 | **Coverage of the gold** | Pronouns: 1 of 42 have a majority label. Nouns: 43 of 113 | — | Benchmark (sparse 2-of-3 majority) |
