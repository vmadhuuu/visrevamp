# Revision 1: results, failures and claim-to-evidence matrix

This is one bounded revision cycle. It fixes the three mechanisms the first evaluation exposed (audit F1–F5,
`PLAN.md`) and runs the predeclared comparison once (`protocol.json`, frozen 2026-11-20T20:40Z). The results are mixed.
They are reported as measured, and the first evaluation (`../`) is unchanged.

**What the numbers can and cannot show.**

- *Benchmark agreement* compares outcomes with the benchmark's majority reference. It is **not** correctness under the
  convention.
- Convention-relative correctness depends on the independent human packets in `adjudication/`. These are prepared but
  **not yet filled**, so no convention-relative correctness is reported here.
- No user study was run. No claim is made about human performance.
- The case studies are researcher-driven walkthroughs of recorded data.

## 1. Run integrity

| Check | Result |
|---|---|
| Original code (O) reconstructed. | Its digests match the first protocol. All 5 original prediction files replay byte-identical (`summary/original_replay_check.json`). |
| Revised (R) live inference | 23 cases, 0 errors after one predeclared retry. *mammotab-lincoln* first failed because the provider returned truncated JSON; the retry asked only the unrecorded keys. |
| Offline replay | Deterministic for O (140 rows) and R (455 rows), with no mismatches (`summary/replay_{O,R}.json`). |
| Gold isolation | `app.evaluation.reference_gold` is never imported by inference, replay or harness processes (asserted). Gold is read only by `score_r1.py` and `review_hits_r1.py`, after all inference. |
| Restricted text | Only Reddit EL and MAmmoTab were sent to the provider, and `provider_policy` is asserted per case. No AIDA or MSNBC text was sent. |
| API compile = offline replay (R) | 23 of 23 cases (`raw/api_checks.json`). |
| Authorized plan = preview (drafts saved as decisions) | 23 of 23 cases, including the 2 NIL drafts. |

## 2. Comparison: O (original) vs R (revised)

Development consists of the first evaluation's 14 held-out cases plus 5 development cases. These were used to diagnose
F1–F5. Held-out consists of the 9 new cases, selected label-blind. The definitions come unchanged from
`scripts/eurovis/score.py`. Wilson 95% intervals are in `summary/scores.json`.

### 2.1 Benchmark agreement (`summary/scores.json`)

| Split / family | n | Condition | Proposed | Proposal = reference | Erroneous corrected | Correct broken |
|---|---|---|---|---|---|---|
| dev / noun | 113 | O | 36 | 8/17 | 8/32 | 0/11 |
| | | R | 42 | 9/19 | 9/32 | 0/11 |
| | | A_named | 78 | 31/32 | 31/32 | 0/11 |
| dev / pronoun | 42 | O / R | 15 / 20 | 0/1 / 0/1 | 0/1 / 0/1 | — |
| dev / table | 160 | O | 8 | 2/8 | 2/40 | 1/120 |
| | | R | 10 | 2/10 | 2/40 | 1/120 |
| **held-out / noun** | 70 | O | 31 | 0/9 | 0/9 | 6/8 |
| | | R | 24 | 0/8 | 0/9 | 5/8 |
| | | A_named | 52 | 4/15 | 4/9 | 7/8 |
| held-out / pronoun | 12 | O / R | 8 / 6 | — | 0/1 / 0/1 | — |
| **held-out / table** | 58 | O | 8 | 7/8 | 7/22 | 0/36 |
| | | R | 8 | 7/8 | 7/22 | 0/36 |

**Benchmark agreement did not improve.**

- On held-out nouns, neither O nor R corrects any erroneous annotation. Both break most of the 8 that agree with the
  benchmark.
- On held-out tables, O and R are identical.

**Post hoc, the held-out noun disagreements are mostly where the convention and the benchmark draw sense boundaries
differently.**

