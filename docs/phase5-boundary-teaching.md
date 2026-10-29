# Phase 5: Teach Next and counterfactual teaching preview

View 6 now offers a prominent **Teach Next** action for the current repair boundary. It recommends
one case, explains the ranking in words, coordinates the existing selection across Views 2/3/5/6,
and previews supporting/counterexample teaching before a teaching action. It does not authorize,
save or execute a repair. Phase 6, full sensitivity and teaching-sufficiency modeling have not started.

Phase 3.5 inference and Phase 2 graph construction remain frozen. View 5 retains its exact region
assignment, evidence ordering and layout; the only addition is optional temporary preview outlines.
[The frozen protocol](benchmarks/phase5/protocol.json) records source hashes for the seven accepted
inference/graph/configuration/feature files, the query implementation/evaluator and the unchanged
spectrum mapping helper. No acquisition weights or inference parameters were fitted to gold.

## Exact score and eligibility

For eligible node `i`, let `p_i`/`n_i` be the existing propagated include/exclude support, `m_i` the
backend evidence mass, `b_i` its support balance, and `w_ij` an existing Phase 2 graph edge.

```text
weak_i     = max(0, 1 - m_i)
conflict_i = max(0, m_i - abs(b_i))
U_i        = clip(weak_i + conflict_i, 0, 1)
           = 1 - abs(p_i - n_i), apart from numerical clipping

H_i = sum_j w_ij * U_j * [j is not already a teacher]
I_i = H_i / max_j H_j                       (zero when the maximum is zero)

degree_i = sum_j w_ij
R_i = degree_i / max_j degree_j             (zero when the maximum is zero)

D_i = max(0, 1 - max(positive_connection_i, negative_connection_i))
d_i = 1.00 if suggestion is unresolved, otherwise 0.90

S_i = d_i * (0.35 U_i + 0.35 I_i + 0.20 R_i + 0.10 D_i)
```

Edges are masked by the **existing inference eligibility** at both ends. Maxima use that full
mention graph, not screen coordinates or only the currently visible marks. Degree includes
eligible teachers; uncertain-neighbor impact excludes them. Diversity uses the frozen maximum-product
teaching connection, including indirect paths; with no teachers, both connections are zero and
diversity is one. None of these quantities is a probability. The resolved discount softly prefers
unresolved proposals; a resolved case with sufficiently large neighborhood impact can still win.
Ties use ascending canonical case ID.

The four weights and the policy constants are defined independently in `QueryConfig`, making
components available for later ablation. No learned acquisition model, clustering/community model,
provider call or extra inference method is introduced.

Candidates exclude existing teachers and ineligible nodes. Meaningful inspection requires
`RuntimeCaseFeatures.has_context` (named schema, surrounding values or caption), an available
source snapshot/table ID and a nonempty row-values list. This is a minimal context gate, not an
assessment of whether the reviewer can determine the correct entity.

A meaningful-impact query needs `H_i >= 0.10` and at least one of: an unresolved proposal, an
unresolved neighbor, or `U_i >= 0.25`. Isolated and low-impact cases do not prompt more teaching.
Among these candidates, informative **undecided** cases take precedence over all human-authorized
include/exclude/defer cases. If none exists, an authorized candidate can be recommended with an
explicit fallback note; its authorization is preserved.

The live service uses the full mention population for evidence but limits recommendations to cases
editable in the current review region. This preserves Phase 4's accepted persistence contract:
outside-region cases remain inspectable, while teaching/authorization cannot be saved for them
through this boundary. Expanding that contract is not part of Phase 5.

If no candidate passes, the message is:

> No high-impact teaching case identified. Review the current boundary or proceed to authorization.

This neutral state is not a teaching-sufficiency certificate or automatic approval.

## Recommendation explanations

Explanations are deterministic predicates on the disclosed ranking components, in this priority order:

