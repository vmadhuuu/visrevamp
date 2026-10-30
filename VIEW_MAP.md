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
  - `GovernanceOverview.tsx`: governed regions only (replaces the queue). It shows populations
    ranked by disputed mentions × contexts, and the open population's recurring disagreement
    patterns ("working X → a source proposes Y"). Badges flag *recurring*, *context-dependent* and
    *unsupported reach* (mentions a blanket fix would change with no source proposing it).
    Clicking a pattern highlights its mentions in Views 2 and 4.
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
- **Governed regions (`?plan=<case>`):** `ReferenceEvidenceStrip.tsx` sits above the table,
  read-only. It shows:
  - the source sentence;
  - what every source says, labelled by role: the working annotation (marked when it is an AI
    run), optional references, and AI predictions with scores, plus further AI candidates;
  - the same text grouped by the shared context grouping (`Group by`): per group, the working
    labels and how many each source disagrees with; per mention, its plan status.
  It works with one AI source and no reference, reads `useGovernance()` and renders nothing for
  ordinary regions.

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
- **Governed regions:** a compact **decision menu** above the tabs is always available:
  - Confirm / Correct, Policy / Authority, Exception, Authorize scope, Defer;
  - choosing an action opens the **Governed decision** tab (`AuthorityDecisionPanel.tsx`) with
    only that action's controls.

  The default tab stays **Entity correction**, unchanged.
  - **Default action:** Policy / Authority only when a competing reference disagrees; otherwise
    Confirm / Correct, so ordinary errors need no policy.
  - **Decisions:** adopt a source (a reference or an AI source), NIL policy, explicit label (from
    any source or AI candidate), missing target, confirm the working annotation, defer, or forbid
    a label.
  - **Scope:** this mention, this document, this context group (the shared grouping),
    context contains…, similar contexts, or every mention of the text (which needs a
    justification). Exceptions and a rationale are given with it. An exception names the
    broader saved decisions it overrides.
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
- **Reference-planner cases: a Consequences mode** (`consequence/`, switch in the View 4 header;
  Boundary is the default and is unchanged).
  - **Field:** the same radial layout (`computeFieldLayout`), with petals = the shared context
    grouping (`Petals` selector: document or any label-free feature) and the pole = the selected
    mention. The radius is context distance; no plan or label is a layout input.
  - **Glyphs:** the core is the current annotation, the ring the planned outcome, and chips the
    target(s). A dashed halo marks an A/B difference; ◇ marks a mention whose outcome departs from
    its petal's majority; a View 1 pattern dims the rest.
  - **Petal bands:** two thin arcs per petal give the distribution of outcome statuses and of
    resulting targets in that context group.
  - **Candidates:** A is the saved plan or a pinned draft, B is View 3's draft. Both come from
    POST /preview only.
  - **Files:** `ConsequenceOverlay.tsx` (container), `ConsequenceField.tsx` (SVG),
    `consequenceModel.ts` (contract, legend, A/B comparison), `consequenceLayout.ts` (stable
    geometry). Design: `docs/reference-planner/consequence-overlay.md`.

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

## Workflow guide (governed regions)

`frontend/src/governance/WorkflowGuide.tsx`, above the views: Discover → Inspect → Decide →
Preview, each step's state, and the next action.

## Planned consequences panel (governed regions)

- **Purpose:** the planner's exact outcome counts (changed, retained, blocked, conflicting,
  unresolved) for the draft's preview, or the saved plan when there is no draft. For each status
  it lists the affected context groups and every mention with its reason and decisions.
- **Files:**
  - `frontend/src/views/consequence-preview/PlanConsequencePanel.tsx`;
  - its dock `ConsequenceDock.tsx`: "Governance plan" or "Machine boundary" (Repair Impact), one at
    a time and never mixed; it follows the latest action.
- **"Apply repairs"** is shown disabled: saving a decision never changes an annotation.
- **Never saves.** Save, undo and retract are View 3's ledger actions, each a new version.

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
