# View map

The workspace is one page (`frontend/src/app/BoundaryEditorPage.tsx`) with four numbered views
and a consequence panel. The page owns all workspace state and passes each view its data and
callbacks; views never talk to each other directly. Numbers below are the badges shown in the UI.

> Older code comments use an earlier six-view numbering:
> - their "View 3" (Enquiry Lens) and "View 4" (entity decision) are both today's View 3;
> - their "View 5" (radial field / repair boundary) is today's View 4;
> - their "View 6" (decision threads) is the unmounted `legacy/DecisionThreads.tsx`.

## Layout

```
┌ App bar: dataset · current task · undo / revert / history ───────────────────────────────┐
│ 1 Repair            │ 2 Table Context (source)      │ 4 Repair Boundary (petal field)     │
│   Opportunities     ├───────────────────────────────┤   + boundary teaching panel          │
│   (queue + hexmap)  │ 3 Entity Diagnosis (evidence) ├─────────────────────────────────────┤
│                     │                               │ Repair Impact (consequence preview)  │
└─────────────────────┴───────────────────────────────┴─────────────────────────────────────┘
```

## View 1 · Repair Opportunity Overview (UI: "Repair Opportunities")

- **Purpose:** choose what to review next. Recommended tasks (repair-ready mention populations)
  and explored tasks, plus a hexmap of the dataset's semantic map highlighting the open task's cells.
- **Folder:** `frontend/src/views/opportunity-overview/`
  - `OpportunityOverview.tsx`: primary; the panel.
  - `OpportunityExplorer.tsx`: queue lists and task summary.
  - `MentionHexMap.tsx`: d3-hexbin map of mentions.
- **Inputs:**
  - opportunities (`api.realBoundaryOpportunities`), explored tasks (`api.reviewExploration`) and
    the semantic map (`api.globalSemanticMap`), all fetched by the page;
  - the selected region and case ids.
- **Outputs:**
  - `onSelect(regionId)` opens a task; unknown ids go through `api.openExploreTask`.
  - `onCellSelect(caseId)` selects an occurrence.
- **Interactions:** select task, select cell on the map. Loading or open errors are shown inline.

## View 2 · Source Context Explorer (UI: "Table Context")

- **Purpose:** show the selected occurrence in its source: neighbour rows of its table, and up
  to 8 rows of the same mention from other tables. Text datasets use the same table adapter (a
  sentence window as the row).
- **Folder:** `frontend/src/views/source-context/`
  - `SourceContextExplorer.tsx`: primary; panel and header.
  - `TableContextView.tsx`: the table.
  - `FilterStepper.tsx`: steps through a View 4 group filter.
  - `relatedRecords.ts`: pure ranking of rows from other tables.
- **Inputs:** selected case; related cases; columns highlighted by View 3's evidence focus; the
  active group filter.
- **Outputs:**
  - `onRelatedCaseSelect(caseId)` changes the selected occurrence.
  - Filter step and clear.
- **Interactions:** click a related row; step through or clear a filter; columns light up when
  View 3 inspects evidence.
- **Reference-planner cases (`?plan=osce`, `?plan=wall-street`):** `ReferenceEvidenceStrip.tsx`
  sits above the table, read-only. It shows:
  - the source sentence;
  - each reference's and prediction's label, marked as agreeing or disagreeing with the working
    annotation;
  - every mention of the same text in the case, with its saved or previewed plan status.
  It reads `useGovernance()` and renders nothing for ordinary regions.

## View 3 · Evidence & Decision Workbench (UI: "Entity Diagnosis")

- **Purpose:** decide what the selected occurrence should link to. It shows candidate entities
  with label-blind evidence (name match, context fit, other cells, search rank). The Enquiry Lens
  compares two interpretations with recorded and AI-validated checks. The reviewer chooses
  **Keep / Replace / NIL**, which defines the seed correction. Nothing here authorizes a repair.
