# 06: Non-visual baselines

All numbers come from `baseline_results.csv` and are scored against the experimenter review
(LLM-judged; see 05). No user timings were collected and none are reported.

## Setup

| Baseline | What it is | Cost |
|---|---|---|
| **B1 SQL listing** | Heterogeneous populations ordered by size (`GROUP BY key HAVING count(DISTINCT answer) > 1 ORDER BY count(*) DESC`), plus the standard group-by detectors A1–A3 as faceted filters | free |
| **B2 automated ranking** | Mean percentile rank of minority units, independent support of the second answer, detector agreement, context similarity and identical-context flag (`src/ranking.py`; fixed before any labels existed) | free |
| **Method C** | Per-case LLM diagnosis with Wikidata, context and dated-Wikipedia tools | $9.96 for 135 cases (124 held-out + 11 dev) |
| **B3 LLM analyst** | `gpt-6-astra` with read-only DuckDB SQL over all held-out units, plus entity labels, Wikidata facts, wider context and dated Wikipedia. 20 tool calls. Tasks 1–5 in one session per dataset (`prompts/analyst_b3_v1.txt`). | AIDA $0.97; MammoTab $1.00 |
| **B4 LLM ranked report** | No tools. Input: top-25 B2 groups plus check/disagreement keys, with evidence and Method C diagnoses. One call (`prompts/report_b4_v1.txt`). | AIDA $0.87; MammoTab $1.31 |

**Total paid spend: $14.12 of the $15 cap** (`outputs/cost_ledger.jsonl`).

## Ranking and detection precision (share of reviewed cases judged genuine)

| | AIDA | MammoTab | Tough Tables |
|---|---|---|---|
| Random heterogeneous population (reference) | 7/12 = 0.58 | 0/6 = 0.00 | 1/5 |
| **B1** largest heterogeneous populations (top 8 / 6 / 4) | 3/8 = **0.38** | 1/6 = 0.17 | 0/4 |
| **B2** composite ranking (top 10 / 8 / 5) | 7/10 = **0.70** | 0/8 = **0.00** | 0/5 |
| A1 same document / column (all flagged, reviewed) | 24/39 = 0.62 | 6/30 = 0.20 | 1/27 |
| A2 identical context | 13/14 = **0.93** | 4/27 = 0.15 | 0/9 |
| A3 convention split | 23/33 = 0.70 | 5/27 = 0.19 | 0/2 |
| B context similarity | 30/41 = 0.73 | 6/28 = 0.21 | 0/14 |
| Any detector | 39/59 = 0.66 | 10/40 = 0.25 | 1/35 |
| Detector-negative | 0/8 | 0/4 | 0/3 |
| **Method C flags** (precision / recall vs review) | 34/40 = **0.85** / 0.85 | 6/8 = 0.75 / 0.60 | not run |

**Readings:**

- **In AIDA, simply listing heterogeneous populations already yields mostly genuine cases (58%).**
  - Detectors add little at population level (66%).
  - A2 (identical context) is the one high-precision deterministic signal.
  - Ordering by size (B1) is *worse* than random: the largest populations are legitimately ambiguous
    country names.
- **In MammoTab, no cheap ranking works.**
  - Detector precision is about 20%; B2's top 8 contain no genuine case.
  - The obstacle is semantic: piped links and genuine homonymy dominate every structural signal.
- **Method C is the strongest per-case filter** on both primary datasets. It costs about
  $0.07 (AIDA) to $0.10 (MammoTab) per case.

## LLM analyst (B3) and ranked report (B4)

| | B3 AIDA | B3 MammoTab | B4 AIDA | B4 MammoTab |
|---|---|---|---|---|
| Tool calls / cost | 20 / $0.97 | 20 / $1.00 | 0 / $0.87 | 0 / $1.31 |
| Patterns reported | 4 | 3 | 5 | 5 |
| Check-key judgements agreeing with review | 9/15 | 11/15 | 10/15 | 13/15 |
| Cited unit IDs (missing / not in the cited key) | 30 (0 / 0) | 14 (0 / 0) | 49 (0 / 0) | 39 (0 / 0) |
| Catalog patterns covered (key-match rule) | 2/9 | 2/5 | 4/9 | 2/5 |

### Agreement with the review understates the LLMs

The 6 B3-AIDA disagreements, inspected one by one:

- **Experimenter was "unsure" or "no"; B3 found a specific defensible error (5 cases):**
  - `armenia`, `azerbaijan`: a club's country parenthetical labelled as the national team;
  - `sao paulo`: "Sao Paulo state power firm" → the city;
  - `treasury`: a U.S. bond future marked NIL;
  - `american`: "an American" linked two different ways.
- **B3 was more cautious (1 case):** `britain`.
- B4 shows the same picture.
- The LLM analyst is at least as good as the experimenter review at the per-population judgement
  (Task 2), with more tool-verified detail.

