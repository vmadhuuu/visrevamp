# Evidence-grounded repair cases

All cases are real held-out outputs. Full per-occurrence material:
[outputs/eval/case_material.txt](outputs/eval/case_material.txt). Every adjudicated failure:
[outputs/eval/adjudication.csv](outputs/eval/adjudication.csv).

The five cases below were chosen because repair-boundary or scope decisions matter in them, with
bulk leverage and context heterogeneity, rather than one-off factual slips. Two are AI successes;
they are included because they bound what a human could add.

## Failure taxonomy (all held-out errors and changed-but-not-gold-correct outcomes)

Author adjudication, single annotator, unblinded.

| Category | 2T | BioDivTab | AIDA | Fixable by stronger AI alone? |
|---|---|---|---|---|
| Unspecified semantic convention (granularity, metonymy, compound cells, historical vs continuant) | 11 | 39 | 13 | No. The source doesn't contain the rule. A stated policy would fix it. |
| Potential reference-label problem | 0 | 5 | 1 | No. Needs gold correction or authority. |
| NIL confusion (KB-time drift / gold omission) | 0 | 0 | 6 | No. Needs a NIL policy ("NIL relative to which KB?"). |
| KG drift / synonym | 0 | 2 | 0 | Partly (policy on accepted names). |
| Missing evidence (corrupted or absent source) | 1 | 0 | 1 | Agent deferred correctly. |
| Factual disambiguation error | 0 | 0 | 1 | Yes, plausibly with better retrieval/prompting. |
| Contextual grouping mistake / too broad / too narrow scope | 0 | 0 | 0 | — |

No error was attributable to the agent grouping occurrences wrongly *relative to its own
target*. Candidate retrieval reached the gold QID for 100% / 70% / 94% of linked B1 items (2T /
BioDivTab / AIDA). BioDivTab misses are mostly convention targets the agent had no reason to
search for, e.g. *male* for "Neutered Male Dog".

---

## Case 1: AIDA `Zairean` (5 occurrences). A convention propagated as a bulk break

- **Source.** One Reuters article (1996-12-06) about airdrops in eastern Zaire: "…the
  [[Zairean]] army regain control…", "…the [[Zairean]] government…", "…the [[Zairean]] rebels…".
- **Current link (REL).** *Democratic Republic of the Congo* (Q974) on all 5. **Gold:** Q974 on
  all 5. All 5 current links are correct.
- **Agent (B2, random stratum).** One group, `relink → Q6500954` *Zaire* (state, 1971–97),
  applied to all 5. Evidence: "Full document context establishes the date as 1996-12-06 …
  Inspection confirms Q6500954 is the Republic of Zaire … existence from 1971 to May 1997."
- **Consequence.** 5 correct links broken; harmful-change rate 100% for the population. The B1
  linker made the same choice independently.
- **Why it failed.** Not a factual error. The agent's reading is historically precise. AIDA was
  annotated against Wikipedia, where *Zaire* redirects to the DR Congo article. The convention
  "link the continuant country, not the period state" is nowhere in the text.
