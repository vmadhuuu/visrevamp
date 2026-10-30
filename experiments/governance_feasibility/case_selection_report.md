# Governance case selection: AIDA/CleanCoNLL, WNED-CWEB, WNED-WIKI, S2abEL

**Scope.** Free, offline analysis.
- **Nothing was changed:** frontend, planner, HarmonyGNN, the View 4 consequence overlay and all
  tests stay as they are.
- **MAmmoTab25 development is paused:** no paid or headerless experiment was run (§4).
- **Code:** `src/gf_cases.py`.
- **Outputs:**
  - `outputs/cases_dev.json` / `outputs/cases_pooled.json`;
  - `outputs/cases_<mode>_<dataset>.csv`;
  - logs.

## Recommendation

**Primary dataset: AIDA CoNLL-YAGO with CleanCoNLL as a competing reference.** It is the only
candidate with all five properties:
- **two expert references**, so contested authority is real and measurable;
- **a strong linker** (ReFinED);
- **a label-free context structure that separates competing interpretations:** the newswire desk,
  taken from headline prefixes;
- **repeated surfaces across many documents;**
- **consequences that matter downstream:** national-team vs country, edition vs series, NIL vs
  linked.

**Case-study populations** (sizes are dev+test; train sizes in §3):

| | Population | Governance question | Why it suits petal A/B |
|---|---|---|---|
| 1 | **"World Cup"** (77 mentions, 41 documents, 4 desks) | Two policies in one population. **Soccer:** edition vs series, i.e. *1998 FIFA World Cup* vs *FIFA World Cup*; both references are themselves mixed (25 vs 12). **Winter sports:** AIDA NIL ×17 vs a specific ski, biathlon or bobsleigh World Cup; CleanCoNLL links 8 more; ReFinED links nearly all | Desks separate the two *kinds* of question; A/B (AIDA vs CleanCoNLL or ReFinED) differs in 2–3 of 4 desks; nine interpretations |
| 2 | **"England"** (58; train 144, 68 documents, 9 desks) | Sports metonymy as a *multi-target* decision: in cricket, rugby and soccer reports, England → that sport's national team, with country uses inside sports reports as exceptions; CleanCoNLL differs in soccer and squash | Desk petals predict the working label far better than the population does (purity 0.36 → 0.74); exceptions show as minority glyphs inside a petal |
| 3 | **"Turkey"** (19; train 30, all NIL in AIDA) or **"OSCE"** (11, the existing fixture) | Reference authority / KB-snapshot NIL policy: AIDA NIL vs CleanCoNLL and ReFinED linking | Turkey: A/B differences fall wholly in the news and basketball desks, not in soccer (η² 0.63–1.0). OSCE: differences stay inside documents, which shows the field's limits honestly |

- **"Washington"** (30; train 48) is the best **control**: the references agree, and ReFinED's
  errors sit in the ice-hockey and NBA desks. It is an ordinary correction, scoped by context.
- **"Wall Street"** stays as the tutorial case.

**Do not use as primary:**
- **WNED-CWEB:** automatic reference, no desk structure, about one or two mentions per page, and
  licensed ClueWeb text.
- **WNED-WIKI:** about one mention per article, so petals carry nothing.
- **S2abEL:** about one cell per table and no strong linker.

CWEB's "Florida", "New York" and "American" are good *secondary* examples of repairing an
automatic reference.

## 1. Method and safeguards

**Interpretations, not truth.** Every label is an *interpretation* from a named source:
- **AIDA:** AIDA (the working annotation), CleanCoNLL, ReFinED and the prior linker;
- **CWEB and WNED-WIKI:** the reference (the working annotation, i.e. what would be repaired),
  ReFinED and the prior linker;
- **S2abEL:** the reference and the prior linker.

No label is treated as correct.

**Grouping is label-free.**
- **Document petals:** the bridge's current grouping.
- **AIDA desk petals:** a headline prefix before a dash that recurs in at least 5 documents, such
  as "SOCCER", "CRICKET" or "ALPINE SKIING"; anything else is "NEWS".
- **S2abEL:** table, or column header.

**Candidate decisions are label-free in construction:** "adopt source X for this text". The
realistic pairs are:
- AIDA vs CleanCoNLL, AIDA vs ReFinED, and CleanCoNLL vs ReFinED;
- reference vs ReFinED (prior linker for S2abEL).

