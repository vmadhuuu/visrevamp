# View 1 priority and HarmonyGNN teaching probe

This is an **exploratory offline study**, not a change to the View 1 queue or
View 5 propagation. It follows the [actual View 1 replay](../phase48-view1-budget/results.json)
and the [second teaching case replay](../phase49-teaching-selection/results.json).

## What was tested

The queue prototype estimates expected net repair from the seven label-blind
priority components already shown in View 1, occurrence count, and review type.
It fits a two-stage gradient boosting model using development outcomes only.
Five development folds choose the queue variant. `evaluate.py` saves exact
rankings and curves in
`results.json`.

Crucial accounting: the Phase 47 cache builder scans all mention populations
and creates a session only when its frozen protocol can construct one, including
an eligible wrong cell, a valid non-NIL correction, and a graph. A missing session contributes
**zero under that simulator** and still costs two judgments when its task is
opened. This says nothing definitive about what a human could repair. The
primary full-protocol diagnostic includes all 2,216 View 1 eligible tasks
(1,339 development, 877 held-out). A separate session-conditional diagnostic
includes only the 731 tasks with sessions (443 development, 288 held-out);
its more optimistic curve is **not** a live queue estimate.
All Phase 47 outcomes also assume the simulated reviewer supplies the correct
first correction and second response; measured human accuracy and review time
remain unknown.

The propagation prototype keeps the frozen encoder, graph, first correction,
operating point, and two-judgment budget. It asks the second reviewer question
at a high-influence case inside the provisional one-sided repair proposal.
Gold supplies the answer **after** that case is chosen. `../phase49-teaching-selection/evaluate.py`
contains the policy and exact replay. Its "Teach Next like" comparator is an
approximation, not a claim to reproduce every live UI detail.

## Results

Actual current View 1 Recommended order, with no-session tasks charged as
opened tasks with zero gain under the frozen simulator:

| Reviewer judgments | Recorded net corrected | Correct-to-wrong | Corpus CEA F1 |
|---:|---:|---:|---:|
| 2 | 3 | 0 | 0.757005 |
| 4 | 5 | 0 | 0.757028 |
| 6 | 8 | 0 | 0.757064 |
| 10 | 10 | 0 | 0.757087 |
| 20 | 19 | 0 | 0.757193 |
| 34 | 34 | 0 | 0.757370 |

The full-protocol diagnostic uses the same 877 historically inspected held-out
eligible tasks in each column. It includes no-session tasks and charges two
judgments per opened task. The first comparison is **before** View 1 readiness
filtering, so it is useful for model diagnosis but not the interface result.

| Judgments | Current score net / harm | Utility queue net / harm | Utility queue + proposal probe net / harm |
|---:|---:|---:|---:|
| 2 | 2 / 0 | 0 / 0 | 0 / 0 |
| 4 | 5 / 0 | 8 / 0 | 8 / 0 |
| 6 | 6 / 0 | 15 / 0 | 15 / 0 |
| 10 | 8 / 0 | 18 / 0 | 27 / 0 |
| 20 | 22 / 0 | 29 / 0 | 43 / 0 |
| 34 | 36 / 0 | 74 / 0 | 88 / 0 |
| 36 | 37 / 0 | 80 / 0 | 94 / 0 |

The queue model was selected on development folds by net minus three times
collateral damage at 20 judgments. The 43-net combined result at 20 judgments
would correspond to only about +0.00051 absolute corpus F1 on 84,907 CEA
targets if all those edits were applicable. The session-conditional curve is larger
(102 net and 2 harmed at 20 judgments), but it assumes the system can know in
advance which tasks will yield a session. It cannot. Its first held-out task
with the recorded second judgment has -4 net and nine harmed cells.

The more relevant diagnostic runs the app's opportunity builder on each
method's top 60 held-out tasks, removes tasks that fail `repair_ready`, then
spends the same two judgments on each remaining task. Its exact task lists are
in `heldout-current-readiness.json` and `heldout-readiness.json`.