- **Plausible reviewer intervention.** A stated **convention** ("for historical names, use the
  continuant entity the reference KB uses"), given once, would prevent the change. Rejecting the
  proposal at authorization also works. Better retrieval or prompting can't recover a rule that
  isn't in the source, short of reverse-engineering the benchmark. *Hypothesis; not observed with
  a human.*

## Case 2: AIDA `Pakistan` (11 occurrences, 4 documents). Autonomous multi-target partition, correct

- **Source.**
  - "CRICKET - [[PAKISTAN]] V NEW ZEALAND ONE-DAY SCOREBOARD"
  - "SIALKOT , [[Pakistan]] 1996-12-06 Scoreboard in the second one-day cricket international…"
  - "Cricket - [[Pakistan]] beat New Zealand by 46 runs"
  - "Scores : [[Pakistan]] 277-9 , New Zealand 231"
- **Current links (REL).** A mix of *Pakistan national cricket team*, *Pakistan* (country), and
  *Pakistan men's national football team*. 4 of 11 are wrong.
- **Gold.** Cricket team everywhere except the two datelines, which are the country.
- **Agent (B2).** Four groups, exactly matching gold:
  - keep → cricket team (6);
  - relink → cricket team (3), "the side beating New Zealand by 46 runs or recording a cricket
    innings score of 277-9";
  - relink → country (1), "follows SIALKOT in the geographical dateline";
  - keep → country (1).
- **Oracle-seed judge.** Rule "…national cricket team in fixtures, … scores, or results, but not
  where it denotes the country in a dateline". 2/2 correct includes, 0 breaks.
- **Blanket and filter.** Both break the dateline: there is no desk prefix in that article, and
  the dateline sits inside cricket reports.
- **Implication.** The agent did something VisRevamp's single-target boundary model cannot
  express (one correction, include/exclude), and did it without help. A human adds nothing here
  except authorization.

## Case 3: AIDA `England` (12 occurrences, 6 documents). Correct scope, contested convention

- **Source.** "…beaten 54-21 by [[England]] at Twickenham"; "Leeds' [[England]] under-21
  striker Lee Bowyer"; "[[England]] full-back Tim Stimpson" (Barbarians line-up); "Simon Parke of
  [[England]]" (squash); "the northern England city of Manchester".
- **Gold.**
  - rugby team for the match opponents;
  - **country** for player-affiliation modifiers ("England full-back", "England under-21
    striker") and individual competitors;
  - country for geography.
- **Agent (B2).** Relinked the 3 rugby-match mentions to *England rugby union team* (fixed 3)
  and kept the squash and geography mentions as the country. It also relinked "England
  under-21 striker" to *England national under-21 football team* (broke 1) and *kept* the
  Barbarians-line-up affiliations as the *rugby team* (5 left wrong under AIDA convention).
- **Oracle-seed judge (target = country).** Included exactly the line-up affiliations and squash
  players and excluded the match opponents and the U21 phrase. Its rule: "Apply Q21 where England
  identifies a country, including a player's country designation, but not where it denotes a
  national side as a match opponent or an explicitly age-qualified team." On the 4 changeable
  occurrences: 4/4.
- **Why the agent's own repair diverged.** The question "does 'England full-back' denote the
  country or the team?" is a convention. Gold says country. Given the convention through a seed,
  the judge applied it perfectly; without it, the agent chose the team.
- **Plausible reviewer intervention.** A **counterexample/seed** carrying the convention
  ("player-affiliation modifiers → country"). This is the clearest instance of a single human
  correction being generalized correctly by the AI.

## Case 4: BioDivTab `Delaware` (30 occurrences, 13 tables). Right boundary, unstated target granularity

- **Source.** Fish-sampling rows `species=Lepomis macrochirus, state=PA, hucname=Delaware,
  huc=204 …`. Separately, aviation wildlife-strike rows `origin_state=Delaware`.
- **Current link (lookup).** *Delaware* (state) everywhere. **Gold:** *Delaware River* for the 28
  hydrologic-unit cells; the state for the 2 `origin_state` cells.
- **Agent (B2).**
  - `relink → Delaware River drainage basin` (Q46514643) for the 28: "huc and bighuc are 204
    (HUC 0204, Delaware) … other hucname values include Susquehanna, Allegheny, Potomac,
    confirming a drainage-area classification";
  - `keep` state for the 2 `origin_state` cells.
- **Consequence.** No correct link broken. 28 wrong → still wrong (against gold).
- **Oracle seed (target = river).** The judge, blanket and filter all reach 27/27. Blanket breaks
  the 2 state cells; the judge and the filter don't.
- **Why.** The scope decision was correct and autonomous. The disagreement is *which entity a HUC
  name denotes*: arguably the basin (the agent) rather than the river (gold). The same pattern
  repeats for Kanawha, Allegheny and Susquehanna in B1.
- **Plausible reviewer intervention.** Domain convention ("HUC names → river item"), stated once,
  would fix all four rivers across the corpus: one convention, many cells. This is policy
  knowledge, not context.

## Case 5: BioDivTab `DC-9-30` (12 occurrences, 6 augmented copies). No boundary exists

- **Source.** Wildlife-strike records; `aircraft_make_model = DC-9-30` in record 202076 and in
  record 207369, each copied into 6 tables.
- **Gold.** *Douglas DC-9-30* for record 202076 and *Douglas DC-9* (family) for record 207369,
  identically in all copies. **Current link (lookup):** *DC-9-30* everywhere.
- **Agent (B2).** Kept all 12, so it is wrong on 6 against gold.
- **Oracle seed** (record 207369 → *DC-9*). The judge includes every other occurrence ("the
  record ID, incident details, and aircraft make/model match the seed"). It breaks the 6 record-
  202076 cells, exactly as blanket and the filter do.
- **Why.** The gold distinction depends on nothing visible in the data. It is a row-level
  annotation inconsistency faithfully multiplied by augmentation.
- **Implication.** Neither an AI nor a reviewer could learn this boundary from context. It
  inflates "propagation harm" for every method. Augmented benchmarks can manufacture boundary
  difficulty that is really label noise.

---

### Also observed (successes that bound the human contribution)

- **2T homonym populations** (`Corning`, `Paul Davis`, `Ben Chapman`, `Glenn Davis`, `Malawi`,
  `Green`): 107 links fixed, 0 broken, autonomously. That includes 3-target partitions
  separated only by a state or team cell in the row, often under anonymized headers.
- **BioDivTab dev `2015 (September)`.** Given a seed, the judge inferred "apply the month in
  `Month` columns, not where the `Year` column holds the value". That is the augmentation-induced
  convention the gold follows.