| Condition | Explanation |
| --- | --- |
| Conflict >= 0.25 | Conflicting supporting and counterexample evidence |
| At least two unresolved immediate neighbors | Representative of N unresolved neighbors |
| Unresolved proposal and normalized influence >= 0.60 | High-impact unresolved case |
| Weak evidence >= 0.50 | Weak teaching evidence in a connected neighborhood |
| Existing teachers and diversity >= 0.50 | Adds context beyond existing teaching examples |
| Otherwise | Clarifies evidence in a connected neighborhood |

The primary reason joins the first two matching explanations. It describes a local graph neighborhood,
not a discovered community or guaranteed repair impact. All reasons, the raw score, individual
components and fixed configuration are available in a closed **Query research details** disclosure.
Raw acquisition scores are never the primary explanation. Semantic/schema evidence remains available
through the existing selected-case inspection in View 5.

## Counterfactual computation and non-destructive behavior

Two read-only POST endpoints consume the existing immutable proposal:

- `/api/boundary-teaching/next`: rank eligible cases using current unsaved authorization lists.
- `/api/boundary-teaching/preview`: compute the two teaching alternatives for an unused eligible case.

They validate the proposal's boundary version against the current persisted boundary, its exact
graph/population and the accepted conservative decision configuration. Current runtime observations
must reconstruct the same graph key; stale context is rejected rather than silently previewed against
a different graph. The saved whitelisted inspection snapshots supply source context. These endpoints
never call the proposal-generation persistence path.

For each preview alternative, a disposable request retains the repair, conditions and inference
eligibility and adds the selected case to either the positive or counterexample list. Both call
**`infer_governed_boundary`**, the same frozen function used for normal proposals, on the same
prepared graph. They do not use a frontend simulator or a simplified decision mapping. The two
temporary full results are discarded after deriving the response summaries.

Each summary reports total likely-include/exclude/unresolved counts; transitions into each category;
cases remaining unresolved; materially changed proposal count and case IDs; result key and inference
timing. A material change is a **category change**, including the hypothetical teaching clamp.
Numerical support changes without category changes are not counted. Newly unresolved cases are
distinguished from cases that remain unresolved.

Preview requests issue no SQL INSERT/UPDATE/DELETE, do not flush or commit semantic state, and create
no proposal, boundary version, history entry, provenance event, authorization or repair. Existing
representation/graph disk caches can be warmed. Tests snapshot every persistent table before/after
repeated requests and monitor SQL writes; all table contents remain identical. Separate tests confirm
that graph adjacency, source cases, original request and original inference remain unchanged.

Only **Use as supporting example** or **Use as counterexample** changes the real working teaching
state. The normal shared proposal is then regenerated through the existing 400 ms debounce. Human
authorization is preserved, including explicit include on a newly marked counterexample. Persistent
boundary versions still require explicit Save, which executes no repair. The query never automatically
selects another teaching case after commitment.

## UI coordination and interaction

Teach Next uses the page's existing selected-case ID/set. The selected case is outlined in View 5,
its source row is revealed/highlighted in View 3, its stored map location is highlighted in View 2
where supported, and View 6's independent teaching/authorization controls target that case.
No second selection model is introduced.

View 6 displays two compact alternatives with category transitions, remaining/new unresolved counts,
total proposals and commit buttons. Selecting an alternative heading toggles temporary dashed amber
outlines for its changed cases in View 5. Current positions, labels, counts, teaching borders and
human glyphs remain those of the real boundary. The primary selection outline retains precedence.
Closing the ready preview discards its local response/highlights without changing the selection,
teaching, authorization or proposal. Users can continue reviewing or authorizing without more teaching.

Existing teaching controls for the recommended case remain disabled until both alternatives are
available. Authorization remains usable independently. Ranking responses match the authorization
snapshot used to choose a case; preview identity depends on the repair/teaching/conditions/proposal/
version, so an authorization-only edit does not invalidate a valid preview. Late responses following
changed teaching, a different proposal, historical inspection or stale-version conflict are ignored.

The preview temporarily compresses the existing View 6 orbit in the narrow fixed workspace.
Its content is capped at 220 px with scrolling, while authorization controls keep their fixed space.
Closing the preview restores the orbit area. View 5's core layout is unchanged.

