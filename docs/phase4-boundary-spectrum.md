# Phase 4: Boundary Spectrum

View 5 is now an inspection view for the currently established repair and its shared conservative
graph proposal. It contains no teaching, authorization, save or execute controls. View 6 retains
teaching and explicit authorization. Phase 5, Teach Next and sensitivity have not started.

## Rendered interface

The existing narrow View 5 panel contains a compact active-repair heading, three equal-width
regions (`LIKELY EXCLUDE | UNRESOLVED | LIKELY INCLUDE`), individually selectable case marks,
three short encoding notes and a small selected-case details area. Region headings show full
population counts. The unresolved region has a neutral hatch; likely include has no approved-region
fill. Before View 4 establishes a repair, the panel says:

> Choose an intended entity in View 4 to inspect its repair boundary.

Screenshots from the browser UI fixtures:

- [Before a repair](screenshots/phase4-boundary-spectrum/before-repair.png)
- [Boundary Spectrum](screenshots/phase4-boundary-spectrum/spectrum.png)
- [Coordinated workspace](screenshots/phase4-boundary-spectrum/coordinated-workspace.png)
- [561 individually inspectable marks](screenshots/phase4-boundary-spectrum/population-561.png)

These illustrate UI states and encodings with explicit fixture proposals; they are not screenshots
of a measured real-population inference result or evidence of inference accuracy. The fixture
deliberately includes conflicting teaching and authorization states. Existing workflow screenshots
under `screenshots/repair-boundary-editor/` were also refreshed by the existing browser test.

## Exact inference-to-position mapping

Only a shared result with `model_version = conservative-context-graph-v2` and
`parameters.decision.variant = support` is eligible for the current workspace. This is contract
validation, not a classifier. The existing proposal/repair/teaching/condition/version match guards
also remain in force.

1. Each node's backend `suggestion` selects its region exactly. Region order is
   `likely_exclude`, `unresolved`, `likely_include`. No frontend threshold selects membership.
2. The display balance is `b = clamp(support_balance / evidence_mass, -1, 1)` when
   `evidence_mass > 0`, otherwise `b = 0`. Backend fields are
   `support_balance = include_support - exclude_support` and
   `evidence_mass = include_support + exclude_support`.
3. Within each region, nodes sort by ascending `b`, then ascending canonical `case_id`.
4. With `n` nodes in a region, `R = max(1, ceil(n / 6))`. For zero-based sorted rank `r`, the
   mark's local column is `floor(r / R)` and row is `r % R`. Each region has six equal-width
   columns. Marks are 14 px across and rows are 18 px high.

The resulting positions encode **balance ordering within a backend state**, not numerical distance.
Equal balances use canonical ID order and readable packing. A weak positive-only node can have
`b = 1` and still appear in the unresolved region because its backend suggestion is unresolved.
Neither spacing nor 2D map distance determines boundary membership. The visible note explains
that columns order evidence balance and spacing is for readability. There is no probability or
confidence axis, Gaussian field, frontend propagation or threshold control.

## Independent state encodings

| State channel | Encoding |
| --- | --- |
| Human include | Filled blue mark with `✓` |
| Human exclude | Filled red mark with `×` |
| Human defer | Filled slate mark with `Ⅱ` |
| Human undecided | Hollow neutral mark with a small neutral center dot |
| Supporting teaching example | Square border with a dark outer ring |
| Counterexample | Diamond border with a dark outer ring; authorization glyph remains upright |
| No teaching role | Circular mark |
| Machine suggestion | Subdued region position, heading and count; unresolved hatching |
| Primary shared selection | Dark selection outline |
| Other shared selected cases | Dotted outline |

Human decisions use the strongest fill and glyph. Teaching borders do not replace them. For example,
an excluded supporting example remains a red `×` inside a square, even when its machine proposal
is likely include. Color is redundant with glyphs, shapes and accessible text. Native hover titles
describe the case, all three state channels and the backend reason. Machine proposal is never
presented as authorization.

## Evidence and shared selection

The existing page-level `selectedCaseId` and `selectedIds` remain the single selection source.
Clicking or using arrow keys on a spectrum mark, or following a teaching-witness link:

- opens/highlights the corresponding source row in View 3;
- highlights the same case in View 2 where a stored map point exists;
- updates View 6's selected case and controls;
- updates View 5's proposal, human state, backend reason and teaching-path explanation.

