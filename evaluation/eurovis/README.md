# VisRevamp EuroVis evaluation package

This package holds the evaluation for Section 6. No user study was conducted. Every model answer and
every Wikidata answer the results depend on is recorded here, so all tables can be recomputed offline.

## Contents

| Path | What it holds |
|---|---|
| `AUDIT.md` | The pre-experiment audit: what can be measured, the integrity findings, and the comparisons each dataset supports |
| `protocol.json` | The frozen protocol: code digests, model, prompt versions, case splits, convention templates and scoring rules. Any amendments are listed at its end |
| `recorded/readings/` | One frozen reading per held-out case: intent + P1 output, with provenance |
| `recorded/kg/` | The Wikidata snapshot each case read, used for every replay |
| `recorded/contextual/`, `recorded/contextual-run2/` | P2 answers by dependency key. Run 1 is the primary result; run 2 measures variance only |
| `recorded/refinement*/` | The 6.2 recordings: P2 under accepted examples, P3 answers, and extra KG answers |
| `recorded/usage/` | Per-call tokens and latency, and the logs of the live runs |
| `raw/predictions_{A,B,B_run2}.jsonl` | Per-occurrence predictions and planner decisions on the held-out cases. They contain no references |
| `raw/dev_predictions_{A,B}.jsonl` | The same for the development cases, replayed from earlier recordings |
| `raw/references.jsonl` | The withheld references. Written only by `score.py`, after inference |
| `raw/refinement_6_2.json` | Each 6.2 scenario: the baseline, the deterministic options, P3, the authorized recompile, and the preview comparison |
| `summary/` | The summary tables, with numerators/denominators, Wilson intervals and variance, plus the reliability and runtime tables |
| `adjudication/` | The rubrics and the blinded packets for independent human reviewers. **They are not filled in** |
| `failure_taxonomy.md`, `case-studies/`, `section6_draft.md`, `limitations.md` | The written deliverables |

## Reproducing

Run from `backend/`. Steps 2 onwards are offline and deterministic.

```bash
# 1. LIVE, once. Already done; rerunning asks only what is not yet recorded.
.venv/bin/python -I scripts/eurovis/infer.py
# 2. Offline replay. It writes raw/predictions_*.jsonl and checks replay determinism.
.venv/bin/python -I scripts/eurovis/replay.py
# 3. Select the 6.2 counterexamples, without reading gold.
.venv/bin/python -I scripts/eurovis/review_sheet.py > ../evaluation/eurovis/adjudication/review_sheet_B.md
# 4. 6.2. Replays recorded answers; anything missing is asked live once and recorded.
.venv/bin/python -I scripts/eurovis/refine.py
# 5. The A_named deterministic baseline (amendment; no model).
.venv/bin/python -I scripts/eurovis/named_baseline.py
# 6. Post-hoc scoring. This is the only step that reads gold.
.venv/bin/python -I scripts/eurovis/score.py
# 7. Reliability, runtime and fault injection.
.venv/bin/python -I scripts/eurovis/reliability.py
# 8. Blinded packets for independent reviewers. Score filled copies with adjudicated_score.py.
.venv/bin/python -I scripts/eurovis/packets.py
.venv/bin/python -I scripts/eurovis/adjudicated_score.py
```

Case-study screenshots:

```bash
cd frontend && npx playwright test -c playwright.eurovis.config.ts
```

This replays `recorded/ui-kg` and `recorded/ui-replay`, which merge the 6.1 and 6.2 recordings. The provider key is blanked.

## Status of each deliverable

| Deliverable | Status |
|---|---|
| Manifest (datasets, cases, models, conventions, snapshots, licensing) | `protocol.json` + `AUDIT.md` |
| Raw results | `raw/` |
| Summary tables | `summary/6_1_repair_quality.md`, `6_2_refinement.md`, `6_3_reliability.md` |
| Failure taxonomy | `failure_taxonomy.md` |
| Case studies | `case-studies/README.md` and 11 screenshots |
| Section 6 draft | `section6_draft.md` |
| Limitations and implications | `limitations.md` |
| **Independent adjudication** | **NOT DONE.** It needs human reviewers: `adjudication/packet_6_1_reddit.csv` (155 items) and `packet_6_2_refinements.md` |
| **Author confirmation of the 6.2 challenge reasons** | **NEEDED.** The authors' AI assistant chose and worded them (`scenarios_6_2.json`) |
