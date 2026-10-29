# Views 5–7 visual simplification

Historical first pass; superseded by the [Archipelago revision](boundary-archipelago.md).

This is a presentation pass following the accepted Phase 5 and workflow audit. No backend source,
request payload semantics, inference/acquisition parameters, evaluation algorithm, versioning or
provenance changed. Phase 6 remains unimplemented.

## View 5 — Repair Boundary Inspector

One continuous contextual mosaic replaces the three spectrum columns. Fixed context neighborhoods
contain a blue outline around backend likely-include cells, a hatched/dashed unresolved fringe,
and unfilled outside cells. The outline follows the proposed set, including disconnected pieces;
it is not the authorized affected set. Its geometry comes only from existing backend suggestions.
There are no graph links, probability axis, Gaussian fields or spatial scope decisions.

Neighborhoods use the exact stored target header and table-header tuple returned with the inference
inspection context. Canonical case IDs order neighborhoods' occurrences, with layout partitions of
at most 24 cases. A neighborhood's key excludes proposal state, teaching roots and authorization.
Consequently teaching changes contours without moving occurrences between schema neighborhoods.
These are **presentation neighborhoods, not newly inferred semantic communities**: the current
inspection API supplies teaching paths rather than full graph adjacency. Actual graph connections
and feature-channel explanations remain available in the selected case's “Why this proposal?”
disclosure. This preserves frozen semantics without inventing a graph clustering model.

At approximately 20 cases, all individual marks are visible. Above 60 cases, compact tiles show
miniature boundary/fringe patterns and counts; selecting a tile opens occurrences and highlights
its cases. At 100 and 500, the same stable layout and drill-down apply. No cases are sampled away.
The selected neighborhood opens automatically, including selection through Teach Next or other
views. Tiles can collapse, and overlays transition subtly over 200 ms. While inference updates,
old proposals are withheld, preserving stale-result protection.

Human decisions remain strongest: filled marks and ✓ / × / Ⅱ / · encode include/exclude/defer/
undecided. Supporting examples have a square border; counterexamples have a diamond border.
Collapsed tiles also preserve human glyphs and independent teaching marks. Proposal contour/fringe
is subordinate. Selected-case details show both proposal and human state. Scores and path/channel
values remain under Research details.

Group selection uses the existing shared filter/selected-case state: View 2 highlights available
locations, View 3 opens the first occurrence, and View 6 acts on the shared selected occurrence or
explicit selected set. Individual selection restores individual inspection. There is no second
selected-case model.

## View 6 — Boundary Controls

The radial orbit is removed, including its unused component file. Three actions form the common path:

- **Approve boundary** previews the resolved, editable, currently undecided proposals. Confirmation
  calls the existing acceptance operation; cancel changes nothing. Existing include/exclude/defer
  decisions remain protected and unresolved cases remain untouched. The preview expires when its
  proposal, working state or selection changes. For a capped region, it explicitly identifies the
  editable population; it does not authorize inspection-only occurrences.
- **Mark selected as exception** explicitly excludes the shared selected cases. It neither adds nor
  removes teaching evidence. Its label/help distinguishes exclusion from counterexample teaching.
- **Teach Next** retains the exact frozen query, reasons, preview pipeline and independent teaching
  commit. It is optional. The two counterfactual alternatives retain their meaningful transition
  counts and can highlight changes in View 5.

Advanced contains existing Include / Exclude / Defer / reset, supporting/counterexample/remove
teaching, advisory feedback, structured conditions, refresh and existing proposal actions. Its
controls start collapsed. Duplicate filter chips and the main-path proposal-count legend are removed.
Teach Next no longer creates a nested scroll area that compresses a radial display; View 6 has one
content scroll area when disclosures require it.

With no teaching, the frozen model may leave every case unresolved. Approval then remains unavailable;
reviewers can authorize cases directly in Advanced or optionally teach an example. No implicit
supporting seed or automatic membership was introduced to enable a shortcut.

## View 7 — Consequence Preview

Four clickable tiles summarize the existing backend projection:

| Tile | Source fields |
|---|---|
| Would change | `would_change`, `would_change_annotation_ids` |
| Preserved / excluded | `unchanged` + `exceptions`, their respective ID lists |
| Deferred | `explicitly_deferred`, `explicitly_deferred_annotation_ids` |
| Not authorized | `unreviewed`, `unreviewed_annotation_ids` |

