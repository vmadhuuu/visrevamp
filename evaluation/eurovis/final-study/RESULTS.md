# Final study: results, blocked measurements and claim-to-evidence matrix

**Status, 2026-11-23.**

- **Done.** Everything that can run without convention-relative references has run once, on a new label-blind
  population, and is reproducible offline.
- **Reference process changed** (amendment SA-1, decision 311; §0).
  - References now come from the **first author**, assisted by preliminary AI suggestions, not from two independent
    reviewers.
  - The single-author scoring mode is built and tested.
  - S3's accept → authorize → recompile path is verified on synthetic data.
- **Blocked.**
  - **0 of 227** reference rows are author-confirmed. The two files received contain AI suggestions only (§0).
  - So every convention-relative correctness number is still **BLOCKED**: Table 1's precision, recall, accuracy and
    harm; the failure analysis; the 6.2 curves; and Figure 1.
  - No AI suggestion or benchmark label was substituted.
- **What the numbers are.**
  - No user study was run.
  - The case studies are researcher-driven walkthroughs on recorded data.
  - Benchmark agreement (§2.3) is a secondary diagnostic. It is not correctness under the convention.

## 0. References: what was received, and the single-author mode

**Received.** The author supplied `R1_text_referents_review.csv` (136 rows) and `R2_table_referents_review.csv`
(91 rows). The author describes them as "prepared with AI-assisted suggestions for first-author review".

- They are kept byte-identical in `single-author-references/received/`; their sha256 hashes are in `RECEIVED.json`.
  The originals were not modified.
- The audit is in `summary/reference_audit_single_author.json`. The audit's `ai_flag` column classifies each row from
  the wording of its own `reason`.

| | R1 text | R2 tables |
|---|---:|---:|
| Rows; schema-valid (exactly one answer, confidence, reason) | 136; 136 | 91; 91 |
| Items, order and context columns identical to the blank sheets | yes | yes |
| AI QIDs: well-formed, and present in the recorded Wikidata facts | 16/16 distinct | 8/8 distinct |
| **Author-confirmed** (no column, marker or note records a confirmation) | **0** | **0** |
| **Genuinely undecidable, confirmed** | **0** | **0** |
| AI answer to confirm (QID or no link) | 75 (68 QID, 7 no link) | 56 (QID) |
| AI "undecidable" placeholder (its reason says: *not necessarily genuinely undecidable*) | 61 | 35 |
| **Awaiting author verification** | **136** | **91** |

**Why the AI suggestions cannot stand in for references, even provisionally.**

- **Text: only general-concept answers.** Every one of the 68 AI text QIDs is the convention's named general concept.
  Every reading that names a specific referent is a placeholder, including all 7 *she* pronouns. Scoring them as they
  stand would drop exactly the occurrences where the conventions call for a specific entity.
- **Tables: an overlap with Convera.** All 28 cycling cells carry *cycle sport* (Q2215841), which is Convera's own
  reusable proposal in case study B. `not_established` is never used.

**Single-author mode** (`single_author.py`; `single-author-references/README.md`).

- **When a row counts.** Only when the author records an explicit decision:
  - `confirmed` adopts the AI's QID or no-link answer, and is impossible on a placeholder;
  - `corrected` takes the author's own answer;
  - `undecidable` must come with a reason.
- **Agreement.** No agreement statistic is computed.
- **Unchanged.** Predictions, conditions, metrics, the exclusion of undecidable items from denominators, the
  inverse-probability table weights, the convention bootstrap and the oracle policy are reused from `score_fs.py` and
  `oracle_sim.py` as frozen.
- **Labelling.** Every output carries the label *author-adjudicated references (one adjudicator, assisted by AI
  suggestions); not independent ground truth*.
- **Status.** `summary/reference_status_single_author.json` is *not started* for both sheets.

## 1. Population and run (`case_selection.json`, `dataset_manifest.json`, `protocol.json`)

**Population.** All of it is new held-out data; every earlier case is development data (`AUDIT.md`).

| Part | Conventions | Occurrences | Sources | Baseline under repair |
|---|---|---|---|---|
| Text (Reddit EL) | 21 (20 noun, 1 pronoun) | 136 | 121 comments, 107 threads, 9 subreddits | ReFinED |
| Tables (MAmmoTab) | 13 | 257 | 60 tables | GRASP |
| **Total** | **34** | **393** | | |

