# Final corrections (v1, 2026-11-21): report

Convera (formerly VisRevamp), for the EuroVis full-paper submission.

**Scope.** This is a bounded **correctness** cycle after Revision 1. It is not a third quantitative experiment:

- it fixes four functional defects that Revision 1 exposed;
- it verifies each fix with targeted tests and before/after traces;
- it prepares the independent human adjudication;
- it audits the paper's claims against the evidence.

**Unchanged.**

- No measurement in `../` (the first evaluation) or `../revision1/` was modified or re-run.
- No model, prompt version, retriever or visualization was added.
- No benchmark number is re-measured or re-reported here.
- Nothing is committed.

| Item | Where |
|---|---|
| Code before (the Revision 1 code, digests matching `revision1/protocol.json`) | `before_code/`, `before_code/SHA256SUMS` |
| Code digests before → after | `code_digests.json` |
| Behaviour traces | `traces/` |
| Browser verification (replay only) | `summary/layout_after.json`, `summary/challenge_ui.json`, `screenshots/` |
| Reviewer package | `adjudication-package/` (README for reviewers) |
| Decision record | `docs/decisions.md`, decision 309 |

## 1. Implementation summary

| # | Defect (Revision 1 evidence) | Correction | Files |
|---|---|---|---|
| 1 | View 4 could not say what should happen. The challenge API accepted `expected`, but the interface never sent it. The harness numbers relied on an API-only field (RESULTS §5). | <ul><li>**API.** A challenge records `expected_action`: `set_entity` (with `expected`), `set_nil`, `keep_existing` or `withhold`. It is validated, stored with the challenge's actor and note, and used to route the challenge.</li><li>**View 4.** The challenge starter has one compact "It should…" row (Link to… / No link / Keep current / Withhold). "Link to…" uses the existing Wikidata search, and its entity is required before the challenge is recorded.</li><li>**P3.** It receives the expectation as request data. The system prompt is unchanged, so earlier recordings still replay.</li></ul> | `refinement.py`, `api/reference_planner.py`, `ChallengeDrawer.tsx`, `ConsequenceOverlay.tsx`, `referencePlan.ts`, `referencePlanApi.ts` |
| 2 | NIL and scope exclusion were conflated (F13 "conversation history"). P3's exclusion left the wrong link in place, and P3's own check could count such an exclusion as addressing the challenge. | <ul><li>**A fifth action.** OUTSIDE_SCOPE is now distinct from KEEP_EXISTING, SET_ENTITY, SET_NIL and WITHHOLD (`Assessment.action`), and never implies NIL.</li><li>**One definition of the effective annotation.** `effective_label` (plan outcome) is shared by the planner, the A/B preview, the authorization check and the View 4 card (`data-action`).</li><li>**An expectation check.** `expectation_check` runs on every preview made for a challenge, and P3's `contrastive_check` counts a counterexample as addressed **only** if the stated outcome is produced. An exclusion of an occurrence expected unlinked is reported as *incomplete*: "still carries its current link".</li><li>**A one-off NIL correction.** It is offered as a reviewer decision (annotation-scope, NIL, a draft until View 3). It is distinct from a semantic refinement.</li></ul> | `compilation.py`, `refinement.py`, `RefinementWorkspace.tsx` |
| 3 | In CS-C, a wrong-entity challenge diagnosed as insufficient evidence offered no Withhold. Options followed the concern, not the diagnosis. | <ul><li>**Routed actions.** The diagnosis lists ordered `actions`, and suggestions and View 4 build options from them, routed first, whatever the concern: semantic → P3 + exact exception; incorrect target → correction; retrieval → reassessment, then correction or leave open; insufficient evidence → Withhold; misread intent → View 3; expected NIL → NIL correction first.</li><li>**Stated expectations route the challenge.** "Withhold" routes as insufficient evidence. "Keep current" routes with the current label as the expected one, and its target correction is prefilled.</li><li>**No over-classification.** A wrong entity is not treated as semantic unless the trace or the expectation makes it so.</li></ul> | `refinement.py`, `RefinementWorkspace.tsx` |
| 4 | Opening the inspector rearranged every glyph: the radial layout was recomputed for the narrower frame. | <ul><li>**A held layout size.** The layout is computed at a size that changes only with the browser window (`useStableLayoutSize`).</li><li>**A viewport transform.** The frame's own resizing is one uniform, centred transform (`fitTransform`, `overlay-fit`).</li><li>**Readable labels.** Petal labels counter-scale to keep their size.</li><li>The radial design is unchanged.</li></ul> | `useSvgSize.ts`, `consequenceModel.ts`, `ConsequenceOverlay.tsx` |

