# Engineering decisions

## 2026-08-20 — Unresolved repair-boundary membership is Deferred

- A suspicious-region case that is not Included or Excluded is represented as Deferred in the
  canonical repair-boundary membership calculation. Deferred means authorization is unresolved or
  needs more evidence; it is not a correctness judgment.
- The legacy `ambiguous` response key remains as an empty list for compatibility, but the boundary
  teaching workspace does not present it as a fourth membership decision.
- Positive examples remain Included and counterexamples remain Excluded. These teaching labels are
  evidence about the scope of one proposed repair action, not universal correctness labels.
- The canonical `natural_language_intent` field is required and is presented as the specific
  proposed repair action to which the boundary grants or withholds permission.
- Saving a boundary versions this authorization scope only and makes no repair/provider call.

1. **Greenfield scope.** The supplied repository directory was empty. The implementation uses a
   compact module layout while retaining replaceable dataset, annotation, KG, context, and
   propagation boundaries.
2. **SQLite fallback.** PostgreSQL is the Compose/documented state store. SQLite is the no-service
   developer and test fallback so the required no-key demo starts immediately; SQLAlchemy models
   and Alembic are shared.
3. **Fixture seeding.** Application startup idempotently seeds two synthetic tables. This is demo
   data, not fabricated benchmark ground truth or model accuracy.
4. **Preview candidate scope.** Version one bounds interactive retrieval to same-table/same-column
   candidates. The dependency schema carries cross-table edges, but large-dataset construction is
   an offline concern and is not simulated in fixture results.
5. **Interpretability.** Neighbor-context Jaccard and `SequenceMatcher` are used instead of
   downloadable embeddings. Missing evidence is renormalized out. We prefer inspectable evidence
   to pretending this heuristic is calibrated.
6. **No silent CTA mutation.** CEA evidence can raise a CTA review record, defaulted to reject. CTA
   edits include the header annotation itself for explicit approval and only diagnose child CEAs.
7. **Natural language safety.** The default parser recognizes simple equality conditions and
   always returns `requires_confirmation`; the UI blocks preview until the parse is displayed.
8. **Remote providers.** OpenAI/Wikidata/DBpedia implementations are behind configuration and
   graceful failure. The hot preview and table render use cached/local evidence only.
9. **Single-viewport workspace.** Records occupy the full-height left side. Correction spans the
   upper-right, while similarity/coverage and propagation impact occupy separate lower-right panels,
   so all four coordinated views remain spatially stable. The page itself never scrolls; records, correction content, candidate impact,
   and provenance gain bounded internal scrolling only when their content exceeds the viewport.
   Short record sets distribute across the available height instead of leaving an artificial
   pagination void.
10. **Visible ambiguity.** A warning glyph and certainty strip identify links that deserve review.
    “Corrected” is reserved for applied human changes; untouched model output is labeled “AI.”
    Candidate alternatives are possibilities found by the system, not claims that the current link
    is wrong.
11. **Adaptive visual recommendation.** The visual panel recommends a frequency view for
    categorical columns and a line profile for ordered numeric columns. During preview it becomes
    a score-and-threshold impact map; after apply it becomes a propagation footprint. The behavior
    is deterministic and inspectable rather than presented as another opaque AI model.
12. **Research-interface grounding.** The layout adapts coordinated-multiple-view patterns from
    IEEE VIS systems such as Use-Coordination and CoUX, ambiguity glyph principles from “Designing
    for Ambiguity,” and side-by-side analytic provenance patterns from the 2024 VAST Challenge
    system. These references informed interaction structure, not benchmark or usability claims.
13. **Malleable overview-detail influence.** The latest composition draws from Haijun Xia and
    collaborators’ work on malleable overview-detail interfaces and Masonview: the data table is a
    persistent overview, the selected annotation is a directly manipulable detail, and each
    task-relevant region is framed as a compact viewport. Blue, violet, and cyan accents encode
    overview, correction, and analysis roles. This is an adaptation of interaction principles,
    not a reproduction of a particular published interface.
14. **Agentic system material.** The visual layer follows Apple HIG principles of hierarchy,
    harmony, and restrained material use. Translucent, elevated material is concentrated in
    navigation, active modes, recommendations, and actions; records and analytical content use
    quieter, more opaque surfaces for legibility. Agentic behavior is communicated through the
    recommended analysis and propagation interactions rather than a persistent status ornament or
    a chat box that competes with the task.
15. **Fixed density and simulation scale.** View 1 uses roughly one-third of the available workspace so
    its record controls and columns remain legible; the correction/analysis region uses roughly two-thirds.
    The Triumph
    fixture contains 240 explicitly synthetic rows for realistic internal scrolling, while only
    the original six ambiguity cases carry seeded semantic annotations. This preserves the
    interpretable propagation demo without creating quadratic annotation dependencies for display-
    only simulated records.
16. **Evaluation-label isolation.** BioDivTab and ToughTables ground-truth labels live in a
    dedicated `benchmark_references` table that has no API route and is never serialized to the
    frontend or included in model prompts. Interactive `annotations` contain only model output or
    human corrections. Ground truth is joined with frozen predictions only during final offline
    evaluation, avoiding answer leakage and evaluation feedback during annotation review.
17. **Offline annotation lifecycle.** Table selection is a read-only composition of Parquet rows,
    saved annotation-run status/tasks, and saved predictions. Candidate retrieval, Responses API
    calls, Batch submission, and result import require explicit CLI or administrative API actions.
    CTA sampling and context-aware CEA grouping reduce cost without presenting model scores as
    calibrated confidence. Partial results remain visible, while missing tasks are labeled pending
    rather than silently treated as confident or unannotated.
18. **Explainable review prioritization.** The default records view is a ranked review queue derived
    only from saved annotation metadata and loaded raw rows; the full table remains one click away.
    Ranking combines review flags, categorical uncertainty, cached conflicts, candidate count, exact
    value repetition, and review state. The numerical score is intentionally internal: the interface
    presents concrete reasons such as conflicting evidence or repeated values and describes repeated
    records as potentially related rather than promising that propagation will affect them. This is
    a replaceable heuristic for interface prototyping, not a calibrated impact model or evaluation result.
19. **Evidence contract fidelity.** The decision workbench renders evidence persisted with an
    annotation plus the versioned local projected-neighbor signal documented in decision 31: structured supporting items, structured conflicts, explicit fixture review hints,
    model-generated rationale, provenance source, row context, and uncalibrated model ranking. Missing
    structured evidence or rationale is shown as unavailable rather than inferred. Candidate alternatives
    are presented as comparable system-found possibilities—not spatially encoded correctness claims—and
    any revision still enters the existing bounded propagation preview before a change can be applied.
20. **Propagation as a decision sandbox.** The propagation view groups candidates by the strategy's
    persisted representative group and coordinates category and group filters with compact before/after
    records. Scores are labeled as heuristic matches, and supporting, conflicting, missing, and hard-
    exclusion evidence remains inspectable per record. Live accept, reject, exception, and pending states
    reflect saved candidate decisions; only accepted records are applied, exceptions become durable rules,
    and the existing table-version check prevents stale previews from committing. The former scatterplot
    was removed because position did not encode an additional decision-relevant variable.
21. **Persistent similarity and coverage workspace.** View 3 no longer defaults to a generic
    value-frequency chart or a verification-state summary. It keeps an annotation cluster map and a
    representative-coverage view in a stable panel, while View 4 independently owns propagation impact.
    Starting, cancelling, or applying a propagation preview therefore never replaces the similarity context.
    The table remains the persistent overview and all three visualization types coordinate through stable row
    and annotation IDs.
22. **Aggregated propagation-impact flow.** The revision preview uses an interactive three-stage
    alluvial view—current labels, persisted strategy boundary, and proposed after-state. Ribbons aggregate
    candidates and encode record count by width; selecting a node, ribbon, or evidence-group chip filters
    every returned member of that branch in the linked records view. The after-state changes only for saved
    `accept` decisions; pending, rejected, and exception records visibly retain their current label. Decisions
    immediately recompute the flow. Candidate evidence defaults to support/conflict/missing glyph counts and
    a heuristic score ring, with prose behind expansion. Propagation scope is fixed when a preview is created;
    the current backend stores scope but does not enforce live membership edits, so the visualization does not
    claim that changing scope in-place is supported.
23. **Computed D3 layout adapter.** The current API still has no persisted embeddings, pairwise
    similarities, projection-quality measures, or stable 2D coordinates. View 3 therefore computes a D3 packed
    layout over loaded rows: the active CEA column defines one exact saved predicted-label group, D3 hierarchy
    and pack layouts place groups and records, and unannotated rows remain explicit. These are real computed
    display coordinates, but not an embedding projection; group distance does not encode semantic similarity.
    The interface calls this `D3 computed layout`. A future backend projection contract must include
    method/version, stable row IDs, coordinates, cluster membership, and quality diagnostics before semantic
    distance can be shown.
24. **Derived representative coverage.** Before propagation, coverage groups use exact saved predicted
    labels in the active CEA column. One representative is chosen deterministically by the already documented
    review-priority signals and is labeled `Highest review priority in derived label group`; it is not presented
    as a persisted sampling exemplar. Strong, borderline, and possible-exception buckets use saved review,
    uncertainty, and conflict fields. Human-accepted or corrected status is never recast as an exception.
    During a preview, bucket membership uses returned
    propagation category/hard-exclusion/decision fields, but `representative_group_id` is not misrepresented as
    a representative-to-member relation. A persistent backend contract would need representative annotation
    and row IDs, member IDs, selection reason/version, and bucket counts.
25. **Candidate-evidence model fidelity.** Evidence sources normalize named structured evidence kinds saved
    by the annotation backend, plus versioned projected-neighbor evidence as constrained in decision 31. Unattributed evidence applies only to the current candidate; alternatives
    stay unavailable unless an evidence item explicitly names their URI. Missing strength produces weak support
    or contradiction, explicit strength can produce a strong state, and ambiguity requires concrete evidence of
    both polarities. Every cell combines text/symbol/pattern with color. Exact cross-row/cell highlighting will
    require candidate URI, source enum, graded polarity, and explicit row/cell/column locations in the backend
    evidence contract.
26. **Virtual table minimap.** The compact full-table view uses stable row IDs and TanStack Virtual to render
    only the visible loaded rows. Its minimap represents loaded-row bins with a D3 ordinal color scale for
    unannotated, confident, ambiguous, direct, propagated, and exception states; a narrow violet color rail marks
    selected or coordinated rows without outlining or masking the semantic state. Clicking a
    bin calls the same virtualizer's `scrollToIndex`; arrow, page, home, and end keys provide the same navigation
    through one keyboard focus target. Selection and coordinated focus are overlays, so they never erase an
    exception or propagation state, and a direct correction appears only after apply—not while it is merely
    proposed. Until the backend exposes ordered whole-table status bins,
    the minimap is explicitly scoped to rows loaded through the existing paged endpoint.
27. **Table-scoped visual state.** Selection, coordinated focus, previews, applied-run footprints, and undo
    handles are cleared whenever the dataset, table, or annotation run changes. This prevents a valid table switch
    from displaying or applying a propagation run whose stable annotation IDs belong to a different table. Group
    focus also carries the active column and exact annotation IDs, avoiding ambiguous row-only selection when one
    record has CEA annotations in multiple columns.
28. **D3 visualization grammar and spatial priority.** D3 now computes hierarchy/pack placement for the cluster
    map, ordinal state colors for the evidence matrix and minimap, count scales and link curves for representative
    coverage, and scales/areas for propagation ribbons. React continues to render the accessible SVG/DOM marks and
    own coordinated selection state. View 2 is capped at roughly one-quarter of the right workspace, while View 3
    receives the larger lower-left share; this keeps the correction workflow available without making it the
    dominant visual surface.
29. **Readable cluster labels and unified decision surface.** Cluster identity is exposed one group at a time
    through coordinated hover, keyboard focus, or selection instead of drawing labels over every mark. The decision
    workbench presents evidence, candidates, and preview scope in one continuous two-column surface without mode
    tabs; preview/apply semantics remain unchanged. The initial label-pack geometry was subsequently replaced by
    the record-context UMAP contract in decision 30.
30. **Record-context UMAP projection.** The cluster map now uses a versioned backend projection rather than
    label-group packing. Local features combine character TF-IDF over cell and row/column context, repeated
    categorical-value indicators, and normalized numeric columns. UMAP projects their cosine neighborhoods with
    a fixed random seed; DBSCAN identifies high-dimensional similarity groups, and representatives are the records
    nearest their group centroid in the same feature space. Predicted labels are excluded from feature construction
    and visual encoding; a fixed shape vocabulary shows persisted review state, while neutral point color and size
    show a stable mark and review priority without creating an unscalable label palette. Projection results
    are cached by table/version and capped with deterministic sampling for very large tables. D3 scales the returned
    coordinates and draws cluster hulls; it does not recompute or reinterpret the UMAP geometry.
31. **Projected-neighbor evidence.** The candidate-evidence view omits external evidence because
    the current workflow performs no persisted external lookup suitable for that source. Similar-record evidence
    is derived only when the selected projected row has a nearest neighbor with a saved CEA annotation in the same
    semantic column. Matching candidate URIs provide support and different saved URIs provide contradiction; the
    displayed strength is the backend cosine similarity, not calibrated confidence or ground truth. Neighbor row
    IDs remain attached for coordinated table highlighting. Missing projections or annotated neighbors remain
    explicitly unavailable, and predicted labels still do not influence UMAP geometry or DBSCAN membership.
32. **Interactive candidate-evidence heatmap.** View 2 uses a traditional D3 band-scaled heatmap because the
    evidence contract is naturally rectangular: candidate labels by four heterogeneous evidence sources. A discrete
    diverging palette distinguishes strong/weak support, ambiguity, weak/strong contradiction, and unavailable data;
    every tile repeats its state with `++`, `+`, `±`, `−`, `−−`, or `·`, and unavailable cells add hatching so color
    is never the only channel. Explicit strength and cosine similarity remain in the cell title and selected detail
    rather than being treated as a shared continuous measure across unlike sources. Each accessible tile reveals its
    underlying evidence items and coordinates stable row IDs with the table; rationale remains available through
    progressive disclosure. This changes only evidence presentation and preserves candidate selection, preview,
    approval, and correction behavior.
33. **MammoTab evaluation boundary and row coordinates.** The SemTab 2025 MammoTab release is
    indexed as an official 870-file evaluation subset inside the already indexed full corpus. Its target
    coordinates count the CSV header as row zero, so the internal Parquet row is the challenge row minus
    one; ingestion rejects any incomplete target/reference join. Official CEA labels remain in the separate
    `ground_truth` directory and only the offline evaluator can read them. Grouping, candidate retrieval,
    prompts, persisted predictions, and the verification UI use the label-free target index.
34. **Budgeted MammoTab hybrid annotation.** MammoTab CEA first normalizes mentions, forms versioned
    mention-context groups, retrieves cached Wikidata labels and aliases, and applies the inspectable
    candidate ranker. Ambiguous representatives are budgeted for the configured exact `gpt-5.6-luna`
    model through Batch; the model name is never substituted. A measured stratified calibration must be
    persisted before approval, submission requires a second explicit confirmation, and a pre-submit guard
    stops projected cumulative spend above the approved operational limit. The current $100 hard cap keeps
    a separate $15 reserve, making $85 the maximum approvable submission budget. Calibration response
    envelopes are token-counting fixtures only and are never stored or displayed as predictions.
35. **Corpus correction propagation boundary.** A corpus correction defaults to one selected target.
    Group propagation is opt-in and its preview reports persisted target and table counts before apply;
    apply rejects missing confirmation and checks the prediction version again. The applied event remains
    one append-preserving group decision, while reads overlay it onto every matching prediction. Undo adds
    a new event and preserves the original provenance. After apply, the interface selects the next loaded
    unreviewed case using review need, group blast radius, and uncertainty, without silently accepting any
    proposal.
36. **Curated-first semantic execution and replacement semantics.** Paid MammoTab execution starts with
    the official 870-table subset and may not prepare or submit a full-corpus shard under that approval.
    Candidate retrieval is checkpointed independently of paid work. Context and candidate text embeddings
    use the configured embedding model through Batch; lexical and cosine signals remain inspectable ranking
    evidence rather than ground truth or calibrated model confidence. A target can first have a ranker proposal
    and later a Luna adjudication, so corpus reads select the newest persisted prediction per stable target ID
    (with Luna winning an exact timestamp tie) instead of summing pipeline stages. Official labels remain
    inaccessible until the separate evaluator runs. An initially ambiguous candidate can be resolved locally only
    when the combined score is at least 0.82, its margin is at least 0.12, cosine similarity is at least 0.45,
    and the same candidate also has an exact label/alias match or lexical score of at least 0.75; these fixed
    thresholds are conservative heuristic policy, not an accuracy claim.
37. **Shared MammoTab verification workspace.** The official MammoTab subset now enters the same four-view
    verification workspace as the other datasets through a read-only adapter over DuckDB/Parquet; it is not
    duplicated into semantic SQL tables. Stable MammoTab target, row, and column IDs become the workspace IDs,
    while alternatives, model evidence, method, group membership, token/cost provenance, and review state remain
    attached to each mapped annotation. Record-context projection uses the same local feature pipeline over a
    deterministic, table-bounded DuckDB slice. A propagated corpus correction appears as one explicit group-level
    decision in the impact panel because the persisted correction is atomic at that group boundary; the UI does
    not imply unsupported per-member exceptions. It reports the full target/table blast radius, samples stable
    target IDs for inspection, starts pending, and sends the existing explicit propagation confirmation only after
    approval. The former corpus dashboard remains available as a secondary overview rather than replacing the
    common review interface.
    When the persisted official evaluation matches the active run, the shared run bar treats execution as terminal
    and reports submitted predictions plus failures, even if an older resumable-shard status remains in the run row;
    the underlying status is not rewritten.
38. **Evidence-derived MammoTab pattern filtering.** The shared review queue exposes six overlapping semantic
    data patterns: homonyms, abbreviations/aliases, multilingual or non-ASCII mentions, numeric/date-qualified
    mentions, NIL/no-candidate cases, and repeated/grouped mentions. Homonyms require at least two distinct
    retrieved URIs whose labels normalize exactly to the mention; alias cases require a persisted alias match or an
    acronym-like surface form; repeated cases require persisted group size greater than one. The other rules use
    only the raw mention and saved candidate/prediction fields. These are explainable verification strata rather
    than official MammoTab classes or measured errors, and benchmark reference labels are never consulted. Counts
    overlap by design. Filtering preserves priority order, text search, and coordinated row focus, and never alters
    or approves an annotation.
39. **Frozen MammoTab evaluation and oracle boundary.** A completed curated run is sealed into a checksummed,
    idempotent baseline containing every prediction part, prompt text, correction-history snapshot, model metadata,
    tokens, and cost, but no official labels. The offline evaluator reads that frozen prediction view and opens the
    separate official CEA reference only to create evaluation-scoped Parquet artifacts. Exact accuracy uses all
    official targets; precision uses submitted entity/NIL predictions; unresolved and failed rates remain explicit.
    Because the saved candidate lists contain no reliable Wikidata classes, semantic-type slices are clearly marked
    as coarse, ground-truth-free strata inferred from the column header and value shape, not official semantic types.
    Challenge slices overlap because one table can carry multiple structural challenges.
40. **Simulated verification semantics.** Offline verification treats one correction as one human-reviewed cell.
    The ground truth supplies that simulated human answer only after a GT-free policy chooses the cell. If group
    propagation is previewed and approved, the selected answer is applied atomically to every member, exactly at the
    corpus correction boundary; this intentionally retains errors in impure groups and exposes propagation
    counterexamples. Affected members count toward decision coverage, while only the selected record counts as a
    human-verified cell. The comparison uses a fixed random seed, identical 5,000-decision budgets, and the current
    saved review-priority signals. Evaluation results must not be used to retune grouping, confidence, ranking, or
    propagation on the same benchmark.
41. **Phase-1 GRASP risk-audit boundary.** A potential verification case is one independently constructed GRASP
    mention-context group represented by its persisted representative annotation. Its low-risk correction boundary
    is the complete group only when the existing safety gate permits propagation; otherwise it is the representative
    alone and all other members remain explicit exclusions. Observable features and a connected-component split over
    the table-to-normalized-mention graph are frozen before the separate reference file is opened. This makes table
    and recurring-pattern leakage impossible, even though it creates an imbalanced split because one component spans
    most benchmark tables. Ground truth supplies only representative-error, boundary-error, repairability, and
    harmful-transfer labels. Luna disagreement remains an optional external-annotator comparison and is not a primary
    feature. The learned audit score remains offline and must not enter the live queue without a later decision.
42. **Phase-2 selective critic isolation.** The immutable latest Luna/ranker prediction is stored in a separate
    hidden mapping and becomes policy-visible only after one simulated machine-investigation action for that
    representative. Machine selection receives a strict whitelist of Phase-1 observable fields and unsupervised
    scaling fitted on the training split; human escalation receives only those observables plus evidence already
    revealed for checked representatives. Ground truth remains outcome-only after a simulated human decision, except
    on validation where it selects a policy configuration. Each human decision updates addressed groups, boundary
    overlaps, exclusions, and both remaining budgets before the next action. Full-disagreement is an external
    all-critic comparison, not a deployable selective policy; percentage recovered is capped at 100%, with any extra
    repaired errors reported separately. Phase 2 remains an offline audit and does not alter the live queue.
43. **Phase-2.5 semantic-patch audit boundary.** A semantic patch may condition on mention shape, coarse
    schema/domain role, neighboring-context structure, GRASP NIL state, inferred predicted role, and cached
    candidate ambiguity. It may not contain table IDs, cell coordinates, normalized mentions, or gold-QID lookup
    mappings. Actions select a target-specific cached candidate, assign NIL, or abstain; empirical training
    precision gates are not labeled calibrated confidence. Templates and refinements use training labels only.
    On held-out data, a seed correction and each boundary probe consume a human decision, and probe selection is
    label-blind; labels become visible only as simulated human outcomes and for final evaluation. The oracle may
    inspect all held-out labels to measure a ceiling and is explicitly non-deployable. Because no cached Wikidata
    P31/P279/relationship graph exists, entity roles are inferred from cached descriptions and label-free schema,
    and QID relations are reported only as observed correction pairs. Phase 2.5 remains offline and cannot enter
    the live queue without a separate decision and user-controlled preview design.
44. **Phase-2.6 shared-seed hierarchical compiler.** Correction-unit comparisons receive the same frozen
    Phase-2 selective-evidence seed order, correcting Phase 2.5's confounded comparison in which cell-only,
    exact-context, and semantic policies ranked different seeds. Each selected seed and each informative boundary
    probe consumes one human decision. The compiler previews cell, current-similarity, exact mention/header/schema,
    recurring-context, and cross-mention semantic scopes, then chooses the largest expected correction subject to a
    validation-derived 95% empirical propagation gate; test labels never affect seed selection, scope construction,
    boundary selection, or ranking. Semantic search is bounded to the eight highest-utility matching templates with
    at least 50% training precision before seed-driven refinement. Validation and test are reported separately and
    component-cluster bootstrap intervals quantify regional concentration. A validation-dominant patch is frozen for
    the held-out ablation. No compatible local Wikidata relationship snapshot exists, so P31/P279/P106/P17/P361 are
    absent rather than inferred or downloaded. This remains an offline research compiler and makes no runtime change.
45. **Phase-2.7 diagnostic repair semantics.** A reviewed error may diagnose a reusable policy without
    authorizing cross-mention label copying. Candidate repair selects independently from each target's cached
    candidates and must achieve at least 95% validation action precision. Exact-context correction uses the frozen
    Phase-2.6 validation threshold. Pattern splits, quarantine, and contextual routing never assign labels; their
    validation region must exceed the corpus error rate by at least ten percentage points and contain no more than
    35% correct annotations. Direct/exact/candidate corrections, invalid automated changes, contained errors, and
    correct annotations unnecessarily withheld are separate outcomes. Every comparator receives the same frozen
    Phase-2 selective-evidence seed order and machine-cost accounting. Test labels are outcome-only except for the
    explicitly non-deployable oracle. The audit remains offline and does not alter predictions, routes, queue state,
    or interface behavior.
46. **Phase-3 targeted-agent dry-run boundary.** Phase 3 freezes the Phase-2.7 quarantine target IDs and
    prompt before any model call. The agent sees table context, the immutable GRASP prediction, cached candidates,
    and the observable quarantine reason, but never official labels. It may retain GRASP, choose a URI from the
    supplied whitelist, return NIL, or remain unresolved; unsupported identifiers are rejected. The frozen study
    includes original GRASP, quarantine, cached reranking, targeted repair, targeted repair plus an independent
    check, and a seeded same-compute random control. Human budgets remain 5/10/15 and machine cost is separate.
    `gpt-5.6-terra` with low reasoning is proposed for the pilot; request and output reservations are conservatively
    priced before approval, including verification and the random arm, under a hard $5 ceiling. No submission path
    is part of the preparation command. A salted whole-component region is prospectively frozen against further
    tuning, but it is not described as historically untouched because all MammoTab labels informed prior aggregate
    audits; a new external corpus is required for a pristine confirmatory claim.
47. **Phase-3 paid pilot execution boundary.** The approved execution uses the two frozen 116-item request
    arms with identical repair prompts, structured schemas, `gpt-5.6-terra` low reasoning, and per-item compute
    limits. A separately invoked verifier sees the proposed repair and the same label-free evidence, never official
    answers. Raw targeted, random-control, and verifier outputs are checkpointed and hash-frozen before the
    evaluation loader opens official labels. Each artifact preserves requested and returned model IDs, prompts,
    candidate evidence, raw and validated outputs, usage, latency, and calculated cost. A shared tracker checks
    actual plus projected remaining cost before each bounded request batch and stops above the $5 ceiling. The
    experiment is one-shot and exploratory: prior aggregate MammoTab labels influenced policy design, and the
    prospectively frozen components prevent further tuning but do not restore historical independence. Unresolved
    annotations count as withheld predictions, not corrections; reports therefore separate prediction accuracy,
    trusted-set precision/coverage, error repair, damage, and abstention. No result authorizes live queue or UI use.
48. **Cross-dataset taxonomy and WikidataTables R2 freeze boundary.** The development taxonomy is an automatic,
    researcher-reviewable coding of available frozen MAmmoTab25, BioDivTab, and Tough Tables cases; it describes
    review situations and action choices, never entity-replacement rules or benchmark-wide prevalence. Its runtime
    features, exact Phase-1 heuristic score, action mapping, and primary metrics are hash-frozen before R2 outcomes.
    WikidataTables 2024 R2 preparation uses raw tables and coordinate-only targets to create exact/near-duplicate
    components and component-disjoint pilot/development/calibration/final-test samples. Luna annotates all 18,500
    sampled targets; Terra receives 1,000 label-blind targeted items and an evaluation-only seeded random arm receives
    the same 1,000 calls. There is no verifier, propagation, simulator, or interface change. Because executable Luna
    payloads still lack a frozen candidate snapshot and Terra IDs depend on frozen Luna outputs, execution uses staged
    pre-call manifests. The format audit structurally opened public gold, so an independent steward—not the policy/model
    process—must re-extract, lock, and later unlock final-test labels. License and candidate-source clearance remain
    hard no-call gates.
49. **WikidataTables R2 pilot pre-call boundary.** Internal academic analysis is permitted under a conservative
    citation-and-custody policy, while redistribution of raw tables, request contexts, or reconstructable benchmark
    derivatives remains uncleared. Label-blind R1 comparison excludes all components linked by 45 exact and nine near
    table pairs before sampling. The 14 oversized similarity buckets are padding-only sentinel bands and are discarded;
    zero informative oversized buckets remain unresolved. Ordinary annotation/targeting code operates on a runtime
    root with no gold paths, rejects visible `gt`/`gold`/`labels` directories, and cannot read the mode-`000` gold vault.
    Candidate evidence is frozen in design to the organizer-recommended March 20, 2024 truthy Wikidata dump and local
    deterministic lexical retriever `visrevamp-wd20240320-lexical-v1`, with no embeddings or live retrieval. Because
    the 39 GB source/index is not materialized or hashed, candidate coverage is zero and no executable Luna pilot
    payload may be fabricated. Terra IDs following frozen Luna ranking are an expected sequential dependency, not a
    pre-Luna blocker. The $45 ceiling is a stop condition, never authorization to spend.
50. **Provisional pattern-map semantics.** A suspicious region may persist provisional patterns as a complete,
    non-overlapping partition of its stable case IDs. Each pattern stores a label, grouping evidence, and zero or
    more representative case IDs; it stores no membership, correctness, or repair decision. Representatives must
    belong to their pattern. Pattern focus and pattern-case selection are inspection operations only: authorization
    continues to come exclusively from the current versioned repair boundary tied to one proposed action. Regions
    without patterns remain valid and are presented as an explicitly ungrouped fallback. This supports visual
    boundary teaching without introducing a similarity-to-permission shortcut.
51. **Real-data label-blind organization and non-authorizing proposal boundary.** The normal boundary workspace
    exposes only MAmmoTab25, Tough Tables, and BioDivTab; synthetic cases require an explicit development fixture
    identifier. Dataset-specific adapters stop at canonical `AnnotationCase`. Interactive suspiciousness,
    deterministic TF-IDF/multi-signal connected-component patterns, generated representatives, and example-based
    scope proposals may use stored predictions/candidates/context/risk signals but never gold entities,
    correctness, `BenchmarkReference`, or evaluation outcomes. A `BoundaryProposal` is immutable advice tied to a
    repair action and working-state fingerprint. Its halo never changes membership; only an explicit human accept
    creates an undoable Included/Excluded edit, and saving versions scope without executing repair. Pattern
    membership remains independent of examples, proposals, and the human repair boundary.
52. **Review regions are transparent operational groupings.** A suspicious region is described in the interface
    as a manageable review region: annotations prioritized by existing label-blind confidence, recurrence,
    candidate, and context signals. The adapters retain their existing case selection and `risk_priority`
    ordering, then map available evidence to the broad categories Ambiguous Context, Inconsistent Recurrence,
    Weak Evidence, Candidate Coverage, Structural Variation, or Mixed / Uncertain Cases. The dominant supported
    category becomes the title; other supported categories and dataset-specific source details remain secondary
    metadata. This mapper is deterministic preprocessing, not a new risk or clustering contribution. Within a
    region, provisional semantic patterns remain a separate contextual grouping, and neither the review region nor
    a pattern authorizes repair.
53. **Repair opportunities gate diagnostic regions before boundary teaching.** A persisted `RepairOpportunity`
    translates label-blind diagnostic signals into one concrete problem hypothesis, proposed repair action, and
    per-case assessment prompt. A source region is repair-ready only when it contains multiple real cases, row and
    header context for at least 80% of them, some stored prediction or candidate evidence, and at least two
    provisional patterns that expose a meaningful scope contrast. Regions that fail the gate remain visible as
    diagnostic, explicitly say which evidence is missing, and neither load nor create a repair boundary. This gate
    reads no benchmark labels, authorizes no case, changes no pattern assignment, and executes no repair. For a
    repair-ready opportunity, authorization still comes only from the human-edited, action-specific versioned
    boundary.
54. **CEA correction-first review supersedes broad opportunity framing in the workspace.** The runtime now
    exposes only Ambiguous Entity, Missing Candidate / NIL, and Conflicting Recurring Link as CEA review
    situations. MAmmoTab25 materialization aggregates recurring normalized mentions, requires a meaningful
    Keep/candidate/search/NIL/defer decision, and uses stored predictions, cached candidates, source-table
    recurrence, and surrounding context without reference labels. The persisted `RepairOpportunity` remains a
    compatibility/readiness envelope but is no longer a human-facing intermediate concept. Context patterns use
    deterministic local TF-IDF over headers and non-target row values plus small transparent structural/evidence
    components; their assignments remain non-authorizing. Boundary teaching is hidden until a reviewer chooses a
    concrete Keep, Replace, or NIL decision. That correction is stored in every boundary version, changing it
    resets the working membership to Deferred except for its verified source case, and saving still invokes no
    preview or execution path. This decision supersedes decisions 52–53 only in user-facing task framing; their
    label-blindness, readiness, and non-authorization guarantees remain in force.
55. **Semantic Context Map geometry is upstream, label-blind, and non-authorizing.** The packed pattern view is
    replaced by a layered semantic landscape. The backend projects the existing deterministic local TF-IDF
    context matrix to two dimensions with truncated SVD and persists normalized coordinates, canonical pattern
    IDs/centers, context terms, labels, and representatives on the review region. D3 uses those coordinates only
    for scales, density contours, hexagonal screen aggregation, collision-aware labels, zoom/pan, and restrained
    transitions; it never computes semantic membership. Pastel semantic regions encode contextual similarity,
    the recurrence contour encodes a shared normalized surface form, and foreground glyphs encode the independent
    current repair-boundary/proposal state. Neither cluster membership nor recurrence authorizes correction, no
    evaluation labels enter projection generation, and map interaction invokes no repair execution.
56. **The MAmmoTab25 context map separates a cached corpus landscape from the current review task.** The global
    layer reads all CEA targets in the loaded official subset and represents target text plus stored row/schema
    context with deterministic TF-IDF. Truncated SVD supplies fixed normalized coordinates and MiniBatch K-Means
    supplies ten broad, descriptive context neighborhoods. The backend process caches this projection by the
    target-file signature and reduces 84k-scale coordinates to a bounded weighted grid before transport. D3
    responsively hexbins those weighted cells; it never renders the corpus as 84k SVG nodes or recomputes semantic
    coordinates during zoom. Review-task occurrences are looked up in that same coordinate space and rendered as
    a separate foreground recurrence/boundary/proposal overlay. Corpus clusters, recurring-surface membership, and
    density are descriptive only: the versioned repair-boundary membership remains the sole authorization state.
    No benchmark ground truth is read by this pipeline.
57. **One CEA target remains one persistent Canvas hexagon across semantic zoom.** The corpus endpoint now returns
    compact parallel arrays for every label-blind MAmmoTab25 evaluation target alongside the bounded density
    summary. The browser assigns all targets—without sampling—to collision-free hex cells within their upstream
    semantic cluster, preserving radial/angular order from the projection while separating dense duplicate
    coordinates into inspectable marks. Canvas owns the 84k-scale base layer; SVG/HTML retain cluster labels,
    accessible review cases, recurrence contours, boundary state, and callouts. This adapts ConceptViz's
    hierarchical color, query emphasis, and macro-to-micro zoom pattern to annotation repair, but deliberately
    keeps the actual annotation as the unit instead of a HexBin aggregate. Same-mention highlighting scans the
    full target corpus. A corpus hex or semantic neighborhood remains inspection-only and cannot include, exclude,
    apply, or otherwise authorize a repair; those actions still require the explicit versioned boundary workflow.
    This supersedes decision 56 only where it specified bounded-grid transport and aggregated corpus rendering.
58. **Readable continuous semantic field supersedes the all-target overview.** A viewport cannot distinguish
    84,907 separate marks at the boundary editor's physical size. The map therefore computes a screen-based hex
    budget with a minimum readable radius, always retains the active normalized mention and every loaded review
    case, and fills the remaining budget with deterministic proportional samples from all corpus neighborhoods.
    Following ConceptViz's published implementation, the backend projects the complete label-blind context
    representation with cosine UMAP and the frontend bins every projected target into the screen hex grid. At
    84k scale a deterministic 1,024-landmark approximation bounds first-load latency: all targets fit the semantic
    landmarks, UMAP projects those landmarks, and four-neighbor inverse-distance interpolation restores continuous
    target-level positions. Each occupied cell takes its locally dominant semantic group. A bounded density-aware
    collision spread lets highly populated bins claim nearby cells before representative targets are sampled,
    producing a filled field without imposing a fixed outer silhouette. Following ConceptViz's UMAP-plus-agglomerative organization, semantic groups are
    agglomerated on the landmark manifold and then attached to each target through its nearest semantic
    landmark; color regions therefore remain spatially coherent. This removes the space-filling ordering, artificial world-like mask, and the
    centroid-plus-local-offset construction, both of which manufactured long axis-aligned or Voronoi-like borders
    unrelated to target-level neighborhood structure. The interface states shown and total target counts and never presents the clipped view
    as exhaustive. Topic labels are text-only; recurrence hulls, representative stars, shape legends, and large
    map callouts are removed. Loaded boundary cases remain accessible circular overlays, with exclusions still
    visible through a red outline. This supersedes decision 57's requirement to draw every target simultaneously,
    while retaining its Canvas/SVG separation, label-blindness, inspection-only semantics, and explicit repair
    authorization boundary.
59. **The fixed coordinated dashboard separates corpus triage from contextual inspection.** The entity-linking
    repair workspace is frozen as one desktop viewport with six simultaneously visible views: a prioritized CEA
    Review Queue, a dominant Review Context Map, separate Table Context and Entity Candidates views, a Repair
    Boundary panel, and a reserved Consequence + Progress shell. The queue is the corpus-level entry point and continues to use persisted
    `RepairOpportunity.review_priority`; selecting a task loads its existing bounded risk region. The D3 map now
    renders only that task's related cases and persisted contextual coordinates/patterns, rather than placing the
    84,907-target corpus landscape behind every decision. Selecting a map case updates the inspector, a concrete
    Keep/Replace/NIL choice activates boundary teaching, and Included/Excluded/Deferred edits immediately restyle
    the same map cases. Boundary version, undo/revert, history, and save controls remain in the global header so the
    right panel can focus on scope teaching. Evidence-poor datasets retain all six views while disabling entity
    decisions and explicitly preserving the repair-readiness gate. Internal panel scrolling is allowed, but
    page-level scrolling and nested drill-down routes are not. This changes interface composition only: it adds no grouping, embedding, confidence, proposal, or
    repair-boundary algorithm and preserves the rule that inspection never authorizes correction. It supersedes
    decisions 56–58 only for what the interactive repair map displays; their label-blind projection provenance
    remains available outside this dashboard milestone.
60. **The Review Queue unit is an actionable, label-blind CEA review task.** The existing persisted
    `RepairOpportunity` remains the storage/readiness envelope and now exposes a canonical `ReviewTask` contract:
    task/dataset identity, surface mention, one of three review types, related case/table IDs and counts, contextual
    group count, priority score/components, and a concise reason for surfacing. MAmmoTab25 eligibility requires
    5–150 recurring non-numeric, non-generic occurrences, at least 80% stored prediction coverage, real table
    context, and category-specific evidence: multiple non-NIL current links across multiple tables for Conflicting
    Recurring Link; multiple cached candidates including an alternative for Ambiguous Entity; or observed NIL/no
    cached candidates for Missing Candidate / NIL. The queue shows only tasks that also pass the existing repair-
    readiness gate. Ranking is an operational weighted sum—not calibrated confidence or a research contribution—
    of recurrence (20%), source-table count (20%), prediction disagreement (20%), candidate ambiguity (15%),
    candidate-coverage gap (10%), contextual diversity (10%), and the existing label-blind risk signal (5%). Each
    input is explicitly capped and normalized; the queue retains up to six strongest eligible tasks per review
    type, then orders the combined set by score. Selecting a task remains inspection-only and clears stale case and
    boundary state without creating or authorizing a repair.
61. **The corpus backdrop uses fixed-area density hexbins while review cases remain individual points.** The optional
    MAmmoTab25 overview aggregates the label-blind corpus projection into screen-space hexagonal bins. Every hex has
    the same area; fill intensity represents the number of annotations in the bin and hue represents its dominant
    descriptive topic. A sub-pixel white outline separates adjacent bins and remains constant in screen width during
    zoom. The qualitative palette keeps the cyan International-airport neighborhood distinct from violet
    Geographic/places, while Mixed/unclear context uses neutral gray. This avoids both 84k-point overplotting and the
    perceptual ambiguity of count-sized bubbles.
    The selected task's bounded cases are never aggregated: they remain accessible foreground circles, with a light
    collision nudge for near-overlap and canonical boundary/proposal styling. Their screen radius grows by the square
    root of semantic zoom so they remain visible without overwhelming the density field. Neighborhood labels cover
    every corpus neighborhood and show a plain-language topic plus corpus count; neighborhoods occupied by the
    selected task also show its related-case count. Raw cluster qualifiers and numeric label prefixes are not shown.
    Label text uses the same saturated topic hue as its corpus hex group, with a white outline for contrast. The
    individually overlaid recurring-case marks use a medium slate fill and partial opacity instead of solid black,
    without a white marker outline. Only the primary selected case is red, with no attached text label; boundary
    membership retains stronger categorical styling. Marker opacity is uniform within an interaction state and does
    not encode similarity to the selected case: that pairwise value is not present in the map contract, and distance
    in the 2D projection is not treated as a substitute for original-space contextual similarity. The legend states
    that foreground cases are individually overlaid. Hovering a corpus hex reports its real annotation count,
    dominant contextual neighborhood and share, plus up to two secondary neighborhoods when present; the tooltip
    explicitly identifies the mark as an aggregate rather than an inspectable case. Hex hover never changes scope;
    because density summarizes the complete corpus, those cases may also contribute to the underlying bin count.
    When multiple clusters share a broad generated topic, the interface derives unique plain-language display names
    from their existing common terms (for example International airports, European transport, and Australian
    airports). This is display-only disambiguation: cluster IDs, membership, positions, colors, and algorithms remain
    unchanged. The resolver contains no dataset-key branch and runs over both corpus-wide clusters and local-pattern
    fallbacks, so every current and future dataset adapter follows the same unique-label invariant. If two clusters
    expose no distinct semantic term at all, a deterministic `context N` suffix is the explicit last resort rather
    than silently displaying duplicate names.
    Corpus hexes are non-interactive context and cannot include, exclude, propose, or authorize repair. This narrows
    decision 59 only by restoring an optional aggregated corpus context layer; the map still does not expose the full
    corpus as individual review marks.
62. **View 5 compares machine suggestions with human authorization without combining them.** The contextual boundary
    profile reuses the same existing semantic-neighborhood assignments and unique display labels as the Repair
    Context Map. For each neighborhood it shows aligned human Included/Excluded/Deferred composition and, only after
    a real proposal exists, machine likely-include/likely-exclude/unresolved composition. The agreement matrix is a
    direct count table over those two independent states; matching cells indicate agreement and off-diagonal cells
    expose disagreements or cases still awaiting a human decision. No score is relabeled as calibrated confidence,
    and no proposal cell authorizes a correction. Clicking a profile row, agreement cell, or evidence/exception
    summary selects those existing case IDs and temporarily fades other map cases for inspection. Any boundary edit,
    undo, revert, correction change, review-task change, or dataset change clears that transient filter. Human
    Include/Exclude markers take visual precedence over recurring-mention emphasis so scope edits are visible
    immediately. Consequence metrics remain outside this milestone; the interface does not fabricate benefit,
    damage, coverage, risk, or budget values.
63. **View 5 is a fixed-height visual teaching surface, not a scrolling form.** Its authorized-scope summary and
    per-neighborhood profile use a shared diverging axis: Exclude extends left, Include extends right, and Deferred
    occupies the neutral center. Human and machine neighborhood bands remain aligned but visually distinct. The
    machine–human comparison uses a compact 3×3 pattern grid inspired by VISTA's use of small pattern cues for rapid
    issue recognition; fixed cell area and fill intensity encode real case counts, while printed counts prevent
    intensity from being the sole quantitative channel. When a task spans more than five map neighborhoods, the
    profile shows the four largest existing neighborhoods and a selectable `Other contexts` aggregate; this is a
    display-only rollup and does not alter semantic membership, boundary state, or proposal logic. Include, Exclude,
    Defer, positive-example, counterexample, proposal, and evidence actions use accessible icon controls with
    tooltips. Structured contextual-condition editing lives in an anchored popover so the permanent View 5 panel
    has no internal scrollbar. Safety-critical save conflicts and version status remain visibly represented rather
    than being hidden exclusively in hover content.
64. **BioDivTab and Tough Tables use the same six-view contract without invented model evidence.** Tough Tables
    review tasks are concrete normalized mentions recurring 5–150 times across at least two real R2 source tables.
    Because the available test target split contains no stored predictions or candidates, these tasks are explicitly
    `Missing Candidate / NIL`; Search, NIL, and Defer make the named task actionable, while Keep and candidate choice
    remain unavailable until evidence exists. BioDivTab tasks are concrete alphabetic CEA cells from the stored model
    run whose candidate set is empty. Each is paired with a bounded same-column real context set for map inspection,
    while the queue's occurrence/table counts continue to describe the named mention rather than that related set.
    A concrete missing-candidate task with sufficient source context is therefore repair-ready even with no current
    prediction, but selecting it still creates no correction or boundary; only Search or NIL can establish one.
    Both adapters reuse the existing label-blind TF-IDF/SVD/UMAP projection and clustering contract. BioDivTab maps
    every materialized stored CEA case. To keep Tough Tables' 586,118 targets interactive, its corpus density backdrop
    uses a declared deterministic 1-in-10 target sample and always includes every queued review case; the UI labels
    hex intensity as sampled target count and reports the full dataset count separately. No benchmark ground truth,
    provider call, fabricated prediction, or sampled-count extrapolation participates in these views.
65. **View 4 is a fixed decision field whose data marks are the entity controls.** The panel is widened from 320px
    to 390px by moving only its left edge; its right edge and the View 5 column remain fixed, while View 3 gives up
    the corresponding horizontal space. Following LineUp's separation of rank from score magnitude, candidate
    order is encoded vertically and the best-covered persisted unit score is encoded on one shared horizontal
    axis. The field never rescales scores per case: unsupported or out-of-range values remain unavailable and use a
    hatched mark, and rank remains visible independently. This avoids turning small score gaps into large visual
    differences. Following the visibility-and-flexibility findings in _From Information to Choice_, the candidate
    marks themselves are keyboard-accessible controls rather than decorations beside a button list. Clicking a
    candidate, the current mark, Keep, or NIL stages the same explicit correction preview as the former buttons;
    it does not save, apply, or propagate a repair. Defer changes only the selected case's boundary membership.
    Search is the sole utility icon and temporarily replaces the field with at most four returned results. The
    field has no scrollbar and displays up to the configured ten candidate marks in its fixed canvas. Text detail
    moves to accessible names and tooltips; candidate label, rank/current state, score position, and outcome zones
    remain persistently visible.
66. **Views 2 and 3 coordinate a neighborhood overview with observable record comparison.** View 2 retains one
    stable upstream semantic projection rather than computing a second browser-side embedding. Inspired by
    PacificVis 2024's ENS-t-SNE goal of preserving point identity while inspecting neighborhood structure, the
    selected review case now exposes a bounded relationship lens to at most seven cases in its existing contextual
    neighborhood. Curved links encode only observable evidence: green for exact non-target header/value matches,
    violet for the same stored entity, blue for the same normalized mention, and a dashed neutral link for
    neighborhood membership alone. Link width may increase with the count of exact shared fields. Projected 2D
    distance is still never relabeled or reused as a similarity score.
    View 3 follows the coordinated overview/detail pattern used by recent cluster-comparison systems and the compact
    tabular guidance from the IEEE VIS 2024 numeric-table study. It removes vertical whitespace and shows one fixed
    comparison matrix: the selected record, up to two immediate source-table neighbors, and up to five records
    from the same existing contextual neighborhood. Related fields align only by persisted normalized headers;
    pale green cells and the small match fingerprint identify exact values, the target field remains blue, missing
    aligned data remains visibly unavailable, and alternating rows preserve scanability. The display caps at five
    persisted columns while always retaining the target column and declares any hidden-field count. The relation
    column and cell padding stay narrow, while full values and relationship explanations remain available through
    titles and tooltips. Clicking a
    related record coordinates the existing selected case across Views 2–5; it does not teach, include, exclude,
    propose, save, or apply a repair. Related-record ordering uses a transparent lexicographic priority over exact
    field count, same entity, same mention, and cross-table evidence and deliberately emits no composite score or
    calibrated confidence.
67. **View 4 adapts VISTA's issue-pattern grammar to candidate evidence without borrowing its image metrics.** The
    panel grows from 480px to 640px by moving only its left edge; View 5 and the dashboard's right edge remain fixed,
    while View 3's flexible comparison matrix gives up the corresponding 160px. Candidate alternatives remain in
    non-overlapping rows, with the full row acting as the keyboard-accessible selection control.
    The visual structure is inspired by the Issue Pattern View in VISTA (IEEE TVCG 2025,
    DOI `10.1109/TVCG.2025.3535896`): a compact Pattern Dice summarizes each row, a low/medium/high matrix exposes the
    underlying channels, and marginal bars reveal how candidates are distributed across those bins. In VisRevamp,
    the three channels are observable entity-linking evidence: `Name` is Dice overlap of normalized character
    trigrams between the mention and the best persisted candidate label/alias; `Row fit` is Jaccard token overlap
    between persisted record/table text and candidate label/alias/description/type text after removing the mention
    and a fixed stop-word set; `Stored` is the best-covered persisted unit ranking metric from decision 65. Fixed
    thirds define low, medium, and high, so the matrix never rescales to make a weak candidate set look stronger.
    Missing evidence is crossed out rather than binned as low.
    A Pattern Dice uses one row per evidence channel and columns from low to high, connecting the three selected
    cells to make aligned, one-channel-led, and split candidates recognizable at a glance. The nine marginal bars
    count visible candidates per channel/bin. `Signal spread` is the maximum minus minimum of the available channel
    values on their fixed 0–1 scales; it reveals disagreement among evidence sources and is explicitly not an error
    rate, confidence, probability, correctness estimate, or composite ranking. Qualitative pattern names are
    deterministic descriptions used only in tooltips and accessible labels. Users may sort by rank, any channel,
    or spread without changing state. Candidate selection, KEEP, and NIL still stage an explicit preview, DEFER only
    changes boundary membership, Search remains separate, and View 4 remains non-scrollable.
68. **Views 4 and 5 separate diagnostic comparison from multimodal boundary teaching.** View 4 supersedes
    decisions 65 and 67's fixed issue-pattern field. The Pattern Dice, marginal-bin histogram, qualitative pattern
    label, signal-spread bar, and lead-gap gauge are removed. Candidates now occupy aligned horizontal evidence
    lanes: persisted name fit, row-context fit, and the best-covered stored retrieval/ranking signal each retain a
    fixed 0–100 diagnostic axis, missing evidence remains hatched, and the interface repeatedly states that none of
    these measures is calibrated confidence. Candidate inspection is separate from the explicit Keep/Choose/NIL or
    Need-more-evidence action, and no decision in this view saves, applies, or propagates a repair.
    View 5 supersedes decisions 62 and 63's profile-plus-agreement-matrix layout. Three aligned lanes keep solid
    human-authorized membership, human positive/counterexample teaching, and hatched machine proposals visibly
    separate. Direct map selection, subgroup filters, example/counterexample marking, natural-language feedback,
    deterministic structured conditions, and proposal acceptance are coordinated teaching modalities. A machine
    proposal never changes membership until the user explicitly accepts one or more suggestions. Hard exclusions
    and deferred cases remain persistent, filterable counts. Natural-language feedback is deliberately stored as
    advisory boundary evidence with `authorizes_membership=false`; it is not parsed into executable scope and does
    not constrain the deterministic proposal until a reviewer expresses an equivalent supported structured
    condition. This conservative assumption avoids silently operationalizing ambiguous prose and must remain
    visible in the interface. View 6 remains the sole consequence/progress surface and is unchanged by this
    redesign.
69. **View 4 uses compact evidence trajectories rather than magnitude bars or a persistent inspector.** This
    supersedes only the visual encoding and detail layout in decision 68; the three evidence definitions and their
    fixed 0–100 diagnostic scales are unchanged. Each candidate has three ordered nodes—name fit, row-context fit,
    and stored retrieval/ranking evidence—whose vertical positions encode their values on the shared scale. Lines
    connect adjacent available channels to create a quickly distinguishable evidence signature, but do not
    interpolate values or represent a composite score, probability, confidence, or decision boundary. Missing
    evidence is a hollow, dashed, slashed node and is never treated as zero or bridged by a connecting line.
    Channel labels double as explicit sort controls. The redundant internal title and subtitle are removed to
    reclaim vertical space; the panel-level help affordance retains the diagnostic-not-confidence explanation.
    Candidate URI, description, channel values, types, aliases, and shared context terms move to a rich hover/focus
    tooltip, while rank, label, knowledge source, current status, and explicit Keep/Choose controls remain visible.
    Hover, focus, and sorting remain inspect-only operations and never stage, authorize, save, or apply a repair.
70. **View 4 triangulates candidate evidence through one overview and three coordinated detail views.** This
    supersedes decision 69's repeated trajectory rows. The composition adapts the analytical grammar—not the visual
    styling or domain semantics—of ConceptViz's Feature Details View (arXiv `2509.20376`): a primary discrepancy
    view locates cases, while smaller coordinated views explain distinct evidence facets for the focused item.
    D-Dupe's relational-context result (DOI `10.1109/TVCG.2008.55`) motivates keeping record/entity context visible
    at the resolution decision, and LineUp's requirements for multi-attribute rankings (DOI
    `10.1109/TVCG.2013.227`) motivate separating persisted rank from its diagnostic attributes and explicitly
    preserving missing values.
    The main candidate evidence field places each candidate by name fit and row-context fit on fixed 0–100 axes.
    Four softly colored regions—name plus context, name-led, context-led, and little overlap—use fixed 50-point
    guides only to orient reading; they are deterministic descriptions, not classes, calibrated confidence, or a
    combined score. A violet outer arc independently encodes the stored retrieval/ranking value. A dashed, slashed
    ring means the stored value is unavailable and is never treated as zero. When points would overlap, a bounded
    visual nudge plus a leader to the true coordinate preserves visibility without changing identity or data.
    Selecting a point or candidate label focuses three mini-views: a triangular within-candidate evidence profile,
    a mention-to-best-persisted-name bridge using the existing trigram overlap, and a row/table-to-entity context
    bridge containing only exact shared persisted terms. These views cross-check aggregate diagnostics with their
    semantic evidence rather than creating another ranking. Focus, hover, and tooltip inspection cannot establish
    a correction. Keep/Choose/NIL/Need-more-evidence remain explicit controls, and View 5 remains the only repair-
    boundary teaching surface while View 6 remains the consequence/progress surface.
71. **View 4 uses a React-plus-D3 rendering split and exposes up to ten persisted candidates.** D3 owns the fixed
    evidence scales and a deterministic, bounded collision layout for crowded candidate points; React continues to
    own the SVG structure, focus semantics, tooltips, and explicit decision controls. Collision displacement is
    connected back to the true evidence coordinate and never becomes an identifier or data value. The general CEA
    retrieval cap was already ten; the MammoTab retrieval default is raised from eight to ten so future annotation
    runs can preserve the same maximum. View 4 renders at most the top ten candidates already present in the case
    and declares the available count. It does not call a provider while rendering, fabricate missing candidates, or
    silently expand existing stored artifacts.
    The former shared-term Context Bridge is replaced by a focused Context Lens. Persisted row/table terms remain on
    the left, focused-candidate label/alias/description/type terms remain on the right, and curves connect only exact
    shared normalized terms. Unmatched terms remain visible on both sides, so candidate focus produces an observable
    comparison even when context overlap is zero. The lens explains the aggregate row-context diagnostic; it is not
    a semantic-similarity model and cannot authorize or establish a correction.
72. **View 4 uses a measured two-column analytical workspace at every monitor width.** This supersedes decision
    70's three-mini-view composition while preserving its fixed diagnostic scales and explicit decisions. The
    evidence field occupies the full height of the left half; the right half places the scrollable candidate-decision
    list above two coordinated details, Focused Profile and Context Lens. The redundant Mention-to-Name Bridge is
    removed because it repeated the single name-fit value already encoded by the field and profile. The former
    mention/status utility strip and the evidence field's redundant internal heading are also removed to recover
    vertical space; Search moves into the candidate-decision header and remains an explicit, reversible switch to
    the existing search surface. The field's diagnostic explanation remains in accessible hover text. Membership
    status remains visible in the boundary-teaching view where it can be inspected and changed.
    The evidence SVG observes its rendered bounds and rebuilds its D3 scales and bounded collision layout in those
    pixel dimensions. It therefore does not non-uniformly stretch a fixed canvas on wide displays. Candidate points
    retain circular geometry, their leader lines continue to disclose collision displacement, and resizing changes
    only presentation—not evidence values, rank, identity, focus, correction state, or authorization.
73. **View 5 uses a non-scrollable repair-boundary orbit instead of stacked teaching forms.** This supersedes the
    permanent lane, subgroup-chip, form, and evidence-footer composition in decisions 62, 63, and 68 while preserving
    every teaching modality and authorization safeguard. Each related annotation receives one stable angular spoke,
    ordered by persisted contextual-group membership and stable case ID rather than screen position. Three concentric
    rings align independent state for that same case: the inner ring uses solid marks for human-authorized Include,
    Exclude, or Defer; the middle ring uses directional teaching marks for positive examples and counterexamples; and
    the outer ring uses hatched diamonds for likely-include, likely-exclude, or unresolved machine suggestions. Hard
    exclusions receive a persistent blocked mark in the human ring. Clickable outer arcs show persisted contextual
    groups and coordinate map filtering without changing membership. The orbit is a categorical comparison, not a
    score, probability, confidence estimate, or propagation preview.
    A compact icon dock retains explicit Include/Exclude/Defer, positive/counterexample toggles, proposal generation,
    per-case proposal acceptance/dismissal, selection/subgroup acceptance, and field-supported review. Counts and
    full meanings are available through persistent glyphs, accessible names, and tooltips. Natural-language feedback
    and deterministic structured conditions move into separate anchored popovers so the permanent View 5 surface has
    no scrollbar; advisory language still sets `authorizes_membership=false`, and structured conditions still shape
    proposals without authorizing cases. Proposal staleness, save conflicts, historical mode, filters, hard exclusions,
    and unresolved cases remain visible. View 6 remains the exclusive consequence/progress surface.

# Published GRASP baseline is immutable and independently grouped

The SemTab 2025 AD Freiburg GRASP MammoTab prediction CSV is stored as the immutable
`adfr_grasp_published` baseline. Its table/row/column coordinates and prediction identifiers are
never rewritten to improve evaluation. Official MammoTab labels are joined only in derived,
evaluation-only Parquet artifacts after the source and mapped-prediction hashes are frozen.

GRASP supplies no confidence or uncertainty, so the interface displays those fields as unavailable
and uncertainty-only verification is not simulated. VisRevamp creates context-aware groups after
import; these groups do not reuse Luna groups and are explicitly safety-gated before correction
propagation. Annotator disagreement is a review-risk signal, not confidence and not ground truth.

74. **Offline policy evaluation uses mention populations, unequal effort costs, and strict label isolation.**
    The MAmmoTab25 simulation starts from the immutable 84,907-row published GRASP baseline and
    defines a region as every corpus-wide occurrence of one stored normalized mention. TF-IDF
    cosine over normalized header, row context, and schema context supplies seed-to-target
    similarity; the external GRASP group-average similarity is never substituted for it. GRASP's
    independently published `safe_to_propagate` grouping remains a separate baseline scope.
    Policies receive only an explicit loader whitelist. Official labels, accepted URIs,
    correctness, Luna correctness, learned risk, and every other gold-derived field remain behind
    oracle/metric interfaces. Luna candidate and ranker evidence is permitted as label-blind input.
    The deployable risk score prioritizes system disagreement plus candidate top-1 score and
    margin, with a configured missing-candidate default. The learned risk score is plotting-only.
    Adaptive expected precision is an intentionally uncalibrated, label-blind fixed estimator from
    within-population context-similarity spread, candidate-score variance, system-disagreement
    rate, and population size; changing this estimator after examining outcomes would require a
    new frozen evaluation version. Verification uses the 29/116 random-control Terra calibration,
    never silently applies a model proposal, and keeps machine computation separate from reviewer
    effort. Gold NIL is a first-class decision and can be either a single-cell action or a scoped,
    explicitly authorized repair.
75. **The corrected offline evaluation treats NIL reachability and scope safety as first-class fairness checks.**
    A scoped repair accepts either a QID or NIL; scoped NIL authorization uses the same affected-set
    evaluation and repair cost as a QID, while the cheaper `nil` action remains cell-only. Boundary
    teaching adds only label-blind NIL-likeness evidence: candidate absence, low top-ranked candidate
    support, and the existing system's NIL prediction. Scope evaluation is fixed-stratum sampling by
    population size and gold homogeneity, while the latter is used only for evaluation strata, never
    policy selection. The confidence baseline adds a frozen over-link-likeness term based on GRASP/Luna
    disagreement, unresolved Luna output, and candidate absence. Its pre-fix form is retained only for
    before/after reporting. The former learned-risk “ceiling” is replaced by an explicitly gold-leaking
    `oracle ranking, cell-only scope` reference because cell-only ranking cannot bound scoped leverage.
76. **View 6 uses the simulation-owned gold-free consequence projection.** The deployable core in
    `sim/metrics.py` accepts only candidate count, candidate top-1 score, ranker margin,
    candidate-score variance, system/annotator disagreement, population size, and seed context
    similarity. A frozen weighted blend estimates current-label error risk; seed similarity then
    partitions that risk into projected benefit and possible damage. These fractional values are
    always labeled estimates, never measurements. Human-authorized and machine-proposed scope is
    constructed by `sim/scope.py`; exclusions and deferrals are hard stops. Coverage, unresolved
    cases, exceptions, effort, and scope size are computed facts. AI-call cost and human effort use
    `sim/configs/cost_model.yaml`. Runtime payloads carry `computed`, `estimated`, or `unavailable`
    on every number, and View 6 discards prior data while a changed boundary is recomputed.
77. **View 6 is an outcome-first, fixed-height set of aligned bars rather than a metric grid.** Its
    primary marks are separate, shared-scale horizontal bars for projected fixes and projected
    at-risk changes, followed by quieter shared-scale bars for unchanged members, reviewer
    exclusions, and deferred members. External labels and fixed-width count columns prevent small
    values from becoming illegible slivers or being clipped. Projected bars use saturated color plus
    hatching; exact bars are muted, and every displayed number retains a compact computed/estimated
    marker. Machine proposals remain
    non-authorizing: they contribute only to optional reviewer-initiated verification calls priced
    by the simulation cost model. Trusted coverage is a subordinate before/after row, and optional
    computation is visually separated as a constraint. The panel has no internal scrolling. Labels
    and counts remain outside the marks at every supported width; below 1320px only the secondary
    cost sentence is dropped.
78. **The asymmetric View 6 projection is retained only as a label-blind ranking heuristic.** A
    frozen whole-corpus audit over 84,907 MAmmoTab25 annotations compared the deployed
    `r × (0.5 + 0.5s)` benefit and `(1-r) × (1-0.75s)` damage contributions with the symmetric
    `r × s` and `(1-r) × (1-s)` alternative. The asymmetric rule improved overall classification
    accuracy from 46.105% to 46.613%, would-fix precision/recall from 24.501%/58.498% to
    25.173%/60.669%, and at-risk precision from 75.970% to 76.927%, while at-risk recall was
    effectively unchanged (42.126% versus 42.101%). This narrow relative advantage is the basis for
    retaining the 0.5/0.75 factors; it is not evidence of calibration or production-grade absolute
    accuracy. The highest predicted-risk decile averaged 0.860 risk but only 0.203 observed error,
    so the UI must continue to present categorical projections—not probabilities or measured
    outcomes. The immutable audit and calibration bins are generated by
    `sim/analysis/validate_consequence_estimator.py` and stored in
    `sim/analysis/results/consequence_estimator_validation.json`. The six risk weights remain
    hand-set and unfitted; changing them requires a new, separately reported validation rather than
    tuning against this audit.
79. **Review regions no longer bound taught scope proposals.** A review region remains a bounded
    queue and visualization surface, but proposal generation resolves the correction seed's full
    normalized-mention population through a dataset source adapter. Teaching examples outside that
    mention may still act as negative or positive prototypes; suggestions are emitted only for the
    target mention population. Source-backed members are materialized as label-blind runtime
    snapshots without being added to the review region. Positive examples, counterexamples,
    explicit inclusions, and explicit exclusions trigger a 400 ms debounced regeneration. An
    explicit refresh remains only as a recovery control; there is no normal stale-proposal state.
80. **Explicit defer is provenance, while unresolved membership remains backward compatible.** The
    existing `deferred_ids` and membership response continue to contain every unauthorized case.
    A new `explicitly_deferred_ids` snapshot field contains only cases on which the reviewer invoked
    Defer; existing versions default to an empty set and are therefore treated as unreviewed. View 6
    reports explicit defer, unreviewed, and their computed total separately. Trusted coverage is
    returned twice: once against the seed mention population and once against the full dataset
    corpus. Corpus coverage unions human-authorized annotations from the latest saved boundary in
    every other review region with the current region's working authorization state, so both its
    numerator and denominator are corpus-wide. Neither coverage is silently substituted for the
    other.
81. **The runtime nearest-example proposal is not treated as equivalent to the evaluated taught
    tree.** On 48 usable gold-audit seeds drawn from the simulation's actual
    `propagate_all(τ=0.8)` teaching pools (3,795 population decisions at each teaching size), their
    membership agreement was 98.81% with one example per class, 81.03% with three, and 81.79% with
    five. Runtime affected-set precision/recall was respectively 77.42%/10.53%, 89.29%/10.96%, and
    100.00%/9.21%; the depth-3 tree produced 100.00%/21.05%, 13.24%/42.98%, and 13.66%/42.54%.
    Runtime suggestions therefore remain explicitly conservative machine proposals requiring human
    authorization, not a deployable reproduction of the simulation model.
82. **View 6 contains no predicted correctness outcome.** This supersedes the would-fix/at-risk
    portions of decisions 76–78. Whole-corpus validation found the rejected estimator performed at
    chance and was badly uncalibrated: 25.17% would-fix precision against a 24.30% error base rate,
    46.61% accuracy against a 75.70% majority baseline, and 0.860 predicted versus 0.203 observed
    error in the highest risk bin. The estimator remains in `sim/metrics.py` only to reproduce the
    negative paper result and is not called by the backend or frontend. View 6 instead reports an
    exact partition of the mention population—would change, already carrying the correction,
    reviewer exceptions, explicit deferrals, and unreviewed—and exact observable evidence over
    changed members: current-label divergence from the seed, QID/NIL mismatch, annotator-run
    disagreement, and min/median/max seed-context similarity. All categories link outward to View 5;
    no annotation list is rendered inside the fixed-height panel.
83. **Scope safety uses member-weighted precision, and the corpus k=1 result is oracle-conditional.**
    The previously reported 0.909 precision for the 50+ heterogeneous, τ=.90, k=3 benchmark is a
    per-seed macro average. Its combined affected set is 285/794 = 0.359 precision with 509 false
    inclusions. The separate mixed-pool τ=.80 audit is intentionally harder and obtains 98/740 =
    0.132 at k=3. The corpus k=1 result of 4,063 fixes and zero damage is arithmetically correct only
    for the oracle-taught harness: 2,522/2,572 pools take the gold-aware no-counterexample fallback,
    while the other 50 collapse to the forced seed because two training examples cannot split a
    tree with `min_samples_leaf=2`. These results answer different questions. Member-level safety
    claims use micro affected-set precision; the k=1 row cannot stand in for deployed behavior.
84. **Teaching, authorization, and suggestions are independent boundary dimensions.** New snapshots
    use `state_semantics_version=2`. Supporting/counterexample roles never authorize inclusion or
    exclusion, and changing authorization never clears teaching evidence. Included/excluded/deferred
    are explicit human decisions; untouched/reset cases are undecided. Machine unresolved is a
    separate suggestion. Choosing an entity in View 4 establishes a concrete repair without including
    the seed. This supersedes earlier coupling assumptions. Migration 0012 labels historical versions
    v1 without rewriting them or their provenance; subsequent revisions preserve their recorded
    effective authorization in v2 lists. Existing safety/version checks and save-without-execution
    behavior remain. Historical offline results are not recomputed or reinterpreted as v2 results.
85. **The boundary workflow has seven permanent views in the existing two rows.** The central lower
    region contains View 4 (entity decision) and View 5 (boundary inspection); the right column contains
    View 6 (teaching/authorization) and View 7 (consequences). Earlier entries referring to teaching as
    View 5 and consequences as View 6 describe historical layouts. Candidate profiles/context reflow
    within View 4 rather than disappearing. The independent Gaussian/2D field and its bulk inclusion
    mechanism are removed; View 2 remains contextual, and the ring summarizes recorded state/backend
    suggestions. View 5 reserves the Boundary Spectrum until shared graph inference is implemented.
    No stability, calibration, graph-performance, or teaching-sufficiency claim is made by Phase 1.
86. **Runtime gold isolation remains an explicit follow-up requirement.** The MAmmoTab consequence
    path uses observable formulas but loads a `SimulationDataset` that also reads gold/correctness
    artifacts. Recursive forbidden-key validation is not proof of inaccessible gold. Phase 2 must
    introduce a runtime-only loader and an allowed-feature whitelist. Decision 83's oracle-conditional
    k=1 result must not justify deployed safety claims. See `docs/repair-boundary-workflow.md` for the
    architecture audit, phase scope, evaluation differences, and execution/provenance integration gaps.
87. **Context representation is runtime-only, inspectable, and locally encoded.** Phase 2 adds five
    normalized feature channels: semantic context, schema/structure, runtime candidates, current
    linked/NIL/unknown prediction, and lexical mention. Only explicit nested fields are read into
    immutable DTOs; generic risk/metadata dictionaries, teaching, and authorization are unavailable.
    A pinned local MiniLM ONNX model produces masked-mean normalized 384-D vectors. Tokenization
    is bounded to 256 wordpieces; context fields/lists are bounded, so long/wide and multilingual
    cases require later ablations. A model-free TF-IDF baseline is explicit, never a silent fallback.
88. **Sparse graph preparation uses exact contextual kNN before ANN.** k=15, five channel weights
    .50/.20/.15/.10/.05, fused cosine >=.35, and semantic >=.45 or meaningful named-schema >=.65
    are configurable construction assumptions. Positional headers/counts/IDs alone cannot supply
    contextual support. Exact queries use <=128-row blocks and canonical-ID tie resolution; seed=0
    is recorded, with no stochastic step in this builder. Union/max symmetrization can give degree
    > k but bounds adjacency nonzeros by 2Nk. Runtime remains quadratic; sparse output is not a
    > claim of ANN scalability or safe membership. No propagation or graph-based suggestions exist yet.
89. **Runtime consequence loading is separated from offline gold loading.** Phase 2 replaces the
    `SimulationDataset` runtime call with explicit columns from runtime targets, published/ranker
    predictions, and published groups. Evaluation targets, learned-risk, pilot correctness, and
    gold/oracle arrays are absent. Full MAmmoTab mention lookup also reads runtime targets and is
    invalidated by source-file signature. The legacy margin DTO drops its unused risk dictionary;
    runtime schemas reject additional known evaluation fields. Offline artifacts/harness are unchanged.
90. **Cached graph preparation does not imply graph inference provenance.** Semantic text/model
    hashes cache embeddings; whitelisted population/feature/model hashes cache five CSR matrices;
    representation/config/builder hashes cache graph adjacency. Atomic writes and a process-shared
    preparation lock protect reuse; persistent eviction is manual. Gold/teaching/authorization cannot
    change preparation keys. A read-only inspection endpoint exposes preparation and edge evidence,
    without being called on render or creating proposals/versions/events/repairs. Existing boundary
    provenance remains accurate for the active margin algorithm; graph provenance will be attached
    when Phase 3 starts using it. Real-population timings and limitations are in
    `docs/research-log/phase2-boundary-graph.md` and `docs/research-log/benchmarks/phase2-boundary-graph.json`.

91. **Boundary suggestions use discounted hard-clamped contextual graph propagation.** Phase 3
    uses the Phase 2 k=15 graph exclusively. Supporting/counterexample clamps are fixed (1,0)/(0,1);
    untaught evidence iterates alpha D^-1 W F with alpha=.98 without per-row class normalization.
    Conservative support/balance/dominance and maximum-product teaching-connection guards produce
    three machine states. Include dominance is stricter than exclude. No teachers/disconnected paths
    abstain; non-convergence abstains outside clamps; supporting-only never invents exclusion.
    Defaults were set before the offline comparison and are not gold-tuned/calibrated confidence.
92. **Graph teaching cannot transfer across mention/task populations.** The legacy heuristic allowed
    review-region teachers outside its suggestion population. Phase 3 rejects these rather than adding
    them to the Phase 2 graph. Structured conditions mask nodes/edges, conflicting teachers are
    rejected, and unsupported structured operations fail explicitly. Natural-language intent remains
    stored-only. Dataset adapters are selected by explicit region/seed metadata, not an ID prefix.
93. **One immutable inference object drives machine state and records graph provenance.** Proposals
    persist the complete typed result in existing JSON; legacy suggestion fields only project it. Views
    5/6 and machine consequence inputs consume those same nodes; stale repair/teaching/conditions/
    boundary-version responses cannot authorize cases. Save may link a validated immutable proposal
    to append-only provenance, retaining model/feature/encoder/graph/configuration/population records.
    Authorization/status edits carry unchanged evidence references; teaching/repair edits do not. No
    automatic authorization or execution is added. Exact historical context still requires retained caches/
    source artifacts, and saved-boundary execution binding/full-population authorization remain gaps.
94. **Graph recall gains do not establish safer repairs.** The frozen Phase 3 comparison selected
    runtime-population strata before gold access; oracle repair/teaching exists only in the offline script.
    On 231 paired scenarios, graph precision/recall were 52.14%/61.85% versus margin 75.99%/27.55%;
    hypothetical benefit/damage were 1464/267 versus 652/81. Held-out precision was 47.21% versus
    65.44%. Under-link/exception populations were particularly risky, and additional teaching did not
    improve all metrics monotonically. No parameters were retuned on these results. These repeated-
    scenario counts cannot be presented as production/corpus repair outcomes or support prior k=1
    safety claims. See Phase 3 report/raw artifacts. Teach Next, sensitivity and stopping remain future.
95. **Graph membership requires conservative evidence sufficiency and weighted local agreement.**
    Phase 3.5 keeps Phase 2 graph preparation and Phase 3 clamped discounted propagation unchanged.
    Only original graph candidates can survive the new decision mapping; weak support, balance,
    connection, or nearby agreement demotes them to unresolved. Nearest existing edges (up to 15)
    contribute weighted positive/negative evidence, with uncertain neighbors counting against agreement.
    Two-sided inclusion requires support .30, balance .35, dominance .90, connection .75 and agreement
    .80; one-sided inclusion additionally requires support .60 and connection .85. Exclusion also has
    stronger support/connection/local gates. Clamped teachers remain fixed, independently of explicit
    authorization. These signals are uncalibrated and correlated; a consistently wrong neighborhood
    can still pass. Local agreement is not an independent certificate of safety.
96. **Refinement thresholds are development-selected and frozen before held-out population evaluation.**
    All previously exposed Phase 3/profile populations are development-only. Runtime mention counts
    and hash ordering choose fresh size-stratified populations, with no normalized mention shared
    across splits. The offline harness sweeps 1,512 graph/hybrid configurations on development and
    requires all-case and nonteacher precision at least margin precision, damage no greater than margin,
    and recovery of >=10% of the raw graph's nonteacher recall gain. Among feasible candidates it
    maximizes recall, then minimizes damage/maximizes precision, preferring the simpler variant on ties.
    Gold-derived outcomes stay in scripts/artifacts; runtime YAML contains only decision thresholds.
    Selection and split content hashes are validated before held-out evaluation. Current held-out
    populations must not be reused for a later threshold fit and still called a final evaluation set.
97. **Conservative graph gating is the Phase 4 candidate, with explicit subgroup limitations.**
    On 186 held-out repeated scenarios, affected precision/recall are 69.59%/42.60% versus margin
    57.06%/39.95%; hypothetical benefit/damage are 547/10 versus 513/18. Excluding teachers gives
    58.00%/30.93% versus 43.40%/27.74%, retaining 11.33% of the raw graph recall gain. The best
    development-selected margin veto gives identical decisions with extra runtime; stricter margin
    gates/intersection have zero measured damage but lose recall and nonteacher precision relative to
    the chosen graph gate. At equal nonteacher affected budgets, raw graph and margin find 227/232 correct
    repairs, so original recall gains primarily reflect broader coverage. Exception-bearing recall and
    small/medium precision regress versus margin; supporting-only damage is 9 versus margin's 5.
    Aggregate safety gains do not establish universal safety. No frontend/Phase 4/Teach Next/sensitivity
    work is included; see `docs/research-log/phase35-boundary-refinement.md` and raw measurement artifacts.
98. **The Boundary Spectrum inspects the frozen conservative graph result.** Phase 4 uses only
    `conservative-context-graph-v2` with decision variant `support`. Source hashes record unchanged
    propagation, refinement, YAML parameters, graph, representation and feature extraction. The
    backend's `suggestion` assigns each case to likely exclude, unresolved or likely include;
    the frontend never classifies cases or derives scope from map coordinates. Within each region,
    `(include_support - exclude_support) / (include_support + exclude_support)` orders cases;
    zero evidence has balance zero. Six columns pack the sorted marks by rank, with canonical case
    IDs breaking ties. This is an ordered display, not a metric axis or probability scale. A case
    with positive balance can remain in the unresolved region. This supersedes decisions 62/63/73's
    older View 5 teaching layouts and decision 85's reserved inspection slot.
99. **Human authorization, teaching and machine proposals keep separate visual channels.**
    Filled glyphs carry include/exclude/defer authorization and hollow marks indicate undecided.
    Square and diamond borders identify supporting examples and counterexamples independently
    of authorization. Machine proposals use subdued region headings and unresolved hatching;
    they never fill an approved region. View 5 exposes selection and evidence links, while View 6
    owns all teaching and authorization actions. Shared case IDs coordinate the table, existing
    map locations, spectrum and action panel. Authorization edits refresh marks without retraining;
    teaching edits invalidate the old shared proposal and refresh from the backend. Existing stale
    response and boundary-version guards still apply.
100.  **Graph explanations are read-only witnesses, not another inference model.** Additive backend
      inspection follows the maximum-product teaching paths used by the frozen connection signal,
      respecting eligibility and opposite teaching clamps. Witness strength is checked against the
      original result. It identifies the strongest reachable supporting and counterexample teaching
      connection, not an attribution of total propagated support to an individual teacher. Feature
      similarities describe the first path edge; indirect paths are explicitly identified. Context
      snapshots copy observable scalar fields and typed entities; arbitrary risk, evaluation and
      candidate-evidence dictionaries are excluded. Original result keys, scores, suggestions,
      runtime timing and provenance remain intact. Explanation timing is recorded separately.
101.  **Full-population inspection does not expand the authorization contract.** Existing boundary
      persistence accepts assignments only from the current review region. Phase 4 shows all graph
      cases and opens their source context, but marks outside that region remain inspection-only in
      Views 4/6. Stored map locations are highlighted where available; no location is invented.
      This is an explicit layout/workflow limitation pending a separately authorized full-population
      editing design. At up to 561 cases all marks are rendered, with a scrollable spectrum and a
      compact scrollable details area. Conservative inference still misses exceptions and is not a
      certificate of safety. No algorithm tuning, Teach Next, sensitivity or Phase 5 is introduced.
102.  **Teach Next is a boundary-local, inspectable engineering score.** Phase 5 adds no learned
      acquisition model and does not alter Phase 3.5 inference or the Phase 2 graph. With include/exclude
      support p/n, uncertainty is weakness plus conflict: `U=(1-p-n)+(p+n-|p-n|)=1-|p-n|`, clipped to
      [0,1]. Eligible graph edges define `H_i=sum_j(w_ij U_j)` over untaught neighbors. Influence is
      `I_i=H_i/max(H)`, representativeness is weighted eligible degree divided by maximum degree,
      and diversity is `D_i=1-max(positive_connection_i,negative_connection_i)`. Empty maxima yield
      zero; no teachers gives diversity one. The score is `(0.35U+0.35I+0.20R+0.10D)` with a .90
      multiplier for resolved proposals. Ties use canonical case IDs. Weights are fixed before gold
      access, with no sweep or held-out fit. Components describe uncalibrated graph evidence, not
      probabilities or an optimal acquisition policy.
103.  **Acquisition eligibility and neutral stopping do not authorize or certify a boundary.**
      Teachers, ineligible cases and cases lacking observable context/source rows are excluded. The
      live query uses the entire mention graph for neighborhood evidence but recommends only editable
      current-region cases under the existing persistence contract. Informative undecided candidates
      take precedence over authorized/deferred cases; authorized candidates are a disclosed fallback.
      A meaningful candidate needs raw uncertain-neighbor impact >=.10 and either an unresolved
      proposal, an unresolved neighbor, or uncertainty >=.25. Isolated/low-impact cases do not trigger
      another teaching prompt. Neutral stopping means no high-impact query was found under this
      simple rule, not teaching sufficiency or permission to apply repairs. Users can close the preview
      or proceed to explicit authorization; teaching never auto-advances to another recommendation.
104.  **Counterfactual teaching is disposable inference, with no semantic persistence.** Read-only
      endpoints consume an existing immutable proposal, validate its boundary version, frozen decision
      configuration and exact prepared graph, and use whitelisted source snapshots. Supporting and
      counterexample alternatives add the selected case to separate temporary teaching lists and run
      the normal frozen inference function twice. Eligibility, repair and conditions stay fixed.
      Material change means a backend suggestion changes category, including the hypothetical teaching
      clamp; numeric-only changes are excluded. Counts and changed IDs are returned, while no proposal,
      boundary version, history event, authorization, repair or provenance is written. API tests compare
      every persistent table and watch for SQL writes. Existing feature/graph caches may be warmed.
      Only explicit teaching updates the working state and refreshes the normal shared proposal; saving
      remains explicit and executes nothing.
105.  **Preview and selection are coordinated without replacing the real proposal.** The existing
      selected-case state drives Views 2/3/5/6. Temporary dashed outlines identify category changes in
      View 5 without moving marks, changing machine labels or altering its core layout. The View 6
      preview blocks teaching its recommended case until both alternatives are available. Authorization
      stays independently available and does not invalidate a valid teaching preview. Ranking responses
      also match the current authorization snapshot; previews match repair/teaching/conditions/proposal/
      version state. Stale results and closed previews cannot replace the current view. Noninteractive
      View 6 tooltips prevent descriptive hints from intercepting adjacent controls.
106.  **High-impact teaching is not uniformly safer or better than random teaching.** The offline
      harness compares exactly random, uncertainty-only and Teach Next at sequential budgets 1/2/3,
      using the accepted population split and frozen acquisition sources/configuration. Oracle
      applicability enters only after runtime-only selection. Stopped trajectories carry forward and
      actual judgments are reported. Baselines can query context-valid low-impact cases; Teach Next
      can stop neutrally. The offline boundary covers the full mention population without the live UI
      region cap. Existing held-out populations are reused without fitting; this is not a new independent
      final evaluation. At budget 3, Teach Next used 160 judgments versus random's 186, but affected
      precision/recall were 80.30%/49.53% versus 81.95%/50.93%, with benefit/damage 212/1 versus 218/0.
      Unresolved fraction was 50.67% versus 76.73%; lower abstention alone does not establish safer repair.
      Development damage increased substantially for Teach Next, and sequential quality is not monotonic.
      One fixed random trajectory per seed is not evidence of global optimality or statistical superiority.
      Explicit authorization remains central. See the Phase 5 report and raw protocol/results.
107.  **Working repair identity and saved-version identity must survive asynchronous responses.**
      Late save responses cannot replace a different active repair, and edits made during a save remain
      unsaved. Boundary revision/transition uses an atomic expected-version update so an interleaved
      writer receives a conflict rather than overwriting state or causing an integrity error.
108.  **Undo restores only the state owned by that repair.** A later annotation change prevents undo
      until later repairs are undone. Exceptions created by the undone correction become inactive;
      earlier exceptions and all provenance remain intact.
109.  **Boundary workflow readiness is distinct from execution readiness.** The audit preserves frozen
      inference, acquisition and spectrum behavior. Teaching/authorization studies are feasible, but
      full repair evaluation requires saved-boundary execution binding, effective prediction refresh,
      boundary-aware execution provenance/undo, and an explicit full-population authorization policy.
      See `docs/repair-boundary-workflow-audit.md`; Phase 6 remains unimplemented.
110.  **Stable boundary neighborhoods are presentation, not another inference model.** The inspector
      uses exact stored target/table schema and canonical occurrence IDs for fixed mosaic cells;
      backend suggestions alone define contours and the unresolved fringe. Teaching roots, balance
      scores and authorization are excluded from layout identities. No graph clustering or scope
      prediction is performed in the frontend. Graph-path evidence remains inspectable per case.
111.  **Simplified approval remains conservative and explicitly confirmed.** Approve boundary previews
      resolved undecided proposals within the editable review region and requires confirmation through
      the existing acceptance operation. Human include/exclude/defer decisions and unresolved cases
      remain protected. Mark selected as exception means exclusion alone; teaching is separate.
112.  **Consequence composition is human scope; machine abstention is an overlapping overlay.** The
      summary groups backend unchanged/exceptions into preserved/excluded, keeps explicit deferral and
      unreviewed separate, and shows machine-unresolved outside that partition. Save Boundary is a
      separate versioned action; Apply remains disabled until saved-boundary execution is connected.
113.  **Archipelago geometry expresses exact runtime context, not a learned boundary.** Islands use
      exact dataset/target-header/ordered-schema equality, source-table fallback, or unknown-context
      singletons. Arbitrary size partitions are removed. Canonical IDs define stable hex slots; abstract
      shelf distances carry no similarity claim. Backend suggestions alone define include contours,
      unresolved hatching and outside cells. A local focus lens may enlarge without changing membership.
114.  **Common-path approval authorizes proposed-inside only.** Approve Boundary now explicitly previews
      and confirms editable undecided likely-includes, preserving proposed-outside as well as unresolved
      and every existing human decision. Advanced explicit acceptance retains existing semantics.
      Exception means human exclusion; counterexample teaching remains separate.
115.  **The impact quilt keeps machine abstention inside human-scope composition as an overlay.**
      Actual backend consequence IDs define mutually distinct primary cells. Machine-unresolved hatching
      is intersected with that consequence population, never an additional slice or human defer.
      View 2 retains its original full upper-center column; the boundary workflow occupies the lower band.
116.  **Boundary geometry is now a count-preserving flow, not an island layout.** Exact runtime
      schema neighborhoods form stable source bands; frozen backend suggestions alone route ribbons
      through a common membrane. Ribbon width is occurrence count. Paths animate between backend
      results, while no path, coordinate or animation state feeds inference or authorization.
117.  **The action stage uses a dial and human-scope impact flow.** Equal dial sectors are actions,
      not scores. Its composition ring uses human decisions. Impact branches come from backend
      consequence IDs; machine unresolved is a secondary hatch, never an authorization category.
118.  **Five vertical stages preserve analytical reading order.** Review, Context, Decide, Boundary
      and Action run left to right. View 2 retains a substantial context allocation; View 5 receives
      the largest flexible analytical column. Narrow screens scroll instead of collapsing these views.
119.  **CEA boundary inspection uses a categorical evidence matrix.** View 5 organizes cases by stored
      structural context but no longer exposes generic column names as if they explained entity
      semantics. The primary spatial encoding is the frozen backend's categorical recommendation
      (change, review, keep), with individual CEA occurrences and stored row-value cues in small
      multiples. This is a presentation assumption only: it does not treat schema groups as semantic
      communities, turn evidence balances into probabilities, or authorize repairs. The choice favors
      the reviewer's actual compare-and-verify task over a flow metaphor unsupported by the data contract.
120.  **Evaluation assumes an oracle reviewer, and every reported benefit is conditional on it.** All
      corpus-scale evaluation from the end-to-end rescoring onward simulates a reviewer who supplies
      the correct gold entity immediately and without error whenever a population is opened. This is
      an upper bound on the human contribution, not a measurement of it. No figure in
      `docs/research-log/end-to-end-repair-evaluation.md`, `docs/research-log/repair-ceiling-error-decomposition.md`,
      `docs/research-log/multi-repair-region-diagnostic.md` or `docs/research-log/selector-prereview-ranking.md` supports a
      claim about human reviewer accuracy, speed or judgment quality. Product behavior is unaffected:
      the interface continues to require explicit human approval and never treats a simulated
      acceptance as authorization.
121.  **Reviewer effort is charged per population opened, not per repair found.** From Phase 40
      onward, opening a mention population costs 2 judgments whether or not it yields a repair. Earlier
      phases charged effort only for populations that produced a session, which made an empty
      population free and would have made selection evaluation vacuous. Figures under the two
      accountings are not comparable, and the newer one is deliberately stricter. This is an
      evaluation convention only and does not change propagation, authorization or the interface.
122.  **Population prioritization is a separate problem from propagation quality, and is currently
      unsolved at very small budgets.** A pre-review selector using no gold-derived features recovers
      roughly a quarter of oracle-selection headroom at 25 opportunities and about 12% at 5, but is
      indistinguishable from random at 3. The limiting factor is estimating how much a population is
      worth, not detecting that it contains an error (held-out AUC 0.906 versus Spearman 0.410). The
      product does not ship a selector on this basis; the queue ordering remains unchanged. See
      `docs/research-log/selector-prereview-ranking.md`.
123.  **Reviewer feedback is treated as locally informative and globally over-confident.** Phase 41
      tested whether observations from already-opened populations improve the ranking of unopened
      ones. They do, decisively, for the immediate next choice — at two populations the adaptive
      policy beat static selection in 362 of 500 held-out subsamples and lost in none — and they
      become harmful when applied persistently, degrading allocation in 69% of subsamples by ten
      populations. The transferable signal is the size of the resulting repair region, which the
      reviewer genuinely observes after authorization, not realized net benefit, which requires
      gold on every affected cell and is never fed back. No adaptive ranking ships on this basis
      and queue ordering is unchanged. See `docs/research-log/adaptive-feedback-selection.md`.
124.  **Feedback signals must correspond exactly to what the simulated interaction reveals.** An
      offline adaptive-selection study may condition only on whether the inspected prediction was
      wrong, the reviewer-supplied entity, whether the second judged case supported or contradicted
      propagation, and the authorized repair region's observable size. Realized benefit, damage and
      net yield are evaluation-only, and nothing about unopened populations may be revealed. This
      constraint is what separates a diagnostic from an oracle policy, and it is why Phase 41's
      adaptive method is driven by region size rather than by net benefit.
125.  **Within current scope, the binding constraint is the authorization layer, not the propagation
      operator.** Phase 42 benchmarked three modern alternatives — selective (gated) message passing,
      signed heterophily-aware propagation, and a learned multi-track adaptive-order operator —
      against the frozen `poisson_hybrid` point under identical graphs, identical reviewer evidence
      and identical decision gates. Of the 939 recoverable cells the frozen mechanism leaves
      unrepaired, none is blocked by propagation alone, while 44% are blocked purely by
      authorization thresholds on cells the propagation layer already accepted. The named
      under-propagation case `rpi` repairs 23 of 55 cells under every operator tested; all 32
      blocked cells pass `base_include` and reach `local_consistency` 1.000 and are rejected solely
      by `relative_support >= 0.94`. No operator change ships. See
      `docs/research-log/modern-propagation-operators.md`.
126.  **Selective message passing improves heterogeneous populations only, and signed propagation
      is the better damage reducer.** Gated propagation gains +42 net cells on held-out (+3.0 points
      of recall, lower harm rate, 95% CI [+2, +93]), and the entire gain is on populations with
      multiple gold entities (+45) against a small loss on homogeneous ones (-3). Signed propagation
      removes 6 of 29 broken cells with no recall loss but its net gain is not distinguishable from
      zero. A supervised multi-track operator is decisively worse (-256 net). The corpus-level effect
      of the best alternative is about +0.001 F1, and no alternative improves homogeneous
      under-propagation or weak-component recall. Any future gain in this area should be sought in
      authorization calibration or graph construction, not in the propagation operator.
127.  **The frozen authorization point is on a real benefit-damage frontier, not behind one.**
      Phase 43 swept the `local_consistency` x `relative_support` space on the 555 development
      populations. Threshold search finds +142 to +208 net repairs in-sample, but across 10 fold
      assignments none of the 26 improving out-of-fold configurations stays within the frozen harm
      rate, and every reliably feasible configuration is worse than frozen. The achievable trade is
      roughly 7-11 additional net repairs per additional broken cell. Threshold tuning is therefore
      rejected as a source of free headroom. See `docs/authorization-calibration.md`.
128.  **`relative_support` is calibrated for Poisson support and is misapplied under clamping.**
      It measures a cell's support relative to the population peak. Poisson support is already
      normalized by its own spread, while clamped support decays with population size, so one
      threshold cannot mean the same thing in both regimes. Empirically the gate never binds under
      two-sided Poisson evidence at all, and under one-sided clamped evidence it blocks correct
      repairs -- 31 of them in `rpi`, whose blocked cells all reach `local_consistency` 1.000 and
      sit at `relative_support` 0.853-0.900 against a 0.94 threshold. Evidence state, not
      population size or gold homogeneity, is the factor that matters, and it is observable at
      runtime.
129.  **A parameter-free evidence-state rule is the proposed calibration, pending held-out
      confirmation.** Applying `local_consistency` and `relative_support` only when evidence is
      two-sided, and authorizing one-sided evidence on the structural gates alone, yields +116 net
      repairs and 2 additional broken cells at a harm rate of 0.0363, below the frozen 0.0377,
      with nothing fitted. Production behavior is unchanged in this phase: the rule must first be
      confirmed once on the Phase 42 held-out populations without retuning, and propagation
      boundary tests added, before any implementation.
130.  **R1 is confirmed on held-out and is the proposed authorization change.** Evaluated once on
      the 368 untouched Phase 42 held-out populations with no retuning, applying
      `local_consistency` and `relative_support` only to two-sided evidence gives 1,140 newly
      correct cells against 1,083, one additional broken cell, and a harm rate of 0.0251 against
      the frozen 0.0257 -- more repair at lower damage, the direction development predicted.
      Recall of recoverable cells rises from 0.7703 to 0.8108, exceeding the best Phase 42
      operator alternative at lower damage. Twenty populations improve and one regresses by a
      single cell. Production behavior is still unchanged; implementation requires propagation
      boundary tests for the one-sided branch first. See `docs/teaching-acquisition.md`.
131.  **Teaching-example acquisition is not a source of corpus-level headroom.** An offline
      benchmark of six acquisition policies at 2, 3 and 5 judgments found every observable policy
      within about 4% of every other and within 2% of random. A UHerding adaptation (Bae et al.,
      ICLR 2025) beats the current Teach Next selector by one cell at three judgments and loses by
      eighteen at five. Best achievable acquisition is worth +0.0003 corpus F1 against an oracle
      ceiling of +0.0033. Judgments beyond the second return 0.038 net repairs each, against 1.03
      for the session overall, so the two-judgment session is near the efficient point. No
      acquisition change ships.
132.  **VisRevamp's uncertainty signal is too flat to drive acquisition.** Across candidate cells
      within a population the Teach Next uncertainty has standard deviation 0.016, is below 0.01
      in 296 of 368 held-out populations, and weighting coverage by it changes the greedy
      selection in exactly one population. UHerding therefore reduces exactly to MaxHerding here.
      The cause is structural -- after a single positive seed, uncertainty is a smooth function of
      graph distance and a k=15 graph puts almost every cell within two hops -- and it is the same
      flatness that motivated replacing hard clamping with the Poisson operator. Uncertainty-only
      selection is the worst policy tested, below random at every budget.
133.  **Teach Next is hub-biased, herding fixes it, and fixing it buys no net benefit.** Teach Next
      puts 55% of its score weight on degree-derived terms and queries cells at the 73rd degree
      percentile; herding queries the median cell, where the oracle also queries. The correction
      leaves net benefit flat but cuts the harm rate by 41% at three judgments, and on
      heterogeneous populations delivers both more net repair and 42% less damage. Queries spanning
      distinct graph components or predicted entities are not the lever: the oracle spans fewer of
      both than any heuristic.
134.  **HarmonyGNN replaces poisson_hybrid as the repair-boundary graph backbone.** Evaluated once
      on the 368 held-out populations with R1 frozen and nothing retuned, the HarmonyGNN encoder
      (Xue & Wu, ICLR 2026) repairs 1,140 -> 1,146 cells while breaking 30 -> 24, lowering the harm
      rate from 0.0251 to 0.0202 and raising recall of recoverable cells from 0.8108 to 0.8151 at
      equal corpus F1 (0.7700 -> 0.7702) and a 5% runtime cost. All three adoption conditions are
      met: damage decreases, net repair is non-inferior (+12, 95% CI [-3, +34]), and F1 is not
      worse. The gain is concentrated -- the backbone changes the outcome on only 4 of 368
      populations, one of which is the known damage case `london`, which moves from net -5 to +1 --
      so adoption rests on non-inferiority plus reduced damage, not on a demonstrated performance
      win. Shipping it would add PyTorch to the backend, a deployment cost to weigh against a
      +0.0002 F1 gain. See `docs/modern-graph-backbone.md`. **Scope (146, 147):** adopted for the
      offline evaluation in Phase 46; the live backend kept clamped propagation until 2026-09-29,
      when it switched to a parity-verified NumPy port (147).
135.  **HeroFilter is rejected, and the reason is a property of our graphs.** Its Patcher exists to
      select spectrally relevant neighbours beyond the immediate neighbourhood, but our mention
      populations have a median size of 10 nodes and a median edge density of 1.000, with 78.6%
      effectively complete, so there is no neighbourhood to reach beyond. It is also supervised,
      and it fit development to a training loss of 0.009 while regressing on held-out (net -16,
      recall 0.7916 against 0.8108), the expected shape of overfitting under two labels per
      population. Self-supervised encoding is the better methodological fit for this
      sparse-supervision setting, which is why HarmonyGNN was preferred independently of the
      numbers.
136.  **A published architecture may need a stability fix, and the fix must be recorded.**
      HarmonyGNN's first training run diverged, loss 2.3e2 -> 4.1e11, because the residual stream
      of the encoding cross-attention block normalises each sublayer output but leaves the stream
      itself unbounded; under an EMA teacher that lags the student, representation scale growth is
      self-amplifying. A final feature normalisation on the encoder output plus gradient clipping
      restores monotone convergence (80.85 -> 6.42). Reporting the diverged run as evidence about
      the method would have been a false claim about published work; the divergence and the fix are
      recorded in the phase artifacts.
137.  **Final corpus result: VisRevamp raises GRASP's MammoTab CEA F1 from 0.7570 to 0.7919.** The
      frozen system (HarmonyGNN backbone, tau = 0.9, R1 authorization) was executed end to end over
      all 84,907 CEA targets and scored with the identical evaluator, denominator and coverage
      convention used for the published GRASP baseline. It repairs 3,185 cells across 923 mention
      populations using 1,846 simulated reviewer judgments: 3,054 wrong cells become correct and 85
      correct cells are broken, a net gain of 2,969 and a 14.39% reduction in the baseline's 20,635
      errors, at 1.61 net corrections per judgment. Every sanity check passes -- one prediction per
      target, no cell in two populations, no duplicate edits, zero changes outside eligible
      populations, and exact reconciliation of 64,272 + 2,969 = 67,241. See
      `docs/final-corpus-evaluation.md`. This is the offline evaluated system (146). The workspace now
      runs the same mechanism live (147), but this corpus result comes from the offline protocol.
138.  **The two graph backbones are statistically indistinguishable at corpus scale, and the
      adoption case for HarmonyGNN rests on damage, not accuracy.** Over all 923 populations
      `poisson_hybrid` + R1 yields +2,975 net against HarmonyGNN + R1's +2,969 -- the previous
      backbone is 6 cells ahead, F1 0.792008 against 0.791937. HarmonyGNN is +12 on held-out and
      -18 on development, and since its self-supervised encoder was fit on the development graphs
      the gain would be expected there if it were real. What is consistent is that HarmonyGNN
      attempts fewer repairs (3,185 vs 3,230) and breaks fewer cells (85 vs 104, -18%) at higher
      repair precision. Phase 46's adoption decision was made correctly on held-out and stands, but
      the paper must not claim a corpus accuracy advantage for the modern backbone; if the
      simplest defensible system is preferred, `poisson_hybrid` + R1 is equally supportable and
      carries no PyTorch dependency.
139.  **View 1 compares observed evidence in an aligned glyph matrix.** Every mention shows
      current-link distributions as proportional branching ribbons, candidate identities as unit
      dots, and link/candidate gaps as separate fixed-scale fill gauges. Zero missing evidence uses
      an explicit check instead of an empty gauge; the check denotes availability among observed
      cells, not correctness. Candidate dots share purple with current assignments when their
      identity is already assigned; other available candidates use amber outlines. A frame records the existing
      review category; simultaneous signals remain visible. The matrix follows the comparison and
      multi-signal ideas documented with primary sources in `docs/view1-visual-design.md`, including
      LineUp, UpSet, PacificVis data-quality work, EuroVis encoding research and VISTA. It is a design
      hypothesis, not a measured usability improvement. Candidate availability is not calibrated
      ambiguity, differing assignments are not necessarily errors, and gaps do not prove that no
      entity exists. Counts use unique stored cases in the task occurrence population, excluding
      unrelated contextual neighbors. Explicit NIL, absent predictions, absent candidates and
      unavailable records remain distinct. Link proportions use linked cells; independent gap
      proportions use observed cells and never sum overlapping gaps. Partial records and unknown
      snapshots are marked explicitly. Column sorting changes only display order; the original
      priority rank and detailed source evidence remain available. Classification, prioritization,
      repair readiness and authorization behavior are unchanged.
140.  **Recommended is curated; Explore uses independent ranges over the eligible task pool.**
      View 1 defaults to the existing category-balanced shortlist. MammoTab Explore exposes eligible
      recurring mentions before the six-per-category cap, using lightweight summaries from stored
      predictions and candidate caches. It does not call providers, read evaluation labels, generate
      every context map, or claim that every discovery task is repair-ready. Opening a task lazily
      creates its canonical complete context and assesses readiness. Exploratory regions remain
      separate from Recommended, but participate in the semantic map once opened. Other dataset
      adapters expose their available tasks and explicitly disclose that they lack a broader pool.
      Inspired by VISTA's brushable distributions, three vertically stacked histograms fit the narrow
      panel: occurrence count, non-dominant linked-cell share, and the larger independent missing
      entity/list share. Candidate count is omitted from these axes because a fixed retrieval cap is
      often uninformative. Histograms use fixed domains over the full discovery pool; gray bars show
      all tasks and teal bars show matches. Ranges intersect with category filters; they never modify
      priority scores, repair populations, teaching, membership, preview, or approval. Undefined
      metrics remain explicitly unavailable and are excluded only when their axis is brushed. Current
      tasks outside the filters or curated list remain pinned and are not counted as matches. Opening
      a task preserves the queue mode and ranges; returning to Recommended preserves its membership.
      Occurrences indicate potential reach, not expected benefit or demonstrated maximum impact.
      This is a task-navigation design hypothesis, not a new repair algorithm or a validated usability
      result. Keyboard-accessible range handles and incremental loading keep the larger pool usable.

141.  **View 1 uses explicit units and separates absence from NIL and retrieval limits.** This
      supersedes decision 139's ribbons, arbitrary candidate-dot positions and zero checks, and
      decision 140's linear distribution scales and maximum-gap brush. Assigned entities now use
      a ranked point plot on a linear observed-cell-share axis; a distinct diamond aggregates the
      tail. Cached candidates use two shared-axis entity-count bars for used and other entities.
      MammoTab's eight-candidate loading cap is explicit metadata, shown by a dotted bracket and
      ellipsis, never described as the size of the original candidate pool. Three separate status
      point tracks show explicit NIL, absent predictions and absent candidate caches on a labeled
      log1p percentage scale. Zero marks mean zero occurrences on that track, never correctness.
      Explore uses positive logarithmic axes, separate zero buckets, square-root histogram heights
      and original-unit ticks/raw-count tooltips to make skewed distributions inspectable without
      equalizing frequencies. Its unlinked-cell count sums only mutually exclusive NIL and absent
      predictions; cache availability is a separate visual facet. Unknown values can be selected
      explicitly. Fixed full-pool domains, category filters, original priority, selected-task pins
      and full occurrence scopes remain intact. This is a revised design hypothesis requiring
      reviewer evaluation; it does not establish greater repair benefit or measured usability.

142.  **View 1 restores assignment ribbons and removes cached-axis decoration at the user's
      request.** The Assigned column again uses proportional branching ribbons, with thickness
      encoding each entity's share of linked cells. Up to four branches are shown; a plus marks
      the combined tail. Frequency shades remain local to the row. This supersedes decision 141's
      assignment point plot and observed-cell denominator for that column. Cached retains its
      used/other entity-count bars and direct counts, while removing the orange dotted cap marker,
      ellipsis, bottom axis/ticks and “entities · cap” caption. Cap provenance remains available in
      hover/accessibility descriptions. The three status tracks and Explore filters are retained.

143.  **View 4 compares candidates on a half-radial diagnostic evidence profile.** (Superseded on
      2026-09-30 by 150: the radar was removed after review feedback.) In the compact
      entity view the single-candidate triangle is replaced by a half radial on a horizontal baseline.
      Its axes fan from the left end of the baseline to the right end: Label and Alias (trigram
      similarity of the mention to the candidate label and best alias), Context (term overlap of
      the row, column and table context with the candidate's label, aliases, description and
      types), Type and Desc (overlap of the candidate's KG types and description with that
      context), and Stored and Rank (the stored signal, and the retrieval rank rescaled so rank 1
      is 1 and the last cached rank is 0). An axis on which no cached candidate has any signal in
      the case is dropped from the fan and named in a note, so absence stays visible without
      wasting space. Colours are bound to roles, not focus: the current link is always blue,
      and the candidate it is compared with is always pink. That is the focused candidate, or the
      best-ranked alternative when the current link is itself focused. Each shape joins its axis points with
      segments that bow gently outward, halfway between the chord and the ring-following arc, so
      they pass exactly through each point. Shapes close through the baseline centre. A filled
      semi-transparent green shape drawn on top of them, with matching points and a stronger outline, shows the per-axis median of all cached
      candidates. Missing evidence for a shown axis is null: the outline bridges it rather than
      dropping to zero, and a small rim marker flags it. Exact values are in the point tooltips. All axes are display-only
      heuristics computed client-side, not calibrated confidence, and do not feed propagation,
      ranking or apply.

144.  **Views 2 and 3 follow the entity inspected in View 4.** Clicking a candidate's name in View 4
      inspects it without choosing, and Choose keeps it inspected. For the selected case only, the
      map outlines cases already linked to that entity with a violet ring. It puts a small violet
      dot on cases that merely list the entity among their cached candidates. A corner legend
      names the entity and the two marks, without counts. The marks never
      recolour a point, so they stay distinct from the machine-proposal halos and human
      authorization colours. Only plotted cases are marked, and the selected case is excluded. View 3
      marks related records already linked to it; at the user's request it shows no change-preview
      chip. Nothing is applied or
      authorized by either view; the highlight clears when another case is selected. This is a
      design hypothesis for judging consistency and plausible reach before approving scope, not a
      validated usability result.

145.  **View 5 draws the live backend's repair boundary in its own terms: an evidence field and
      decision threads.** This replaces the context-by-recommendation matrix, the boundary dial
      and Teach Next, which the user asked to remove for now. The four Teach Next page tests are
      skipped, not deleted. (Since 147 the live mechanism is HarmonyGNN + R1, and the field and
      threads read the binding gates from each result; what follows describes the design against
      the earlier conservative rule.) The live backend's conservative rule (clamped propagation,
      then the gates in `decision_config.yaml`; see 146) proposes Change only when three things
      hold: the strongest-path connection to a supporting example passes a gate (the one-sided gate,
      or include_connection once both kinds of example exist), supporting support dominates, and
      the neighbourhood agrees. Keep mirrors this. Every threshold drawn is read from the stored
      `parameters`; none is assumed.
      - _Evidence field._ The backend's witness search minimises −ln(edge weight), so
        −ln(connection) is the true graph path distance to the nearest supporting example or
        counterexample. With one kind of example the field is radial around that pole. Radius is
        the path distance on a square-root scale, with a small inner hole for the pole, and the
        labelled rings and the gate circle use the same mapping. Contexts are petals, occurrences
        spiral out from nearest to farthest within their petal, and only the angle is layout. With
        both kinds of example the field is bipolar: each occurrence keeps its distance to both
        poles, and above/below the axis only separates contexts, drawn as hulls. The two gate
        circles then overlap like a Venn diagram. The stored witness paths are drawn as the two
        evidence trees; edge width counts how many occurrences' strongest path uses that hop. The
        thin (1px) ring is the backend proposal (Change blue, Review neutral grey, Keep red, a
        validated diverging scale), split into support shares when both kinds of evidence
        conflict. Inside it, a curved bar shows the rule's third gate, neighbourhood agreement:
        the stored local consistency for the side the case leans to, with a tick at that side's
        stored gate (local_consistency or exclude_local_consistency). It is drawn in the theme's
        purple so it never reads as a proposal colour, and a missing value draws no bar. The core
        dot is the human decision: filled include/exclude/defer, hollow undecided, a square for a
        supporting example and a diamond for a counterexample. It replaces the shared hexagon,
        whose ✓ × Ⅱ symbols were illegible at this size. Hit areas are at most 12px and never overlap a neighbour's
        (Delaunay nearest-neighbour).
      - _Decision threads._ One long view in the right column. Every untaught occurrence is one
        thread falling through four stacked axes: its context, the quantity the binding gate tests
        (connection with one kind of example, supporting share of support with both), the machine
        proposal and the human decision. The evidence axis carries a density violin, a rug of exact
        values and the gate itself. Threads keep the machine colour. Conflicted Review threads in
        the two-sided state lean rose or sky by their support share (the share the field's split
        rings show), so conflict still reads as a direction. Axes run keep → change and threads are
        ordered to minimise crossings. Teaching examples get no thread. This replaced a
        parallel-sets Sankey and per-context gate histograms, which the user found too ordinary.
      - _Layout labels._ A context groups cells whose tables share the same columns, so each is
        labelled by that layout, not by the values in its rows. The label has a letter badge (the
        stable id shared with the threads' TABLE LAYOUT axis) and the layout in plain words: its
        real column names when a dataset has them, otherwise its width, e.g. "11-column tables".
        Under it sits a mini row, one box per column with the reviewed value's column filled in the
        group's colour, followed by the counts. Hover gives one real example row; clicking or
        pressing Enter on a label selects its group. Naming by row values was tried first and
        rejected: in MAmmoTab every group is the same kind of season-stats table, the club names
        overlapped across groups, and they implied a topical split that does not exist. The
        machine's gate ring is labelled "0.85 gate" in the ring grey; the caption states what it
        tests.
      - _Colour._ Layout petals and hulls, and their segments on the threads' layout axis, share
        one soft diverging pastel (rose ← cream → sky, in the interface's own palette) computed from
        the context's own outcomes: the share proposed Change or Keep, or the mean support share.
        Colour therefore encodes the lean, never an arbitrary identity, which also respects the
        three-hue limit for all-pairs forms. Gate interiors glow from the pole outward; in the
        bipolar field the two glows blend, so the overlap where both examples pull reads as a mixed
        zone.
      - _Updates._ While a new proposal is computed, the last result stays on screen, dimmed,
        marked busy and inert, with an "Updating boundary evidence…" chip. There is no flash to an
        empty panel, and nothing stale can be acted on; the hold is dropped as soon as no repair is
        chosen. When the result lands, occurrences glide (about 0.7s, eased) from where they are to
        their new place, and new ones bloom from the pole. Edges, petals and hulls follow the
        moving occurrences, poles and gate radii glide, threads morph point by point, new threads
        unroll downward, and axis segments slide. Reduced motion shows the result at once.
        Reference rings sit beneath the petals and are lighter than their fills; gate circles use
        the ring grey, identified by their bold label and inner glow.
        Hovering a thread draws its occurrence bolder in the field (a halo in its proposal colour and a
        heavier ring, on top), traces its evidence paths and strengthens the edges it touches. The
        circles those lines join (every hop to the teaching example, and the cases whose own path runs
        through it) stay undimmed with a fainter halo in the joining line's colour. Hovering a group
        segment only dims the rest.
        Brushing the field or the threads' evidence axis, or clicking a context, a gate, an axis
        segment or a thread, only selects. The field's selection card and the single-row action bar make explicit human
        decisions, and accepting machine proposals still goes through Approve Scope's preview. The
        "Why this proposal?" and "Research details" dropdowns were removed at the user's request.
        The reason and the witness explanation are in the field's hover card, and the teaching-example
        links in a one-line case strip. Earlier attempts in this session were rejected: an evidence
        plane of change support against keep support collapsed onto one edge before any
        counterexample existed, and context strips of net evidence read as uniform bars. This is a
        design hypothesis, not a validated usability result.

146.  **The interactive workspace does not run the evaluated system, and View 5 must say so.**
      (Superseded on 2026-09-29 by 147, which runs the evaluated mechanism live; the rule that
      View 5 names its source and never presents the corpus result stands.) The
      proposal endpoint (`backend/app/real_data/proposals.py`) runs the live backend's inference:
      discounted clamped propagation (`inference_config.yaml`, `operator: clamped`) followed by the
      conservative decision gates (`decision_config.yaml`, model `conservative-context-graph-v2`).
      HarmonyGNN, τ = 0.9 and the R1 authorization policy exist only in the offline evaluation
      package `reproduce/`; the backend has no PyTorch dependency. Decisions 134 and 137 therefore
      describe the evaluated offline system, not the deployed backend, and the headline corpus
      result (CEA F1 0.7570 → 0.7919, +2,969 net) is not produced by the
      workspace. View 5 visualizes the live inference and must not be presented as a visualization
      of HarmonyGNN's output or of that reported result. View 5's header now names its source from
      the inference's own `model_version` and `parameters.operator` (for example "Live backend ·
      clamped propagation"), with a tooltip disclaiming the offline evaluation. The README scopes
      the headline numbers to `reproduce/`, and the backbone and evaluation documents carry the
      same note. A paper figure that shows View 5 must caption it as the live clamped-propagation
      inference.

147.  **The live workspace runs HarmonyGNN + R1, the offline evaluation's mechanism.** At the user's
      request the proposal endpoint now uses HarmonyGNN prototype scoring with τ = 0.9 and the R1
      authorization policy instead of clamped propagation (`live_mechanism.yaml`:
      `mechanism: harmonygnn_r1`). (The same day, 148 replaced the NumPy port described here with
      the PyTorch checkpoint itself.) PyTorch stays out of the backend. `harmony_core.py` is a NumPy
      port of the frozen teacher encoder's inference pass. It loads weights exported by
      `reproduce/export_backend_weights.py` and refuses any file that fails its manifest SHA-256
      (checkpoint `d36dbc3c…`). `reproduce/check_backend_parity.py` compares it with the PyTorch
      reference on all 923 evaluation populations: zero Change mismatches, embeddings within
      3.4e-5, and the port's decisions re-score the corpus to exactly the recorded 3,185 repairs and
      net +2,969. The graph, the encoder input and every Change gate are the evaluated ones.
      HarmonyGNN embeds the whole population, and structured conditions mask only the gates, as
      before. Two behaviours were never evaluated and are marked as live-only extensions. Keep
      proposals reuse the live exclude gates on HarmonyGNN's support, because the corpus run only
      applied repairs. Counterexample-only teaching is scored as −cos to the counterexample
      prototype. If HarmonyGNN cannot run on a graph (missing weights, or a non-MiniLM semantic
      channel), the endpoint falls back to the conservative clamped path and records why in the
      result (`mechanism_fallback`), and View 5's header shows it. Teach Next previews re-run the
      same mechanism as the result they compare against. Results carry the binding gates for their
      teaching state (`parameters.gates`); View 5 reads them. The ring is still the connection
      gate, the threads' evidence axis is now the learned share against τ, and the agreement bar
      shows a gate tick only where R1 applies one (two-sided, 95%). View 5 now shows HarmonyGNN + R1
      proposals for the live session. The corpus result remains the offline protocol's (923
      sessions with an oracle reviewer), so View 5 is still not a visualization of it. Decision 138
      still applies: at corpus scale HarmonyGNN's accuracy equals poisson_hybrid's, and its
      advantage is fewer broken cells (85 against 104).

148.  **The live HarmonyGNN runs the evaluated PyTorch checkpoint itself.** At the user's request
      (2026-09-29) the NumPy port of 147 was replaced. The backend now depends on PyTorch
      (`torch>=2.14,<2.15`). 2.14.0 is the version that produced the published numbers, and
      installing it leaves the backend's NumPy untouched. `harmony_model.py` holds the module
      classes the checkpoint was trained with. It loads `harmony.pt` and `standardiser.pt`, copied
      byte for byte by `reproduce/export_backend_weights.py`. Each file is checked against its
      manifest SHA-256 and loaded with `weights_only` and a strict state dict. The teacher's forward
      pass and the prototype scoring then run in torch, exactly as `step3_evaluate.py` runs them.
      The R1 decision rule stays in NumPy/SciPy (`harmony_core.py`), as it is in the reference.
      `check_backend_parity.py` now reports embeddings and scores identical to the reference on all
      923 populations (maximum difference 0.0). There are zero Change mismatches, and the recorded
      3,185 repairs and net +2,969 are reproduced. Results name the framework
      (`parameters.backbone.framework`, for example "PyTorch 2.14.0"), which View 5's source tooltip
      shows. PyTorch loads on the first proposal, not at app start. If it is missing, the endpoint
      falls back visibly to the clamped path, as for any other HarmonyGNN failure. The exported
      `teacher.npz` is retired. The Dockerfile installs torch from PyTorch's CPU wheel index, so a
      Linux container does not pull the CUDA wheels.

149.  **View 5 opens on the selected case's current entity, as a preview.** The workspace now
      opens with View 5 already drawn. Once the region has loaded and its primary case is selected,
      the working boundary gets the correction that Keep in View 4 would create for that case: it
      keeps the current entity, and the case is the supporting example. This is a preview, not a
      decision:
      - It records no `entity_correction_selected` event, which the cost model counts as a
        reviewer action. Its proposal request and result events carry
        `metadata.opening_preview: true`.
      - It is not undoable, does not mark the draft Unsaved, and authorizes nothing.
      - The action bar and View 5 label it "Current entity (preview)".
        Choosing another entity (or NIL) in View 4 replaces it as a recorded choice, and undo returns
        to it. Keeping the previewed entity explicitly adopts it: the choice is recorded and saveable,
        and its proposal stays on screen. Re-choosing the decision already in effect no longer clears
        the proposal; before, that left View 5 waiting for a request that never ran. The preview
        applies only when no correction exists yet and the case has a current entity. A repair-ready
        case without one still shows the prompt. HarmonyGNN scores contextual similarity to the
        corrected cell, not to the target entity. The evidence field and threads are therefore the same
        for every entity chosen for one cell; the repair label, the meaning of the proposals and the
        consequences change.

150.  **View 4 compares the current link with one alternative on plain bars, led by a row check.**
      The half radial of 143 was removed after review by the advisor and a senior postdoc. It was
      hard to read, did not say which candidate to choose, and added another circular form to an
      interface that already has several. In MAmmoTab it was also uninformative: the J2 League
      candidates (the league and seven seasons) scored almost alike on name fit, and 0 on context,
      type and description. The candidate list is unchanged. The space below it is now a narrow,
      vertical bar chart with little text:
      - The current link is blue. It is compared with one pink alternative: the focused
        candidate, or else the alternative the row supports, else the best-ranked one the row does
        not contradict.
      - _Row check_ comes first. It asks whether the cell's own row, column and table mention what
        makes a candidate different: its distinguishing terms, those that not every candidate
        shares. Years count only in names, where they identify a season or edition. A year that
        differs from the row's year is a conflict ("2021 ≠ row 2001"). Neighbouring rows never
        count.
      - _Name match_ is the best trigram similarity of the cell text to the label or an alias.
      - _Retrieval_ is the stored linker score, or rank when no score is stored. It ranks
        candidates but does not establish correctness.
      - Each signal is a straight bar on one 0-1 scale, and the lower bar of the pair is lighter.
        A rug under the pink bar places every other cached candidate on the same scale.
      - One line states the decisive row evidence ("Row mentions “2018” → 2018 J2 League", or
        "Row says 2001 · no candidate has that year").
        Signals where no candidate has evidence are omitted, not listed. The context, type and
        description overlaps, and the median series, were dropped: the row check answers the same
        question directly. All signals are client-side heuristics that do not use gold labels, not
        calibrated confidence. They do not feed propagation, ranking or apply.

151.  **Decision threads default to a storyline with clustered rows; "Show all threads" compares.**
      At the advisor's request, after T-Foresight's Worker Flowline (Fig. 4-C2) and StoryFlow
      (Liu et al. 2013). A first version only bundled lines by category path. It looked like the
      free threads, because each axis had two to four categories and the evidence axis had one
      zone, so it was replaced. Every occurrence is still one line. Each of the four rows groups the
      lines into blocks:
      - Table layout, as before.
      - The gated value, clustered by natural breaks: optimal 1-D k-means with gates as hard
        breaks, so no cluster straddles a gate. The fewest clusters (at most three per zone) whose
        goodness of variance fit reaches 0.8 are used. Each cluster has at least 2 values and 8 %
        of its zone, and a spread under 3 % of the axis stays one cluster.
      - The machine proposal.
      - The human decision.
        Each block is a grey sleeve with a coloured top bar, a count and, for clusters, its value
        range. Ranges use the fewest decimals at which neighbouring clusters differ. A gate that
        falls between clusters is drawn as a dashed line; a gate with every cluster on one side is
        listed instead.

      Lines run straight inside blocks and curve only between rows. Occurrences that share a block
      on every row run as adjacent lines. Adjacent rows that group the lines identically merge into
      one tall sleeve, and a merged run keeps its fixed row's order. Proposal, decision and cluster
      rows keep their semantic order (clusters by value). Table layouts and line order are chosen
      by barycentre sweeps and adjacent swaps to minimise crossings. Every row, in both views, is
      justified across the same full width.

      Hovering a line highlights that occurrence alone; hovering a block highlights its group.
      Selections pass case ids in inference order. The continuous axis (violin, rug, ticks and
      brush) appears only under "Show all threads", which is the previous drawing unchanged. The
      layout is deterministic, uses path signatures and case ids rather than screen positions, and
      changes no proposal, decision or count.

152.  **One colour grammar: hue is the repair direction, the mark says who decided.** (Keep changed from red to green on 2026-10-06; see 162.) The advisor
      asked that positive examples, counterexamples, preserve, repair, machine suggestions and
      human decisions stop competing for colour. Blue had six meanings (machine Change
      `#2a78d6`, human Include `#176ca6`, supporting teaching `#0a84ff`, selection `#0284c7`,
      layout tint, evidence paths), View 6 used a teal for Repair, and red and amber split Keep
      and counterexample. `frontend/src/features/repair-boundary/semanticColors.ts` now holds the
      only definitions:
      - **Hue = direction**, on one diverging pair: blue = apply the correction, red = keep the
        current link, neutral = no direction.
      - **Channel = who.**
        - The machine proposal is an outline ring in the mid step (`#2a78d6` / `#e34948` /
          `#898781`).
        - The human decision is a solid fill in the dark step (Include `#1c5cab`, Exclude
          `#a93634`, Defer `#7d7c76`); undecided is hollow.
        - Areas use the pale steps.
      - **Teaching is shape only, in ink**: square = supporting example, diamond =
        counterexample.
      - **Other roles**:
        - Selection is ink.
        - The occurrence a decision thread points at is outlined with a bold ink ring
          (`#1f2937`, 2.2 px). It was orange, but orange and gold are too close for colour-blind
          viewers.
        - Evidence paths are a deep navy (`#1e3a8a`) from the interface's blue family, dark
          enough to stand apart from the pale blue petals and the faint reference rings. (Gold
          was tried earlier; the user preferred a darker blue matching the theme.)
        - Previewed changes are amber; neighbourhood agreement is violet.
      - **Action-bar icons keep their original colours, at the user's request**, so this
        grammar governs the data marks, not the controls.
      - **Validation**: the human set passes the dataviz palette validator (all pairs: normal
        vision ΔE ≥ 15, colour-blind ΔE ≥ 8). Defer was lightened from `#5f5e59` because it sat
        14.9 from Include. The neutral greys "fail" chroma by design.

      The **layout tint** is the same diverging scale, interpolated in Lab (pale Keep → grey
      midpoint → pale Change). The tint now has a **colour bar**.

      **Petals and evidence paths use clearly separate hues.** The user rejected a warm grey, a
      cream/teal/blue mix, and a blue/indigo/lilac family whose hues were too alike. Rings and
      backdrop keep their faint blue-lilac grey:
      - pale blue petals for Change;
      - **gold** for no lean (petal `#fbefc4`, lines and rings `#cca21e`). Machine "Review" uses
        the same gold, so a group and its threads always match across Views 5 and 6: blue ↔
        Change, gold ↔ Review, red ↔ Keep. Gold was the only hue family the palette validator
        kept apart from both blue and red (red-green colour-blind ΔE 11.3, normal vision 21.1).
        Rejected: stone (dull), pastel peach (too close to Keep red), teal (too close to Change
        blue to the eye), green (red-green confusion). Gold is lighter on white (2.3:1), so Review
        groups keep their text labels.
      - pale red for Keep;
      - navy evidence paths.

      **The centre glow stays.** At the user's request, the teaching example keeps its soft halo
      in its direction colour (blue for a supporting example, red for a counterexample), and the
      gate keeps its faint inner glow. A version without the glow was tried and rejected. The title depends on the mode:
      "Layout tint · share proposed Change", "… share proposed Keep" or "… mean support share".
      Each layout's letter marks its own lean on the bar. The bar sits top right beside the
      caption when the field is at least 640 px wide; otherwise it takes a third legend row.

      **Evidence paths** are gold, so they no longer pile up blue on blue petals. A hovered or
      traced occurrence's own paths keep their direction colour.

      **The field caption** ("Centre = supporting example … · Change needs connection ≥ …")
      moved behind an info icon at the top left to free the canvas. A visually hidden copy keeps
      it available to screen readers.

      **View 6** colours by outcome:
      - Repair (the link changes) is the Include blue.
      - Preserve (the link stays) is neutral. It holds included cells that already carry the
        target link as well as exclusions, so red would have made included cells read as
        excluded. Only the explicitly excluded slice of its bar is red.
      - Defer is the defer grey.
      - Not authorized is pale neutral with the abstention hatch.

      View 2's human-state marks use the same tokens. Its topic colours are categorical identity,
      a different job, and are unchanged.

153.  **Decision threads move to View 6 ("Repair Flow"), run left → right and end in the
      outcome; the evidence field takes all of View 5.** The Impact Flow Sankey mostly repeated
      the human-decision counts, and the field was cramped beside the threads (about 560 px).
      - **Layout.** View 5 is now the evidence field alone, with the selected case's details on
        one line beneath it. View 6 holds the threads, flowing left → right because the panel is
        wide and short (T-Foresight's C2 is also drawn rotated).
        - Stages: table layout → value clusters → machine proposal → human decision → outcome.
        - Each stage is a label band and a column; groups stack top → bottom, keep → change.
        - "Show all threads" still draws free threads over the continuous evidence axis, which
          now runs vertically, with a vertical brush.
      - **Outcome stage.** Built from the backend projection's own id lists, so it never re-derives
        consequences on the client:
        - link changes (`would_change`);
        - verified, the link already correct (`unchanged`);
        - excluded (`exceptions`);
        - deferred;
        - not authorized (`unreviewed`).

        It appears only once scope is authorized.

      - **Impact strip.** Gold-free facts, each count selectable:
        - the five outcome counts and the machine-unresolved count;
        - the **annotation diff**, each changing link grouped by its current entity ("2018 J2
          League → J2 League ×1");
        - **link consistency**: distinct entities the mention links to, before → after;
        - **verified coverage** of the mention and the corpus, from
          `trusted_coverage_current/projected` and `trusted_coverage_corpus_current/projected`.

        The strip carries the story that a repair verifies as well as changes. For J2 League
        after Approve Scope: 1 change, 44 verified, mention coverage 0 → 45 (69%), corpus
        11 → 56.

      - **Linked views.** Thread highlight and field hover are lifted to the editor page.
        Hovering a thread outlines its cell in the field; hovering a cell focuses its thread.
        Both views use the same layout groups, computed once.
      - **Projection check.** The J2 League diff reads "links 4 → 3", which suggested the
        projection was stale. It is not.
        - The two NIL cells and the Q3805121 cell are absent from the diff because the machine
          abstained on them: learned share 0.985–0.997 but connection 0.70 / 0.80 / 0.765, below
          the 0.85 gate. Approve Scope therefore never included them.
        - The correctly linked "2018 J2 League" cell passes at 0.942.
        - A hypothesis, not verified: the graph includes the current prediction and candidates
          as inputs, so a wrong current link may itself weaken the connection, and the cells
          most in need of repair are reached least. The consistency readout makes this visible,
          and the reviewer must teach or include those cells.

154.  **An evidence matrix beside the field showed why each occurrence is inside or outside the
      gate, and it surfaced a propagation blind spot.** _Superseded for the interface: the user
      removed the matrix from View 5; the field again takes the full view. The finding below
      stands._ A narrow vertical strip (about 240 px)
      sits to the right of the radial field in View 5. It is modelled on dot-matrix references the
      user supplied.
      - **Rows:** one per untaught occurrence, grouped under the field's layout badges. Within a
        layout, rows are sorted by connection, strongest first.
      - **Columns:**
        - the five similarity channels (semantic, schema, candidate, prediction, lexical) of the
          first edge on the occurrence's strongest path to the teaching example, as gold dots
          whose area is the similarity (gold is the evidence-path colour);
        - the gates the machine applies, each against its stored threshold: solid when it
          passes, hollow when it fails;
        - the current link: grey when it is already the target, amber when it differs, hollow
          amber when NIL (NIL is stored as entity id "NIL");
        - the state glyph: machine ring, human core.
      - **Linking.** Hovering a row is the same as hovering that cell elsewhere: the orange
        outline and trace in the field, and its thread in View 6.
      - **Height.** Rows shrink to fit the panel (3–13 px), row labels appear only when rows are
        tall enough, and the strip scrolls past that.

      **The finding.** The channel values are first-edge only and the result is from one mention;
      it is a hypothesis to test in the offline evaluation. For J2 League, the four occurrences
      whose current link is not J2 League match the example on every channel except
      **prediction**:

      | Cells                   | Prediction similarity | Connection | Hops |
      | ----------------------- | --------------------- | ---------- | ---- |
      | Correctly linked (mean) | 1.00                  | 0.87       | —    |
      | 2018 J2 League          | 0.50                  | 0.94       | 2    |
      | Q3805121                | 0.50                  | 0.77       | 3    |
      | NIL                     | 0.00                  | 0.80       | 3    |
      | NIL                     | 0.00                  | 0.70       | 3    |

      Because the graph includes the current prediction as a channel, a wrong link itself
      lowers connection, so the occurrences most in need of repair are the least reachable by
      propagation and fall to human review. The matrix makes this visible: their prediction dots
      are empty and their connection dots hollow.

155.  **View 4 compares evidence on a dot plot of every candidate.** At the user's request, the
      two-candidate bars of decision 150 became a dot matrix in the same "Compare evidence" space,
      after the dot-matrix references the user supplied.
      - **Rows:** every cached candidate, in rank order. Clicking a row inspects that candidate,
        as clicking its name does.
      - **Columns:**
        - the row check (✓ match · ✗ contradicts the row · – nothing to check);
        - name match;
        - the stored retrieval score, or rank when no score is stored.
      - **Dots:** area is the value, against a faint full-size ring.
      - **Roles and colours (unchanged):** the current link is blue and the candidate it is
        compared with is pink (the focused candidate, else the best alternative of decision 150),
        each with its value beside the dot; the rest are grey.
      - **Summary line:** the decisive row-check sentence stays above the plot.

      For J2 League this shows at a glance that every season candidate contradicts the row's 2001
      and the current link leads both signals. Signals remain label-blind heuristics, not
      calibrated confidence.

156.  **View 4 is one ranked evidence table with a season-vs-row timeline.** The user observed that
      View 4 listed every candidate twice: as Keep/Choose rows, then again in the "Compare evidence"
      dot plot of decision 155. Five designs were mocked up in the live interface. The user chose a
      hybrid of a LineUp-style ranked table (Gratzl et al. 2013) and a LifeLines-style time axis
      (Plaisant et al. 1996).
      - **Rows.** Each candidate appears once, in rank order, and the rows fill the panel's
        height. Clicking a name inspects it; its tooltip is unchanged. Keep / Choose sit in the
        candidate's own row.
      - **Under each name:** the row check written out ("✗ 2021 ≠ row 2001", "✓ row mentions
        …"), else "current link" or the description.
      - **Timeline column.** Shown only when at least two candidates carry a year:
        - each candidate is a dot at its year on a shared axis;
        - a candidate without a year spans the axis as a band;
        - the row's year is a red dashed line through every row, labelled "row 2001".

        For J2 League this shows that no season sits at 2001 while the league spans it, which
        is the evidence that would have prevented propagating "2016 J2 League" to every
        season.

      - **"Signals" column:** name match and stored score (or rank) as micro bars.
      - **Colours** keep decision 150's roles: current blue, compared pink (focused, else best
        alternative), the rest grey. The decisive row-check sentence stays on top.

      The two-candidate bars and the dot plot are removed. The non-compact layout is unchanged.
      All signals remain label-blind heuristics, not calibrated confidence.

157.  **View 4's evidence is one consistent ledger for every entity.** The user asked that View 4
      show the same evidence, visually strong, for every candidate. The timeline of decision 156
      helped only candidates told apart by year. Each candidate now carries an **evidence
      ledger**: a diverging bar on a shared axis (after ValueCharts, Carenini & Loyd 2004), drawn
      full-width under its name.
      - **Right of the axis: evidence for.** Four stacked segments in a fixed order and fixed
        shades of one hue:
        1.  name match;
        2.  context fit (the candidate's description and types against the row and table);
        3.  **other cells**: the share of this mention's cells under review that already link to
            the candidate, new and label-blind ("61 of 65 cells link here");
        4.  the linker's stored score, or rank when none is stored.
      - **Left of the axis: evidence against.** A red block when the cell's own row contradicts
        what makes the candidate distinct. A year conflict and a word conflict read the same
        way; the reason is written under the name ("✗ 2021 ≠ row 2001").
      - **The net** is a black tick. Rows keep rank order, so the list still matches the linker.
        Names, reasons and descriptions wrap within the panel.
      - **The timeline column is removed.** A season contradiction now shows as the same red
        "against" block as any other contradiction.

      **Caveat on consensus.** The share of other cells is evidence of consistency, not
      correctness: a majority can be wrong. It is one segment among four, never the decision.
      All signals remain label-blind heuristics, not calibrated confidence.

158.  **The MammoTab queue orders by likely propagation gain, not by spread.** (Reverted on 2026-10-06 by 159.) Phase 47 attributes
      most of its net corrections to one-sided populations, where GRASP repeats one wrong link.
      The original View 1 weights favored recurrence and table spread. The new MammoTab weights
      put 0.40 each on prediction disagreement and the stored label-free risk score. The other
      weights are candidate ambiguity 0.10, recurrence 0.05 and candidate coverage gap 0.05;
      source tables and contextual diversity get 0. The curated cap rises from six to nine per
      review type (superseding decision 140's six), so that about 18 `repair_ready` tasks remain
      visible.
      - **Evidence.** Phase 51 replays the Phase 50 held-out tasks with readiness filtering:
        - at 20 judgments, net rises from 24 to 38 with no harm;
        - on the live shortlist's held-out tasks, net rises from 21 (9 tasks) to 58 (12 tasks).

        All outcomes come from the oracle-reviewer simulator (decision 120), so they compare
        orderings; they do not measure human repair.
      - **What stays the same.**
        - The score remains a transparent, label-blind weighted sum over the displayed components,
          used for ordering, not calibrated confidence.
        - ToughTables and BioDivTab keep the original weights, since there is no outcome evidence
          for them.
        - Each case's stored `risk_priority` keeps the original weighting. Stable annotation
          records must not change content when only the queue order changes.
        - Review situations, Explore, previews and approval are unchanged.
      - **Not addressed.** Errors GRASP repeats consistently, without disagreeing with itself,
        still rank low; surfacing them needs another signal.
      - **Rebuild.** `REVIEW_REGION_SEMANTICS_VERSION` moves to `cea-review-tasks-v7`, so the
        shortlist rebuilds under new region IDs. Bookmarks to v6 regions no longer resolve to the
        new queue.
      - **Reproduce.** See
        [`docs/benchmarks/phase51-gain-weights/`](benchmarks/phase51-gain-weights/README.md).

159. **View 1 returns to the original MammoTab ordering.** At the user's request, decision 158 is
     reverted. MammoTab again uses the shared original weights (recurrence and source tables 0.20
     each, existing risk 0.05) and six tasks per review type. `REVIEW_REGION_SEMANTICS_VERSION`
     returns to `cea-review-tasks-v6`, so the previous shortlist and its region ids resolve again,
     together with bookmarks and saved boundaries that point to them. The Phase 51 benchmark stays
     in `docs/benchmarks/phase51-gain-weights/` for reference. On held-out tasks, at the same cap,
     the gain weights scored more simulated net, but a smaller share of their shortlisted tasks
     yielded any repair. A label-blind "GRASP contradicted by the table" count on each queue card
     was tried the same day and removed at the user's request because it looked out of place.

160. **View 1's third column shows spread instead of NIL/gap status, and every card looks the same.**
     The Status column (NIL, absent prediction and no-cache tracks) was almost binary. Across the
     curated MammoTab queue it was near 0 for all 12 Conflict and Ambiguous tasks and near 100%
     for the 5 Missing tasks, so it repeated the review type. In ToughTables and BioDivTab it was
     100% for every task. It is replaced by *Spread*:
     - the number of source tables, as a bar on a square-root scale shared across the queue;
     - the number of distinct table layouts (context groups), as up to seven squares.

     These vary widely (1-41 tables, 2-7 layouts) and describe how broad the repair boundary will
     be. The column sorts by tables ("Most tables"). The NIL and gap counts remain in Inspect
     evidence. The frame that highlighted a different column per review type is gone, so the three
     columns look the same on every card; the type is named on the title line instead. The legend
     keeps its three one-line keys, and the "Scales & reading guide" section was removed.

161. **View 5 is pared down to the controls that matter, explains a case with a gate chart, and
     fits and zooms its field.**
     - *Header and labels.* View 4 is renamed "Entity Evidence Ledger". The "Live backend ·
       HarmonyGNN + R1" chip is shown only when the backend fell back to another mechanism, so
       a source other than the evaluated one is still flagged (146); the normal source is named
       in the info hint. The repair line above the field is kept for screen readers only. The
       clickable Change/Review/Keep counts key the ring colours, so those three entries left the
       bottom legend.
     - *Hover card.* The five lines of prose and witness explanation became one bar per gate the
       machine applies (connection, learned share, neighbourhood agreement). Each bar is on a 0-1
       track with a tick at its gate, full colour when it passes and pale when it fails. Under
       them, the machine proposal and the human decision are shown as two chips.
     - *Controls.* Kept: Approve Scope; Include, Exclude and Reset for the selection; supporting
       and counterexample teaching (clicking an active one again removes the role). Removed:
       Defer, which added nothing over undecided; the separate "remove teaching role"; advisory
       natural-language feedback, which the model never reads; structured conditions, which are
       real but advanced and almost unused (the backend still accepts them); the manual refresh
       (proposals refresh after every change, and a retry appears only on error);
       per-suggestion accept and dismiss, and accept-selected or accept-in-pattern, which
       duplicated Include, Exclude and Approve Scope; and the duplicate count diamonds. Added:
       *Next to review*. It steps through the undecided, untaught Review cases nearest the Change
       gate first, the most informative ones to inspect or teach, and selects each in every view.
     - *Fit.* After the collision pass, the layout shrinks toward its centre whenever any glyph
       (with its ring and selection halo) would cross the frame. Rings, gates and petals scale
       with it, so readings stay exact. Transitions only interpolate between fitted layouts, so
       no frame of an animation cuts a circle off (measured live: 0 px overflow throughout the
       one-sided to two-sided transition). The two-sided field also fits both gate circles whole
       (it used to fit only the occurrences and clip the gates at the frame); measured live, both
       stay inside the plot at every sample of the transition.
     - *Zoom.* No controls: wheel or pinch zooms at the cursor (1-6x), and double-clicking empty
       space resets. Occurrence glyphs magnify with the zoom, so their rings, agreement arcs and
       cores become readable (counter-scaling them was tried first and made them look tiny).
       Layout labels keep their screen size and strokes do not thicken. Brushing, clicks and the
       selection card work in zoomed coordinates.

162. **Keep is green, the petal legend names both ends, and the case strip is one short line.**
     Keeping a correct link is a good outcome, so red, which reads as an error, no longer
     marks Keep. The Keep family in `semanticColors.ts` is now green: machine ring `#1f6f3a`,
     human core `#14532d`, petals `#a9d6b4`. It changes everywhere Keep appears (rings, human
     cores, petals, threads and View 6's Preserve). Contrast was checked by simulating protan,
     deutan and tritan vision (OKLab ΔE×100):
     - machine green: 24/24/23/12 against Change blue and 28/21/28/31 against Review gold
       (normal/protan/deutan/tritan). The old red reached only 11 against gold for deutan.
     - pale green: 10/9/9/6 against pale blue, about as separable as the old pale red (8/7/6/10);
       petals also carry letter badges.
     The petal legend now names both ends. With only supporting examples a cell is proposed
     Change or left for Review, so the scale is Review → Change (Review → Keep with only
     counterexamples); with both it stays Keep ↔ Change. The selected-case strip under the
     field was cut to the cell and row, the machine word, the human decision and a short link to
     the teaching example. The table id, the path explanation and the reason moved into hover
     text, and the inspection-only and no-map-point notes became short tags. The gate circles
     are outlined in their direction's outline step (Change blue, Keep green) instead of grey,
     so each gate reads as the zone it guards.

163. **Views 3, 5 and 6 say what a cell is, where it comes from and what a Change would do.**
     View 3 is split into two labelled sections, "This table" (the selected row and its neighbours,
     labelled by row number) and "Same mention in other tables", where each row is labelled by its
     own table and row instead of its linked entity's name, so related rows are no longer read as
     rows of the selected table; the linked entity moved into the row's hover text. View 5's header
     splits the Change proposals into "would relink N · would verify M" by comparing each cell's
     current link with the correction's target (Wikidata URI and bare ID compare equal), so a
     reviewer sees before approving that most Change proposals confirm an existing link. View 6
     counts "cells", the term View 1 uses, instead of "occurrences".
164. **View 2 no longer shows View 5's machine proposal, and View 1 no longer shows layouts.** At the
     user's request View 2 starts as a pure context map: the ring that drew each cell's machine
     proposal (and its legend) is removed, and a proposal no longer raises a dot's opacity. Marks
     that follow the reviewer's own actions stay: the entity ring after inspecting an entity in
     View 4, and the teaching ring and decided-state colours after acting in View 5. View 1's
     Spread column shows source tables only. Its layout count came from the backend's provisional
     patterns, a different grouping from View 5's layout petals (J1 League: 2 vs 4), and a number
     that disagrees with View 5 was judged worse than none; the spread sort uses tables alone.
165. **View 4 opens every cell on its own link and compares only what the reviewer clicks.** Selecting
     a cell anywhere (View 5, the map, the table) used to keep the previous cell's focused candidate,
     and the ledger always paired the current link with an automatically chosen "best alternative"
     in pink. Reviewers read that pink row as the system's suggestion for the cell they had clicked.
     Focus and choice are now scoped to the cell they were made on, a newly selected cell shows only
     its own link (blue), and a candidate is compared in pink only after the reviewer clicks it.
     The "row says / row mentions" line is unchanged: it states a fact about the row, not a choice.
     The focused candidate row (a newly selected cell's own link, or a name the reviewer clicked)
     takes View 5's selection colour as a 1px outline with a stronger tint, so arriving from a View 5
     node and clicking in View 4 look the same; the row scrolls into view and the legend names it.
     A cell whose link is not among the candidates (NIL, or an entity the cached search never
     returned, such as J2 League's Q3805121) gets an outlined "Current link" row above the list, so
     selecting any cell in View 5 outlines that cell's own link.
166. **View 1 shows one line of Wikidata description under each mention.** (View 4 briefly showed
     each candidate's description too; it was removed at the user's request and later restored,
     wrapped instead of truncated, so near-identical names such as American Broadcasting Company
     and Australian Broadcasting Corporation read apart without hovering.)
     Under each mention View 1 shows one line with the Wikidata description of the
     entity most of its cells link to (no line when none is cached). It describes the majority
     link only; it does not say which link is correct.
167. **View 3 shows the selected row with up to two rows above and two below from its own table.**
     Real-data cases now store a five-row window (`NEIGHBOR_ROW_SPAN = 2`, clipped at table edges
     and contiguous) for MAmmoTab25, Tough Tables and BioDivTab, and View 3 lists them in source
     order labelled "above" / "below". Stored cases keep their stable IDs and payloads: because the
     window is display context re-read from the immutable source table, region creation widens a
     stored case's window in place when that is the only difference, and any other difference is
     still a conflict. `python -m app.cli refresh-row-context` widens already stored cases once.
168. **View 5's header counts only Change and Review.** The "Keep current" count is removed at the
     user's request; its count was usually 0 and Keep is the default when nothing changes. Keep
     proposals still appear in the evidence field (green rings) and in View 6's threads, and the
     screen-reader summary still reports all three counts.
169. **A link outside the cached candidates can be kept in View 4.** The outlined "Current link" row
     (decision 165) gains a Keep button, so a reviewer can confirm a link the cached Wikidata search
     never returned (e.g. "Los Angeles" → Los Angeles Angels in an MLB division table) and anchor a
     boundary on it. NIL is still confirmed with Assign NIL. Keeping records the same explicit
     correction as keeping a listed candidate; nothing is applied.
170. **Links stored as bare IDs are shown with their Wikidata name and description.** GRASP's
     published predictions name 25,428 cells (11,660 entities) only by ID, and entities outside the
     cached search have no stored name, so reviewers saw "Wikidata Q743309" and could not judge it.
     `python -m app.cli refresh-entity-labels` fetches English labels and descriptions once, in
     batches through Wikidata's `wbgetentities` (User-Agent with a public contact link, overridable
     by `VISREVAMP_WIKIDATA_USER_AGENT`), into `backend/data/entity-labels.json` (11,555 found; the
     rest are deleted or merged items and keep their ID). Stored links are filled in when cases and
     queue evidence are served; real labels are never replaced, and rendering never contacts
     Wikidata. In View 4 a current link the cached search never returned becomes a full ledger row
     after the search results (empty retrieval bar), with its description and the tag "linker's
     choice, not in search results", so it is judged on the same evidence and kept with the same
     Keep button. Supersedes the outlined "Current link" box of decisions 165/169 except for NIL.
171. **View 4 states what the other cells in the same table column are linked to.** The ledger's
     signals are lexical and mention-wide, so in a table where one text names different entities in
     different columns (an MLB standings row naming the Angels in AL West and the Dodgers in NL West)
     they favour the mention-wide majority (the city). One line, "Same column of this table (colN,
     k other cells): A 3 · B 1", counts the current links of the mention's other cells in the same
     table and column, with the selected cell's own link in the current-link blue. It is computed
     from loaded cases only, makes no recommendation, and is hidden when the cell is alone in its
     column.
172. **View 5 marks cells whose link differs from most of their table column.** A small purple dot
     (View 1's link-assignment purple) sits on any circle whose current link differs from the link
     held by at least 60% (and two or more) of the mention's cells in the same table column, given at
     least three such cells; the hover card names both links ("Linked to Los Angeles; its column:
     Los Angeles Dodgers 12 of 13"). It is computed from observed links only, never changes a
     proposal, and lets a reviewer find candidate errors in View 5 without opening every cell. View
     2's hover now also reads the served case's (named) link instead of the map point's stored copy.
173. **Counts add up on screen.** View 1's Assigned ribbon adds a dashed final ribbon for cells
     with no link (NIL or no prediction) and its caption reads "3 entities · 2 NIL", so ribbons
     cover every cell instead of only linked ones (J2 League: 61 + 1 + 1 + 2 NIL = 65). In View 5,
     "would relink N" and "would verify M" are buttons that select exactly those cells. The
     acceptance dialog states what the click adds and the total after it ("Accept the machine's 63
     Change proposals? You already included 2 yourself. After this, 65 of 65 cells are included.")
     instead of "Accept 63 includes", which read as if two reviewed cells had been dropped.
174. **View 1's second column says what it counts: "Candidates · Wikidata search".** "Cached" named
     the storage, not the meaning. The column shows how many entities a Wikidata search for the
     mention's text found ("8+ found"), split into those the annotator linked ("linked") and those
     it did not use ("unused"); the legend, hover text and Explore filter use the same words.
175. **Plainer words in Views 1, 4, 5 and 6 (labels only; no encoding changes).** View 1: "Assigned ·
     cell share" → "Linked to · share of cells", "Spread · source tables" → "Tables · where it
     appears" (header and legend). View 4: the ledger's "linker" segment → "search rank" (for
     MAmmoTab it is the Wikidata search position, GRASP has no scores); "no candidate has that year"
     → "no candidate named for that year"; legend "Outline = the selected cell's link · Pink =
     compared"; "Assign NIL" → "No matching entity (NIL)". View 5: "would relink / would verify" →
     "will change / already correct". View 6: the threads' "HarmonyGNN learned share" column →
     "Model similarity score"; "verified" → "already correct"; the "machine-unresolved" count is
     removed (it repeated View 5's Review count); "verified here a → b" → "checked by you: a → b"; the
     corpus-wide coverage count is removed as expert detail.
176. **View 5's purple dots are labelled "suspected error".** The legend reads "suspected error (link
     differs from its table column)" and the hover card "Suspected error: linked to X, but its column
     is mostly Y (n of m)". "Suspected" is deliberate: a column majority is evidence, not proof (the
     majority itself can be wrong), and a whole table that is consistently mislinked shows no dot.
     Dots now mark every suspected error: when a cell's table column holds fewer than three cells
     of the mention (too few to judge, e.g. 1 vs 1), its table family (the View 5 petal) is the
     group instead, and the hover names which group was used. A dot is solid while the cell is
     undecided and hollow once the reviewer has included or excluded it; the legend counts
     "handled (h of n)". J2 League shows all 4 errors (2 by column, 2 by family); ABC's football club
     and Los Angeles's city cells are not flagged.
177. **Threshold sensitivity supports the frozen one-sided gates; nothing is retuned.** A post-hoc
     sweep (`reproduce/sensitivity_thresholds.py`, `docs/benchmarks/threshold-sensitivity/`) over
     the 550 one-sided populations reproduces the frozen point exactly and shows: the connection
     gate 0.85 sits at the knee of the fix/break curve (0.80 gives +51 net for +26 broken; below
     0.80 each step breaks more than it fixes; 0.90 gives up 256 fixes to avoid 17 breaks), chosen
     on the conservative side because a broken link corrupts correct data silently. τ = 0.9 is
     nearly inert at that gate (net within ±1 for τ ≤ 0.95) but cuts breakage by a quarter when the
     gate is loose (0.60: 290 → 220 broken). τ = 0.95 is equally defensible; the frozen values stand
     because they were selected on development before held-out was opened.
178. **"Share" is called "Model similarity score" everywhere it is shown.** View 5's hover card and
     caption now use the same name as View 6's threads column (decision 175); hover labels wrap
     instead of truncating.
179. **View 6 drops "Research details"; View 1 drops "Inspect evidence".** The collapsed panels
     (boundary evidence, optional verification calls, population; the per-task issue explanation and
     evidence breakdown) repeated what the views already encode and added text for first-time users.
     The underlying data is unchanged and still returned by the API; no decision or propagation
     behaviour changed.
180. **"Not authorized" is shown as "Not decided yet".** View 6's count of population cells with no
     explicit human decision (typically the machine's Review cells left after Approve Scope) is
     labelled "Not decided yet" in the metric strip and "Not decided yet · no change" in the threads,
     so it is not read as a permission error. The count and its computation are unchanged.
181. **View 6's strip states the final outcome first and lists only what occurs.** Line 1 is a plain
     sentence ("If applied: all 65 cells link to J2 League", or "N cells change to …") with "Checked
     by you N of M"; line 2 lists only non-zero outcomes (Will change, Already correct, Excluded,
     Deferred, Not decided yet), each with a hover explanation, then the link changes. The
     distinct-link count and the before → after checked count are dropped: the sentence carries the
     first and the second was always 0 before applying. The strip keeps its two-line height so the
     decision threads keep theirs. Counts and their computation are unchanged.
182. **View 6's Outcome stage eases in and out.** When the first explicit decision makes the
     projection available, the four existing stages glide to their five-stage positions while the
     Outcome stage grows out of the Human decision column and fades in; each thread extends from
     its last stage instead of being redrawn. Removing the stage reverses this, holding the last
     outcome until it has slid back. Layout is still computed once on the final geometry; only the
     drawing is interpolated (700 ms, reduced-motion users see the final state immediately).
183. **View 6's link changes open from a "See changes" button.** The strip's second line no longer
     lists the old → new links inline (it truncated after three); a small swap-icon button opens a
     popup that lists every change as a bullet ("2003 J. League Division 2 → J2 League ×1"). The
     button appears only when at least one link would change.
184. **Column headers stay anonymous (colN), as the annotator saw them.** The full MammoTab copy
     keeps the original Wikipedia headers (e.g. SDQMMGHJ: Year · AL East · … · NL West), and showing
     them in View 3/4 was tried, but the SemTab 2025 subset hides them and GRASP linked the cells
     without them. The reviewer sees the same table the annotator saw, so a correction is judged on
     the evidence that produced the error; headers are not shown anywhere in the interface.
185. **BioDivTab CEA coordinates are translated at benchmark ingestion, with benchmark labels kept
     private.** Official BioDivTab targets use `(table, row, column)` and its ground truth uses
     `(table, column, row)`; row zero in the target file is the CSV header. The BioDivTab manifest
     declares the coordinate order and a minus-one offset into stored data rows, and filters ground
     truth to official targets. Header-cell CEA targets are excluded because the current semantic
     store represents headers as column metadata, not cell rows. Refreshing references replaces only
     private evaluation labels for existing tables; it leaves annotations, model runs, and MAmmoTab
     data untouched. Report coverage over eligible data-cell targets, never as the full official CEA
     benchmark. Genuine BioDivTab headers may support future primary reviewer workflows; the MAmmoTab
     header-hiding comparison in decision 184 remains specific to that benchmark, rather than a
     requirement for all datasets. Neither benchmark gold nor a model's stated confidence is exposed
     as ordinary reviewer evidence.
186. **The coordinated workspace retains the original analytical views and separates proposal
     preview from authorization.** The opportunity queue and context map share the left rail;
     the existing graph-based boundary teaching view is the largest panel; source table and
     entity evidence remain linked on the right. The repair-flow visualization and source-cell
     before/after detail share the bottom row. Selecting a consequence cell updates the same
     case selection used by the map, graph, and inspector. Before a human authorizes any case,
     the bottom detail may compute a hypothetical outcome for the machine-proposed set through
     the existing consequence API, visibly labelled as unapproved. Once the reviewer makes
     explicit membership decisions, it shows the reviewed scope. Neither preview saves a
     boundary or applies a repair. The compact context map can expand in place; visual grouping
     and panel placement do not change propagation inference or evaluation data.
187. **The three-area repair workspace supersedes the seven-panel arrangement in decision 186.**
     Opportunity, Source, and Repair remain simultaneously accessible. Opportunity uses an
     authentic-header × current-entity matrix for the selected population and a corpus queue
     that also exposes isolated cases. Source shares one selected case across the real table,
     current link, candidate entities, graph marks, and consequence rows. Repair retains the
     original graph and explicit teaching, scope, membership, preview, and authorization actions;
     the Sankey and hexmap are no longer in the primary workspace. Expanding an area changes
     layout only. For a population with at least two genuine target headers, graph petals use
     those headers as display groups; metadata-poor populations retain exact-schema petals.
     This does not change graph edges, HarmonyGNN inference, thresholds, or the predicted set.
     Choosing an intended entity now leaves teaching examples empty; a supporting example must
     be marked explicitly, and neither action grants authorization. This removes the earlier
     automatic seed that made the human contribution difficult to distinguish.
     Source-verified Wikidata identity may override an inconsistent model-supplied display name;
     the original label remains in annotation provenance. The frozen Actinobacteria pass is a
     development scenario, not a transfer or accuracy result: the normal runtime currently
     yields 21 proposed cells from one support versus 22 in the offline pilot, while two
     supports and explicit phylum scope yield 26 proposed phylum cells and 26 unresolved class
     cells in both. Do not treat a header scope rule as proof that example teaching alone works.
188. **Restore and protect View 5's original layout petals.** Decision 187's target-header
     display grouping changed the placement of every occurrence in the verified BioDivTab
     Actinobacteria field, even though it left the 26 proposed / 26 unresolved inference unchanged.
     View 5 again groups header-rich cases by their ordered genuine source headers and target
     column, and headerless cases by source-table width and target column, including cells from
     different tables with the same layout. Cases with no layout data use their source table.
     This follows the archived design note and screenshot, where one 10-column petal spans six
     tables. Its radial geometry,
     distance and gate rings, colored regions, witness paths, graph glyphs, hover, selection, and
     teaching interactions stay in the surviving EvidenceField implementation. This is a display
     restoration, not a claim that exact schemas are semantically ideal or that they affect repair
     inference. No original Git revision for this project is available in the local repository;
     archived screenshots and the design notes are the recoverable baseline. Keep View 5
     protected while redesigning surrounding views. The controlled before/after trace and images
     are in `docs/research-log/view5-restoration/`.
189. **Recovered MAmmoTab source headers are a verified presentation condition only.** The
     four-view workspace presents opportunities, original source rows, entity choices, and the
     protected radial repair field from left to right; consequences stay beneath the field. For
     MAmmoTab, the region response may enrich a stored SemTab case with descriptive headers from
     the full source DuckDB only when table ID, source row indexes, column width, and at least 80%
     of nonempty cell values align. Each displayed column must independently match at least 80%
     of comparable values; a weaker or missing column is labelled header unavailable. The response
     carries the original `colN` values and verification fractions as provenance. Stored cases,
     model inputs, propagation decisions, and the published headerless evaluation remain unchanged.
     A source-header scope option displays the recovered name but sends the stored benchmark
     column key to propagation; if several source names share that key, the control lists all of
     them rather than implying a semantic filter the backend cannot express.
     BioDivTab and Tough Tables continue using their own authentic imported headers. Candidate
     link frequencies are counts, not calibrated confidence. Optional Ask AI remains disabled
     until a source-grounded explanation service exists.
190. **Stack the source and diagnosis views without changing repair semantics.** The reviewer
     workspace uses three columns: opportunity discovery at left, the source table above entity
     diagnosis in the middle, and the protected original radial boundary view at right. A
     compact impact strip directly beneath the radial view expands to source-level before/after
     rows, while opportunity and source inspection retain their full height. This changes
     presentation and attention order only; graph geometry, propagation inputs, teaching,
     explicit membership, authorization, and evaluation conditions remain unchanged. The
     contextual AI entry lists possible questions but issues no request because the offline
     agent pilot is not a runtime explanation service. A future service must use only selected
     source cells, verified metadata, entity evidence, graph explanations, and the current
     boundary version, and must label unsupported inferences and never mutate scope or apply.
191. **The seed's explicit correction is again its initial supporting example; View 1 and impact
     are compact encodings; consequences open as an overlay.** This supersedes the teaching
     clause of decision 187. When the reviewer explicitly chooses an intended entity (replace,
     Keep or NIL) for the selected cell in View 3, the page records that cell, and only that cell,
     in `positive_example_ids`, the same teaching state the backend proposal consumes. The radial
     proposal is therefore recomputed from one supporting example, and the seed carries a dashed
     "seed" ring so its teaching role stays distinguishable from examples the reviewer marks later.
     The untouched opening preview of the current entity is not a choice and teaches nothing.
     Teaching still authorizes nothing: include, exclude and defer remain separate explicit actions.
     Re-choosing the correction already in effect is idempotent and leaves teaching (including a
     seed the reviewer deliberately unmarked), membership and the proposal unchanged. Choosing a
     different entity or a different seed defines a new correction, so decisions made for the
     previous correction reset as before; the reset is announced and undo restores them. Saved
     versions and provenance are unchanged. A source-header scope that would exclude a teaching
     example is shown but not selectable, because the backend rejects that contradiction.
     View 1's matrix shows cell counts by sequential shade (one slate hue, sqrt scale, exact values
     on hover), with marginal row and column totals. Placeholder headers are grouped by column
     position and set in italics. Links that do not fit the measured width fold into one "other"
     column, and "All links" scrolls instead. Clicking a cell, row or column filters the coordinated
     views to exactly those source cells. The opportunity list encodes population size by log bar
     length, and link composition by role: majority, two minority hues outside the
     Change/Review/Keep hues, an "other links" tail, and hatched NIL. The impact strip is one
     stacked bar over the backend projection's five disjoint outcomes, with the projected
     population as denominator. Opening the before/after drawer overlays the radial view instead
     of resizing it, so its geometry, zoom, pan and selection are unchanged, and no inference is
     requested. Presentation changes do not alter graph edges, inference, thresholds or evaluation.
192. **View 1 shows the live hypothesis; source views fit their content; impact reports deltas.**
     View 2 takes the height its rows need (at most 62%) and View 3 sits directly beneath it.
     Matrix rows keep the genuine header of the target column. A missing or bare-number header
     is named by its nearest genuine neighbouring header ("after Club"), in italics. This is
     derived from the source table and never invented, and the full source layout is on hover.
     Marks are square heatmap marks. A strip beneath each mark splits its cells by the live
     machine proposal (Change/Review/Keep), using the same direction colours as the radial
     field, so View 1 updates after every teaching change. Right marginals show each header's
     link distribution. Hovering a mark lights its cells in the radial field, and hovering an
     occurrence rings its mark; this only highlights. The impact projection stays on screen while
     a change is recomputed, is shown even when the machine proposes no change, and labels each
     outcome's change since the previous projection of the same correction. None of this changes
     inference, teaching, authorization or evaluation.
193. **Context grouping is an observational lens; only an exact, supported header subgroup can become scope.**
     View 1 opportunity bars have a fixed 100% width; cell and table counts remain explicit.
     The context matrix can group the current opportunity by the target's genuine source header,
     source table ID, or values under a genuine neighboring header shared by multiple cases.
     Missing target headers retain an explicit unavailable state. These groups are exact sets of
     source annotation IDs; selecting or pinning two groups changes linked inspection only. The
     matrix offers a scope action solely when an entire target-header row has exactly the same
     case IDs as one existing backend `column_header equals` condition and the condition retains
     all teaching examples. A second confirmation sends that existing condition through the normal
     proposal path; the changed proposal is visible in View 4, while authorization remains separate.
     Source-table and neighboring-value filters cannot be promoted to scope because this interface
     does not yet expose a validated equivalent propagation condition. View 3 compares actual
     current and candidate KG labels and descriptions. KG types appear only when supplied by the
     candidate record; temporal claims remain absent because the current runtime contract has no
     verified temporal attributes. Prevalence is available in details, never a correctness signal.
     No graph, inference, threshold, or evaluation behavior changes.
194. **Context lanes and source-row substitution are observational until the reviewer commits.**
     View 1 groups actual annotation IDs by genuine target headers when available, source table,
     or values under genuine neighboring headers. Missing target headers stay explicitly
     unavailable and may be positioned relative to a genuine neighboring header. It labels observed current entities directly, distinguishes
     link variation within a lane from variation across lanes, and shows individual source-cell
     marks with exact drill-down for larger groups. Brushing and comparing lanes only select
     cells; they do not teach, constrain, propose, or authorize. The existing source-header scope
     control remains separate in View 4, and only its backend-supported condition can affect a
     proposal. Unopened non-MAmmo tasks expose a small read-only header/count preview from stored
     occurrence cases; unopened MAmmo tasks omit this preview because verifying source headers
     across the entire discovery pool would require expensive source alignment. Opening a task
     still supplies full verified source context for the lanes. View 3 repeats the actual source
     row beside current and one inspected alternative. Candidate inspection never changes the
     correction; explicitly choosing an intended entity retains the seed supporting example.
     No graph, propagation, model, threshold, or evaluation behavior changes.
195. **A dot matrix and compact entity comparison replace the lanes and evidence chart.**
     View 1's dots represent exact context-by-current-link source-cell intersections. Circle area
     is proportional to the count within the current matrix, with exact counts and source examples
     in accessible hover labels. The target-header, source-table, and genuine neighboring-field
     lenses only select and highlight existing annotation IDs; they neither change predictions nor
     teach a boundary. A narrow viewport folds less common links into a clearly labeled aggregate
     with exact members; all links remain available by horizontal scrolling. View 3 compares the
     selected source clues with the current and one inspected entity. Its small "Shared source
     words" display reports only literal token overlap with retrieved labels, descriptions, and
     types; it is not a correctness score or model evidence. Type and alias chips appear only when
     present in retrieved records. Candidate inspection is observational, while the explicit
     correction action retains seed auto-support. URI provenance is available on demand. The old
     shared-axis evidence comparator is not rendered in View 3. Neither graph geometry, repair
     inference, thresholds, authorization, nor evaluation changes.
196. **View 1 displays review opportunities by the existing priority score.** The mention index
     used to reorder recommended and discovered tasks by occurrence count, hiding the backend's
     review-priority ordering. It now sorts by the supplied `priority_score`, highest first, with
     occurrence count, mention text, and stable region ID breaking ties. Search and occurrence
     filters retain that order. The visible count remains the number of affected cells, while a
     short label names the sort. The score is an existing label-blind review heuristic, not a
     correctness estimate or calibrated confidence. No task selection, score weights, inference,
     authorization, or evaluation data changes.
197. **View 3 uses adaptive, inspectable evidence lanes.** The current entity and one inspected
     alternative now sit on opposite sides of an aligned source axis. A solid line and filled
     endpoint mean literal agreement, a warm broken line and cross mean a comparable conflict,
     and a pale dashed line and open endpoint mean unverified. Conflict rows precede one-sided
     lexical agreement, which precedes quiet shared agreement; at most three are visible before
     disclosure. The panel does not force Name, Year, Type, and Context rows into every case.
     Each mark exposes its exact source field, candidate field, values, and comparison rule by
     hover or click. A missing value or a failed word-overlap check is never a contradiction.
     Edition-year conflicts compare only an explicit source year with a leading year in a
     candidate title; dates buried in descriptions and inferred KG temporal attributes are not
     used. Context and header agreement are labeled as literal word overlap, not verified semantic
     relationships. Keep, Use this entity, NIL, and Search remain separate explicit controls.
     A design stress review used six recorded cases: J2 League, Ford, George Reeves, Aligarh,
     Saint-Maurice, and Nami_face.jpg. These checks are UI behavior tests, not a new benchmark or
     correctness claim. No graph, propagation, authorization, or evaluation behavior changes.
198. **Candidate partitioning is an isolated View 3 interaction study.** A separate frontend
     page lets a reviewer add Name followed by a second source check for J2 League, ABC, and
     Saint-Maurice. Candidates are grouped by their observed outcomes on the selected checks;
     the display distinguishes a new explicit contradiction from a split between agreement and
     unknown, which cannot exclude a candidate. Groups with the same outcome stay compact,
     including when an added check contributes no distinction. J2 League compares only the
     row's explicit 2001 season with a leading edition year in candidate titles. ABC's recorded
     alias supports literal name agreement for the current candidate, while the alternative's
     missing alias and both candidates' missing program relationships remain unknown. The
     Saint-Maurice row has no reliable jurisdiction field; its inconsistent archived Party
     header is excluded. Source cells and exact metadata are inspectable, and unresolved
     questions request source provenance or an explicit verified relationship. The study used
     curated subsets of recorded case material; it was a design fixture, not a benchmark or
     correctness result. The separate page was retired after integration into View 3.
199. **View 3 uses source-backed candidate partitions.**
     The current entity and cached candidates are grouped by their outcomes on one or two
     reviewer-selected checks. Candidate marks retain stable entity identities; only observed
     name agreement, explicit leading-edition-year comparisons, exact IDs, and exact retrieved
     types can shape a group. Missing values remain unknown, and a split between agreement and
     unknown is labeled as non-excluding. Loose header/description word overlap is excluded from
     the partition. Selecting a check or investigative question highlights its actual View 2
     source columns. Candidate inspection remains separate from Keep, Use, NIL, and Search.
     The initial evidence-question inspector was moved to View 4 by decision 200. No propagation,
     approval, apply, or undo behavior changes.
200. **View 4 contains one compact AI Evidence Detective.** Clicking its lightbulb requests
     a question for the selected row and candidate set. Grounded server-generated options are
     based on actual source fields and candidate metadata. The configured lightweight Responses
     model can rank one primary option, up to two distinct alternatives, or abstain using a strict
     structured response; option IDs are validated before display. The model cannot author a
     factual relationship, select the correct candidate, or alter repair state. The source-to-
     candidate diagram uses a broken connector for unresolved links and coordinates source and
     candidate highlighting with Views 2 and 3. Missing context and source conventions have
     distinct labels. Without a key or on model failure, the UI explicitly labels its deterministic
     fallback. Questions are cached by case and source/candidate snapshot. The configured model
     defaults to `gpt-6-luna`, separate from annotation and validation models. No external lookup
     is performed and no evidence is treated as verified merely because a question was selected.
201. **View 3 is one evidence canvas; the AI Evidence Detective is its investigation lens.**
     This supersedes decision 200 (the detective is removed from View 4) and the partition layout
     of decision 199. View 3 reads top to bottom: the mention with its column and up to two row
     values, an evidence canvas, then the current and compared entity with Keep, Use this entity,
     NIL and Search. The canvas opens on the comparison that best separates the candidates (most
     distinct outcomes, explicit conflicts first). The observed source value is the root of a
     tree, and each candidate sits on the agrees, conflicts or no-record branch for that
     comparison. A no-record branch never excludes a candidate. When no comparison separates
     them, the canvas says so instead of inventing structure. Opening Investigate (an explicit
     action, never a render-time call) asks the existing Responses model for one question, plus
     at most two alternatives, or an abstention. The model now authors the check itself as
     structured output that names source columns, an optional missing field, and verbatim
     candidate-metadata quotes covering at least two candidates. The server drops any check whose
     columns, candidate IDs, quotes or quoted prose do not resolve to the request, and there is
     no rule-based substitute when the model is unavailable. The rendered link is dashed violet
     and labelled unverified, the next step is amber, and recorded metadata is a pale blue mark.
     Clicking an evidence element highlights its View 2 cells. Mark labels for same-name
     candidates come only from recorded descriptions. Six stress cases (ABC, J2 League, Ford
     and USA live in the workspace; George Reeves and Saint-Maurice from recorded pilot payloads)
     are UI checks, not a benchmark. No propagation, authorization, apply or undo behavior changes.
202. **The AI check is labelled by form rather than prose.** The detective's structured output
     adds a validated `headline` (at most 48 characters, e.g. "League or season edition?"),
     with the full question below it. The open lens is marked with an `AI check` / `Open question`
     badge pair and a violet edge. It reads as three icon-led steps: source clues, candidate
     contrast (with the unverified relation), and next inspection (an amber verify-link,
     inspect-column or find-field tag with one highlight action). In the evidence lens, a teaser
     row keeps the AI present. Before any request it offers to ask. After an explicit request it
     shows "AI question available" with the cached headline and the cells it uses. The teaser
     never triggers a provider call during rendering, so a headline cannot be shown before the
     reviewer first asks. No inference, authorization or apply behavior changes.
203. **The detective separates facts, metadata and proposals, and can be questioned.** The
     structured output now keeps three things apart. Source facts are cited row cells, each with
     what the cell records (relevance, not mere presence; an awards-table year is the ceremony
     year, not a broadcast year). Candidate metadata is optional verbatim quotes, cited only when
     they state what the question is about. The proposed relationship is a subject cell and a
     relation, always shown as Unverified. The output also gives the candidates the answer would
     separate and an inspection path: table column, row cells, external record or source
     provenance. Candidate clues are no longer required, so generic descriptions are not pressed
     into service as evidence. The model abstains when no question separates the candidates or
     no inspection path exists. Only paths this interface can perform (table column, row cells)
     get a highlight button; external records and source pages are labelled "Needs
     verification", never "verify". "Question this check" re-requests over the same row and
     candidates with a reason (source misread, not relevant, other evidence) and the previous
     check. The challenge is passed to the model as the reviewer's opinion, a revised check must
     actually differ, and the original stays one click away. The challenge changes no evidence,
     teaching or annotation decision. The UI shows only the short headline and draws the
     relation as a dashed "Unverified" connector inside one evidence grid (Source, Candidates,
     Inspect). Live checks on ABC, J2 League, Georgia and Paris are UI behavior checks, not a
     benchmark. In ABC, the Year cell is no longer cited for a broadcast question.
204. **The detective asks investigative questions, including about evidence the row lacks.**
     Questions have three kinds: existing evidence (answerable from this table, its other rows or
     the column's convention), missing context (named in `missing_information`) and external
     relationship (needs a sourced record). Each question reports whether it can be investigated
     in this table or needs a verified lookup, and the UI tags it "In this table" or "Needs
     verified lookup". Nothing is ever shown as looked up. The request now carries adjacent rows
     and the deterministic checks View 3 already shows, so the model can tell table conventions
     from row facts and look beyond those checks. Validation now returns reasons. A question about
     unverified or missing information is allowed. An unverifiable candidate quote is removed
     rather than failing the question. A row value used in the question must be cited with what it
     records (this stops an awards-year cell becoming a broadcast year), and generic headlines are
     refused. When every draft fails, the reasons go back to the model for one regeneration;
     abstentions are not retried. The earlier rule-based generator survives only as an evaluation
     baseline in `backend/scripts/evaluate_evidence_detective.py`. A behaviour check on eight
     cases (`docs/benchmarks/evidence-detective/`) returned a validated question in 14 of 14
     eligible trials with no rejections; it is not a benchmark. No propagation, authorization,
     apply or annotation behavior changes.
205. **The Enquiry Lens narrows the candidates with live Wikidata facts; it still does not pick.**
     When opened, the server fetches key Wikidata properties (with qualifiers such as electoral
     district or character role) for the listed candidates. The model may ask for up to two
     searches for entities named in row cells (a program, a person, a film) and up to three
     searches for an entity the candidates lack. These run once, followed by one final model
     pass. Only entity IDs and search terms leave the server. The model rules candidates out; each
     elimination stands only if a table-side citation (row cell, adjacent rows or an existing
     check) and a candidate-side citation (stored record, retrieved fact or related-entity fact)
     both resolve against what the request holds or retrieved. The server computes the remaining
     candidates itself. The lens shows retrieved facts with their Wikidata provenance, entities
     found by search (selectable as a search result), a collapsible "Ruled out" list with reasons
     and citations, and "Ready to decide" when the evidence narrows the choice. Keep, Use, NIL and
     Search remain the only decision controls. If Wikidata is unreachable, the lens falls back to
     stored records. This supersedes decision 204's rule that the AI never proposes resolving
     evidence; the rule that it never selects an entity stands. Latency is now two model passes
     when lookups run, about 10 to 30 seconds.
206. **The Enquiry Lens assesses, investigates once, and reassesses.** The first model pass rates
     every candidate as supported, contradicted or unresolved. A supported or contradicted finding
     needs a table-side and a candidate-side citation that both resolve; otherwise it is kept as
     unresolved. The pass also names one investigation. The server runs it once, preferring
     grounded routes: a related entity is searched by the exact value of its row cell first, and a
     missing season through Wikidata's "season of" series for the row's year. A retrieved fact that
     names an entity with the reviewed cell's own label is offered as a found candidate. A second
     pass reassesses with what came back (with one retry if it fails validation), and the server
     diffs the findings into before→after changes. Evidence sufficiency is a categorical rule over
     the validated findings: distinguishes, narrows, not distinguished or none fits. It is not a
     model score. Failed searches are reported as "no match in Wikidata". Live checks: ABC (program
     record names American Broadcasting Company), J2 League (found 2001 J. League Division 2),
     George Reeves (cast record names the actor), Saint-Maurice (found the provincial electoral
     district, contradicting the current federal link) and Ford (column convention favours the car
     brand). These are behaviour checks, not a benchmark. Annotations change only through Keep,
     Use, NIL or Search.
207. **The Enquiry Lens reads as a three-level evidence workspace.** The server reorganises the
     validated assessment into `summary_status` (headline, remaining of total, readiness, lookups
     and records), `evidence_used` (capsules by kind: row fact, table clue, retrieved fact, gap),
     `candidate_effect` (each candidate grouped as still plausible, ruled out or search suggested,
     with a short evidence chip, the full reason on demand, its capsule references and any
     before→after change), `next_step` (compare remaining, inspect a column or cells, an outside
     lookup as a label, or Search) and `challengeable_claim`. The claim is the only new model
     output: the interpretation the assessment rests on, which "Question this check" shows when the
     reviewer disputes it. Gaps appear only when no retrieved fact covers the proposed link, when
     information is missing, or when a lookup found nothing. Hovering a capsule highlights the
     candidates it affects, and hovering a candidate highlights its evidence. Clicking either
     highlights the source cells in View 2. A missing-context question that does not name the gap
     is reclassified by its inspection path instead of being rejected. Decisions stay with Keep,
     Use, NIL and Search.
209. **The Enquiry Lens shows what changed as a candidate strip and why as traced evidence.** "What
     changed" draws one mark per candidate examined, placed in its zone: excluded by a fact (solid
     amber), excluded by AI reading (dashed violet) or not ruled out. A ring marks the candidates
     the lookup moved, and an outline marks those found by the lookup. A grid then compares the
     remaining candidates against the evidence they cite: supports, contradicts, does not decide
     or no evidence. It highlights a distinction only when two remaining candidates take
     different stated stances on the same evidence; one having evidence and another none is
     absence, not a contrast. Otherwise "Needs you" restates the open question and any unverified
     gap. "Why" traces whatever was clicked (a mark, a zone or an evidence column) to aggregated
     evidence units: one per row, check or Wikidata item, with its properties folded together, a
     link to the item, provenance and the status rule. A rule's colour follows its status. A
     reviewer can dispute an exclusion, which moves the candidate back as "reinstated by you" with
     undo; no fact or annotation changes. Keep, Use, NIL and Search remain the only decision
     controls.
210. **The Enquiry Lens draws grounded relationships, sieves the candidates through them, and hands
     over one inspection.** The server pairs each finding's table-side citation with its
     candidate-side citation and compares them by rule: years agree or differ, an exact name
     match, a retrieved row-entity fact naming this candidate or another entity, or a
     deterministic check matching or conflicting. A pair no rule can check is an AI reading,
     drawn with a dashed connector. Candidates that rest on the same pair are merged into one
     relationship, and a row-entity fact is anchored on the cell that entity was looked up from.
     "What changed" is a before → after sieve on one spine: the candidates examined, each
     exclusion group beside the relationship that decided it (for example "Season 2001 ≠ point in
     time −7"), with AI-reading exclusions in their own row marked open to question, then the
     candidates left for the reviewer. Remaining candidates get a neutral ring, never a check, with
     namesakes told apart by their recorded description. The ambiguous "moved by the lookup" count
     is removed. "Your call" states the open question and offers one inspection, such as how the
     target column is used in other rows. It highlights the cells in View 2 and can be cleared
     without losing the lens state. "Why" lists the relationships; expanding one shows its
     members, rule and Wikidata identifiers. The old "This row" lists, which duplicated the target
     cell, are gone.
211. **View 4's layout groups are named by the reviewed column.** The grouping itself is unchanged
     (decision 188). A group's title is now the header of the column holding the reviewed value
     ("League"). When that header is missing it is the nearest real neighbouring header ("Column 3
     · after Club"), and for headerless tables the position ("Column 3 of 11"). These replace the
     whole-schema titles in which the target column was lost. Groups that would read the same get
     the detail that separates them: a column only one schema has ("· with habitat"), else the
     width ("· 8 columns"), else the table count. Letters follow group size, so "Layout A" is the
     largest. The threads' layout axis shares the same letters and titles. No geometry, inference
     or teaching behaviour changes.
212. **The Enquiry Lens "Why" tab is one evidence bridge, and years are compared only when they date
     the entity.** Source attributes (cited row cells or checks) sit on the left; the remaining
     candidates and one "N excluded" node sit on the right. Each source-to-candidate pair gets one
     connector with one status: agrees, conflicts, names it, or AI interpretation. Several
     relationships between the same pair are folded into that connector. "No evidence" (dotted) is
     drawn only where an attribute informs one remaining candidate and says nothing about
     another: a gap, explicitly not a contradiction. Each source has its own lane, so status icons
     sit at (lane, candidate row) and never collide. Selecting a connector, source or candidate
     fills one detail region with the comparison rule, exact values, properties, Wikidata IDs and
     provenance, and highlights the cells in View 2; an excluded candidate's detail carries
     "Dispute this exclusion". "Still yours" and the one inspection close the tab. The server now
     compares years only for properties that date the entity itself (point in time, start or end
     time, a dated label, publication date). An organisation's inception or a person's birth is
     never compared with a row's year, so it cannot become a "conflict" or support a fact basis.

213. **The Enquiry Lens finds its own comparison set when a cell has one stored candidate.** It
     now works on BioDivTab and Tough Tables. One stored candidate gives nothing to compare, so when fewer than two are
     stored the server searches Wikidata for the cell text. The entities it finds become the
     comparison set, marked "found", and are never selected. With no competitor the lens abstains
     without calling the model. The canvas states "Only one candidate is stored. The current link
     is not confirmed by default." so a lone candidate is not read as confirmed. For taxa, taxon
     rank and parent taxon are retrieved, and a column header that names a rank (phylum, class,
     genus…) is compared with each candidate's taxon rank. This is a checked fact (rank_match /
     rank_differs), so "Actinobacteria" in a phylum column rules out the class of the same name.
     A found entity that a validated finding contradicts is now ruled out like a stored one;
     before, "found" took precedence and left it among the remaining candidates. A row value
     identical to a cited cell counts as cited, so a class cell repeating the phylum value no
     longer rejects the question. Known limits: text search returns namesakes (a given name, a
     town), which the model sorts only by AI reading unless a fact applies, and neighbouring cells
     (Tough Tables' "Ica" for "Peru") are not yet looked up.

214. **A year comparison the model cites on one side only is completed by the server, if the years
     bear it out.** The model sometimes ruled out a season by citing only its Wikidata year
     ("point in time 2021") and not the row's Season cell. Every such finding was then
     downgraded to unresolved, all candidates stayed in play, and the bridge showed no
     connections. Now, when a finding cites a candidate's dating year and no resolving row cell,
     the cell the question already cites for a year is attached. This happens only when the
     server's own comparison matches the claimed status (different years for contradicted, a
     shared year for supported). A dropped row citation that names a year the cell does not hold
     blocks this. The bridge also orders the remaining candidates it shows by evidence (supported,
     then any relationship, then the current link), so a candidate with connections is never
     hidden behind "+N more".

215. **The Enquiry Lens is View 3's one evidence workspace, started on selection.** The separate
     "Compare by" tree and the "Investigate with AI" step are gone. When a case is selected, the
     workspace (What changed / Why) renders at once from View 3's recorded checks. Each match or
     conflict is drawn as a connection, labelled "recorded checks", and never excludes a
     candidate. The lens request starts once the case has stayed selected for 450 ms, so
     stepping through View 1 does not fire a call per case. The AI's validated workspace then
     replaces the baseline in the same layout. Recorded checks the AI did not compare stay in the
     bridge. Results are cached per evidence snapshot on the client (and per snapshot on the
     server). Concurrent identical requests share one model call, and returning to a case asks
     nothing. The status line shows real elapsed seconds while investigating, never invented
     progress. On failure it reads "AI unavailable · recorded checks shown" with Retry. On
     abstention, the recorded checks stay as the workspace. Keep, Use this entity, NIL and Search
     never wait for the AI. Exclusions remain AI or fact exclusions that the reviewer can dispute,
     and nothing is applied automatically. On AGENTS.md's "no provider calls in rendering": the
     call is triggered by the reviewer's selection, not by rendering. No view waits on it, and
     rendering itself issues no request.

216. **View 3's one visualization is a Contrastive Evidence Fork.** It replaces the "What changed" /
     "Why" tabs, the sieve and the evidence bridge, which showed the same evidence twice and mixed
     individual candidates with the excluded group. The root is the mention and the context cells
     the shown findings rest on. One plain arrow forks to the two unresolved interpretations; it
     means only "may refer to". Under each branch are the findings that tell the branches apart,
     at most three. A finding merges every relationship starting from the same source cell (a
     recorded check is mapped to the cell holding its value), so a name check and the AI's name
     comparison are one line. Each finding carries one status for that candidate: agrees,
     contradicts, names it, AI reading (violet, italic), or unknown ("no record"). Unknown is never
     agreement. A finding counts as discriminating when its status differs between branches, or
     when the AI reads them differently. Findings both branches share stay folded behind "N more
     findings". When more than three checked findings discriminate, the same findings render as a
     compact two-column matrix. Excluded candidates are never a branch: one line names the count,
     the finding that contradicted most of them (counted once per candidate), and how many rest on
     AI reading. The list, and Dispute, are one click away. The remaining ambiguity is an amber
     band that never states a verdict ("separates A from B, yet neither is verified"; "Only the
     AI's reading tells A from B"; "Not ruled out is not verified"), with one inspection that
     highlights View 2. Selecting a branch, finding or the excluded line opens one detail view
     with the comparison rule, provenance (recorded check, stored record, Wikidata retrieved
     live), values and QIDs. Year semantics are unchanged: only properties that date the entity
     are compared with a row year (decision 212).

217. **The fork's default view keeps source values in one place.** The source mention and up to two
     contextual row cells sit above the interpretations, including when no checked comparison
     distinguishes them. Branches show only a short finding label and its status; the candidate's
     exact value, property, QID, provenance and rule are available on selection. The baseline
     headline describes the displayed pair, not a difference elsewhere in the candidate list.
     Before an AI workspace arrives, the current link stays first and a stored alternative with
     specific description vocabulary in common can be shown second (for example, Ford's car brand
     instead of a surname). This is display ordering, not evidence or a correctness score. Once
     the validated workspace arrives, its grounded candidate effects determine the pair. The
     ambiguity band uses a short status and one View 2 inspection; it never treats a missing fact
     or an AI reading as verification. Year comparisons still use only dated entity properties,
     never organisation inception (decision 212).

218. **Enquiry Lens may show a comparative evidence lead without deciding the entity.** The
     model still investigates and cites the row, candidate records and retrieved relationships;
     server validation keeps unsupported findings unresolved. A separate categorical assessment
     favors a candidate only when one uniquely survives factual exclusions or has a unique
     checked positive relationship that names the candidate or matches a rank named by the source
     column. The assessment cites the exact relationship IDs. A semantic reading alone, an absent
     relationship, a season year matching an edition, or a year compared with organisation
     inception cannot establish a lead. View 1's observed current-link counts are sent as scoped
     context and shown in a quiet strip. They are assignments, not verified labels: a dominant
     conflicting link can suppress an evidence lead, but a matching majority can never create one.
     Other validated contrasts, including semantic readings that leave only one open candidate,
     remain competing interpretations; when there is no meaningful comparison the result is
     insufficient evidence. Pending, unavailable and abstained AI requests show separate status
     labels over recorded checks and are never presented as an insufficient AI assessment. The model's challengeable
     claim is shown as an assumption. The reviewer can inspect the underlying values, rules,
     QIDs and provenance, challenge the interpretation, and choose Keep, Use, NIL or Search in the
     existing correction controls. Disputing an exclusion removes any displayed lead until the
     assessment is revisited. No probability or correctness claim is inferred from this category.

217. **View 3's evidence view is a compact categorical matrix.** It replaces the fork (decision 216).
     A paired horizontal evidence strip was prototyped on the same data, and it kept long
     candidate names readable at minimum width. The reviewer preferred the reference matrix with
     less text, so the matrix was kept and its columns given short names: "American ABC",
     "Australian ABC", "2001 season", "Ford car brand", "Saint-Maurice district". The full label,
     description and current-link status are in the tooltip and the detail view. Rows are the
     same two or three evidence dimensions for both candidates. A dimension is a finding merged
     by source cell and named by what it compares: Name, "Season year", "Original broadcaster",
     "Taxon rank". Each cell is one of four glyphs: check (agrees, including a retrieved fact that
     names the candidate), cross (contradicts), dashed ring (no evidence; never agreement) and
     sparkle (AI reading; never a verified fact). There is one legend for the glyphs shown. A cell
     opens the exact source-to-Wikidata relation (rule, provenance, values, QIDs) and highlights
     View 2. One sentence sums up beneath the matrix; a favoured candidate is named only when a
     validated assessment cites a relation, and that relation is a link. Removed from the default
     view: candidate tag lines, the View 1 link count, "Inspect in View 2", and the
     other-candidate chips. Kept: "N excluded" (opens the list with Dispute) and "Question this
     check".

218. **Guided boundary teaching: the Enquiry Lens proposes a distinction, View 4 tests it, and the
     reviewer decides.** The lens may return one optional `boundary_hypothesis`: a non-target cell of
     this row whose value separates the compared candidates (e.g. Season 2001 between J2 League and
     its 2001 season). It is kept only when a validated, non-unresolved finding cites that cell for
     a named candidate, and when its reason states no general rule. If the model names none, the
     server derives one only from the lens's own findings, as a cell cited both by a supporting and
     by a contradicting finding. View 3 shows nothing new. When the reviewer corrects that cell,
     View 4 tests the hypothesis across the repair population by each cell's own row, counting
     cells with the same value, another value, or no comparable field. A header absent from a
     table, or a generic col0, is never treated as the same field. These counts appear as one
     "Boundary clue" strip in the petal header. Each group selects its cells for inspection and
     teaching with the existing support and counterexample marks. The reviewer may instead apply an
     explicit, repair-scoped `row_value` condition (e.g. Season = 2001). Like the existing structured
     conditions, it only masks which cells are eligible on the same graph; it adds no edges and does
     not simulate learning. Cells without the field fall outside the scope, and a scope that would
     exclude a teaching example is disabled up front. The backend evaluates the condition against
     the same verified source headers the interface shows (`enrich_review_case`). Every recompute
     rings the cells whose proposed status changed, and the header summary (+/− cells, N changed
     status, Inspect links) opens Repair Impact's before→after links. Teaching, scope and
     authorization stay separate; nothing is applied automatically. Live J2 League result: with
     the seed alone, 45 cells were proposed for the 2001 season. Of the 65 cells, 10 have Season
     2001, 51 another Season and 4 no Season. Scoping to Season 2001 brought the proposal to 7,
     all of them Season 2001 rows. ABC produced no grounded distinction, so no clue was shown.

219. **View 1's semantic overview uses MiniLM positions and shows the selected mention's cells.** The
     corpus map now places cells with the precomputed MiniLM context embeddings by default, the
     same representation the boundary graph uses, instead of TF-IDF/SVD. TF-IDF still names the
     regions. A dataset without MiniLM map vectors falls back to TF-IDF, and
     `VISREVAMP_MAP_REPRESENTATION=tfidf` forces it; the map's metadata reports which was used.
     MAmmoTab now reports `minilm-context-embeddings-v1` over 84,907 cells (first build about 40 s,
     then cached). In View 1 the overview grew from 112 to 170 units tall at the same panel
     width. Every occurrence of a View 1 mention is binned into hexagons over a faint corpus
     density. With a problem type selected, a hexagon's shade is its number of cells of that type,
     so concentrations stand out and incidental cells stay pale; "All" shades by all cells. The
     selected mention's own cells are drawn at their projected positions, with a short collision
     pass so near-identical contexts do not hide one another; clicking a point opens that cell in
     Views 2–4. Clicking a hexagon still narrows the list to its mentions.

220. **Reference-aware repair planning reports disagreements; it never resolves them silently.**
     A standalone backend planner (`backend/app/reference_planner/`, `TECHNICAL_DESIGN.md`) plans
     the consequences of human authority decisions over competing references and AI predictions:
     select a reference, set a NIL / KB policy, give an explicit label (which may be a target missing
     from the KB, never an invented entity), confirm the current label (a counterexample), defer, or
     forbid a label in a context. Assumptions that shape its behaviour:
     - the most specific scope wins: annotation > document > subgroup = similar > corpus;
     - decisions that disagree at the same level are reported as conflicting;
     - a constraint stops a broader decision but contradicts an equally specific one (conflict);
     - a working label that a constraint forbids becomes unresolved, never silently retained;
     - every scope except a single annotation is limited to one surface, and corpus-wide or
       cross-surface scopes need a written justification;
     - similarity scopes use lexical context overlap with counterexamples as stopping evidence
       (deterministic, no embeddings, no LLM).
     Decisions are append-only versions with an expected-version check (409 on stale writes); undo
     appends the previous version. Previews never write. The example cases (OSCE, Wall Street) use
     AIDA dev-split mentions only, with recorded AIDA, CleanCoNLL and ReFinED labels. HarmonyGNN,
     the boundary workflow and the experiment pipelines are unchanged.

221. **Planner resolution is independent of decision order; "current" is the working annotation.**
     Fixes to the reference planner (entry 220):
     - **The most specific constraint decides.** Previously the first matching `forbid_label` by
       decision id decided, so renaming decisions could turn a block into a conflict.
     - **A contradiction stays a candidate at its own level.** A decision that contradicts a
       constraint of equal or broader scope can therefore be overridden by a more specific
       decision instead of forcing a conflict.
     - **Decisions at the winning level must agree.** They must name the same label, the same
       missing target, or "unresolved". So a deferral and an explicit label at the same level
       conflict, and two deferrals do not.
     - **Ineffective scopes are rejected.** A surface no mention has, a scope with no members, or
       seeds of another surface is a 422 instead of a silent no-op. Exceptions outside a scope and
       NIL policies with nothing NIL produce warnings.
     - **The fingerprint covers the case.** It hashes the planner version and the case content as
       well as the decisions.
     - **Size limits.** Free text and id lists are bounded.

     **Terminology.** In the planner, `current` is the working annotation under repair, from the
     case's `working_reference` (AIDA gold in the fixtures). In the table workspace it is the AI
     annotation run's output (`current_predicted_entity`). AI predictions are evidence in both and
     are never the working label unless a decision assigns one. Bridged regions record the working
     annotation's source explicitly (TECHNICAL_DESIGN.md, "What current means").

222. **Planner cases open in the existing workspace; governance stays a separate ledger.**
     `/?plan=osce` and `/?plan=wall-street` bridge a planner case into an ordinary review region.
     Assumptions that affect behaviour:
     - **Text as tables.** A text document is shown as a table whose rows are its mentions in
       reading order, with the columns Before / Mention / After. Neighbour rows are therefore
       other mentions of the same document, not adjacent sentences.
     - **The working annotation is AIDA.** The label under repair in these regions is the AIDA
       reference label, shown as "Working (AIDA)", not as an AI prediction. A NIL working label
       is shown as "no link", as in the table workspace.
     - **Two governance surfaces, two ledgers.** Reference decisions (View 3, "Reference
       authority") and the entity correction (Keep / Replace / NIL, boundary) are separate. They
       share the selected mention and nothing else, and neither writes the other's ledger.
     - **The Enquiry Lens never sends planner cases to the provider.** They contain Reuters text,
       and this slice must make no new LLM calls.
     - **Repair Impact follows the seed's own population.** It no longer follows the client's
       dataset selector. Regions opened by URL from another dataset used to return 404.

223. **View 4 gets a Consequences mode for planner regions; the boundary field is unchanged.**
     Assumptions that affect behaviour (design: docs/reference-planner/consequence-overlay.md):
     - **Boundary stays the default.** The Boundary / Consequences switch appears only for bridged
       planner regions; `?view4=consequences` opens in Consequences. Ordinary regions render
       exactly as before, and the teaching and authorization panel stays in both modes.
     - **Positions never depend on a decision.** Petals are source documents; the radius is
       1 − token-Jaccard context similarity to the selected mention (the planner's `similar`
       measure). No plan, reference label, prediction or evaluation outcome is a layout input, so
       candidates A and B are drawn on identical positions. With short context windows most
       mentions sit near the rim: the radius is weak information for these cases.
     - **Encoding.** The core is the current working annotation; the ring is the planned outcome
       (colour plus stroke pattern); chips show the target(s) the outcome points to, one per
       competing target for a conflict; a dashed amber halo marks an A/B difference.
     - **Read-only.** The overlay only calls POST /preview. A is the saved plan or a pinned draft;
       B is the draft in View 3. One governance provider now spans Views 2–4, so all three share one
       draft; it adds no DOM.
     - **Not yet.** Multi-target (partitioned) decisions, apply, and HarmonyGNN-based positions for
       planner regions.

224. **The governance UI is dataset-agnostic; the planner cases are stress tests, not designs.**
     Assumptions that affect behaviour:
     - **General model** (`frontend/src/governance/model.ts`). One working annotation is
       required. Competing references are optional. AI predictions may be the only other source,
       or the working annotation itself (`working_annotation_source: prediction:<source>`).
     - **Context groups come from data.** Petals and groups are the source document, or any
       occurrence feature with 2–12 distinct values. The UI names no grouping; the AIDA fixtures
       carry a label-free `desk` feature (a recurring headline prefix).
     - **Planner contract extensions (backend):**
       - a scope condition `field: "feature", key` bounds a decision to such a group;
       - `select_reference` may name an AI prediction source, so a dataset without a second
         reference can still choose an authority.
     - **View 3 decision menu:** Confirm / Correct, Policy / Authority, Exception, Authorize scope,
       Defer.
       - It opens on Policy / Authority only when a competing *reference* disagrees with the
         working annotation; otherwise on Confirm / Correct.
       - Ordinary errors never force a policy decision. Choosing a policy where only AI sources
         disagree is one deliberate click.
     - **Exceptions** are mention-scoped decisions, which outrank broader ones by precedence. The
       panel names the broader saved decisions they are exceptions to.
     - **Mentions marked as exceptions in View 4** are those whose planned outcome differs from a
       ≥60% majority of their group (groups of ≥3).
     - **Stress cases** (dev-only fixtures): World Cup (granularity), England (multi-target),
       Washington (one AI source, no reference), OSCE (NIL / reference disagreement). The suite
       `governance/stressCases.test.tsx` runs the same interactions on each, and checks that none
       of their names, surfaces, entities, sources or feature values appears in the governance UI
       code.

225. **Interface clarity pass: one review progression, one consequence at a time.**
     Behaviour that changed:
     - **Workflow guide** (governed regions): Discover → Inspect → Decide → Preview, with each
       step's state and the next action in words.
     - **View 2 reads text as text.** When a governed case's occurrences carry a context window, a
       document reader replaces the synthetic Before / Mention / After table. Ordinary table regions
       keep the table renderer.
     - **View 3 opens on "Governed decision"** in governed regions. A decision-state strip says
       Draft → Saved → Applied (*not available*: a saved decision never changes an annotation).
     - **AI assistant disabled on purpose.** The evidence API now says why the AI is unavailable
       (`unavailable_reason`: policy | not_configured | failed). The UI shows a quiet note for the
       first two and keeps Retry only for real failures.
     - **View 4 Consequences opens on the finest label-free grouping that fits** (2–8 petals), and
       folds larger groupings into one "other" petal.
       - A petal click inspects its mentions in View 2.
       - The machine-boundary teaching panel is shown only in Boundary mode.
       - Statuses and counts appear once, in the legend.
     - **One consequence dock:** "Governance plan" and "Machine boundary" are never shown or counted
       together. The dock follows the latest action. "Apply repairs" is visible but disabled.


226. **Dataset-first navigation and a simpler Views 1-3 (supersedes the View 3 parts of 225).**
     Behaviour that changed:
     - **The Dataset menu lists datasets, not populations.**
       - Table datasets are listed; any that are unavailable are disabled and say why.
       - AIDA CoNLL-YAGO (dev) is listed as a prototype text dataset.
       - AIDA and CleanCoNLL are annotation versions of that corpus. ReFinED and the prior linker are
         AI prediction sources.
       - All of this comes from a dataset manifest (`fixtures/datasets/*.json`, `GET
         /api/reference-plans/datasets`). The case fixtures are unchanged, so case digests do not
         drift.
     - **Links name the dataset.** URLs are `?dataset=<id>&plan=<case>`, and old `?plan=` links gain
       their dataset. Switching dataset or opportunity is a page navigation, so no state or draft
       carries across. It asks first if there is an unsaved draft or typed decision text.
     - **View 1** lists only the active dataset's opportunities: name, size and one issue summary.
       Disagreement patterns are behind a "Details" expander under the selected one.
     - **View 2** leads with the document text. Sources, AI candidates and "same text elsewhere" are
       expanders. A pattern highlight opens the last one, filtered to its mentions.
     - **View 3 has one decision menu and no tabs.**
       - The form shows only the chosen action's controls.
       - Confirm / Correct offers Keep current, Replace entity (including "not in the knowledge
         base") and Mark NIL (an explicit NIL label).
       - Correct, exception and defer apply to this mention. Any wider scope is chosen under
         Authorize scope, where per-mention exclusions sit behind an expander.
       - The rationale stays visible because the backend requires it.
       - Entity correction with graph propagation opens from a link and replaces the form until
         "Back to decision".
     - **Preview is an explicit step.**
       - Nothing is previewed until "Preview decision", and any later edit withdraws the preview.
       - "Save decision" is enabled only for the decision currently previewed, so a save is always
         exactly what was previewed.
       - The Draft / Saved / Applied boxes are gone. One status reads "Draft · incomplete", "Draft ·
         not previewed" or "Previewed · not saved".
       - A note under the buttons says saving never changes an annotation and applying repairs is
         not available.

227. **Two references are optional evidence, not a requirement; two more text datasets.**
     Behaviour that changed:
     - **Planner contract.**
       - A case's working labels may come from an AI prediction source (`working_reference` names
         any source).
       - Human references are optional, and may skip mentions. No disagreement is invented where a
         dataset has no other source.
       - Occurrences may carry an anonymous annotator panel: counts per label and span, plus the
         kind of split (none / entity / boundary / detection / mixed).
       - New optional fields are left out of serialisation when empty, so AIDA case digests (bridged
         regions) are unchanged. A test pins them.
     - **Default action.** Choose policy opens by default only when *human* sources disagree with
       each other. An AI or a single reference disputing the working label, or a split annotator
       panel, opens on Confirm / Correct. A split is not assumed to be a policy difference.
     - **Generic pipeline** (`backend/scripts/`):
       1. `text_dataset_bundle.py`: the dataset adapters, the only dataset-specific code.
       2. `link_text_dataset.py`: ReFinED `aida_model` linking the dataset's own spans, run locally;
          Wikipedia titles resolved to Wikidata ids by an exact offline match, then the free
          Wikipedia API. Unresolved titles are kept as given and marked.
       3. `build_text_dataset_fixtures.py`: opportunities by normalised surface (at least 3
          mentions), ranked by (disputed + entity/boundary splits) × log2(1 + documents), top 15.
     - **MSNBC (single reference)**, chosen over AQUAINT. Both are reachable from ReFinED's public
       bucket; AQUAINT's text is LDC-licensed newswire. MSNBC's named-entity annotation suits
       ReFinED, and its repeated mentions form populations.
       - 20 documents, 739 mentions, 83 gold NIL; all 290 gold titles resolved.
       - ReFinED disagrees with the gold on 101 mentions. 11 opportunities.
       - The news text is copyrighted: the fixtures are listed in `docs/security/restricted-paths.tsv`.
     - **Reddit Entity Linking (three annotators, Zenodo 3970806, CC BY 4.0).**
       - The files publish agreement tiers only (gold 3/3, silver 2/3, bronze 1/3), not annotator
         ids, so per-annotator provenance cannot be recovered and none is invented.
       - Overlapping spans in a post or comment are aligned into one mention: 8,999 mentions from
         1,862 texts; every annotation offset matched the text.
       - The 2-of-3 label (the dataset's gold + silver) is the optional reference
         `annotator-majority`.
       - ReFinED disagrees with it on 840 mentions. 15 opportunities.
       - Two titles are unresolved (deleted pages). Copied-URL suffixes ("?wprov=") and doubled
         quotes are stripped before resolving.
     - **What Reddit's disagreement is about** (indicators, not verdicts):

       | Split | Mentions |
       |---|---|
       | Unanimous | 1,313 |
       | Mention detection only | 6,060 |
       | Entity only | 292 |
       | Boundary only | 77 |
       | Mixed (boundary+entity 498, entity+detection 439, all three 238, boundary+detection 82) | 1,257 |

       - Detection-split spans are 74% lowercase-initial, against 46% of unanimous ones. They recur
         across threads ("people", "he", "money"): annotators differ on linking common nouns and
         pronouns, which suggests a convention difference.
       - Entity splits mix genuine identity questions with links to disambiguation pages or page
         sections, some of which are likely annotator errors.
       - Detection-only splits are shown as evidence but do not rank opportunities.
     - **Region bridge.** The workspace dataset, names and document description come from each
       dataset's manifest. AIDA keeps `reference-planner-aida-dev`.
     - **Not established.** The AI working annotation is entity disambiguation on human-proposed
       spans; ReFinED's own mention detection is not evaluated. No claim is made that any decision
       improves annotations: nothing is applied, and no independent evaluation was run.

228. **Views 1-3 for a first-time reviewer.** Behaviour that changed:
     - **Plain roles first.** Sources are named by role first and their dataset name second: AI
       annotation, Current annotation, Human reference, AI suggestion. Entities show by name, with
       KB ids on hover.
     - **The subset is stated.** View 1 is a "Review queue" and says that a text dataset's queue
       is a precomputed selection, not the whole corpus.
     - **Mention vs entity.** View 2 answers "Is this a mention?" separately from "Which entity?".
       It also states that marking nothing (not a mention) differs from NIL, and that this review
       cannot remove a mention.
     - **Evidence-aware policy choices.** Choose policy / authority offers "Follow a source" only
       when a source other than the annotation under review exists. NIL policy links only from
       such sources, so no control ever requires a second human reference.
     - **Draft → Preview → Save** is shown as a three-step line with one status sentence.
     - **Saved decisions** (history, undo, retract) are collapsed until opened or until a decision
       is saved.
     - **Plain outcome in View 2.** View 2 states a plan's effect on the selected mention in words;
       the planner's own reason is shown on hover.

229. **Views 1-3 redesigned as visual analytics views (research-informed; View 4 unchanged).**
     The three-column layout stays: Views 2 and 3 stacked in the middle.
     - **View 2: close reading (Jigsaw's document view, NEREx close reading).**
       - The real text is shown at reading size, with the sentence holding the mention in focus.
       - Every mention of the population is marked in the text: selected, same text, or sources
         disagree. Hovering a mention shows its interpretations; clicking selects it everywhere.
       - Windows of a document that overlap verbatim are joined. Text the dataset lacks is shown
         as a gap, never filled.
     - **View 2: interpretations by proposed target (after AnnoXplorer's aligned annotator
       comparison).**
       - There is one card per target, listing the sources that choose it. Source kind is the
         mark's shape (circle = human, diamond = AI), and annotators are pips.
       - Target colour and letter are shared with View 4's legend.
       - Annotator panels answer "is this a mention?" apart from "which entity?". Agreement is
         stated as support, not correctness.
     - **View 2: distant reading on demand ("Same text elsewhere").**
       - Keyword-in-context lines are aligned on the mention and grouped by a label-free feature.
       - From six mentions up, a word tree (Wattenberg & Viégas) of the literal words before or
         after the mention is available, with target shares and disagreement marks.
       - Branches highlight their mentions in Views 2 and 4. No clustering is involved.
     - **View 3: a decision canvas.**
       - Keep current and Change entity are the primary choices, with Policy, Exception, Scope and
         Defer labelled beside them.
       - The default follows the evidence: human sources disagreeing with each other → policy;
         another source disputing → change; otherwise keep. A new `keep` action holds
         confirm_current; `correct` is now Change entity.
       - Candidate cards carry View 2's marks.
       - A governance decision is shown as one sentence, with scope chips that state each scope's
         reach, a call-out for broad decisions (10 or more mentions) and a link to highlight them.
       - There is one sticky action line (state, Preview, then Save decision). History stays
         collapsed. Saving never applies repairs.
     - **View 1: a visual review queue.**
       - Each row has thin bars for the share of mentions where sources disagree (amber) or
         annotators differ (slate), with filter chips that double as the legend.
       - The dataset shows as one line, with sources, status and notes under "About".
       - Table datasets keep their hexmap.
     - **Shared:** a larger type scale (source 15.5px, body 14px, secondary 12.5px), fewer
       borders, and semantic colour only where it means something.

230. **View 1 for text datasets: the legacy hexmap over a label-blind context map.**
     - **Placement.** Every corpus mention is embedded from its text alone: the mention and the
       sentence around it. Embedding uses the local MiniLM encoder the boundary graph and table
       map use. The table map's UMAP projection (`build_global_projection`) then lays it out.
       Gold labels, references, AI predictions, disagreement and outcomes are never read for
       placement (tested). They are drawn on the map.
     - **Corpus sources.**
       - The generic text bundle for MSNBC (739 mentions) and Reddit EL (8,999).
       - The AIDA experiment corpus, dev split (5,916).
       - Every review-item mention is always included.
     - **Offline build.** `scripts/build_text_context_maps.py` writes coordinates and ids (no
       text) to `data/processed/context-maps/`. The API only reads that file, so rendering runs
       no model.
     - **Build figures, 2026-11-03:**

       | Dataset | Time | Rerun with the same seed | Trustworthiness (k=10) | 10-NN overlap, shuffled input |
       |---|---|---|---|---|
       | MSNBC | 19 s | identical | 0.97 | 0.66 |
       | AIDA | 71 s | identical | 0.97 | 0.63 |
       | Reddit | 56 s | identical | 0.89 | 0.50 |

       Positions therefore support reading regions, not exact spots; the map's "About" says so.
     - **Encodings.**
       - Grey hexagons: corpus density.
       - Review mentions are binned on the same grid. Size = number of mentions. Colour = one
         chosen measure on a one-hue ramp: sources disagree (amber, as in the queue bars),
         annotators differ (slate), distinct targets per mention (1 → 3+), or reviewed (share in
         items with a saved decision).
       - Blue outline: the open item. Dots: its mentions, shown once zoomed in when the item is
         large.
       - Black outline: the item under the pointer in the queue.
     - **Interaction.** Zoom and pan come from the table map, now shared through `useMapZoom`.
       Clicking a hexagon or brushing an area narrows the queue and highlights the open item's
       mentions there in Views 2 and 4. Search and filter chips limit what is coloured.
     - **Review status.** Case summaries gain `decision_count`. A save, undo or retract refreshes
       the queue.

231. **View 2: a mention-position strip and sortable context lines.**
     - **Strip.** Under the document header, one tick per mention of the review item, in text
       order and grouped by document; a document's width is its share of mentions.
       - Tick colour = the entity under review (View 4's colours).
       - Amber dot = a source disagrees. Amber underline = highlighted from View 1 or 4.
       - The selected mention is tall and outlined, and its document is shaded. Clicking a tick
         selects it.
       - Purpose: see whether disagreement concentrates in some documents, and where the current
         mention sits, without reading every line.
     - **Context lines.** "Same text elsewhere" lines can be sorted by the next or previous words
       (classic KWIC), so repeated phrasings line up. Grouping stays on source metadata (document,
       or a dataset feature such as desk or subreddit).
     - **Phrase tree.** The explanatory paragraph became a glyph legend.
     - Interpretation cards and the collapsed "More evidence" are unchanged. Table datasets keep
       their table viewer.

232. **View 3: scope reach and the consequence summary drawn, not described.**
     - **Scope chips.** Each chip carries a reach bar: the share of this text's mentions the scope
       covers. A dotted bar means the reach is unknown until text is entered or the preview runs
       (context text, similar contexts). The "Applies to" label states what the bar means. The
       written reach line and the broad call-out (10 or more) stay.
     - **Consequence summary.**
       - Two aligned stacked bars show the item's outcomes under the saved plan and with the draft,
         in the outcome colours of View 4's dock. Each segment highlights its mentions in Views 2
         and 4.
       - Below them, the changes are grouped by from → to entity (View 4's marks) with counts.
       - The per-mention list stays under "Which mentions". Zero-count outcomes are kept for
         screen readers only.
       - The preview box scrolls into view when it arrives, so consequences are seen before
         saving.
     - **Keep current.** The alternatives are compact entity chips with source marks and annotator
       pips, not a sentence.
     - **Rationale.** The field starts at one line.
     - Planner logic, preview-before-save, versioning, undo and the "Saves a decision only" note are
       unchanged.

233. **View 1's text hexmap reduced to two encodings (supersedes the encodings in 230).**
     - Colour = one chosen measure. Blue outline = the open item.
     - Removed: size by count, the black outline for the item under the pointer, the open item's
       individual mention dots, and density shading of the corpus. The corpus is now a plain grey
       backdrop.
     - A hexagon's count stays in its hover text. Clicking a hexagon and brushing still narrow the
       queue and highlight mentions in Views 2 and 4. Mentions open from View 2's strip.

234. **View 2: one cross-mention representation at a time (heatmap, concordance, sources).**
     The reader, mention strip and interpretation cards stay on top. "Same text elsewhere" (still
     collapsed by default) now switches between three representations; only one is drawn. They
     share the context grouping (View 4's petals follow it) and the highlight (Views 1, 3 and 4
     show it). After AnnoXplorer (aligned annotation layers), NEREx (linked distant and close
     reading) and the Word Tree.
     - **Context × entity heatmap (the default).**
       - Rows are context groups the data carry: documents, or a label-free feature (`groupOf`).
       - Columns are the entities any source proposes, plus NIL and "No label". Columns come from
         every source, so they stay in place when the counted source changes.
       - A cell holds the mentions of that group that the chosen source links to that entity.
       - Shade is the share of the row (one neutral hue). The number is the count. An amber dot
         means sources disagree there. A dark ring marks the mention being read.
       - Groups beyond 10 fold into "n more". Entities beyond 6 fold into "Other entities".
       - Clicking a cell highlights its mentions and opens the first. Clicking it again clears.
     - **Concordance.** The existing aligned lines (sortable by neighbouring words) and the phrase
       tree, unchanged.
     - **Sources (annotation comparison).**
       - One row per source, one column per mention, grouped by context and in text order.
       - Each cell is one of: agrees (grey), another entity (its View 4 colour), NIL (outlined) or
         no label (empty).
       - An annotator panel adds one row of aggregate counts: how many of its anonymous annotators
         chose the label under review. There are no identities.
       - It is offered only with two or more mentions and a second source or a panel. Otherwise it
         would repeat the interpretation cards or the mention strip.
     - **Highlights.**
       - A highlight from Views 1, 3 or 4 opens the panel as lines filtered to it. A pick made
         inside View 2 keeps the current representation.
       - The highlight is stepped through from View 2's header, which stays in view while the
         reader scrolls to each mention.
     - **Groupings.** Context groups never read a label. A test relabels every source and checks
       that the rows do not change.
     - **Known gap: feature provenance.** Occurrence features have no provenance field saying
       whether they are metadata or an annotation layer. AIDA's `ner` is the CoNLL-2003 NER tag,
       an annotation layer, and is offered as a grouping like the headline desk. A
       `feature_provenance` entry in the dataset manifest would let the UI say so.

235. **View 2 as three full-view tabs: Document, Phrase tree, Sources (supersedes the layout in 234).**
     - Reviewers preferred the phrase tree and the source comparison. The context × entity heatmap
       and the keyword-in-context lines are removed, code included.
     - Tabs sit under View 2's header, and each tab fills the view:
       - **Document:** reader, mention strip, interpretations and More evidence.
       - **Phrase tree:** words after or before every mention.
       - **Sources:** the source × mention matrix, with the shared Group by.
     - The Phrase tree tab appears from two mentions up. The Sources tab appears under the rule in
       234.
     - The tree and Sources tabs end with the selected mention as one line, with "Read in document".
       A matrix column selects its mention without leaving the tab.
     - Highlights from Views 1, 3 and 4 no longer switch tabs. They show on the mention strip, the
       tree and the matrix, and are stepped through from View 2's header on any tab.
     - View 2 no longer lists every mention's planned outcome. The selected mention's status chip
       stays in the reader, and the per-mention outcomes are in Views 3 and 4.

236. **View 1 for text datasets drawn like the table queue (supersedes the encodings in 233).**
     - **Map.** This uses the table map's (MentionHexMap) encoding on the label-blind context map.
       - Faint grey hexagons are the corpus. Darker means more corpus mentions.
       - Blue hexagons hold review mentions. Darker means more of them. With a problem filter on,
         only those mentions count.
       - Dark dots are the open item's own mentions. Clicking a dot opens it in View 2, and the one
         being read is ringed.
       - The colour-measure menu, the blue outline and the "reviewed" and "targets" measures are
         removed. Saved decisions stay as a tick on the item's row.
     - **Queue.**
       - Rows are compact and separated by rules. The selected row has a light background, with no
         side border.
       - Each row shows an icon per kind of problem (split arrow = sources disagree, people =
         annotators differ), the name and one number (mentions).
       - Each row has one bar. Its length is the item's mentions against the largest item. Its
         coloured start is the mentions with the problem in view: sources disagree (amber) by
         default, or annotators differ (slate) under that filter.
       - The second bar and the second number are gone. Each row's full sentence stays as its
         accessible description and hover text.
       - Search opens from the header. One line under the filter chips holds the sort order and the
         bar's legend.

237. **View 2's Document tab compares annotations in one compact section (refines 235).**
     - The tab is for reading one mention and comparing its evidence. The cross-mention tick strip
       ("Where else does … appear?") is gone; the Phrase tree and Sources tabs cover that. A
       highlight from another view now marks its mentions in the passage itself.
     - "Entity interpretations" and its explanation blocks became one **Annotation comparison**:
       one row per source (the annotation under review first, then human references, the
       annotator panel, then other AI suggestions), each with a source icon and the entity's View 4
       letter and colour. NIL, "no label" (a reference that did not annotate the span) and "no
       mention marked" (panel annotators who did not select it) stay three distinct states.
     - Panel evidence is the dataset's published counts only (n/size per label, and n/size marking
       no mention). Votes for one label are summed and capped at the panel size, since span votes
       can overlap; which annotator chose what is not recorded and is not shown or inferred.
       Entities only the panel chose get letters after View 4's, so View 4's letters are unchanged.
     - Definitions (NIL vs no mention, what the marks mean) sit behind an info button and show only
       those the mention needs. Model scores, KB ids and the AI's other candidates sit in a closed
       "Model details" section. "Current" is said once.
     - At View 2's fixed height the passage and the comparison each scroll, and the passage keeps at
       least ~58% of the tab and scrolls to the selected mention. The document id is on hover.

238. **View 3 as one decision card (supersedes the action bar and per-action forms).**
     - Choosing is picking an entity card: the current entity and up to two best-supported
       alternatives (from the sources and the annotator panel), each with its support as source
       glyphs and panel pips. NIL and "Other entity" (the AI's further candidates, other labels, a
       target missing from the KB) sit beside them. Nothing is chosen on open: leaving an
       annotation as it is needs no action, so Defer is no longer offered (saved deferrals still
       display, undo and retract as before).
     - Scope is a row of chips with their real reach (this mention by default; document, context
       group, every mention; context text and similar contexts under "more"). Wider scopes still
       need a preview, and every mention still needs a written justification.
     - A policy question appears only where human references disagree on the mention (the
       evidence rule already used for the default action): "Follow X / Follow Y", plus citing a
       guideline. Follow a source, NIL policy and Rule out stay under a closed "Policy & authority".
       A choice on a mention a broader saved decision reaches is labelled as an exception to it.
     - The backend requires a rationale on every draft, so "Why?" appears once something is
       chosen, with one-click reasons drawn from the chosen card's evidence (editable). The form's
       validation (buildDraft) and the planner are unchanged.
     - One primary action at a time: Preview changes, then Save decision. The preview shows the
       planner's five outcome counts, saved-vs-draft bars and from → to changes, linked to Views 2
       and 4. Saving says it records a decision and leaves annotations unchanged.
     - Annotators who marked no mention are shown apart from the cards and never as NIL support.

239. **View 4 Consequences mode as a decision consequence explorer (Boundary mode unchanged).**
     - Petals stay the context groups of the original field: the shared label-free grouping (desk,
       subreddit, document) when it separates the mentions, else a View 4-only "Similar context"
       grouping (k-medoids on the label-blind MiniLM/UMAP context map, word overlap when a dataset
       has no map; tiny clusters merge into their nearest). It is not a planner scope, so View 3's
       group scope never receives it. Similar context is not evidence that an annotation is right.
     - Mentions fill each petal ring by ring from a central hub, the most typical context of the
       petal innermost. Positions use only context, never a plan, label, outcome or the selection, so
       candidates A and B (and any selection) are drawn on identical positions; the regions around
       the field have fixed heights so switching candidates cannot resize it.
     - The hub stands for the shown candidate. Its reach arcs show, per petal, the share of mentions
       the shown decisions govern (decided, blocked or competing in the planner's outcome); links
       from the hub to those mentions, and between mentions of one document, appear on demand only.
     - Glyphs keep the existing grammar (core = working annotation, ring = planned outcome, chip =
       new target, dashed halo = A ≠ B); a dot marks a source disagreeing with the current label
       (evidence, not a confirmed error). Petals carry a five-outcome mix bar with change, conflict,
       blocked, unresolved and A ≠ B counts. Possible exceptions are sent to Views 2–3 as a highlight
       only; nothing is decided, saved or applied from View 4.

240. **View 4 Consequences mode redrawn as a flower of separate context petals; it is the default for text governance.**
     - Planner (text governance) regions open View 4 in Consequences mode; Boundary mode is unchanged
       and one click away as the legacy mode (`?view4=boundary` opens it).
     - Each context group is its own leaf-shaped petal on a short stem from the decision hub, the
       petals spread evenly with clear gaps (the orientation that allows the largest glyphs wins).
       Petal area grows with the group's count: every mention takes the same hexagonal packing
       cell, and petals are as short as their mentions allow. The most typical context of a group
       sits at the petal's heart. Inputs are only context and group sizes, never a plan, label,
       outcome or the selection, so the default state, a draft, A and B share one set of positions.
     - Tiny groups (one mention; two in populations of 20 or more) fold into one "other" petal when
       there are several of them, unless that would leave a single petal.
     - With no decision applying to the shown candidate, the flower shows context structure and the
       current-label mix only: neutral rings, no outcome counts, no exceptions. "Possible
       exceptions" now compare consequences only (status and target of a change or conflict), in
       groups of five or more with a 75% majority; a minority current label is never one by itself.
     - Petals with more than 36 mentions, or any petal whose glyphs would be smaller than 4.2 px on
       screen, are summarised into label-blind spatial bins (about nine mentions each; bins of one
       or two merge into their nearest) until zoomed in; a toggle shows every mention. Summarising
       never moves a mention.
     - Stems carry decision influence (share of the petal the shown decisions govern); the
       permanent reach arcs and hub-to-mention links were removed. A/B differences are listed by
       pattern (petal, A outcome, B outcome, responsible decisions) and highlight on click.

241. **Consequences mode is drawn by the original evidence field's engine (supersedes the geometry of 239–240).**
     - The sector/flower layouts of 239–240 are removed. Consequences mode feeds Boundary mode's own
       `computeFieldLayout` (radial), `contextRegions` and `layoutGroupLabels`, and draws with the
       original surface, reference rings, lean colours, badge labels, links and glyphs. Boundary mode
       is unchanged and is again the default; Consequences is the second tab (`?view4=consequences`).
     - Inputs stay label-free and plan-free. The pole ("typical context") is the population's context
       medoid; a mention's radius is −ln of its context similarity to it (MiniLM map distance, else
       word overlap); petals are the context groups (tiny groups fold as in 240). Links are context
       paths: each mention to its most similar mention that is more similar to the pole. They are
       context evidence, not machine witnesses.
     - Planner semantics on the original encodings: core = current entity; ring = planner outcome;
       petal lean = (changed − kept by a decision) / mentions, so blue where the planner changes
       mentions, green where a decision keeps or blocks them, gold (no lean) otherwise, gold everywhere
       with no decision.
     - Applicability is an optional layer read only from the plan's new `scope_members` (exact
       planner scope membership per decision; additive API field): soft blue (A) and gold (B) glows
       multiplied where both apply, with an A only / both / B only / neither card. Without
       `scope_members` the layer is disabled and says so. Overlap is never shown as conflict;
       conflicts come from the planner's status. The majority-based "possible exceptions" were removed.

242. **View 4 Consequences: an inspector and a feedback loop (geometry and styling unchanged).**
     - A fixed-height inspector under the field (its height never changes, so nothing moves) with tabs:
       Inspect (a clicked petal: its current-label mix, sources that differ from the current label,
       annotator splits and outcomes, each clickable to highlight; a clicked mention: current label,
       A/B outcomes with the deciding, blocking or competing decisions, every source's label, and
       its source context), A/B differences (by pattern, with each side's planner explanation) and
       an experimental review list.
     - The outcome counts in the header are toggles that highlight their mentions in Views 1–4.
     - Three feedback actions only navigate: Inspect evidence (View 2 opens its Document tab on the
       mention), Refine decision (View 3 shows its decision card), Review applicability (which of the
       shown plan's decisions cover the mentions, from `scope_members`, with reviewer-listed
       exceptions, counterexamples and constraint blocks). The views answer a shared `requestFocus`.
     - View 3: the first preview stays an explicit step; after it, an edit that keeps the decision
       complete is re-previewed (read-only), an incomplete one withdraws the preview, and Save saves
       exactly the previewed draft. While a draft is previewed, View 3's form stays on the mention it
       was authored on, so selecting other mentions to inspect them no longer discards the preview;
       "Discard draft" returns the form to the selected mention.
     - Experimental, kept separate (`elicitation.ts`): when the shown decisions affect five or more
       mentions, up to four representative mentions "worth a look", scored only by disagreement:
       planner conflict, block or unresolved outcome, A ≠ B, sources labelling it differently from
       its resulting label, and a context-nearest neighbour with a different outcome. One per kind of
       disagreement per context group, carrying the rest as "+N similar". Never called errors.


## 2026-11-04 — One annotation-repair framework for text and tables (unification)

243. **One common annotation case for both media; source containers; identical planner semantics.**
     - An occurrence is one existing link under review ("current annotation" = the case's
       `working_reference` source). `Case.medium` names its source container; a table occurrence
       carries its real cell (`TableCell`: rows, real headers, caption, coordinates, header
       provenance). Both are left out of serialisation when absent, so text digests are unchanged.
     - `reference_planner/sources.py` gives one adapter per medium for: native renderer data,
       context attributes (text: before/after; table: caption, column header, the rest of the row
       as "header: value"), label-independent features (document or table, column header), and
       candidate evidence. The planner reads only `context_text` / `condition_text`, so the same
       population gives identical outcomes in either medium (tested over every decision kind and
       outcome status). Per-table or per-layout targets are explicit human decisions (document or
       feature-condition scopes); no multi-target rule is learned.

244. **Evaluation gold is withheld from every reviewer-visible case and planner input.**
     - A dataset's references and annotator panel are its benchmark gold (or what it is derived
       from) unless declared reviewer-visible. MSNBC's gold and Reddit EL's annotator majority and
       panel now live only in `backend/app/evaluation/gold/reference_planner/`, read only by
       `app/evaluation/reference_gold.py`; a test fails if any module outside `app/evaluation`
       mentions it, and another scans every planner endpoint's response for withheld sources.
       Manifests list what they withhold (`evaluation_withheld`). AIDA withholds nothing: AIDA (under
       repair) and CleanCoNLL are two published expert annotations, shown as competing references;
       the AIDA cases measure no repair accuracy.
     - Consequences: MSNBC and Reddit cases now have no reference and no annotator panel. Their
       descriptions no longer count disagreements with gold. Views show "no other source" for them;
       View 1's "Annotators differ" filter is empty for Reddit.
     - **Known bias, kept:** these 26 populations were selected, before gold was withheld, by
       disagreement with gold (their provenance says so). A label-blind re-selection (AI
       inconsistency + low confidence + NIL among links) was tried: MSNBC yields 5 eligible
       surfaces and Saban/Trump score zero (ReFinED links them consistently and confidently),
       while Reddit's top surfaces become "he's", "discussion", "edit". The builder now selects
       label-blind by default; `--selection keep` re-emits the existing populations. Accuracy
       measured on these populations must report the selection bias.
     - Bridged regions built from the old content are rebuilt only explicitly:
       `python -m app.cli refresh-planner-regions` rewrites a drifted region's cases in place
       (same annotation ids), keeps the old digest, and refuses when a saved repair boundary sits on
       the region or the population changed.

245. **A real table population in the common case model: MAmmoTab cells, GRASP links under review.**
     - `scripts/build_table_dataset_fixtures.py` builds `mammotab-*` cases (medium `table`): each
       occurrence is one cell with its real rows, its caption, and the source's own headers,
       verified against the original MAmmoTab table (`real_data/source_headers.py`); cells whose
       column header the source does not verify are left out, so no anonymised "colN" header is
       shown. The current annotation is the published GRASP submission's link; evidence is the
       Wikidata candidates of the label-blind KG candidate cache; entity names come from the
       offline label store. There is no human reference; MAmmoTab's CEA ground truth is withheld
       (decision 244).
     - Selection is label-blind: name-like values (capitalised, not all-caps codes) in at least 3
       tables, mostly linked by GRASP, ranked by GRASP's own inconsistency x log2(1 + tables);
       values on mostly the same tables as a chosen one are skipped; at most 60 cells, round-robin
       over tables. Result: "Liberal" (3 tables; the Canadian, UK and Australian Liberal parties),
       "Los Angeles" (17 tables; the city, the Dodgers, the Angels, following the column header) and
       "Netherlands" (31 tables).
     - Several plausible targets are settled by scoped human decisions (a table, or a
       `column_header` feature condition); nothing learns a multi-target rule.
     - View 1's context map for the table dataset reuses the table corpus map's precomputed
       label-blind MiniLM vectors (cell value, row and anonymised schema) over every cell of the
       review tables (`scripts/build_text_context_maps.py mammotab`; no model runs).

246. **The four views follow the source medium; Consequences is View 4 for both media.**
     - `frontend/src/governance/medium.ts` is the one place views learn a case's medium: the
       container name ("document" / "table"), an occurrence's context as before/after (a cell: its
       column header, then the rest of its row) and the context text that mirrors the backend's
       `context_text` / `condition_text`. No view reads `context.left/right` directly any more.
     - View 1: the same dataset-first queue and label-blind context hexmap ("N tables" for tables).
       View 2: for a table case, a "Cell" tab (the cell's column, row, table, caption and header
       provenance, then the same annotation comparison) above the real source table with its
       verified header; no Phrase tree. View 3: the same decision, policy and scope controls; the
       container scope reads "This table". View 4: the same radial Consequences field; container
       petals are "Table A/B/…".
     - View 4 opens planner regions in Consequences. The HarmonyGNN boundary is kept unchanged as
       a legacy capability ("Legacy boundary" tab, or `?view4=boundary`). Ordinary table regions
       outside the planner still show only the boundary.
     - The table adapter hands the table renderer its header verification in the renderer's own
       terms; `refresh-planner-regions --force` rewrites stored regions after such a layout change.

247. **EXPERIMENTAL: decision-sensitive human verification (isolated until validated).**
     - Backend `reference_planner/experimental/verification.py`, endpoint
       `POST /api/reference-plans/experimental/cases/{id}/verification-questions` (read-only).
       Given the proposed plan (saved decisions + View 3's draft, anchored on the mention it was
       authored on) it builds candidate questions whose answers are edits View 3's form can
       express: scope ("should it apply to this table / column value / every mention?"),
       exception ("does the change hold for the N in this group?") and conflict ("should the
       saved decision govern where they meet?"). Every answer is planned counterfactually.
     - Ranking (deterministic, explainable, observable evidence only): balance x (coherence +
       contrast + dispute). Balance = min(|affected|, max(|rest|, 1)) prefers splitting a
       decision's effect over undoing it; coherence = the affected mentions share a current link;
       contrast = that link differs from the other changed mentions' (a heterogeneous population);
       dispute = a reviewer-visible source labels them differently. Questions splitting the same
       mentions are merged. At most 3.
     - Loop: View 4's "Verify · exp." tab shows the questions while a draft is previewed; an answer
       is sent to View 3 (`requestAmend`), which edits its own form (exceptions or scope choice);
       the edited draft is re-previewed and View 4 shows the changed consequences. Nothing is
       saved or applied, and a corpus scope still waits for the reviewer's justification.
     - Example (MAmmoTab "Los Angeles", draft "every Los Angeles → the city", anchored on an NL
       West cell): 17 changed; the top question is "Does the change hold for the 12 in column
       header 'NL West'?" (12 of 12 currently link the Dodgers); answering "No" makes them
       exceptions and the preview drops to 5 changed, 12 blocked by exception.
     - Not validated: whether these questions reduce the number of human actions per net repair
       is the open research question; the earlier disagreement-ranked "Worth a look" list stays,
       separate, beside it.

## 2026-11-04 — Human-governed annotation conventions (intent → proposal → consequences → feedback)

248. **An annotation convention is recorded human intent; it never executes on its own.**
     - A convention (backend `reference_planner/conventions.py`, tables `reference_conventions` /
       `reference_convention_versions`, migration 0014) is free text per planner case: the
       statement, where it applies, the intended entity granularity or interpretation, its
       authority or evidence, and its exceptions. Nothing parses, checks or compiles it, and the
       planner never reads it; there is no natural-language-to-decision compiler.
     - Its ledger mirrors the decision ledger: create (draft), authorize, revise, retract, undo;
       each a new immutable version, version-checked (409 on a stale write), history kept.
       Revising an authorized convention returns it to draft: an authorization covers the text
       that was authorized.
     - Stored states are draft, authorized and retracted. "Executable" is derived, never stored:
       authorized AND cited by at least one active saved decision. A decision cites a convention
       through the optional `convention_id`, which the ledger accepts only for an authorized
       convention of the same case. The citation is provenance: the planner plans the decision
       exactly as without it (`tests/test_conventions.py`), and an absent citation is left out of
       the payload, so earlier decisions and plan fingerprints are unchanged.
     - Retracting a convention leaves the decisions citing it as saved: they are what executes, and
       withdrawing text must not silently undo them. Whether a decision faithfully realizes a
       convention is the reviewer's judgment; it is not checked, and no compliance score is shown.

249. **View 3 has two sections: A · Annotation intent, B · Repair decision.**
     - A lists the population's conventions (`ConventionCard`) with their state and ledger actions,
       and a small editor; nothing in A previews, plans or decides. B is the existing decision card
       (candidates, target, scope, constraints, preview, save, undo), plus an "Implements" choice
       listing only authorized conventions. The decision sentence and the saved-decision list name
       the convention a decision implements. The header reads "Intent & Decision".
     - View 4 names the intent being evaluated (`overlay-intent`: the conventions the shown
       candidate's decisions cite, or "no convention cited") and every outcome explanation names
       the convention behind its decision. The radial renderer is unchanged.
     - View 2's Document / Cell tab shows the population's conventions, compact and read-only,
       beside the source (same component for text and tables). View 1 marks a population whose
       conventions reached draft, authorized or executable (`convention_states` in GET /cases).

250. **Decision-sensitive verification (247) is hidden from the main interface.**
     - The project judged the experiment unsuccessful. Its research code, endpoint and tests stay;
       View 4 neither shows the "Verify · exp." tab nor calls the endpoint unless the URL has
       `?exp=verify`. The HarmonyGNN "Legacy boundary" stays one click away in View 4 for
       reproducibility, styled as secondary; View 3's machine-boundary correction link reads
       "Legacy: …".

251. **MSNBC and Reddit candidates are named by their own QID.**
     - ReFinED's `top_k_predicted_entities` repeat the top entity's Wikipedia title for every
       candidate, so the fixtures showed e.g. Q70894 (Nick Saban) as "Lou Saban". The builder now
       names each candidate from the local Wikidata label store by QID, with its description; a
       QID the store lacks shows the QID (one deleted entity, Q7117139). The fixtures were rebuilt
       with `--selection keep`: only candidate labels and a provenance note changed (populations,
       working links and withheld gold are identical). Remaining same-name candidates are genuine
       homonyms and carry a description (`test_text_datasets.py`).

## 2026-11-04 — Intent-to-repair compilation and compliance verification (Milestones 1–2)

252. **One status vocabulary; a cited convention is not an executable one (supersedes the "executable" state of 248).**
     - Convention: draft → authorized; *referenced* (derived) when an active saved decision cites it;
       retracted. "Referenced" is citation only. The stored and API state is renamed from
       `executable` to `referenced`; View 1's marker and View 3's badge follow.
     - Interpretation: proposed (by the compiler agent or a reviewer) → approved | rejected; *stale*
       (derived) when the convention changed or is no longer authorized.
     - Compilation: a proposal (planner drafts) and its verification. Never saved or applied.
     - Compliance, per occurrence: supported | violated | indeterminate | not applicable.
     - Approved execution of a verified plan does not exist yet (Milestone 4); the UI says so.

253. **A convention is compiled through a structured interpretation that needs its own approval.**
     - `reference_planner/interpretation.py`: applies_when / outside_scope predicates over label-free
       context fields that read text and tables alike (surface, title, feature, context, before /
       after, and a table row by column header); a target rule (instance_of plus Wikidata property
       constraints whose values come from a literal entity, the current link, or a context field
       parsed as a year or mapped to an entity); abstain_when; assumptions.
     - Every element quotes the convention clause it implements; `grounding()` checks the quote is
       verbatim in the authorized text, so the agent's inferences are shown ("not in your text"),
       never hidden. Every entity the interpretation names is checked against its Wikidata label.
     - Ledger (`interpretations.py`, tables `reference_interpretations*`, migration 0015; the
       convention and interpretation ledgers share `versioned.py`): pinned to one authorized
       convention version; approve, reject, revise (a reviewer edit is a new version proposed by the
       reviewer), undo. Approving a convention never approves an interpretation; a stale
       interpretation can be neither approved nor compiled.

254. **The compiler agent proposes; it never decides (`reference_planner/compiler.py`).**
     - An explicit View 3 action (`POST …/interpretations/propose`) using the repository's OpenAI
       provider (`convention_compiler_model`, default the validation model) with structured output.
       Input: the convention text and a label-free population profile (medium, feature values,
       column and row headers, current links, a few contexts); no reference, panel, plan or gold.
     - One grounding retry when a quoted clause is not in the text. The result is stored as
       proposed with its provenance (model, prompt version). Without a configured key the endpoint
       is 503 and the UI says so; a reviewer can always write the interpretation (JSON).

255. **Retrieval and verification are separate; verification checks the plan's resulting label.**
     - Compile (`compilation.py`, an explicit action): applicability per occurrence; constraint
       values from the occurrence's own context; RETRIEVAL by the Wikidata query service
       (`kg.select`), so targets absent from every linker's candidates are found; exactly one match
       is proposed, none or several abstains (a defer), never a guess. Proposals are annotation-scope
       planner drafts citing the convention, planned together with the saved decisions.
     - VERIFICATION reads each resulting label's OWN statements (`kg.facts`, the entity API), never
       the retrieval's answer: applies (context), target resolved, type and each constraint (KG),
       conflicts (planner). Each obligation records its basis. "Supported" means every obligation
       the verifier can establish holds; it is not a claim that the link is correct. A label set by
       a saved decision is checked like the proposal's.
     - A compilation stores only what the KG answered (RecordingKG); reads recompute the proposal
       and verification offline (ReplayKG) against the current saved decisions, so reading never
       calls the network and nothing is written but the snapshot. `REFERENCE_KG_REPLAY` (a file or
       a directory of `<case>.json`) replays recorded answers for tests and offline demos.

256. **The two vertical slices, and what they show (reviewer-authored test interpretations).**
     - Table, MAmmoTab "Los Angeles", "link each club to its season-specific entity": 18 cells in
       scope, 17 changed to club-season items, all retrieved beyond GRASP's candidates; the club is
       read from the division column (NL West → Dodgers, AL West → Angels), which fixes GRASP's
       2007/2009 AL West links to the Dodgers; 2019 abstains (no matching Wikidata season item).
     - Text, AIDA "England", "England as a competing side links to England's national team in the
       report's sport": 27 in scope (datelines, news, golf and squash excluded), 25 already
       supported, 2 proposed. One of them ("the European championship in England") is supported yet
       wrong: the interpretation, not the verifier, must be refined, which the reviewer can do.
     - Recorded with `scripts/record_compilation_kg.py` (live Wikidata, 2026-11-04); the View 3 test
       fixture by `scripts/record_compilation_ui_fixture.py`.
     - Limits: the division → club mapping is an approved assumption, not KG-checked (Wikidata has
       no MLB division statements); compiled drafts are annotation-scope, so they override broader
       saved decisions and conflict with same-level ones; regular expressions in predicates are
       bounded in length but not sandboxed; conventions are still per population (cross-population
       reach is Milestone 4); View 4's compliance overlay and plan approval/export are not built.

## 2026-11-04 — Compliance semantics, decision precedence, safe predicates (Milestone 3)

257. **Saved human decisions prevail over compiled proposals; contradictions are never ordered (supersedes the compiled-draft behaviour of 255).**
     Found: an annotation-scope compiled draft outranked a broader saved decision through the
     planner's specificity order, and the saved decision did not even appear as blocked. Now, from
     the planner's exact scope membership of the SAVED decisions alone:
     1. An occurrence that any saved active decision covers (`in`), stops (`stopped`, a
        counterexample) or lists as an exception (`excluded`) is human-governed. The proposal is not
        eligible there; the human decision's outcome stays. If the human outcome already has the
        proposed target the occurrence is `no_change` ("consistent").
     2. An approved exception (an occurrence in a saved decision's exclusions) is respected as a
        human decision, and is named as an exception to this convention when that decision cites it.
     3. Saved decisions that contradict each other (`conflicting` in the saved plan) remain an
        unresolved conflict. No ordering, recency or specificity rule picks a winner.
     4. Another authorized convention with an approved, current interpretation that also applies is
        an overlap: consistent when its latest compilation resolves the same target; unresolved
        (not eligible) when it resolves another target, abstains, or was never compiled.
     5. Only ELIGIBLE occurrences become planner drafts (annotation scope, citing the convention);
        abstentions are not drafted (no defer). The preview plans saved decisions plus those drafts,
        and `precedence.preserved` CHECKS that every other occurrence's outcome equals the saved
        plan's; the UI shows the check. Previews write nothing (tested for text and table: annotation
        records, decision versions and the case fixture are unchanged).

258. **Six separate per-occurrence assessments; passing obligations is not correctness.**
     applicability (in_scope / out_of_scope / indeterminate when a field is missing); obligations
     (passed / failed / indeterminate, clause by clause, on the ASSESSED label: the proposal, the
     label a human decision keeps, or the current one when there is no proposal); evidence
     (sufficient / insufficient / contradictory, with provenance: context fields, recorded KG
     retrieval and statements, reviewer-visible human references; AI sources are listed and never
     decide; only a non-working human reference can contradict); conflicts (human decision, approved
     exception, human conflict, convention overlap, each with its resolution); semantic adjudication
     (`not_performed`, always, with an explicit note); eligibility (eligible / needs_review /
     no_change / not_eligible / not_applicable, with every reason). A proposal whose obligations
     pass but that a human reference contradicts is `needs_review` and stays out of the plan:
     AIDA England "the European championship in England" (CleanCoNLL: the country). The words
     "supported" and "violated" are retired; the UI never calls a link correct.

259. **Interpretation predicates are declarative; no operand is executed.**
     Regular expressions (`matches`) are removed. Operators: in, not_in, contains, not_contains,
     word-aligned starts_with / ends_with / has_word / not_has_word, is_year, starts_with_date,
     exists, not_exists. Operands: 1–120 printable characters, at most 40 per predicate; unary
     operators take none. Only fixed internal patterns run, linear over a field truncated to 4000
     characters. `validate_for_case` rejects (HTTP 422, before storing; and as feedback to the agent)
     a row predicate on text, an unknown feature key or an unknown column header. The compiler
     prompt is `convention-compiler-v2`.

## 2026-11-04 — Consequence-driven visual steering (View 4 → View 3)

260. **Select → challenge → refine → preview → authorize, on the existing views and models.**
     - View 4 selection: click a petal or a mention (selects it; the petal's exact occurrences are
       listed), Shift-click extends, a click on empty space or "Clear selection" resets. Selections
       are stable occurrence ids; the selection is the cross-view highlight. In consequence state
       (View 3 compiled an interpretation; its compilation is shared as `compiled`) View 4 draws the
       compiled plan, and the inspector lists each selected occurrence's current → proposed target,
       eligibility, the scope clause and evidence flags, with View 2 links. In exploration state no
       challenge action exists and the inspector says why.
     - Challenge (inspector "Challenge" tab), one of: outside intended scope; wrong target;
       insufficient evidence. A challenge is versioned (`reference_challenges*`, migration 0016)
       and keeps the occurrences, the convention, interpretation and pinned compilation versions,
       the original proposals, the reviewer's feedback, the proposed action and the preview.
     - Refinements, all in existing structures: an occurrence EXCEPTION (new `exceptions` list of
       the interpretation, by occurrence id) or a declarative SCOPE RESTRICTION (`outside_scope`
       predicate), each carrying `origin: "challenge …"`; a wrong target or withheld proposal is a
       reviewer's per-occurrence decision (explicit_label / defer), never a convention change.
       Restriction suggestions come only from label-free context the selected occurrences share
       (a feature value, a row value, the word just before or after), each with the exact
       occurrences it excludes, including those not selected; never from spatial proximity, never
       authorized. The compiler agent does not re-link single occurrences or fetch more evidence,
       and the UI says so instead of simulating it.
     - What-if (`POST /interpretations/{id}/what-if`): baseline and candidate are both evaluated
       over the same pinned compilation's recorded KG answers and the current saved decisions
       (drafted decisions count as saved, so human precedence holds). Per-occurrence differences are
       classified (newly proposed, withheld, needs review, withdrawn out of scope, target changed,
       applicability / obligations / eligibility changed, conflict new / resolved, outcome changed)
       with the reasons responsible. A candidate that needs an unrecorded KG answer is reported as
       incomplete with the reason; no counts are invented. Nothing is written.
     - View 4 compares A (compiled baseline) with B (the reviewer-drafted refinement) through the
       existing A/B mechanism, driven by the backend's differences; radial positions, petals and
       scales are unchanged (tested by comparing every glyph transform and petal path). A petal
       whose occurrences all differ has a solid outline, a mixed one a dashed outline.
     - "Review refinement in View 3" drafts the action on the challenge and opens a review box at
       the top of View 3 (provenance, exact change, predicted impact). "Authorize refinement"
       saves an interpretation refinement as a new version (proposed by the reviewer, answering the
       challenge) and approves it — approval marks the challenge authorized with that version — or
       saves the drafted decisions and resolves the challenge; then it recompiles. Recompiling reads
       the earlier compilation's recorded answers first (ChainKG), so the authorized consequences
       are traceable to the exact version and the evidence they were previewed on.

## 2026-11-05 — Teach by examples; BioDivTab; table dataset audit

261. **Teach by examples is a second way to author the same convention, not a second rule engine.**
     - View 3 A "Teach by examples" lists the case's real occurrences in their context (a text
       mention in its passage with its document; a table cell with its header, row neighbours,
       table id, row and whether the table is a collected original or an augmented variant). The
       reviewer marks each as Applies / Does not apply / Unsure, singly or for checked rows, and can
       import the cross-view selection (View 1 patterns, View 4 petal / Shift-click selection, the
       selected mention), whose origin is recorded with the mark.
     - Examples only help write the existing structures: a ConventionDraft and an
       InterpretationBody (WHEN = `applies_when`, THEN = `target`, EXCEPT = `outside_scope` and
       occurrence `exceptions`). The structured controls offer the closed field and operator sets of
       interpretation.py; no JSON or pattern is needed, and the JSON editor stays as "Advanced".
       The convention text is composed from the structure (each clause is the exact wording written
       into the text the reviewer authorizes), so grounding is checkable; agent assumptions keep
       their own clause and stay visible as inferences.
     - `POST /cases/{id}/examples/scope` reports, per condition, the occurrences it matches (or
       cannot read) and how many marked examples it keeps or loses; `suggest-scope` is a
       DETERMINISTIC, label-blind suggestion (one context condition with the fewest values that
       keeps every "applies" and drops the "does not apply" examples; then an outside-scope
       condition; then named exceptions for negatives identical to a positive in every field). It
       never suggests a target and is not a confidence. `suggest-convention` asks the compiler agent
       (prompt `convention-compiler-v2+examples-v1`) with the examples' label-free context; 503 when
       no agent is configured, nothing stored; the agent may not name exceptions. A body is recorded
       as the agent's only if it is structurally the server's own suggestion (by id), otherwise as
       the reviewer's edit of it; a client cannot claim agent authorship.
     - `POST /cases/{id}/convention-drafts/preview` evaluates the unsaved draft exactly as a
       compilation (same `evaluate`, current saved decisions, other approved conventions) and returns
       it with each example's agreement; it writes nothing to the database (KG answers are cached in
       memory for re-previews; with REFERENCE_KG_REPLAY they come from the recorded snapshot). View 4
       and the dock show it as "What-if preview · not authorized" against the saved plan; it cannot
       be challenged until authorized, and it is withdrawn when the builder closes.
     - Authorization is explicit, needs a current preview and a reason, and is the existing
       lifecycle: the convention is recorded (v1) and authorized (v2), and the interpretation is
       PROPOSED against v2 with the marked examples stored as provenance (`examples` on the
       interpretation payload, carried to every later version, kept through edit and undo). The
       interpretation still needs its own approval; compiling proposes repairs; nothing is applied.
       Everything is validated before the first write.

262. **A target constraint may compare text (a taxon name).** `compare: "text"` reads a field as
     text (`parse: "text"`, bounded to 120 characters) and checks it against the entity's string
     statements (case-insensitive equality), e.g. P225 (taxon name) from the cell. Retrieval adds a
     string triple to the SPARQL query; no operand is executed.

263. **BioDivTab is integrated as a governed table dataset (planner manifest `biodivtab-r3`).**
     - Cells come from the ingested benchmark tables with the benchmark CSV's own header row
       (verified equal to the ingested columns); whether a table is a collected original (from the
       `input_data` workbooks) or an augmented variant is checked and recorded per cell.
     - The working annotation is the stored `gpt-5.6-terra` CEA run (Wikidata). An undocumented
       interactive-session run on another table is excluded. The run stored one candidate per cell
       (its own link) and there is no KG candidate cache for these values, so View 3 B can only
       keep, set NIL or mark "not in the knowledge base"; other targets come from a convention's
       Wikidata retrieval (e.g. the rank convention: P225 from the cell, P105 from the column
       header). The case is selected label-blind (a value the run links in ≥ 2 columns or tables).
     - The CEA ground truth is written only to `app/evaluation/gold/reference_planner/`; no
       reviewer-visible case, response or prompt contains it (tested).
     - The manifest id differs from the legacy table workspace's `biodivtab` key, so
       `?dataset=biodivtab-r3` opens the planner and `?dataset=biodivtab` the legacy workspace.

264. **Table dataset audit, and what is not integrated.**
     - Dataset picker: text datasets, table datasets (BioDivTab), then the legacy table workspace.
       MAmmoTab and MAmmoTab25 are development fixtures: not listed unless open; their fixtures and
       routes are unchanged.
     - Tough Tables (Wikidata split, `ToughTablesR2-WD`): listed and loaded in the legacy
       workspace, but it has no baseline annotation run (only targets and ground truth), so there is
       nothing under repair. Using its ground truth as the working annotation would make gold the
       prediction, which is not allowed; the governed workflow therefore needs a new, documented
       annotation run first. Not integrated in the planner.
     - TabEL / WikiTables: no data is present in this repository; integrating it would need the
       corpus and a baseline linker run. Assessed only; not integrated.

## 2026-11-05 — Finalization: View 3 composer, live interpretation, challenge → AI revision

265. **View 3 A defaults to a concise composer; B is collapsed.** One intent sentence, optional
     Applies / Does not apply chips (the selected occurrence, the cross-view selection, or the full
     list on demand), "Interpret with AI" (the convention compiler, explicit, nothing stored), a
     readable WHEN / THEN / EXCEPT summary, details behind "Edit details" and JSON behind
     "Advanced". A step strip (Describe → Interpret → Preview → Authorize → Approve → Compile) and a
     "Next:" line say what is required; the interpretation card says the same for approve / compile.
     The five-field editor stays as "Full text editor". B (one-off decisions) opens on request, on
     View 4's "Refine decision" or a verification amendment, and whenever a decision draft exists.
     Authorization, approval and compilation are unchanged; nothing is approved implicitly.

266. **The compiler feeds validator rejections back once.** The structured-output schema cannot
     express the body's cross-field rules; the first live call (gpt-5.6-sol, reddit-el-administration)
     returned a field-to-entity constraint without a map and failed validation. A rejection now uses
     the compiler's single retry, like ungrounded clauses; a second invalid answer is reported (502),
     never repaired. A live, structurally valid interpretation is not evidence of faithfulness: the
     recorded run overfit scope to example phrases and used P6 (head of government) = Donald Trump,
     which Wikidata resolves to two non-presidency items, so nothing was proposed.

267. **A View 4 challenge can inform an AI revision (explicit, optional).**
     `POST /challenges/{id}/agent-revision` (outside scope, wrong target) sends the convention, the
     current interpretation, the challenged occurrences' label-free context with their current link
     and proposal, and the reviewer's feedback to the same compiler (`+revision-v1`). Nothing is
     stored; reviewer exceptions are kept. The option is previewed with the existing what-if and
     authorized in View 3 like any refinement; the saved version records the agent as its author
     only when it is the server's own suggestion, unchanged. No loop runs on its own; the planner is
     unchanged.

268. **MSNBC and Reddit cases are re-selected label-blind; the gold-selected populations are removed
     (supersedes "Known bias, kept" in 244).** View 1's opportunities must not benefit from
     information a reviewer would not have, or a study of discovery measures the benchmark, not the
     system. `build_text_dataset_fixtures.py` now runs with its default label-blind rule, unchanged
     from 244 and fixed before these results were seen: surfaces with >= 3 mentions, ranked by
     (links off the surface's most frequent link + low-confidence links + NIL among links) x
     log2(1 + documents), top 15.
     - MSNBC: 5 surfaces are eligible (was 11 cases). alabama, new-york, miami and diaz stay; sharp
       is new; lsu, pfeiffer, rohling, saban, shehadeh, tide and washington score zero (ReFinED links
       them consistently and confidently) and are removed with their withheld gold.
     - Reddit EL: people, he, movie, country and money stay; it, they, game, history, him, years,
       women, life, man and love are new; administration, american, americans, film, germany, guns,
       investigation, president, russian and trump are removed. The new populations are mostly
       pronouns and generic nouns: real AI inconsistencies (ReFinED links "he" to Bai He, "they" to
       Scientist), kept as selected rather than filtered after seeing them.
     - Kept cases differ only in `provenance.selection`. Context maps were rebuilt; local bridged
       regions of kept cases need `refresh-planner-regions` (their digest covers provenance).
       Regions of removed cases stay in a local database, unlisted. The new cases do not overlap
       the recorded verification / intent-vs-factual evaluation populations.
     - Still not label-blind: mention spans come from each dataset's annotation (MSNBC gold spans,
       the Reddit annotators' span union), i.e. linking with given spans. The AIDA cases remain
       hand-picked development stress tests whose two references are reviewer-visible; they are
       demonstrations, not discovered opportunities.
     - Tests and e2e that used msnbc-saban / reddit-el-administration now use msnbc-alabama /
       reddit-el-country (a recorded "sovereign state" Wikidata search replaces the Trump-presidency
       search for the off-list retrieval journey).

## 2026-11-06 — Views 3 and 4 rebuilt around counterexample-driven boundary refinement

269. **View 4's refinement encoding reads only the backend's what-if diffs.** A previewed
     refinement (B) gives each occurrence one role, from `refinement.py` `what_if` diffs and the
     challenge's own occurrence ids (`consequenceModel.ts` `refinementRole`), never from positions,
     similarity or a threshold: *challenged*; *no longer repaired* (eligible → not eligible);
     *newly repaired* (not eligible → eligible); *no longer governed* (B takes it out of the
     convention's scope although no repair was proposed either way, e.g. it already had the target);
     *other change*. "No longer governed" is kept apart from "no longer repaired" because the genuine
     AIDA England case showed that a reusable restriction mostly changes the scope of occurrences that
     were not going to be repaired: calling them withdrawn repairs would overstate the consequence.
     Roles are halos on stable Context positions, dashed links from the challenged occurrence to each
     other changed one, an outlined petal with "+N changed by B", and a strip legend whose counts are
     the diff ids. A match is the planner applying the stated condition, not a check of semantic
     correctness; every occurrence card says so. (The roles and their drawing are revised by
     decision 274: two tiers, repair change and scope only, and a separate challenged mark.)
270. **View 4 is one field, one strip and one task panel.** The tabbed inspector, the tool rail and
     the experimental "Worth a look" list are removed. The fixed-height panel shows the selected
     occurrence (context, current → proposed, its repair status, one primary "Challenge this repair"
     with "wrong target" / "not enough evidence" as secondary kinds), a petal, the challenge workspace
     (A: exact exception, B: a reusable rule chosen among the backend's suggested conditions, or an
     AI-revised reading on request; "no reusable rule" when the backend derives none), or what B
     changes by context group. Its footer is the what-if history (Original → B1 → B2 …), real previews
     scoped to the challenge; selecting one restores it, nothing is authorized there, and "Review for
     authorization" drafts the chosen one on the challenge and opens View 3. The challenge is recorded
     once, by View 4, when its kind is clicked (a panel that remounts never records a second one).
271. **View 3 has two states.** A, define intent: one sentence, "Interpret with AI", the proposed
     reading as WHEN / THEN / EXCEPT (marked as a proposal; Wikidata checks folded), "Explore
     consequences", then "Adopt this convention" (authorize the text with a reason) and "Approve this
     reading". Approving a reading now also compiles it, because compiling is computation (KG checks
     and the planner's proposal) that saves no decision; the convention text and its reading remain
     separately authorized. One-off correction is a header segment ("One mention"); examples and the
     full text editor are secondary disclosures. B, review refinement: why (the challenged
     occurrence in context), the original reading with the refinement's additions marked, the
     planner's impact split into challenged and not challenged, the required acknowledgement of
     every additional occurrence, and a required reason, which is recorded on the new interpretation
     version (or the drafted decisions). The original convention is a read-only tab beside it.
272. **Legacy and duplicated controls leave the governed views.** The governed View 3 no longer
     offers the legacy entity correction (machine-boundary propagation); non-governed regions keep
     it. The plan dock under View 4 is one line (state, versions, "Apply repairs · not available");
     its counts and A/B provenance remain for assistive technology, since View 4's strip shows them.
     The convention badge reads "Authorized" instead of "Authorized · not compiled", which was false
     once its reading was compiled.
273. **Known gap, not changed here: the convention compiler sends case context to its provider.**
     The evidence detective refuses reference-planner cases ("licensed Reuters text … never sent
     out"), but `compiler.propose` and `agent_revision` send label-free context of AIDA occurrences
     when "Interpret with AI" or "Ask the AI instead" is used with a configured key. The redesign's
     browser walkthrough therefore ran with no key and wrote the reading by hand. Whether the same
     policy should guard the compiler is a data-licensing decision for the project.

## 2026-11-07 — The counterexample mechanism, made visible

274. **Three tiers on the field, and every suggested condition shows what it reads.**
     - *Tiers* (`consequenceModel.ts` `changeKind`, `refinementMarks`), still read only from the
       backend's what-if diffs: a **repair change** (a repair withdrawn, newly proposed or
       retargeted: the annotation outcome differs) is a solid filled ring with a solid link from the
       challenged occurrence; a **scope-only change** (B takes it out of the convention's scope, or
       changes its review status, conflicts or obligations, with no repair before or after) is a thin
       dashed ring with a dotted link; **unchanged** occurrences fade. *Challenged* is a separate mark
       (a reticle, unlike any outcome or change ring) drawn around whichever tier its own change has.
       Marks sit in their own layer above all glyphs, so a stacked cluster never hides them, and the
       glyph order (and Context positions) never change. The strip groups counts by tier
       ("1 challenged | Repair changes 3 no longer repaired | Scope only 1 leave the scope | 36
       unchanged"); the planner's own totals stay for assistive technology only while a refinement
       is shown. Petals say "+2 repair · +1 scope only".
     - *Conditions are candidate reasons, never reasons.* `refinement.suggestions` now returns, for
       each scope restriction, its `basis` (document metadata, a value in the same table row, or a
       neighbouring word) and, per affected occurrence, the `evidence` it matched (the value, and for a
       neighbouring word the source excerpt around it). View 4 states the condition in plain words
       beside the challenged occurrence ("B · not when the next word is “s”"), and lists each other
       affected occurrence with the matched value highlighted in its own source ("England **'s**
       opening World Cup qualifier…", "Year 2018 · AL West: **Houston**"). The B card, the occurrence
       card and View 3's refinement review all say what the condition reads and that a shared value is
       not evidence it is why the repair is wrong; a neighbouring word "matches spelling, not meaning".
     - *Why:* in the genuine AIDA England case the suggested restriction is the possessive "’s", and
       in MAmmoTab Los Angeles the 2017 challenge's broadest suggestion is "the row's AL West is
       Houston", a coincidence of four rows that withdraws three season repairs and takes a held-back
       cell out of scope. Both are lexical or tabular coincidences; presenting them as a "general rule"
       without their basis would invite authorizing them as conventions.
     - *Proposed-entity grouping, verified in a browser on MAmmoTab* (17 proposed repairs, each to a
       different season entity): 19 petals, each holding exactly one backend destination, with no
       destination split; under the Houston refinement the three withdrawn repairs join the
       "Los Angeles Dodgers" petal (19 → 16 petals). Context positions are identical before and after
       every switch. In Context mode the four Houston rows sit almost on top of each other (adjacent
       rows of one table have near-identical context), so the field shows *where* the rule reaches
       (one table, one spot) and the list shows *which* rows; zoom separates them.

## 2026-11-07 — Proposed-entity transitions that show consolidation and splits

275. **Proposed entity shows where each group's occurrences come from; a broad one-off override says what it is.**
     - *Origin bands* (`consequenceModel.ts` `proposedEntityItems(…, other)`, `originBands`): while A and B are
       compared, every occurrence also carries its group under the *other* candidate (read from the two planner
       results only). Inside each target petal, occurrences are ordered by that origin (largest first, ties by key;
       an optional `layout_rank` the layout engine sorts by before context distance), so each origin is one
       contiguous band. A rim arc per band, coloured by the origin's target, holds exactly those glyphs, and the
       petal label reads "25 · from A: Money 19, NIL 3, United States dollar 3". Context positions are untouched;
       glyphs keep stable identity and move with the existing 650 ms transition.
     - *Selecting a target group* opens its inspector with the context groups it comes from and its origins under
       the other candidate; "See them in Context" switches layout and keeps exactly those occurrences highlighted.
     - *Broad one-off decisions* keep their versioned semantics. Their preview now says "A one-off override, not a
       convention. It sets 25 “money” mentions to United States dollar in 7 subreddits, whatever their context",
       and "Specify when it applies instead" discards the unsaved draft and opens the convention composer with a
       starting sentence ("“money” links to United States dollar when "). Nothing is saved or converted.
     - *Measured on the genuine Reddit "money" case* (browser walkthrough, test backend): the every-mention
       correction to the US dollar changes 22; Proposed entity A is Money 19 / United States dollar 3 / NIL 3, B is
       United States dollar 25 with bands Money 19 · United States dollar 3 · NIL 3. A reviewer-authored
       convention with the same target (`tests/fixtures/conventions/reddit-el-money.json`, recorded Wikidata
       answers) compiles to the same 22; challenging an r/Economics repair and previewing the suggested metadata
       restriction "subreddit is Economics" withdraws 8 repairs and takes 2 out of scope, and the USD group splits
       into United States dollar 17 and Money 8 (whose band reads "from A: United States dollar 8"); authorizing
       it recompiles to 14 changed, 11 retained. Glyph motion is modest (A→B: 16 of 25 move more than 10 px, median
       15 px; for the split: 7 of 25, median 3 px), because occurrences keep their context radius and the large
       petals occupy similar angles: the consolidation and the split read mainly from petal boundaries, rim bands
       and labels, not from long glyph paths.


276. **Views 3 and 4: one visible line per question (what changed, why it matters, what next); the rest under Details.**
     View 4's strip is one sentence from the backend's counts ("22 would change · 3 stay as they are"; under a
     refinement "8 repairs prevented · 2 more outside scope · 15 unchanged", never counting scope-only changes
     as repairs). Petal outlines, context links and outcome rims recede (rims fade under a refinement), the
     repeated "differs" ring is gone from Proposed entity, and the target-group card shows its sources and
     origins with the occurrence list on request. View 3 shows a plain WHEN / THEN / EXCEPT (one line flags an
     assumption not in the text); quoted clauses, Wikidata checks, abstain, assumptions, versions, edit/undo,
     recompute and convention metadata are in a single Details. The refinement review is Your convention →
     Proposed change (with its basis on one line) → impact → acknowledgement, reason, Authorize; both readings
     and provenance are in Details. Approval, acknowledgement, reason and authorization checks are unchanged.

## 2026-11-07 — Reliable intent-to-repair compilation

277. **Wikidata answers are cached per entity and per property; the compiler's target relations are checked
     against Wikidata before a reading is offered.**
     - *Cache* (`kg.py`): a snapshot records, per entity, which properties were read (`fetched`). A statement
       missing from a read property is a confirmed absence; a property never read is unknown. Live caches
       (draft previews, recompilation over an earlier snapshot) fetch it; a pinned replay (what-if over a
       compilation) reports it as a knowledge-graph gap and the preview says it is incomplete. Snapshots recorded
       before `fetched` existed replay exactly as pinned; chained to a live KG they trust only the statements
       they hold. A compilation's snapshot is never altered; a recompilation records its own.
     - *Why:* in a live session, previewing the AI's P2378 reading cached the US dollar's statements for P2378;
       the corrected P562 reading then reused that entry and reported "no P562 statement" (0 repairs until restart).
     - *Relation check* (`compiler.py`, explicit AI actions only): each target constraint's property must have the
       right datatype, and some entity of the target type must actually have it with the named value; a target
       whose fixed or field-mapped values never single out one entity is ambiguous. On a failure the agent is
       asked once more with Wikidata's own evidence (the properties that do link the target type to the value,
       or the actual matches and their types); a relation still unsupported is returned in the provenance
       (`unsupported`, plain message and technical detail; `relations_retried`), never passed off as confident.
       The prompt (convention-compiler-v3) adds: one entity per occurrence; "P31 = a class" singles nothing out;
       "except … where it means something else" is an outside-scope condition.
     - *View 3* shows such a reading with one sentence ("This reading would repair nothing: …") and "Revise
       interpretation"; property ids are under Details. View 4 is unchanged.
     - *Measured live* (gpt-5.6-sol, live Wikidata, Reddit "money"): the broad sentence compiled to 22 proposals
       in 4 of 5 samples (one via the grounded retry) and was reported unsupported in the fifth; the revised
       sentence ("…except in r/Economics, where money is the general concept") failed silently in 4 of 5 samples
       before the field-map check and prompt change, and compiled to 14 proposals (8 r/Economics repairs
       withdrawn) in 6 of 6 after (3 via the retry).

278. **View 4's lower panel is one Context × Outcome matrix.** Rows are the currently selected grouping from the
     shared dataset adapter (a metadata feature, the source document/table, or the computed "Similar context"
     groups), unfolded and keyed by group value (two documents with one title stay apart; an occurrence without
     the feature is "(none)", never guessed). Columns are mutually exclusive, per occurrence: under a refinement,
     the backend's exact what-if diff (repair change vs scope only); otherwise A → B (or now → proposed) — a repair
     change when the resulting annotation differs, scope only when it stays but the outcome differs (held back,
     conflict, unresolved), else unchanged. Cells are shaded by count (relative to their column; unchanged recedes
     in grey), print the exact count, show count and share on hover, and highlight exactly their occurrence ids on
     click; "Inspect affected mentions" lists them on request. The entity-transition and context-bar charts are
     replaced; the strip above remains the impact summary and legend. Verified cell by cell against backend
     outcomes on Reddit money (by subreddit), AIDA England (by desk and by document), MSNBC Alabama (by document,
     a one-off A/B) and BioDivTab Actinobacteria (by table, column header, table source; computed context groups
     verified by totals only).

279. **A convention may NAME its target entity; a described target must still single one out.**
     - *Why* (Reddit "people", live): "The generic plural "people" links to people (Wikidata Q2472587) …" gave
       0 repairs, 58 of 58 in scope. The target language could only DESCRIBE an entity (a type plus relations that
       match exactly one Wikidata item), and nothing singles out Q2472587 that way (Wikidata types it as a "name").
       The AI wrote "P31 = Q2472587" (matches 5 ethnic groups) or "a group of humans that is a group of humans"
       (thousands); the relation check reported it, the retry could not fix it, every occurrence abstained.
     - *Now* (`interpretation.TargetRule.entity`): a target either names one entity ({id, label}) or gives
       constraints (at least one of the two). A named entity is proposed as named, without a Wikidata search, and
       only when Wikidata's own label for that id matches the label it is named by (a mistyped or invented id is
       never proposed; the reason is shown). Its own statements are then verified like any proposal: an "identity"
       obligation (basis: the convention) plus any type or constraint the reading states. Described targets
       (years, field maps, the current link) are unchanged.
     - *Compiler* (convention-compiler-v4): a fixed entity is named, not described; the relation check verifies a
       named entity's label, type and stated relations on Wikidata and retries once with the actual values.
     - *View 3*: the reading shows "the named entity people (Q2472587)" with a Wikidata link; the builder has an
       optional "is Q… / label" row, so a named target needs no constraint.
     - *Measured* (live, gpt-5.6-sol, localhost UI): both sentences, with and without the QID, compiled to the named
       entity with no retry; View 4: 22 would change (NIL → people), 36 stay as they are.

280. **View 2's candidates are a vertical bar chart.** One column per entity, left to right by descending stored
     score, each bar's height its stored score from a shared zero baseline on the source's own scale (axis maximum
     printed; each value printed above its bar; no rescaling). The current link is in the interface blue; identical
     titles show their Q-id under the name. The seven leading candidates are shown, the rest on request. Bars grow
     up from the baseline on mount (staggered 50 ms, 800 ms ease-out, values fade in after; none under reduced
     motion). Hover shows id, score and rank; click pins the details. The ranked-list fallback (rank-only, missing
     or single scores) is unchanged.

## 2026-11-11 — Intent-grounded, counterexample-guided contextual repair (P1 → P2 → planner → P3)

281. **Contextual repair inference is a bounded stage between the compiled reading and the deterministic planner
     (`reference_planner/contextual.py`); the planner still decides.**
     - *Why.* Reddit "money" compiled to 22 US-dollar repairs for a convention that meant currency, "he" (42 in
       scope) could never resolve its referent, and "people" either abstained everywhere or linked every occurrence:
       the script-only pipeline evaluates predicates without reading what each occurrence means.
     - *P1* (`compiler.py`, prompt convention-compiler-v5): the reading keeps what no predicate can express as
       `semantic_requirements` (applicability / target / exclusion / abstention, each quoting the convention) instead
       of weakening it, and a target may be `contextual` (the referent is read from the occurrence's own context)
       besides named or described. Explicit requirements and assumptions stay apart; nothing invents policies,
       exclusions or property ids.
     - *P2a assess*, per in-scope occurrence, in batches of 8 with structured output: applies / does_not_apply /
       uncertain, the contextual meaning, exact quotations (checked against the source; invented ones are dropped,
       and an "applies" with no verifiable quotation becomes uncertain), the intended target and label-free retrieval
       hints. Occurrence ids are validated; an id the model returns that was not asked is ignored; an occurrence it
       does not answer is uncertain and counted (`unanswered`). The existing annotation is sent as an unverified
       baseline; references, panels, plans and gold never are. Source text is declared untrusted data.
     - *Retrieval*: a finite candidate set, each member verified on Wikidata (label, description, P31 and the
       reading's properties): what the reading names or resolves, the linkers' candidates, the baseline, and items
       found by searching the hints (`kg.search`, recorded like every other answer); one bounded revision from the
       target description when the hints find nothing. No open-ended search.
     - *P2b select*: one id from that set or candidate_missing / ambiguous / not_applicable / insufficient_evidence,
       with grounded evidence; an id outside the set is refused and reported.
     - *Planner integration* (`compilation.py`): a contextual result can only withhold (does_not_apply →
       not_applicable with the reason; uncertain or an abstaining selection → not_eligible) or supply the target the
       obligations are then checked on. Scope predicates, saved human decisions, obligations on the entity's own
       statements and conflicts are never bypassed; a selected target that fails an obligation is not proposed. Every
       assessment carries its `contextual` axis; `semantic.status` stays not_performed: a proposal is model-supported,
       never verified. `summary.why_no_repairs` groups the actual reasons (with ids) when nothing is proposed.
     - *Governance of the call.* The stage runs only when the compile or draft preview asks for it (`contextual: true`;
       View 3 asks when `GET /compiler?case_id` says it is available) and only when the dataset manifest's
       `provider_inference` allows sending its text to the provider (Reddit, BioDivTab, MAmmoTab) or the project
       authorizes it explicitly (`REFERENCE_PROVIDER_AUTHORIZED_DATASETS`; AIDA/Reuters and MSNBC are restricted):
       otherwise the deterministic pipeline stands and the compile reports the limitation. No compile reaches the
       provider as a side effect.

282. **Every contextual judgment is pinned and keyed; stale judgments are re-asked, never reused.**
     - A compilation's snapshot holds each occurrence's result with its dependency key (model, prompt versions,
       convention text, the reading's *semantic key* — target, requirements, abstention, assumptions, summary; not the
       scope predicates — the occurrence's source context, its baseline, the human examples) and, for a selection,
       the candidate set with its KG evidence. Reads and what-ifs replay it offline; the searches and facts the
       candidates needed are pinned with the KG answers.
     - A what-if over a refined reading reuses the pinned judgments when the semantic key is unchanged (a scope
       restriction or exception), and otherwise says they are stale: with `contextual: true` and a provider it
       re-evaluates exactly the in-scope occurrences (an explicit "Preview"), else the preview is incomplete. A
       recompile seeds the process cache from earlier compilations of the interpretation, so unchanged questions are
       not asked again (26 of 26 reused in the test). `REFERENCE_CONTEXTUAL_REPLAY` replays recorded answers by key;
       an unrecorded key is reported (incomplete under what-if), never a false absence.

283. **P3: at most one reusable semantic refinement from a confirmed counterexample, checked before it is offered
     (`refinement.agent_revision`, prompt counterexample-refinement-v1).**
     - Input: the convention and reading, the challenged occurrences in native context with the original outcome and
       its contextual reading, the challenge kind and feedback, the accepted ("applies") and rejected examples, the
       authorized exceptions and earlier authorized challenges, and the fields and operators predicates support; never
       eligibility reasons (they may name a human reference), references, panels or gold.
     - Output: `no_generalization` (with why the reading included the occurrence and why no distinction is supported)
       or a whole refined reading changed as little as possible: a condition, a semantic requirement, or (wrong target)
       a target rule. New elements carry the challenge as origin; the reviewer's exceptions are kept; a reading
       returned unchanged is no_generalization.
     - The *contrastive check* runs on the exact what-if: addresses every challenged occurrence; preserves the
       explicitly accepted positives (unreviewed annotations are not positives); new elements are grounded (a quoted
       clause or the challenge); executable (validated for the case); and the preview partitions the exact ids into
       repair changes, scope-only changes, unresolved or conflicted, and unchanged. `supported` is the conjunction and
       the reasons are listed; nothing is scored or ranked. The backend's exact exception (A) is always offered
       independently; the deterministic shared-context suggestions remain, each with its basis.
     - Wrong target: `POST /challenges/{id}/reassess-target` re-reads the challenged occurrences in context with the
       reviewer's feedback as an explicit constraint and the rejected target excluded from the candidates, and
       returns per-occurrence explicit_label drafts to preview, never a convention change.

284. **Views 3 and 4 stay as they were; the contextual reading is one line where it matters.**
     - View 3: the reading gains a "Meaning" row (the semantic requirements) and says when a target is read from
       context; the approved line adds "read in context: N apply, M do not apply, K uncertain" or "not read in
       context: reason" with one "Read in context" action; each assessment under Details shows its reading, quotation,
       candidates and selection; zero repairs show the grouped reasons and the next action instead of an empty table.
       The refinement review shows the semantic distinction and the check's verdict (or its reasons) above the impact;
       unresolved outcomes are counted apart.
     - View 4: the occurrence card reads "In context: applies — … → Donald Trump (3 verified candidates)" with the
       quotation, or "does not apply — …", or "no target: ambiguous"; the B card shows P3's distinction, the change in
       words and the check; "No reusable rule is supported" keeps A; wrong-target challenges offer "Reassess in
       context", whose candidate joins the target choice with its evidence. The matrix's empty state explains zero
       repairs. No new view, control row, chart or slider.

285. **Measured (live gpt-5.6-sol, live Wikidata, 2026-11-11; post-hoc comparison with the WITHHELD gold is offline
     evaluation only and never reaches inference; `docs/reference-planner/contextual-validation.md`).**
     - A (context-dependent target), Reddit "he": script-only 0 of 42 (the target is contextual); contextual 24
       proposed (22 agree with the annotators' label, 2 do not), 12 do not apply, 6 abstain. A (applicability), Reddit
       "money… when it refers to US currency": script-only 22 US-dollar repairs; contextual 1 (23 do not apply).
     - B (counterexample refinement), Reddit "people", challenging "Get a grip, people." as a vocative with two
       accepted examples: P3 proposes one exclusion requirement (vocative address), the live re-evaluation withdraws
       the challenged repair, keeps both accepted examples, and changes 7 occurrences the reviewer did not inspect
       (2 repair changes, 6 scope-only, 0 unresolved): supported, and every id is listed for acknowledgement.
     - C (no valid generalization): the same case with "citizens of one country" on an occurrence whose text does
       not say so, and Reddit "he" with "a person the comment never names": P3 returns no_generalization with its
       reason; the exact exception remains the offer.
     - D (zero repairs), Reddit "people": the earlier described-target reading abstained with "no target
       established"; the named reading proposes 22 script-only and 19 in context (4 do not apply, 4 uncertain, of
       which 3 where the baseline agrees with the annotators). The reason line replaces the empty chart.
     - E (regression): the recorded Reddit "money" fixture still compiles to 22 and BioDivTab Actinobacteria to
       52 of 52 under both pipelines.
     - *Limits.* Re-evaluating a changed requirement re-reads every in-scope occurrence, and the model's variance
       between reads appears as additional changes (the 7 above); candidate search by hint over-fetches (bounded at
       12; P2b still chose correctly); the compiler's own prompt still sends label-free context for restricted datasets
       (273) while the contextual stage refuses them; nothing here is a correctness guarantee.

## 2026-11-11 — Research-validity audit of the contextual pipeline (before freezing for evaluation)

286. **Script-only and contextual results are reconciled on one snapshot; every occurrence has one outcome class.**
     `backend/scripts/contextual_audit.py` replays both pipelines offline on the same convention, reading, pinned
     Wikidata snapshot and recorded model answers (0 unanswered, 0 KG gaps) and classifies each occurrence once
     (out of scope, proposed repair, already the target, does not apply in context, needs review, abstains: uncertain /
     no candidate selected / no target resolved, obligation, human-governed); `docs/reference-planner/contextual-audit.json`.
     Reddit "people" gave 0 repairs under the earlier DESCRIBED reading ("P31 = people": Wikidata returns 5 entities, so
     every occurrence abstains; reproduced live and pinned) and 22 under the NAMED reading (decision 279); the 22 is
     the script-only baseline of the named reading, not a change in the planner.

287. **Reddit "he" agreement is restated: the held-out reference covers 3 of 42 occurrences, and none confirms a proposal.**
     The dataset's held-out reference is the 2-of-3 annotator majority. 38 of the 42 "he" spans were marked by one
     annotator only, so the benchmark's own majority does not link them; "22 of 24 match gold" (decision 285) counted
     agreement with a single annotator's vote and is withdrawn as a gold claim. Of the 3 majority-labelled
     occurrences: `dxh7o21:0` is an incorrect proposal (Sean Hannity from the thread title; majority: Michael
     Avenatti); `epbiabg:2` and `es85eci:1` are withheld because their span is "he" inside "the president" / "the
     mayor" (the majority label belongs to that noun phrase). All 12 "does not apply" judgments are exactly the 12
     spans that sit inside a longer word (span misalignment in the population: "t[he]", "w[he]re", "w[he]n"). Gold is
     read only by the audit and validation scripts after inference (`tests/test_gold_isolation.py`).

288. **A refinement that only ADDS requirements re-checks only what it added (`contextual.added_requirements`,
     `check_added`; prompt contextual-requirement-v1).**
     - *Why.* Re-reading the same 58 "people" occurrences with identical inputs flips 7 and 9 applicability judgments
       (`contextual-variance.json`); the 7 "additional affected" occurrences of the first Case B run are all in that
       unstable set, and that run also compiled its baseline before the accepted examples were set. Those differences
       were not attributable to the vocative requirement.
     - *Now.* When a candidate reading differs from the pinned one only by added applicability, exclusion or abstention
       requirements (and the examples are unchanged), every pinned judgment is kept; a judgment that did not apply stays
       (an addition can only narrow); each that applied is asked only whether the addition excludes it (an exclusion
       needs a verified quotation, else it is uncertain). Any other change (target, an existing requirement, summary,
       abstention text) re-reads every in-scope occurrence and the preview says so (`re_inference: full`). The recompile
       after authorization reuses the same checks, so the authorized result equals the previewed one (0 new calls).
     - Under replay, missing recorded answers never read as abstentions: the stage is reported as not run for that
       reading ("no recorded contextual answers for N occurrence(s)") and the deterministic result stands, a what-if says
       it is incomplete, and an unrecorded P3 request is refused rather than sent live. View 3's authorization
       recompiles in the mode the preview used.

289. **Restricted text never reaches the provider from P1 or P3.** For a dataset whose manifest restricts provider
     inference (AIDA/Reuters, MSNBC) and that the project has not authorized, "Interpret with AI" sends only the
     reviewer's convention and the field names (no surface, context, feature value, current link, example or
     challenged occurrence; provenance `context_withheld`), and the P3 refinement is refused (503) with the exact
     exception and the suggested conditions remaining; View 4 does not offer "Ask the AI instead" there. Writing the
     reading by hand is unchanged. This closes the gap of decision 273.

290. **Case B, re-run as the interface runs it (`scripts/record_people_walkthrough.py`, browser:
     `e2e/people-walkthrough.spec.ts`).** Accepted examples `dtjksyp:0` and `dvgy2la:4` set at authoring; baseline 17
     repairs (48 apply, 6 do not apply, 4 uncertain). Challenging `reddit:post:7p0qjq:1` ("Get a grip, people.") with no
     feedback text, P3 adds one exclusion requirement (an audience directly addressed as "people" counts as a specific
     group); 48 applying judgments were checked (47 not excluded, each with a reason), 10 kept; the partition is 1 repair
     change (the challenged occurrence), 0 scope-only, 0 unresolved, 57 unchanged; authorized: 16 repairs. Limits: no
     other direct address occurs among the 58, so the rule's generality is untested on this population; the held-out
     majority links this very occurrence to *people*, so the refinement departs from the benchmark's annotators; and
     P3 justified it by widening the convention's "specific group" exclusion, an interpretive step the reviewer owns.

## 2026-11-12 — View 4: one encoding for current entity, repair and selection; A → B for a compiled proposal

291. **A compiled proposal is compared with the current annotations, and every glyph says current → proposed in one mark.**
     - *A/B.* A compiled proposal on its own is now an A/B comparison through the existing toggle: A "Now" (the saved
       plan: the current annotations and any saved decisions), B "Proposed". Context positions never change between them
       (MiniLM context radius and context petals are label-free). In Proposed entity, switching animates each occurrence,
       by its stable id, from its current-entity petal to the petal of its actual planner destination; occurrences that
       stay keep their group, and the petal rim shows where its occurrences come from. A petal that receives occurrences
       is outlined for 1.4 s (`overlay-arriving-*`, with its exact incoming count); no data or geometry changes.
     - *Glyph.* The core is the entity the occurrence links to now. A repair is a solid ring in the PROPOSED entity's
       colour (so a NIL core in a purple ring reads "NIL → people"); held back or unresolved is a thin dashed ring; a
       conflict keeps its split ring; staying is a faint ring. Selection is one dark ring outside every mark. Removed as
       redundant: the separate "towards" chip, the A/B dashed difference ring, the refinement fill halo (the refinement's
       own ring stays), resting context links (only the hovered occurrence's path is traced), petal difference outlines
       and the label's outcome bar (the matrix holds the outcome mix). The strip's icons are the same marks, the repair
       icon in the most common current → proposed colours.
     - *Card.* The selected occurrence shows its mention and status, Current → Proposed as the field's own marks (an
       arrow only when the planner changes the entity; a proposal outside the plan is muted with a dashed arrow; otherwise
       "stays as it is", "held back", "left unresolved"), at most two lines of its source, "Challenge repair" and "View
       source". The contextual reading, the first eligibility reason, the condition it matched, the other challenge kinds
       and the document are under Details. The hover card shows only the mention, current → proposed and the status,
       with the reason only when nothing changes.
     - *Verified in a browser* (`e2e/view4-encoding.spec.ts`, `view4-recording.spec.ts`; screenshots `view4-*`): on Reddit
       "people" (17 repairs NIL → people, one target) and MAmmoTab "Los Angeles" (17 repairs to 17 distinct season
       entities), every occurrence's petal in A equals its current entity and in B its planner destination, the repair
       rings are exactly the eligible occurrences, Context transforms are identical in A and B, the arriving counts equal
       the backend's per-target counts, and the selected glyph stays selected through the animation.

292. **View 4's lower panel is a context-to-entity repair flow (replaces the Context × Outcome matrix).**
     - *Encoding* (`consequence/RepairFlow.tsx`, layout in `flowModel.ts`, no new dependency): left, the source-context
       groups of the selected dataset grouping (the same groups and labels the matrix used); right, each occurrence's
       effective entity under the shown plan, A or B (the radial Proposed-entity grouping: the planner's destination, or
       a status group for a conflict or an unresolved outcome). A ribbon's width is its exact occurrence count; ribbons
       whose occurrences' resulting annotation differs between A and B are saturated, the rest faint; scope-only changes
       (the outcome changes, the annotation does not) stay in the faint ribbons and are counted in a small note shown
       only when there are some. Ribbon size is a count, never a correctness signal.
     - *Aggregation*: at most 7 nodes per side; the rest fold into one node labelled "+N smaller groups" / "+N other
       entities" that keeps every occurrence id (status groups are never folded into entities). Two different entities
       with one name (BioDivTab's phylum and class "Actinobacteria") keep their identifier.
     - *Interaction*: hover shows source → target and the count (and "A ≠ B"); a ribbon or node click highlights exactly
       its occurrences on the field and in Views 1–3, which persists across Context and Proposed entity; a click on empty
       flow space clears. A/B and refinements re-flow the same keyed ribbons in 450 ms (none under reduced motion); a
       transition always ends on the intended geometry. The same flow replaces the matrix in the petal inspector and
       under a refinement. When a compiled reading proposes nothing and nothing differs, the panel shows the zero-repair
       reasons instead (this restores an explanation the A/B comparison of decision 291 had hidden).
     - *Verified in a browser* (`e2e/repair-flow.spec.ts`) on Reddit "people" and "money", AIDA "England" and BioDivTab
       "Actinobacteria": each occurrence is in exactly one ribbon; its target equals the planner's destination in A (saved
       plan) and B (compiled plan); saturated ribbons are exactly the occurrences whose resulting annotation differs; a
       ribbon highlights exactly its glyphs in both layouts; the money refinement "subreddit is Economics" shows its 8
       withdrawn US-dollar repairs flowing to Money and a "2 scope only" note.

293. **The repair flow shows each occurrence's path in four columns; the exploring strip under View 4 is gone.**
     - *Columns* (`consequence/RepairFlow.tsx`, `flowModel.ts`): context group → current entity → what the shown plan
       does → resulting entity. Before anything is proposed only the first two exist. A segment groups occurrences by
       its two nodes and by whether the entity differs between A and B, so a change can be followed from its context to
       its result; every segment holds every occurrence exactly once.
     - *Outcome column*: the planner's own status (Repair, Blocked, Conflict, Unresolved). A kept occurrence says why
       only when the shown plan is the compiled proposal, from that proposal's assessment: "Already the target"
       (no_change), "Held back" (not_eligible or needs_review), "Does not apply" (not_applicable). Elsewhere (a saved
       plan, a draft, a refinement's B) a kept occurrence is "No decision", or "Already the target" when a decision
       keeps it. Each node's hover text says what it means. Nothing is inferred beyond those fields.
     - *Tracing*: occurrences highlighted anywhere (a ribbon or node click, a glyph selection, another view) are drawn as
       an exact band of their count inside every ribbon they pass through.
     - *Space*: the first and last margins are sized to the names (up to ~14 characters a line; longer names, and all
       headings, wrap); middle names sit on a white halo inside the flow. Folded context groups read "+N groups", with the
       folded names as hover text. The bottom dock's "Repair impact" line ("Exploring current annotations", or the
       shown artifact with its authorization and the disabled "Apply repairs") duplicated View 4's own A/B switch, status
       badge and counts, so in every state it is now screen-reader only (counts, version and provenance kept for
       consistency checks) and its row goes to View 4's task panel: 312 px, up from 236 px, so four columns fit. The
       legacy machine boundary keeps its own row when an entity correction opens it.
     - *Verified in a browser* (`e2e/repair-flow.spec.ts`): the same accounting as decision 292 on every segment, the
       outcome column equal to the compiled assessments occurrence by occurrence under B, the trace equal to the
       highlighted count in every segment, and the dock taking no height while exploring or showing a proposal.

294. **View 4's challenge drawer: the counterexample workflow beside the field, reachable from a draft, and faster.**
     - *Why*: the challenge controls lived in the task panel under the field and only for an adopted, compiled
       convention. After "Explore consequences in View 4" (a draft) a card said to adopt in View 3, which reviewers
       did not find. "View source" re-selected the occurrence View 2 already showed, so nothing visibly happened.
     - *Drawer* (`consequence/ChallengeDrawer.tsx`): selecting an occurrence (or several) opens a drawer on View 4's
       left that pushes the field right; it holds the occurrence card, the challenge starter, the open challenge
       (`ChallengeWorkspace`, options stacked) and its what-if history with "Review for authorization". The field
       and the repair flow below stay visible, so each preview is seen as B while the reviewer works. Escape, the close
       button or a click on empty field space close it; the field then returns to its exact layout (to within a pixel
       of re-measurement). While it is open, previews, A/B and history never move a glyph.
     - *Starting a challenge*: one of three concerns (shouldn't be repaired, wrong entity, not enough evidence) with
       icons, an optional "why" recorded as the challenge's feedback (P3 reads it when asked), then one click. The
       challenge is recorded on that click, no longer when the panel opens.
     - *From a draft*: the drawer offers "Adopt and challenge" for the draft View 3's builder previewed (published
       with that preview as `draftSource`, so exactly the previewed text, reading and examples are adopted). It needs
       a reason and performs View 3's own governed steps in order: authorize the convention, approve the reading,
       compile; then the challenge opens on the same occurrences if they are still in scope. A failure says which
       state it left. The compile reuses the preview's contextual judgments by dependency key (no model call; tested),
       so adopting takes seconds. Nothing is applied to annotations.
     - *View source*: View 2 opens the Document (or Cell) tab, scrolls the mention or cell into view and flashes it.
     - *Speed*: contextual batches (readings, choices, added-requirement checks) and Wikidata retrievals run up to
       `CONTEXTUAL_CONCURRENCY` (default 8) at once; answers, keys, pins and counts are identical to one at a time
       (tested). Live, the Reddit "money" preview went from 49.9 s to 24.7 s; the model's per-call time is unchanged.
     - *Bug found by the browser test*: challenge suggestions failed (500) when the challenged cells shared a value
       longer than an operand may be (BioDivTab's 187-character `layout`); such a value is now not offered as a
       condition and the exception and other conditions stand.
     - *Verified*: `e2e/challenge-drawer.spec.ts` (BioDivTab: preview a draft → drawer → adopt and challenge → the
       exception previewed on the field and the flow → authorized in View 3; under 10 s from the click to the open
       challenge, measured 7 s for the whole test), the updated steering, walkthrough, encoding and flow specs, and
       unit tests for the drawer, the adoption order and its failure.

295. **View 4's challenge drawer is a quiet sidebar; it does not repeat the source.**
     - *Why*: the drawer had grown into a dense panel (a source passage, help sentences under every control, long
       notes), and the passage duplicated View 2, which already shows the selected occurrence.
     - *Change*: the drawer has a title bar (what is open; Discard or close) and grouped inset sections ("What's
       wrong", "Adopt draft", "Fixes", "Preview") with short labels; explanations, cautions and model provenance are
       hover text, not paragraphs. The occurrence card shows the mention, its status, current → proposed and "View
       source"; its contextual reading, eligibility reason and matched condition are under "Why". The source passage
       is no longer rendered in the drawer. The fixes are rows of one group (A exception, B rule, Ask the AI); a fix
       already previewed shows its B chip instead of its Preview button. The rule's basis caution is a tag ("wording
       match", "shared row value", "shared metadata") whose hover text keeps the full caution.
     - *Unchanged*: the governed steps, their order, every test id and count, and what is recorded; only presentation
       and copy changed.

296. **A challenge runs straight through: the AI reads it, the fix is previewed at once, similar repairs are offered,
     and the reviewer authorizes in View 4's drawer.**
     - *Why*: the reviewer found challenging laborious and opaque. A wrong-entity fix meant choosing from a list by
       hand, "Reassess in context" printed the raw code "not run" (the convention's own reading refused the note,
       which the UI never said), authorization meant a trip to View 3, and nothing generalized: a fix changed one
       occurrence and the reviewer was never told whether others had the same problem.
     - *The AI step* (`reference_planner/assist.py`, `POST /challenges/{id}/assist`, prompt `challenge-assist-v1`)
       runs on the reviewer's Challenge click (their explicit action; never on rendering or preview), in one round of
       parallel calls: for the challenged occurrence, the entity the note names (only from its listed candidates, never
       the rejected one; when none fits, up to two Wikidata searches by name and one more choice among the verified
       items found), whether the source supports the note (with a quotation verified in the source), and a clause of
       the convention the fix contradicts (verbatim in the convention, else dropped); for up to 40 other repairs
       (same proposed entity first, 8 per call), whether the same problem holds, with a quotation verified in that
       repair's own source (a "yes" without one is "unclear" and not offered) and, for a wrong entity, its listed
       entity. The model never sees a reference label or a candidate's role. Nothing is stored. Without a provider or
       for restricted text (AIDA/Reuters) the answer is deterministic: the candidates, and as similar the repairs that
       share a context feature with the challenged one (a feature shared by more than half of the convention's
       occurrences is not offered). Under replay (tests, the browser walkthrough) an unrecorded request is never sent
       live. Measured live on the reviewer's Reddit "people" challenge: 10–12 s, 20 other repairs read.
     - *The drawer* (`ChallengeFix.tsx`): the fix (an exception; the entity, prefilled; or withholding) is previewed as B
       without a click and re-previewed on every change; "Same problem elsewhere" lists the AI's (or the deterministic)
       similar repairs, each off until ticked (recommended items still need approval), and ticked ones join the same
       exact what-if (exceptions, or reviewer decisions with their own entities). A manual Wikidata search is always
       available for the entity. P3's reusable rule, the A/B choice cards, the B1/B2 history and "Reassess in
       context" are no longer in the drawer (P3 stays in the backend).
     - *Authorization* (`governance/authorizeRefinement.ts`): a reason and "Authorize fix" in the drawer run the governed
       steps View 3's review panel ran (draft the action on the challenge; a changed reading is saved as a new version
       citing the challenge and approved; decisions are saved and the challenge resolved citing them; recompile on the
       baseline's pipeline). View 3's review panel and the hand-off to it are removed; View 3 shows the new version.
       The drawer then says what changed (repairs proposed before → after) and offers the next repair to check (one
       needing review, then one whose reading was uncertain, never one already checked). Nothing is applied to
       annotations (applying is still not implemented).
     - *Verified*: `tests/test_assist.py` (choices checked against the lists, quotations and the convention; search;
       deterministic fallback; no call for missing evidence), the counterexample unit tests, and the browser specs
       (BioDivTab drawer, steering on text and table, Reddit "money" with ticked similar repairs = the 8 withdrawn
       repairs of decision 275, the "he" contextual repair, and the "people" walkthrough on a recorded AI answer).

297. **Boundary-aware contrastive review: View 4 points to at most three occurrences worth a look before authorizing.**
     - *What*: numbered neutral pins (1–3) beside glyphs on the radial field and one control, "Review suggestions · N",
       which hides or shows them. A pin's hover text is one short reason ("Similar context, different outcome",
       "Affected by refinement", "Affected by refinement (scope only)", "Different context") and says it is a place to
       look, not a judgment. Clicking a pin selects its occurrence exactly as clicking the glyph does (the drawer opens
       with "Challenge repair" where it applies); for a contrast, the partner is ringed and linked by a dashed line while
       the suggestion is selected. No panel, list, score or slider; selecting a suggestion writes nothing.
     - *Selection* (`consequence/reviewSuggestions.ts`, pure, deterministic): contrast, after contrastive acquisition
       (Margatina et al., EMNLP 2021): pairs within each other's 5 nearest neighbours whose computed outcomes differ
       (planner outcome, proposed target, applicability, contextual reading); the proposed repair is suggested, the other
       is its partner; pairs across the repair's edge first, then by neighbour rank, similarity and id. Boundary, when a
       refinement is shown (as Nemo, Hsieh et al., PVLDB 2022, directs review to what a rule change affects): the
       occurrences it changes, repair changes before scope-only ones, never the challenged or an inspected one.
       Diversity, after coverage-based selection (Gupta et al., EMNLP 2023): the most central proposed repair of a
       context group (the field's petals) that nothing selected, inspected or confirmed covers. A greedy pass in that
       priority (boundary first when a refinement exists), then filling, skipping near-duplicates (within each other's 3
       nearest neighbours) and preferring uncovered groups within a tier; ties by occurrence id. No score thresholds, no
       training, no model call. Confirmed examples are never suggested (one may be a contrast's partner). What the
       reviewer opened counts as inspected from the next plan, refinement or challenge on, so pins never jump while they
       look. Fewer than three meaningful suggestions show fewer; none show none.
     - *Similarity* (`reference_planner/context_similarity.py`, `GET /cases/{id}/context-neighbours`): cosine of the
       context maps' cached label-blind MiniLM vectors (text: mention + sentence; MAmmoTab: the table map's vectors), used
       only when the cache's digest matches the map's corpus and encoder (a stale cache is refused; no model runs). The
       corpus helpers moved from `scripts/build_text_context_maps.py` into `context_map.py` so both read one definition.
       Without vectors (BioDivTab) the field's own context distance (token overlap) is used and the control's hover text
       says so ("shared wording"). Reference labels are never read (a test replaces every reference and the suggestions
       are unchanged).
     - *Challenge*: a suggestion is challenged through the ordinary drawer (decision 296): the explicit challenge is
       recorded, the AI step reads it, the fix is previewed as B and authorized with a reason. P3's reusable-rule
       refinement is not in the drawer since decision 296; suggestions do not change that.
     - *Validated* (`e2e/review-suggestions.spec.ts`, real cases on the test-mode backend): every contrast's two outcomes
       differ in the backend's compilation and its partner is a similarity neighbour; boundary suggestions are exactly
       occurrences the refinement changes (Reddit "money": the repair change before the scope-only one), never the
       challenged one; pins sit on glyphs and open them; a reload gives the same suggestions. A small diagnostic against
       priority-order and random picks of the proposed repairs (`docs/reference-planner/review-suggestions-diagnostic.json`):
       across five cases the selection had 0 near-duplicate pairs (random: 0.14–0.88 on average; priority order: 0–1) and
       covered as many or more context groups. This measures redundancy and coverage only, not accuracy or user benefit.

298. **Challenges run through P3's refinement workspace again; review suggestions put actionable occurrences first.**
     Supersedes decision 296's drawer flow (the AI step's similar-repair list, authorization in the drawer, "Next repair").
     - *Why*: the counterexample must reach the P3 counterexample-guided refinement, with the exact what-if comparison and
       View 3's authorization; decision 296 had replaced that with a separate drawer flow, so there were two workflows.
     - *Workflow*: a review pin only opens its occurrence; "Challenge repair" records the ordinary challenge and opens the
       refinement workspace of decision 295, restored: A the exact exception; B P3's one reusable refinement, asked as soon
       as the challenge is recorded where a provider may read the dataset (cached per challenge, never asked twice); on
       `no_generalization` only the exception is offered ("No reusable refinement: only this exception."); where P3 cannot
       run (no provider, restricted text, or no recorded answer under replay) the backend's shared-context conditions stand
       in as before. Each Preview is a what-if shown as B with its B1/B2 history; "Review for authorization" hands the chosen
       one to View 3's review panel, restored with its acknowledgement of additional occurrences and authorization. Wrong
       target stays a reviewer decision for that occurrence: the AI step (decision 296, now with `peers: false`) prefills
       the entity the note names and flags a note the text does not support or a contradicted clause; "Reassess in
       context" is replaced by it and a Wikidata search. Insufficient evidence still withholds.
     - *P3 under replay*: with a replay fixture directory, P3 is never sent live without a recording, whether or not the
       case has a recordings file (previously only when it had one), so automatic asking cannot reach a provider in tests.
     - *Suggestions*: unchanged algorithm, one ordering rule: when the plan proposes repairs, every slot is first filled
       with actionable picks (a contrast whose suggested member is a proposed repair, a repair change under the refinement, a
       repair from another context); non-actionable contrasts and scope-only changes then fill what is left.
     - *Verified*: on Reddit "people" a review pin leads to `reddit:post:7yez56:0`; with the reviewer's note P3 proposed an
       exclusion of place-bounded populations reaching `7yez56:0` and `bg3b50:3` (the exception: `7yez56:0` alone); after
       View 3's authorization the recompiled proposal differs from the earlier one in exactly those two occurrences, the
       challenge is authorized, and no annotation changed (`e2e/review-suggestions.spec.ts`, P3 answer recorded once from
       the live model and replayed).

299. **Review suggestions are marked by colour, not numbers; View 4 loses its status text; candidates are named.**
     - *What*: decision 297's small numbered neutral pins were hard to spot on the tan petals and indigo glyphs. Each
       suggested glyph now carries a translucent teal halo with a solid teal ring (`#0f766e` / `#14b8a6`), a hue no
       outcome, entity, A/B change or challenge colour uses. Until the suggestion is opened, a second ring breathes
       outwards (none under reduced motion); once opened, the halo fades. The contrast link and partner ring use the same
       teal, and the "Review suggestions" control carries a teal dot as its legend.
     - *Unchanged*: the selection, its order, the hover reason ("…a place to look, not a judgment"), clicking selects the
       occurrence, and no score is shown. The order survives in each marker's accessible name and test id; it is no longer
       drawn, since nothing depends on reading a sequence.
     - *Click-through*: the halo takes no pointer events, so a suggested glyph keeps its own click and Shift-click
       (multi-select); opening a suggested glyph opens its suggestion (a contrast shows its partner). The halo stays
       keyboard-focusable.
     - *Less text in View 4*: the "What-if preview · not authorized" state chip, the A/B description beside the A/B
       switch ("Convention draft (not authorized)"), and the "Nearer the centre: more typical context" caption are no
       longer drawn; the A/B and intent descriptions stay as hidden attributes for tests and as the switch's tooltips.
       The Sankey summary has no frame border.
     - *Legend*: no longer a collapsible box floating over the field. One entity per line (colour, name, count before
       → after), with "Review suggestions" (its teal halo, the show/hide control) at the end. It sits in a fixed-width
       column beside the field when the field area is at least 31rem wide, and in a fixed-height band under it
       otherwise (the field lays out at no less than 320px), so it never covers petals, glyphs or labels and its
       contents never move the field.
     - *Names for bare Wikidata ids*: stored candidates often carry only an id ("Q4172847"). `GET /cases/{id}` now fills
       such labels' title and description from the local entity-label store (`app/reference_planner/display.py`); the
       stored case, ids, scores and every planner, P3 or contextual request (and their recorded digests) are
       unchanged, and rendering never contacts Wikidata. `refresh-entity-labels` now also collects the planner
       fixtures' bare ids; it was run once (169 of 170 named; Q5519812 has no English label). The store is local
       (`backend/data/` is gitignored), like the context-map caches.

300. **View 2 "Usages": a context clustergram that fills View 2, before a convention is written.**
     - *Why*: a convention of the form "X when Y, except when Z" needs to show which contexts go with which entity.
       View 1's map is corpus-wide, the phrase tree is literal next/previous words, and View 4 groups by context only
       around a plan. Two earlier versions were replaced on the same day: a scatter of mentions with clustered usage
       groups (after Giulianelli et al., ACL 2020; Coenen et al., NeurIPS 2019), which repeated View 1's kind of map
       with much text and overlapping groups; and a small word × entity heatmap, which was too small to read and lost
       where in the item's contexts a word occurs.
     - *Form* (`GET /cases/{id}/usages`, `context_similarity.usages`; `source-context/UsageMap.tsx`, d3): a clustergram
       (a heatmap with a dendrogram, as in Eisen et al., PNAS 1998), with its rows drawn as small stacked streams
       (after ThemeRiver, Havre et al., InfoVis 2000) and a LineUp-style bar column (Gratzl et al., InfoVis 2013).
       - *Columns* are the item's mentions, in the optimal leaf order of a Ward tree over their cached, digest-verified,
         label-blind MiniLM vectors, so similar contexts sit side by side. The tree is drawn on top. Its cut with the
         best cosine silhouette (2 to 8 groups, each a contiguous run) shades the groups behind everything.
       - *Strip*: under the tree, one tick per mention in its current entity's colour, so a run of one colour under one
         branch reads as a candidate "when …".
       - *Rows* are context words (from each mention's own sentence; never the mention's words, English stop words or
         filler; around two or more mentions, or one when fewer than eight words reach two). Each row is a stream
         along the same axis, stacked by current entity, which swells wherever the word occurs, with one dot per
         mention. A row in one colour under one branch suggests a "when …"; a different colour inside a run suggests an
         "except when …".
       - *Bars*: on the right, each word's mentions by entity, its length the count, against the item's overall mix.
     - *Visual only*: the words are the only text. Entity names and each mention's sentence appear on hover. Words
       around exactly the same mentions are one row (marked "+", the others on hover).
     - *Which rows*: as many as fit (22 to 44 px each, at most 30), chosen in the browser from the current annotation.
       The selected mention's words come first, then the words whose mentions lean furthest from the item's overall
       mix (total variation, weighted by log support), skipping a word whose mentions mostly repeat a chosen row's
       (Jaccard 0.6 or more), so the rows cover the axis. They are drawn by the median position of their mentions, so
       the matrix reads as a diagonal. The current annotation is the working one (on Reddit, the AI's links), never
       gold; the view shows what the annotations do, not what is correct.
     - *Label-blind backend*: the order, tree, groups and words read only text and vectors. A test blanks references
       and predictions and gets the identical result.
     - *Interaction*: each of these highlights its mentions across views, as a phrase-tree branch does:
       - clicking a branch of the tree;
       - brushing a run of the strip;
       - clicking a word;
       - clicking a bar segment.
       Clicking a dot or a strip tick selects the mention, and a line follows it through every row. Hovering shows a
       crosshair and the sentence. Read-only: no model run, no provider call, no write, no hand-off into View 3.
     - *Limits*:
       - Most words occur around two or three mentions, so a row is suggestive, not evidence.
       - Topic words appear alongside sense words.
       - View 2's height fits about nine rows at 1440 × 900.
       - With about 60 mentions, each column is about 4 px wide.
       - Table datasets, and text datasets without a local context-map cache, show the reason instead.
301. **View 2 "Usages V2": a semantic axis (experimental, beside decision 300 so one can be kept).**
     - *Why*: the clustergram (300) shows which contexts exist and which words go with them. A convention ("X when Y,
       except when Z") also needs to see, for the entity in hand, which contexts lean toward it, which lean toward the
       others, and which mentions sit on the wrong side.
     - *Earlier versions*: two V2 drafts were dropped the same day. A flow tree of greedy splits repeated View 4's
       Sankey, and a Circos-style wheel repeated View 4's radial field.
     - *Form* (`source-context/UsageAxis.tsx`, d3; `GET /cases/{id}/usages`, which now also returns the label-blind
       MiniLM cosine between every pair of the item's mentions):
       - *The axis* is a direction in embedding space, in the manner of concept activation vectors (Kim et al., ICML
         2018), SemAxis (An et al., ACL 2018) and POLAR (Mathew et al., WWW 2020). It is explored as in Latent Space
         Cartography (Liu et al., EuroVis 2019) and DimBridge (Montambault et al., VIS 2023), where regions are
         explained by predicates (here, context words).
       - *A mention's position* is its mean cosine to the mentions currently linked like the selected mention, minus
         its mean cosine to the rest, never counting itself. Right means "context like this entity's", left means
         "like the others'". With a single entity, the axis is plain similarity to the selected mention.
       - *Top*: a two-sided beeswarm (a deterministic dodge) over density ridges, with the selected entity above the
         line and the rest below. The dashed boundary lies midway between the two sides' medians, which stays
         balanced however unequal the sides are. A mention past it is ringed: its context reads like the other
         side's, the "except when …".
       - *Below*: each context word as a distribution on the same axis (range, middle half, median, one dot per
         mention). Words are ranked by median, as LLM Comparator ranks rationale groups (Kahng et al., VIS 2024), so
         the entity's "when …" words sit at the top and the others' at the bottom.
       - *Which words*: as many as fit, alternating the two sides of the overall median and scored by distance from
         it, support and tightness. The selected mention's words come first. Words around identical mentions are
         shown once.
     - *Visual only*: the words are the only text. The poles are colour swatches with their names on hover, and the
       axis has no numbers.
     - *Honesty*: the similarities never read labels. The poles are the current, working annotation (on Reddit, the
       AI's links), never gold. A ringed mention is a context that reads like the other side's, not an error, and no
       score is shown. Selecting a mention of another entity re-poles the axis.
     - *Interaction*:
       - Brushing the swarm highlights the mentions in that band across views.
       - Clicking a word highlights its mentions.
       - Clicking a dot selects its mention, and hovering shows its sentence.
       - Hovering a word dims the other mentions.
       - Read-only: no model run, no provider call, no write, no hand-off into View 3.
     - *Limits*:
       - With more than two entities, "the others" is one pole.
       - Mean cosine over few mentions is noisy.
       - Most words occur around two or three mentions.

## 2026-11-19 — AIDA is reviewed like MSNBC and Reddit; its stress tests become a development fixture

302. **AIDA CoNLL-YAGO is re-selected label-blind with AI links under repair; both expert references are
     withheld.** The AIDA dataset showed the disagreement between two human references (AIDA vs CleanCoNLL) in
     every view: "Sources disagree" in View 1, amber marks in View 2, "policy" as the default action. The
     research focus is contextual similarity among an AI run's links, as on Reddit, so AIDA now has the same
     setup.
     - *Working annotation*: ReFinED (aida_model) on every dev mention, as for MSNBC and Reddit.
     - *Gold*: AIDA and CleanCoNLL are evaluation gold (`app/evaluation/gold/reference_planner/aida-conll-yago-*.json`),
       withheld from the review case and labelled "AIDA original annotation" and "CleanCoNLL re-annotation" so a
       leak check can tell them from the corpus name. Only the dev split is read.
     - *Selection*: `build_aida_text_fixtures.py` feeds AIDA's recorded mentions and ReFinED links to the generic
       builder's `emit` (`build_text_dataset_fixtures.py`, now split into bundle loading and emitting), so the rule
       is decision 268's, unchanged: surfaces with >= 3 mentions, ranked by (links off the most frequent link +
       low-confidence links + NIL among links) x log2(1 + documents), top 15. No reference label ranks a surface.
     - *Result*: Australia, Belgium, Chicago, Detroit, Florida, France, Kurdish, Lithuania, Milwaukee, New York,
       Northampton, Romania, Scotland, Wang and Washington. These are mostly country vs national-team and city vs
       club links. The context map was rebuilt from the cached MiniLM vectors; the corpus digest is unchanged.
     - *Gold isolation*: the hand-picked stress tests show both references for their mentions. A mention that a
       reviewer-visible case shows with a withheld source's label is therefore left out before selection, which is
       why England (all 37 dev mentions are in the stress test) is not an AIDA case.
       `test_no_reviewer_visible_case_shows_a_mention_with_the_gold_another_case_withholds` checks this.
     - *Stress tests*: OSCE, Wall Street, World Cup, England and Washington stay byte-identical as development
       stress tests of reference handling. Their manifest is now `aida-stress-tests`, which keeps
       `workspace_dataset_id: reference-planner-aida-dev`, so their bridged regions are unchanged. The dataset
       menu lists them only while one is open, like MAmmoTab. Tests and e2e that used them now open
       `?dataset=aida-stress-tests`. The new AIDA dataset uses the default workspace id,
       `reference-planner-aida-conll-yago`.
     - *Local setup*: a local `.env` that authorized `aida-conll-yago` for provider inference so it could
       exercise the stress tests must now name `aida-stress-tests`. AIDA stays restricted by default
       (Reuters RCV1).

## 2026-11-19 — A news dataset for case studies: Mewsli-9 English WikiNews

303. **Mewsli-9's English WikiNews joins the planner through the generic text pipeline; its links are withheld gold.**
     - *Why this dataset.* The case study needs text anyone can judge without expertise, names that recur so one
       convention reaches many mentions, and an AI that is wrong in a pattern a reviewer can name. Candidates were
       checked against that, not against annotator disagreement:
       - ShadowLink (Provatorova et al., EMNLP 2021; CC BY 4.0) has two snippets per ambiguous name (one popular
         entity, one overshadowed), under the three-mention minimum of a case. Not used.
       - WNED-Wiki's AI errors are one-offs (`experiments/annotation_repair_feasibility/failure_taxonomy.md`). Not used.
       - Mewsli-X keeps single sentences, balanced by entity frequency, so names rarely recur. Not used.
       - Mewsli-9 English (Botha, Shan and Gillick, EMNLP 2020): 12,679 WikiNews articles, 80,242 links by the
         articles' authors, each with a Wikidata id; 5,622 names recur three or more times. Used.
     - *Text.* Mewsli's own recipe runs a patched third-party WikiExtractor; that was not run. The pinned
       2019-01-01 dump is checked against Mewsli's published md5, every article is found at Mewsli's revision, and a
       standard-library cleaner (`text_dataset_bundle.py`, `wikinews_text`) keeps prose and the authors' Wikipedia
       links. It reads the same but is not byte-identical, so Mewsli's offsets are not used: each Mewsli mention is
       paired with the cleaner's link of the same anchor and target, in order. 19,168 of 19,409 pair (98.8%); the
       241 unpaired are dropped and counted. Tests: `tests/test_mewsli_dataset.py`.
     - *Subset.* 3,000 articles, those whose sha256(docid) sorts first: label-blind, about twice Reddit's size, so
       ReFinED (18 minutes on CPU), the context map (3 minutes) and every case stay at the scale already in use.
     - *Labels.* Mewsli's Wikidata ids are taken as given (stage 2's new "dataset" method; no title lookup). They are
       evaluation gold ("Mewsli-9 links"), withheld from every case like MSNBC's (decision 244). The working
       annotation is ReFinED on the authors' spans. Candidate names for 265 unnamed QIDs were fetched once into the
       local label store (ids only).
     - *Cases.* `build_text_dataset_fixtures.py`, unchanged and label-blind (decision 268): 164 names eligible, top
       15 — "Australia" (42), "New Zealand" (41), "France", "governor", "Melbourne", "Canada", "India", "World Cup",
       "Prime Minister", "Ireland", "police", "Scotland" and the years 2003/2007/2008. Documents carry their year.
     - *Story.* `e2e/mewsli-walkthrough.spec.ts` records "Australia", picked by reading the articles and the AI's
       links, never the gold: the AI links most mentions to the country and some to national teams; "Australia
       received its largest medal haul" is the country's delegation but is linked, at 0.489, to the netball team.
       The reviewer reads it in View 2 and both Usages tabs, writes a convention, corrects the mention from the AI's
       own candidates, previews exactly one change in View 4 and saves. No model is called.
     - *Licence.* Article text is English WikiNews, CC BY 2.5 (public domain before 25 September 2005); the manifest's
       licence note asks for attribution. The mention index is Google Research's; the raw data stays in the
       unversioned `backend/data/external/mewsli9/`.
     - *Also.* Usages V2 widens its word column (96 px) and truncates at 11 characters; "commonwealth" was clipped.

## 2026-11-19 — Intent over wording: View 3 recovers what the reviewer means and asks only where the words conflict

304. **"Interpret with AI" first recovers the reviewer's intent from their loose words and the population, then reads the convention through it.**
     - *Why.* The convention compiler translates the words literally ("Stay within what the convention says"). On
       Reddit "country", a reviewer's loose convention named "a / the / that country" and "my / our country" but not
       "this country": five mentions fell outside its reading and the preview proposed 2 repairs, against 7–10 for a
       longer wording of the same intent. A reviewer should not have to enumerate cases to be understood, nor spend
       time correcting the AI's understanding.
     - *What* (`reference_planner/intent.py`). One bounded, structured model call inside the explicit "Interpret with
       AI" action (never while rendering or previewing), only where the dataset's text may reach the provider. It is
       label-blind (mention, context, title, metadata; no current link, prediction or reference) and returns the
       PRINCIPLE behind the words and the USAGES present in the population (2–6, how the mention is used, not topic),
       each with its occurrences, a treatment stated as a rule, and its basis: *stated* (the words cover it; the
       clause must be verbatim in the convention or it is shown as inferred), *inferred* (the words leave it open; the
       principle fills it), or *conflict* (the literal words go against the evident intent there; needs the literal
       reading too). The example is cut from the source around the mention itself, never the model's quotation. The
       answer is cached by model, prompt, convention text and the population's contexts, so re-interpreting the same
       text gives the same map.
     - *Into the repairs.* The compiler is told the intent (`+intent-v1`): its scope must cover every usage, and usages
       with different treatments need a contextual target; one retry when its reading leaves usages out or names one
       entity. The principle and one requirement per usage are then added to the reading as semantic requirements
       (origin `intent:principle`, `intent:stated|inferred|conflict|literal:<usage>`), which contextual inference
       already checks per occurrence and which are stored, keyed and replayed with the interpretation. Nothing is
       stored or authorized; the plan is previewed in View 4 as before. Provenance records the intent's model and
       prompt version.
     - *What the reviewer reads.* One line ("Your intent …"), one line of coverage ("Covers 19 mentions in 5 usages · 8
       filled in from your intent"), the usages folded away (each highlights its mentions), and a question ONLY for a
       conflict usage, with the intent pre-selected: zero clicks is a valid path, one click switches that usage to the
       literal wording (its requirement is swapped). The reading below does not repeat the intent's rules; a stored
       reading shows the principle and "(N usage rules)", the full list under Details.
     - *Measured, live, on Reddit "country" (gpt-5.6-sol; 19 mentions; repairs checked by hand against each thread).*
       Before: the loose convention 2 repairs, the detailed one 7–10. With the intent: the loose convention 10 (one
       question) and, after a prompt revision asking for rules rather than per-mention answers, 12 with two questions
       at their defaults (the extra two are "a … country" naming a nation: Madagascar, Saudi Arabia); the detailed
       convention 12 at its default and 10 with its one question answered "as my words say". The difference between
       wordings is exactly what their questions isolate. Not a benchmark: one case, a handful of runs, no gold used.
     - *Limits.* The intent map can vary between runs (which usage is flagged as a conflict); the cache makes it stable
       within a server process, not across restarts. At most 80 occurrences are read (evenly spread). A dataset whose
       text stays local (AIDA, MSNBC) is interpreted from the words alone, and says so. A failed intent call never
       blocks the interpretation; the reading then follows the words only, and says so.
     - Tests: `tests/test_intent.py` (checking, label-blindness, cache, compiler retry, endpoint, restricted dataset,
       failure), `EvidenceWorkbench.test.tsx` ("recovers the intent").

## 2026-11-21 — EuroVis revision 1: intent fidelity, candidate recovery, repair actions, routed challenges

The first frozen EuroVis evaluation (`evaluation/eurovis/`) exposed four mechanism failures. This revision corrects them
inside the existing architecture. The original evaluation still replays byte for byte from a snapshot of the code it ran
on (`evaluation/eurovis/revision1/original_code`, checked by `scripts/eurovis/revision1/check_original_replay.py`).
Bug found by the evaluation: `WikidataKG.facts` asked only for English labels. Wikidata now keeps many English names
only as the language-independent `mul` label, so items such as *The Prestige* (Q46551), *Christopher Nolan* (Q25191)
and several films were dropped from verified candidate sets as "not in Wikidata". Labels now fall back from `en` to
`mul`. The original results are reported as measured, with this bug in place.

305. **The agent's reading of a convention never binds unless the reviewer's words or the reviewer's approval do.**
     - *Why.* On Reddit *love*, intent recovery turned "what it refers to" into "the object of affection". On *history*
       it became "the entity whose history is meant". Both were marked `stated`, because the usage quoted a verbatim
       clause. P1 then repeated the shift in its paraphrases, and P2 received it as a binding requirement.
     - *What.*
       - Every `SemanticRequirement` has an `authority`:
         - `human`: a clause quoted verbatim; a claimed `human` without one is downgraded;
         - `agent`;
         - `approved`;
         - `refinement`.
       - Contextual inference receives `binding_requirements` (human, approved, refinement) apart from a non-binding
         `agent_interpretation`. The prompt says the agent's reading never changes which entity counts as the target.
       - A **fidelity check** (`intent.fidelity`, one bounded call, `intent-fidelity-v1`) compares the principle, each
         usage treatment, the target description and each paraphrase with the reviewer's words. It returns
         `consistent`, `redefines_target`, `widens_scope`, `narrows_scope` or `contradicts`.
       - The check only demotes:
         - a flagged usage or principle is withheld until the reviewer approves it in View 3;
         - a flagged paraphrase is replaced by the reviewer's verbatim clause, "As the reviewer wrote: …".
       - A reported conflict now starts on the reviewer's words; previously the intent was pre-selected.
       - The check is a detector, not a certificate: it never promotes anything to binding.
     - *Limits.* The detector is the same model family as the interpreter. Its recall is measured on a predeclared
       fidelity set (revision 1, Phase 2), not assumed.
306. **Four repair actions; NIL only under the convention's own unlink rule.**
     - *What.* Each assessment has an `action`:
       - `keep`: already the target, or the convention does not govern it;
       - `set_entity`;
       - `set_nil`;
       - `withhold`.
     - A new requirement kind, `unlink`, carries the convention's "stays unlinked" clause. P1 is asked for it
       (`convention-compiler-v6`), and P2a gains the status `non_referential` (`contextual-assess-v2`).
     - A NIL proposal (an `explicit_label` NIL draft, eligible and still authorized by a human) requires all three:
       - an `unlink` requirement of human (verbatim) or approved/refinement authority;
       - a `non_referential` finding with a verified quotation;
       - a current link.
     - Without the rule, a non-referential finding keeps the annotation, and says why.
     - **Research assumption:** "the referent cannot be established" *withholds*; it never unlinks. Absence of evidence
       is not evidence of non-reference. This departs from a literal reading of conventions that say such mentions
       "stay unlinked".
307. **One bounded retrieval-recovery pass; abstentions say why.**
     - *What.*
       - P2b `candidate_missing` returns `missing_referent_name` (`contextual-select-v2`).
       - The recovery pass runs only when that name is grounded: verbatim in the source, or a fuller form of a hint
         name the source writes.
       - It makes at most two searches (the name and one title-derived alias), verifies the new items like every
         candidate, and re-asks P2b once, over the enlarged set, for those occurrences only.
       - Each abstention is classified:
         - `candidate_missing`: a named referent not found;
         - `not_represented`: no named referent (an unnamed event, a bounded group or an object);
         - `ambiguous`;
         - `insufficient_evidence`;
         - `uncertain`.
     - *Limits.* Grounding by expansion ("Trump" → "Donald Trump") uses the model's knowledge of the fuller name. Only
       the Wikidata verification and the P2b selection guard it.
308. **Challenges are routed by their failure source; P3 only for a semantic boundary.**
     - *What.* `refinement.diagnose` derives the source from three inputs: the reviewer's concern, an optional
       `expected` label (an entity, NIL, or missing), and the pinned trace (contextual status, selection, candidate
       set). Each source is routed to one mechanism:
       - `semantic_applicability` → P3, with the exact-exception fallback;
       - `incorrect_target` → per-occurrence correction;
       - `retrieval` → reassessment with recovery;
       - `insufficient_evidence` → withholding;
       - `intent_misinterpretation` → the View 3 reading.
     - `agent-revision` refuses (409) any challenge whose source is not semantic.
     - View 4 shows the diagnosis and offers the routed action. P3 is now reachable from a "Wrong entity" challenge
       diagnosed as semantic.
     - "Search again in context" calls the existing reassessment. A fourth concern, "Misreads my convention", opens
       View 3.
     - *Limits.* The rules are deterministic, written in advance, and evaluated on a predeclared failure-type set. When
       no `expected` label is given, a selected-but-wrong entity is assumed to be a selection error, not a semantic one.
     - Tests: `tests/test_revision1_mechanisms.py`, `tests/test_intent.py`, `ConsequenceOverlay.test.tsx` (routing),
       `EvidenceWorkbench.test.tsx` (fidelity questions).

## 2026-11-21 — EuroVis final corrections: expected outcomes, NIL versus scope exclusion, actionable routing, stable layout

Revision 1 (`evaluation/eurovis/revision1/RESULTS.md`) exposed four functional defects. They are corrected here, with
no new model, prompt version, retriever or visualization. The evidence is in `evaluation/eurovis/final-corrections/`.
This is correctness validation; no benchmark number is re-measured.

309. **A challenge says what should happen; "outside the convention" never means "no link"; every diagnosis is actionable; the field does not re-lay out when the inspector opens.**
     - *Expected outcome.* A challenge may state `expected_action`, one of:
       - `set_entity`, with `expected` naming the entity;
       - `set_nil`;
       - `keep_existing`;
       - `withhold`.

       The API validates it. It is recorded with the challenge, the actor and the note, routes the diagnosis, and is
       sent to P3 as data. It is not part of the system prompt, so recordings of challenges without an expectation
       replay unchanged. View 4's challenge starter offers it as one optional "It should…" choice. "Link to…" uses the
       existing Wikidata search.
       - `withhold` routes to insufficient evidence.
       - `keep_existing` routes as if the current label were the expected one.
     - *Five actions.* `Assessment.action` adds `outside_scope`, which covers not-applicable occurrences: an exception,
       a scope restriction, or a contextual "does not apply". It was folded into `keep` before. Its effective
       annotation is the current one, and it never implies NIL. `effective_label` (the plan outcome's proposed label
       if changed, else the current one) is the single definition used by:
       - the expectation check;
       - the A/B preview;
       - the authorization checks.
     - *Expectation check.* `refinement.expectation_check` reads a preview's exact candidate plan. A fix achieves an
       expected `set_entity` or `set_nil` only if the occurrence then carries that label. It achieves `keep_existing`
       or `withhold` only if the current annotation stays.
       - Every preview asked with its `challenge_id` reports `achieves`, `incomplete` or `not_checked`.
       - P3's `contrastive_check` counts the counterexample as addressed only when the expectation is achieved. Before,
         any change of the proposal counted.
       - So a refinement that excludes an occurrence the reviewer expects unlinked is reported as not supported, with
         the reason ("still carries its current link"). The exact exception carries the same note.
     - *Actionable routing.* The diagnosis lists its `actions`, routed first:
       - semantic → P3, then the exact exception;
       - incorrect target → correction;
       - retrieval → reassessment, then correction or leave open;
       - insufficient evidence → withhold;
       - misread intent → the View 3 reading.

       An expected NIL adds a one-off **NIL correction**: an annotation-scope `explicit_label` NIL draft, authorized
       only in View 3. Suggestions and View 4 build their options from these actions plus the concern's own.
       - A wrong-entity challenge diagnosed as insufficient evidence now offers Withhold.
       - A wrong entity is still not treated as semantic unless the trace or the expectation makes it so.
     - *Layout.* View 4 computes its radial layout at a size that changes only when the browser window changes
       (`useStableLayoutSize`). A frame resize, such as the inspector opening, is one uniform, centred viewport
       transform (`fitTransform`, the `overlay-fit` group). Petal labels counter-scale to stay readable.
       - Glyph positions in layout coordinates, groups, selection and encodings are unchanged across opening and
         closing the inspector.
       - The cost: while the inspector is open the field is drawn smaller (scale 0.69 at 1600×1000).
     - *Limits.*
       - P3 is given the expectation but was not re-run: no new inference in this correction cycle. Whether it now
         proposes refinements that produce NIL is not measured.
       - A semantic refinement still cannot express "these carry no link" unless the convention's own unlink clause
         exists (decision 306). The NIL correction is per occurrence.
       - The window-keyed layout re-lays out on a window resize, by design. A field first mounted with the inspector
         open keeps that size until the window changes.
     - Tests: `tests/test_final_corrections.py`, `ConsequenceOverlay.test.tsx` (expected outcomes, Withhold routing,
       NIL versus exclusion), `layoutStability.test.tsx`. Browser checks: `frontend/eurovis-capture-final/`.
310. **The EuroVis final study adds 34 new label-blind cases, split at source level, and leaves correctness to independent reviewers.**
     - *Cases.* 21 Reddit EL cases (builder ranks 22–70, inclusion rules R1–R4) and 13 MAmmoTab cases (ranks 7–20) are added
       to the fixtures and manifests (`evaluation/eurovis/final-study/protocol.json`).
     - *Source-level split.* Occurrences whose comment or table appears in any earlier case are dropped (amendment 1: the
       comment level, not the thread level, because Reddit EL's few threads are mostly used). A case left with fewer than 3
       occurrences is dropped.
     - *Gold files.* The withheld gold files are restricted by key to the kept occurrences (`tests/test_gold_isolation.py`).
     - *Correctness.* Convention-relative correctness comes only from two independent human reviewers' resolved
       references. Without them, Table 1's correctness and the oracle simulation report BLOCKED, never a benchmark
       substitute.
     - *A known S3 limit.* An expected NIL routes to the one-off NIL correction before P3, so the simulated Convera
       condition asks P3 only for semantic challenges with an expected entity.
     - *Defect found, not fixed.* A challenge whose expected entity equals the selected proposal is diagnosed as
       `incorrect_target` ("the wrong candidate was chosen"), while the preview's expectation check correctly reports
       "achieves".
311. **The final study's references may come from one author assisted by AI suggestions: a single-author mode, documented as a deviation.**
     - *Why.* No independent reviewers were recruited. The author supplied AI-assisted suggestions for first-author review
       (`R1_text_referents_review.csv`, `R2_table_referents_review.csv`). Protocol `references` requires two independent
       reviewers, and `protocol.json` is not edited. The deviation is recorded separately in
       `evaluation/eurovis/final-study/single-author-references/AMENDMENT_SA1.json`.
     - *Rule.* An AI suggestion is never a reference. A row becomes one only through an explicit `author_status`:
       - `confirmed` adopts the AI's QID or no-link answer;
       - `corrected` gives the author's own answer;
       - `undecidable` marks it genuinely undecidable, with a reason.

       An AI "undecidable" placeholder cannot be confirmed.
     - *Agreement.* No kappa or agreement statistic is computed.
     - *Unchanged.* These stay as frozen: predictions, conditions, metrics, weights, bootstrap and oracle policy. The
       mode only changes where references are read from and where outputs are written (`single_author.py`).
     - *Labelling.* Every output is labelled "author-adjudicated references (one adjudicator, assisted by AI
       suggestions); not independent ground truth".
     - *6.2 uncertainty.* The single-author analysis adds the predeclared convention-cluster bootstrap of the
       seed-averaged curves and the paired differences. The frozen `oracle_sim.summarize` did not compute them.
     - *Accept path.* S3's accept → authorize → recompile path was verified on synthetic data through the real API
       (`harness_accept.py`). This was required before any real run.
     - *Status at the time of the decision.* 0 of 227 rows were author-confirmed, so 6.1 correctness and 6.2 remain BLOCKED.
312. **The final study adds a third dataset, Mewsli-9 English WikiNews, as a separately frozen extension (E-1).**
     - *Why.* The paper reported two datasets. Every other dataset on disk was checked first. AIDA CoNLL-YAGO and MSNBC
       are copyrighted text that may not be sent to the provider. BioDivTab has no held-out baseline run (decision 310).
       ShadowLink and Mewsli-X have no baseline predictions, and their mentions are proper names, which no convention
       template covers. Mewsli-9 has a ReFinED baseline and CC BY 2.5 text.
     - *Authorization.* The first author authorized sending Mewsli-9 text to the provider on 2026-11-26. The
       authorization is given through `REFERENCE_PROVIDER_AUTHORIZED_DATASETS=mewsli9-en` for the extension's process
       only. The dataset manifest is not edited.
     - *Frozen first.* `evaluation/eurovis/final-study/extension-mewsli9/protocol.json` was written before any case was
       built or any inference was run. It records:
       - the code digests, byte-identical to the final study's;
       - the model and the prompts, unchanged;
       - the builder ranks 16–164, with an R1–R4 decision for every rank (22 included);
       - an article-level split;
       - the noun template, with one substitution ("in the comment or its thread" → "in the news article").
     - *Population.* 17 conventions and 67 occurrences in 65 articles. 18 occurrences were dropped by the split; 5
       conventions fell below 3 occurrences.
     - *Run.* One live run: 89 calls, 0 errors, gold never imported. The offline replay is byte-identical (17/17).
     - *References.* Sheet R3 covers all 67 occurrences and is decided by the first author under SA-1. Unlike R1 and R2,
       it carries no AI suggestions. `score_mx.py` reports BLOCKED until every row has a decision.
     - *Results (benchmark agreement against the Mewsli-9 links; secondary).*

       | Condition | Benchmark agreement |
       |---|---|
       | ReFinED | 73.1% (49/67) |
       | Convera | 71.6% (48/67) |
       | Fixed target | 40.3% (27/67) |

       The fixed target overturns 51.0% of the benchmark-agreeing annotations; Convera overturns 14.3%.
     - *Unchanged.* The final study's population, recordings and results are not changed. The scripts run unchanged
       through `backend/scripts/eurovis/extension_mewsli9/ext.py`.
313. **The first author decides the reference sheets on a review page that never shows the AI suggestions.**
     - *What.* `backend/scripts/eurovis/final_study/review_page.py build` writes
       `evaluation/eurovis/final-study/single-author-references/review/convention_review.html`. It shows one item at a
       time from R1, R2 and the Mewsli-9 sheet R3: the convention, the source, and the text or table with the mention
       marked. A Wikidata search replaces typing Q-numbers. `apply` writes the exported decisions into the author
       columns.
     - *Why.* Reading the sheets in a spreadsheet was too error-prone. The AI suggestion columns are left out of the
       page. Its rows carry only the sheets' context columns, which the build asserts. This follows SA-1's own advice
       to decide before looking at a suggestion.
     - *Recording.*
       - On R1 and R2, an answer is recorded as `author_status = corrected`. The resolver then records it with origin
         `author_answer`, even when it coincides with the AI suggestion that the page did not show.
       - "Can't decide" is recorded as `undecidable`, with its reason.
       - On R3, an answer is `decided` or `undecidable`.
     - *Reasons.* An R1 reason is required for every item. Section 6.2's simulated reviewer otherwise falls back to the
       AI's reason, which may argue for a different answer.
     - *Unchanged.* The resolvers, scorers, metrics and SA-1 are unchanged, and `apply` passes the resolvers' own
       validity checks.
     - *Guide.* The page shows the order of tests the convention text implies, the first "yes" deciding: idiom,
       interjection or form of address → unlinked; one particular thing → that entity, or unlinked when the text does not
       identify it; otherwise the general concept. Tables ask the column's kind, then whether the row pins down one entity,
       else not established. Its examples are made up and use no convention word or concept name; a test checks this.
     - *Paper wording.* `single_author.py`'s label still says "assisted by preliminary AI suggestions". For decisions
       made on the page, the accurate description is that the first author decided each item without viewing the AI
       suggestions. They are still not independent ground truth.
314. **Amendment LJ-1: convention-relative correctness is scored against a blind LLM judge, labelled as such.**
     - *What.* The first author declined to decide the reference sheets by hand (2026-11-27), so an LLM judge labels every
       item of R1, R2 and the Mewsli-9 sheet R3. That is 294 items.
     - *The judge.*
       - Claude (`claude-opus-5-5`), run as six fresh agents with no conversation history, one batch each.
       - It saw only the review page's items (`review_page.items()`): the convention, the source, and the text or table
         with the mention marked.
       - It had a Wikidata search and lookup helper, and no other file or web access.
       - It never saw an AI suggestion, a Convera output, a baseline or a benchmark label.
       - The instructions are the reviewer rules, condensed, with the review page's decision order.
       - It is a different model family from Convera's (`gpt-5.6-sol`). This reduces circularity but does not remove it.
     - *Checks.* `llm_judge.py collect` requires exactly one valid answer for every item. A general-concept answer must be
       the printed concept QID, and every answer QID must exist on Wikidata. Otherwise nothing is written.
     - *Separation.* Labels and scores live in `evaluation/eurovis/final-study/llm-judge/`. The author's sheets,
       `single-author-references/resolved/` and the frozen scorers are untouched. `llm_judge.py score` calls
       `single_author.score` and `score_mx`'s counting unchanged, with the folder, process name and label pointed at
       LJ-1.
     - *Paper wording.*
       - The references are "LLM-judge references", never human, author or independent references.
       - No human has validated them, so no agreement figure exists.
       - The paper must disclose this, and the results are secondary to the user study.
       - If the author later decides a random subset by hand, judge–author agreement on that subset should be reported.
     - *Section 6.2 (run 2026-11-27, at the author's request).* `llm_judge.py simulate` runs the frozen `oracle_sim`
       conditions, policy, budgets and 25 seeds unchanged on the R1 LLM-judge references, with the oracle's reason
       taken from the judge. It also runs single-author's convention-cluster bootstrap, extended to the secondary
       start from B0. P3 recordings would go to `llm-judge/recordings/api/`, but none were made: no challenge was
       routed to P3, so no live call happened. Outputs are `llm-judge/summary/oracle_*_llm_judge.json`,
       `llm-judge/raw/` and `llm-judge/figures/fig_oracle_simulation_llm_judge.*` (`plot`). S1 and S2 were recounted
       independently.
       - S3 equals S1 exactly. Over 25 seeds there were 390 challenges on 33 occurrences:
         - 212 were retrieval failures (the expected entity was never a verified candidate), routed to reassessment;
         - 92 were semantic-boundary failures expecting no link, routed first to the NIL correction (the decision 310
           limit);
         - 86 had insufficient evidence, routed to withhold.

         No refinement was proposed or authorized, and S3 without the reason is identical.
       - Accuracy from B2 rose from 75.2% to 86.6% after 60 judgments (S1 and S3; S2 86.0%). ALC was 0.811 vs 0.806.
       - S2 propagated 558 changes: 213 were harmful (38.2%) and 187 beneficial.
       - From B0, S2 ended at 74.5% against 71.4% for S1, with 320 of 1444 propagated changes harmful.
       - Every paired-difference interval includes 0.
       - Paper wording: the simulation did not exercise the refinement path; it is not evidence of reuse gains.
     - *Run (2026-11-27).*
       - All 294 items are labelled. Every answer QID exists on Wikidata.
       - Undecidable items: 34 in total (15 R1, 7 R2, 12 R3). 31 have no Wikidata item; 3 are about meaning.
       - Wikidata rate-limited the judges during the run. Each judge retried its own "no item found" lookups, and no
         answer changed.
       - The scorer's numbers match an independent recount.
       - Results are in `llm-judge/summary/`:

         | Dataset | Convera accuracy | Existing annotations |
         |---|---|---|
         | Reddit EL | 75.2% (91/121) | ReFinED 49.6% |
         | Mewsli-9 | 69.1% (38/55) | ReFinED 63.6%; fixed target 14.5% |
         | MAmmoTab (weighted) | 87.5% | GRASP 77.9% |

       - On Reddit EL nouns, Convera's precision is 84.2% against 61.0% for the fixed target. Its recall is 57.1%
         against 64.3%.
       - The bootstrap intervals are wide.
315. **Amendment EX-1: an exploratory, post hoc 6.2 condition that asks the refinement agent when it is offered but not first.**
     - *Why.* In the frozen 6.2 run (decision 314), no challenge reached P3. The 92 semantic-boundary challenges expected no
       link, and the routing offers the NIL correction first and a refinement second. The frozen simulation therefore
       never exercised the refinement path.
     - *Declared before running.* The declaration is `evaluation/eurovis/final-study/llm-judge/EXPLORATORY_EX1.json`.
       - `S3_explore` is the frozen S3 with one change: P3 is also called when `agent_revision` is among the routed
         actions but not first.
       - Everything else is unchanged: system, prompts, model, policy, seeds and the LJ-1 references.
       - P3 answers are recorded once and replayed. Every outcome is reported.
     - *Reporting.* It is labelled exploratory and post hoc. It sits beside the frozen result and never replaces it.
     - *Run (2026-11-27).* `llm_judge.py explore` wrote `llm-judge/summary/oracle_explore_llm_judge.json` and
       `raw/oracle_steps_S3_explore.jsonl`. The frozen outputs are unchanged.
       - P3 was asked 82 times about 8 distinct occurrences, with 8 live calls (recorded in
         `llm-judge/recordings/api/*-refinements.json`).
         - For 4 occurrences it returned no_generalization: the reading already requires no link.
         - For 4 it proposed refinements excluding verb uses of *report* and *power*.
       - 8 proposals were rejected by clause (a): the preview was incomplete, so the expectation was not checked.
       - 28 were authorized. Their 26 verification queries all ended correct, and 0 changes were harmful.
       - Accuracy after 60 judgments was 87.1% against 86.6% for S1: higher in 13 of the 25 seeds and lower in none.
         The paired difference is +0.5 points, 95% CI [-0.1, 1.4]. ALC was 0.814 vs 0.811.

## 2026-11-28 — Usability-study sessions start from a clean case

316. **A study session may delete one case's governance history, and only when both the server and the URL ask for it.**
     - *Why.* In the formative usability study every participant must start the Reddit "people" walkthrough from the
       same state. Conventions, interpretations, compilations, challenges and decisions are stored with full version
       history, so a page refresh shows everything a previous participant authorized.
     - *Now.* `POST /api/reference-plans/cases/{id}/study-reset` (`app/reference_planner/study.py`) deletes that case's
       conventions, interpretations, compilations, challenges and saved decisions with their versions, in one
       transaction, and nothing of any other case. The page calls it before its first query when the URL has
       `?study=fresh&plan=<case>` (`frontend/src/app/studyReset.ts`), so every load of that URL starts clean.
     - *Prepared start.* `?study=prepared` (endpoint `?prepare=true`) clears the case and then authorizes its prepared
       convention, proposed reading and accepted examples through the same path as View 3's authorization
       (`study.PREPARED`; for Reddit "people", the recorded walkthrough of decision 290). The reading still awaits
       approval. Participants author their own convention from an empty case (`fresh`, live compiler), then all continue
       the repair tasks from the same prepared convention (`prepared`), whose recorded answers replay identically.
     - *Guard.* The endpoint returns 403 unless the server runs with `STUDY_RESET_ENABLED=1` (default off). Without the
       URL flag nothing is reset. Undo, revert and retract are unchanged and still append versions; this is the only path
       that removes history, and it exists for study sessions, not for review work.
     - *Tests.* `tests/test_study_reset.py` (refused when disabled; removes one case and its versions only; the prepared
       start replaces a participant's convention, and a case without one is refused untouched) and
       `src/app/studyReset.test.ts` (no flag, no call; the right case and mode; a refusal does not block the page).
317. **The proposed reading is shown in plain words, grouped by what each part does to a mention.**
     - *Why.* A first pilot of the usability study's Task 1 (stating intent) showed that the reading assumed
       entity-linking vocabulary. A contextual target read "read from each occurrence's own context: chosen among
       verified Wikidata candidates, or left unresolved", so a reader could not tell that the reading never committed to
       the concept they had named. A model-written "must carry no link" requirement looked like a restatement of "not
       covered", although once approved it is the basis for removing links (decision 306).
     - *What.* View 3's reading (the `Reading` component, everywhere it appears) labels its rows
       *Applies to* / *Links to*, and groups `semantic_requirements` by kind:
       - *Only if*: applicability and target;
       - *Not for*: exclusion;
       - *Holds back*: abstention;
       - *Removes links*: unlink, highlighted, with the note that approving lets matching mentions lose their link.
     - *Links to* reads "Decided mention by mention: no single entity…" for a contextual target, and the entity's label
       with its QID for a named one. The model's own target description moves to a tooltip and to Details.
     - Coverage lines say what they count: the intent summary "sorts N mentions into K usages"; the deterministic scope
       "applies to N of M mentions".
     - Display only: no reading, compilation, authority rule or model prompt changes.
     - *Tests.* `src/views/evidence-workbench/Reading.test.tsx`.

## 2026-11-29 — EuroVis final evaluation: refinement eligibility, no-op challenges, execution failures, preview causes

The refinement audit (2026-11-29) found that the diagnosis could not route a semantic-boundary disagreement to P3 when
the reviewer expected an entity. It also found that an expected outcome equal to the plan was misread as a defect, and
that some challenges diagnosed as semantic were really failures to execute a condition the reading already held.
Preview diffs did not say why an occurrence changed. These are corrected here, before the final evaluation
(`evaluation/eurovis/final-eval/`) is frozen. The changes were tested on development cases only.

318. **A semantic boundary can expect an entity; a no-op challenge is not a defect; an existing condition that failed is not a missing one; every previewed change names its cause.**
     - *Expected entity among the verified candidates → `semantic_applicability`.* When the reviewer expects an entity
       (stated, or "keep the current annotation"), the entity was a verified candidate, and the selection read past it,
       retrieval did its job. Read past means the selection chose another candidate, or chose `candidate_missing`
       because it judged the referent to be something else. The disagreement is about what the convention's target
       means here, so P3 is offered first, with the exact correction after it.
       - This replaces the earlier ordering, where `candidate_missing` meant retrieval even when the expected entity was
         a candidate.
       - An expected entity outside the candidates is still `retrieval`.
       - An abstention between candidates (`ambiguous` / `insufficient_evidence`) is still `incorrect_target`.
     - *`no_discrepancy`.* A wrong-target challenge whose expected entity or NIL is what the plan already gives (or a
       "keep" the plan already keeps) offers only `unresolved`. P3 refuses it.
     - *`execution`.* An expected NIL where the reading already holds the convention's unlink rule is routed to the
       one-occurrence correction (NIL correction first), never P3. This applies when the occurrence was withheld only
       because its quotation could not be verified (`uncertain` with `unverified_evidence > 0`).
     - *P3's answer carries `failure`.* The values are:
       - `missing_condition` (a refinement);
       - `existing_condition` (no generalization: the reading already covers it, so the selection or planner misapplied it);
       - `unexecutable_refinement`.

       It is added to the response only. The request, and so every recorded P3 answer's key, is unchanged.
     - *Every what-if diff carries `cause`, and the summary carries `by_cause`.* The causes are:
       - `added_requirement`: a requirement the refinement added was checked on the pinned reading and changed it;
       - `reread`: the reading was asked again and its applicability changed;
       - `reselection`: the applicability is unchanged but the selection was asked again and chose differently;
       - `planner`: no contextual judgment changed.

       The cause is a label for analysis, not a correctness claim.
     - *The convention's explicit target is always a candidate.* A contextual target may name an entity in the authorized
       convention's words or in the reading's target clause (e.g. "otherwise the general concept worker (Wikidata
       Q327055)"). That entity now joins every in-scope occurrence's candidate set and is selected and verified like any
       other (`interpretations.explicit_targets`).
       - Before, it reached the candidates only when a search happened to find it; the audit found it missing for 38 of 129
         noun occurrences.
       - A deterministic target is unaffected.
     - *Reproduction switch.* `REFERENCE_COMPAT_PRE_318=1` restores the pre-318 routing and candidate sets. With it, the
       final study's 393 B2 rows replay identically on this code (verified 2026-11-29). The packages frozen before this
       decision were an uncommitted working tree identified only by digests, so they are reproduced through the switch,
       not by checking out a commit. Off by default.
     - *Re-inference control.* With `REFERENCE_CONTEXTUAL_SALT` set, the salt enters the assessment and requirement-check
       keys, so an unchanged reading is asked again instead of replayed. This is the variability baseline for `reread` /
       `reselection`. When it is empty (the default), every key and recording is unchanged.
     - *Table builder.* It has a predeclared population mode (`--value`, `--tables`, `--case-id`, `--max-cells`,
       `--exclude`). That mode keeps cells whose header the source does not verify, and their header stays empty, never
       `colN`. The renderer's "verified" mark stays truthful. The default label-blind mode is unchanged.
     - *Text pipeline.* `text_dataset_bundle.py mewsli9_en --docids` extracts an explicit article list with the same
       dump, cleaner and alignment as the hashed subset.
     - *Limits.* The routing is still deterministic and reads no reason text. Whether an expected-entity boundary is a
       missing condition is decided by P3 (`failure`), so a wrong P3 answer can misclassify it. Every such answer is
       reported.
     - *Tests.*
       - `tests/test_refinement_eligibility.py` (development case `reddit-el-money`, synthetic traces);
       - updated expectations in `tests/test_revision1_mechanisms.py` and `tests/test_final_corrections.py`;
       - `tests/test_table_datasets.py` (missing headers stay missing);
       - `tests/test_final_eval_experiment.py` (the five conditions, synthetic).