The references are the competing *authorities* being governed. Evaluating any decision needs an
independent adjudication, not either reference.

**Measures.**
- **Petal purity:** the share of mentions carrying their petal's most common working label,
  compared with one petal for the whole population. It asks: do petals separate interpretations?
- **Chance-corrected η²** of the A≠B indicator over petals, where 0 means differences are spread
  as randomly as the petal sizes allow. It asks: do A/B differences cluster by context?

  Uncorrected η² is trivially 1 when petals hold single mentions; the first pass showed that, and
  it was corrected.

**Splits.**
- **Dev-only mode** keeps test untouched.
- **Pooled dev+test mode** finds larger populations. Any population chosen from it **must be
  excluded from later quantitative test evaluation.**
- The cleaner route is AIDA train (§3).

## 2. What each dataset offers

| | AIDA (+CleanCoNLL) | WNED-CWEB | WNED-WIKI | S2abEL |
|---|---|---|---|---|
| Populations ≥10 mentions over ≥3 containers: dev / dev+test | 18 / 37 | 6 / 43 | 1 / 8 | 2 / 9 |
| Median mentions per document petal (dev+test) | 1.5 | 1.0 | 1.0 | 1.0 |
| Coarser label-free context class | **desk (works)** | none | none | column header |
| Purity gain from the coarse class (median over populations) | +0.17 (England +0.38, Chicago +0.34) | — | — | +0.16 |
| Two independent references | **yes** | no (automatic FACC1) | no (hyperlinks) | no |
| Strong linker | ReFinED | ReFinED (AIDA model) | ReFinED (AIDA model) | none |
| Text licensing | Reuters (private only) | ClueWeb (private only) | Wikipedia (CC BY-SA) | PwC tables (open) |

**Purity gains from *document* petals mislead.** They look high everywhere (+0.25 to +0.44), but a
single-mention petal is trivially pure. Only AIDA has a coarser label-free context that is both
populated and predictive.

**Where the A/B differences fall** (dev+test):

| Population | Pair | Differ | Desks with a difference / desks | η² desk | η² document |
|---|---|---|---|---|---|
| World Cup | AIDA / CleanCoNLL | 8 | 2 / 4 | 0.16 | 0.36 |
| World Cup | AIDA / ReFinED | 25 | 3 / 4 | 0.05 | 0.00 |
| England | AIDA / ReFinED | 7 | 3 / 6 | 0.07 | 0.45 |
| Turkey | AIDA / CleanCoNLL | 9 | 2 / 3 | **0.63** | 1.00 |
| Washington | AIDA / ReFinED | 10 | 3 / 3 | 0.36 | 0.66 |
| OSCE | AIDA / CleanCoNLL | 8 | 1 / 1 | 0.00 | 0.00 |
| Wall Street | AIDA / ReFinED | 9 | 1 / 1 | 0.00 | 0.65 |

## 3. Can these cases support the petal A/B comparison without gold?

**Yes for AIDA, with one change of grouping, and with an honest qualification.**

- **Grouping and decisions need no gold.**
  - Desks come from headlines.
  - Decisions are "adopt CleanCoNLL / ReFinED", NIL policies, or desk-scoped explicit labels whose
    candidate targets are ReFinED's proposals.
  - None uses a label as truth. The overlay's positions already take no label as input (decision
    223).
- **Desks separate interpretations well:**
  - World Cup: soccer is edition or series; the winter-sports desks are discipline World Cups or
    NIL.
  - England: cricket, rugby and soccer reports each map to their own national team; news and golf
    to the country.
  - Washington: the city in news, the Wizards, Capitals and MaliVai Washington in their desks.
- **A/B differences cluster by desk only in some cases.**
  - Turkey and Washington: yes.
  - World Cup and England: weakly. Their differences are minorities *inside* two or three desks,
    which the petal view shows as within-petal exceptions rather than whole petals flipping.
  - OSCE and Wall Street: no; they are single-desk. A sorted table does as well there.

  The field's distinctive value is therefore **"where in context, and against what majority"**,
  not "which petal flips". That is still a testable claim against a grouped table.
