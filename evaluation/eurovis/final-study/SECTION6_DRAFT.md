# 6 Evaluation (draft)

> **Status, 2026-11-23.** Every number below is measured on the final code and is reproducible from
> `evaluation/eurovis/final-study/`.
>
> - **[BLOCKED] slots.** They need the author-confirmed references (`single-author-references/`; 0 of 227 rows
>   confirmed). They are filled by `single_author.py score` / `simulate` / `plot`. Never fill them from AI suggestions
>   or benchmark labels.
> - **When confirmed.** Replace each slot with the value from `summary/table1_single_author.json` or
>   `summary/oracle_curves_single_author.json`, *including negative results*.

We evaluate Convera along its workflow. Each part tests one contribution:

- whether its evidence-constrained repair produces convention-consistent annotations (6.1, C2);
- whether counterexample-guided refinement turns reviewer feedback into safe reusable corrections (6.2, C3);
- whether the coordinated views expose and govern the consequences of a repair before it is applied (6.3, C1–C3).

We did not run a user study. Section 6.2 is an offline simulation with an idealized oracle, and Section 6.3 reports
researcher-driven walkthroughs.

**Population.** Every case used during development was excluded, so we built a fresh population with the repository's
label-blind builders.

- **Selection.** The builders rank repair opportunities by the inconsistency of the existing annotator, never by gold.
- **Text.** 21 conventions over Reddit EL: 136 occurrences in 121 comments, annotated by ReFinED.
- **Tables.** 13 conventions over MAmmoTab: 257 cells in 60 tables, with verified original headers, annotated by GRASP.
- **Source-level split.** No comment or table seen during development appears in the population.
- **Conventions.** Each instantiates one of three fixed templates (pronoun, noun, table) stating what to link, at which
  granularity, and when to leave an annotation unlinked or unchanged.
- **Run.** Convera ran once (gpt-5.6-sol, 228 model calls, no errors). All results replay from the recorded model and
  Wikidata answers.

**References.** Convention-relative references were adjudicated by the first author, assisted by preliminary
AI-generated suggestions.

- **Text.** All 136 text occurrences.
- **Tables.** A stratified sample of 91 cells: every change, every withholding, and a random 11% of the kept cells.
  Results are weighted by inverse inclusion probability.
- **The author's decision.** Each item has an explicit decision:
  - confirm the suggestion;
  - correct it;
  - or mark it undecidable, with a reason.
- **What counts.** Unconfirmed suggestions were never used as references, and undecidable items are excluded from every
  denominator.
- **Agreement statistics.** None are reported, because there is a single adjudicator.
- **Caveat.** The adjudicator is not independent of the system. We therefore report these references as
  author-adjudicated, not as ground truth.

## 6.1 Semantic Repair Quality

**Conditions.** We compare three conditions on identical occurrences, context and Wikidata snapshot:

- **Existing annotations (B0).**
- **Fixed-target convention (B1).** It deterministically links every in-scope noun to the convention's named general
  concept, and exists only for noun conventions.
- **Convera automatic (B2).** It runs the full pipeline (interpretation, fidelity safeguards, contextual inference over
  verified Wikidata candidates, and planning) with no human feedback. It returns *keep*, *set entity*, *set NIL*,
  *withhold* or *outside scope*.

We report repair precision, error-correction recall, final accuracy, harmful changes and coverage. Text and tables are
reported separately, with 95% cluster-bootstrap intervals over conventions.

**Results (Table 1).**

- **Correctness.** **[BLOCKED: one paragraph from Table 1.]** It should give B2's precision and recall against B0 and
  B1, the harmful changes, and whether automatic repair improves final accuracy for text and for tables.
- **Coverage.** Convera does not resolve everything.
  - It makes an affirmative decision for 58% of text occurrences (79/136, 95% CI [0.50, 0.66]) and 93% of table cells
    (240/257, [0.90, 0.96]).
  - It withholds the rest, each with a typed reason:
    - the referent has no Wikidata item (19 text);
    - applicability is uncertain in context (19 text, 14 table);
    - no verified candidate exists (19 text, 3 table).
  - The fixed-target baseline never abstains. It disagrees with Convera on 45 of 129 noun occurrences.
- **Evidence.** All 96 entity proposals cite quotations that verify against the source, and name a target found in
  the recorded Wikidata facts.

**Failure analysis.** **[BLOCKED: the counts per type, from `failure_analysis_B2`.]** The types are:

- incorrect contextual target, where the reference was among the candidates;
- missing candidate;
- granularity mismatch;
- intent mismatch, where the occurrence lies in a reading kind the fidelity check flagged;
- inappropriate abstention.

Missing candidates are bounded by retrieval: where Convera judged the convention to apply, the benchmark's entity was
among the verified candidates for 81% of text and 71% of table occurrences.

**Benchmark agreement (secondary).** The benchmarks label under their own policies, which differ from our conventions,
so we report agreement with them separately from correctness. Against these labels, automatic repair does not improve
agreement:

- **Tables.** 123 of 257 cells agree with MAmmoTab versus 132 for GRASP. Only 7 of Convera's 54 changes agree, and 16
  change a cell that agreed.
- **Text nouns.** The fixed-target baseline agrees more often than Convera with the sparse Reddit majority (40 vs 37 of
  52).
- **Why.** The disagreements are mostly granularity choices the benchmark draws differently, in both directions:
  *cycle sport* versus the benchmark's item, and a league season versus the league.

## 6.2 Simulated Human-Guided Repair

**Set-up.** We simulate a reviewer with an oracle. It answers one queried text occurrence at a time with its
author-adjudicated reference and reason, and nothing reads an unqueried reference.

- **Shared conditions.** Every condition starts from Convera's automatic result. All receive the same queries, in the
  same 25 random orders, at budgets of 0–60 judgments.
- **The conditions:**
  - **S1 Instance-only correction:** the queried occurrence takes the answer.
  - **S2 Fixed-scope propagation:** the correction also applies to every unreviewed occurrence of the same convention
    carrying the same annotation.
  - **S3 Convera-guided refinement:** the answer becomes a challenge with an expected outcome. Convera diagnoses it,
    asks its refinement agent only for semantic failures, and previews the consequences across the convention.
  - **S3_no_reason:** S3 without the free-text reason.
- **S3's authorization policy (predeclared).** A reusable refinement is authorized only if:
  - it achieves the expected outcome;
  - it contradicts no reviewed occurrence;
  - the first two affected unreviewed occurrences, verified by oracle queries charged to the budget, end correctly.

  Otherwise the occurrence is corrected alone.

**Results.**

- **[BLOCKED: Figure 1, final accuracy versus budget with 95% convention-bootstrap bands.]** Report the ALC per
  condition with paired differences (S3−S1, S3−S2, S3−S3_no_reason), the repair precision of all changes, and the
  harmful propagated changes as counts and %.
- **[BLOCKED: refinement accounting.]** Report the challenges and their diagnosed sources, the number routed to P3, how
  many were executable, how many reached unreviewed occurrences, the rejections by clause, the authorizations, the
  beneficial and harmful extra changes, and the fallbacks to instance correction.
- **If S3 mostly falls back to instance corrections, say so.** Its curve then tracks S1, and the comparison with S2
  shows the price of unguarded propagation.

**A bound known before the run.** Convera answers an expected "no link" with a one-off NIL correction rather than a
reusable refinement. Its refinement agent is therefore reached only for semantic challenges that expect an entity,
which bounds how much reusable refinement can contribute.

## 6.3 Visual Analytics Case Studies and Consequence Verification

**Case A: one convention, different outcomes by context.** The convention: *"children" links to the specific group it
stands for, otherwise the general concept child.*

- **Views 1 and 2.** View 1 lists the population, and View 2 shows each comment in its thread.
- **View 3.** The approved reading separates general uses from particular groups.
- **View 4.** It shows the consequence before anything is applied:
  - 8 general uses already carry the target and stay;
  - 8 particular groups (a reported set of victims, a journalist's children) are withheld, because Wikidata has no item
    for them or their context is uncertain;
  - one unlinked general mention is proposed as *child*.
- **Inspection.** The reviewer can inspect each reason before authorizing (Figure 2b).

**Case B: a reusable repair across tables.** For "Cycling" in the Sport column of three results tables, Convera
proposes one reusable change: 28 of 36 cells move from GRASP's *cycling* and two related items to *cycle sport*.

- **View 2.** It shows the verified header, the neighbouring rows, and the same value in eight other tables.
- **View 4.** Its outcome flow shows the full reach (cycling 24 → repair 28 → cycle sport 36) before authorization
  (Figure 2a).
- **Challenge.** A reviewer states the expected outcome. The preview confirms it is achieved for the challenged cell
  and that nothing else changes.
- **What the case shows, and what it does not.** The benchmark disagrees with all 28 proposals. Whether they are right
  under the convention is a question of correctness, which the interface exposes but does not decide.
  - **[If R2 is confirmed: state the author-adjudicated outcome for the 28 cells, from Table 1's table rows.]**

**Consequence verification.** On the final code, across all 34 cases:

- the API compilation equals the offline replay (34/34);
- the authorized plan equals its preview (34/34, including both NIL proposals);
- previews write nothing (34/34);
- outcomes partition each population;
- opening the inspector rescales View 4 without moving any glyph, and without changing identities, groups, selection
  or encodings;
- a reusable refinement, once authorized, recompiles to exactly its preview.

The last check was run on synthetic data through the real API: the accept path of 6.2's policy. Evidence grounding is
reported in 6.1 (96/96).

**Limitations of the diagnosis.** The walkthroughs exposed one diagnosis defect. When the reviewer's expected entity
already is the proposal, the router reports "the wrong candidate was chosen", although the preview correctly reports
that the expectation is achieved.

Section 7 discusses the remaining limitations (`LIMITATIONS.md`): one text and one table dataset, template conventions,
a single model run, author-adjudicated rather than independent references, an idealized oracle, and no user study.