- 6 of R's 8 scorable proposals are *evidence*. In legal contexts the benchmark links evidence to Q1347572, while the
  convention names the general concept Q176763.
- The other 2 are *president*:
  - one is linked to Donald Trump where the benchmark uses the office Q30461;
  - one is linked to the general concept Q30461 where the benchmark keeps "President of the United States".
- Whether these are errors under the convention is exactly what the adjudication packets ask.

### 2.2 Candidate recall and selection (where P2a found the convention applies)

| Split | O: reference in candidates | R | O: selected the reference when present | R |
|---|---|---|---|---|
| dev, matched (both apply, n=164) | 137/164 | 137/164 | 116/137 | 115/137 |
| held-out, matched (n=63) | **38/63** | **55/63** | 25/38 | 43/55 |
| held-out / table (unmatched) | 34/57 | 43/49 | 25/34 | 42/43 |
| held-out / noun (unmatched) | 13/15 | 12/15 | 1/13 | 1/12 |

- **Recall.** On held-out tables, candidate recall rose sharply. It comes from the `en|mul` label fix (F2). Before the
  fix, entities whose English label is stored under `mul` were dropped as "not in Wikidata".
- **No change in benchmark agreement.** The recall gain did not change benchmark agreement (§2.1). Most of these cells'
  current links already agree, so finding the right candidate mostly confirms a kept link.
- **Selection.** Noun selection when the reference is present remains poor (1 of 12). That is a selection failure, not
  a retrieval one.

### 2.3 Repair actions, abstention and recovery (R)

- **Actions on all 455 occurrences:**

  | Action | Count |
  |---|---|
  | keep | 213 |
  | set_entity | 108 |
  | withhold | 132 |
  | set_nil | 2 |

- **Every withholding has a source:**

  | Source | Count |
  |---|---|
  | candidate_missing | 41 |
  | not_represented | 39 |
  | uncertain | 52 |

  No `ambiguous` or `insufficient_evidence` selection abstention occurred.
- **Recovery pass.** It ran 36 times (18 development, 18 held-out) and re-selected 1 occurrence, which has no benchmark
  reference. **The bounded recovery pass had no measurable effect.** The recall gain in §2.2 comes from the label fix,
  not from recovery.
- **NIL.** NIL was proposed twice, both on idioms, as authorization-gated drafts:
  - "lift our game" (no benchmark reference);
  - "make their mark on history" (the benchmark says Q309).

  Whether NIL is correct under the convention is left to `adjudication/packet_r1_nil.csv`. "Referent cannot be
  established" never produced NIL. It produced a withholding.

### 2.4 Intent fidelity (`summary/fidelity.json`; set frozen before inference)

| Subset | Recall of departures | Precision | False-positive rate |
|---|---|---|---|
| Constructed (24) | 15/15 [0.80, 1.00] | 15/17 | 2/9 |
| Authentic, clear (113) | 6/9 [0.35, 0.88] | 6/11 [0.28, 0.79] | 5/104 |

- **Caught.** Every *love* and *history* departure the first evaluation found was caught. Flagged items are withheld from
  P2 until approved, and the default is the reviewer's own words.
- **Missed.** The check missed 3 authentic departures: the *Los Angeles* principle, the *Netherlands* principle, and
  *Netherlands* k3 ("unlinked" vs "stays as it is").
  - A missed usage still reaches P2, but only as a non-binding agent interpretation.
  - Its effect on outcomes was not separately measured.
- **Not checked independently.** The set's labels were written by the implementing assistant before inference. No
  independent human has confirmed them (§5).

### 2.5 Challenge routing (`summary/routing.json`; failure-type set frozen before inference)

- **On the first evaluation's traces:** 11 of 16 correct; 10 of 14 where the trace decides.

  | True source | Correct |
  |---|---|
  | retrieval | 5/5 |
  | insufficient_evidence | 1/1 |
  | intent | 4/7 |
  | semantic | 1/2 |
  | incorrect target | 0/1 |

