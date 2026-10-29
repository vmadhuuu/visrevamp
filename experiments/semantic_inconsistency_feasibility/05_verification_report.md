# 05: Verification report

## Read this first: what "verified" means here

- **No human reviewer took part.** Independent human verification (tier V1) is **pending for every
  case**:
  - Blind packets for two reviewers are ready in `packets/` (213 held-out cases plus 11 dev sanity
    cases).
  - A review form is in `packets/review_form_template.csv`.
- **Two LLM judgements per case are available.** Neither is independent human verification.
  1. **Experimenter review** (`reviews/experimenter_claude.csv`):
     - Written by Claude, the LLM running this study. It built the detectors, so it is **not blind**.
     - It read condensed packets: up to 7 members per case, shortened contexts.
     - Covers 164 cases: all 72 AIDA, 50 MammoTab (the Method C subset), all 40 Tough Tables and
       2 BioDivTab.
  2. **Method C** (`gpt-6-astra` with tools) on 124 cases.
- **One experimenter error was found and corrected.** It was found *because* of Method C.
  - The two held-out BioDivTab cases were first labelled T5 ("month vs year in identical rows").
  - Method C showed the month and year values are in different columns, so the split is
    legitimate.
  - The labels were corrected; the correction is recorded in the review file.
- **No case below is a confirmed error.** "Genuine" means the experimenter review says a genuine
  inconsistency is present (T2 with no coherent policy, T3, T4 or T5).

| Tier | Definition | AIDA | MammoTab | Tough Tables | BioDivTab |
|---|---|---|---|---|---|
| V0 duplicate-record contradiction | A2 found identical context with incompatible answers, and the review confirms it is the same record | 2 (`gold coast`, `st george`) | 1 (`9 de octubre`) | 0 | 0 |
| V1 human-verified | 2 independent reviewers agree | **pending** | **pending** | **pending** | **pending** |
| V2 LLM-concordant (unverified) | Experimenter review and Method C both say genuine | 32 | 5 | n/a (Method C not run) | 0 |
| V3 single-LLM (unverified) | Only one of the two says genuine | 12 | 6 | 1 | 0 |
| Not inconsistent / unsure | — | 26 | 38 | 39 | 2 |

## Per dataset (held-out, reviewed cases)

| | AIDA | MammoTab (10% sample) | Tough Tables | BioDivTab |
|---|---|---|---|---|
| Cases reviewed | 72 | 50 | 40 | 2 |
| Genuine (experimenter) | **40** | 10 | 1 | 0 |
| — T2 convention disagreement | 22 | 5 | 0 | 0 |
| — T3 apparent label error | 16 | 4 | 0 | 0 |
| — T4 KB drift (dated evidence) | **0** | 0 | 0 | 0 |
| — T5 duplicate / augmentation | 2 | 1 | 1 | 0 |
| Legitimate contextual variation (T1) | 24 | 31 | 37 | 2 |
| Underdetermined (T6) | 1 | 9 | 1 | 0 |
| Unsure | 7 | 3 | 3 | 0 |
| Genuine cases whose second-largest answer appears in ≥ 2 independent families | 26 / 40 | 5 / 10 | 0 / 1 | — |
| Median minority-side units in genuine populations | 3 | 27 | — | — |

**Prevalence among heterogeneous populations.** These are the random strata only, with Wilson 95%
intervals.

| Dataset | Genuine in random heterogeneous held-out populations | 95% interval | Heterogeneous held-out populations |
|---|---|---|---|
| AIDA | **7 / 12** | 0.32–0.81 | 412 |
| MammoTab | **0 / 6** | 0.00–0.39 | 37,854 |
| Tough Tables | 1 / 5 | 0.04–0.62 | 1,155 |

- Detector-negative random populations: **0 / 8** genuine (AIDA), 0 / 4 (MammoTab), 0 / 3 (Tough
  Tables).
- Detector-flagged cases: 39 / 59 genuine (AIDA, 0.53–0.77); 10 / 40 (MammoTab, 0.14–0.40);
  1 / 35 (Tough Tables, 0.01–0.15).

**Scale.**
- **AIDA:**
  - The 40 genuine populations have at most **326** minority-side units, against 23,894 held-out
    mentions. This is an upper bound on the units involved in *these* 40, because a minority side
    can include legitimate units.
  - Extrapolating to the ~240 heterogeneous held-out populations implied by 7/12 is very uncertain.
    The sample supports "hundreds of mentions, on the order of 1–5% of mentions": consequential for
    a benchmark whose systems differ by 1–2 points, but not a majority phenomenon.
- **MammoTab:** genuine cases are rarer per population. Some are large: the `MF` and `GK` position
  links span hundreds of tables, though most of their units are consistent.

## What the inconsistencies are (recurring patterns, experimenter review)

**AIDA.** Nine patterns, each spanning ≥ 2 reviewed populations. Every pattern needs a human check.

