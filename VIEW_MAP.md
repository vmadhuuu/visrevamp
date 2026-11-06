# View map

The workspace is one page (`frontend/src/app/BoundaryEditorPage.tsx`) with four numbered views
and a consequence panel. The page owns all workspace state and passes each view its data and
callbacks; views never talk to each other directly. Numbers below are the badges shown in the UI.

> Older code comments use an earlier six-view numbering:
> - their "View 3" (Enquiry Lens) and "View 4" (entity decision) are both today's View 3;
> - their "View 5" (radial field / repair boundary) is today's View 4;
> - their "View 6" (decision threads) was an unmounted design, deleted on 2026-11-06.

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
  - `OpportunityOverview.tsx`: every component of the view (tests in `OpportunityOverview.test.tsx`):
  - `OpportunityOverview`: primary; the panel.
  - `OpportunityExplorer`: queue lists and task summary.
  - `MentionHexMap` / `ContextHexMap`: d3-hexbin maps of mentions (with `useMapZoom`, `ZoomControls`).
  - `GovernanceOverview`: governed regions only (replaces the queue). It shows populations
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
  - `SourceContextExplorer.tsx`: every component of the view (tests in `SourceContextExplorer.test.tsx`):
  - `SourceContextExplorer`: primary; panel and header.
  - `TableContextView`: the table; `DocumentReader`, `PhraseTree`, `SourceMatrix` for text.
  - `FilterStepper`: steps through a View 4 group filter.
  - `sourceContext.ts`: pure ranking of rows from other tables (`relatedRecords`), text segments.
- **Inputs:** selected case; related cases; columns highlighted by View 3's evidence focus; the
  active group filter.
- **Outputs:**
  - `onRelatedCaseSelect(caseId)` changes the selected occurrence.
  - Filter step and clear.
- **Interactions:** click a related row; step through or clear a filter; columns light up when
  View 3 inspects evidence.
- **Governed regions (`?plan=<case>`):** `ReferenceEvidenceStrip` sits above the table,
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
  - `EvidenceWorkbench.tsx`: every component of the view (tests in `EvidenceWorkbench.test.tsx`):
    - `EvidenceWorkbench`: primary; the panel.
    - `EntityDiagnosisView`: lens, candidates and Keep / Replace / NIL.
    - `AiEvidenceDetective` (Enquiry Lens) and `EntityEvidenceCanvas`.
    - governed regions: `AnnotationIntent`, `InterpretationPanel`, `ExampleBuilder`,
      `RefinementReview`, `AuthorityDecisionPanel`, `ConsequenceSummary`.
  - `evidenceModel.ts`: pure evidence computations (`entityPartition`, `entityEvidence`,
    `lensBaseline`, `sourceContext`) and `useEvidenceQuestions` (query hook).
  - `evidenceWorkbench.css`: Enquiry Lens and diagnosis styles.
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
- **Governed regions (UI: "Intent & Decision"):** two sections.
  - **A · Annotation intent** (`AnnotationIntent`, cards from `ConventionCard` in `components/common.tsx`):
    the population's annotation conventions (statement, applies when, granularity, authority,
    exceptions) with their state: draft, authorized, referenced (derived: cited by an active saved
    decision) or retracted. Write, authorize, edit (back to draft), retract, undo; each a version.
    Recorded text only: the planner never reads it (`docs/decisions.md` 248–249).
    Under an authorized convention, **Interpretation** (`InterpretationPanel`): ask the compiler
    agent or write the structured interpretation; approve / reject / edit / undo; **Compile &
    verify** shows eligibility against obligations, the precedence check and the semantic caveat,
    then each occurrence's applicability, obligations, evidence, conflicts and eligibility reasons
    (decisions 252–259). Only eligible proposals enter the previewed plan; View 4 is unchanged.
    **Teach by examples** (`ExampleBuilder`, pure helpers in `governance/examples.ts`): mark
    real occurrences (text mention in its passage; table cell with header, row and table
    provenance) as Applies / Does not apply / Unsure, or import the View 1 / View 4 selection; get
    a deterministic scope suggestion or (when configured) the agent's; edit WHEN / THEN / EXCEPT
    with structured controls (closed fields and operators; "Advanced" keeps the JSON editor); see
    each condition's matches and example agreement; preview (View 4 and the dock show it as
    "What-if preview · not authorized"); authorize explicitly. The result is an ordinary authorized
    convention with a proposed interpretation carrying the examples as provenance (decision 261).
  - **B · Repair decision:** the decision card below, plus "Implements", which lists only
    authorized conventions and sets the draft's `convention_id`.