**Source-level split.**

- 83 occurrences were dropped because their comment or table appeared in an earlier case.
- 4 conventions were dropped because fewer than 3 occurrences remained: *time*, *job*, *we*, *texas*.
- Thread-disjoint text subset (sensitivity analysis): 83 occurrences.
- Amendment 1 (comment-level split) was made before inference, on population sizes only.

**Run.**

| Item | Value |
|---|---|
| Live runs | one, `gpt-5.6-sol`, reasoning effort `low` |
| Model calls | 228, with 0 call errors and 0 case errors |
| Tokens | 734,349 input, 180,382 output (of which 41,423 reasoning) |
| Model time | text 970 s, tables 569 s (sum of per-case stage times) |
| Calls per stage | intent 34, P1 34, fidelity 34, P2a 62, P2b 64 |
| Gold isolation | `app.evaluation.reference_gold` was never imported by inference or replay (asserted) |

**Offline replay.** All 34 cases were byte-identical on a second replay (`summary/replay.json`).

## 2. 6.1 Semantic repair quality

### 2.1 Table 1 (`summary/table1_semantic_repair_quality.json`)

| Method | Repair precision ↑ | Error-correction recall ↑ | Final accuracy ↑ | Coverage ↑ | Withheld | Changes |
|---|---:|---:|---:|---:|---:|---:|
| **Text: all 21 conventions, n = 136** | | | | | | |
| Existing annotations (ReFinED) | — | — | BLOCKED | n/a | — | 0 |
| Convera automatic | BLOCKED | BLOCKED | BLOCKED | **0.58** (79/136) [0.50, 0.66] | 57 (0.42) | 44 (0.32) |
| **Text: noun conventions, matched, n = 129** | | | | | | |
| Existing annotations | — | — | BLOCKED | n/a | — | 0 |
| Fixed-target convention | BLOCKED | BLOCKED | BLOCKED | **1.00** (129/129) | 0 | 67 (0.52) |
| Convera automatic | BLOCKED | BLOCKED | BLOCKED | **0.59** (76/129) [0.50, 0.67] | 53 (0.41) | 41 (0.32) |
| **Tables: 13 conventions, n = 257** | | | | | | |
| Existing annotations (GRASP) | — | — | BLOCKED | n/a | — | 0 |
| Convera automatic | BLOCKED | BLOCKED | BLOCKED | **0.93** (240/257) [0.90, 0.96] | 17 (0.07) | 54 (0.21) |

How to read the columns:

- **Coverage** counts `set_entity + set_nil + keep`, where `keep` affirms that the current link is the convention's
  target. *outside_scope* never occurred, so the withheld column holds every unresolved occurrence. 95% Wilson
  intervals are in brackets.
- **The fixed-target baseline's full coverage** is by construction: it never abstains. It proposes the named concept
  for 67 occurrences and confirms it for 62.
- **B1 and B2 differ** in their resulting annotation on 45 of 129 noun occurrences.
- **Why the reference-dependent cells are blocked.** They need the author-confirmed references (§0).
  - R1 covers all 136 text occurrences.
  - R2 covers a stratified sample of 91 table cells: all 54 changes, all 17 withholdings and 20 of 186 kept cells.
  - Both: 0 rows confirmed.
  - The paper-ready table (`figures/table1_semantic_repair_quality.{md,tex}`, from `single_author.py score`) fills
    automatically once they are confirmed. It adds harmful changes, numerators and denominators, and population
    coverage for tables (240/257).

### 2.2 Reference-independent findings (`summary/reference_independent.json`)

- **What Convera withholds, and why.**

  | Abstention source | Text | Tables |
  |---|---:|---:|
  | The referent has no Wikidata item (`not_represented`) | 19 | 0 |
  | P2a uncertain whether the convention applies (`uncertain`) | 19 | 14 |
  | No verified candidate (`candidate_missing`) | 19 | 3 |

  The bounded recovery pass ran 31 times and re-selected nothing (0/31), repeating Revision 1's null effect.
- **NIL.** Two "no link" proposals (text), both authorization-gated drafts. Four text occurrences were read as
  non-referential.