- **P3 gating.**
  - It reached P3 on 1 of 2 true semantic boundaries.
  - It reached P3 on 1 of 14 non-boundaries (F16, where the concern "outside scope" routes to P3 by rule).
- **F14 label error.** My label assumed Q55 was a candidate. The recorded trace shows it was not, probably because the
  12-candidate cap cut the baseline's link. The predeclared label is kept and counted as misrouted.
- **On R's own traces (harness), the two semantic boundaries route differently.**
  - F13 routes to semantic, so P3 runs.
  - F12 routes to `insufficient_evidence`, because R's P2a now marks it *uncertain*.
  - Routing depends on the trace, so the O-trace and R-trace results differ.

### 2.6 Counterexample refinement on the revised system

- **F13** (*history*, "conversation history"; the reviewer expects no link).
  - The challenge was routed to P3, which returned one narrow exclusion. It reaches only the challenged occurrence, with
    0 extras.
  - The recompile after authorization equals the preview.
  - **But the outcome became "not applicable → keep"**, so the wrong link (Q309) stays. The expected NIL was not
    produced.
  - **Why:** the refinement expresses "the convention does not govern this occurrence", which withholds. It does not
    express "it carries no link". **The refinement was unsuccessful.**
- **F12** (*game*): no P3 (routed to withhold; see §2.5).
- **No-generalization answers.** None occurred in this run (n = 3 P3 calls in total, including the two case studies). The
  appropriateness of P3's no-generalization decisions is **not evaluated**.

### 2.7 Runtime and cost (`summary/runtime.json`; 9 held-out cases, 140 occurrences, live)

