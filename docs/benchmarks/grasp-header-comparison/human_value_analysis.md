# Where could a human add value over GRASP, and where would boundaries matter?

Prepared 2026-10-22; updated 2026-10-24 with the lab header pilot. Builds on
[persistent_errors.md](persistent_errors.md) (taxonomy) and
[grasp_header_comparison.md](grasp_header_comparison.md) (setup and results).

## Evidence labels

Each statement is tagged with the strength of its support:

- **[shown]**: measured on the published GRASP outputs and traces, or on the full corpus with
  reference labels.
- **[pilot]**: measured in the lab header experiment. That is 1,158 cells; H (headers) is compared
  with the mean of two baseline runs B and B2, and intervals are 95% cluster bootstraps over tables.
  "Robust" counts only cells where B and B2 agree.
- **[audit]**: one author's manual judgment on sampled cases. No second annotator.
- **[hypothesis]**: needs a stronger-AI baseline, more runs, or a human study.

No human participant has used VisRevamp on these cells. Nothing here shows that humans beat AI.

## The fairness concern, stated concretely

- **[shown]** GRASP saw every header as `unknown`.
- **[shown]** The current VisRevamp workspace shows reviewers verified source headers
  (decisions 189–193 in `docs/decisions.md`). Decision 184's "colN as the annotator saw them"
  stance was later relaxed for display.

As built, a human-vs-GRASP comparison is therefore asymmetric in exactly the way the advisor
describes.

**[pilot] What equal access does to GRASP:**

- With authentic headers, GRASP's accuracy on the pilot moves from 55.8–55.9% to 57.7%: +1.9
  points, 95% CI −1.7 to +5.7.
- Headers change 17.5% of answers, against 9.8% run-to-run noise, but fixes and breaks nearly
  cancel (robust 66 / 62).
- 389 cells stay wrong in all three runs.

So the asymmetry is real but small for GRASP. The errors humans would face are mostly not ones
that headers solve.

**The fair baseline for a human study is now available:** compare reviewers who see headers
against GRASP-with-headers (H), or run reviewers without headers against B.

## How one correction propagates [shown]

**Setup.** For every repeated mention population (same normalized mention and same current GRASP
link) that contains an error, one seed error receives its reference answer. That answer is then
copied to the population inside a scope. This covers 2,040 seeds across all 84,907 targets
([`scripts/propagation_scope.py`](scripts/propagation_scope.py),
[`data/propagation_scope.json`](data/propagation_scope.json)).

| Scope of the copy | Fixed | Broken | Still wrong | Net |
|---|---|---|---|---|
| Same mention + current link, whole corpus | 4,748 | **2,912** | 5,139 | +1,836 |
| … and same authentic header (across tables) | 2,531 | 193 | 1,896 | +2,338 |
| … and same table | 3,280 | 254 | 847 | **+3,026** |
| … and same table and column | 1,680 | 80 | 355 | +1,600 |

Unrestricted propagation breaks almost three correct cells for every five it fixes. Copying
within a table yields the largest net gain. An authentic-header boundary is safer than none, but
it leaves more errors unfixed than a table boundary does.

By the seed's error category (trace-covered seeds only):

| Seed category | Seeds | Whole corpus fixed / broken | Same table fixed / broken / still wrong |
|---|---|---|---|
| Related item at a different granularity | 132 | 284 / **881** | 184 / 2 / 147 |
| Event/season edition behind year or code | 188 | 176 / 93 (1,487 still wrong) | 86 / 9 / 145 |
| Partial person name (surname only) | 109 | 351 / 11 | **345 / 0 / 0** |
| Reference NIL, GRASP linked | 232 | 752 / 20 | 473 / 4 / 10 |
| Same-name item | 68 | 249 / 85 | 120 / 9 / 0 |
| Reference label shares no word with mention | 90 | 225 / 191 | 142 / 30 / 55 |

### Real cases where the same mention needs different corrections

There are 256 such within-table populations (same mention and link, ≥3 cells, ≥2 reference
answers; markers excluded). They are listed under `within_table_conflicts` in
`propagation_scope.json`.

- **SDQMMGHJ** (headers Year · AL East · … · NL West). `Atlanta` is linked to Q461595 Atlanta
  Braves in 17 cells, and the reference gives **17 different answers**: a different Braves season
  for each row, e.g. 1998 Atlanta Braves season. `New York` (14 cells) and `Los Angeles`
  (14 cells) behave the same way.
- **WTDIQMGP.** `Q1` has 35 cells and 18 answers. Each is the All-Ireland Senior Football
  Championship of the year named in the **column header**: Q2091842 for 2002, Q2253301 for 2004.
- **VEWH0C9F.** `56` is linked to Q948780 bantamweight. Each column is a different Olympics'
  "men's 56 kg" event.