- **Evidence grounding.**
  - 96 of 96 entity proposals cite quotations that verify against the source, and name a target whose label is in the
    recorded Wikidata facts. Text: 42/42 [0.92, 1.00]. Tables: 54/54 [0.93, 1.00].
  - This is a validity check of the evidence, not of the decision.
- **Intent fidelity.** The check's own verdicts on the 34 frozen readings: 121 consistent, 3 *redefines_target* (all
  *fans*: "the entity supported by the fans"), 2 *narrows_scope* (*children*, *workers*). Flagged items were withheld
  from P2 as designed. **These verdicts are not independently validated** (the 140-item S5 sheet is still blank).
- **Thread-disjoint subset (n = 83).** Coverage 50/83 = 0.60; changes 26 (0.31).

### 2.3 Secondary: agreement with the benchmarks (post hoc; `summary/benchmark_agreement.json`)

These are **not** Table 1. Each benchmark labels under its own policy.

- **Reddit majority.** Covers only 53 of 136 text occurrences.
- **MAmmoTab CEA.** Covers every cell, often at a different granularity than the convention asks.

| Subset (n with benchmark reference) | Condition | Agrees | Changes | Changes agreeing | Corrected / benchmark-wrong baseline | Broke an agreeing baseline |
|---|---|---:|---:|---:|---:|---:|
| Text, all (53) | ReFinED | 37 (0.70) | 0 | — | 0/16 | 0 |
| | Convera | 38 (0.72) | 12 | 6 | 6/16 | 5 |
| Text nouns, matched (52) | ReFinED | 37 (0.71) | 0 | — | 0/15 | 0 |
| | Fixed target | **40 (0.77)** | 18 | 8 | 8/15 | 5 |
| | Convera | 37 (0.71) | 11 | 5 | 5/15 | 5 |
| Text, thread-disjoint (33) | ReFinED | 23 (0.70) | 0 | — | 0/10 | 0 |
| | Convera | 21 (0.64) | 6 | 2 | 2/10 | 4 |
| Tables (257) | GRASP | **132 (0.51)** | 0 | — | 0/125 | 0 |
| | Convera | 123 (0.48) | 54 | 7 | 7/125 | 16 |

**What this shows.** Against the benchmarks, Convera's automatic repairs do **not** improve agreement:

- **Tables.** Its changes agree with CEA in 7 of 54 cases and break 16 agreeing cells.
- **Text.** It trails the deterministic fixed-target baseline on nouns, and falls slightly below ReFinED on the
  thread-disjoint subset.

**Why the tables disagree** (post hoc; examples in `raw/`). The disagreements are granularity choices that the
benchmark and the convention draw differently, in both directions:

- **cycling (28 cells).** Convera proposes *cycle sport*. CEA uses Q5198408 (17 cells; that item is not among the
  verified candidates) or no link (11).
- **J2 League (15 cells).** Convera proposes season items (e.g. *2015 J2 League*). CEA keeps the league.
- **minnesota (2 cells).** *University of Minnesota* versus a third item.

Whether these changes are right *under the convention* is exactly what sheet R2 asks. Until it is filled, the
defensible statement is: **no improvement over the existing annotations is shown.**

### 2.4 Supporting: candidate recall and selection (benchmark entity, where P2a found the convention applies)

| | Text (n = 43) | Tables (n = 197) |
|---|---:|---:|
| Benchmark entity among the verified candidates | 35 (0.81) [0.67, 0.90] | 139 (0.71) [0.64, 0.77] |
| … selected when present | 25/35 (0.71); 8 withheld | 120/139 (0.86); 0 withheld |

Recall@1/3/5 is in the JSON. The candidate list is in retrieval order, not in a ranked order, so recall@k for small k
is not a ranking metric and is not reported in the paper.

**Historical context, not pooled.** In Revision 1, held-out table recall was 38/63 → 55/63 after the `mul`-label fix.

## 3. 6.2 Simulated human-guided repair

**Status: BLOCKED** (`summary/oracle_status.json`). The policy is in `oracle_policy.md`:

- the conditions S1, S2, S3 and S3_no_reason;
- budgets 0–60 judgments over the 136-occurrence text pool;
- 25 predeclared seeds;
- verification queries charged to the budget.

The simulation needs the author-confirmed R1 references and their reasons. It refuses to run without them
(`summary/oracle_status_single_author.json`: BLOCKED, 0/136 confirmed).