**Small fixes found during browser verification** (same cycle, same files):

- **"Keep current" was not actionable at first.** Its correction was not prefilled. It now selects the current link.
- **The P3-unavailable message gave the wrong reason.** It said "cannot read this text" when no provider was
  configured. It now names the actual reason.

## 2. Before / after traces

All traces replay recorded data. **No model was called.**

| Defect | Before | After | Trace |
|---|---|---|---|
| 2: NIL vs exclusion, scripted scenario (England fixture: proposal Q47762, current Q21; wrong entity, expected NIL; P3 answers with an exclusion) | The Revision 1 code says `addresses_counterexample: true`, `supported: true`, though the occurrence keeps Q21 | `addresses_counterexample: false`, `supported: false`, expectation *incomplete*: "still carries its current link" | `traces/exclusion_check_{before,after}.json` (`exclusion_check.py before\|after`) |
| 2: F13, the real case: Revision 1's **recorded** P3 refinement, previewed again with the challenge | <ul><li>**Revision 1's harness authorized it**, and the occurrence became *not applicable → keep* Q309.</li><li>Its constraint check had also said *not supported*, but **for an accidental reason**: the withheld proposal's id was "unchanged".</li></ul> | <ul><li>Diagnosis: semantic. Routed actions: NIL correction, P3, exact exception.</li><li>The recorded refinement is *incomplete* (action `outside_scope`, current Q309 kept), and so is the exact exception.</li><li>The **NIL correction achieves NIL**, and after authorization the plan equals the preview for every occurrence.</li></ul> | `traces/behaviour_traces.json` → `F13_nil_vs_scope_exclusion` |
| 3: CS-C / F12 (game) | View 4 showed only "Set the right entity" (diagnosis: insufficient evidence → withhold) | Options: **Withhold (routed, first)**, Set the right entity, Leave unresolved | `traces/behaviour_traces.json` → `CS-C_withhold_routing`; `summary/challenge_ui.json` (F12), `screenshots/f12-*` |
| 2: planner actions across all 23 Revision 1 cases | — | Eligibility is identical to Revision 1 for every occurrence. Only 3 occurrences change action name (keep → outside_scope; all *not applicable*: *his* ×2, *it* ×1) | `traces/behaviour_traces.json` → `planner_actions_vs_revision1` |
| 1: the interface (F13, F12, armagh table) | No expectation input | <ul><li>**F13, "No link":** NIL correction first; the exception is marked "Keeps the current link"; exception preview *incomplete*; NIL preview *achieves*.</li><li>**armagh, "Keep current":** routed to correction, prefilled, preview *achieves*.</li><li>Nothing was authorized.</li></ul> | `summary/challenge_ui.json`, `screenshots/f13-*`, `screenshots/armagh-*` |
| 4: layout (history 12, president 30, armagh 22 glyphs; frame 754 → 414 px) | Revision 1: every glyph moved, max 0.21–0.25 of the frame | <ul><li>**Inspector open:** 0 glyphs move in layout coordinates or in fitted geometry (max 0 units). Identities, groups, selection and encodings are unchanged.</li><li>**Inspector closed again:** 0 movement even frame-relative.</li><li>Frame-relative positions still change while the inspector is open, because the whole field is scaled by 0.688 and centred.</li></ul> | `summary/layout_after.json` vs `../revision1/summary/layout.json` |

## 3. Regression tests and checks

Run on 2026-11-21:

| Check | Result |
|---|---|
| Backend `ruff check app tests` (+ the new scripts) | clean |
| Backend `pytest -q` | **656 passed** (was 642). New tests: `tests/test_final_corrections.py` (13), `tests/test_adjudication_scoring.py` (1) |
| Frontend `npm run lint` | clean |
| Frontend `npm test` | **353 passed, 1 failed**: the pre-existing `SourceContextExplorer.test.tsx` (§3.1). New: 6 tests in `ConsequenceOverlay.test.tsx` and 2 in `layoutStability.test.tsx` |
| Frontend `npm run build` | OK |
| Playwright, final corrections (`playwright.eurovis-final.config.ts`, replay only, key blanked) | 6 passed: 3 layout, 3 challenge walkthroughs |
| Playwright e2e (`playwright.config.ts`, fixture replay) | 24 passed, 16 failed, 17 skipped; 14 failures pre-existing on the Revision 1 code; the rest intermittent, all passing in isolation (§3.2) |

The brief listed ten required tests. Each is covered as follows:

1. **Target, NIL, keep and withhold can be stated in View 4.** Covered by `ConsequenceOverlay.test.tsx` (`it.each` over
   the four values) and the browser walkthroughs.
2. **Expectations are preserved through the API.** `test_each_expected_outcome_is_recorded_with_the_challenge_and_its_actor`
   (×4) and `test_an_invalid_expectation_is_refused…`.
3. **An exclusion that keeps an incorrect link does not count for an expected NIL.**
   `test_a_refinement_that_only_excludes…`, `exclusion_check.py` and the F13 trace.
4. **A NIL proposal is non-destructive until authorized.** `test_the_one_off_nil_correction…` (no write on preview),
   plus the frontend test that no decision is created.
5. **Withhold appears when the diagnosis is insufficient evidence.** `test_a_wrong_entity_challenge_diagnosed_as_insufficient_evidence_offers_withhold`
   (backend), the frontend test, and the F12 browser check.
6. **A wrong-entity semantic challenge reaches P3 through the UI.** The existing test (decision 308) and the new NIL test
   (P3 option shown with *incomplete*).
7. **Preview = authorized recompile.** `test_the_one_off_nil_correction…` (authorized plan = preview) and the F13 trace.
8. **Opening and closing the inspector preserves normalized geometry.** `layoutStability.test.tsx` and
   `summary/layout_after.json`.
9. **Text and table workflows still work.** The table entity test (*Los Angeles*), the armagh walkthrough and the
   layout on armagh; planner eligibility is identical to Revision 1 on all 23 cases; the full suites.
10. **Restricted text is never sent to an unauthorized provider.** `test_restricted_text_is_never_sent…` (AIDA: 503, zero
    provider calls; NIL correction and exception remain), together with the existing provider-policy tests.

### 3.1 The `SourceContextExplorer.test.tsx` failure is a UI defect, not a stale assertion

**What the test expects.** It asserts that View 2 says "No human reference in this dataset" for a dataset without
references (Washington fixture).

**What happened.**

- The "v2" commit (2edf737) removed that row from the annotation comparison, the `noReference` element.
- The same commit kept and rewrote the test asserting it.
- The component's contract comment still says it "works with no, one or several human references".

**Why it matters.** Without the row, an AI-only dataset shows only the AI link in View 2, with nothing saying that no
human reference exists. That weakens the evidence-centric claim that reviewers can tell AI suggestions from human
references.

**Status.**