Screenshots use explicit illustrative **UI fixtures**, not measured model predictions:
[View 6 preview](screenshots/phase5-teach-next/teaching-preview.png) and
[coordinated workspace/highlights](screenshots/phase5-teach-next/coordinated-preview.png).
Existing browser workflows refreshed their screenshots under the Phase 4 and repair-boundary directories.

## Offline comparison

The new script extends the previous harness by reusing its metrics, runtime population loader,
accepted Phase 3.5 split and frozen operating-point validation. It compares **exactly**:

1. Random: uniform choice from canonical context-valid eligible unused cases, with one fixed RNG
   trajectory per seed (`phase5-random-v1:mention:seed`).
2. Uncertainty-only: greatest `U_i`, then canonical ID.
3. Teach Next: the exact production query score and meaningful-impact policy.

All selection occurs without gold. In the evaluation harness only, one canonical erroneous seed per
available error type establishes a fixed oracle repair and an initial supporting example. After a
runtime-only choice, oracle repair applicability assigns that new teacher's role. Normal frozen
inference runs again, sequentially, at budgets 1/2/3. Gold is never attached to features, graph, runtime
DTOs or acquisition configuration.

The protocol and source hashes were frozen before reading gold. There was no weight/threshold sweep
or development-result fitting. Development and held-out mention populations remain disjoint. The
existing held-out set was evaluated once with this score; it was previously used in Phase 3.5 and
is not a new independent final test set.

For this offline comparison the boundary is the **entire mention population**, without the live
review-region cap or simulated authorization. Random and uncertainty-only can continue with eligible
low-impact cases; Teach Next can stop neutrally. Stopped boundaries carry forward at subsequent
budgets, so the main comparison retains the same paired seed cohort and reports actual judgments.
Raw artifacts also give feasible-only cohorts, which differ between methods and must not be treated
as paired comparisons.

Affected precision/recall hypothetically accept all likely-includes: an affected case changes its
current entity; gold scope is currently incorrect cases for which the fixed repair is applicable.
Benefit counts corrected cases. Damage counts previously correct cases made incorrect; wrong-to-wrong
changes reduce precision but are not counted as damage. Nothing was actually authorized/executed.
Counts repeat populations across different seed/error scenarios; they are not corpus repair outcomes.

### Held-out results

There are **62 paired seed/error scenarios in 36 error-bearing populations**. Of 68 held-out
populations, 32 have no applicable erroneous seed and are skipped. The initial one-teacher baseline
has precision **51.89%**, recall **32.01%**, benefit/damage **137/8**, unresolved **94.11%**.
This differs from Phase 3.5's aggregate across three teaching configurations; the inference is unchanged.

| Method | Additional-action budget | Precision | Recall | Benefit | Damage | Unresolved | Actual additional judgments | Reached budget / 62 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Random | 1 | 79.44% | 46.03% | 197 | 0 | 86.03% | 62 | 62 |
| Uncertainty-only | 1 | 69.64% | 40.19% | 172 | 1 | 84.89% | 62 | 62 |
| Teach Next | 1 | 70.61% | 46.03% | 197 | 0 | 78.51% | 58 | 58 |
| Random | 2 | 80.65% | 46.73% | 200 | 0 | 80.82% | 124 | 62 |
| Uncertainty-only | 2 | 73.13% | 45.79% | 196 | 0 | 79.59% | 124 | 62 |
| Teach Next | 2 | 79.01% | 44.86% | 192 | 0 | 65.09% | 111 | 53 |
| Random | 3 | 81.95% | 50.93% | 218 | 0 | 76.73% | 186 | 62 |
| Uncertainty-only | 3 | 79.68% | 46.73% | 200 | 0 | 74.02% | 186 | 62 |
| Teach Next | 3 | 80.30% | 49.53% | 212 | 1 | 50.67% | 160 | 49 |