Selecting a case does not establish another repair, change teaching or authorize it. Map positions
are not invented when unavailable. Keyboard focus uses DOM refs and a roving tab stop, without a
second local selected-case state. Scrolling the selected mark affects only the spectrum viewport.

Selected-case evidence identifies the strongest **reachable graph connection** to a supporting
teacher and to a counterexample. It names the teacher and describes important semantic row,
schema, candidate/entity, prediction or mention channels in words. Indirect paths explicitly name
their intermediate-case count and explain only the first path edge; they do not claim direct
similarity to the distant teacher. Missing channels are distinguished from zero similarity.
Numeric supports, connections, local consistency, paths, timings and provenance identifiers remain
inside a closed `Research details` disclosure and are described as uncalibrated evidence.

The additive backend inspector uses the existing prepared Phase 2 graph with the inference
eligibility mask and opposite-teacher barriers. Maximum-product paths use the same connection
definition as the frozen inference, with canonical teacher tie breaking. Witness strength must
match the original node connection or enrichment fails explicitly. This is path inspection, not
another decision model or an attribution of total diffusion to individual teachers. Opposite
teaching clamps block paths even for adjacent teachers, so a fixed teaching node can have no
opposite witness. Disconnected paths show no reachable connection rather than a fabricated example.

Whitelisted source snapshots allow full-population cases to open in View 3. Arbitrary risk,
evaluation and candidate-evidence dictionaries are excluded; nested context objects are not
stringified. Inspection does not re-encode features or call providers. Optional inspection fields
are persisted in the existing shared proposal JSON; no migration is needed. Original inference
keys, scores, states, parameters and `runtime_ms` remain unchanged. Added cost has its own timing.

Authorization-only edits immediately update marks using the same shared result. Teaching edits
invalidate old evidence, show an updating state and refresh through the existing backend proposal
request/debounce. Tests verify that a late earlier response cannot replace the newer teaching result.
View 6 continues to preview bulk acceptance, preserve explicit decisions and save without execution.

## Layout and scope compromises

- Balance uses rank packing instead of continuous numerical x spacing, preserving readability in
  the roughly 318 px panel and keeping unresolved cases visibly separate.
- All cases remain rendered at 561; the spectrum scrolls vertically for dense populations.
  There is no sampling, graph explorer or extra panel. Details use a 122 px scrollable area, and
  the short legend uses small text appropriate to the existing narrow layout.
- The existing save/authorization API permits assignments only in the current review region,
  while inference covers the full mention population. Outside-region cases open for inspection
  and coordinate selection, but Views 4/6 disable their editing actions and clearly say inspection
  only. This preserves the authorization contract; full-population editing remains future work.
- Older proposals without inspection witnesses show an explicit unavailable message; no frontend
  evidence or label is reconstructed. Machine suggestions still can miss exceptions.

## Measurements

[Raw backend measurements](benchmarks/phase4-inspection-latency.json) were made on actual prepared
Phase 2 populations on macOS 26.3 arm64. Each used five runs, the first canonical case as a supporting
example, and no gold or parameter fitting. Medians below exclude graph preparation, HTTP transport,
database persistence and the existing frontend request debounce.

| Population | Cases | Frozen inference | Added inspection | JSON serialization | Uncompressed inference JSON |
| --- | ---: | ---: | ---: | ---: | ---: |
| 12 years a slave | 13 | 3.32 ms | 6.37 ms | 0.51 ms | 58,456 bytes |
| labour | 209 | 21.66 ms | 126.81 ms | 7.30 ms | 890,422 bytes |
| united states | 561 | 43.67 ms | 301.07 ms | 20.99 ms | 2,431,146 bytes |

Explanation and source snapshots now dominate this measured request cost. The largest payload
and approximately 301 ms inspection median are material limitations to track; this phase introduces
no extra cache, lazy fetch or speculative rendering optimization. These are latency profiles,
not a new accuracy comparison with the differently configured Phase 3.5 evaluation scenarios.
Reproduce from `backend/` with `.venv/bin/python scripts/profile_boundary_inspection.py` using the
existing local runtime data and encoder/cache.