- **Earlier design (decisions 238 and before):** a compact **decision menu** above the tabs:
  - Confirm / Correct, Policy / Authority, Exception, Authorize scope, Defer;
  - choosing an action opens the **Governed decision** tab (`AuthorityDecisionPanel`) with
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
  - `PetalGraphView.tsx`: primary; the panel. Its header holds `ProposalDeltaBar` and
    `BoundaryClueBar`. Mode tests in `PetalGraphView.test.tsx`.
  - `BoundaryField.tsx` (tests in `BoundaryField.test.tsx`):
    - `BoundaryInspectionView`: field container, mosaic, decisions;
    - `EvidenceField`: SVG rendering and interaction; `LeanLegend`: petal colour legend;
    - `RepairBoundaryView`: teaching and authorization panel; `OccurrenceHex`.
  - `petalGraph.ts`: all pure logic, in sections:
    - `evidenceField`: gates, path distance, sectors, leans, witness edges; `boundaryFlowGeometry`;
    - `fieldLayout`: placement, force pass, fitting and hit areas; `petalRegions`: petal and hull
      geometry; `labelLayout`: group labels; `fieldConstants`: palette, metrics, types;
    - `useBoundaryTeaching`: `api.teachNext`, `api.previewBoundaryTeaching`;
    - `boundaryClue`, `patternEvidence`, `view4Mode`.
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
- **Consequence state and steering (decision 260):** with a compiled interpretation View 4 draws the
  compiled plan. Click / Shift-click petals and mentions to select occurrences; the inspector lists
  them (`ChallengePanel`) and "Challenge outcome" opens a Challenge tab: outside intended scope,
  wrong target, insufficient evidence → a structured refinement → "Preview changes" (A = compiled
  baseline, B = reviewer draft, same geometry) → "Review refinement in View 3"
  (`RefinementReview` in `evidence-workbench/EvidenceWorkbench.tsx`), where only "Authorize refinement" makes it active.
- **Intent:** the header names the conventions the shown candidate's decisions cite
  (`overlay-intent`); outcome explanations name the convention behind each decision. The
  experimental "Verify · exp." tab is shown only with `?exp=verify` (decision 250).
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
  - **Files:** `ConsequenceOverlay.tsx` (container, `ConsequenceField` SVG, inspector, challenge
    panel, legend), `consequenceModel.ts` (contract, legend, A/B comparison, stable geometry,
    context groups, elicitation), tests in `ConsequenceOverlay.test.tsx`. Design: `docs/reference-planner/consequence-overlay.md`.

## Consequence Preview Panel (UI: "Repair Impact")

- **Purpose:** before anything is saved, show what the current scope would change: changes,
  keeps, conflicts and deferrals. A drawer lists before → after per source cell. With no
  reviewer decisions yet it previews the machine proposal ("if approved"). Nothing is executed.
- **Folder:** `frontend/src/views/consequence-preview/`
  - `ConsequencePreview.tsx`: `ConsequencePreviewPanel` (primary; the bar, save button and
    drawer), `RepairImpactBar`, `ConsequenceDiffView`, `ConsequenceDock`, `PlanConsequencePanel`.
  - `previewModel.ts`: pure segment model (`impactSegments`) and `useConsequencePreview` (the two
    `api.consequenceProjection` queries).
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

## Repair impact dock (governed regions)

- **Purpose:** the planner's exact outcome counts (changed, retained, blocked, conflicting,
  unresolved) of the SAME artifact View 4 shows (`governance/activeArtifact.ts`): a refinement
  preview (B, with the compiled baseline A), a View 3 draft (with the saved plan), the compiled
  proposal, or the saved decisions; each with its versions and authorization. The saved plan has its
  own line whenever it is not the one shown. In exploration (no decision, nothing compiled) the
  counts are replaced by how to produce a consequence preview. Fixed height in every state, so View
  4's field keeps its scale.
- **View 4 heading state:** Exploring current annotations · Proposed repairs (authorized
  interpretation vN, or not approved) · What-if preview · not authorized · Saved decisions · not
  applied. Nothing is ever shown as applied.
- **Files:** `PlanConsequencePanel` and `ConsequenceDock` (in `consequence-preview/ConsequencePreview.tsx`); the dock keeps the legacy machine boundary
  (Repair Impact) behind "Advanced · legacy machine boundary".
- **"Apply repairs"** is shown disabled: saving a decision never changes an annotation.

## Which file to edit

| I want to change… | Edit |
|---|---|
| Panel arrangement, grid sizes, which view gets which data | `app/BoundaryEditorPage.tsx` (JSX at the end) |
| App bar | `app/AppBar.tsx` |
| What a correction / undo / save does | `app/BoundaryEditorPage.tsx`, `app/correction.ts`, `state/boundaryState.ts` |
| Queue list or hexmap | `views/opportunity-overview/OpportunityOverview.tsx` |
| Source table rendering or related rows | `views/source-context/SourceContextExplorer.tsx`, `sourceContext.ts` |
| Candidate list, Keep / Replace / NIL | `views/evidence-workbench/EvidenceWorkbench.tsx` (`EntityDiagnosisView`) |
| Enquiry Lens | `views/evidence-workbench/EvidenceWorkbench.tsx` (`AiEvidenceDetective`), `evidenceModel.ts`, `evidenceWorkbench.css` |
| Petal positions, rings, gate geometry, shapes, labels | `views/petal-graph/petalGraph.ts` |
| Glyph drawing, hover cards, brushing, zoom | `views/petal-graph/BoundaryField.tsx` (`EvidenceField`) |
| Boundary teaching / authorization panel | `views/petal-graph/BoundaryField.tsx` (`RepairBoundaryView`) |
| Repair Impact bar or drawer | `views/consequence-preview/ConsequencePreview.tsx` |
| Reference governance (planner cases): state, form rules | `governance/useReferenceGovernance.ts`, `governance/decisionForm.ts` |
| Reference governance panels | `views/source-context/SourceContextExplorer.tsx` (`ReferenceEvidenceStrip`), `views/evidence-workbench/EvidenceWorkbench.tsx` (`AuthorityDecisionPanel`) |
| Colours and Tailwind tokens | `styles/semanticColors.ts`, `styles/boundaryUi.ts` |
| API calls or response types | `services/api.ts`, `types/<domain>.ts` |
| Inference, propagation, consequences | backend: `app/boundary_graph/`, `app/real_data/`, `app/consequences.py` |
