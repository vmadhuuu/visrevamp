# Architecture

VisRevamp is a human-governed annotation-repair workbench: a reviewer inspects one mention
population, decides a correction, and authorizes (or not) where it propagates. This file describes
how the code is organised and how data flows. For each view's purpose and files see
[VIEW_MAP.md](VIEW_MAP.md); for what is implemented vs. proposed see
[RESEARCH_ROADMAP.md](RESEARCH_ROADMAP.md). How text and table occurrences share one case model,
planner and set of views (and what is experimental) is in
[docs/unified-framework.md](docs/unified-framework.md). The older pipeline-level description is in
[docs/architecture.md](docs/architecture.md); product invariants are in [AGENTS.md](AGENTS.md).

## Repository layout

```
backend/        FastAPI + SQLAlchemy service: data, inference, propagation, consequences
  app/api/routes.py          every HTTP endpoint (one router, prefix /api)
  app/real_data/             review queue, regions, exploration, proposals, teaching (real datasets)
  app/boundary_graph/        context graph, HarmonyGNN, gates, inference, inspection, teaching
  app/repair_boundaries/     saved boundaries: versions, transitions, provenance (transactional)
  app/consequences.py        consequence projections (uses sim/ cost and scope models)
  app/reference_planner/     reference-aware repair planner and its region bridge (TECHNICAL_DESIGN.md);
                             contextual.py: bounded contextual repair inference (assess in context → verified
                             KG candidates → select or abstain), pinned per compilation; refinement.py: challenges,
                             what-if previews and P3 counterexample-guided refinement (docs/decisions.md 281–285)
  app/propagation/           propagation strategies for the table-correction workflow
  app/evidence_questions.py  View 3 Enquiry Lens evidence questions (provider-backed, validated)
  app/annotations/, datasets/ ingestion, annotation runs, corpora (offline preparation)
  app/evaluation/            offline evaluation pipelines (not used by the UI)
  app/db/, migrations/       SQLAlchemy models and Alembic migrations
  tests/                     pytest suite
frontend/       React 18 + MUI + Tailwind + d3 workbench (Vite)
  src/                       see "Frontend structure" below
  e2e/                       Playwright specs
sim/            simulation and cost/scope models (also imported by backend consequences)
reproduce/      headline-result reproduction (HarmonyGNN training/evaluation)
experiments/    isolated research experiments; never imported by the app
docs/           design notes, decisions (docs/decisions.md), frozen benchmark protocols
scripts/        screenshot capture scripts
```

## Frontend structure (`frontend/src`)

```
main.tsx                 React root: QueryClient, MUI theme, <BoundaryEditorPage/>
styles.css               Tailwind entry and global CSS (kept at src/ root for Tailwind source detection)
app/                     page shell: owns workspace state and wires the views together
  BoundaryEditorPage.tsx   state machine: selection, working boundary, undo, save, proposal requests
  AppBar.tsx               dataset selector, current task, undo / revert / history
  correction.ts            pure: seed correction → working boundary
  proposalState.ts         pure: does a backend proposal match the working boundary; proposal delta
views/                   each view: one UI file (.tsx), one logic file (.ts), one test file
  opportunity-overview/    View 1 · OpportunityOverview.tsx (+ .test.tsx)
  source-context/          View 2 · SourceContextExplorer.tsx, sourceContext.ts (+ .test.tsx)
  evidence-workbench/      View 3 · EvidenceWorkbench.tsx, evidenceModel.ts, evidenceWorkbench.css (+ .test.tsx)
  petal-graph/             View 4 · PetalGraphView.tsx (shell), BoundaryField.tsx (field + panel),
                           petalGraph.ts (layout, gates, clue, teaching hook) (+ two .test.tsx)
    consequence/             Consequences mode · ConsequenceOverlay.tsx (field, strip, task panel), RefinementWorkspace.tsx (occurrence card, challenge A/B, what-if history), consequenceModel.ts (+ .test.tsx)
  consequence-preview/     Consequence Preview · ConsequencePreview.tsx, previewModel.ts (+ .test.tsx)
governance/              reference governance for planner regions: query/draft hook, context, form rules
components/common.tsx    shared presentational components (disclosure, step tag, convention card, view header, history drawer)
hooks/                   shared hooks (useMotion, useSvgSize)
services/                API client (api.ts) and interaction logging
state/                   working-boundary model (boundaryState.ts), cross-view hover store
lib/                     shared pure helpers (recordComparison)
styles/                  theme, Tailwind class tokens (boundaryUi), semantic colours
types/                   API/domain types by domain; index.ts re-exports all
features/repair-boundary/boundarySpectrum.ts   frozen-protocol pin: do not move or edit
test/                    test setup and fixtures
```

Dependency direction: `app → views → (components, hooks, services, state, lib, styles, types)`.
Views never import each other; anything two views need lives in a shared folder or is passed down
by `app/`. Each merged file marks where each former file starts with a `// ── Name.tsx ──` divider,
and each merged test file keeps the former files as separate `describe` blocks.

