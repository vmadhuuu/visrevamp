# GRASP's remaining CEA errors: an evidence-grounded taxonomy

Prepared 2026-10-22. Setup and sample: [grasp_header_comparison.md](grasp_header_comparison.md).

> **Scope.** The taxonomy below classifies GRASP's **published baseline errors** using its own
> traces (10,011 trace-covered errors). The header experiment has since been run on a
> 1,158-cell pilot sample with two baseline runs (B, B2) and one headers run (H); see the setup
> report. **"Persistent" means wrong in B, B2 and H: 389 of the 1,158 pilot cells.**
> [Measured persistence](#measured-persistence-under-headers-pilot) at the end gives each
> category's result and compares it with the predictions made before the run.

## Evidence used

- **GRASP traces:** every search query, the ranked QIDs each tool returned, the reasoning text and
  the final annotations. These cover 18,000 records, i.e. 41,276 targets and **10,011 errors**
  (49% of the corpus, accuracy 75.75% vs 75.70% overall).
- **Live Wikidata** labels, descriptions, aliases and P31/P279/P361/P3450 for all 7,457 predicted
  and reference QIDs. This is fetched 2026-10-22, not GRASP's 2025 snapshot; 32 QIDs have since
  been deleted.
- **Verified authentic headers and row values.**
- **Rule classification** ([`scripts/error_taxonomy.py`](scripts/error_taxonomy.py)) applied to all
  errors, plus a **manual audit by one author** of 161 sample errors:
  - all 91 reference-NIL over-links;
  - 70 random linked-reference errors, one per table.

  Rules and manual labels agree on 64 of the 70 (91%). Three of the six disagreements are
  execution failures that I also labelled with their edition pattern. Audit labels are in
  [`data/manual_audit.csv`](data/manual_audit.csv). No second annotator was used.

Per-cell evidence is in [`data/covered_errors.csv`](data/covered_errors.csv) (all 10,011) and
[`data/sample_cells.csv`](data/sample_cells.csv) (1,158 pilot cells, with reasoning excerpts).

## Taxonomy (10,011 trace-covered errors)

The pipeline stage is recorded for each error. *Retrieval* means the reference QID never appeared
in any GRASP tool result. *Selection* means it appeared, but GRASP chose another item or NIL.

| # | Category | Errors | Share | Ref. QID ever retrieved | No header / numeric header |
|---|---|---|---|---|---|
| 1 | Reference NIL, GRASP linked an item | 3,961 | 39.6% | — | 9% / 8% |
| 2 | Event or season edition behind a year, code or marker | 2,486 | 24.8% | 12.9% | 15% / 19%; "Year"/"Season" 59% |
| 3 | Related item at a different granularity | 886 | 8.9% | 48.1% | 36% / 1% |
| 4 | Reference label shares no word with the mention | 646 | 6.5% | 47.7% | 35% / 26% |
| 5 | Partial person name (surname only) | 550 | 5.5% | 31.8% | 61% / 36% |
| 6 | Same-name item chosen | 414 | 4.1% | 82.6% | 13% / 0% |
| 7 | Execution failure (run ended without annotating) | 218 | 2.2% | 44.0% | 21% / 7% |
| 8 | Other | 850 | 8.5% | 46.8% | 32% / 6% |

Two further cross-cutting counts:

- **Retrieved but left empty: 521 errors.** GRASP saw the reference QID but annotated nothing.
- **Plain same-name ambiguity is not GRASP's main weakness.** In the sample, GRASP is correct on 35
  of 40 cells whose own search returned ≥2 items with exactly the mention's label. It is correct
  on only 18 of 40 cells whose mention has several reference answers across the corpus.

### 1. Reference NIL, GRASP linked an item (3,961)

GRASP almost never answers NIL when a plausible item exists. The manual audit of all 91 sample
cases found four groups.

**GRASP error: 54 of 91.** The item is of the wrong type or a namesake.

| Table / row / col | Mention | Header | GRASP | Why wrong |
|---|---|---|---|---|
| BU29XGFD r5 c0 | `-40` | `-nn` | Q12563 Landes | French département *number* 40; the cell is a year-offset label |
| BU29XGFD r2 c0 | `-10` | `-nn` | Q4211 10 BC | the same row pattern is read as years |
| MQ8V67MO r125 c0 | `NBA_Playoffs_logo_(2018).svg` | File | Q50375044 2018 NBA Playoffs | a file name, not the event |
| 7BN7VK1P r25 c2 | `User:Shawn McEachern` | 1st reviewer | Q472431 (ice hockey player) | a Wikipedia user page |
| PYI7CL1M r2 c7 | `Philip Lecuyer` | Appointed Trustees | Q98775986 (French politician) | an 1822 Michigan trustee; namesake |

**Reference NIL is doubtful; GRASP's link looks right: 22 of 91.**

| Table / row / col | Mention | Header | GRASP link |
|---|---|---|---|
| 9QN5FSJP r58 c2 | Laura Schelbert | Women | Q110276313, Swiss alpine skier (row: 1993, Paul Accola) |
| E9UKJISM r105 c1 | Cornelius Hintner | Director | Q1133829, Austrian film director |
| TZPQ98WC r6 c2 | ttc berlin eastside | Women | Q2458641, German table tennis club |
| AYHZ4RHL r53 c1 | Torugart Pass | Mountain Pass | Q1143302 |

MammoTab NIL appears to mean "the Wikipedia cell had no hyperlink", not "no entity exists".

**Year cell linked to a year item: 12 of 91.** Whether these count as errors is a convention
question. **Uncertain: 3 of 91.**

*Why it persists:* GRASP's rules say "annotate … if you cannot find a suitable entity, leave it
unannotated", and it rarely concludes that nothing is suitable. A descriptive header is present
for 82% of these cells. It could explain "File" or "Category" columns, but cannot make a
reference-NIL pop-culture entity non-existent. The prior agent pilot corrected 0 of 12 such cells
without headers. With headers it fixed one, `Nami_face.jpg`, because the header "File" showed it
was a file name.

### 2. Event or season edition behind a year, code or marker (2,486)

The reference links a specific edition: a race, season, award ceremony or championship year. The
cell shows only a year, round code, ordinal or marker. In 87% of these cases GRASP never retrieved
the edition. It searched the surface string and annotated the year, country, circuit or franchise.

| Table / row / col | Mention | Header | GRASP | Reference |
|---|---|---|---|---|
| FVEEGJXC r1 c18 | `AUS` | `16` | Q408 Australia | Q15052, 1994 Australian Grand Prix |
| UTV19YDL r4 c5 | `CHN` | `3` | Q148 PR China | Q172012, 2009 Chinese Grand Prix |
| 0YL5NCZB r32 c0 | `2010` | Year | Q1995 2010 | Q4509746, 2010 Russian Figure Skating Championships |
| F1GBPFBN r62 c0 | `62nd` | Event | Q7767381 The Sunday Night Project | Q918684, 62nd British Academy Film Awards |
| YGXFPSPN r23 c0 | `1994` | Year | NIL | Q568389, 10th Independent Spirit Awards (held 1995) |
| WTDIQMGP r1 c2 | `Q1` | `2002` | NIL | Q2091842, All-Ireland Senior Football Championship 2002 (c4 under `2004`: Q2253301) |
| 7MDWLXLM r3 c18 | `X` | — | NIL | Q5443131, fencing at the 1984 Olympics, men's épée |

*Why it persists:* the cell text does not contain the entity's name. Resolving it needs a template
that combines the table's topic with a row or column value (year, round), and GRASP does not
construct it.

*Header effect (hypothesis):*

- The header is "Year" or "Season" for 59% of these cells. That points toward the calendar year
  GRASP already chose, and the prior agent pilot observed exactly this harm.
- It is a round number for many race-calendar cells (`16`, `3`).
- It is informative in a minority of cases: `2002` above WTDIQMGP's `Q1` column supplies the
  missing year.
- The reference is itself inconsistent about granularity. Q107QPIO's `POR2` links the recurring
  *Grand Prix of Portland* (Q5594973), while `AUS` links a single edition.

### 3. Related item at a different granularity (886)

| Table / row / col | Mention | Header | GRASP | Reference |
|---|---|---|---|---|
| UZY4RBZ2 r26 c4 | Boston College | School | Q49118 Boston College | Q4947827, BC Eagles men's ice hockey |
| BJYVMJ40 r2 c4 | Pittsburgh Steelers | Home team | Q191477 the franchise | Q4578823, 1979 Steelers season |
| W4EJCJVE r2 c1 | Nilambur Road | — | Q3525638 Nilambur (town) | Q28169979, the railway station |
| TUMKLD9D r30 c1 | HIFK Helsinki | Winner | Q11336634 HIFK Fotboll | Q1361449, HIFK multi-sport club |

*Why it persists:* both items are valid readings, and the reference follows a per-table
convention (team season vs franchise, club vs section). Headers like "School" and "Home team"
name the coarser type GRASP already chose. In HIFK's case GRASP's football section is arguably
the more precise answer for a football winners list.

### 4. Reference label shares no word with the mention (646)

This is a mixed group. The audit found:

- **Alternate titles and aliases** missing from search: `Ivory Hunter` → Q7993324 *Where No
  Vultures Fly*; `Lexus Team WedsSport BANDOH` → Q11240430 Racing Project Bandoh.
- **Hidden-hyperlink conventions:** `Heerenveen` → Q1371953 Thialf, the rink;
  `31 December 1906` → Q338940 1906 federal election.
- **Questionable references** (all four are counted again under *Potentially incorrect
  references* below):
  - BFUXOKFK r38 c2 `Sri Vijayalakshmi Pictures` (header Production) → Q4648239 *A. P. Nagarajan*,
    a director;
  - PI6NIJ3V r11 c1 `Bibei` (header Outlet, row Camba | Bibei | Ourense) → Q11072192, a town in
    Guangdong, where GRASP's Q9071680 Bibei River fits the row;
  - PLIPLMHI r2 c15 `OSC 1` → the town Oschersleben rather than GRASP's Motorsport Arena;
  - BI69HHXH r77 c1 `Sava` (header Official Team Name) → Q14383, the river.

### 5. Partial person name, surname only (550)

This group is concentrated in UK and Irish election-history tables. Each row is a constituency and
each column an election, and the cells hold surnames.

| Table / row / col | Mention | Header | GRASP | Reference |
|---|---|---|---|---|
| 58YUMDJU r17 c1 | Spelman | `2010` | NIL | Q332954, Caroline Spelman |
| NM3WIM8U r6 c1 | Stanhope | `1885` | Q16883767 Stanhope (name) | Q5345405, Edward Stanhope |
| VEFX3OFM r1 c18 | Wilkie | `Jan 1910` | Q902759 David Wilkie | Q4720365, Alexander Wilkie |
| AXQGXNH1 r6 c16 | Brown | — | Q155764 Robert Brown | Q687767, Ron Brown |

*Why it persists:* surname search returns hundreds of people. The disambiguating facts are the
constituency (in the row) and the election (in the header), and they are needed jointly.
GRASP's SPARQL attempts on P39 "position held" with constituency qualifiers return empty
(AXQGXNH1's trace). In AXQGXNH1 it finally guessed "Robert Brown" "from historical knowledge".

*Header effect:* 61% of these cells have no verified header. In the rest the header is a year or
date: 1885, 2010, Jan 1910. That is genuinely informative here and a credible header-fixable
subset.

Related marker cells: `→` means "same member as before" (LB6PZHQO r1 c4 → Q4722295 Alfred Barnes).
GRASP leaves these NIL. They need reading the table convention, not knowledge.

### 6. Same-name item chosen (414)

The reference was retrieved in 83% of these cases.

| Table / row / col | Mention | GRASP | Reference |
|---|---|---|---|
| PYI7CL1M r9 c3 | Abraham Edwards | Q16065639 | Q69822608, American physician and politician (row: 1827, Lewis Cass; Michigan) |
| AAPC5N1C r71 c0 | Forward | Q280658 forward (generic) | Q543457, forward (ice hockey); the row is ZhHL |

*Why it persists:* this is a reasoning error with sufficient context. The disambiguating
evidence is in the row, and GRASP picks the more prominent item, which its rules prefer ("the one
that is more popular/general").

### 7. Execution failure (218)

The run produced no annotation for the row even though the item was often found.

| Table / row / col | Mention | What happened |
|---|---|---|
| 75DXWWTA r24 c0 | Indonesia | Q252 was ranked 1. The model wrote "I've annotated all three cells … wd:Q252" and called `stop` without ever calling `annotate`. |
| 5VNEHKY7 r4 c1 | Kim Hye-ja | Q625480 was ranked 1. The model emitted `<tool_call>` as plain text; the harness ended the run. |
| KHU0WCHX r43 c1 | Panathinaikos Basketball Club | Q739287 was ranked 1. Same textual tool-call failure. |

158 are textual tool calls and 60 are stops without annotating. This is a harness and model
reliability problem. A retry or a check that annotations match the claims would fix it with no
human and no headers.

### Potentially incorrect references (cross-cutting)

The 70-error random audit flagged **6 references as questionable** (Bibei, Sri Vijayalakshmi
Pictures, Oschersleben, Sava, Southern Ireland → Q27 Ireland, and the POR2 granularity
inconsistency). The NIL audit found 22 doubtful NIL references among 91. Scaled loosely, roughly
1 in 10 linked-reference errors and 1 in 4 NIL over-links may not be GRASP errors at all. This
needs a second annotator before it is reported as a rate.

## Measured persistence under headers (pilot)

**389 of the 1,158 pilot cells are wrong in B, B2 and H.** By published error pattern:

| Pattern | Persistent cells |
|---|---|
| Event/season edition behind a year, code or marker | 126 |
| Partial person name (surname only) | 74 |
| Reference NIL, GRASP linked | 54 |
| Reference label shares no word with the mention | 44 |
| Other | 37 |
| Granularity | 18 |
| Execution failure (run-specific; see below) | 10 |
| Same-name item | 6 |
| Published correct, wrong in all three lab runs | 20 |

The 20 cells in the last row are wrong in every lab run but right in the published run. They are
most likely due to the lab setup (English-only 2026 index, FP8) rather than headers; this was not
checked case by case.

**Predictions made before the run, against the results.** Each difference is H − mean(B, B2) in
points, with a 95% cluster-bootstrap CI. Counts are "robust" fixed / broken, i.e. cells where B
and B2 agree.

| Prediction | Result |
|---|---|
| Edition cells unlikely to change, since 59% sit under "Year"/"Season" | **Confirmed.** 2.2% → 3.0%, +0.7 [−2.6, +5.3]; 126 of 135 persistent. |
| Surname cells under election-year headers plausibly fixed | **Confirmed, in two tables.** +17.1 [+4.0, +32.4]; 15 / 0. 58YUMDJU (headers 2010–2024) rose from 2 to 13 of 22. VEFX3OFM (1906, Jan/Dec 1910) gained and lost about equally. |
| Granularity unlikely to change | **Worse than predicted: headers hurt.** −18.2 [−37.5, +1.9]; 1 / 7. "Program", "Episode" and "Conference" pulled specific items to broader ones. |
| "File"/"Category"/"Network" columns plausibly fixed | **Mixed.** `Sci-Fi` under "Network" → Syfy was fixed. The "File" and "Category" cells barely changed (0/1/1 of 3 and 0/0/0 of 3). |
| Reference-NIL over-links: headers explain some | **One table.** +19.8 [−7.1, +50.0]; 21 / 4, of which 20 are BU29XGFD, where `-nn` stopped GRASP linking `-10` … to years BC and French départements. Other over-links persist (54 cells). |
| Execution failures unlikely to change with headers | **Not a header question.** A re-run fixes many of them anyway: B 50%, H 65.5%; 10 of 29 persist. |
| Edition codes under year headers (WTDIQMGP, CXWFZJA5) | **Untested.** Those tables were not in the sample. |

**What persists is the knowledge- and convention-heavy part of the taxonomy:**

- event editions hidden behind a year or code;
- surname-only persons outside the two tables where the header supplied the election;
- NIL decisions;
- items whose reference name shares nothing with the cell text.

These are the errors [human_value_analysis.md](human_value_analysis.md) examines.
