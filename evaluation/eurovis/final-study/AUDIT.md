# Phase A: audit of the evaluation evidence before the final study

Written 2026-11-21, before any final-study inference. It is based on:

- `../protocol.json`, `../AUDIT.md`, `../README.md`;
- `../revision1/{PLAN,RESULTS,README}.md`, `../revision1/protocol.json`;
- `../final-corrections/REPORT.md`;
- the builders under `backend/scripts/`.

The earlier packages were read, not changed.

## 1. Lineage of every case used before

| Case set | First use | Later use | Status in the final study |
|---|---|---|---|
| Reddit *he, money, people, country*; BioDivTab *actinobacteria* | Built and tuned P2/P3 (decisions 279–290, 304) | Development replay in both evaluations | **Development** |
| First evaluation's held-out cases: 11 Reddit (*game, him, history, it, life, love, man, movie, they, women, years*) and 3 MAmmoTab (*liberal, netherlands, los-angeles*) | Held-out in the first evaluation | **Used to diagnose F1–F5 and to build Revision 1** | **Development**: they no longer count as held-out |
| Revision 1's new held-out cases: Reddit *president, his, day, kids, evidence, video*; MAmmoTab *armagh, lincoln, fargo* | Held-out in Revision 1 (measured once) | Inspected afterwards: Revision 1 failure analysis, layout measurement (*president, armagh*), and the final-corrections planner trace over all 23 cases | **Development**: inspected after measurement, so not new evidence |
| Earlier gold-selected Reddit and MSNBC builds (*administration, american(s), film, germany, guns, investigation, president, russian, trump*; *msnbc-lsu, …*) | Selected **with** gold (removed by decisions 268/302; still in git history) | — | **Excluded** (rule R2) |
| AIDA stress tests (*england*, …) | Hand-picked development fixtures with reviewer-visible references | Unit tests | Not evaluation data |

**Consequence.** None of the 28 earlier cases counts as held-out evidence in this study. The final study uses 34 new
conventions, taken from the builders' label-blind rankings after the used ranks (`case_selection.json`). None of them is
referenced anywhere in the repository's tests, documents, recordings or git history (checked by grep before selection).
No comment or table used in an earlier case reappears (source-level split).

## 2. Baselines under repair

| Medium | Baseline | Provenance | Notes |
|---|---|---|---|
| Reddit EL | ReFinED `aida_model` (Wikipedia entity set), local inference | `data/external/reddit_el/predictions.jsonl` (sha `cc6c711c67894efe`) | Links only the dataset's mention spans. The spans are the union of 3 annotators' spans, so the population is conditioned on human span judgments. |
| MAmmoTab | GRASP's published SemTab 2025 R1 submission (AD Freiburg) | `data/mammotab25/external_baselines/adfr_grasp_published/predictions.parquet` | Every cell of the selected values is linked. |
| BioDivTab | A stored `gpt-5.6-terra` CEA run | dev database, 52 cells | All 52 cells belong to the development case. No held-out BioDivTab population exists without a new baseline run. |
| ToughTables, WikidataTables 2024 | **none** | — | Coordinate-only targets, no stored predictions (decision 64) |

## 3. Candidate sources, Wikidata snapshots and source context

- **Candidates.**
  - Text: ReFinED's top-k (named by QID from the local label store), the baseline link, entities the reading names, and
    live Wikidata searches from P2a's label-free hints.
  - Tables: the label-blind KG candidate cache keyed by the cell text, and the same live searches.
  - No benchmark label enters retrieval: `tests/test_gold_isolation.py`, and every inference process asserts that
    `app.evaluation.reference_gold` is never imported.
- **Snapshots.** Live Wikidata (`wbgetentities`, `wbsearchentities`, SPARQL) is recorded per case during the single run,
  with `retrieved_at`, into `recordings/kg/`. Every number is recomputed from these recordings.
- **Source context.**
  - Reddit occurrences carry their comment window, thread title, subreddit and thread id. The reviewer sheets show the
    whole comment.
  - MAmmoTab cells carry the table's **verified** original headers (`real_data/source_headers.py`; an unverified header
    is left empty), caption and rows.

