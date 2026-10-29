# Repair-boundary workflow audit — 18 September 2026

The boundary **inspection → teaching → explicit authorization → consequence preview → versioned
save** workflow works on the exercised real populations, including NIL. The system is suitable for
formative evaluation of boundary teaching and authorization. It is **not ready for research claims
about the complete saved-boundary → apply → provenance → repair undo workflow**. Execution is an
independent API and is not bound to saved boundary scope/version, and its effective predictions do
not refresh boundary snapshots. Phase 6 has not started.

## Scope and evidence

No graph parameters, inference thresholds, acquisition weights, inference model, spectrum mapping,
or View 5 core layout were changed. The ten sources in the accepted Phase 5 protocol retain their
SHA-256 values; see [setup.json](benchmarks/workflow-audit/setup.json). No algorithm sweep or accuracy
comparison was run. Gold was used only by the offline setup harness to classify populations and
choose audit repairs/examples, without attaching gold columns or scope masks to runtime cases.
The contract and ordinary-queue harnesses read no gold and make no provider calls.

All mutations used explicitly isolated SQLite databases under `/private/tmp`. Actual MAmmoTab raw
rows, published GRASP predictions, cached ranker candidates, the pinned local encoder, normal Phase 2
graph construction, conservative inference, and the frozen Teach Next score were used. Browser
audit requests were **not mocked**. The four controlled audit populations use explicitly selected
audit regions so all requested categories can be exercised; the existing 150-case region cap is
retained. A separate fresh database exercises the ordinary review queue and real-data adapters.
Screenshots were inspected for context visibility, state encodings, density and coordinated selection.
These are workflow observations, not new accuracy benchmarks or PostgreSQL load-test results.

| Population exercised | Cases | Editable cases | Repair |
| --- | ---: | ---: | --- |
| Henry Jackson Hunt — small homogeneous | 6 | 6 | Wrong QID → Q5723779 |
| 1955–56 — small heterogeneous / exception-bearing | 6 | 6 | Over-link → NIL |
| Germany — large homogeneous | 123 | 123 | Under-link / NIL → Q183 |
| United States — largest exception-bearing | 561 | 150 | Under-link / NIL → Q30 |

The normal queue entrypoint independently selected **J2 League**, opened its source context and
established a NIL repair over its 65-case inference population. NIL there is an audit coordination
choice, not a claim about that queue target's gold label. See [entrypoint.json](benchmarks/workflow-audit/entrypoint.json).

## Issues ranked by severity

| Severity | Issue | Status / consequence |
| --- | --- | --- |
| **Blocker** | No saved-boundary execution contract or Apply repair control in the boundary workspace. | Existing apply requests take table/prediction versions, not a boundary ID/version and its exact authorized IDs. A saved boundary is not required. Exclusions/defer from that boundary do not govern these independent routes. |
| **Blocker** | Applied corpus predictions do not update the runtime snapshots used by the boundary workspace. | Reproduced for all four populations: corpus predictions report the repaired entity/NIL while the risk-region case retains its previous prediction. Subsequent inference/consequences cannot be claimed to reflect applied repairs coherently. |
| **Blocker** | Execution provenance and repair undo are disconnected from boundary history. | Corpus apply/undo preserve their own events and target IDs, but execution records lack boundary version; boundary status/provenance stays unchanged. No complete boundary-aware revert exists. |
| **Important** | Full inference population exceeds editable/persisted scope. | 561 spectrum cases versus 150 editable cases; 411 remain inspection-only. Teach Next respects the cap. Full-population authorization studies require an explicit, previewable scope integration. The accepted cap was preserved. |
| **Important** | Counterfactual cards compress the View 6 authorization orbit. | At 1440×900, both preview alternatives leave very little overview height. Action controls and View 5 remain usable; closing preview restores the orbit. No redesign was made. |
| **Important** | Runtime assumptions differ between a populated development store and a fresh queue store. | A fresh store may lack cached candidates even when offline ranker artifacts exist. The ordinary queue correctly shows the missing-evidence state and supports NIL/search; candidate-population hydration should be made consistent before a standardized study. |
| **Important** | Production database and simultaneous execution contention remain unverified. | Sequential stale requests and deliberately interleaved boundary writers are covered. These observations do not establish PostgreSQL behavior or concurrent legacy apply/undo safety. |
| **Polish** | Historical inspection has confusing inactive messages. | View 5 waits for evidence while historical proposal rendering is disabled; View 7 asks for authorization although historical snapshots are read-only. It does not show stale current consequences. |
| **Polish** | Several compact context labels are generic or truncated; identical candidate names require profile inspection. | Examples include sparse/column-based neighborhoods and two Henry Jackson Hunt candidates. Stable IDs remain distinct. Better descriptions would reduce unnecessary inspection. |
| **Polish** | Dense counts/legends and consequence bars require hovering. | View 6 repeats human/teaching/machine counts in several places. At this viewport, View 7 deliberately hides segment words and preserves counts/hover labels. Tiny text and several independent scroll areas add effort. |
| **Polish** | Frontend bundle remains large. | Production build passes with the existing chunk-size warning; this audit did not profile or restructure the bundle. |

