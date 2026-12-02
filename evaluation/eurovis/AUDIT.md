# Pre-experiment audit (what can be measured)

Written 2026-11-20, before the measured run. It covers the uncommitted working tree on branch `v2`
(base `2edf737`). At that point the backend had 625 tests passing and `ruff` reported nothing.
`protocol.json` freezes every choice described here.

## 1 · Datasets

| Dataset | Medium | Baseline under repair | Spans | Cases (occurrences) | Withheld gold | Provider inference | Can A vs B be compared? |
|---|---|---|---|---|---|---|---|
| Reddit EL (Botzer et al.; CC BY 4.0) | text | ReFinED (aida_model, local) | union of the 3 annotators' spans | 15 (299). 4 are development cases; 11 are held out (155) | 2-of-3 majority, plus the panel | allowed | **Yes**, on the 11 held-out cases |
| MAmmoTab (SemTab 2025 R1; CC BY-SA) | table | GRASP's published submission | the cells | 3 (160) | CEA ground truth | allowed | **Yes**. Los Angeles is flagged: it was earlier a deterministic test fixture |
| BioDivTab R3 (CC BY 4.0) | table | stored gpt-5.6-terra CEA run | the cells | 1 (52) | CEA ground truth | allowed | **No held-out case**: the only case is a development fixture |
| AIDA CoNLL-YAGO dev (Reuters, licensed) | text | ReFinED | AIDA spans | 15 (281) | AIDA + CleanCoNLL | **forbidden** | **No**: only A runs, and P1 sees the convention words and field names only |
| MSNBC (copyrighted) | text | ReFinED | gold spans | 5 (27) | MSNBC gold | **forbidden** | **No** (same as AIDA) |
| Mewsli-9 EN WikiNews (CC BY 2.5 text) | text | ReFinED | the authors' links | 15 (283) | Mewsli links | **no policy in the manifest → treated as restricted** | **No**, unless the project authorizes it (a manifest decision, not taken here) |
| WikiHow-Wikidata | — | — | — | not integrated | — | — | **No** |
| Tough Tables | table | no baseline run | — | not integrated | — | — | **No** (decision 264) |

The annotation policy of each benchmark differs from the conventions used in this evaluation:

- **Reddit EL.** Annotators linked whatever they judged an entity mention to its Wikipedia article.
- **MAmmoTab and BioDivTab.** Each cell links to the entity it denotes.
- **Mewsli-9.** The links are the WikiNews authors' own.

## 2 · Integrity findings

1. **Gold in review items and priority scores: no leak found.**
   - View 1 selects cases with a fixed, label-blind rule (decisions 268, 302, 303). For MAmmoTab the rule is
     GRASP's inconsistency across tables; for BioDivTab it is a value linked in ≥ 2 columns or tables.
   - `tests/test_gold_isolation.py` scans every module under `app/` outside `app/evaluation`, and the review
     fixtures hold no gold.
   - The "worth a look" review suggestions (decision 297) read only plan data.
2. **The spans are not label-blind.**
   - **Reddit.** Every occurrence exists because at least one annotator marked that span as an entity mention.
     The population is therefore conditioned on annotator judgment: linking with given spans.
   - **Reddit "he".** A span-alignment defect puts "he" inside "the", "where" and "when" (decision 287). The same
     defect may affect the pronoun cases. It is reported, not repaired.
3. **Gold is not used in retrieval or in building conventions.**
   - Candidates come from ReFinED's top-k, the baseline link, what the reading names, and Wikidata searches from
     P2a's label-free hints.
   - The conventions in this evaluation come from two fixed templates, written without opening gold.
4. **Development and evaluation are kept apart.**
   - Reddit he, money, people and country, and BioDivTab Actinobacteria, were used to build and tune P2 and P3
     (decisions 279–290, 304). The earlier "22 of 24 match gold" claim was withdrawn (decision 287).
   - These cases are reported only as a development replay and are never pooled with held-out results.
5. **Baselines and snapshots are matched.**
   - A and B share the same reading, which was produced once and frozen.
   - They share the same Wikidata snapshot, recorded during the run and replayed for every score.
   - They share the same source contexts.
   - Earlier recordings (tests/fixtures) are used only for the development replay.
6. **Gold coverage is incomplete.**
   - Reddit's majority reference labels only part of the spans ("he": 3 of 42). For pronouns and generic nouns,
     agreement with it is not accuracy.
   - Gold coverage is computed only after inference and after the 6.2 counterexamples are chosen.
7. **Model variance can look like a counterexample effect.**
   - Identical P2 inputs flip 7–9 of 58 applicability judgments (decision 288).
   - The variance is measured here by a second P2 run on every held-out case.
   - Refinements that only add requirements reuse the pinned judgments (decision 288), so the effect P3 claims
     can be attributed to it.
8. **Licensing.**
   - AIDA and MSNBC text never reaches the provider. Mewsli-9 is not authorized in its manifest.
   - P3 refuses restricted datasets with a 503 (decision 289).
9. **No step applies repairs to the corpus.**
   - The planner previews, records versioned decisions and authorizes interpretations. No endpoint writes repaired
     labels back into a dataset or exports one.
   - "Repairs" in this evaluation are therefore planned repairs of an authorized proposal.
10. **Nothing is seeded.**
    - The provider exposes no seed, so every model answer is recorded by dependency key and replayed.
    - No live answer enters a matched A/B comparison: the comparison reads only the recordings.
11. **Gold for 6.1 is only valid on part of the data.**
    - Gold-based precision and recall are valid only for the tables (CEA policy = the table convention).
    - For Reddit they are reported as agreement with a sparse majority reference.
    - Correctness that needs human judgment goes into a blinded packet for independent reviewers
      (`adjudication/`). The authors' assistant does not fill it in.

## 3 · Experiments run as a result (the smallest set that addresses 6.1–6.4)

- **6.1.** 14 held-out cases. Each runs one intent + P1 reading, then A, then B (run 1), then B (run 2, for variance only).
  The 4 development cases are only replayed.
- **6.2.** At most 6 predeclared counterexample scenarios, drawn from the run-1 B outputs before any gold is read.
  Each is compared with an exact exception, the deterministic suggestions and P3, then authorized and recompiled.
- **6.3.**
  - Offline replay determinism, run twice and across processes.
  - The existing backend, frontend and e2e suites, mapped to each reliability requirement.
  - Runtime and tokens per stage, taken from the metered run.
- **6.4.**
  - The existing recorded walkthroughs.
  - At most one new recorded walkthrough, on a held-out table case.
  - Every one is labelled a researcher-driven walkthrough.