| | O | R |
|---|---|---|
| Wall time (excluding Lincoln's retry) | 394.5 s | 439.5 s (+11%) |
| Model calls | 62 | 66 |
| Tokens (input / output / reasoning) | 232,656 / 60,104 / 16,316 | 237,972 / 59,675 / 16,550 |

- **Fidelity check.** It adds one call per interpretation: 52 s on the held-out cases, and 22 calls and 143 s across all
  23 cases.
- **Recovery.** It adds Wikidata searches and at most one re-selection.
- **P3** (F13): 23 s.

## 3. Visual analytics evidence (Phase 3)

**Exact repair and scope accounting.** For every case, the authorized plan equals the previewed plan (§1). For the P3
refinement (F13), the recompile equals the preview, with 0 mismatches.

**Layout stability (`summary/layout.json`).** This was measured in the browser on *history* (12 glyphs), *president*
(30) and *armagh* (22).

| Transition | Glyphs moving more than 1% of the frame | Largest move |
|---|---|---|
| A → B (exact-exception preview) | 0 of all | 0 px |
| Context → Proposed entity → Context (round trip) | 0 of all | ≤ 1 px |
| Inspector open (frame 754 → 414 px wide) | **all** | 0.21–0.25 of the frame (100–124 px) |
| Context → Proposed entity (regrouping, by design) | all | 0.48–0.77 of the frame |

The A/B comparison and the round trip are stable. Opening the inspector rearranges the layout instead of rescaling it.
That is a stability limitation.

**Review suggestions vs priority-only and random (200 draws).** Same budget: 51 suggestions over 23 cases
(`raw/review_eval.json`, `summary/review_hits.json`).

| | Groups covered | Near-duplicate pairs | Outcome kinds | Suggested where R disagrees with the benchmark (post hoc) |
|---|---|---|---|---|
| Suggestions (selector) | 44 | **0** | 43 | 14/24 judged |
| Priority-only | 53 | 30 | 49 | 16/31 |
| Random (mean) | 52.8 | 23.2 | 43.4 | 14.9/32.3 |

- **Redundancy.** The selector removes redundancy entirely.
- **Coverage.** It covers *fewer* groups than either baseline.
- **Disagreements.** It surfaces no more benchmark disagreements in absolute terms. The base rate is 93 of 280.
- **Verdict.** No coverage or error-finding advantage is shown.

**Case studies (`case-studies/`).** These were predeclared in `case-studies/PLAN.json` before any R result was read.
Each is a researcher-driven walkthrough on recorded data. Every walkthrough stops at the preview, and nothing was
authorized.

- **CS-A, *history*.**
  - "my country's history" is now proposed as *history of Taiwan* (Q712602). O had proposed the country, Q865.
  - The idiom "make their mark on history" gets an inspectable NIL proposal, with the existing link shown.
  - Challenging the idiom as "Wrong entity" (the first evaluation's reason: the general sense is meant):
    - is diagnosed as a boundary of the convention's meaning;
    - reaches P3 from a wrong-entity concern, which the original View 4 could not do;
    - P3 proposes the general concept Q309, reaching only the challenged occurrence.
- **CS-B, *love*.**
  - The fidelity-flagged usage ("the object of affection") is no longer binding. "Love Lukaku" is now proposed as the
    general concept *Love* (Q316), not Lukaku.
  - The predeclared challenge ("must not be linked to him") was written against O's proposal.
  - P3 offers a reusable refinement: "verb uses carry no link". It **reaches 8 occurrences, 7 of them not inspected**.
    The exact exception reaches 1.
  - This is the walkthrough's example of a refinement a reviewer should not adopt without inspecting what it reaches.
    The preview shows that reach, and nothing was authorized.
- **CS-C, *game* (F12).**
  - The occurrence is already withheld (current link retained).
  - A "Wrong entity" challenge is diagnosed as "the evidence does not settle it → Withhold". P3 is not offered.
  - The routed action is not shown as an option, because the withhold option appears only for the
    insufficient-evidence concern. Only "Set the right entity" is offered.
  - **This is an interface inconsistency.**

## 4. Claim-to-evidence matrix (Phase 4)

The manuscript (Abstract, Introduction, Sections 3–5) is **not in this workspace**. This audit covers the repository
framing (`ARCHITECTURE.md`, `VIEW_MAP.md`, `docs/decisions.md`) and the Section 6 draft (`../section6_draft.md`). The
statements to check in the manuscript are listed under each claim.

| Claim | Status | Evidence | Unresolved / not evaluated |
|---|---|---|---|
| **1. Intent interpretation.** Repairs are grounded in the reviewer's stated convention. | **Partial** | <ul><li>Authority separation: human, agent, approved, refinement. Only binding requirements reach P2 as binding (tests; decision 305).</li><li>Fidelity check: 15 of 15 constructed and 6 of 9 authentic departures caught, with 5 of 104 false positives.</li><li>The first evaluation's two intent failures (*love*, *history*) are caught and withheld (CS-B).</li></ul> | <ul><li>3 authentic departures were missed, including a table "stays as it is" principle.</li><li>The effect of missed departures on outcomes was not measured.</li><li>The labels have not been confirmed by an independent human.</li><li>*Check in manuscript:* any statement that interpretations "preserve" or "faithfully represent" intent.</li></ul> |
| **2. Contextual inference.** Evidence-constrained candidate selection. | **Partial** | <ul><li>Grounding is preserved: proposals cite verified quotations, and candidates are verified.</li><li>Abstentions are typed.</li><li>Held-out candidate recall: 38 of 63 → 55 of 63 (label fix).</li></ul> | <ul><li>Benchmark agreement did not improve.</li><li>Held-out nouns: 0 of 9 corrected, 5 of 8 broken.</li><li>Recovery: 1 re-selection in 36 runs.</li><li>Noun selection: 1 of 12.</li><li>Convention-relative correctness is **pending adjudication**.</li><li>*Check in manuscript:* any claim of improved linking accuracy.</li></ul> |
| **3. Counterexample-guided refinement.** | **Partial; outcome improvement unsupported** | <ul><li>Challenges are routed by failure source: 11 of 16 on O traces.</li><li>P3 is reachable from a wrong-entity challenge when the source is semantic (CS-A, F13).</li><li>Refinements are scoped and previewed (F13: reach 1, 0 extras).</li><li>Recompile = preview.</li></ul> | <ul><li>F13's authorized refinement did not produce the expected NIL (it withholds instead of unlinking).</li><li>F12 never reached P3 on R's trace.</li><li>View 4 cannot state the expected outcome (§5).</li><li>The appropriateness of P3's no-generalization decisions was not evaluated (n = 0).</li><li>*Check in manuscript:* "counterexamples repair the convention".</li></ul> |
| **4. Visual consequence governance.** | **Supported** for accounting and consistency; **partial** for layout; **unsupported** for review suggestions | <ul><li>Authorized = preview: 23 of 23.</li><li>API = replay: 23 of 23.</li><li>A/B and round trip: 0 displacement.</li><li>NIL is inspectable and authorization-gated.</li><li>The reach of a broad refinement is visible before authorization (CS-B).</li></ul> | <ul><li>Opening the inspector moves every glyph.</li><li>Review suggestions remove redundancy but cover fewer groups, with no more disagreement hits.</li><li>No user study, so effects on reviewers are not evaluated.</li></ul> |

**Original negative findings kept.** All of the first evaluation's negative findings stand (`../section6_draft.md`,
`../limitations.md`):

- A abstains everywhere;
- low table agreement;
- the *love* intent failure;
- P3's limited generalization.

This revision corrects two things, the `mul`-label retrieval bug and the binding status of misread intent, and it adds
typed actions and routing. It does **not** change the benchmark-agreement conclusions.

## 5. Unresolved, failed or not done

- **Independent adjudication:** arranged, not done. The packets are ready:
  - `adjudication/packet_r1_heldout.csv`: 48 blinded X/Y items;
  - `adjudication/packet_r1_nil.csv`: 2 items;
  - `rubric_r1.md`.

  `adjudicated_r1.py` reports "no filled packet".
- **Authentic-header table evaluation not drawn solely from MAmmoTab:** **not met**.
  - BioDivTab's 52 annotated cells all belong to its development case.
  - ToughTables and WikidataTables2024 have no baseline annotations to repair.
  - The held-out tables are new MAmmoTab cases (*armagh*, *lincoln*, *fargo*).
- **Expectation input in View 4:** the API accepts `expected` (NIL, an entity, or "missing"), and the router uses it.
  View 4 sends only the concern and a note.
  - In the interface, a reviewer reaches P3 through "Outside this convention" or through a trace-determined semantic
    diagnosis.
  - Nobody can state "it should carry no link" or "it should be X".
  - The harness numbers in §2.5–2.6 use the API field.
- **Withhold route in View 4:** a wrong-entity challenge diagnosed as insufficient evidence shows no withhold option
  (CS-C).
- **NIL via refinement:** a semantic refinement can exclude an occurrence (keep) but cannot make it unlinked. Unlinking
  still requires the convention's own unlink clause (F13).
- **Independence of the evaluation sets:** the fidelity set (140 statements) and the failure-type set (16 items) were
  labelled by the implementing assistant, not by the provider model, before inference. Independent human confirmation is
  still needed.
- **Labelling and retrieval caveats:**
  - The F14 label error is kept as declared.
  - The 12-candidate cap may cut a baseline's own link (F14); this is not investigated further.
- **Provider failure:** truncated JSON on *mammotab-lincoln*, retried once.
- **Capture-script fixes:** the case-study spec waited on elements that a withheld or non-P3 outcome does not render.
  - It was fixed and CS-B and CS-C were rerun.
  - CS-B's P3 answer was recorded on the first attempt and replayed, so no model output was resampled.
- **Pre-existing test failure:** `SourceContextExplorer.test.tsx` fails (stale, not caused by this revision).
