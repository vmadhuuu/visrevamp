# Can a strong LLM agent repair GRASP's annotations, and does source context help?

Pilot run 2026-10-13/14. Exploratory, small sample: nothing here should be extrapolated to the
whole corpus. Code: `backend/app/evaluation/agent_repair_context_pilot.py`
(config `agent_repair_context_config.json`); data in `data/`.

## Short answers

1. **Improvement.** On 200 randomly sampled targets, the agent raised accuracy from **69.0% to
   75.0%**: it fixed 20 errors and broke 8 correct links (net **+12**). It changed 38 annotations,
   and **only 53% of those changes were correct**.
2. **Source context (original column headers).** **No measurable help.** On the 179 targets that
   had verified headers, both conditions reach 72.1% (net +12 each). Headers flipped 2 outcomes the
   right way and 2 the wrong way, and 172 of 179 final annotations were identical.
3. **Damage.** 8 of the 138 correct links (5.8%) became wrong:
   - 3 were **granularity choices** where the reference prefers the broader entity (Ford car brand
     vs Ford Motor Company, twice; Chip Ganassi Racing's NASCAR team vs the organisation);
   - 5 were **reference-NIL cells the agent linked to an existing Wikidata item**.
4. **Candidates for human assistance.**
   - Cells whose correct answer is an **event or season edition hidden behind a year or a code**
     ("2011" means *Washington D.C. Area Film Critics Association Awards 2011*; "Q1" means *2018
     All-Ireland Senior Football Championship*). These are 17 of the 50 remaining errors, and
     **headers did not resolve them**.
   - **NIL decisions:** 0 of 12 reference-NIL cells that GRASP had linked were corrected.
   - **Retrieval failures**, where the right item never surfaced in search: 20 of the 50.
5. **What this says about VisRevamp.**
   - Automation alone resolves a real share of errors at low cost: $6.31 for 200 targets.
   - Its changes are only about 50% precise and it can't find the right granularity convention,
     so unreviewed auto-apply would be unsafe.
   - This pilot does **not** measure VisRevamp's boundary interface or any human-in-the-loop
     benefit.

## Setup

| | |
|---|---|
| Model | `gpt-6-astra` (OpenAI's flagship; the API reports the model as `gpt-6-astra`, no dated snapshot exposed). Reasoning effort `medium`. The same settings were used for every run. |
| Task | Review GRASP's current annotation: **keep**, **replace** (QID), **nil**, or **abstain**. Abstention means no repair: GRASP's annotation is kept. |
| Tools | `search_wikidata` (wbsearchentities) and `inspect_entity` (label, description, aliases, enwiki title, key properties). At most 6 tool calls and 8 model calls per target. Prefetched before the agent starts: the current annotation's Wikidata record, and a search for the cell text (top 8). |
| KG | **Live Wikidata** at run time. **No benchmark KG snapshot was available**, so this result is not snapshot-controlled. Every proposed QID was validated to exist and to have been returned by a tool; invalid proposals would have been kept as GRASP's annotation (none occurred). |
| Condition 0 | GRASP's saved predictions, scored as published (GRASP was not rerun). |
| Condition 1 | Benchmark context only: anonymised headers `col0…`; the target row ±2 rows; up to 20 other values from the target column; cells clipped to 150 characters. |
| Condition 2 | Condition 1 plus **verified original column headers**, and a caption when the source had one. |
| Scoring | SemTab CEA rule, as in `grasp_published.py`. A target is correct when its QID is among `accepted_uris`, or when it is NIL and the reference is NIL. Every target carries an annotation (GRASP NIL counts as submitted), so precision = recall = F1 = accuracy. Exact QID match; no redirect differences occurred. |
| Cost / time | **$15.52** for 473 agent runs (cap $20; dry-run estimate $87 at the worst-case token assumption; calibration showed $0.034 per run). Mean 11 s per run; about 15 minutes wall-clock with 6 workers. |

### What context exists, and what the agent was allowed to see
- **Benchmark (SemTab 2025 MammoTab subset):** 826 tables, 84,907 targets. Headers are anonymised,
  and the benchmark rewrote cell text in 574 tables (for example "Heseltine" became "Michael Ray
  Dibdin Heseltine, Baron Heseltine").
- **Full MammoTab copy:** it has original headers, and captions for some tables. Headers were
  added only when the source table **verifiably is the same table**: identical width and at least
  50% identical cells (observed range 58–100%, median 98%).
  - 750 of the 826 tables qualify.
  - Only 57 have a caption.
  - **Page titles, section text and source links do not exist** in the local data, so they could
    not be tested.
  - Original cell values were never given to the agent.
- **No reference data in the agent inputs.** Every input was built from an explicit allowlist
  (`target`, `current_annotation`, `benchmark_table`, `initial_search`, plus `source_context` in
  Condition 2). The saved inputs (`data/payloads.jsonl`) were audited:
  - 0 unexpected sections;
  - 0 reference-label or sampling fields;
  - no Wikipedia or Wikidata links in any benchmark cell.

  Candidates come only from live Wikidata search; no precomputed candidate list was used.

### Samples (seed 20261013)
| Sample | Targets | Tables | Distinct mentions | How chosen |
|---|---|---|---|---|
| **Main** | 200 | 51 | 184 | Tables shuffled; up to 4 random targets per table. No reference labels used. |
| **Diagnostic** | 50 | 47 | 45 | Tables outside the main sample. 12 reference-NIL that GRASP linked; 12 GRASP-NIL that the reference links; 14 GRASP linked to a wrong entity; 12 repeated mentions with conflicting GRASP links (≥5 occurrences, ≥2 distinct links). |

GRASP scores 69% on the main sample, versus **75.8% on the full corpus** (84,907 targets, the
reproduced F1 of 0.757). Under this sampling scheme, GRASP's expected accuracy is 74.7%, with a 95%
range of 66.5–82.5% over 2,000 simulated draws, so 69% is ordinary sampling variation for 51 tables,
not bias. Before/after comparisons are paired on the same targets and unaffected. The diagnostic
sample is **not** an accuracy estimate.

## Results: main sample (200 targets)

| | GRASP (C0) | Agent, benchmark context (C1) |
|---|---|---|
| Accuracy | 69.0% | **75.0%** |
| Errors fixed | — | **20** |
| Correct links broken | — | **8** |
| Net | — | **+12** |
| Still wrong | 62 | 50 |
| Changes proposed / precision | — | 38 / 52.6% |
| Decisions | — | keep 141 · replace 38 · nil 3 · abstain 18 (9.0%) |
| Reference-NIL targets correct (of 27) | 12 | 7 |
| NIL assigned to a linked target | 11 | 3 |
| Cost | — | $6.31 (309 tool calls) |

A two-sided sign test on 20 fixes vs 8 breaks gives p ≈ 0.04. However, targets are clustered
within 51 tables, so treat this as indicative only.

### Source context, paired (179 main targets with verified headers; 4 also had a caption)

| | GRASP | C1 benchmark | C2 + original headers |
|---|---|---|---|
| Accuracy | 65.4% | 72.1% | 72.1% |
| Fixed / broken / net | — | 20 / 8 / +12 | 19 / 7 / +12 |
| Changes / precision | — | 38 / 52.6% | 34 / 55.9% |
| Abstention | — | 10.1% | 12.3% |

**Paired outcomes:** improved by context **2**, harmed by context **2**, unchanged correct 127,
unchanged wrong 48. 172 of 179 final annotations were identical.
- **Improved:**
  - "The Viscount Boyne": the agent abstained in C1 and found *Gustavus Hamilton, 2nd Viscount
    Boyne* in C2.
  - ":sv:Mall:Bokref": in C1 it linked a citation template, while the reference is NIL; in C2 it
    abstained.
- **Harmed:** "2021" and "2022" in a Daytona 500 results table. In C1 the agent inferred the race
  editions, which is correct. In C2 the header **"Year"** convinced it the cells were calendar
  years.

## Results: diagnostic sample (50 targets)

| | GRASP | C1 | Paired (44 with headers): C1 → C2 |
|---|---|---|---|
| Accuracy | 6% | **32%** | 31.8% → 34.1% |
| Fixed / broken | — | 13 / 0 | 11 / 0 → 12 / 0 |
| Changes / precision | — | 23 / 56.5% | — |
| Abstention | — | 16% | 15.9% → 11.4% |

Headers improved 1 paired case and harmed none. In C2, "Nami_face.jpg" was correctly called NIL
because the "File" header showed it's a filename.

| Stratum (C1) | Fixed | Note |
|---|---|---|
| Reference NIL, GRASP linked (12) | **0** | The agent kept or replaced the link and never chose NIL. |
| GRASP NIL, reference linked (12) | 5 | For example "Abe" → Hiroyuki Abe, from the Gamba Osaka line-up. |
| GRASP wrong entity (14) | 5 | For example "RPI" → Republican Party of Iowa; "West Point" → West Point Team Handball. |
| Repeated mention, conflicting links (12) | 3 | 25% → 50%, for example "USA" → 2004 United States Grand Prix. |

## Why errors remain (main sample, C1, 50 wrong after repair)

| Cause | Count | What it looks like |
|---|---|---|
| Reference NIL, but the final annotation is an entity | 20 | The agent kept GRASP's link (or linked an existing item); it rarely says NIL. |
| Correct item never retrieved | 20 | Mostly year or round-code cells whose reference is an event edition the agent never searched for. |
| Wrong NIL | 3 | "Q1", "Q2" round codes judged "not an entity"; the reference links the championship edition. |
| Abstained on a wrong link | 4 | For example "John Hunt" (1825 Michigan): the agent saw the current link was wrong but could not find the right person. |
| Correct item retrieved, other chosen | 3 | Granularity: Ford brand vs company; NASCAR team vs organisation. |

**Year and round-code cells are the single biggest pattern.** In the main sample:
- 23 targets are bare years or codes. GRASP gets 1 right, the agent 6 (4 with headers).
- They account for **17 of the 50** remaining errors.
- The reference maps them to an event: awards editions, club seasons, championship editions.
- Which event is often **not stated in the table**; it lives in the Wikipedia page title, which
  this data does not provide. For example, an actresses-by-year table never names the critics'
  association.
- Original headers ("Year") don't add it, and can mislead (Daytona 500).

**Self-reported confidence is uninformative.** Of 59 "high"-confidence changes (Condition 1, both
samples), 30 were right and 29 wrong. It is recorded but not used, and it is not a probability.

## Inspected cases

**Fixed (examples).**
- "J1 League": 1998 J. League (season) → J1 League (league), the season-vs-league error from the
  interface case studies.
- "Aligarh": city → Aligarh Lok Sabha constituency, from an MPs table.
- "Kildare": county → Kildare county football team.
- "Frank Turner": singer → gymnast, because neighbouring rows are gymnasts.
- "2019-20": two GRASP links → 2019–20 I-League. Both cells were fixed consistently.

**Broken. All 8 are defensible or point at the reference:**
- **Granularity (3):** "Ford" ×2 became the Ford car brand (Q20827633) instead of Ford Motor
  Company. "Chip Ganassi Racing" became its NASCAR team item.

  The agent's reasoning is coherent: the column lists makes alongside Chevrolet and Dodge. The
  reference simply follows a different convention.
- **Reference NIL, existing item (5):**
  - two Azerbaijani film titles (an exact-title 1965 film, Q16370426; a 1964 film, Q12842802);
  - two citation-template rows (Template:Cite book; Template:Cite book/Portuguese, Q138650092);
  - "Azot Cherkasy", a Ukrainian volleyball team (Q12077161).

  These items exist in live Wikidata with exact labels. Q138650092 is a very recent ID, probably
  created after the benchmark was built. The others suggest the reference **NIL may mean "unlinked
  in the source table" rather than "absent from Wikidata"**.

  This is a hypothesis; I didn't verify it against MammoTab's construction. **The scores are left
  unchanged**, and these cases are listed separately in `data/per_target_results.csv` (filter
  `sample=main`, `condition=c1_benchmark`, `grasp_correct=True`, `correct_after=False`).

**Still wrong despite headers (examples).**
- "2011" and "2015" in actress tables: the reference is *Washington D.C. Area Film Critics
  Association Awards 2011/2015*, but the agent kept calendar years.
- "Taekwondo": the reference is *taekwondo at the 1994 Asian Games*; the agent kept the sport.
- "WGL": the reference is *2017 6 Hours of The Glen*; the agent abstained.

**Repeated mentions.** Within a table, the agent gave the same final answer to repeated mentions
in 10 of 11 groups. That includes repeated *mistakes* (Ford ×2). It suggests a useful future
experiment: one reviewed decision per (table, mention), applied by scope. This pilot doesn't test
that.

## Limitations
- Small, table-clustered samples (51 and 47 tables); one model; one prompt; a single run per
  condition.
- Live Wikidata, not the benchmark snapshot: items created later can turn a reference NIL into a
  findable entity.
- MammoTab labels have appeared in earlier project audits, so this is not a pristine benchmark.
- Only headers and captions could be tested as extra context. Page titles and section text, the
  context the year-cell errors seem to need, are not in the local data.
- The 22 calibration runs (the first 11 main targets) used the final settings and are part of the
  results.

## Reproduce
```bash
cd backend
.venv/bin/python -m app.evaluation.agent_repair_context_pilot sample     # fixed seed → sample.jsonl
.venv/bin/python -m app.evaluation.agent_repair_context_pilot payloads   # allowlisted inputs (live Wikidata, cached)
.venv/bin/python -m app.evaluation.agent_repair_context_pilot dry-run    # cost estimate, no paid calls
.venv/bin/python -m app.evaluation.agent_repair_context_pilot run        # resumable, hard $20 cap
.venv/bin/python -m app.evaluation.agent_repair_context_pilot score      # reference labels joined only here
```
Outputs go to `backend/data/mammotab25/analysis/agent-repair-context-pilot-v1/`, and a copy is in
`data/` here. Wikidata responses are cached, so a rerun sees identical tool results. A rerun of
the model can still differ.
