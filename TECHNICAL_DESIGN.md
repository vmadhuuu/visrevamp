# Technical design: reference-aware repair planner

**Status:** prototype on branch `reference-planner`. It has a backend planner and a View 2/3
slice for the two example cases (`/?plan=osce`, `/?plan=wall-street`). It is deterministic and
makes no LLM or network calls. Planner cases are never sent to the Enquiry Lens provider.

**Code:**
- `backend/app/reference_planner/`: `schemas.py`, `planner.py`, `ledger.py`, `cases.py`,
  `region_bridge.py`, `fixtures/`
- API: `backend/app/api/reference_planner.py`
- Migration: `backend/migrations/versions/0013_reference_decisions.py`
- Tests: `backend/tests/test_reference_planner.py`, `test_reference_plan_bridge.py`
- TypeScript contracts: `frontend/src/types/referencePlan.ts`, `frontend/src/services/referencePlanApi.ts`
- Frontend:
  - `frontend/src/governance/` (hook, context, form rules, outcome vocabulary);
  - `views/source-context/SourceContextExplorer.tsx` (`ReferenceEvidenceStrip`);
  - `views/evidence-workbench/EvidenceWorkbench.tsx` (`AuthorityDecisionPanel`);
  - `e2e/reference-governance.spec.ts`.
- Walkthroughs: [docs/reference-planner/walkthroughs.md](docs/reference-planner/walkthroughs.md)

## Problem

AI linkers, reference annotations and annotation policies disagree. Track A found that the largest
class of residual disagreement on AIDA is a matter of *policy and authority*, such as which KB
snapshot governs NIL or which expert reference to follow, rather than a model error. The planner
lets a human state such decisions with an explicit scope. It then computes, before anything is
committed, what each decision would change, retain, block, leave in conflict or leave unresolved.

## Entities and relationships

```mermaid
flowchart LR
  O[Occurrence<br/>mention + context] -- "labelled by" --> R1[Reference A label]
  O -- "labelled by" --> R2[Reference B label]
  O -- "predicted by" --> P[AI prediction<br/>score, margin, top-k, provenance]
  D[Decision vN] -- "scope ∋" --> O
  D -- "prescribes" --> L[Label: entity / NIL / missing]
  C[forbid_label decision] -- "blocks / contradicts" --> D
  X[counterexample] -- "stops" --> D
  D -- "supersedes" --> D0[Decision vN-1]
```

- **Case:** a population of occurrences. `working_reference` supplies each occurrence's
  **current** label, i.e. the annotation being repaired.
- **Label:** one of three kinds.
  - `entity` must carry a KB id.
  - `nil`.
  - `missing` is a target the human can describe but the KB lacks. It is forbidden from carrying
    an id, so no entity is ever invented.
- **Edges are computed, not stored.** Scope membership is computed per plan. The only stored
  graph is the version chain of each decision.

### What "current" means

Three kinds of label meet in one occurrence. Neither the planner nor the workspace may silently
give "current" a different meaning.

| Term | Planner (`reference_planner/`) | Table workspace (`AnnotationCase`) | Bridged planner regions |
|---|---|---|---|
| **Working annotation**: the label under repair | `Outcome.current` = the `working_reference` label (AIDA gold in both fixtures) | `current_predicted_entity`: the output of an AI annotation run | `current_predicted_entity` carries the working reference label; `dataset_metadata.working_annotation_source` names it (`reference:aida`) |
| **AI prediction**: model output, evidence only | `Occurrence.predictions[]` (ReFinED, prior linker) | candidate scores and search rank | listed as candidates; `evidence.sources` names who gives each and `evidence.source_kinds` whether it is a reference or a prediction |
| **Competing reference**: another annotation authority | `Occurrence.references[name]` (CleanCoNLL) | none | shown in View 2 and View 3 by the governance module |

**Rules:**
- **The working annotation and an AI prediction are never merged.** A planner outcome compares a
  decision's label with the working annotation. A prediction counts only when a decision names
  it as a source (`nil_policy.sources`).
- **The UI labels the working annotation by its source.** It says "working annotation (AIDA)", not
  "AI prediction", whenever `working_annotation_source` is not an AI run.
- **The entity-correction workflow edits the working boundary only.** Keep / Replace / NIL and
  include / exclude change the working boundary and never touch the reference-decision ledger.
