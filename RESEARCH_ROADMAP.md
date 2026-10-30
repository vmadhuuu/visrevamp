# Research roadmap

This file separates three things: what the **application implements today**, what has been
**tested only in isolated experiments** (`experiments/`, never imported by the app), and what is
**proposed** for the new research direction. Nothing in the proposed list is implemented in the
application.

## 1. Implemented in the application

| Capability | Where |
|---|---|
| Review queue of repair opportunities (recommended + explored), dataset semantic map | `backend/app/real_data/{opportunities,exploration,global_semantic_map}.py`; View 1 |
| Source context of an occurrence (neighbour rows, same mention in other tables) | View 2; `backend/app/real_data/source_headers.py` |
| Candidate evidence (name, context, other cells, search rank; heuristics, not calibrated confidence) and the Enquiry Lens (validated evidence questions) | View 3; `backend/app/evidence_questions.py` |
| Seed correction (Keep / Replace / NIL) that defines the repair | View 3 → `app/correction.ts` |
| Repair-boundary inference: shared context graph, HarmonyGNN embedding, connection gates, inspection witnesses | `backend/app/boundary_graph/` (`mechanism.py`, `harmony*.py`, `inference.py`) |
| Petal / radial evidence field with proposal rings and human-decision cores | View 4 (`views/petal-graph/evidence-field/`) |
| Boundary teaching: supporting and counter examples, Teach Next, previews, contextual scope from a clue | View 4; `backend/app/real_data/teaching.py`, `boundary_graph/teaching.py` |
| Explicit include / exclude / defer; machine proposals only suggest | `state/boundaryState.ts`; View 4 |
| Consequence projection before saving (reviewer scope or "if the proposal were approved") | Consequence panel; `backend/app/consequences.py` |
| Versioned boundaries, stale-write conflict (409), provenance, undo / revert, history | `backend/app/repair_boundaries/service.py`; app bar |
| Interaction logging for studies | `services/interactionLogger.ts`; `/api/boundary-interaction-events` |

## 2. Tested in experiments only (not in the application)

All results use a **simulated** reviewer that answers from benchmark labels. No human study has
been run.

| Finding | Evidence |
|---|---|
| HarmonyGNN produced the same decisions as the same gates without the GNN on the text and table datasets tested | `experiments/annotation_repair_feasibility/research_decision.md`, `w1b_refined.md` |
| Ranking what to verify by expected repair impact beats random, uncertainty and diversity selection | `…/w1a_selection.md`, `…/w1b_refined.md` |
| Using confirmations as stopping evidence ("stop-aware" propagation) cuts damage on mixed populations | `…/w1b_refined.md` §4 |
| With a strong linker, the largest residual class is reference policy (NIL / KB snapshot) and disagreement between expert references; explicit conventions prevent damage that examples do not | `…/track_a_human_knowledge.md` |
| Generalising a correction into a convention without a preview is destructive; a preview of sampled consequences makes it safe but only pays off if a check costs well under a judgment | `…/track_a_human_knowledge.md` §6 |

## 3. Proposed direction (not implemented)

Each item is a design proposal. Status for all items: **proposed, not implemented**.

1. **Impact-aware verification selection** (proposed).
   - Rank which occurrences the reviewer verifies next by expected repair impact: the error
     likelihood of the members a correction would reach, not raw group size or uncertainty.
   - *Would touch:* the backend queue/opportunity ranking (`real_data/opportunities.py`) and the
     View 1 ordering.
   - *Evidence:* W1a/W1b.
2. **Counterexample-aware propagation** (proposed).
   - Confirmed or excluded occurrences act as stopping evidence. A correction propagates to a
     member only if it is nearer the corrected seed than any confirmation.
   - *Would touch:* backend propagation/inference (`boundary_graph/`), alongside or replacing
     HarmonyGNN after evaluation.
   - Must ship with tests for every boundary change (AGENTS.md).
   - *Evidence:* W1b (D1n).
3. **Human decisions about annotation authority and reference policy** (proposed; prototype on
   branch `reference-planner`: backend planner plus a View 2/3 slice for the two example cases at
   `?plan=osce` and `?plan=wall-street`. See [TECHNICAL_DESIGN.md](TECHNICAL_DESIGN.md)).
   - Make "which reference / KB snapshot / NIL policy governs" a first-class, versioned review
     object, separate from per-cell corrections, with its scope and provenance.
   - *Would touch:* a new backend model and API, and View 3 / View 4 decision surfaces.
   - *Evidence:* Track A §1–2.
4. **Evidence comparison and missing-target provision** (proposed).
   - Show conflicting evidence side by side: the model link, each reference's label, how the same
     entity is labelled elsewhere, and the policy text.
   - Let the reviewer supply a target that retrieval missed, with its source recorded.
   - *Would touch:* View 3 (Evidence & Decision Workbench) and entity search / provenance.
   - *Evidence:* Track A §3.
5. **Petal visualization for repair eligibility and consequences** (proposed).
   - Re-purpose the petal field so petals are sub-populations of one surface or convention, each
     marked eligible / stopped / needs-decision, with its consequence count.
   - *Would touch:* View 4 rendering (`views/petal-graph/evidence-field/`) and the consequence
     projection.
   - Today's petals show context layouts and HarmonyGNN path distance.
6. **Preview and authorization of proposed repairs** (proposed).
   - Before a correction is generalised, show a sample of its consequences in source context and
     require explicit authorization.
   - Measure how long a preview check takes against a full judgment: it pays off only if it costs
     under about 0.15–0.5 of a judgment.
   - *Would touch:* the Consequence Preview Panel, View 2 and backend consequences.
   - *Evidence:* Track A §6.

## Prerequisites before building the proposed direction

- Adjudicate a sample of reference-disputed and NIL-policy cases with two reviewers (κ). Every
  current number is relative to references shown to be inconsistent.
- Re-freeze or retire the stale frozen protocols. `docs/benchmarks/phase5/protocol.json` records
  a SHA-256 for `frontend/src/features/repair-boundary/boundarySpectrum.ts` that already differs
  from the file, from before the 2026-10-29 refactor.
- Keep AGENTS.md invariants:
  - every correction produces a preview;
  - recommendations still need approval;
  - exclusions stay visible;
  - apply is transactional and version-checked;
  - undo preserves history;
  - no provider calls in rendering or propagation preview.
