# Changes made after the original experiment

**Reference point.** The original experiment is the final study (frozen 2026-11-21), its Mewsli-9 extension E-1 (frozen
2026-11-26), the LLM-judge references (LJ-1, 2026-11-27) and EX-1. Their code was an uncommitted working tree on base
commit 2edf737, identified by the digests in `final-study/protocol.json → code`. Everything below came later. None of it
changes a recorded result: Section 6.1 and the limited-budget simulation keep their recorded numbers.

**Reproduction.** With `REFERENCE_COMPAT_PRE_318=1` the current code replays the final study's 393 B2 rows identically
(all 34 cases, contextual stage run; checked 2026-11-29). Without it, cases whose convention names an entity replay as
"contextual stage unavailable", because their candidate sets, and so their recorded selection keys, would differ.

## 1. System behaviour (decision 318, `docs/decisions.md`)

| Change | File | Why | Effect on earlier packages |
|---|---|---|---|
| An expected entity that was a verified candidate the selection read past is routed to semantic refinement (P3 first, exact correction after) | `refinement.py` `diagnose_one` | Expected-entity boundaries could never reach P3 | Off under the switch |
| `candidate_missing` no longer means retrieval when the expected entity was a candidate | same | 6 misdiagnosed challenges in the 6.2 pool | Off under the switch |
| `no_discrepancy`: the expected outcome already equals the plan; only "unresolved" is offered; P3 refuses | same + `actions_for` | No-op challenges were misread as defects (final-study case study A) | Off under the switch |
| `execution`: an expected NIL where the reading already holds the unlink rule and only the quotation check failed → one-occurrence correction, never P3 | same | Existing condition, failed execution ≠ missing condition | Off under the switch |
| "Keep current" expectations get the exact correction option | `actions_for` | Every diagnosis must be actionable | Off under the switch |
| P3 response carries `failure` (missing_condition / existing_condition / unexecutable_refinement) | `agent_revision` | Separates an interpretation deficiency from a failed execution | Response only; request unchanged, recordings replay |
| Each preview diff carries `cause`; the summary carries `by_cause` | `what_if`, `change_cause` | Separates interpretation-induced change from re-selection | Additive |
| Explicit convention targets are always candidates (contextual targets) | `interpretations.explicit_targets` | The convention's own concept was missing from 38/129 noun candidate sets | Off under the switch |
| `REFERENCE_CONTEXTUAL_SALT` (opt-in) re-asks an unchanged reading | `contextual.py`, `config.py` | The re-inference variability control | None (empty by default) |
| `REFERENCE_COMPAT_PRE_318` (opt-in) | `config.py` | Reproduce pre-318 packages on this code | — |

## 2. Pipelines (no change to existing outputs)

- `text_dataset_bundle.py mewsli9_en --docids --out`: extracts an explicit article list with the same dump, cleaner and
  alignment. The 17 articles shared with the 3000-article subset come out byte-identical.
- `build_table_dataset_fixtures.py --value --tables --case-id [--max-cells] [--exclude]`: a predeclared population mode.
  It keeps cells whose header the source does not verify, and the header stays empty. The default label-blind mode is
  unchanged.
- The table builder's header provenance no longer assumes a verified source exists.

## 3. Interface (display only; no planner, prompt or record change)

- Diagnosis labels for `execution` and `no_discrepancy`.
- Fix cards in the challenge flow show a title, one line and status chips; the AI's rationale is behind "Why". Full
  texts are kept in tooltips. Test ids are unchanged.
- The convention state badge ("Authorized") is removed from the compact convention line in Views 2 and 4. The state
  stays in `data-state` and the tooltip, and View 3 keeps its badge.
- Entity names: the offline label store was refreshed. 927 names came from Wikidata (only ids were sent) and 2 from
  ReFinED's offline titles. The names are applied at display time (`display_case`); fixtures and digests are unchanged.

## 4. Evaluation harness (new; `backend/scripts/eurovis/final_eval/`)

- `build_governor_case.py`, `annotation_sheets.py`, `fe.py`, `infer.py`, `splitcases.py`, `experiment.py`
  (S1–S5 and the control), `section61.py`, `table61.py`, `make_workflow_figure.py`, `figure_power_infer.py`.
- Amendments to the frozen harness, each a documented blocker resolved before any reference or result existed
  (`protocol.json → amendments`):
  - **A-1:** human judgment kinds are kept distinct (entity, NIL, withhold, not applicable, undecidable);
  - **A-2:** the semantic decision behind each annotation is recorded, so outcome agreement and decision agreement are
    reported separately.

## 5. Tests changed

- New: `test_refinement_eligibility.py` and `test_final_eval_experiment.py`.
- Updated expectations, each citing decision 318: `test_revision1_mechanisms.py` (the routing table) and
  `test_final_corrections.py` (keep-existing routing).
- Updated for the population mode: `test_table_datasets.py` (missing headers stay missing; the verified mark is truthful).
- Frontend: `conventions.test.tsx` and `e2e/text-datasets.spec.ts` (no View 2 badge); `e2e/people-walkthrough.spec.ts`
  (the rationale is behind "Why").
- Backend: 735 passed (after A-2).
- Frontend: two failures predate this work. One is the known View 2 defect of commit 2edf737, awaiting approval. The
  other is "on real table cells" in `EvidenceWorkbench.test.tsx`, inside that view's large uncommitted diff.