When it runs, the single-author analysis adds the protocol's 6.2 uncertainty: paired differences per seed, and a
convention-cluster bootstrap of the seed-averaged curves and the ALC. Figure 1 draws those intervals.

**What was verified instead:**

- **Unit tests** (`tests/test_oracle_simulation.py`, 7 tests on synthetic data). They cover:
  - the oracle answers only queried occurrences;
  - S2 propagates only to unreviewed occurrences of the same convention that carry the same annotation;
  - verification queries are charged to the budget;
  - a refinement whose expectation is not achieved, or whose verified extras end wrong, is rejected and falls back to
    an instance correction;
  - harm to unrevealed occurrences is counted;
  - the simulation reports BLOCKED without references.
- **Mechanical smoke run of S3 through the real HTTP API** (`summary/harness_smoke_S3_synthetic.json`). It used a
  temporary copy of the recordings, no provider key, a scripted P3 stand-in and **synthetic** answers. It exercised:
  challenge → diagnosis → routing → P3 call → preview → policy rejection (clause a) → instance fallback, plus
  confirmations and a retrieval-routed instance correction.
- **Accept path through the real HTTP API, synthetic** (`harness_accept.py`, `summary/harness_accept_S3_synthetic.json`,
  2026-11-23).
  - **Set-up.** Case *power*: a scripted P3 stand-in that excludes verb and modifier uses, and synthetic answers. No
    model and no reference are involved.
  - **Accept variant.** All of this happened:
    - the challenge was diagnosed `semantic_applicability` and routed to P3 first;
    - the expectation was *achieves*;
    - the 2 affected unreviewed occurrences were verified with budget-charged queries;
    - the change was authorized (PATCH, approve, recompile);
    - the recompiled plan equals the previewed plan on all 4 affected occurrences, and no unaffected occurrence
      changed;
    - 1 occurrence propagated without verification;
    - the oracle answered only queried occurrences.
  - **Rejection variants.** Clause (b), a contradicted reviewed occurrence, and clause (c), a verified occurrence ending
    wrong, each rejected and fell back to the instance correction.
  - **Scope.** This verifies the mechanics of the policy, not its benefit.

**A property of the frozen S3 rule, found by the smoke run** (before any reference exists). When the oracle's answer is
"no link", the router lists the one-off NIL correction **before** P3 (`[nil_correction, agent_revision, exception]`,
decision 309). S3 calls P3 only when it is routed first, so **S3 never asks P3 for a reusable rule for an expected NIL.**

- P3 is reached only for expected entities on occurrences diagnosed as semantic: the convention was judged not to
  apply, or the occurrence is non-referential.
- This is the system's actual behaviour, and it bounds what 6.2 can show. Any reusable-refinement effect will come
  from a small number of challenges.

## 4. 6.3 Visual analytics case studies and consequence verification

### 4.1 System-integrity table (final code, all 34 new cases; `summary/verification.json`, `summary/layout_recheck.json`)

| Check | Result |
|---|---|
| API compile = offline replay (eligibility and action of every occurrence) | 34/34 cases |
| Outcome partition sums to the population | 34/34 |
| Authorized plan = preview (40 drafts saved as decisions, incl. 2 NIL) | 34/34 |
| Previews write nothing (decision/interpretation tables and case records unchanged) | 34/34 |
| Explicit NIL ≠ scope exclusion | Both NIL drafts are explicit NIL labels. No *outside_scope* outcome occurred in this population, so the exclusion half is covered only by the unit tests (decision 309, `test_final_corrections.py`). |
| Evidence and candidate validation | 96/96 proposals grounded (§2.2) |
| Inspector layout stability, on the two new case-study cases | Opening the inspector moves **0** glyphs in layout coordinates and in fitted geometry, with ids, groups, selection and encodings unchanged (fit scale 0.688). Closing it restores scale 1 exactly. |
| A/B layout stability | Revision 1's measurement (0 displacement), not re-measured |
| Offline replay determinism | 34/34 |

Backend: 703 tests pass (2026-11-23, including 8 single-author tests); ruff is clean. Frontend: lint is clean and the build is OK; 353 of 354 unit tests pass. The
failure is the View 2 "no human reference" defect reported in the final corrections, still unfixed and awaiting
approval.

