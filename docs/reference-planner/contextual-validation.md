# Focused validation: intent-grounded, counterexample-guided contextual repair

Live runs on 2026-11-11 (gpt-5.6-sol, reasoning effort low; live Wikidata), recorded for offline replay. The
**audit** (decisions 286–290) supersedes the first report where they differ. Its sections are below.

| File | What it holds |
|---|---|
| `contextual-audit.json` | Both pipelines replayed offline on one snapshot, one outcome class per occurrence, post-hoc gold |
| `contextual-variance.json` | Identical inputs re-read twice: run-to-run flips |
| `contextual-validation.json` | The first live runs (readings, quotations, candidates, selections per occurrence) |
| `screenshots/people-*.png` | The Case B browser walkthrough (`frontend/e2e/people-walkthrough.spec.ts`) |

Recorded answers live in `backend/tests/fixtures/{kg,contextual,conventions/contextual}`. Gold is read only by the
validation and audit scripts, after inference.

## 1 · Script-only versus contextual, reconciled

Same convention, same reading, same pinned Wikidata snapshot; the contextual pipeline adds recorded P2 answers. The
replay is complete: 0 unanswered, 0 KG gaps. Each row sums to the population.

| Case | Pipeline | Proposed | Already target | Does not apply in context | Abstains (uncertain) | Abstains (no candidate) | Abstains (no target resolved) |
|---|---|---|---|---|---|---|---|
| Reddit "he" (42) | script-only | 0 | 0 | 0 | 0 | 0 | 42 |
| | contextual | 24 | 0 | 12 | 2 | 4 | 0 |
| Reddit "money" (25) | script-only | 22 | 3 | 0 | 0 | 0 | 0 |
| | contextual | 1 | 1 | 23 | 0 | 0 | 0 |
| Reddit "people" (58) | script-only | 22 | 36 | 0 | 0 | 0 | 0 |
| | contextual | 19 | 31 | 4 | 4 | 0 | 0 |
| BioDivTab (52) | both | 52 | 0 | 0 | 0 | 0 | 0 |

**Reddit "people": 0 then 22.** The 0 came from the earlier described reading, "P31 = people". Live Wikidata
returns 5 entities for it, so all 58 abstain with "5 entities satisfy the target rule". This is reproduced and pinned.
The 22 comes from the named reading (people, Q2472587), which decision 279 introduced. Both readings were evaluated on
one snapshot. The planner did not change.

## 2 · Reddit "he" against held-out references

- **Coverage.** The held-out reference is the 2-of-3 annotator majority. It labels only 3 of the 42 "he" spans; 38
  were marked by a single annotator. So the benchmark's own majority does not link most pronouns, and agreement with
  it cannot validate this convention.
- **Withdrawn claim.** The earlier "22 of 24 match gold" counted agreement with a single annotator's vote. It is not a
  gold result.
- **The three majority-labelled occurrences:**
  - `reddit:comment:dxh7o21:0` ("I'm hoping he magically appears on the news…"): an **incorrect proposal**. The model
    took Sean Hannity from the thread title; the majority says Michael Avenatti.
  - `reddit:comment:epbiabg:2` and `reddit:comment:es85eci:1`: **withheld**. The span is "he" inside "the president" and
    "the mayor"; the majority label belongs to that noun phrase.
- **Span misalignment.** All 12 "does not apply" judgments are exactly the 12 spans that sit inside a longer word:
  "t[he]", "w[he]re", "w[he]n". The population has a span-alignment defect, and the contextual stage refused every
  such span.
- **Other mismatch.** In `reddit:comment:duapk27:0` the single annotator linked a Wikipedia section; the proposal is
  the coach, Aaron Feis.
- **Gold isolation.** `tests/test_gold_isolation.py` covers every module under `app/`, the request builders send no
  panel or annotator source, and the review fixtures hold no panel.

## 3 · Attributable A/B after a counterexample

- **Variance.** Re-reading the same 58 "people" occurrences with identical inputs flips 7 and then 9 applicability
  judgments. The target never flips.
- **The first Case B run.** All 7 of its "additional affected" occurrences are in that unstable set: `dug48iq:2`,
  `dxkob7y:4`, `dxq3q6i:7`, `dy5y0m0:5`, `dz1e4p5:16`, `ec1vyue:7`, `ed8b1m5:1`. None is a direct address. That run also
  set the accepted examples only after the baseline compile.
- **Now.** A refinement that only adds requirements keeps every pinned judgment and checks only the occurrences that
  applied against the addition. Any other change re-reads everything, and the preview says so. The authorized
  recompile reuses the same checks.

## 4 · Case B in the browser (Reddit "people", "Get a grip, people.")

The convention is authorized with accepted examples `dtjksyp:0` and `dvgy2la:4`.

- **Baseline:** 17 repairs (48 apply, 6 do not apply, 4 uncertain).
- **Challenge:** View 4 challenges `reddit:post:7p0qjq:1` with no feedback text.
- **P3:** adds one exclusion, "a contextually bounded audience directly addressed as 'people' counts as a specific
  group".
- **Check:** it addresses the counterexample, keeps both accepted examples, and is grounded and executable.
- **Re-inference:** 48 judgments checked and 10 kept as pinned.
- **Partition:** 1 repair change (the challenged occurrence), 0 scope-only, 0 unresolved, 57 unchanged.
- **Authorized:** 16 repairs. The authorized result equals the preview, with 0 new model calls.

There are no additional affected occurrences, so the "seven" of the first run do not appear.

Screenshots:
1. `people-1-view3-reading`
2. `people-2-initial-proposals`
3. `people-3-occurrence-card`
4. `people-4-refinement-preview`
5. `people-5-view3-review`
6. `people-6-authorized`

Since decision 298 the browser walkthrough asks P3 as soon as the challenge is recorded (no "Ask the AI" click); the
rest is as above, including View 3's review and authorization. The review-suggestion walkthrough
(`e2e/review-suggestions.spec.ts`) challenges a suggested occurrence (`reddit:post:7yez56:0`): without a note P3 found
no generalization; with the note "a population bounded by a place" it proposed one reusable exclusion reaching
`7yez56:0` and `bg3b50:3`, and the recompiled proposal changed exactly those two.

## 5 · Is the vocative restriction meaningful?

- **Checks.** 47 of the 48 checks are "not excluded", each with a reason, for example "refers descriptively to
  trustworthy persons… not direct address". A scan of all 58 contexts finds no other direct-address use.
- **Generality is untested here.** The rule reaches nothing beyond the challenged occurrence, so on this data its
  consequences equal an exact exception.
- **It departs from the benchmark.** The held-out majority links "Get a grip, people." to *people*.
- **The justification is interpretive.** P3 justified the restriction by widening the convention's "specific
  group" exclusion to an unnamed addressed audience. The reviewer has to own that step.
- **It is not established by syntax.** Sharing a syntactic feature (comma before, full stop after) would not
  establish the distinction, and none was used.
- **Earlier phrasings.** Two earlier challenge phrasings were refused (`no_generalization`): "citizens of one country"
  on `reddit:post:8ejz8f:0`, and "a person the comment never names" on Reddit "he".

## Remaining limitations

- Run-to-run variance remains wherever a reading is genuinely re-read: a new target or a changed requirement. The
  partition shows those changes but cannot separate them from the edit.
- The "he" population needs span repair before it can measure pronoun resolution, and its benchmark labels few
  pronouns.
- Hint search over-fetches homonyms. The candidate set is bounded at 12.
- Restricted datasets (AIDA, MSNBC) get no contextual inference and no AI refinement without explicit authorization.
  Their P1 reading is built from the convention text and field names only.
