# ConVera final evaluation (EuroVis): status 2026-11-30

**State:** the implementation, conventions and protocol are frozen (protocol 2026-11-29T16:42Z; harness amendments
A-1 to A-4). Held-out inference is recorded (176 B2 rows). The 6.2 experiment has been run against **AI references,
unvalidated** (amendment A-3: blind Claude annotators, not confirmed by the author). The first run had a harness defect
and was discarded and re-run (amendment A-4, `CONFIRMATIONS.md` section 11).

**Reference policy:** FINAL (approved 2026-11-29 with four clarifications).

**Optional, author:** confirming the references on `references/review.html` would turn "AI references, unvalidated"
into author-confirmed references (section 10 of `CONFIRMATIONS.md` gives the switch).

## Deliverables

| # | Deliverable | Where | State |
|---|---|---|---|
| 1 | Corrected Section 6.1 table | `section6_1/table_6_1.tex` (and `.md`), `section6_1/CORRECTIONS.md`, `section6_1/results_6_1.json` | Done. Every draft number reproduces; the labelling fixes are listed. |
| 2 | Implementation changes | `CHANGES_AFTER_ORIGINAL.md`, `docs/decisions.md` 318 | Done; frozen (`protocol.json → code_digests`, 16 files) |
| 3 | Population inventory | `population/` (exposure, splits, docids, exposed target ids) | Done |
| 4 | Human annotation sheets | `references/R_governor.csv` (58), `references/R_liberal.csv` (118), `references/review.html` | Final policy; blank |
| 5 | Frozen protocol | `protocol.json` | Prepared; `experiment.py freeze` after the AUTHOR items |
| 6 | 6.2 comparative results | `summary/experiment.json`; `section6_2/` tables 6.2 and 6.2b, `contrast_6_2.json` | Run (A-4 re-run); AI references, unvalidated |
| 7 | Case-study outcomes and screenshots | `case-studies/PLAN.json`, capture spec `frontend/eurovis-capture-final-eval/` | BLOCKED: needs the recorded runs; the workflow draft on "power" exists |
| 8 | Claims supported / not supported | `CLAIMS.md` | Done for the existing evidence; 6.2–6.4 rows pending |

## Populations

- **Governor.** 81 author-linked mentions in 61 Mewsli-9 articles. 17 articles (23 mentions) are development-exposed:
  they are exactly the development case `mewsli9-en-governor`. The evaluation case `mewsli9-en-governor-eval` holds 58
  mentions in 44 articles. The split is by article: 32 derivation / 26 test.
  - Only the 61 articles were extracted (`--docids`).
  - Local ReFinED reproduces the earlier links exactly on the 463 overlapping mentions.
- **Liberal.** 322 round-1 cells in 14 tables. The 8 tables used by fixtures or evaluations are excluded. The evaluation
  case `mammotab-liberal-eval` holds 118 cells in 6 tables, 12 of them occurrence-exposed (106 held out). The split is by
  table: 55 / 51 held out.
  - No party-column header verifies, so the headers stay empty.
  - The three WA tables' captions are withheld, because their source alignment does not verify.
  - Jurisdiction cues remain in the shown rows ("western australian state election, 1993", "WA Liberals"; neighbouring
    "LPC" / "Canadian Liberals" rows), so **Liberal is kept and Labor is not needed** as the backup.
  - Limitation: GRASP already agrees with the benchmark on 111 of 118 cells, so this case tests preservation more than
    repair.

## Evaluation design (summary; full rules in `protocol.json`)

- **S1** instance-only; **S2** fixed-scope propagation; **S3** S2 with matched verification (V = 2); **S4** unguarded LLM
  refinement; **S5** ConVera verified refinement.
- 25 seeds, one shared permutation of the derivation split; the budget is the derivation size.
- **Held out:** test references are read only by scoring. Test contexts are read only after an interpretation is frozen:
  - P1 is proposed on the derivation view;
  - S4/S5 refine, preview and accept on the derivation view;
  - frozen interpretations are then compiled on the test view.
- **Reported:** counterexample resolution; beneficial, harmful, lateral, preservation, applicability-only, unresolved and
  unchanged test outcomes; verification judgments; failed previews and rejected refinements; change causes against the
  re-inference control (2 salted replicates).
- **Outcome vs decision:** annotation outcome agreement and semantic decision agreement are reported separately
  (amendment A-2).
- **Populations:** Governor and Liberal are reported separately and jointly.
- **Pre-registered contrast:** S5 vs S3 on harmful test changes. Seed-bootstrap intervals describe variability across
  review orders, not population-level generalizability.

## Run order

1. **AUTHOR:** answer the decision points in `conventions_draft.json` (as `ANSWER: …`), set `_status` to start with
   FINAL, then `backend/.venv/bin/python -I backend/scripts/eurovis/final_eval/fe.py freeze-conventions`.
2. **AUTHOR:** decide both sheets on `references/review.html` → `annotation_sheets.py apply <export.json>`. (The
   reference policy is already FINAL.)
3. `experiment.py freeze` (refuses until steps 1–2 are done).
4. Inference (needs provider authorization for Mewsli-9):
   - `REFERENCE_PROVIDER_AUTHORIZED_DATASETS=mewsli9-en-eval infer.py`
   - then `fe.py replay_fs.py` (B2, replayed twice).
5. `experiment.py run` and `experiment.py control`, with the same environment variable.
6. Case studies: fill `case-studies/PLAN.json` by its predeclared rule, then capture with
   `frontend/playwright.eurovis-final-eval.config.ts` (replay only) and `make_workflow_figure.py CS-governor`.

Every command runs from `backend/` with `.venv/bin/python -I scripts/eurovis/final_eval/<script>`.