- **Document petals are too small:** a median of 1–2 mentions. The current bridge (one petal per
  document) would draw 25–41 tiny petals for World Cup or England. **The evaluation needs desk
  petals.** That is a backend bridge or grouping-key change, deliberately not made at this stage.
- **The best populations need test mentions** (World Cup's winter-sports dispute is all test). The
  planner fixtures are dev-only by test. Two clean options:
  1. **AIDA train (recommended).** Same populations, larger:

     | Population | Train mentions | Documents | Desks |
     |---|---|---|---|
     | England | 144 | 68 | 9 |
     | New York | 139 | 84 | 4 |
     | Australia | 134 | 53 | 10 |
     | Chicago | 91 | 52 | 3 |
     | Washington | 48 | 35 | 3 |
     | Turkey | 30 (all NIL in AIDA) | 15 | 3 |
     | World Cup | 28 | 18 | 5 |

     The train side needs, all free:
     - the CleanCoNLL train annotations (same commit; not yet downloaded);
     - alignment;
     - a local ReFinED run.

     Test then stays untouched.
  2. **dev+test populations,** with those populations excluded from any quantitative evaluation.

## 4. MAmmoTab25: restoring headers and source context (feasibility only)

**Headers: available locally, cheap.**
- All **870 / 870** SemTab challenge tables exist under the **same table id** in the locally
  ingested full MammoTab 25 corpus (`backend/data/mammotab25/{tables,columns,rows}`).
- **786** have the same shape and real headers.
- **61** have captions.
- Restoring headers is a join by id. It must read only `tables` / `columns` / `rows`, never
  `ground_truth/`, which holds the same gold.

**The challenge cells were perturbed.**
- Only 85% of challenge rows appear verbatim in their full-corpus table.
- 395 tables match at ≥95% of rows; 190 at <50%.
- Some challenge rows even carry entity-label text (for example "Australian Labor Party (Western
  Australian Branch)" as a cell). Restored context must be aligned row by row, not assumed.

**Headers do not settle the Labor / Liberal cases.**
- Restored headers read, for example, "Electorate · Held by · Labor candidate" or "Electoral
  district · Name · Party".
- Only the three WA tables have region captions ("Members for South West Region").
- The *jurisdiction*, i.e. the state or the federal-vs-provincial election, lives in the Wikipedia
  page title and section, which are not local.

**Source-page context exists upstream but was not ingested.**
- Each MammoTab 25 table JSON has an `external_context` field.
- `backend/app/datasets/mammotab.py` deliberately stops reading at that field, and the raw archive
  is no longer on disk.
- The release is Zenodo 16562700: `mammotab_full.zip`, **14.6 GB**, AGPL-3.0, with "contextual
  information packed in JSON side-cars". That is more than the free disk space, so extracting the
  870 tables would need ranged or streamed reads of the zip.
- Its schema is not documented publicly; only the ingestion code shows the field exists.

**Validity risks.**
- Page context may include hyperlink targets, which is how the gold was made. It would have to be
  stripped of links before use.
- GRASP's published predictions were made *without* headers, so any comparison with GRASP on
  restored context is no longer like-for-like.

**Estimate.**
- Headers: hours.
- Page context: a day or two, plus disk space and a link-stripping audit.
- A rerun: not started, as asked.

## 5. Next steps (no frontend change, no paid calls)

1. **Build the AIDA train-side resources:**
   - download the CleanCoNLL train annotations (pinned commit);
   - extend the alignment;
   - run ReFinED locally on train.
   Then rebuild World Cup, England and Turkey as planner fixtures from **train**.
2. **Add the desk as the bridge's grouping key** for those cases (backend, region bridge). The
   overlay then draws desk petals with no frontend change.
3. **Prepare adjudication** for the three populations: two reviewers, κ reported, on the
   AIDA/CleanCoNLL/ReFinED disagreements. Without it, no decision can be called better.
4. **Design the comparison task** against a grouped, sorted consequence table:
   - "where do A and B differ, and against what majority";
   - "which mentions are exceptions to this desk's decision".

Sources consulted for §4:
- [MammoTab 25 on Zenodo](https://zenodo.org/records/16562700)
- [MammoTab 22 on Zenodo](https://zenodo.org/records/7014472)
- [MammoTab docs](https://unimib-datai.github.io/mammotab-docs)