At budget 3, Teach Next uses **14.0% fewer judgments** (mean 2.58 versus 3) and leaves fewer unresolved
cases, while precision/recall are slightly lower and damage is one versus random's zero. It does not
uniformly outperform random. A lower unresolved rate alone is not a safety improvement.

Excluding all queried teachers at budget 3 gives precision/recall/benefit/damage:

| Method | Unqueried precision | Unqueried recall | Unqueried benefit | Unqueried damage |
| --- | ---: | ---: | ---: | ---: |
| Random | 72.09% | 37.13% | 124 | 0 |
| Uncertainty-only | 68.90% | 33.14% | 113 | 0 |
| Teach Next | 72.19% | 38.46% | 135 | 1 |

The unqueried denominators differ with the selected teachers and are supplementary, not a fixed
case-budget comparison. For exception-bearing populations at budget 3, Teach Next precision/recall
are **62.59%/28.71%**, benefit/damage **87/1**, versus random's **65.96%/30.69%**, **93/0**.
Homogeneous populations reach 100% precision/recall for all three methods. Size/error-type breakdowns
are retained in the raw report, including the large-population precision limitations.

### Development results and unexpected behavior

Development contains 151 paired seed/error scenarios in 74 error-bearing populations. The fixed
score was not adjusted after these results.

| Method | Budget | Precision | Recall | Benefit | Damage | Unresolved | Additional judgments |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Random | 1 | 90.76% | 35.02% | 511 | 5 | 91.25% | 150 |
| Uncertainty-only | 1 | 71.92% | 43.18% | 630 | 30 | 85.73% | 150 |
| Teach Next | 1 | 73.36% | 49.83% | 727 | 49 | 74.45% | 149 |
| Random | 2 | 91.50% | 39.82% | 581 | 6 | 85.14% | 300 |
| Uncertainty-only | 2 | 86.16% | 46.95% | 685 | 27 | 80.70% | 300 |
| Teach Next | 2 | 76.37% | 58.26% | 850 | 158 | 60.75% | 288 |
| Random | 3 | 92.24% | 44.83% | 654 | 10 | 78.01% | 450 |
| Uncertainty-only | 3 | 86.60% | 41.19% | 601 | 13 | 74.83% | 450 |
| Teach Next | 3 | 80.35% | 56.89% | 830 | 157 | 47.24% | 423 |

High-impact queries can expand an incorrect but locally consistent boundary and substantially increase
hypothetical damage. Benefit/recall can decrease after more teaching because the frozen gates and
teaching barriers are nonlinear. These are observed model/selection limitations, not evidence of
an inference correctness bug. No retuning was performed. One random realization per seed, oracle
teaching, reused held-out populations and the full-population offline scope limit generalization.
The mechanism offers explainable local search; these results do not prove optimality or safer repairs.

Raw [development](benchmarks/phase5/development.json),
[held-out](benchmarks/phase5/held_out.json) and [protocol](benchmarks/phase5/protocol.json) artifacts
include complete trajectories, actual judgments, feasible-only cohorts, unqueried metrics, size,
homogeneous/exception and wrong-QID/over-link/under-link breakdowns. Reproduce from `backend/`:

```bash
.venv/bin/python scripts/evaluate_boundary_teaching.py --stage development
.venv/bin/python scripts/evaluate_boundary_teaching.py --stage held_out
```

## Runtime and latency

[Actual latency samples](benchmarks/phase5/latency.json) use five runs on real runtime populations,
the first/last canonical cases as fixed supporting/counterexample evidence, and no gold. All three
populations yielded a high-impact query; no preview fallback was needed. These are prepared-graph
core timings on macOS 26.3 arm64, excluding source retrieval, graph preparation, DB, serialization,
HTTP and rendering. The live recommendation/preview endpoints each validate/retrieve the graph;
these values are not an end-to-end latency guarantee.

| Population | Cases | Median Teach Next | Median two-alternative preview |
| --- | ---: | ---: | ---: |
| 12 years a slave | 13 | 1.05 ms | 5.41 ms |
| labour | 209 | 3.60 ms | 29.16 ms |
| united states | 561 | 9.56 ms | 84.44 ms |