| Judgments | Current score net / harm | Utility queue net / harm | Utility queue + proposal probe net / harm |
|---:|---:|---:|---:|
| 2 | 2 / 0 | 0 / 0 | 0 / 0 |
| 4 | 5 / 0 | 1 / 0 | 10 / 0 |
| 6 | 6 / 0 | 3 / 0 | 12 / 0 |
| 10 | 8 / 0 | 4 / 0 | 18 / 0 |
| 20 | 22 / 0 | 20 / 0 | 34 / 0 |
| 34 | 47 / 0 | 54 / 0 | 65 / 0 |
| 36 | 48 / 0 | 54 / 0 | 65 / 0 |

Thus at 20 judgments the combined prototype gains **12 net cells** over the
current score on this historical held-out replay: about **+0.00014 absolute
corpus F1** if applied. The utility ranking by itself loses two cells at that
budget. This is exploratory, not a projected user-study gain.
On this 84,907-target denominator, a full +0.01 absolute F1 would require
roughly **849 additional net-correct annotations**. Ten two-judgment tasks
would need to average about **85 net repairs each** to reach that mark.

Across all 923 Phase 47 populations, the proposal probe changes net gain from
2,969 to 3,101, with harm rising from 85 to 97. On the 368 held-out populations,
net rises from 1,122 to 1,182 and harm falls from 24 to 20. On the **actual
current View 1 top ten**, net falls from 19 to 16. Therefore a global switch
of the second-case policy is not supported by the low-budget workflow.

## Live feasibility check

`check_readiness.py` passed the proposed full-pool top 18 through the actual
opportunity builder on an isolated SQLite backup. Only **10 of 18** were
`repair_ready`; eight lacked contextual contrast. Four have no Phase 47 session.
Only seven candidates are both ready and have a session; two of the highest
ranked are development tasks whose outcomes were available during model fitting.
Among the top 60 held-out tasks, the utility queue has 34 ready cases versus
56 for the current score. Its learned score is selecting tasks the app cannot
open. The full-pool candidate audit is in `readiness.json`.

## Decision and next experiment

Keep the current live queue and propagation policy. The strongest next test is
to assemble a new *prospective* task set, compute readiness before ranking,
freeze a utility model trained on a disjoint dataset or split, and evaluate
every selected task at fixed budgets even when no repair results. Compare
current score, utility ranking, and utility ranking with proposal probing on
the same tasks. Report net repairs, harmed annotations, actual approvals and
time, plus corpus F1. A reviewer should see estimated repair value and
uncertainty as guidance, with preview and individual approval maintained.

To seek a larger corpus F1 change with few decisions, the mechanism needs
verified safe reach beyond one surface mention. A candidate path is a
hierarchical review of related mentions with a shared semantic correction,
where the reviewer approves each expanded boundary. The prior shared-seed
compiler diagnostic found that naive cross-mention transfer was worse than
exact-context repair, so this is a hypothesis to test, not an established gain.

Related methods motivate these tests: [expected error reduction](https://groups.csail.mit.edu/rrg/papers/icml01.pdf)
for queue utility; [Poisson graph learning](https://proceedings.mlr.press/v119/calder20a.html)
for few-label propagation; [VisGIL](https://link.springer.com/article/10.1007/s00371-022-02648-2)
for visual active-learning guidance; [cVIL](https://www.cg.tuwien.ac.at/research/publications/2024/matt-2024-cvil/)
for easy-case batching and difficult-case review; and [Klie et al.](https://aclanthology.org/2020.acl-main.624/)
for measuring human annotation speed in entity linking.

## Reproduce

From the repository root, with the existing backend environment and data:

```bash
backend/.venv/bin/python docs/benchmarks/phase49-teaching-selection/evaluate.py
backend/.venv/bin/python docs/benchmarks/phase50-priority-selector/evaluate.py
cd backend
.venv/bin/python ../docs/benchmarks/phase50-priority-selector/check_readiness.py
.venv/bin/python ../docs/benchmarks/phase50-priority-selector/check_readiness.py --heldout
.venv/bin/python ../docs/benchmarks/phase50-priority-selector/check_readiness.py --heldout --current
```

The readiness command copies the workspace database to a temporary file and
deletes only that temporary copy after the check.