| Pattern | Type | Populations (held-out) | Example |
|---|---|---|---|
| NIL vs linked for the same use, often the same template | T2 | `des moines`, `dampier`, `panhandle`, `reuters`, `european`, `taibe`, `arabs`, `kurd`, `balkan` | Identical USDA dateline "DES MOINES 1996-12-06": NIL ×2, linked ×2 |
| Country vs national team for the same use | T2 | `australia`, `brazil`, `republic of ireland`, `romania` (+ `armenia`, `azerbaijan`, `wales` unsure) | "RUSSIA AND BRAZIL DRAW" → country; "DUTCH DRAW WITH BRAZIL" → team |
| Club-nationality parentheticals | T2 | `armenia`, `azerbaijan`, `moldova`, `wales` → national team; `romania` → country | "Kotaik Abovyan ( Armenia )" vs "Gloria Bistrita ( Romania )" |
| Disambiguation-page targets | T3 | `gaza`, `palestinian`, `palestinians` | "the West Bank and Gaza" → Gaza disambiguation page ×8, Gaza Strip ×8 |
| Standings/schedules: team vs city, wrong team | T3 | `los angeles`, `vancouver`, `hartford`, `toronto`, `philadelphia`, `central division` | NHL standings "HARTFORD" → Whalers in one copy, AHL Wolf Pack in another; AL Central labelled NL Central |
| Wrong club among homonymous clubs | T3 | `hajduk`, `sutjeska`, `rudar`, `dinamo` | Russian basketball "Dinamo" → FC Dinamo Moscow (football) |
| Anachronistic successor in duplicated results | T5 / T3 | `gold coast`, `st george` | Same 1996 rugby-league result: Chargers in one copy, Titans (founded 2007) in another |
| Venue granularity | T2 | `headingley`, `weston-super-mare` | "At Headingley :" → stadium ×4, suburb ×6 |
| Ethnic group vs region, metonymic capitals | T2 | `kurd`, `kurdish`, `arabs`, `baghdad`, `dhaka`, `algiers` | "Kurdish rebels" → Kurds vs Kurdistan; "Baghdad" (government) → NIL / city / Iraq |

**MammoTab.**
- **Genuine findings are mostly isolated wrong targets:**
  - `LPG` → liquefied natural gas;
  - `Madrid` → Orio;
  - a curler linked to a gymnast;
  - `MF` → forward or defender.
- **Duplicated rows split NIL vs linked** (`9 de Octubre`, a red link in one copy).
- **Two weak conventions:**
  - position abbreviations NIL vs linked;
  - party branch vs federal party (`labor`, `lakas`).
- **The dominant non-error phenomenon is piped links (T6).**
  - Cells such as "Archery", "Swimming" or "Asian Games" link to `<sport> at <event>` pages chosen
    by the surrounding Wikipedia page, which the table does not show.
  - These are neither errors nor resolvable from the dataset; they need the source page, which the
    local 2025 release does not ship.

**Tough Tables.**
- Almost everything flagged is designed ambiguity: homonymous cities and people separated by a
  state or birth-date column, and team vs home-city columns.
- **One genuine case:** two different "Cape Town City F.C." items for the same player row across
  noisy copies.

**BioDivTab.**
- The only 2 held-out heterogeneous populations are legitimate.
- The interesting known cases (`dc-9-30` granularity, the `16s ribosomal rna` QID errors that
  Method C found in the dev sanity run) sit in **one or two original tables**, propagated by
  augmentation. They are not independent evidence of a recurring problem.

## Knowledge-base drift (T4)

- **No held-out case met the T4 evidence bar.** The dated-revision tool was used on every AIDA gold
  title.
- **Phase 2 correction (dev).**
  - Phase 2 attributed the `zairean` failure to "the 2010 redirect the gold reflects".
  - The dated revisions contradict this. On 2010-08-17 `Zairean` redirected to the separate
    article `Zaire` (as it does today), and `Zaire` was its own article (revision of 2010-08-10).
  - So AIDA's gold DRC label for "Zairean" is an annotator convention or inconsistency
    (Method C's dev result: T2, "national adjective NIL vs linked"), **not** KB drift.
  - Phase 2's documents were not edited; this correction is recorded here.
- **Apparent drift that was not drift.** Several gold titles appear "not to exist in 2010" only
  because the current page at that title is a post-2010 redirect (`Kurdish_people`, `Arab_people`,
  `State_of_Palestine`). See 04 for this tool limitation.

## LLM–LLM agreement (not inter-annotator agreement)

| | AIDA (n = 65 with yes/no) | MammoTab (n = 47) |
|---|---|---|
| Genuine yes/no agreement | 0.89, κ = 0.78 | 0.87, κ = 0.59 |
| Category agreement | 0.80, κ = 0.71 | 0.64, κ = 0.30 |
| Method C precision / recall vs experimenter | 0.97 / 0.85 | 0.75 / 0.60 |

- **Most frequent confusion:** the experimenter's T2 vs Method C's T1 (10 cases), i.e. whether a
  split is a convention problem or legitimately contextual.
- **That boundary is exactly the judgement a human adjudicator must settle.** The two LLMs share
  training data and plausibly share blind spots, so this agreement is an upper bound on what human
  verification would show, not a substitute for it.

## Is it recurring or anecdotal?

- **AIDA: recurring.**
  - 26 of 40 genuine populations have both answers supported by ≥ 2 independent documents.
  - Most patterns span ≥ 3 populations.
- **MammoTab: mostly anecdotal or underdetermined.**
  - Genuine cases are isolated wrong targets plus a few weak conventions.
  - The largest heterogeneous mass is piped-link specificity, which is not an error.
- **Tough Tables and BioDivTab: anecdotal.** The ambiguity is designed, or one source table is
  multiplied by augmentation.

## Human adjudication protocol (ready, not run)

1. Two reviewers with entity-linking experience label every packet in `packets/` independently,
   using `review_form_template.csv`.
2. Packets omit detector names, scores, strata and all LLM outputs.
3. Compute Cohen's κ on `inconsistency_present` and on `primary_category`.
4. Resolve disagreements by discussion and record the resolution.
5. Re-run `src/evaluate.py` with `reviews/human_*.csv` added.

**Estimated effort:** ~2–4 minutes per packet, so 8–15 reviewer-hours for 224 packets.
