# Baseline 2: autonomous corpus repair (AI only)

## Setup

- **Frozen initial corpus.** The same corpus is used for every repair method.
  - AIDA: REL links.
  - Tables: a context-free Wikidata top-1 lookup. No real system output exists for 2T or
    BioDivTab, so this corpus is **weaker and more uniformly wrong** than a realistic contextual
    linker would be. Every occurrence of a string gets the same link.
- **Unit of work.** One mention population: all held-out occurrences sharing the conservative
  key, capped at 30 by label-blind random sampling. The agent receives every occurrence with its
  current link, label and description and a compact context. It can call `search_wikidata`,
  `inspect_entity`, `get_occurrence_context` and `find_occurrences` (other corpus occurrences of a
  related surface), up to 16 tool calls.
- **What the agent does.** It must decide which links are suspicious, partition the occurrences
  into context groups, and choose per group `keep` / `relink(QID)` / `nil` / `defer`. Repairs are
  applied to an experimental copy. A relink to a QID that no tool returned is rejected.
  Detection, investigation and proposal cost are all included.
  Prompt: [prompts/repair_v1.txt](prompts/repair_v1.txt).
- **Populations.** Per dataset, a *challenge* stratum (gold-heterogeneous; the selection is
  gold-informed and reported separately) plus a *random* stratum (label-blind).
  - AIDA: 6 + 3 populations, 82 occurrences.
  - 2T: 6 + 3 populations, 140 occurrences.
  - BioDivTab: 4 + 2 populations, 113 occurrences.
- **B2a (unconditional).** Replace each random-sample link with the B1 decision; see
  [ai_linking_baseline_results.md](ai_linking_baseline_results.md).

## Results (held-out)

| | 2T challenge | 2T random | BioDivTab challenge | BioDivTab random | AIDA challenge | AIDA random |
|---|---|---|---|---|---|---|
| Populations / occurrences | 6 / 114 | 3 / 26 | 4 / 102 | 2 / 11 | 6 / 53 | 3 / 29 |
| Accuracy before → after | 0.06 → **1.00** | 0.00 → 0.58 | 0.24 → 0.37 | 0.00 → 0.45 | 0.55 → **0.77** | 0.97 → **0.79** |
| Incorrect links fixed | 107 | 15 | 14 | 5 | 13 | 0 |
| **Correct links broken** | 0 | 0 | 0 | 0 | 1 | **5** |
| Wrong → still wrong (changed) | 0 | 11 | 28 | 0 | 3 | 0 |
| Net correct-link gain | +107 | +15 | +14 | +5 | +12 | **−5** |
| Harmful-change rate (broken / changed) | 0 | 0 | 0 | 0 | 0.06 | **1.00** |
| Repair proposals / applied | 13 / 13 | 3 / 3 | 2 / 2 | 1 / 1 | 9 / 9 | 1 / 1 |
| Cost | $0.71 | $0.20 | $0.65 | $0.12 | $0.57 | $0.21 |
| Cost per net repair | $0.007 | $0.013 | $0.046 | $0.025 | $0.048 | — |

- **Efficiency.** Mean tool calls per population: 4.6 (2T), 2.0 (BioDivTab), 3.2 (AIDA). Mean
  latency 14–20 s per population. Total B2 spend: $2.46 for 24 populations.
- **No deferrals.** The agent deferred no occurrence in any population.
- **Not pooled across datasets.** Initial linkers and gold definitions differ.

## What happened

- **2T.** The lookup linker is almost always wrong on homonyms. The agent partitions each
  population by row context and repairs it with zero harm, including populations with three or
  more distinct targets (`Corning`, `Paul Davis`). The 11 wrong→wrong are all `voicee` in an
  instrument column. The agent chose *human voice as musical instrument*; gold accepts nine
  other items. That is a convention, not an error.
- **BioDivTab.**
  - `Actinobacteria`: fixed 14 class-column cells and left the phylum column alone.
  - `Delaware`: the agent kept the 2 `origin_state` cells as the state and relinked 28
    hydrologic-unit cells to *Delaware River drainage basin*. Gold says *Delaware River*. The
    boundary is right; the target granularity is a convention.
  - `DC-9-30` and `16S rRNA`: left unchanged.
- **AIDA.**
  - `Pakistan`: a 4-way multi-target partition, exactly matching gold.
  - `Washington`: NBA and NFL teams separated by standings type (3 fixed).
  - `St Louis`: the NHL row was fixed; the NFL standings rows were relinked although gold says
    NIL (2 wrong → wrong).
  - `England`: rugby team vs U21 football vs country, mostly right.
  - **The one harmful population is `Zairean` (random stratum).** The agent relinked all 5
    correct *DR Congo* links to the historical state *Zaire* (1971–97). Its reasoning is
    factually sound for 1996 articles, but AIDA follows Wikipedia, where *Zaire* redirects to
    *DR Congo*. **A single unstated convention turned one autonomous decision into 5 broken links
    at once.** This is the bulk-propagation risk VisRevamp is designed around, triggered by
    *target choice*, not by boundary choice.

## Interpretation

- **Autonomous repair is already very effective** where errors come from a weak, context-free
  linker (2T: +122 net, 0 broken).
- **Where the initial linker already encodes the benchmark's conventions (REL on AIDA), the agent
  adds less and can do harm.** Its harmful changes (6/22 changed occurrences on AIDA) were all
  convention disagreements applied consistently across a population. Consistency, normally a
  virtue, amplifies a convention mismatch.
- The agent never deferred. It doesn't recognise when a choice is a matter of policy rather than
  fact, so these mismatches arrive with no warning.