- Not fixed (out of this cycle's four corrections), and the test was not modified.
- Restoring the removed row is a one-line change. It is recommended, and awaits your approval.

### 3.2 Playwright e2e suite

The suite has 57 tests: `frontend/playwright.config.ts`, fixture replay. It was run twice on the corrected code and
twice on the Revision 1 code (`before_code/` overlaid on a temporary copy of the repository). Details are in
`summary/e2e_comparison.json`.

| Run | Passed | Failed | Skipped |
|---|---|---|---|
| Revision 1 code, run 1 | 26 | 14 | 17 |
| Revision 1 code, run 2 | 25 | 15 | 17 |
| Corrected code, run 1 (under concurrent test load) | 24 | 16 | 17 |
| Corrected code, run 2 (idle) | 24 | 16 | 17 |

- **14 failures are pre-existing and consistent.** They fail in every run of both versions:
  - `boundary-editor.spec.ts` ×8, the legacy boundary editor;
  - `contextual-repair.spec.ts:59`;
  - `people-walkthrough.spec.ts:30`;
  - `reddit-proposed-layout.spec.ts:13`;
  - `repair-flow.spec.ts:143`;
  - `review-suggestions.spec.ts:169`;
  - `view4-encoding.spec.ts:111`.

  They are not caused by this cycle and are not investigated here. Several involve View 4 flows on the "people"
  fixture, and they deserve a separate look before submission.
- **Intermittent failures.** Three tests failed only on the corrected code, each in **one** of its two runs:
  - `reference-governance.spec.ts:268`, a 5 s URL wait;
  - `review-suggestions.spec.ts:94`, waiting for View 3's approve button;
  - `workflow-clarity.spec.ts:14`, waiting for a dock indicator.

  `repair-flow.spec.ts:182`, the same approve-button wait, failed in one run of **each** version.
- **No reproducible regression.** All four tests pass when run in isolation on the corrected code. None of the failing
  steps reaches the corrected View 4 code; they are setup waits in Views 1 and 3.
- **A small timing effect cannot be excluded.** The corrected code had one or two more intermittent failures per run.

## 4. New inference calls

**None.**

- Every trace and browser check replays Revision 1's recordings.
- The provider key was blanked in all final-corrections runs.
- `exclusion_check.py` uses a scripted P3 answer.

Consequently, **P3 with the expectation in its request has not been run**. Whether it now proposes refinements that
achieve NIL is unmeasured.

**Reproducibility of earlier rounds.** Revision 1's measurements are reproducible from its recordings with the
`before_code/` snapshot. The digests match `revision1/protocol.json`.

Re-running Revision 1's harness (`refine_r1.py`) on the **corrected** code is not a reproduction:

- 3 occurrences report `outside_scope` instead of `keep`;
- a challenge that states an expectation sends P3 a different request, so the F13 recording no longer matches its
  replay key, and replay mode refuses rather than calling the model.

Nothing in `../revision1/` was re-run or overwritten.

## 5. Remaining limitations (distinguished from resolved defects)

**Resolved in this cycle:**

- the View 4 expectation input;
- the NIL / OUTSIDE_SCOPE conflation and its acceptance by P3's check;
- a missing Withhold for an insufficient-evidence diagnosis;
- the inspector re-layout;
- the non-actionable "Keep current" and the misleading P3 message (found during verification).

**Unresolved or not evaluated:**

- **A refinement cannot express "no link".** A semantic refinement still cannot say that a class of uses carries no
  link unless the convention's own unlink clause exists (decision 306). NIL is reachable only per occurrence (the NIL
  correction). This is the honest boundary of P3 today: it is *flagged*, not solved.
- **Expectation-aware P3 behaviour is unmeasured** (no new inference).
- **The layout cost.** While the inspector is open, the field is drawn about 31% smaller (scale 0.688 at 1600×1000). A
  field first mounted with the inspector open keeps that size until the window changes.
- **The View 2 "no human reference" defect** (§3.1).
- **Benchmark agreement did not improve in Revision 1.** Nothing here changes that, and no benchmark number is
  re-measured.
- **Convention-relative correctness** depends on the human adjudication, which is prepared but **not done** (§6).
- **The evaluation sets need independent labels.** The intent-fidelity and failure-type labels are the assistant's and
  await the blind relabelling in S5 and S6. F14's label is known to be inconsistent with its trace and is kept frozen.
- **No user study.** No claim about human performance.
- **All negative findings of the first evaluation and Revision 1 stand** (`../section6_draft.md`, `../limitations.md`,
  `../revision1/RESULTS.md`).

## 6. Independent adjudication package (ready, not done)

`adjudication-package/` holds identical blank sheets for `reviewer_A/` and `reviewer_B/`, the reviewer instructions
(README, with examples), sealed `keys/`, and the procedure for agreement and resolution.