## Correctness bugs fixed

1. **Late save success/error could affect another repair.** Save responses now carry a workspace
   generation. A response for a departed workspace cannot change selection, URL, working state or
   error state in the newly selected repair. The saved object may still update its own query cache.
2. **Save completion could discard newer unsaved edits.** The submitted snapshot is compared with
   the current draft. Saving advances the baseline/version while preserving decisions made during
   the request, with an explicit “Newer edits remain unsaved” message.
3. **Stale-save conflict leaked across dataset/region changes.** Workspace reset clears that conflict.
4. **View 3 could clip the selected source cell.** An intrinsic grid column could exceed the panel;
   automatic table layout also ignored intended fixed cell widths. Bounded grid tracks, explicit
   table width, an actual horizontal scroll viewport, and selection-driven horizontal reveal keep
   the target cell visible, including later columns. Live tests assert against the panel bounds,
   rather than a potentially oversized internal element. Undo/revert buttons also have direct
   accessible names describing their unsaved-draft scope.
5. **Interleaved boundary writers could raise an unhandled uniqueness error.** Revision and status
   transition now conditionally advance the database's version pointer in the same transaction as
   the immutable snapshot/provenance. A stale loaded ORM object gets a 409 conflict; the winning
   version and history remain unchanged. Version numbering and authorization semantics are unchanged.
6. **Legacy table undo could erase a later repair or retain newly created exceptions.** Undo validates
   the complete affected set against its recorded after-state before restoring anything. Conflicting
   later changes return 409; reverse-order undo works. Only exception rules created by that repair
   become inactive, with their IDs recorded in the undo event. Rules and prior provenance are retained.

The undo bugs and interleaved-writer bugs were reproduced with failing regression tests before their
fixes. No correctness bug was found in conservative propagation, acquisition scoring or spectrum
positioning. The stale prediction problem is an execution/input-state integration gap.

## Workflow checks

| Check | Finding and evidence |
| --- | --- |
| Intended repair and state coherence | New entity/NIL selection clears old teaching/authorization. Dataset changes and late responses preserve the new repair. Reload restores the saved repair and memberships. New frontend regression tests cover these cases. |
| Teaching versus authorization | Live supporting/counterexample actions leave authorization undecided. Include/exclude/defer retain teaching roles. Machine proposals remain independent; no automatic authorization or apply request was observed. |
| Boundary updates | Teaching refreshes the shared backend result used by Views 5/6. Authorization changes preserve its key and do not request new inference. Authorization-only saved revision also preserves the semantic inference key. |
| Unresolved versus human defer | Both encodings remain separate. Selected details explicitly show proposal and human state, including unresolved + defer. |
| Teach Next | Recommendations select an inspectable source case through shared selection. Reasons include conflict and representative/high-impact neighborhoods. The browser compares committed supporting counts/result key against preview for every controlled population. |
| Both counterfactual alternatives | The live API harness compares supporting and counterexample totals, result keys and changed IDs against normal proposal generation where an informative query remains. The small homogeneous post-save query can stop, which is recorded rather than forced into a recommendation. |
| Non-destructive preview | All database tables are snapshotted around query/preview, including versions, authorization, history, corrections and provenance. Snapshots are identical. Real teaching commits update the working draft; persistence remains explicit. |
| Graceful stopping | Fully taught real small population returns the exact neutral message and no rankings. Live browser also verifies this message and reverts temporary teaching back to saved state. No sufficiency/sensitivity model was added. |
| Coordination | Spectrum selection focuses View 3 and View 6; available View 2 marks become primary-selected. Full-population cases without current map coordinates retain the supported-location limitation. The ordinary queue also coordinates selection without re-seeding the active repair. |
| Consequences | The live View 7 would-change IDs equal the explicitly included repair seed, rather than the machine include set. Human exclude/defer remain outside the affected set. |
| Save | Browser records no apply/correction request during teaching, preview, authorization or save. Boundary save produces version 1 and provenance; API revision preserves version 1 and creates version 2. |
| Stale protection | Old boundary revision, Teach Next and inference requests are rejected with 409 after revision. Interleaved revision/transition writers return 409 with one intact winning version. Corpus apply rejects the wrong prediction version. |
| Independent apply/provenance/undo | All four real-source seeds, including NIL, are separately previewed/applied/undone through the existing corpus API. Effective predictions and original review states restore, and both events remain in history. This proves independent API behavior, **not saved-boundary execution integration**. |
| Working undo/revert | Live browser reloads a saved boundary, undoes/reverts authorization edits and temporary teaching, preserves the shared inference key for authorization-only edits, and writes no new boundary version or repair. |