- **Folder:** `frontend/src/views/evidence-workbench/`
  - `EvidenceWorkbench.tsx`: primary; the panel.
  - `EntityDiagnosisView.tsx`: lens and candidate composition.
  - `EntityCandidatesView.tsx`: candidate list and actions.
  - `AiEvidenceDetective.tsx` (Enquiry Lens) and `EntityEvidenceCanvas.tsx`.
  - `candidate-atlas/`:
    - `CandidateEvidenceAtlas.tsx`: the atlas;
    - `CandidateEvidenceTable.tsx`: the evidence ledger;
    - `CandidateEvidenceField.tsx`: candidate scatter;
    - `ProfileGlyph.tsx`, `CandidateTooltip.tsx`, `atlasShared.ts`.
  - `logic/`: pure evidence computations, including `candidateEvidence`, `candidateSignals`,
    `entityPartition`, `entityEvidence`, `lensBaseline`, `sourceContext` and
    `evidenceQuestions` (query hook).
- **Inputs:**
  - selected case, current correction, read-only flag;
  - linked cells from View 1's review evidence;
  - `api.evidenceQuestions`, `api.entities` (entity search).
- **Outputs:**
  - `onCorrection(decision, entity, source)`: sets the seed correction (page:
    `establishCorrection`).
  - `onSourceFocus` / `onEvidenceFocus`: highlight View 2 columns.
  - `onHypothesis`: feeds View 4's boundary clue.
- **Interactions:** inspect candidates; search entities; ask and answer evidence questions;
  choose Keep / Replace / NIL.
- **Reference-planner cases:** a second tab, **Reference authority** (`AuthorityDecisionPanel.tsx`),
  is added; the default tab stays **Entity correction**, unchanged.
  - **Decisions:** adopt a reference, NIL policy, explicit label, missing target, confirm the
    working annotation, defer, or forbid a label.
  - **Scope:** this mention, this document, context contains…, similar contexts, or every mention
    of the text (which needs a justification). Exceptions and a rationale are given with it.
  - **Preview:** never saved.
  - **Ledger:** save, undo and retract, each as a new version.
  - **Separation:** nothing in this tab edits the working boundary.
  - **Enquiry Lens:** the backend never sends these cases to the provider; the lens shows
    "AI unavailable".

## View 4 · Petal / Graph Visualization (UI: "Repair Boundary")

- **Purpose:** show and govern where the seed correction would propagate.
  - **The radial evidence field.** The pole is the seed or teaching example. Each occurrence sits
    at its graph path distance, petals are contexts (table layouts), and the gate circle is the
    connection gate. Rings show the backend proposal and cores the human decision.
  - **The boundary panel below:** teaching examples, Teach Next, accept suggestions,
    include / exclude / defer.
- **Folder:** `frontend/src/views/petal-graph/`
  - `PetalGraphView.tsx`: primary; the panel. Its header holds `ProposalDeltaBar.tsx` and
    `BoundaryClueBar.tsx`.
  - `BoundaryInspectionView.tsx`: field container, mosaic, decisions.
  - `evidence-field/`:
    - `EvidenceField.tsx`: SVG rendering and interaction;
    - `fieldLayout.ts`: pure placement, force pass, fitting and hit areas;
    - `petalRegions.ts`: petal and hull geometry;
    - `labelLayout.ts`: group label placement;
    - `LeanLegend.tsx`: petal colour legend;
    - `fieldConstants.ts`: palette, metrics, types.
  - `layout/evidenceField.ts`: gates, path distance, sectors, leans, witness edges.
  - `layout/boundaryFlowGeometry.ts`.
  - `RepairBoundaryView.tsx`: teaching and authorization panel.
  - `OccurrenceHex.tsx`.
  - `hooks/useBoundaryTeaching.ts`: `api.teachNext`, `api.previewBoundaryTeaching`.
  - `logic/boundaryClue.ts`, `logic/patternEvidence.ts`.
  - Spectrum helpers are imported from the frozen
    `features/repair-boundary/boundarySpectrum.ts`.
- **Inputs:**
  - the backend `BoundaryInference`, from `api.proposeRepairBoundary`, which the page requests
    400 ms after any teaching input changes;
  - the working boundary;
  - region cases, selection, and preview rings.
