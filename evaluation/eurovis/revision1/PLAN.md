# Revision 1: implementation plan (bounded)

One revision cycle. It fixes the three mechanisms the first evaluation exposed, then runs one predeclared comparison.
The original package in `evaluation/eurovis/` is left unchanged.

## Audit findings that drive the changes

| # | Finding (from the first evaluation's recordings) | Where in the code |
|---|---|---|
| F1 | Intent recovery marks a usage `stated` whenever its `clause` is verbatim in the convention, even when the treatment redefines the target. *love* became "the object of affection"; *history* became "the entity whose history is meant". P1 then repeats it ("…rather than a specific object of affection") and P2 receives it as a binding `target` requirement. | `intent.checked`, `intent.apply`, `compiler.INTENT`, `contextual._reading_request` |
| F2 | **Bug.** `WikidataKG.facts` asks only for `languages=en`. Wikidata now stores many English labels under `mul`, so items such as *The Prestige* (Q46551), *Christopher Nolan* (Q25191) and the *Alien* / *Last Jedi* / *Dune* films come back with an empty label and are dropped as "not in Wikidata or not recorded". It explains much of the 53 `candidate_missing` abstentions. | `kg.WikidataKG.facts`, `contextual.retrieve` |
| F3 | When the referent is named but the search finds unrelated items (e.g. "Trump" → *trumpet*), no recovery runs: the revised search fires only when every hint search returns zero hits. Abstentions do not distinguish a retrieval failure, a referent that is not a Wikidata item, and an ambiguous referent. | `contextual.retrieve`, `contextual.select` |
| F4 | A contextual `does_not_apply` makes the occurrence *not applicable*, so the existing link is kept. A convention that says "stays unlinked" cannot produce a NIL proposal. The compiled draft is always an entity label. | `compilation._contextual_resolution`, `compilation.evaluate` |
| F5 | Challenges are routed by the reviewer's concern alone. In View 4 only `outside_scope` reaches P3; `wrong_target` reaches only per-occurrence correction or reassessment, whatever the actual failure source. | `refinement.suggestions/agent_revision`, `RefinementWorkspace.tsx` (`p3Supported`) |

## Phase 1: changes (existing modules only)

1. **Intent preservation.** Files: `interpretation.py`, `intent.py`, `compiler.py`, `contextual.py`, `api/reference_planner.py`, View 3 `EvidenceWorkbench.tsx`.
   - Every `SemanticRequirement` gets an `authority`:
     - `human`: the convention's own clause;
     - `agent`: an inferred usage interpretation or paraphrase;
     - `refinement`: an authorized challenge revision;
     - `approved`: an agent interpretation the reviewer explicitly approved.
   - P2 receives binding requirements (human, refinement, approved) separately from non-binding `agent_interpretation`. The prompt says an agent interpretation never changes which entity counts as the target.
   - A new **fidelity check** (`intent.fidelity`) is one bounded structured call per interpretation. It compares the principle, each usage treatment and each P1 requirement paraphrase with the reviewer's words. Each is labelled `consistent`, `redefines_target`, `widens`, `narrows` or `contradicts`, with the reviewer's words quoted.
     - The check only ever **demotes**. A flagged item is withheld from P2 until the reviewer approves it in View 3, and the default is the reviewer's own words.
     - The `stated` basis now needs the check's agreement, not just a verbatim clause.
2. **Candidate recovery.** Files: `kg.py`, `contextual.py`.
   - Fix F2: request `en|mul` labels, preferring `en`, then `mul`.
   - P2b `candidate_missing` returns `missing_referent_name`: the referent's name as the context gives it, empty for an unnamed referent.
   - **One** recovery pass runs when P2b reports `candidate_missing` and the name is grounded. Grounded means the name is verbatim in the context or title, or it contains a hint name that is. The pass searches that name and at most one title-derived alias, verifies the new items, and re-asks P2b once for those occurrences only.
   - Each abstention gets an `abstention_kind`:
     - `candidate_missing`: named, but not found after recovery;
     - `not_represented`: no named referent, such as an event, a bounded group or an object;
     - `ambiguous`;
     - `insufficient_evidence`.
