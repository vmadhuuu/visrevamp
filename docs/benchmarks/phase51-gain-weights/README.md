# MammoTab queue weights for propagation gain

This change affects the live queue (decision 158). It replaces the MammoTab View 1 priority weights,
which were risk-oriented, with weights oriented toward propagation gain, and raises the curated
shortlist from six to nine candidates per review type. ToughTables and BioDivTab keep the original
weights because there is no outcome evidence for them.

## Why the weights changed

[Phase 47](../phase47-final/) attributes 2,590 of its 2,969 net corrections to one-sided
populations: GRASP is consistently wrong across most occurrences of one mention. The original
weights gave 0.40 to recurrence and source-table spread, and only 0.05 to the stored label-free
risk score. On the 1,339 development tasks, a logistic diagnostic of "this task yields any
recorded gain" puts almost all of its weight on two components:

| Component | Development coefficient | Original weight | Gain weight |
|---|---:|---:|---:|
| prediction disagreement | 3.446 | 0.20 | **0.40** |
| existing risk | 3.668 | 0.05 | **0.40** |
| candidate ambiguity | 0.609 | 0.15 | 0.10 |
| recurrence | 0.493 | 0.20 | 0.05 |
| candidate coverage gap | 0.414 | 0.10 | 0.05 |
| source tables | −0.479 | 0.20 | 0 |
| contextual diversity | −0.813 | 0.10 | 0 |

The gain weights are a rounded, non-negative version of that shape. They are a transparent
ordering, not a fitted model, and not calibrated confidence. A logistic fit on a different hash split
gave the same two dominant components.

## Results

These use the Phase 50 split: 877 held-out tasks, none used to choose the weights. Outcomes are
recorded Phase 47 simulator results. A task without a session counts as zero gain and still costs
two judgments.

**Held-out, ready-first.** This follows Phase 50's protocol: take each ranking's top 60, drop tasks
the app's opportunity builder marks not `repair_ready`, then spend two judgments per task.

| Judgments | Original net / harm | Gain net / harm | Phase 50 learned utility |
|---:|---:|---:|---:|
| 4 | 5 / 0 | **22 / 0** | 1 / 0 |
| 10 | 8 / 0 | **35 / 0** | 4 / 0 |
| 20 | 24 / 0 | **38 / 0** | 20 / 0 |
| 34 | 52 / 0 | **64 / 0** | 54 / 0 |

`repair_ready` share of the top 60: original 58, gain 49. Gain-ordered tasks lack contextual
contrast more often. Phase 50's learned utility had the same problem, worse: 34 of 60 ready.

**Live Recommended shortlist.** This builds the actual first-load queue on a database copy and
counts only the `repair_ready` tasks the frontend shows. Development tasks are in-sample for the
weights, so read the held-out columns.

| Weights | Per type | Visible | Held-out tasks | Held-out net / harm | Development net |
|---|---:|---:|---:|---:|---:|
| original (previous live) | 6 | 17 | 9 | 21 / 0 | 13 |
| original | 9 | 24 | 13 | 36 / 0 | 16 |
| gain | 6 | 11 | 7 | 24 / 0 | 13 |
| **gain (new live)** | **9** | **18** | **12** | **58 / 0** | 33 |

With six per type the gain weights leave only 11 visible tasks. Nine per type restores a list
about as long as before. Building 27 regions instead of 18 took 11.8 s versus 11.4 s end to end
on this machine, including the database copy.

## Caveats

- **The simulator is an upper bound.** Every outcome assumes an oracle reviewer (decision 120).
  These numbers rank queues against each other; they don't predict what a human reviewer will
  achieve.
- **The queue was never part of the Phase 47 headline.** That run selected its 923 populations
  using gold labels. This study measures label-free ordering against those recorded outcomes.
- **Single populations dominate small budgets.** At 4 judgments, 21 of the gain ranking's 22 net
  come from one task (`sep`).
- **One gap is not addressed.** Errors that GRASP makes consistently across occurrences, with no
  self-disagreement, still score low under both orderings. Surfacing them needs another signal,
  such as a second system's disagreement.

## Reproduce

From `backend/`, with the existing environment and data:

```bash
.venv/bin/python ../docs/benchmarks/phase51-gain-weights/evaluate.py
```

The script writes `results.json`, including each live shortlist. Workers run against temporary
SQLite copies, and the workspace database is opened read-only.