These are human-scope categories. Unknown counts remain unknown. A separate dashed machine-unresolved
indicator uses only backend `node.suggestion === unresolved`; it explicitly says it may overlap
human decisions and is never added to the primary composition. Clicking categories coordinates the
existing shared filter/selection across the interface, including the inspector.

Coverage, mismatch counts, similarity spread and verification cost move into Research details.
Save Boundary resides here as one explicit action, separate from Apply Repair. Save uses the original
mutation and never executes. Apply Repair is visibly disabled with an explanation: the workflow
audit found that saved-boundary execution is not connected. This pass does not pretend to implement
that missing backend contract.

## Layout compromises

View 5 moves alongside View 2 in the upper center to become prominent; View 4 uses the full lower-center
width. The context map becomes narrower. Existing minimum workspace dimensions remain 1400 × 820;
this is not a mobile redesign. Source-map coverage and the 150-case writable region cap are unchanged.
Schema-based presentation neighborhoods cannot claim to reveal all semantic graph communities.
Large populations retain all occurrence IDs and use visual aggregation rather than virtualization.

## Validation and evidence

- Backend: Ruff passed; full pytest **226 passed**.
- Frontend: lint and TypeScript/Vite production build passed; full Vitest **57 passed**.
- Current boundary browser suite: **8 passed**, including the four retained regressions and four new
  population/approval checks. Final captures include 24, 100, 500 and 561-case fixtures.
- Added six unit checks: three stable mosaic/contour checks, two consequence separation/save checks,
  and one collapsed teaching-versus-authorization glyph check. Existing regression coverage remains.
- All ten [frozen source hashes](benchmarks/boundary-ux/frozen-sources.json) match the accepted sources.
- No backend or offline evaluation source changed. Optional live dataset browser audits were not
  rerun during this presentation pass; the live audit's drill-down/disclosure selectors were adapted.
- The existing Vite large-chunk warning remains (approximately 680 kB before gzip).

The browser screenshots use explicitly mocked UI populations and composition fixtures, **not research
benchmark data**. They verify layout and interaction, including approximately 20, 100 and 500 cases
and the existing 561-case stress fixture. This pass makes no new accuracy or acquisition claims.
The earlier [real-source workflow audit](repair-boundary-workflow-audit.md) remains separate evidence.

[Snapshot gallery](screenshots/boundary-ux/index.html) ·
[24 cases](screenshots/boundary-ux/population-24.png) ·
[100 cases](screenshots/boundary-ux/population-100.png) ·
[500 cases](screenshots/boundary-ux/population-500.png) ·
[Approval preview](screenshots/boundary-ux/approval-preview.png) ·
[Saved boundary and consequence composition](screenshots/boundary-ux/approved-saved.png) ·
[Coordinated category highlight](screenshots/boundary-ux/consequence-highlight.png).

## Files changed in this pass

- `frontend/src/components/BoundaryInspectionView.tsx` — mosaic, independent overlays, drill-down and disclosed evidence.
- `frontend/src/features/repair-boundary/boundaryMosaic.ts` — stable schema presentation grouping and contour geometry.
- `frontend/src/components/RepairBoundaryView.tsx` — common-path controls, confirmation and Advanced disclosure.
- `frontend/src/components/TeachNextPanel.tsx` — optional wording and removed nested scroll constraint.
- `frontend/src/components/ConsequenceProgressView.tsx` — authoritative category tiles, separate unresolved overlay, save/apply affordances.
- `frontend/src/features/repair-boundary/BoundaryEditorPage.tsx` — layout, group coordination and single Save placement.
- Deleted `frontend/src/components/BoundaryScopeOrbit.tsx` — obsolete radial display.
- `frontend/src/features/repair-boundary/boundaryMosaic.test.ts`, `frontend/src/components/BoundaryInspectionView.test.tsx`, `frontend/src/components/ConsequenceProgressView.test.tsx` — stable grouping, geometry, aggregation, overlays and callback checks.
- `frontend/src/features/repair-boundary/BoundaryEditorPage.test.tsx`, `frontend/src/features/repair-boundary/RealBoundaryEditorPage.test.tsx` — existing semantic regressions adapted to disclosure and shared summary hooks.
- `frontend/e2e/boundary-editor.spec.ts` — existing regressions plus population screenshots, stable layout, exception independence, conservative bulk confirmation and consequence coordination.
- `frontend/e2e/workflow-audit.spec.ts` — occurrence drill-down and Advanced selectors adapted for future live audits.
- `README.md`, `docs/decisions.md`, this report, screenshot gallery and frozen-source validation artifact.