`PetalGraphView.tsx` and `BoundaryField.tsx` stay separate so `PetalGraphView.test.tsx` can stub
the boundary field and panel with one `vi.mock("./BoundaryField")`. Logic files have names that
differ from their UI file by more than case (`evidenceModel.ts`, not `evidenceWorkbench.ts`):
macOS resolves `./EvidenceWorkbench` case-insensitively and would pick the `.ts` file.

### Consolidation of 2026-11-06

Each view folder was collapsed to a UI file, a logic file and a test file. Unmounted code was
deleted: `legacy/` (with its tests), `EntityCandidatesView` + `candidate-atlas/` +
`candidateEvidence`/`candidateSignals`, and `source-context/{InterpretationAlignment,MentionStrip}`.
`CorrectionSelectionSource` moved to `evidenceModel.ts`.

| Former files | Now |
|---|---|
| `opportunity-overview/*` (incl. `useMapZoom`, `ZoomControls`) | `OpportunityOverview.tsx` |
| `source-context/*.tsx`, `marks.tsx`; `relatedRecords.ts`, `segment.ts` | `SourceContextExplorer.tsx`; `sourceContext.ts` |
| `evidence-workbench/*.tsx` (incl. `AuthorityDecisionPanel`, `ExampleBuilder`, `AiEvidenceDetective`); `logic/*`; `*.css` | `EvidenceWorkbench.tsx`; `evidenceModel.ts`; `evidenceWorkbench.css` |
| `petal-graph/{PetalGraphView,BoundaryClueBar,ProposalDeltaBar}.tsx` | `PetalGraphView.tsx` |
| `petal-graph/{BoundaryInspectionView,RepairBoundaryView,OccurrenceHex}.tsx`, `evidence-field/{EvidenceField,LeanLegend}.tsx` | `BoundaryField.tsx` |
| `petal-graph/{view4Mode,logic/*,hooks/*,layout/*}`, `evidence-field/*.ts` | `petalGraph.ts` |
| `petal-graph/consequence/*.tsx`; `*.ts` | `consequence/ConsequenceOverlay.tsx`; `consequence/RefinementWorkspace.tsx`; `consequence/consequenceModel.ts` |
| `consequence-preview/*.tsx`; `impactSegments.ts`, `useConsequencePreview.ts` | `ConsequencePreview.tsx`; `previewModel.ts` |
| `components/*.tsx` | `components/common.tsx` |

### Old → new paths (refactor of 2026-10-29)

Design notes under `docs/` predate the refactor and cite the old paths; the 2026-11-06
consolidation above then merged these files per view.

| Old | New |
|---|---|
| `features/repair-boundary/BoundaryEditorPage.tsx` | `app/BoundaryEditorPage.tsx` (split: `AppBar.tsx`, `correction.ts`, `proposalState.ts`, view panels) |
| `components/OpportunityExplorer.tsx`, `MentionHexMap.tsx` | `views/opportunity-overview/` |
| `components/TableContextView.tsx` | `views/source-context/` |
| `components/EntityDiagnosisView`, `EntityCandidatesView`, `EntityEvidenceCanvas`, `AiEvidenceDetective` | `views/evidence-workbench/` |
| `components/CandidateEvidenceAtlas.tsx` | `views/evidence-workbench/candidate-atlas/` (split into 6 files) |
| `components/{entityPartition,entityEvidence,evidenceQuestions,lensBaseline,sourceContext}.ts`, `features/repair-boundary/{candidateEvidence,candidateSignals}.ts` | `views/evidence-workbench/logic/` |
| `components/BoundaryInspectionView`, `RepairBoundaryView`, `OccurrenceHex` | `views/petal-graph/` |
| `components/EvidenceField.tsx` | `views/petal-graph/evidence-field/` (split: `fieldLayout`, `petalRegions`, `labelLayout`, `LeanLegend`, `fieldConstants`) |
| `features/repair-boundary/{evidenceField,boundaryFlowGeometry}.ts` | `views/petal-graph/layout/` |
| `features/repair-boundary/{boundaryClue,patternEvidence}.ts`, `useBoundaryTeaching.ts` | `views/petal-graph/logic/`, `views/petal-graph/hooks/` |
| `components/RepairImpactBar`, `ConsequenceDiffView`; `features/repair-boundary/impactSegments.ts` | `views/consequence-preview/` |
| `api/client.ts`, `features/repair-boundary/interactionLogger.ts` | `services/api.ts`, `services/interactionLogger.ts` |
| `features/repair-boundary/{boundaryState,hoverStore}.ts` | `state/` |
| `features/repair-boundary/{boundaryUi,semanticColors}.ts`, `theme.ts` | `styles/` |
| `features/repair-boundary/recordComparison.ts` | `lib/` |
| `features/repair-boundary/developmentFixture.ts` | `test/` |
| `components/useMotion.ts`, `useSvgSize.ts` | `hooks/` |
| unmounted views (`RepairContextMapView`, `DecisionThreads`, `ReviewQueueView`, `ContextAnnotationMatrix`, `ConsequenceProgressView`, `RepairBoundaryFlow`, …) | `legacy/` |
| `features/repair-boundary/boundarySpectrum.ts` | unchanged (frozen-protocol pin) |

