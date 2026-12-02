# One annotation-repair framework for text and tables

**Research framing:** context-dependent bulk repair of existing entity links under limited human
effort. An *occurrence* is one existing link under review (a mention in a document or a cell in a
table). A human supplies intent, authority and verification as scoped decisions. A deterministic
planner previews their consequences before anything is saved, and nothing is applied.

```
Discover (View 1) → Inspect (View 2) → Human evidence / decision (View 3)
   → Counterfactual consequence verification (View 4) → Refinement and authorization (View 3 ledger)
```

Decisions are recorded in `docs/decisions.md`, entries 243–247.

## Established vs experimental

| | What | Where |
|---|---|---|
| Established | One case model for both media: `Case.medium`, and a `TableCell` on table occurrences | `backend/app/reference_planner/schemas.py` |
| Established | Source-container adapters for text documents and real tables (see below) | `reference_planner/sources.py` |
| Established | A medium-blind governed planner: scopes, explicit exceptions, constraints, conflicts, abstention, versioned ledger, preview and undo | `reference_planner/planner.py`, `ledger.py` |
| Established | Evaluation gold withheld from every reviewer-visible case and planner input | `app/evaluation/gold/`, `app/evaluation/reference_gold.py` |
| Established | Views 1–4 adapted to the medium; Consequences is View 4; HarmonyGNN Boundary kept as "Legacy boundary" | `frontend/src/governance/medium.ts` and the views |
| Established | Annotation conventions: recorded intent (draft → authorized), executable only through saved decisions that cite them; never compiled or read by the planner | `reference_planner/conventions.py`, View 3 A |
| Established | Intent-to-repair compilation: approved structured interpretations (declarative predicates), KG retrieval of targets, eligible-only planner drafts under human precedence, clause-level obligations on each label's own statements; semantic correctness never adjudicated | `reference_planner/interpretation.py`, `compilation.py`, `compiler.py`, View 3 A |
| Established | Contextual repair inference (P2a assess → verified KG candidates → P2b select or abstain) as model-supported evidence for the same planner, pinned per compilation and re-asked only when a requirement changes; P3 counterexample-guided refinement with a contrastive check and an exact partition; licensing-gated per dataset | `reference_planner/contextual.py`, `refinement.py`, docs/decisions.md 281–285 |
| **Experimental, hidden** | Decision-sensitive verification questions, planned counterfactually (main UI hides it; `?exp=verify`) | `reference_planner/experimental/`, View 4 "Verify · exp." |
| **Experimental** | Disagreement-ranked "Worth a look" mentions | `views/petal-graph/consequence/consequenceModel.ts` (elicitation section) |

The source-container adapters provide four things for each medium:
1. native renderer data;
2. context attributes and provenance;
3. label-independent features;
4. candidate evidence.

Not built, by design:
- automatic multi-target rule learning;
- new GNNs;
- paid model calls;
- new visualizations.

When a population has several plausible targets, the human settles them with explicit scoped
decisions, for example one per table or per `column_header` value.

## The common annotation case

- **Current annotation:** the case's `working_reference` source, for example ReFinED's or GRASP's
  links, or the AIDA annotation.
- **References:** optional, and shown only when the dataset declares them reviewer-visible.
- **Gold:** never inside a review case. Builders write it to `app/evaluation/gold/reference_planner/`.
  - Only `app/evaluation/reference_gold.py` reads that directory.
  - A test fails if any module outside `app/evaluation` mentions it.
  - Another test scans every planner response for withheld sources.
- **Text occurrences** carry `context.left/right`.
- **Table occurrences** carry `cell`:
  - the real rows;
  - the source's own headers, verified against the original MAmmoTab table, and never "colN";
  - the caption, coordinates and header provenance.
- **The planner** reads only `sources.context_text` / `condition_text`. The same population
  therefore gets identical outcomes in either medium (`tests/test_source_containers.py`).

## Populations

| Dataset | Medium | Current link | Reviewer-visible evidence | Withheld | Selection |
|---|---|---|---|---|---|
| AIDA CoNLL-YAGO (5 cases) | text | AIDA annotation | CleanCoNLL reference, ReFinED, prior linker | nothing | hand-picked walkthroughs |
| MSNBC (11) | text | ReFinED | ReFinED's top-k candidates | MSNBC gold | **by gold disagreement** (known bias, decision 244) |
| Reddit EL (15) | text | ReFinED | ReFinED's top-k candidates | annotator majority and panel | **by gold disagreement** (known bias) |
| MAmmoTab (3) | table | GRASP (SemTab 2025) | Wikidata candidates from the KG cache | CEA ground truth | label-blind (GRASP inconsistency across tables) |

The MAmmoTab cases are "Liberal" (Canadian, UK and Australian parties across tables), "Los
Angeles" (the city, the Dodgers or the Angels, following the column header) and "Netherlands".

## Validation

| Requirement | Evidence |
|---|---|
| Ordinary correction, scoped decision, preview, save, undo: text, no reference | e2e `text-datasets.spec.ts`, "No-reference text dataset" |
| The same for a real table with genuine headers | e2e `text-datasets.spec.ts`, "Table dataset" |
| Multiple plausible targets settled by scoped decisions | `tests/test_table_datasets.py::test_multiple_plausible_targets_…` |
| Conflicts, exceptions, abstention as for text | `test_table_datasets.py::test_table_conflicts_…`, e2e OSCE conflict |
| Identical planner semantics, text vs table | `tests/test_source_containers.py` (every decision kind and outcome status) |
| No gold leaks into the workflow | `tests/test_gold_isolation.py`; the e2e tests check that no withheld source name appears |
| No annotation changes during preview or verification | `test_table_datasets.py::test_table_preview_is_read_only_…`; e2e write tracking |
| Experimental verification | `tests/test_verification_questions.py`, `VerificationQuestions.test.tsx` |

## Limitations

- **MSNBC and Reddit populations were chosen by gold disagreement.**
  - A label-blind re-selection finds different, mostly uninformative surfaces, and ReFinED is
    confident on Saban and Trump.
  - So any accuracy measured on these populations is biased toward error-rich cases.
- **Reddit's annotator panel is now withheld**, because it is the source of the gold. View 1's
  "Annotators differ" filter is empty for Reddit.
- **The legacy machine-boundary path still caches HarmonyGNN proposals** when a cell is selected.
  These are machine suggestions, not annotations.
- **Human value is still unproven.** It has not been shown that the verification questions reduce
  human actions per net repair, or that human intent beats simpler methods.

## Rebuilding

```bash
cd backend
.venv/bin/python -I scripts/build_text_dataset_fixtures.py data/external/msnbc --selection keep
.venv/bin/python -I scripts/build_table_dataset_fixtures.py
.venv/bin/python scripts/build_text_context_maps.py mammotab
.venv/bin/python -m app.cli refresh-planner-regions [--force]   # rebuild stored regions in place
```
