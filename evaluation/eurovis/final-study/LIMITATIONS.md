# Limitations of the final study

## References (amendment SA-1)

- **Not independent ground truth.** Convention-relative references come from **one adjudicator, the first author**,
  assisted by preliminary AI suggestions. This departs from the frozen protocol, which required two independent,
  blinded reviewers.
  - **Not blind.** The adjudicator built the system and has seen its outputs, including the cycling proposal of case
    study B. Agreement between the references and Convera may be inflated.
  - **No agreement measure.** No inter-annotator agreement can be reported.
- **Anchoring.** The AI suggestions anchor the author.
  - **Text.** They decide only general-concept readings: all 68 AI text QIDs are the convention's general concept, and
    every specific referent is left open.
  - **Cycling.** For the 28 cycling cells they coincide with Convera's proposal.
  - The author's own answers for the open rows therefore decide most of the contrast between conditions.
- **Blocked.** At the time of writing **0 of 227** rows are author-confirmed. Until the author confirms them, these are
  **blocked**:
  - Table 1's correctness, harm and failure analysis;
  - the 6.2 curves;
  - Figure 1.

  Neither AI suggestions nor benchmark labels are substituted.
- **Undecidable items.** They are excluded from denominators, which shifts each measure toward items the adjudicator
  could decide. Their number is reported with each result.
- **Earlier packets.** The earlier adjudication packets (S1–S6) are still blank, so every earlier convention-relative
  claim remains pending.

## Population

- **Small text population.**
  - Text has 136 occurrences in 21 conventions (20 nouns, 1 pronoun) from one dataset, Reddit EL.
  - Its surfaces are small populations: 3–17 occurrences each, a median of about 5.
  - Its comments are heavily reused by the 28 earlier cases, because Reddit EL has few threads.
  - The thread-disjoint subset has 83 occurrences.
  - Pronouns are barely represented. *we* was dropped by the source-level split, and only *she* remains.
- **Tables from one benchmark.** All 257 table cells (13 conventions) come from MAmmoTab.
  - BioDivTab has no held-out baseline run.
  - ToughTables and WikidataTables 2024 have no baseline annotations to repair.
  - No claim of generalization to other table corpora is supported.
- **Conditioned populations.**
  - Reddit spans exist because annotators marked them as mentions.
  - MAmmoTab cells were selected because GRASP links their value inconsistently across tables.
  - Both selections are label-blind, but neither population is representative of all mentions. They are repair
    opportunities by construction.
- **Template conventions.**
  - The conventions are instantiated from three fixed templates written by the authors' assistant. They are not
    conventions written by real annotation projects.
  - A noun's general concept was chosen from the word alone (rule R4). Words with two equally dominant senses were
    excluded, which removes some of the hardest cases.
- **Below the brief's targets.** The population falls short of the aimed-for 500–1,000 occurrences and 200–300
  adjudicated items. Low-quality cases were not added to reach those counts.

## Method

- **Model variance.** The provider exposes no seed. B2 was run once and is replayed. Revision 1 measured run-to-run
  variance on its population (27/315 applicability flips), but it was **not** re-measured here.
- **Benchmark agreement is not correctness.**
  - The Reddit majority labels only part of the spans, under a different policy.
  - MAmmoTab CEA is often finer-grained than the convention asks.
  - Benchmark agreement is reported only as a secondary diagnostic.
- **B1 has a narrow scope.** It exists only for noun conventions. Pronoun and table conventions name no fixed target.
- **Oracle simulation.**
  - When it runs, it simulates a perfect, consistent reviewer, answering with the author-adjudicated reference and its
    reason. When the author wrote no reason, it uses the AI's reason with its review instructions removed. Real reviewers
    are slower, inconsistent, and influenced by the interface. No claim about human effort or speed follows from it.
  - The free-text reason reaches S3 (P3) but cannot be used by S1/S2. The S3_no_reason ablation measures that
    difference.
  - Verification queries are charged to the budget, but harm to occurrences the policy never verified stays invisible
    to it. It is counted only afterwards.
- **P3.**
  - It cannot produce a reusable "no link" rule unless the convention says so.
  - It has never been run with a stated expected outcome before this study.
  - It had produced no successful generalization in the earlier evaluations.
- **Case studies.**
  - They are researcher-driven walkthroughs by the authors' assistant on recorded data. They are not observations of
    users.
  - The challenge reasons were written by the assistant and are flagged for the authors' confirmation.
- **Review suggestions.** Revision 1 found that the selector removed near-duplicates but covered fewer groups and
  surfaced no more benchmark disagreements than priority-only or random selection. It was not re-run or tuned.

## Not done, by design

- No user study.
- No model or prompt change.
- No rerun to improve a result.
- No change to earlier measurements.
- Nothing committed.