## Frontend ↔ backend communication

- All HTTP goes through `src/services/api.ts` (`fetch` to `/api/*`; Vite proxies to the backend).
- Server state is cached with TanStack Query; query keys live next to the code that issues them
  (`app/BoundaryEditorPage.tsx`, `views/consequence-preview/previewModel.ts`,
  `views/petal-graph/petalGraph.ts`, `views/evidence-workbench/evidenceModel.ts`).
- Interaction events are posted fire-and-forget by `services/interactionLogger.ts`.

| Frontend call | Endpoint | Backend module |
|---|---|---|
| `realBoundaryDatasets`, `realBoundaryOpportunities`, `reviewExploration`, `openExploreTask` | `/api/real-boundary-workspace/...` | `real_data/discovery.py`, `opportunities.py`, `exploration.py` |
| `globalSemanticMap` | `/api/real-boundary-workspace/datasets/{key}/semantic-map` | `real_data/global_semantic_map.py` |
| `riskRegion` | `/api/risk-regions/{id}` | `repair_boundaries/service.py` |
| `evidenceQuestions`, `entities` | `/api/evidence-questions`, `/api/entities/search` | `evidence_questions.py` |
| `proposeRepairBoundary` | `/api/boundary-proposals` | `real_data/proposals.py` → `boundary_graph/mechanism.py` (HarmonyGNN + gates) |
| `teachNext`, `previewBoundaryTeaching` | `/api/boundary-teaching/*` | `real_data/teaching.py` → `boundary_graph/teaching.py` |
| `consequenceProjection` | `/api/consequence-projections` | `consequences.py` (+ `sim/`) |
| `createRepairBoundary`, `reviseRepairBoundary`, versions, provenance | `/api/repair-boundaries/*` | `repair_boundaries/service.py` |
| `recordBoundaryInteraction` | `/api/boundary-interaction-events` | `routes.py` → `db/models.py` |
| `referencePlanApi.*` (`governance/`, Views 2–3 on `?plan=` regions) | `/api/reference-plans/*` | `api/reference_planner.py` → `reference_planner/` (`region_bridge.py` for `/cases/{id}/region`) |

## Data flow of one review

```mermaid
flowchart LR
  Q[View 1: pick task] -->|riskRegion| R[Region: population of one mention]
  R --> V2[View 2: source context]
  R --> V3[View 3: candidates + evidence]
  V3 -->|Keep / Replace / NIL| W[Working boundary<br/>state/boundaryState.ts]
  W -->|debounced proposeRepairBoundary| P[Backend: graph + HarmonyGNN + gates]
  P -->|BoundaryInference| V4[View 4: petal field]
  V4 -->|include / exclude / defer / teach| W
  W -->|consequenceProjection| C[Consequence Preview]
  W -->|save: create/revise boundary| S[(Versioned boundary + provenance)]
```

- The **working boundary** (`state/boundaryState.ts`) is the single client-side source of truth:
  proposed correction, explicit include/exclude/defer, teaching examples, contextual conditions.
  Every edit goes through `commit()` in the page, which pushes the undo stack.
- **All selection, inference, propagation and consequence computation is backend-side.** The
  frontend computes only layout (petal geometry, label placement), presentation-level evidence
  summaries, and whether a cached proposal still matches the working boundary.
- A proposal is advisory: machine suggestions are shown as rings; only explicit reviewer actions
  change membership, and saving records a boundary version without executing any repair.

### Reference governance (planner regions only)

`/?plan=osce` or `/?plan=wall-street` opens a reference-planner case as an ordinary review
region, created once by `POST /api/reference-plans/cases/{id}/region`.
- **Bridge.** Each document is a table whose rows are its mentions, with the columns Before /
  Mention / After.
- **Unchanged workflow.** The entity-correction flow (Views 1–4, Repair Impact, boundary save)
  runs as before.
- **Separate governance state.** `GovernanceScope` wraps Views 2 and 3 and provides a second,
  separate state through `useGovernance()`: the case, the saved decisions, one draft and its
  preview.
- **Two ledgers that never write to each other.**
  - Reference decisions are written only by Save / Undo / Retract in View 3, to
    `/api/reference-plans/decisions`.
  - The working boundary is written only by the existing boundary actions.

## Checks

```bash
cd backend && .venv/bin/ruff check app tests && .venv/bin/pytest -q
cd frontend && npm run lint && npm test && npm run build
cd frontend && npm run e2e:smoke         # dependable smoke test (own backend + dev server)
```

`npx playwright test e2e/reference-governance.spec.ts` covers the planner regions (both cases).
`npx playwright test` runs every spec. In `e2e/boundary-editor.spec.ts`, 8 tests fail because they
use selectors from an earlier UI (`semantic-context-map`, `pattern-case-*`, an "Advanced" toggle).
That spec also writes screenshots into `docs/screenshots/` before failing. The real-data specs
skip unless their environment flags are set.