### The key-match coverage metric is strict

- B3-AIDA's four patterns substantively cover five catalog patterns:
  1. NIL vs linked;
  2. country vs team;
  3. disambiguation pages (inside "geographic target errors");
  4. anachronistic successor (inside "sports target identity");
  5. ethnic group / granularity (partly).
- It missed three:
  - the **standings/schedule team-vs-city** pattern;
  - the **homonymous-club** pattern;
  - the **club-parenthetical** split *as a cross-population convention*. It flagged Armenia and
    Azerbaijan individually as errors and never connected them to Romania's opposite label.
- B4-AIDA, given ranked groups, covered the standings pattern too (`los angeles`, `toronto`,
  `philadelphia`) and named "repeated match reports retain incompatible team identities"
  (`romania`, `gold coast`).

### Grounding and failure modes

- **Citations were well grounded:** no fabricated unit IDs or keys in any LLM output.
- **Failure mode 1: mischaracterized prevalence.**
  - B3-MammoTab's top pattern, "inconsistent target granularity in sports-table headings", claims
    **2,314 units in 165 families** (`asian games`, `commonwealth games`, `grand slam tournaments`).
  - The experimenter review judged `asian games` and `commonwealth games` to be T6 piped-link
    specificity, not inconsistency.
  - The count is the population size, not the number of inconsistent units. Likewise
    "National-party vs regional-branch linking: 2,712 units, 450 families" counts whole
    populations, most of them legitimately different parties.
  - The counts are real query results attached to an over-broad claim.
- **Failure mode 2: no stable notion of scope.**
  - B3 reported 4 AIDA patterns with small counts (5–12 units) and 3 MammoTab patterns with huge
    ones.
  - Neither LLM estimated prevalence with an interval, or separated "units in the population" from
    "units that are inconsistent".

## Phase 7: analysis tasks

| Task | SQL / rules alone | Sortable table + filters | LLM (B3/B4, Method C) | Needs many records × dimensions at once? | Competing explanations? | Plausible visual advantage? |
|---|---|---|---|---|---|---|
| **T1** Discover a recurring inconsistency across independent sources | Lists candidates; cannot name the pattern. AIDA hit rate 58–66% per population; MammoTab ~20% | Yes for AIDA (sort heterogeneous keys, read contexts); slow for MammoTab | **Mostly yes:** B3 found 4–5 of 9 AIDA patterns in 20 calls for $1; B4 found 4+ with ranked input | Yes, but the LLM does the cross-reading | Moderate | **Low** |
| **T2** Distinguish legitimate ambiguity from inconsistency | No (requires reading context) | Feasible but manual | **Yes:** Method C κ = 0.78 vs experimenter on AIDA; B3/B4 check-key judgements as good or better | No: one population at a time | Yes (T1 vs T2 is the main confusion) | Low–moderate (side-by-side context helps, but a table does too) |
| **T3** Explain which attributes or provenance explain different targets | Partly (group by role/desk/header) | Yes with facets | **Yes:** Method C and B3 explanations cite role, desk, date, column | Sometimes | Yes | Moderate, but only where explanations span populations (next row) |
| **T4** Prioritize by independent records affected / evaluation distortion | Counts exist, but scope ("which units are inconsistent?") is not computable without labels | Same | **Weak:** LLM counts conflate population size with inconsistent units (2,314-unit claim) | **Yes** | Yes | **Moderate:** but the gap is an estimation and labeling problem, not a perception problem |
| **T5** Investigate detector disagreement | Can list which detector fired | Yes | **Yes:** B3/B4 explained all 4 disagreement keys per dataset sensibly | No | Yes | Low |
| (T6, emerged) **Compare a convention across populations**, e.g. club-nationality parentheticals labelled team in 4 populations and country in 1 | Not without first labeling the *use* (role) of each mention | Hard: the use is not a column | **Missed by B3**; partly by B4 | **Yes:** populations × use × target kind | Yes | **The only plausible candidate**: see 07 |

## Conclusion

- **On AIDA, a strong LLM with SQL already does the core work for about $1 per dataset:**
  - discovers most recurring patterns;
  - adjudicates populations;
  - explains disagreements;
  - stays grounded.
- **Where it falls short:**
  - **Scope and prevalence** (T4): which units, how many, with what uncertainty;
  - **Cross-population convention comparison** (T6), when the relevant attribute (the mention's
    *use*) is not a stored column.
- **The first is mainly a labeling and estimation problem.**
- **The second may have a visual angle,** but an LLM could also be prompted to derive the use
  attribute; that was not tested.
- **Caveats:**
  - Single runs per baseline; no replicates.
  - The pattern catalog was written after the AIDA B3 output had been read.
  - All scoring is against an LLM review.
