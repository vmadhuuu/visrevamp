# Real-data CEA review and repair-boundary architecture

## Correction-first human workflow

```text
AI-generated CEA annotations
    ↓ simple label-blind prioritization
Ambiguous Entity | Missing Candidate / NIL | Conflicting Recurring Link
    ↓ recurring-mention context grouping
Provisional semantic patterns and representatives
    ↓ human inspects the actual source table
Keep current | Choose candidate | Search entity | NIL | Defer
    ↓ concrete, versioned entity correction
Repair boundary teaching (Included | Excluded | Deferred)
    ↓ examples and counterexamples
Non-authorizing machine scope proposal
```

The human-facing task is: **Given a table cell and its context, what entity should this cell link
to?** VisRevamp does not ask a reviewer to select an abstract repair strategy. A boundary becomes
teachable only after the reviewer establishes a concrete Keep, Replace, or NIL decision for a
specific case. That decision is persisted in each immutable boundary-version snapshot as
`proposed_correction`; it is never executed by saving the boundary.

The SQL `RepairOpportunity` record and its API route remain as a compatibility envelope for
readiness metadata. They are not presented as an intermediate user concept. The three-view UI
labels the selector **Review pattern** and exposes only these CEA situations:

| Situation | Observable, label-blind condition | Human decision |
|---|---|---|
| Conflicting Recurring Link | A recurring normalized mention spans multiple tables and has more than one distinct current prediction | Decide which contextual occurrences should share one concrete entity correction |
| Ambiguous Entity | The stored candidate cache contains more than one distinct entity for the mention | Choose the intended entity from table context |
| Missing Candidate / NIL | A current prediction is NIL or no cached candidate set is available | Search another entity, choose NIL, Keep when possible, or Defer |

Precedence is conflict, then ambiguity, then missing-candidate/NIL. Internal confidence, recurrence,
candidate sparsity, and context signals remain compact “why surfaced” evidence; they are not
separate human tasks or correctness labels. Tough Tables cases with neither predictions nor
candidates are shown honestly as not ready for entity correction rather than forced into boundary
teaching.

## Lightweight MAmmoTab25 selection

MAmmoTab25 discovery aggregates existing label-blind pattern-feature groups by normalized surface
mention. It unions stable target and source-table IDs, then retains recurrent, nonnumeric,
nongeneric mentions with 5–150 real cases. Stored published predictions and the existing local KG
candidate cache determine the three situations above. No benchmark reference or correctness field
is opened.

Ordering uses an operational actionability score, not calibrated confidence:

```text
2 × cached-candidate/current-prediction matches
+ 6 × source-table diversity
+ 0.1 × source-table count (capped at 20)
+ 0.25 × cached candidate count (capped at 5)
+ stored contextual heterogeneity
```

The top three actionable recurring mentions are materialized as canonical `RiskRegion` and
`AnnotationCase` records. The score only orders review; it never authorizes repair.

## Semantic Context Map

VisRevamp groups recurring mentions and clusters their surrounding table contexts using semantic
similarity to expose different contextual usages. For each case, the local representation contains
the target column header, table headers, and neighboring values in the target row, excluding the
target cell itself. A deterministic local TF-IDF unigram/bigram representation supplies semantic
cosine similarity. The existing transparent graph additionally retains small lexical, candidate,
structural, and current-prediction components with weights:

```text
semantic 0.55 · structural 0.25 · lexical 0.10 · candidate 0.05 · prediction 0.05
```

For each case, the six nearest neighbors above `0.56` form an undirected threshold graph;
deterministic connected components are the provisional patterns. Singleton components remain
visible, up to seven patterns. Representatives are ranked by mean within-pattern similarity and
diversified across source tables. This is straightforward context organization, not a novel
clustering contribution.

The same local TF-IDF matrix is reduced to two dimensions with deterministic two-component
truncated SVD (`random_state=0`). Each axis is normalized into `[0.07, 0.93]`; the resulting
coordinates are persisted on the canonical review region as `semantic_map_points`. Every point
stores its stable case ID, coordinates, pattern/cluster ID and center, concise cluster label,
data-derived context terms, representative flag, table ID, current entity, and secondary review
priority. It deliberately stores no repair-boundary state. D3 consumes these upstream coordinates
without recomputing either projection or cluster membership.

The React/D3 view renders the map as independent layers: soft per-cluster density contours,
`d3-hexbin` density cells, selectively emphasized cases, collision-adjusted cluster labels, a lexical
recurrence contour, current boundary markers, proposal halos, representative/selection accents, and
tooltips/callouts. Hexagons aggregate only screen positions produced by D3 scales and use the
dominant semantic cluster for their pastel fill. The recurrence contour highlights equal normalized
surface forms across contexts; it neither changes nor predicts permission. Zoom/pan changes detail
level only and never changes stored coordinates.

Cluster labels are derived from real headers and surrounding row tokens. Explicit year/date and
numeric shapes are recognized first, followed by small transparent vocabularies for astronomy,
automobile/manufacturer, film/media, political/constituency, publication, geographic,
sports/competition, organization, taxonomic, and person context. A descriptive source header is
used when available; otherwise the honest fallback is **Sparse / unclear context**. Current case
identity is always the actual surface value. Included, Excluded, and Deferred are foreground marker
encodings separate from the pastel semantic regions; Deferred never replaces the value with `?`.

## Human-governed repair scope

After a concrete correction exists, the right panel asks: **Where else should this verified
correction apply?** Included authorizes that correction for a case; Excluded deliberately keeps it
outside this correction; Deferred records that the scope decision remains unresolved. None of
these states is a universal correctness label.

Positive examples must be Included and counterexamples must be Excluded. The existing proposal
generator compares cases with the closest teaching examples using the same stored label-blind
features. Suggestions remain an overlay tied to the concrete correction and working-state
fingerprint. They do not alter membership until explicitly accepted, and an acceptance remains an
undoable edit. A saved version preserves correction, membership, examples, conditions, and
provenance; no preview or execution endpoint is invoked.