Evidence: [browser.json](benchmarks/workflow-audit/browser.json),
[contracts.json](benchmarks/workflow-audit/contracts.json),
[recovery.json](benchmarks/workflow-audit/recovery.json), and
[source-context-geometry.json](benchmarks/workflow-audit/source-context-geometry.json).

## Performance

Exact recorded observations are in [browser.json](benchmarks/workflow-audit/browser.json).
They include ordinary backend retrieval, prepared graph caches, serialization, HTTP and rendering
where the named measurement waits for visible completion. Normal inference updates include the
existing 400 ms debounce. Each row is one actual workflow sample, not a median or cold-cache study.
The controlled populations are preloaded source snapshots in isolated SQLite, with warm model/graph
caches; timings must not be generalized to PostgreSQL or other hardware.

All values below are milliseconds. Concurrent development checks may affect these single observations.

| Population | Open | Repair → spectrum | Teach | Teach Next | Preview after query | Save | Consequences |
|---|---:|---:|---:|---:|---:|---:|---:|
| small-homogeneous-wrong-qid (6) | 1485 | 1226 | 703 | 291 | 1218 | 160 | 305 |
| small-heterogeneous-nil (6) | 773 | 879 | 1038 | 234 | 130 | 189 | 292 |
| large-homogeneous-under-link (123) | 949 | 985 | 1329 | 748 | 252 | 260 | 424 |
| largest-exception-bearing-under-link (561) | 911 | 1694 | 2137 | 684 | 514 | 342 | 450 |

Teach Next response measures click through query HTTP completion. The preview interval measures
that completion through both alternatives becoming visible, including selected-context coordination.
The cumulative click-through-preview duration is also retained in JSON. Save ends at the visible
“No repair was executed” notice. Consequence refresh waits for the response and displayed composition.
Boundary loading is split into workspace opening and intended-repair selection through spectrum update.

No rendering complexity, graph tuning or algorithm changes were introduced in response to these
measurements. Inference updates are noticeably slower end to end than the earlier prepared-graph-only
core timings; source retrieval/inspection/HTTP/rendering and debounce are included here. A future
optimization should profile that complete path before changing caching or rendering.

## Screenshots

The [screenshot gallery](screenshots/workflow-audit/index.html) covers every available boundary UI
stage for all four populations, the ordinary queue, neutral acquisition, and working revert.
There is no boundary UI apply or executed-repair undo stage to screenshot; the missing controls are
part of the blocker finding. Independent API execution evidence is recorded in the contract artifact.

- [Largest population: context](screenshots/workflow-audit/largest-exception-bearing-under-link-01-context.png)
- [Largest population: intended repair and spectrum](screenshots/workflow-audit/largest-exception-bearing-under-link-02-repair-spectrum.png)
- [Largest population: taught boundary](screenshots/workflow-audit/largest-exception-bearing-under-link-03-taught.png)
- [Largest population: Teach Next and both previews](screenshots/workflow-audit/largest-exception-bearing-under-link-04-teach-next-preview.png)
- [Largest population: human scope and consequences](screenshots/workflow-audit/largest-exception-bearing-under-link-05-authorized-consequences.png)
- [Largest population: saved version](screenshots/workflow-audit/largest-exception-bearing-under-link-06-saved.png)
- [Largest population: version history/provenance](screenshots/workflow-audit/largest-exception-bearing-under-link-07-history-provenance.png)
- [NIL repair: independent teaching/authorization and consequences](screenshots/workflow-audit/small-heterogeneous-nil-05-authorized-consequences.png)
- [Ordinary review queue](screenshots/workflow-audit/ordinary-queue-01-context.png)
- [Neutral Teach Next](screenshots/workflow-audit/small-homogeneous-wrong-qid-08-neutral.png)
- [Reverted working draft](screenshots/workflow-audit/small-homogeneous-wrong-qid-09-reverted.png)

## Tests and validation