- **Reference decisions are recorded in the ledger only.** A decision never edits the working
  boundary.

## Decision schema

| kind | Required fields | Prescribes, per occurrence in scope |
|---|---|---|
| `select_reference` | `reference` (a reference **or an AI prediction source**) | that source's label, or *unresolved* if it has none |
| `nil_policy` | `keep_nil`, or `link_from_sources` + ordered `sources` | only for currently-NIL occurrences: keep NIL, or the first entity a listed reference/prediction gives (*unresolved* if none) |
| `explicit_label` | `label` | that label; a `missing` label is *unresolved* (no entity to apply) |
| `confirm_current` | none | the current label; this is a counterexample / stopping constraint |
| `defer` | none | *unresolved* |
| `forbid_label` | `label` | nothing; it constrains other decisions in its scope |

**Fields on every decision:**
- `scope`, `exclude_ids` (occurrence-specific exceptions), `rationale` and `actor`;
- stored by the ledger: `id`, `version`, `status` (`active` / `retracted`) and `created_at`.

## Scope and constraints

- **Scope kinds and precedence:** `annotation` (4) > `document` (3) > `subgroup` (2, all
  conditions on context, title, surface, NER, or any occurrence feature via
  `{field: "feature", key}`) = `similar` (2) > `corpus` (1).
- **Context groups are data:** occurrences may carry any label-free `features` (for example a
  newswire desk or a table layout). The UI offers each one with 2–12 values as a grouping, and a
  feature condition scopes a decision to one group.
- **Unauthorised propagation is invalid by construction** (schema errors, HTTP 422):
  - every scope except `annotation` is limited to one normalised `surface`, unless `cross_surface`
    is set;
  - `corpus` and `cross_surface` scopes require a written `justification`;
  - references, sources, occurrences and documents must exist in the case.
- **Exceptions:** an occurrence in a decision's `exclude_ids` is never touched by it.
- **Similarity scope (counterexample-aware):** an occurrence joins only if all of these hold:
  - its token-Jaccard context similarity to the nearest positive seed is at least the threshold;
  - that similarity is greater than to the nearest counterexample;
  - otherwise it is reported as *stopped*.
- **Context constraints (`forbid_label`):** the **most specific** matching constraint decides,
  whatever the decision ids or their order.
  - When that constraint is more specific than the prescribing decision, it **blocks** it, so a
    corpus policy cannot enter a forbidden context.
  - When the prescribing decision is at least as specific, the two human decisions
    **contradict**. The prescription stays a candidate at its own level, marked
    `contradicted_by`. If it reaches the winning level the outcome is *conflicting*; a more
    specific decision can still settle the occurrence.
- **Scopes that would silently do nothing are rejected** (HTTP 422):
  - a surface no mention has (e.g. a typo);
  - a scope that contains no mention of the case;
  - a similarity seed or counterexample of another surface.
- **Ineffective parts of valid decisions are warned about** in `Plan.warnings`:
  - exceptions outside the scope;
  - a scope in which every mention is excluded or stopped;
  - a NIL policy where no mention is currently NIL.
- **`Plan.reach`** gives, per decision, how many mentions are in its scope, excluded or stopped.

## Consequence computation (per occurrence)

1. **Membership.** Evaluate every active decision's membership: in, out, excluded or stopped.
2. **Prescriptions.** Compute each in-scope prescription. Drop or flag those hit by a
   `forbid_label`, as above.
3. **Resolution.** The highest precedence level among the remaining prescriptions wins.
   - Every decision at that level must ask for the same thing: the same label, the same missing
     target, or "unresolved" (deferral, a reference without a label, a NIL policy without a source
     entity).
   - If they differ, or one of them is contradicted by a constraint, the outcome is
     **conflicting**. All of them are listed and none is chosen.
   - So a deferral and an explicit label at the same level conflict. Two deferrals agree. A
     confirmation agrees with an explicit label equal to the working annotation.
4. **Status:**
   - **changed:** the winning label differs from the current one and can be applied.
   - **retained:** the current label stays and nothing wanted to change it.
   - **blocked:** the current label stays, but at least one decision would have changed it and was
     stopped. Each stop records `decision_id`, `would_assign` and `by`, which is one of
     `exclusion | counterexample | more_specific_decision | constraint | deferral`.
   - **conflicting:** human decisions disagree at the same level, or contradict a constraint.
   - **unresolved:** deferred, a missing KB target, no reference label, no source entity, or a
     working label that a constraint forbids. Such a label is never silently retained.