[Raw browser measurement](benchmarks/phase4-spectrum-rendering.json) records one native mark
selection to the second animation frame, including coordinated views, at **65.30 ms** for the
explicit 561-case UI fixture. Chromium/Playwright 1.47.2 used a 1440 × 900 viewport. This is a
single fixture observation, not a median, real inference timing or latency guarantee. Browser
checks also verify all 561 marks and no horizontal panel overflow.

## Validation and frozen behavior

New backend tests (7) cover exact decision/key/score preservation; maximum-product multi-hop
witnesses, canonical ties, clamps and eligibility; unit-weight cycles and absent teachers;
graph/population mismatch rejection; and poisoned nested metadata/gold exclusion.

New frontend component tests (9) cover server-state region membership despite misleading balances;
zero evidence and stable ties; independent state encodings; selection-only interaction; same-result
authorization overlays; qualitative witness links and closed raw details; pre-repair/loading states;
all 561 cases; frozen model contract; and shared arrow-key selection. Three added page tests cover
coordinated selection and independent edits, outside-region inspection, and stale-response rejection.
Two added browser tests cover the visible encodings/coordination and 561-case layout. The existing
browser teaching/save workflow also passes.

Validation completed:

- Backend `.venv/bin/ruff check app tests`: passed.
- Backend `.venv/bin/pytest -q`: **208 passed**.
- New profiling script Ruff check: passed.
- Frontend `npm run lint`: passed.
- Frontend `npm test`: **42 passed** across 11 files. Serial execution with
  `npm test -- --no-file-parallelism` also passed all 42. An earlier concurrent workflow-test timeout
  under contention did not recur in the final default run; test configuration/timeouts are unchanged.
- Frontend `npm run build`: passed; Vite retains the existing advisory about a bundle above 500 kB.
- Browser `env VISREVAMP_REAL_DATA_E2E=1 npm run e2e -- boundary-editor.spec.ts --workers=1`:
  **3 passed**, using route-mocked API fixtures. The environment flag starts only the frontend
  server; these are UI fixture checks, not a live-data backend evaluation. JSON reporting retained
  the actual timing attachment. Local server binding required running outside the filesystem/network
  sandbox after its `EPERM` rejection.

[Frozen source manifest](benchmarks/phase4-frozen-inference.json) verifies the seven propagation,
refinement, parameter, graph, representation and feature files are unchanged. The margin-veto variant
does not become the production path. No gold-derived field is introduced into runtime inference;
new inspection tests confirm excluded metadata never enters the serialized inspection context.
Existing versioning, optimistic locking, stale-version protection, provenance, undo and
save-without-execute behavior remain covered by the full backend/frontend regression suites.

**No genuine inference correctness bug was discovered or repaired in Phase 4.** Floating-point
channel cosine roundoff is clipped only for inspection display, without altering graph weights or
inference. Region-limited authorization is an existing workflow constraint, not a label-inference bug.

## Files changed

| Area | Files |
| --- | --- |
| Backend inspection and shared DTO | `backend/app/boundary_graph/inspection.py` (new), `backend/app/real_data/proposals.py`, `backend/app/schemas.py` |
| Backend tests and profiling | `backend/tests/test_boundary_inspection.py` (new), `backend/scripts/profile_boundary_inspection.py` (new) |
| Spectrum and ordering | `frontend/src/components/BoundaryInspectionView.tsx`, `frontend/src/features/repair-boundary/boundarySpectrum.ts` (new) |
| Shared selection and overlays | `frontend/src/features/repair-boundary/BoundaryEditorPage.tsx`, `frontend/src/components/RepairBoundaryView.tsx`, `frontend/src/components/TableContextView.tsx`, `frontend/src/components/RepairContextMapView.tsx`, `frontend/src/types/index.ts` |
| Frontend tests | `frontend/src/components/BoundaryInspectionView.test.tsx` (new), `frontend/src/features/repair-boundary/RealBoundaryEditorPage.test.tsx`, `frontend/src/test/boundaryInferenceFixture.ts`, `frontend/e2e/boundary-editor.spec.ts` |
| Documentation | `README.md`, `docs/decisions.md`, `docs/repair-boundary-workflow.md`, this report |
| Artifacts | Three `docs/benchmarks/phase4-*.json` files, four `docs/screenshots/phase4-boundary-spectrum/*.png` files, four refreshed `docs/screenshots/repair-boundary-editor/*.png` files |