Four new backend regression cases cover superseded undo, exception cleanup, and interleaved revision
and transition conflicts. Five new frontend regression cases cover late save success/error after
dataset change, newer draft edits during save, stale conflict reset, and repair-to-NIL state reset.
Live browser audit adds the four actual source workflows, normal queue entrypoint, and saved-state
reload/undo/revert/neutral stopping. Existing browser regressions retain independent states, protected
exclusions, 561 marks, preview/cancel/commit, coordinated selection and save-without-execute.

- Backend Ruff: passed; full pytest: **226 passed**.
- Frontend lint and production build: passed; Vitest: **51 passed**.
- Live population/recovery browser audit: **5 passed**; ordinary queue browser audit: **1 passed**.
- Current mocked boundary browser regressions: **4 passed**.
- A concurrent development run hit an existing 5-second integration-test timeout; the clean rerun passed without increasing timeouts.
- The build retains the existing large-chunk warning (approximately 696 kB).

The optional older `real-boundary-workspace.spec.ts` dataset-wide harness was not used as audit proof;
it contains selectors from the earlier interface and needs maintenance before it can serve as a
current broad three-dataset browser regression. This audit uses the new live harness and the existing
current boundary browser suite. PostgreSQL and parallel legacy execution remain outstanding.

## Files changed

- `backend/app/api/routes.py` — guarded undo and exception restoration/provenance.
- `backend/app/repair_boundaries/service.py` — atomic expected-version advancement.
- `backend/tests/test_api_workflow.py`, `backend/tests/test_repair_boundaries.py` — undo/concurrency regressions.
- `backend/scripts/prepare_workflow_audit.py` — isolated real-source population and ordinary-entrypoint setup.
- `backend/scripts/audit_workflow_contracts.py` — non-destructive preview, exact commit, stale-version, independent apply/undo, and integration-gap evidence.
- `frontend/src/features/repair-boundary/BoundaryEditorPage.tsx` — save response guards, preserved newer edits, conflict reset, bounded View 3 grid, accessible working undo/revert.
- `frontend/src/features/repair-boundary/RealBoundaryEditorPage.test.tsx` — save and repair-reset regressions.
- `frontend/src/components/TableContextView.tsx` — selected-cell reveal and fixed-width source context.
- `frontend/e2e/workflow-audit.spec.ts` — live workflows, captures, timing and recovery checks.
- `frontend/playwright.config.ts` — explicitly isolated ordinary-entrypoint backend port option.
- `docs/repair-boundary-workflow-audit.md`, `docs/decisions.md`, `README.md` — findings, correctness decisions and readiness.
- `docs/benchmarks/workflow-audit/*`, `docs/screenshots/workflow-audit/*` — actual audit evidence and screenshot gallery.

## Reproduction

Use fresh, uniquely named database paths with the enforced `visrevamp-workflow-audit-` prefix under
`/private/tmp`, keeping `APP_ENV=development`. From `backend/`, run `prepare_workflow_audit.py` with
that `DATABASE_URL` and an isolated `PARQUET_DATA_DIR`, then launch that environment on port 8001.
From `frontend/`, run:

```bash
VISREVAMP_REAL_DATA_E2E=1 VISREVAMP_WORKFLOW_AUDIT=1 npm run e2e -- e2e/workflow-audit.spec.ts --workers=1
```

After browser completion, run `audit_workflow_contracts.py` against the same isolated database.
It compares both preview alternatives, revises boundaries, exercises/undoes independent corpus
repairs and writes its evidence. For the ordinary entrypoint, use a separate fresh database, run
`prepare_workflow_audit.py --entrypoint`, launch on port 8002, and run:

```bash
VISREVAMP_REAL_DATA_E2E=1 VISREVAMP_WORKFLOW_ENTRYPOINT=1 npm run e2e -- e2e/workflow-audit.spec.ts --workers=1
```

The local encoder and existing MAmmoTab source artifacts must already be provisioned. No provider
downloads or annotation jobs are part of this audit.

## Remaining work before end-to-end research evaluation

Implement an explicit preview/apply contract using the exact saved boundary ID/version, current
prediction versions and authorized affected IDs; enforce exclusions/defer; record execution IDs,
boundary/model/graph provenance and resulting annotation states transactionally. Feed effective
repaired predictions into source snapshots and graph invalidation, and provide a version-checked
boundary-aware repair undo that restores those states while preserving history. Then rerun this audit
against PostgreSQL and exercise competing execution requests. Full-population authorization scope
and standardized candidate hydration need explicit study decisions.

These are workflow integration requirements. They do not justify retuning inference/acquisition or
starting optional sensitivity analysis. The frozen method and View 5 remain provisional, and Phase 6
has not started.