- **Across the corpus.** `2018` is linked to the year Q25291 in 61 cells across 42 tables, with
  30 different reference answers. 41 of those cells sit under the header "Year", so even a header
  boundary would copy one wrong edition across tables.

In these populations **no single-entity correction is right for more than one row or column.**
VisRevamp currently applies one intended entity per repair boundary (decisions 187/189), so its
boundaries prevent the damage but cannot carry the fix.

## Category by category

### Event/season edition behind a year, code or marker
2,486 errors, 25% of the covered total.

1. **What a human contributes.** Recognising what a column means in this table: a season
   calendar, an awards list, a championship-by-year grid. The correction is then a template,
   "row's year + table's event → that year's edition", not a value. **[audit]** e.g. `AUS` in a
   1994 F1 team-results row → Q15052, the 1994 Australian Grand Prix.
2. **Why it helps.** 87% of these errors are retrieval failures **[shown]**. The edition is never
   searched for because nothing in the cell names it. A human-supplied template turns one insight
   into the right query for every row.
3. **Could AI do it automatically?** Plausibly, at least in part **[hypothesis]**:
   - An agent prompted to "consider event editions" could query Wikidata edition properties
     (P3450 sports season of league, P393 edition number).
   - In the prior agent pilot's 23 bare year/code cells, the agent got 6 right against GRASP's 1,
     and only 4 with headers.
   - **[pilot]** Headers did not help: 2.2% → 3.0% (+0.7 [−2.6, +5.3]). 126 of the 135 pilot
     cells are wrong in all three runs. This is the largest persistent class. (The `2002`-headed
     All-Ireland grids were not in the sample.)