3. **Repair actions and routing.** Files: `interpretation.py`, `contextual.py`, `compilation.py`, `refinement.py`, `api/reference_planner.py`, View 4 `RefinementWorkspace.tsx`, `drawerUi.ts`, `types/referencePlan.ts`.
   - A new requirement kind, `unlink`, carries the convention's own "stays unlinked" clause. P2a gains the status `non_referential`.
   - NIL is proposed (`explicit_label` NIL, eligible and still subject to authorization) only when all three hold:
     - the reading holds a `human`-authority `unlink` requirement;
     - P2a returns `non_referential` with a verified quotation;
     - the current annotation is a link.
   - "Referent cannot be established" withholds; it never unlinks.
   - Every assessment states one action: `keep`, `set_entity`, `set_nil` or `withhold`.
   - `diagnose()` derives the failure source from the challenge and the occurrence's pinned trace, using predeclared rules:
     - `semantic_applicability` routes to P3, with the exact-exception fallback;
     - `incorrect_target` routes to per-occurrence correction;
     - `retrieval` routes to reassessment with recovery;
     - `insufficient_evidence` routes to withhold;
     - `intent_misinterpretation` routes to the View 3 intent review.
   - View 4 shows the diagnosis and offers the routed action first. P3 is reachable whenever the diagnosis is `semantic_applicability`, including from a "Wrong entity" concern. A fourth concern, "Misreads my convention", opens the View 3 review.
   - The following are preserved: exact exceptions, accepted-example checks, provenance, the A/B partition and non-destructive authorization.
4. **Tests** in `test_intent.py`, `test_contextual_inference.py`, `test_convention_compilation.py`, `test_refinement.py` and `ConsequenceOverlay.test.tsx`:
   - `mul` labels;
   - recovery trigger boundaries (named and grounded vs ungrounded vs unnamed; at most one pass);
   - NIL gating (a human unlink rule is required; an agent-only rule is refused; uncertain withholds);
   - fidelity demotion;
   - the routing table;
   - the View 4 route to P3 for a semantic wrong-entity challenge.
5. `docs/decisions.md` gets new decisions for each of the behaviour-changing research assumptions.

## Phase 2: validation (`evaluation/eurovis/revision1/`)

- `protocol.json` is frozen **before** any revised inference. It holds:
  - the code digests and prompt versions;
  - the model (unchanged, `gpt-5.6-sol`, low);
  - the case splits;
  - the triggers and comparison conditions;
  - the expected-label sets below.
- **Development.** The 14 original held-out cases were used to diagnose F1–F5, so they are *development* for this revision. They are compared original vs revised, and reported apart.
- **New held-out cases.** These are selected label-blind with the existing fixture builders and never inspected before the run:
  - new Reddit EL populations;
  - BioDivTab tables whose header equals a collected original (the authentic-header table set; not MAmmoTab).
- **Sets with expected labels.** All are specified before inference, without gold or model outputs. They were written by the implementing assistant, so the authors must confirm them:
  - an intent-fidelity set (convention × interpretation statements, faithful and redefining);
  - referent-identifiable occurrences for candidate recall;
  - a failure-type set (semantic-boundary challenges and non-boundary controls with the expected source).
- **Comparison.** Original code vs revised code on matched cases, conventions, baselines and KG snapshots, with each code version's own recorded P1/P2. Stale P2 answers are never reused across changed requirements.
- **Adjudication.** The original packets are already prepared. Revised packets are added. Convention-relative correctness is reported only from human packets. Benchmark gold is read only post hoc.

## Phase 3: visual analytics evidence

- Partition and authorization consistency on every revised what-if.
- Layout displacement across A/B, inspector resize and layout transitions (Playwright).
- Review-suggestion coverage and redundancy vs random and priority-only selection at equal budgets.
- 2–3 case studies on the revised system, including one rejected refinement.

## Phase 4: paper alignment

- A claim-to-evidence matrix for the four claims.
- What the revision corrected, what is unresolved, and what is not evaluated.

**Not available:** the manuscript (Abstract, Introduction, Sections 3–5) is not in the workspace. The audit uses the repository's framing documents and the Section 6 draft, and lists the claims to check against the manuscript.

## Stop conditions

- No new model, retriever, dashboard or research direction.
- Each prompt is changed once and frozen.
- One measured run.
- A correction that needs a redesign is reported as a blocker.
- Nothing is committed.