5. **Disputes.** Every outcome also lists the `dispute`: the references and predictions that
   disagree with the current label.

**Plan output.** The plan carries `counts`, `reach`, `warnings`, the decision versions it used, a
`fingerprint` and `committed: false`.
- The fingerprint is a sha256 over the planner version, the case id, a digest of the case content
  and the decision versions. A regenerated fixture therefore never matches an old preview.
- Plans are pure functions of their inputs. The same decisions give the same plan whatever their
  order or ids, which tests check over permutations and id relabelings.

## Versioning and provenance

`reference_decisions` and `reference_decision_versions` form an append-only ledger.

- **Actions:** each create, revise, revert (undo) or retract writes an immutable version with
  `action`, `actor`, `reason` and `based_on_version`.
- **Stale writes:** writers send `expected_version`. A stale write gets **409**, and a concurrent
  duplicate version is caught by the unique index.
- **Undo** appends a copy of the previous version, so history is never rewritten.
  - Undoing a retraction re-activates the decision.
  - Undoing an undo re-applies the undone change.
  - Undo on version 1 is a 409.
- **Retracted** decisions leave the plan but keep their history. They cannot be revised or
  retracted again (409).
- **Limits.** Requests are size-limited: at most 50 draft decisions per preview, 500 ids per list,
  and 2,000 characters per rationale or reason.
- **`actor` is self-asserted.** There is no authentication, as in the rest of the app, so
  provenance cannot be trusted across users until there is.

This mirrors the invariants of the existing repair-boundary store (`repair_boundaries/service.py`).

## API

| Method | Path | Effect |
|---|---|---|
| GET | `/api/reference-plans/cases`, `/cases/{id}` | example cases (read-only fixtures) |
| POST | `/cases/{id}/region` | the case as an ordinary review region, created once (idempotent; 409 if the stored region came from other fixture content); writes no boundary and no decision |
| POST | `/cases/{id}/preview` `{draft_decisions, include_saved, without_saved_ids}` | plan of saved and draft decisions; **no writes** |
| GET | `/cases/{id}/plan`, `/cases/{id}/decisions` | plan of saved decisions; current decision versions |
| POST | `/cases/{id}/decisions` | create v1 (201) |
| PATCH | `/decisions/{id}` `{expected_version, decision, reason}` | new version, or 409 |
| POST | `/decisions/{id}/revert`, `/retract` `{expected_version, reason}` | undo or retract as a new version, or 409 |
| GET | `/decisions/{id}/versions` | provenance |

## Example cases (real data)

The cases are generated by `backend/scripts/build_reference_planner_fixtures.py` from the
feasibility experiment's recorded data:
- AIDA CoNLL **dev** mentions only, so no test labels are read;
- the original AIDA and CleanCoNLL labels;
- ReFinED and prior-linker predictions with scores and top-k;
- reference-usage counts.

The context snippets are Reuters text (licensed): keep this repository private or strip them
before publishing.

**OSCE** (11 mentions, 3 documents):
- CleanCoNLL authority: 8 changed, 3 retained.
- AIDA authority: 0 changed.
- "Link what ReFinED links" NIL policy: 11 changed.
- CleanCoNLL authority plus that NIL policy: **3 conflicting**, exactly the mentions where
  CleanCoNLL keeps NIL.
- A document-level decision, with one deferred headline exception, settles them: 10 changed,
  1 unresolved.

**Wall Street** (10 mentions, 4 documents):
- The naive "same text, same target" rule changes 8.
- CleanCoNLL authority changes only 2, to **different** targets (Wall Street and NYSE).
- A seed plus a counterexample stops 2 mentions and spreads to none.
- A context constraint blocks the blanket rule in 4 stock-market sentences; one mention's working
  label is itself forbidden, so it becomes unresolved; a missing target is recorded without an id.

## What is new and what is reused

**Reused or established:**
- **Versioning and stale-write checks** copy the repair-boundary ledger pattern.
- **"Most specific rule wins"** is the standard specificity ordering of rule and policy systems.
- **`forbid_label`** is a cannot-link / denial constraint, as in constrained clustering and
  data-cleaning systems with integrity constraints.