### 4.2 Case studies (`case-studies/README.md`, Figure 2)

Both cases were chosen by the predeclared rule from B2's plans and walked through Views 1–4 in the real interface on
recorded data. Neither was authorized.

- **A, *children* (text).** One convention yields three outcomes by context:
  - keep the general concept (8);
  - withhold particular groups that have no Wikidata item, or uncertain contexts (8);
  - one NIL → *child* repair (1).
- **B, *cycling* (table).** One reusable proposal changes 28 cells in three tables to *cycle sport*, and its reach is
  visible before authorization. The benchmark disagrees on all 28; whether the convention agrees is left to sheet R2.
- **Defect found in both.** A challenge whose expected entity equals the proposal is diagnosed as "the wrong candidate
  was chosen", while the preview correctly reports "Achieves what you expected". The preview bar labels the explicit
  decision "1 repair prevented". Both are reported, not fixed.
- **Review suggestions** were not re-run or tuned. Revision 1 found no coverage or disagreement-discovery advantage.

## 5. Claim-to-evidence matrix

**Supported** = measured on the final code. **Partially supported** = shown, but its effectiveness is not measured, or
it is measured only on a proxy. **Unsupported** = not measured, or measured negative.

| Claim | Status | Evidence |
|---|---|---|
| C1: the convention is read into a structured, authority-separated interpretation; flagged items are withheld | **Supported** (capability) | 34 frozen readings; 5 of 126 checked items flagged and withheld (§2.2); View 3 in A and B |
| C1: the fidelity check detects departures accurately | **Unsupported** | Its verdicts are not validated: the S5 sheet is blank |
| C2: proposals are evidence-constrained, with typed abstention | **Supported** | 96/96 proposals grounded; abstention by typed source (§2.2); coverage: text 0.58, tables 0.93 |
| C2: one convention yields context-dependent outcomes | **Partially supported** | Case A: keep 8, withhold 8, repair 1. Its correctness is not referenced |
| C2: automatic repair is correct under the convention (Table 1) | **Unsupported (BLOCKED)** | 0/227 author-confirmed references (§0) |
| C2: automatic repair improves agreement with the benchmarks | **Unsupported (negative)** | Tables 123 vs GRASP 132 of 257; nouns 37 vs the fixed target's 40 of 52 (§2.3) |
| C3: consequences are previewed exactly, and authorization equals the preview | **Supported** | 34/34 cases on each check; no preview writes; layout stable (§4.1); accept path recompiles to the preview (§3) |
| C3: the reach of a reusable change is visible before authorization | **Partially supported** | Case B: 28 cells in 3 tables. A walkthrough, with no user and no correctness reference |
| C3: refinement guided by counterexamples beats instance or fixed-scope correction (6.2) | **Unsupported (BLOCKED)** | R1 is not confirmed. Known bound: S3 reaches P3 only for semantic entity challenges, and an expected NIL routes to a one-off correction |
| C3: challenge diagnosis is reliable | **Unsupported (defect)** | Both case studies: an expected entity equal to the proposal is diagnosed as "the wrong candidate was chosen" |
| Benefit to human reviewers (speed, accuracy) | **Unsupported** | No user study |

**Claims the paper must not make:**

- that Convera improves annotation accuracy over the existing annotations or over the fixed-target baseline;
- that refinements generalize correctly;
- that reviewers are faster or better;
- that the table results hold beyond MAmmoTab;
- that the fidelity check is accurate;
- that the references are independent or blind: they are author-adjudicated, assisted by AI suggestions.

## 6. Blocked, and what unblocks it

| Blocked | Needs | Ready |
|---|---|---|
| Table 1 (correctness, harm), failure analysis | The author's decision on every row of `single-author-references/author_confirmation/R1_*.csv` (136) and `R2_*.csv` (91) | `single_author.py resolve`, then `score` (text and tables independently) |
| 6.2 curves, ALC, harm, refinement accounting; Figure 1 | A complete R1; then one S3 run, which asks P3 live once per new key and needs the provider key | `single_author.py simulate`, then `plot`; accept path verified (§3) |
| An independent-reviewer variant (the original protocol) | Two independent reviewers | `distribution/` packages, `score_references.py` |
| Earlier convention-relative claims | The final-corrections package S1–S6 | `../final-corrections/adjudication-package/` |
