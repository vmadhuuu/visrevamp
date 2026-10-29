# Repair Boundary Archipelago, Compass and Impact Quilt

Historical pass; superseded by the [Repair Boundary Flow](repair-boundary-flow.md).

Presentation-only revision after the accepted Phase 5. Frozen boundary inference, graph construction,
Teach Next scoring, backend state/locking/versioning/provenance and offline evaluation are unchanged.
No Phase 6 features are implemented.

## Lower analytic band

The original three-column workspace and View 2 upper-center column are retained. View 2 no longer
shares its column with View 5. The upper-right contains View 3 source context. The lower band contains
compact View 4 repair choices at left, full-column View 5 as the central visual, and Views 6/7 stacked
at right. View 4 reuses the existing candidate evidence and decisions in a compact rail/profile;
it does not rerank candidates. Workspace minimum dimensions remain 1400 × 820.

## Exact island assignment and geometry

View 5 reads only the shared conservative backend inference and its runtime inspection cases.
Cases are assigned to islands by **exact equality** of:

1. dataset ID;
2. stored target-column header;
3. ordered stored table-header tuple.

The tuple is serialized as an unambiguous JSON key. Header text is retained as stored, not stemmed,
normalized or embedded. If any nonblank target/table header exists, this schema key is used. Missing
schema falls back to the same dataset and source table; cases without a source table remain singleton
islands keyed by canonical annotation ID. There are no arbitrary 24-case splits, inferred graph
communities, visual convenience clusters or gold inputs. A 500-case schema relationship remains one
island. Same schema does **not** imply same row meaning: mixed proposals and contextual exceptions
can coexist in one island, with the individual runtime row and graph witnesses available on selection.

The inspection API supplies teaching paths rather than full graph adjacency, so this pass does not perform frontend graph clustering. Hex adjacency is compact packing of a shared schema relationship, not a weighted graph edge.

Schema keys order islands on fixed abstract shelves. Canonical annotation IDs order occurrences in
an outward hex spiral. Coordinates and assignment exclude teaching, authorization, support values
and machine state. Island distance is **not quantitative similarity**. The visualization abstracts
repair scope; it is not a classifier. Teaching changes cells and contours without changing IDs or
slots. A drill-down enlarges only the chosen island as a focus lens; other islands retain anchors.
Lens centers may be clamped to keep cells in the viewport. This local enlargement is presentation,
not a change in contextual membership. The inspector scrolls internally for a large focused island.

At roughly 20 cases, individual occurrences are exposed. Above 60, islands show compact packed
patterns and a count, with all canonical occurrences retained. Compact counts retain human-decision counts and teaching presence, even when the centered count overlays a cell. Selecting a cell or island opens
individual inspection. Selection from Teach Next or another view opens the corresponding island.
Initial large populations remain aggregated. No arbitrary subsampling or second selection model is
introduced. Loading withholds stale proposal marks as before.

Proposal mapping uses **only `node.suggestion`**:

| Frozen backend state | Proposal rendering |
|---|---|
| `likely_include` | Pale blue cell bed and exposed-edge blue contour around exactly these hex cells |
| `unresolved` | Hatched fringe cell bed |
| `likely_exclude` | Unfilled outside cell bed |

Disconnected include pieces remain disconnected. Proposal contours do not imply authorization.
Support balance remains available only in the original research disclosure, not as a layout axis.
Human decisions overlay smaller filled hexes with ✓ include, × exclude, Ⅱ defer, · undecided; supporting
teaching has a square border, counterexamples a diamond. Selection has a dark outline; temporary
counterfactual changes have dashed amber outlines. These encodings remain independent, including
contrary human decisions and teaching roles. Real graph-path witnesses explain selected cases.

## Boundary Compass

A selected-case occurrence sits at the compass center. Three fixed action arms lead to:

- **Approve boundary:** preview only editable, currently undecided `likely_include` cases. The preview
  lists the count and renders their cells. Confirmation invokes the existing acceptance callback.
  Cancel performs no update. Existing human include/exclude/defer, unresolved and proposed-outside
  cases are untouched. Preview signatures invalidate on working/proposal/selection changes. The
  existing writable-region cap remains explicit; inspection-only cases are never authorized.
- **Exception:** human exclusion only; the tooltip explicitly says it does not add counterexample
  teaching. The teaching border remains independent. Counterexample teaching is in Advanced.