| Sheet | Items | Source | Notes |
|---|---|---|---|
| S1 referents (Reddit) | 155 | the first evaluation's R-6.1 sheet, verbatim | Scores O, R and A_named convention-relatively on Revision 1's development Reddit cases |
| S2 held-out X/Y | 48 | Revision 1, verbatim, blinded | Its key is sealed |
| S3 NIL | 2 | Revision 1 | **Both are S1 occurrences**, so reviewers may leave them blank; scored from S1, denominators kept |
| S4 refinements | 6 | the first evaluation's R-6.2 sheets | The challenge reasons were **written by the AI assistant**; reviewers are asked to judge them |
| S5 intent fidelity | 140 | Revision 1's set, **blind relabelling** | The assistant's labels, set membership and detector verdicts are sealed |
| S6 failure sources | 16 | Revision 1's set, **blind relabelling** with the factual trace only | F14's known issue is in the sealed key only |

**Scoring.** `backend/scripts/eurovis/final_corrections/score_adjudication.py` computes, per sheet, κ, percent
agreement, disagreements and resolution status, then the per-condition results.

- A sheet is reported `complete` only when both reviewers filled every row and every disagreement has a recorded
  resolution.
- Current status: **not started (all sheets)**.
- It was tested on a temporary synthetic copy only (`tests/test_adjudication_scoring.py`). The real package holds no
  judgment.

**Deliberately excluded.** `review_sheet_B.md` from the first evaluation shows model explanations, so it is excluded
from the reviewer package.

## 7. Claim-to-evidence audit (updated)

The manuscript is **not in this workspace**. This audit uses the repository framing and the Section 6 draft. §8 is
therefore a checklist of claims to revise, not proposed manuscript text.

Each contribution is graded on four separate levels of evidence:

| Contribution | (1) Demonstrated computational capability | (2) Measured effectiveness | (3) Researcher-driven case-study observation | (4) Human-performance benefit |
|---|---|---|---|---|
| **1. Semantic intent interpretation:** an inspectable specification, without unauthorized changes of meaning | <ul><li>**Demonstrated.** Authority separation: only human, approved or refinement requirements bind (tests; decision 305).</li><li>A fidelity check withholds flagged paraphrases.</li><li>View 3 asks about conflicts.</li></ul> | <ul><li>**Partial.** The detector caught 15/15 constructed and 6/9 authentic departures, with 5/104 false positives (Revision 1).</li><li>**The labels are the assistant's.** Blind relabelling (S5) is pending.</li><li>The effect on repair outcomes is not measured.</li></ul> | Revision 1 CS-B: the misread *love* usage is no longer binding | **Unmeasured** |
| **2. Contextual repair inference and planning:** evidence-constrained, context-dependent proposals for text and tables | <ul><li>**Demonstrated.** Proposals cite verified quotations, and targets come from verified candidates.</li><li>Five typed actions; typed abstentions.</li><li>The same planner serves text and tables.</li><li>Replay is deterministic.</li></ul> | <ul><li>**Not improved against the benchmark.** Held-out nouns: 0/9 corrected (O and R). Held-out tables: identical.</li><li>Candidate recall improved: 38/63 → 55/63 on matched held-out cases, **because of the Wikidata `mul`-label fix, not recovery** (1 re-selection in 36 passes).</li><li>**Convention-relative correctness is pending adjudication** (S1, S2).</li><li>Verified evidence is **not** proof of semantic correctness.</li></ul> | First evaluation (*Los Angeles*, *history*) and Revision 1 CS-A | **Unmeasured** |
| **3a. Counterexample-guided refinement** | <ul><li>**Demonstrated.** Challenges are diagnosed and routed to an actionable option.</li><li>P3 is reachable from the real interface for semantic failures; refinements are previewed with an exact partition; recompile = preview.</li><li>**This cycle:** a stated expectation is checked on every preview, so a refinement that does not produce it is flagged.</li></ul> | <ul><li>**Not shown to improve outcomes.**</li><li>Routing was 11/16 on first-evaluation traces (assistant labels; S6 pending).</li><li>No P3 refinement has generalized beyond its challenged occurrence on held-out data.</li><li>F13's refinement did not produce NIL; it is now flagged, not solved.</li><li>Expectation-aware P3 is not run.</li></ul> | Revision 1 CS-A (P3 from a wrong-entity challenge, reach 1) and CS-B (a broad refinement, 7 occurrences not inspected, visible before authorization); this cycle's F13/F12 walkthroughs | **Unmeasured** |
| **3b. Visual consequence governance:** compare refinements and their corpus-wide consequences, explicit authorization | <ul><li>**Demonstrated and checked.**</li><li>Authorized plan = preview in 23/23 cases, and for the NIL correction.</li><li>API = replay in 23/23 cases.</li><li>A/B and the Context round trip have 0 displacement, and **inspector open and close now also 0** (in layout coordinates).</li><li>NIL is inspectable and authorization-gated.</li></ul> | <ul><li>**Review suggestions:** 0 near-duplicates, against 30 (priority) and 23.2 (random), but **fewer groups covered** (44 vs 53) and no more disagreement hits.</li><li>No advantage on coverage or discovery.</li></ul> | All walkthroughs (researcher-driven, recorded data) | **Unmeasured** (no user study) |