4. **Can VisRevamp repair many cells safely?**
   - **[shown]** Boundaries matter. Copying one edition corpus-wide leaves 1,487 still wrong and
     breaks 93, so a value boundary limits damage.
   - **[shown]** Carrying the fix needs parameterised corrections ("replace with the edition
     matching this row's Year"). That does not exist yet.
   - **[hypothesis]** Teaching it is the strongest case for boundary teaching on this benchmark,
     and it needs a design change.

### Reference NIL, GRASP linked
3,961 errors, 40%.

1. **What a human contributes.** Type judgment: a file name, user page, category page or
   department number is not the entity GRASP linked. Knowing the benchmark's NIL convention.
2. **Why it helps.** **[audit]** 54 of 91 audited cases are clear type or namesake errors that a
   reader spots quickly, e.g. BU29XGFD `-40` → Q12563 Landes.
3. **Could AI do it automatically?** Partly.
   - **[pilot]** Headers fixed one table: BU29XGFD went from 10 to 20 of 30, accounting for 20 of
     the 21 robust fixes, because the header `-nn` stopped GRASP linking `-10` … to years BC and
     French départements.
   - The "File" and "Category" cells barely changed, and 54 of 91 reference-NIL pilot cells stay
     wrong in all three runs.
   - **[hypothesis]** An explicit NIL-check prompt or a type filter is cheap to try.
4. **Can VisRevamp repair many cells safely?**
   - **[shown]** Yes. Same-table NIL copies fix 473 and break 4, and BU29XGFD's whole `-nn` grid is
     a single table pattern.
   - **Caution [audit]:** 22 of 91 NIL references look wrong; GRASP's link is plausible, e.g.
     Q110276313 Laura Schelbert. A careful human would keep those links and be scored as
     *introducing* errors. Human evaluation against MammoTab NIL needs adjudication.

### Partial person name (surname only)
550 errors.

1. **What a human contributes.** Lookup skill and domain knowledge. Given constituency and
   election, a person can open the constituency's Wikipedia page and read off the member.
2. **Why it helps.** **[shown]** GRASP retrieved the reference in only 32% of these cases. Its
   P39/qualifier SPARQL returned nothing, and it guessed (AXQGXNH1 `Brown` → Robert Brown;
   reference Q687767 Ron Brown).
3. **Could AI do it automatically?** Partly, and headers are the clearest case.
   - **[pilot]** +17.1 points [+4.0, +32.4], robust 15 fixed / 0 broken. In 58YUMDJU, under
     headers 2010–2024, GRASP rose from 2 to 13 of 22.
   - The effect is concentrated in two tables, and 74 of the 108 surname cells stay wrong. That is
     typical where the column has no header (61% of surname errors corpus-wide), or where the header
     is not the election.
   - **[hypothesis]** A retrieval tool over constituency pages, or a better P39 query, could cover
     the rest. The human contribution here is mainly effort, not judgment.
4. **Can VisRevamp repair many cells safely?** **[shown]** Yes, within a table: 345 fixed, 0
   broken. The same surname repeats across a constituency's election columns for the same member.
   Across tables the same surname is a different person.

### Related item at a different granularity
886 errors.

1. **What a human contributes.** The convention choice. Is "Boston College" in a draft table the
   school (Q49118) or its ice-hockey team (Q4947827)? Is "Pittsburgh Steelers" the franchise or the
   1979 season (Q4578823)?
2. **Why it helps.** **[shown]** The reference was retrieved in 48% of these. Both readings are
   valid, so this is a convention to state, not a fact to find.
3. **Could AI do it automatically?** Only if given the convention.
   - **[pilot]** Headers made it worse: −18.2 points [−37.5, +1.9], robust 1 fixed / 7 broken.
     "Program", "Episode" and "Conference" pulled specific items to broader ones: the 1996 Olympics
     instead of its opening ceremony, and the recurring PBA Governors' Cup instead of its 2017
     edition.
   - **[hypothesis]** Few-shot examples from the same table could convey the convention, and that
     is what a teaching example is.
4. **Can VisRevamp repair many cells safely?** **[shown]** Unrestricted copying breaks 881 cells
   and fixes 284, the worst ratio of any category. Within a table it fixes 184 and breaks 2. This
   is the clearest evidence that repair boundaries prevent real damage.

### Same-name item chosen
414 errors.

1. **What a human contributes.** Reading the row. 1827 plus Lewis Cass means Michigan, so Abraham
   Edwards is Q69822608.
2. **Why it helps.** **[shown]** The reference was among GRASP's candidates in 83% of these cases.
3. **Could AI do it automatically?** Probably yes **[hypothesis]**. This is a reasoning failure
   with sufficient context, and a stronger model or a disambiguation pass is the natural fix.
   Headers did not help on the 12 pilot cells (37.5% → 25.0%; too few to conclude). Human value is
   modest.
4. **Can VisRevamp repair many cells safely?** Fairly **[shown]**: same header fixes 225 and
   breaks 11; unrestricted fixes 249 and breaks 85.

### Execution failures
218 errors.

**[shown]** The run ended without any `annotate` call: 158 tool calls were emitted as text, and
60 runs stopped after the model *claimed* it had annotated. A retry, or a check that claims match
`annotate` calls, fixes these automatically. **[pilot]** A plain re-run already fixes many of them:
B was at 50% on these cells, and only 10 of 29 stay wrong in all three runs. **There is no
human-value argument here**, and these should be removed before comparing humans with GRASP.

### Potentially incorrect references
Cross-cutting. **[audit]** 6 of 70 linked-reference errors and 22 of 91 NIL over-links.

A human's contribution may be to *disagree with the benchmark*. That is valuable for a dataset,
but it scores as harm unless references are adjudicated.

## What this supports, and what it does not

**Supported now:**

- **[pilot]** Meaningful errors persist when GRASP gets authentic headers. On the error-heavy
  pilot, 389 of 1,158 cells are wrong in both baselines and with headers.
  - The largest persistent groups are event editions behind a year or code (126), surname-only
    persons (74) and NIL decisions (54).
  - Headers help only where they literally supply the missing fact (an election year, a numeric
    label type), and they hurt granularity choices.
- Across the corpus, 10,011 of 41,276 trace-covered targets are wrong in the published run. About
  40% involve NIL decisions and about 25% event-edition conventions.
- **[shown]** Many fixes are table-scoped. Unrestricted propagation of a correct correction causes
  real damage (2,912 broken cells corpus-wide; 881 from granularity seeds alone). That is direct,
  benchmark-grounded motivation for repair boundaries.
- **[shown]** For the largest category the same mention needs different answers per row. Value
  propagation cannot fix it; only a boundary prevents the damage.

**Not supported yet:**

- How stable the header effect is. H was run once on 280 records, and several effects sit in one
  to three tables; a second headers run, or a larger sample, would settle this.
- That humans resolve them more accurately or cheaply than a stronger agent with targeted tools
  (needs an AI baseline with templates, a NIL check and retries; then a human study).
- That human corrections are "right" where the reference is doubtful (needs adjudication).

**Suggested next steps, in order:**

1. Run a second headers pass (H2) on the same lab setup. Optionally extend the sample with the
   All-Ireland and baseball-season tables (WTDIQMGP, CXWFZJA5, SDQMMGHJ), which test edition codes
   under year headers. Both are free on the lab GPU.
2. Build a stronger-AI baseline aimed at the persistent classes: an edition-template prompt or
   tool, a NIL check, and retries. That shows which persistent errors automation can close before
   claiming them for humans.
3. Design the human study against H, with reviewers who see headers, and exclude execution
   failures. Adjudicate doubtful NIL references before scoring.
4. Prototype a parameterised "edition of this row's year" correction. Edition errors are the
   largest persistent class, and VisRevamp's single-entity boundaries cannot express that fix.