- **Outputs:**
  - `onDecide(ids, include|exclude|defer)` and `teachCase(id, label)`;
  - `acceptSuggestions(ids)`;
  - `onGroupSelect` filter and `onCaseSelect`;
  - contextual scope (`toggleClueScope`);
  - hover (`state/hoverStore`).
- **Interactions:**
  - brush, zoom and click occurrences, contexts or gates (selection only);
  - explicit decisions;
  - teach supporting or counter examples;
  - accept proposals;
  - scope to a clue.
- **Algorithms (backend, not here):** context graph, HarmonyGNN embedding and connection gates
  (`backend/app/boundary_graph/`).

## Consequence Preview Panel (UI: "Repair Impact")

- **Purpose:** before anything is saved, show what the current scope would change: changes,
  keeps, conflicts and deferrals. A drawer lists before → after per source cell. With no
  reviewer decisions yet it previews the machine proposal ("if approved"). Nothing is executed.
- **Folder:** `frontend/src/views/consequence-preview/`
  - `ConsequencePreviewPanel.tsx`: primary; the bar, save button and drawer.
  - `RepairImpactBar.tsx`, `ConsequenceDiffView.tsx`.
  - `impactSegments.ts`: pure segment model.
  - `useConsequencePreview.ts`: the two `api.consequenceProjection` queries.
- **Inputs:** working boundary (authorized include/exclude, deferrals); machine proposals and
  conflicts; region case ids. The backend computes the projection (`backend/app/consequences.py`).
- **Outputs:**
  - Save boundary: `api.createRepairBoundary` or `api.reviseRepairBoundary`, version-checked
    (409 on a stale write).
  - Selecting a segment opens the drawer.
  - Selecting a row selects the occurrence.
- **Interactions:** inspect segments; open or close the drawer (Escape closes); save. Undo,
  revert and history are in the app bar.

## Which file to edit

| I want to change… | Edit |
|---|---|
| Panel arrangement, grid sizes, which view gets which data | `app/BoundaryEditorPage.tsx` (JSX at the end) |
| App bar | `app/AppBar.tsx` |
| What a correction / undo / save does | `app/BoundaryEditorPage.tsx`, `app/correction.ts`, `state/boundaryState.ts` |
| Queue list or hexmap | `views/opportunity-overview/OpportunityExplorer.tsx`, `MentionHexMap.tsx` |
| Source table rendering or related rows | `views/source-context/TableContextView.tsx`, `relatedRecords.ts` |
| Candidate list, Keep / Replace / NIL | `views/evidence-workbench/EntityCandidatesView.tsx` |
| Enquiry Lens | `views/evidence-workbench/AiEvidenceDetective.tsx` (+ `.css`), `logic/` |
| Candidate atlas charts | `views/evidence-workbench/candidate-atlas/*` |
| Petal positions, rings, gate geometry | `views/petal-graph/evidence-field/fieldLayout.ts`, `layout/evidenceField.ts` |
| Petal shapes or labels | `views/petal-graph/evidence-field/petalRegions.ts`, `labelLayout.ts` |
| Glyph drawing, hover cards, brushing, zoom | `views/petal-graph/evidence-field/EvidenceField.tsx` |
| Boundary teaching / authorization panel | `views/petal-graph/RepairBoundaryView.tsx` |
| Repair Impact bar or drawer | `views/consequence-preview/*` |
| Reference governance (planner cases): state, form rules | `governance/useReferenceGovernance.ts`, `governance/decisionForm.ts` |
| Reference governance panels | `views/source-context/ReferenceEvidenceStrip.tsx`, `views/evidence-workbench/AuthorityDecisionPanel.tsx` |
| Colours and Tailwind tokens | `styles/semanticColors.ts`, `styles/boundaryUi.ts` |
| API calls or response types | `services/api.ts`, `types/<domain>.ts` |
| Inference, propagation, consequences | backend: `app/boundary_graph/`, `app/real_data/`, `app/consequences.py` |