## 8. Recommendations for EuroVis Section 6 and the Discussion

**Phrase the contributions as capabilities with checked guarantees, and keep effectiveness claims to what was
measured:**

1. **Section 6.1.**
   - Keep the reading "we do not claim that it improves repair accuracy".
   - Add Revision 1's held-out result (0/9 nouns corrected; tables unchanged).
   - Attribute the recall gain explicitly to the `mul` label fix.
   - Report convention-relative correctness **only** from the filled S1/S2 sheets, with κ, or say that it is pending.
2. **Section 6.2.**
   - State that no refinement generalized beyond its challenged occurrence on held-out data.
   - Report F13 as a failure of *refinement semantics*: exclusion is not unlinking.
   - Describe this cycle's correction as **detection and flagging**, plus a per-occurrence NIL correction, **not** as
     solving it.
   - Do not cite routing accuracy without noting that its labels await independent relabelling (S6).
3. **Section 6.3.**
   - Replace "one test fails deterministically: opening the group inspector… recomputed" and "a *wrong entity* challenge
     offers only a per-occurrence entity choice" with this cycle's corrected behaviour, citing `final-corrections/`.
   - Keep the original observation in the history: it was found by the evaluation and corrected after it.
   - State the layout cost: the field is drawn smaller while the inspector is open.
4. **Section 6.4.**
   - Label all walkthroughs "researcher-driven, recorded data". The revised case studies can show the expectation
     check, but present them as capability demonstrations.
   - Note that the CS-B challenge was written against the original system's proposal.
5. **Discussion and Limitations (Section 7).** List:
   - no user study;
   - pending independent adjudication;
   - assistant-written evaluation sets and challenge reasons;
   - the no-link limit of semantic refinement;
   - unmeasured expectation-aware P3;
   - the View 2 "no human reference" defect, until fixed;
   - the review-suggestion result (redundancy removed, no coverage gain).

**Claims checklist for the manuscript.** Revise any sentence that does the following:

- [ ] Says that interpretations *preserve* or *faithfully represent* intent, without "for the checked departures; labels
      pending independent review".
- [ ] Says, or implies, improved linking or repair accuracy, or better than the benchmark baselines (not supported).
- [ ] Presents verified evidence, grounding or candidate verification as *semantic correctness*.
- [ ] Says that counterexamples *repair* or *generalize* the convention (no held-out generalization; F13 unsuccessful).
- [ ] Says that P3 handles wrong-entity or NIL challenges, without the qualifier: routed when semantic; NIL only per
      occurrence; refinements that do not achieve it are flagged.
- [ ] Says that review suggestions improve coverage or find more errors (not supported; only redundancy is removed).
- [ ] Says that the field is stable without qualification. It is stable across A/B, layout round trips and the inspector
      (now); it re-lays out on a window resize, by design.
- [ ] Claims reduced review time, better decisions, lower cognitive load, usability, or successful corpus-wide semantic
      generalization (unsupported: no study).
- [ ] Section 3 (formative study and requirements): check that every design requirement claimed as *met* maps to a
      capability in column (1) above, not to an effect in column (4).
- [ ] Section 5 (interface): describe the "It should…" expectation, the routed fixes, and OUTSIDE_SCOPE vs NIL only as
      implemented in decision 309.
