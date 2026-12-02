# EuroVis revision 1 package

This is one bounded revision cycle on top of the first evaluation (`../`, unchanged). Read these first:

- `PLAN.md`: the audit findings F1–F5 and the plan;
- `protocol.json`: frozen before any revised inference;
- `RESULTS.md`: the results, failures, and claim-to-evidence matrix.

## Contents

| Path | What |
|---|---|
| `original_code/` | The original planner package and API, reconstructed with matching digests (`SHA256SUMS`). This is condition O. |
| `protocol.json` | Digests, prompt versions, conditions (O, R, A_named), splits, case inputs, recovery trigger, NIL rule, measures, gold policy, stop rules. |
| `selection_reddit.json`, `selection_mammotab.json` | The label-blind held-out selection. The new cases are ranked after the existing ones. |
| `sets/intent_fidelity.json` | 140 interpretation statements (116 authentic, 24 constructed) with expected verdicts. Frozen before inference. |
| `sets/failure_types.json` | 16 challenge items with their true failure source, including semantic boundaries and controls. Frozen before inference. |
| `recorded/{O,R}/` | Readings, P2 answers, Wikidata snapshots, usage logs. `recorded/R/api/` holds the harness's P3 answers. `recorded/R/ui-casestudy/` holds the case studies' recordings. `recorded/logs/` holds the run logs. |
| `raw/` | Predictions per condition, API and authorization checks, review-simulation inputs and outputs, and post-hoc references. |
| `summary/` | Replay checks, scores, fidelity, routing, layout, review hits, runtime, adjudication status. |
| `adjudication/` | Blinded packets for two independent human reviewers, the key (do not open before adjudicating), and the rubric. |
| `case-studies/` | The predeclared plan, what the interface showed (`observed.json`), and screenshots. |

## Reproducing (offline from the recordings unless noted)

```bash
cd backend
.venv/bin/python -I scripts/eurovis/revision1/check_original_replay.py      # O reproduces the first evaluation
.venv/bin/python -I scripts/eurovis/revision1/infer_r1.py O|R [case...]    # LIVE once (done); asks only unrecorded keys
.venv/bin/python -I scripts/eurovis/revision1/replay_r1.py O|R             # deterministic replay -> raw/predictions_*.jsonl
.venv/bin/python -I scripts/eurovis/revision1/fidelity_eval.py             # intent-fidelity set
.venv/bin/python -I scripts/eurovis/revision1/routing_eval.py              # failure-type set (O traces)
.venv/bin/python -I scripts/eurovis/revision1/refine_r1.py                 # API compile = replay, routed challenges, P3, authorization = preview
.venv/bin/python -I scripts/eurovis/revision1/make_ui_replay.py            # browser recordings
.venv/bin/python -I scripts/eurovis/revision1/packets_r1.py                # blinded packets (no gold)
.venv/bin/python -I scripts/eurovis/revision1/review_input.py
(cd ../frontend && npx vite-node eurovis-capture/review_eval.ts)           # review suggestions vs priority-only / random
.venv/bin/python -I scripts/eurovis/revision1/score_r1.py                  # FIRST gold read (post hoc)
.venv/bin/python -I scripts/eurovis/revision1/review_hits_r1.py            # post hoc
.venv/bin/python -I scripts/eurovis/revision1/runtime_r1.py
.venv/bin/python -I scripts/eurovis/revision1/adjudicated_r1.py            # after reviewers fill the packets
cd ../frontend
npx playwright test -c playwright.eurovis-r1.config.ts                     # layout (replay only, no key)
cp -R ../evaluation/eurovis/revision1/recorded/ui-replay ../evaluation/eurovis/revision1/recorded/R/ui-casestudy  # first time only
npx playwright test -c playwright.eurovis-r1-cs.config.ts                  # case studies (recorded P3 replays)
```

## Status

- **Done:** O and R inference and replay; fidelity and routing evaluations; API and authorization checks; scoring;
  review simulation; layout; 3 case studies; claim-to-evidence matrix.
- **Not done:**
  - Independent human adjudication is arranged but not done.
  - The non-MAmmoTab authentic-header table set was not possible (see `RESULTS.md` §5).
- Nothing in this package was committed.
