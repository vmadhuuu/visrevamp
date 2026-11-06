# Factual vs intent-governed entity repair: feasibility assessment

**Bottom line:** there is enough evidence to *pursue* visual governance of annotation conventions
as the VIS direction, but not yet to *claim* it.
- About half the AI's errors in the held-out populations are disagreements about which defensible
  target a convention prefers, not factual mistakes.
- Once a convention is stated, retrieval largely stops being the obstacle: Los Angeles goes from
  0/18 to 17/18 with a context-only search.
- The deciding unknown is whether a strong agent picks the conventional target *without* being told.
  The pilot in [pilot.md](pilot.md) answers that for about $5–15, and needs approval.

## Method (no paid calls; gold used only to characterise errors, never as an agent input)

- **Populations:** the 32 held-out populations of the DSV evaluation, unchanged: 24 MAmmoTab and
  8 Reddit EL, 515 gold-labelled mentions.
- **Errors:** 162 mentions whose AI link is not in gold.
- **Data:** free Wikidata reads, cached in this folder. The app's label store was not touched.
- **Code:** `audit.py`, `classify.py` and `la_case.py`. Outputs: `outputs/clusters.md`,
  `outputs/classes.md` and `outputs/la_case.md`.

**What a context-only search may use:** only what the reviewer sees:
- the surface;
- the surface plus its column header;
- a year in the row plus the surface plus "season".

Each error was classified by explicit rules over Wikidata types and relations; the full cluster
list is in `outputs/clusters.md`.

## Results: which cases are which

| Class | Errors | Found by a context-only search | What it is |
|---|---|---|---|
| **A, factual: target already a candidate** | 34 | 34 | ranking or NIL-threshold errors: NIL for "Pakistan", "Paris"; the wrong Armagh constituency |
| **A, factual: missing retrieval** | 34 + 6 | 6 | mostly politicians absent from the candidates (Sinclair, Johnson, Buckingham); a plain name search rarely finds them |
| **B, convention: club/league vs season** | 32 | 32 | "Chicago Cubs" vs "2016 Chicago Cubs season" in per-year tables. In the J2 League cells it runs the *other* way: gold is the league, the AI picked a season |
| **B, convention: sport vs "at the Games"** | 46 | 0 | "athletics" vs "athletics at the 2010 Asian Games". The edition is usually *not* in the table: MAmmoTab keeps no page title and captions are empty |
| **B, convention: metonymy** | 6 | 4 | country vs national team (Reddit); a state name for the race held there |
| **B, convention: office vs holder; umbrella vs sport team** | 3 | 1 | "the Pope" → the office; "Golden Gophers" → men's ice hockey |
| noise | 1 | 0 | gold is a disambiguation page |

- **Overall:** 74 factual, 87 convention-governed, 1 noise.
- **Convention cases are concentrated:** 74 of the 87 sit in two kinds of table: MLB per-year
  results (28) and Games participation (46). All 87 fall in 11 of the 32 populations.
- **Text:** the Reddit arm contributes 12 errors (5 convention, 6 factual, 1 noise); it is small.

**Where the convention evidence is strongest:**
1. **Two expert annotations resolve the same phenomenon oppositely.**
   - In sports contexts, AIDA and CleanCoNLL link country names to the **national team**: in the
     England case, 25 mentions to the cricket, football or rugby team.
   - Reddit EL's annotators link "Brazil" in a football discussion to the **country**.
   - One AIDA "England" mention changed from country to national team between AIDA and CleanCoNLL.
   - This is a policy difference between datasets, not a fact either annotator could look up.
2. **The specificity direction is not uniform.**
   - Per-year MLB cells link seasons, while J2 League cells link the league over its seasons.
   - So no single rule such as "be maximally specific" reproduces the annotation; the choice is
     scoped to a kind of table.

**Where the classification is weakest:**
- **Club vs season may be factual precision.** One can argue the cell "Los Angeles" in the 2004
  row *is* the 2004 Dodgers, so the season is simply the more precise referent. If an agent picks
  seasons unprompted, those 32 cases move to the factual side. That is precisely what the pilot's
  agent-alone arm tests.
- **"Event" cases mix convention with missing source context.** The Games edition usually lives in
  the page title, which MAmmoTab dropped. No agent, and no human reading only the table, can
  recover it. That is a source-context gap, not only intent.
- **The rules are mine.** Each cluster was read, but not every mention individually.

## The Los Angeles case (missing retrieval vs club-or-season convention)

- **Gold, verified on Wikidata, is the season entity in every NL West and AL West cell.**
  - For example, Q4267103 is "1995 Los Angeles Dodgers season" (an MLB season), and its *season of
    club* (P5138) is the Dodgers, exactly GRASP's link. Gold and GRASP name the same club at
    different granularity.
  - All 192 target cells of the source table are seasons.
- **Retrieval was the immediate failure.**
  - The KG-cache candidates contain no season at all, so neither GRASP, DSV nor any of DSV's
    answers could reach the target.
- **Retrieval is solvable from visible context.** The agent-side procedure, using no gold:
  1. Search "<row year> <cell> season".
  2. Keep MLB seasons.
  3. Choose the club by the column's league: NL West → the club whose league claim is the
     National League.

  It picks 17/18 correctly, with 1 abstention and 0 wrong. GRASP gets 0/18.
- **What remains is the convention.** Nothing in the table says "link the season article rather
  than the club"; both are true descriptions of the cell. One stated rule (one human action) turns
  0/18 into 17/18.
- **Verdict:** the NL West question is *retrieval* (automatable) plus *convention* (one policy
  decision). It is not a per-cell human verification task, which is why DSV's keep/except answers
  could not help.

## Is visual governance of annotation conventions a viable VIS contribution?

**For:**
- Convention disagreements are a large share of the residual errors (87 of 162).
- They cluster by kind of table, so one decision can move many cells.
- They demonstrably differ between datasets (AIDA vs Reddit), and in direction between kinds of
  table (seasons vs leagues).
- The human contribution is a *scoped policy*:
  - what to link;
  - for which kind of table or context;
  - with which exceptions;
  - with a preview of its consequences across the corpus.

  This is a governance and visualization problem that the existing planner (scoped decisions,
  exceptions, conflicts, preview) already partly supports.

**Against, or still unproven:**
- **A strong agent may pick the conventional target unprompted**, at least for seasons. If so, the
  human role shrinks to the genuinely ambiguous conventions (metonymy, league vs season), and those
  are fewer.
- **The Games-edition cases need missing source context, not intent.**
- **Text evidence is thin:** 12 Reddit errors.
- **No real annotator or dataset owner has stated, inspected or applied a convention.**

**Recommendation:**
1. Run the diagnostic pilot, about $5–7 for the first agent-alone pass on Opus 5.5, with a hard cap
   of $150.
2. Pursue the convention-governance framing only if the agent alone stays ≤ 40% on the convention
   cases while ≥ 70% on factual ones, and the stated convention lifts it by ≥ 30 points.
3. If so, the minimal VIS study is dataset owners or annotators stating and scoping 3–4 conventions
   (club/season, country/team, sport/event, office/holder), with consequence previews across
   tables. Measure decisions per repaired cell, over-application (the J2 case) and agreement
   between owners.
