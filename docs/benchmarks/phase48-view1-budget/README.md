# View 1 Recommended budget replay (2026-09-29)

## Question

What does the current View 1 **Recommended** order yield when opened tasks receive the frozen
HarmonyGNN + R1 repair outcomes, with two simulated reviewer judgments charged per task?

## Method

`evaluate.py` reads the current MammoTab25 review queue from the workspace's SQLite database,
using the same persisted opportunity ordering and `repair_ready` filter as View 1. It checks the
persisted 18-task shortlist against `_mammo_specs` and `_select_mammo_review_specs`, then matches
normalized mention names to the per-population outcomes in Phase 47 `results.json`. The script
opens tasks in displayed priority order and counts **every** task as two judgments. A task without
a Phase 47 repair session contributes zero; it is still charged. No gold label enters View 1's
priority score. Gold is used only in the already-recorded Phase 47 reviewer simulation and to
measure outcomes here. The database is opened read-only; no repairs are applied.

The Phase 47 baseline has 64,272 correct of 84,907 predictions, F1 = 0.756969. Coverage stays
100%, so full-corpus precision, recall and F1 all equal `(64272 + net) / 84907`.

Of 2,216 eligible View 1 tasks, 731 match a Phase 47 repair session. The category-balanced
shortlist has 18 tasks; one is `not_repair_ready`, so Recommended actually displays **17**. Of
those 17, 13 have a recorded Phase 47 session. The queue's recorded results are:

| Judgment budget | Used | Tasks opened | Wrong→correct | Correct→wrong | Net | Corpus P = R = F1 | F1 gain, percentage points |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 2 | 2 | 1 | 3 | 0 | +3 | 0.757005 | +0.0035 |
| 4 | 4 | 2 | 5 | 0 | +5 | 0.757028 | +0.0059 |
| 6 | 6 | 3 | 8 | 0 | +8 | 0.757064 | +0.0094 |
| 10 | 10 | 5 | 10 | 0 | +10 | 0.757087 | +0.0118 |
| 15 | 14 | 7 | 16 | 0 | +16 | 0.757158 | +0.0188 |
| 20 | 20 | 10 | 19 | 0 | +19 | 0.757193 | +0.0224 |
| 30 | 30 | 15 | 22 | 0 | +22 | 0.757228 | +0.0259 |
| 34 | 34 | 17 | 34 | 0 | +34 | 0.757370 | +0.0400 |
| 36 | 34 | 17 | 34 | 0 | +34 | 0.757370 | +0.0400 |

At 15 judgments, the eighth two-judgment session is incomplete. At 36, Recommended is exhausted,
so two judgments remain unused. Across all 17 tasks, 38 predictions change: 34 wrong→correct,
four wrong→wrong, and zero correct→wrong.

## What the queue comparison shows

A uniform random draw from the **same 2,216 eligible View 1 tasks** has expected net benefit
`budget / 2 × 2657 / 2216`. At 20 judgments this is **12.0** corrections against Recommended's
**19**. At 34 judgments it is **20.4** against **34**. In 20,000 seeded random draws per budget,
20.7% of 10-task draws reached at least 19, and 14.9% of 17-task draws reached at least 34.
Thus the current queue has higher observed yield than the eligible-pool random mean, but this
single queue does **not** establish a reliable advantage. The comparison also benefits from
Recommended's readiness filter, whereas random eligible tasks are not opened to assess readiness.

Within the 17 displayed tasks, random ordering would yield an expected **20** net corrections at
10 tasks; the actual first 10 yield **19**. The present *ordering* therefore shows no low-budget
advantage over random order within its own shortlist. The modest gain over the broad eligible pool
comes from curating the shortlist, not from putting its highest-score tasks first.

The headroom is large but retrospective: selecting the best 10 outcomes from the 2,216 eligible
tasks **with knowledge of their gold-scored yields** would produce 309 net corrections. It is an
oracle upper bound for these frozen outcomes, not a deployable queue result. High-yield tasks such
as `RPI` (54), `Walgett` (34), and `West Point` (32) are eligible but absent from Recommended.
This explains the gap without justifying tuning the queue on held-out outcomes.

## Interpretation and limits

- This is a **retrospective order replay**, not a user study or a live click-through. Phase 47
  assumes an oracle reviewer who immediately selects the gold entity and supplies one accurate
  teaching judgment. Real reviewers can take longer, abstain, or make mistakes.
- A task without a Phase 47 session is scored as zero. That means *no recorded outcome under the
  Phase 47 protocol*, not proof that the task is irreparable. All opened tasks still cost two
  simulated judgments, including these four zero-yield Recommended tasks.
- Phase 47 measured one correction per mention population. The live interface may allow other
  choices or teaching sequences; those are not simulated here. The live HarmonyGNN inference
  path has a separate parity check, but this replay uses Phase 47's frozen outcomes.
- Some queue tasks and Phase 47 outcomes belong to the encoder's development split. The displayed
  full-corpus curve is therefore a description of this queue, not an out-of-sample performance
  estimate. A queue redesign must be selected on development data and tested once on held-out data.
- Recommended's current cap is 18 tasks, only 17 ready. Larger budgets require an explicit
  extension into Explore, with a separate order and evaluation protocol.

## Reproduce

```bash
cd backend
.venv/bin/python ../docs/benchmarks/phase48-view1-budget/evaluate.py
```

The script writes `results.json`, including the exact queue and budget curve, and
`eligible-tasks.csv`, including the full eligible-pool snapshot and frozen outcome for each task.