- **Teach next:** the same frozen query and preview controller. A nonmodal floating disclosure shows
  the recommendation reason and both real backend counterfactual alternatives. Other views remain
  interactive for contextual inspection. Explicit teaching commits preserve authorization.

Advanced retains existing membership, teaching, feedback, advisory conditions and proposal actions.
Advanced acceptance actions retain their prior explicit behavior; the common Approve Boundary path
is stricter and authorizes proposed-inside only. With all cases unresolved, approval stays disabled;
no implicit positive example or authorization is added to enable a shortcut.

## Repair Impact Quilt

Canonical-ID occurrences form a compact staggered hex fabric. The **backend consequence projection**
provides each primary category; no suggestion is converted into consequence membership:

| Category | Projection fields |
|---|---|
| Would change | `would_change_annotation_ids`, `would_change` |
| Preserved / excluded | `unchanged_annotation_ids` + `exception_annotation_ids`, their counts |
| Deferred | `explicitly_deferred_annotation_ids`, `explicitly_deferred` |
| Not authorized | `unreviewed_annotation_ids`, `unreviewed` |

The quilt uses the actual working human glyphs and independent teaching borders. Machine-unresolved
hatching overlays these categories only for cases present in the projection. Its count is the
intersection with this consequence population, not the full inference population or an extra slice.
Unresolved does not become human defer. Unknown facts remain unavailable rather than fabricated.
Clicking a category or individual cell uses the shared selected-case/filter state to coordinate
Views 2/3/5/6. View 2 highlights only supported stored locations; absent map coordinates are disclosed.

Save Boundary remains separate from Apply Repair. Save creates the existing version and never
executes. **Apply remains disabled:** the earlier workflow audit found saved-boundary execution is
not connected. This visual pass does not hide or falsely complete that backend integration gap.

## Validation and screenshots

Browser snapshots use explicitly mocked runtime-only UI populations, not research benchmark data.
They test layout and interaction, with no new accuracy or acquisition claims. See the
[gallery](screenshots/boundary-archipelago/index.html) and validation artifacts in
`docs/benchmarks/boundary-archipelago`. The prior real-source workflow audit remains separate evidence.

## Files changed

- `frontend/src/components/BoundaryInspectionView.tsx`: SVG islands, contours, inspection and drill-down.
- `frontend/src/features/repair-boundary/archipelagoGeometry.ts` and its test: schema membership, hex packing and contours.
- `frontend/src/components/OccurrenceHex.tsx`: shared independent occurrence/human/teaching grammar.
- `frontend/src/components/BoundaryCompass.tsx`: selected-case action compass.
- `frontend/src/components/RepairBoundaryView.tsx`: compass, proposed-inside-only approval dialog, nonmodal teaching disclosure.
- `frontend/src/components/TeachNextPanel.tsx`: optional trigger to avoid a duplicate common-path action.
- `frontend/src/components/ConsequenceProgressView.tsx`: real occurrence quilt, primary human scope and secondary unresolved hatch.
- `frontend/src/components/BoundaryViewHeader.tsx`: compact headers for stacked Views 6/7.
- `frontend/src/components/EntityCandidatesView.tsx`, `CandidateEvidenceAtlas.tsx`: compact existing candidate rail/profile for lower-left View 4.
- `frontend/src/features/repair-boundary/BoundaryEditorPage.tsx`: restores full View 2 column and wires the lower band.
- `frontend/src/components/BoundaryInspectionView.test.tsx`, `ConsequenceProgressView.test.tsx`, `frontend/e2e/boundary-editor.spec.ts`: geometry/overlay/coordination and conservative approval coverage.
- Deleted obsolete `boundaryMosaic.ts` and `boundaryMosaic.test.ts` (arbitrary bucket partitions).
- `frontend/e2e/workflow-audit.spec.ts`: drill-down selector adapted for future optional real-data audits.
- `frontend/src/features/repair-boundary/BoundaryEditorPage.test.tsx`: preserves all long-workflow assertions with a per-test timeout and explicit saved-boundary hydration wait.
- `README.md`, `docs/decisions.md`, this report, screenshot gallery and validation/freeze artifacts.

Remaining compromises: exact schema neighborhoods cannot reveal every semantic graph community;
local drill-down changes its display scale; the 150-case writable cap and unconnected Apply contract
remain; the production bundle retains the existing large-chunk warning.