## 4. References and their policies

| Reference | Policy | Convention-relative? | Use in this study |
|---|---|---|---|
| Reddit EL 2-of-3 majority | Annotators linked what they judged an entity mention to its Wikipedia article. Sparse for pronouns and generic nouns. | **No** | Secondary "benchmark agreement" only, post hoc |
| MAmmoTab CEA ground truth | The cell's denoted entity, often finer than the convention asks (a season, a state party branch) | **Partly** | Secondary benchmark agreement and candidate recall@k, post hoc |
| **Independent human references (new)** | Two reviewers who did not build the system, blind to every system output and to the benchmark, judging under the printed convention | **Yes** | Table 1 and the 6.2 oracle. **Not yet collected** (`references/`) |

**Existing package** (`../final-corrections/adjudication-package/`): its sheets are blank.

| Sheet | Reviewer A | Reviewer B |
|---|---|---|
| S1 (155 referents) | 0 filled | 0 filled |
| S2 (48 X/Y comparisons) | 0 filled | 0 filled |
| S3 (2 NIL items) | 0 filled | 0 filled |
| S4 (6 refinement scenarios) | 0 filled | 0 filled |
| S5 (140 intent statements) | 0 filled | 0 filled |
| S6 (16 failure sources) | 0 filled | 0 filled |

The sheets were checked read-only; the package's own scorer was not run, because it writes into that package. Every result
that depends on them stays **pending**.

## 5. Licensing and provider restrictions

- **Sent to the provider:** only Reddit EL (CC BY 4.0) and MAmmoTab (CC BY-SA). Their manifests allow provider
  inference, and `provider_policy` is asserted per case.
- **Never sent:** AIDA CoNLL-YAGO (Reuters) and MSNBC (copyrighted) text.
- **Not used:** Mewsli-9. Its text is CC BY 2.5, but its manifest states no provider policy, so the code treats it as
  restricted. Authorizing it is the project's decision, and it was not taken.
- **P3:** refuses restricted datasets with a 503 (decision 289; tested again in the final corrections).

## 6. Current operational state of P3 (what the oracle simulation must not assume)

1. **No "no link" refinement.**
   - A P3 refinement can exclude an occurrence from the convention (*outside_scope*), which keeps its current link.
   - It cannot express "carries no link" unless the convention's own unlink clause covers it (Revision 1, F13).
   - Since decision 309, the expectation check reports such a refinement as **incomplete**, and a one-off NIL correction
     is offered instead.
2. **When P3 is called.** Only for semantic-applicability diagnoses. Diagnosis depends on the occurrence's trace:
   - an occurrence P2a marked *uncertain* routes to *withhold*;
   - an expected entity missing from the candidates routes to *retrieval*.
3. **Generalization record.**
   - Revision 1 had 3 P3 calls, with no successful generalization beyond the challenged occurrence.
   - CS-B's *love* refinement reached 7 uninspected occurrences.
   - No-generalization answers have never been evaluated.
4. **Untested input.** P3 with a stated expected outcome (`reviewer_expected_outcome`) exists in the code (decision 309)
   but has never been run against the model.

## 7. What this audit implies for the final study

- **Population.** It must be new: 34 conventions, 393 occurrences, from label-blind ranks after the used ones, with
  source-level splits. Two consequences:
  - Text is small (136 occurrences in 21 conventions), because Reddit EL's surfaces are small and many of its comments
    were already used.
  - Tables are MAmmoTab only (257 cells in 13 conventions).
- **6.1 Table 1** needs the new independent references (`references/`). Until then, only these can be measured:
  - reference-independent quantities (coverage, abstention, grounding, B1/B2 disagreement);
  - secondary benchmark agreement.
- **6.2 learning curves** need fully adjudicated text references. Until they exist, the simulation reports **BLOCKED**,
  and no benchmark label is substituted.
- **Generalization beyond MAmmoTab is not supported** for tables. The table claim is restricted accordingly.