- **The similarity scope** is nearest-seed label propagation with negative seeds: the D1n rule
  from the feasibility experiments, made lexical and deterministic.
- **Competing references** resemble truth discovery, but the planner does **not** estimate truth.

**New here, for this project:**
1. **Reference authority and NIL/KB policy as first-class, scoped, versioned human decisions**,
   separate from per-cell corrections.
2. **A `missing` label kind**, so an intended target can be recorded without fabricating a KB
   entity.
3. **Contradictions between human decisions surface as `conflicting`**, never resolved by
   recency or priority.
4. **A five-way consequence model with blocking provenance:** for every untouched occurrence,
   which decision would have changed it and what stopped it.
5. **Safety rules:** surface-limited scopes and a justification requirement for corpus or
   cross-surface scope.

The algorithmic machinery is deliberately simple. The research contribution would rest on the
*governance interaction* (who decides authority, with what preview), not on the planner's
novelty.

## Limitations

- **Two fixture cases** (21 mentions), not connected to the live `RiskRegion` / `AnnotationCase`
  data. Real datasets do not yet store competing references per case.
- **Lexical similarity is weak.** In the Wall Street walkthrough it spread nothing beyond the
  seed. Embedding similarity (as in W1b) would need the experiment embeddings in the backend.
- **The default similarity threshold (0.2) is arbitrary.** It has not been calibrated.
- **`keep_nil` is a label-level policy.** It does not consult a real KB-snapshot inventory, which
  the human would have to supply.
- **No apply path, by design.** Applying an authorised plan transactionally (with undo on the
  annotations themselves) is future work and must reuse the existing apply invariants.

## Integration into Views 2 and 3 (implemented for the two example cases)

| Piece | Files | What it does |
|---|---|---|
| Region bridge | `backend/app/reference_planner/region_bridge.py`, `POST /cases/{id}/region` | one `AnnotationCase` per occurrence; one "table" per document with rows = its mentions in reading order (Before / Mention / After); working annotation in `current_predicted_entity` with `working_annotation_source`; candidates from every reference and prediction with their sources |
| Repair Impact routing | `backend/app/api/routes.py` (`/consequence-projections`) | the projection follows the seed's own population (MAmmoTab loader ids → MAmmoTab runtime; anything else → stored runtime population), not the client's dataset key; this removed the 404 for regions opened by URL |
| Provider guard | `backend/app/evidence_questions.py` | `reference-plan:` tables return `unavailable` without calling the provider (licensed text; no new LLM calls) |
| Page | `frontend/src/app/BoundaryEditorPage.tsx` | `?plan=<case>` opens the bridged region like an explicit fixture region; `GovernanceScope` wraps Views 2 and 3 |
| State | `frontend/src/governance/useReferenceGovernance.ts`, `context.ts`, `GovernanceContext.tsx` | case, saved decisions, one draft; debounced preview (POST `/preview`, read-only); save / undo / retract with 409 handling; `planDelta` lists what a draft changes |
| Form rules | `frontend/src/governance/decisionForm.ts` | form → `DecisionDraft`, mirroring the backend's scope and label rules so errors show before preview |
| View 2 | `views/source-context/SourceContextExplorer.tsx` (`ReferenceEvidenceStrip`) | source sentence; each source's label vs the working annotation; the same text across the case with saved or previewed status |
| View 3 | `views/evidence-workbench/EvidenceWorkbench.tsx` (`AuthorityDecisionPanel`, tabs, `EntityDiagnosisView` role label) | decision kind, scope, exceptions, rationale, preview, save; versioned ledger with undo, retract, history |

**Separation.**
- The entity-correction tab is the default and is unchanged.
- Governance state never calls the working boundary's `commit()`. The boundary actions never call
  `/api/reference-plans/decisions`.
- The e2e spec checks both directions.

**Not implemented yet:**
- **View 4** and the petals show nothing of the plan. The scope picker and outcome glyphs are
  still proposals.
- **The Repair Impact panel** still projects the entity correction only. It does not show the
  planner's five outcome statuses.
- **There is no apply path.** A saved decision changes no annotation.
- **Revising a saved decision** (PATCH) is available in the API but not in the panel. The panel
  saves, undoes and retracts.
- **Forbid-label constraints** use the label choices of the selected mention only.
- **Subgroup scopes** offer one "context contains" condition, without NER or title conditions.