Counterfactual inference skips read-only witness enrichment because the preview needs only category
changes/counts. It still runs the exact frozen decision pipeline. Real committed teaching refreshes
the full shared inference and its existing Phase 4 explanation cost. No extra cache, provider call,
ANN mechanism or rendering optimization was added. Reproduce with
`.venv/bin/python scripts/profile_boundary_teaching.py` using existing runtime sources/local encoder.

## Tests and interaction issues

Added backend tests (10) verify the exact score, component meanings and deterministic selection;
teacher/context/eligibility/actionability exclusions; undecided precedence and authorized fallback;
resolved structural candidates and neutral stopping; two complete pipeline outcomes and original
state/graph immutability; unsupported models/used cases/gold rejection; SQL read-only behavior across
every table; and stale-version/invalid-authorization rejection. Four evaluation tests verify exactly
three methods, gold-free choices, neutral judgments, frozen protocol validation and stopping summaries.

Four added page tests verify coordinated selection, preview-only outlines, supporting and counterexample
commitment without authorization, neutral no-preview behavior, teaching guards during computation,
authorization-independent previews and stale teaching-response rejection. One added browser test also
checks explicit close/discard behavior, current layout, highlights and absence of save/execute requests.

Validation:

- Backend Ruff app/tests: passed; new scripts also passed Ruff.
- Backend full pytest: **222 passed**.
- Frontend lint: passed.
- Frontend full `npm test`: **46 passed** across 11 files, default timeout unchanged.
- Frontend production build: passed, with the existing >500 kB bundle advisory.
- Relevant browser suite: **4 passed**, using route-mocked UI fixtures and one worker. Local server
  binding required sandbox escalation. API non-destructive tests use the real backend with an isolated
  test database; graph performance measurements use actual runtime data and the local encoder.

Two interaction issues were found and corrected: authorization-only changes initially invalidated a
still-valid preview, resolved by separate ranking/preview identity checks; and interactive descriptive
tooltips in View 6 intercepted adjacent controls, resolved by making those hints noninteractive.
No genuine inference bug was discovered. Existing versioning, optimistic locking, stale-version
protection, undo, provenance and save-without-execute regression checks remain passing. No gold-derived
fields are introduced or accessible to runtime acquisition/inference; gold stays in offline evaluation.

## Files changed

| Area | Files |
| --- | --- |
| Backend query/preview | `backend/app/boundary_graph/teaching.py` (new), `backend/app/real_data/teaching.py` (new), `backend/app/api/routes.py`, `backend/app/schemas.py` |
| Backend tests | `backend/tests/test_boundary_teaching.py` (new), `backend/tests/test_boundary_teaching_evaluation.py` (new) |
| Offline evaluation/profiling | `backend/scripts/evaluate_boundary_teaching.py` (new), `backend/scripts/profile_boundary_teaching.py` (new) |
| Frontend request/DTO | `frontend/src/api/client.ts`, `frontend/src/types/index.ts` |
| Shared coordination/preview UI | `frontend/src/features/repair-boundary/useBoundaryTeaching.ts` (new), `frontend/src/features/repair-boundary/BoundaryEditorPage.tsx`, `frontend/src/components/TeachNextPanel.tsx` (new), `frontend/src/components/RepairBoundaryView.tsx` |
| Temporary outlines/tooltip fix | `frontend/src/components/BoundaryInspectionView.tsx`, `frontend/src/components/BoundaryScopeOrbit.tsx` |
| Frontend/browser tests | `frontend/src/features/repair-boundary/RealBoundaryEditorPage.test.tsx`, `frontend/e2e/boundary-editor.spec.ts` |
| Documentation | `README.md`, `docs/decisions.md`, `docs/repair-boundary-workflow.md`, this report |
| Artifacts | Four JSON files in `docs/benchmarks/phase5/`, two screenshots in `docs/screenshots/phase5-teach-next/`, refreshed existing workflow/Phase 4 browser captures |
