# Mixed-initiative boundary steering: capability audit and design proposal

Status: **proposal**. Nothing in sections 3–6 is implemented yet. The numbers in sections 4 and 5
were measured on 2026-10-18 against the current runtime (HarmonyGNN-R1, frozen policy), using a copy
of the local database. They are development observations, not accuracy or transfer results.

The goal is that a reviewer's actions change the repair hypothesis, the evidence shown, and the
proposed repair population, while the machine offers adaptive guidance. Machine proposals,
human-authored rules, teaching feedback and authorization stay separate and visibly distinct.

## 1. Four channels, one grammar

| Channel | Authored by | Stored as | Encoding (existing grammar) | Can it authorize? |
|---|---|---|---|---|
| Machine proposal | inference | `BoundaryProposal` nodes | outline ring: blue Change / gold Review / green Keep | never |
| Human rule (scope) | reviewer | `contextual_conditions` on the version | **new:** rule chip in View 4's header and a dashed mask over excluded petals | never; it only constrains inference |
| Teaching feedback | reviewer (seed automatically, decision 191) | `positive_example_ids` / `counterexample_ids` | core shape: square / diamond; dashed ring for the seed | never |
| Authorization | reviewer | include / exclude / defer lists | solid core fill | **only this channel** |
| Guidance (Challenger) | machine, on request | not stored until a human acts on it | **new:** dotted ink outline plus a numbered card | never; accepting a card only runs a preview |

Every new interaction must write to exactly one of the human channels, appear in undo and in
provenance, and leave authorization untouched unless the reviewer uses Include, Exclude, Defer or
Approve Scope.

## 2. What the backend supports today

Verified against the code. File references are relative to `backend/app`.

| Interaction | Already supported | Integration only (frontend / small API) | Needs research and validation |
|---|---|---|---|
| **Example-driven teaching delta** | Yes. Proposals are deterministic for identical inputs (`result_key`, `boundary_graph/harmony.py`), and node identity (`case_id`) and the population are stable under teaching. `/boundary-teaching/preview` returns `changed_case_ids` for "if supporting" and "if counterexample" (`boundary_graph/teaching.py`). | Highlight entered and left cells; show the preview before committing. Preview does not return per-case before/after states (small API addition). | Not for the mechanics. The value of teaching guidance is unproven: Teach Next was no better than random (decision 106). |
| **Semantic scope rule** | Partly. Header, table, surface and annotation-type conditions (`equals`, `contains`, `not equals`) act as a hard eligibility mask, persisted with the version and validated in provenance (`real_data/proposals.py`). | Author the rule from a View 2 header, a View 4 petal or a View 1 matrix row, with a preview. The consequence and apply paths are not condition-aware (`ConsequenceProjectionRequest` has no conditions). For MAmmoTab the stored key is the benchmark `colN` (decision 189). | Row-value relations ("Season = this row's season"), entity-type, OR/IN and cluster rules. The evaluator raises on unsupported fields. |
| **Boundary steering** | No. The thresholds are module constants (`boundary_graph/harmony_core.py`), with no per-request override, and `mechanism_of` rejects any result not produced with the frozen policy (`boundary_graph/mechanism.py`). | Read-only near-gate ("fragile") marks from existing node fields. | Any user-facing operating point. Decisions 96, 127 and 177 forbid retuning; the Keep gates were never evaluated. |
| **Version comparison** | Mostly. Node identity is stable; saved versions record `inference_proposal_id` and `result_key` in provenance; nodes are persisted in `BoundaryProposal`. | Diff by `case_id` within the session now. Across saved versions, add `GET /boundary-proposals/{id}` (none exists). | No. |
| **Boundary Challenger** | Signals only: reason codes (`mixed_neighborhood`, `insufficient_connection`, …), gates, witnesses, preview `changed_case_ids`, the consequence `divergent_label` / `nil_mismatch` / `annotator_disagree`, and risk signals. | A non-LLM challenger built from these signals. | An LLM challenger. No runtime service exists (decision 190), `enable_llm_explanation` is defined but unused, and the offline agent pilot had 53% change precision. |

## 3. Interaction design

### 3.1 Example-driven teaching with visible consequences
- **Hover before committing.** When the reviewer hovers Teach ▲ or ▼ for the selected cell, call
  `/boundary-teaching/preview`. The radial field then ghosts the outcome: cells that would enter
  Change get a thin blue halo, and cells that would leave get an amber hollow ring. The View 1
  strips show the same split per header. Nothing changes until the click.
- **After committing.** Entered and left cells keep their halo or ring until the next human action.
  The existing `+N / −N` header chips select them. The impact bar already shows per-outcome deltas
  (decision 192).
- **Guard.** If a counterexample's preview removes more than half of the current Change cells, a
  Challenger card asks whether the reviewer meant a scope rule instead (see 4.3 and 5.2).

### 3.2 Direct semantic scope rules
- **Sources.** Click a View 2 column header ("Apply only to cells under *phylum*"), a View 1 matrix
  row label, or a View 4 petal label.
- **Preview step.** The rule is computed as a proposal with that condition. The field dims
  excluded petals behind a dashed mask, and a compact delta ("−21 Change, all *class*") is shown.
  The reviewer chooses **Apply rule** or **Discard**. Applying writes `contextual_conditions`; this
  goes through undo and is recorded in provenance as human-authored.
- **Honest scoping.** If the rule would not change the eligible population, disable it and give
  the reason. For MAmmoTab J2 League every cell has the stored key `col2`, so a "League" rule is a
  no-op (section 5). If the rule would exclude a teaching example, offer the two explicit
  resolutions: remove the example, or drop the rule. The backend rejects the combination with a 409.
- **Integration needed.** Pass conditions to the consequence projection so the impact bar
  reflects the rule directly, not only through inference.

### 3.3 Interactive boundary steering, without a confidence slider
The audit argues against exposing thresholds: they are frozen, evaluated as a set, and docs reject
retuning. Steering should instead come from evidence the reviewer adds, which the mechanism already
interprets:
- **"Broader?"** For a petal with Review cells, preview "one more supporting example here" using
  the `/preview` alternative on its most connected Review cell. The number of cells that would
  join is shown on the petal.
- **"More selective?"** Preview a header or table rule (3.2), or a counterexample (3.1).
- **Fragility, read-only.** Mark cells whose connection or learned share lies within ±0.03 of their
  binding gate (`parameters.gates`) with a tick on their ring. This tells the reviewer where the
  boundary is sensitive without changing it.
- **Research path, not proposed for now.** Two pre-registered operating points from the existing
  one-sided connection sweep (0.80 / 0.85 / 0.90, `docs/benchmarks/threshold-sensitivity`). These
  would have to be validated on held-out data and registered so that `mechanism_of` accepts them,
  before being offered as named presets.

### 3.4 Boundary comparison
- **Previous.** Means either the proposal before the last human action (session) or a saved
  version (needs the GET endpoint).
- **On the radial chart.** A "Compare" toggle freezes positions to the previous layout. Positions
  depend on distance to the teaching examples, so otherwise they would move. A thin outer ring then
  shows the previous suggestion, and the core and inner ring show the current one. Cells whose
  suggestion changed are drawn on top; unchanged cells dim slightly.
- **Numerical delta.** A compact transition summary in View 4's header, e.g.
  `Change 21 → 47 (+26: 15 class, 11 phylum)`, using the matrix's header grouping.
- **Exit.** Leaving Compare glides nodes to the current layout with the existing motion.

### 3.5 Boundary Challenger (the lightbulb)
The Challenger is an optional, on-demand list of at most three cards. Each card states its
evidence and offers **Investigate** (runs a preview or selects cells; never decides), **Dismiss**
(logged, suppressed for this hypothesis) and **Redirect** (choose another petal, header or link to
probe). The first version is computed only from existing signals:

| Card | Trigger (existing signal) | Investigation |
|---|---|---|
| Informative counterexample | A Change cell in a different header or petal than every supporting example, or whose current link differs from the seed's (`divergent_label`) | Select it and show View 2 side by side with the seed; offer Teach ▼ with its preview |
| Contrast pair | Two cells in the same petal with different suggestions (`mixed_neighborhood`) | Show both rows in View 2 and their witness paths |
| Clarifying question | A teaching preview removes much of Change across headers (4.3), or a rule would be a no-op (5) | "Did you mean: only cells under *phylum*?" with the rule preview |
| Fragile region | A petal dominated by near-gate cells | Select it and suggest one more example there |

An LLM layer may later rephrase or prioritise cards. Under decision 190 it may use only the cited
source cells, verified metadata, entity evidence and graph explanations. It must label
unsupported inferences, and it can never change scope, teaching or authorization.

## 4. Walkthrough A — BioDivTab "Actinobacteria" (verified case)

**Population.** 52 cells in 2 tables. "Actinobacteria" appears in both the *phylum* column (26
cells) and the *class* column (26 cells) of the same rows. The current links are Bacteria (31),
Mollusca (12), amber (5) and Analytica (4); none is the target, Actinomycetota (Q130914). The
header is the true semantic boundary.

| Human input (measured) | Change | Review | Notes |
|---|---:|---:|---|
| Seed correction (1 support, automatic) | 21 (15 phylum, 6 class) | 31 | |
| + 2nd support from the other table | 47 (26 phylum, 21 class) | 5 | +26 entered: 11 phylum, 15 class |
| + rule *header = phylum* | 26 (26 phylum) | 26 (all class) | −21 left, all class; matches decision 187 |
| 2 supports + 1 class counterexample (no rule) | 2 | 49 (+1 Keep) | −45 left: 24 phylum and 21 class (collapse) |
| Rule + class counterexample | — | — | rejected (409): the example lies outside the rule |

**Designed sequence:**
1. The seed's correction draws the first hypothesis, and the View 1 strips show Change reaching
   into *class*.
2. The Challenger raises an informative-counterexample card for a class cell, or the reviewer
   notices the class row turning blue.
3. Hovering Teach ▼ on that class cell previews the collapse (−45, including 24 phylum cells). The
   clarifying-question card proposes the *phylum* rule instead, and its preview shows −21, all
   class.
4. The reviewer applies the rule: a human-authored, reversible constraint. Then Approve Scope
   previews the 26 phylum cells for explicit authorization. The class cells stay in Review and are
   never silently excluded.

This is the case where a scope rule is the right human action and a counterexample is the wrong
one. The interface should make that difference visible before the click.

## 5. Walkthrough B — MAmmoTab "J2 League" (header rules are insufficient)

**Population.** 65 cells in 31 club-season tables, all sharing the schema Season · Club · League ·
Apps · Goals.

| Header | J2 League | Season entity | NIL |
|---|---:|---:|---:|
| League | 35 | 2 ("2003 J. League Division 2", "2018 J2 League") | 1 |
| no header | 25 | 0 | 1 |
| Division | 1 | 0 | 0 |

Every cell has the same candidate set: J2 League plus the per-season "20xx J2 League" entities.
Both season-specific links sit in rows whose own *Season* value matches (2003, 2018).

Why a header rule cannot express the reviewer's intent:
1. **Too coarse.** Generic and season-specific links share the same header. The distinguishing
   evidence is the row's *Season* value and the entity's type (season of a league vs league).
2. **Too narrow.** 26 cells of the identical role have no header. A "League" rule would silently
   drop them, if it worked at all.
3. **No-op in practice.** Propagation evaluates the stored benchmark key, and all 65 cells are
   `col2`. The rule changes nothing, so the interface must say so (3.2).

**Measured teaching behaviour:**
- Keep J2 League (seed only) proposes 45 Change and 20 Review.
- Adding one counterexample on the "2003 J. League Division 2" cell gives 1 Change and 63 Review.
  This is the same counterexample collapse as in BioDivTab.

**What the reviewer can do today:**
- Keep the generic correction, and explicitly include, exclude or defer the two season-linked
  cells after inspecting their rows in View 2. The Challenger's contrast pair puts them beside a
  generic-linked row from the same club.

**What would need research:**
- A row-relation condition such as "League cell refers to the season in this row's *Season*
  column", or an entity-type condition.
- Both need an evaluator extension, provenance semantics, and validation on held-out, header-rich
  data before propagation may use them (BioDivTab README; decision 189).
- Until then, the design should offer such a rule only as a recorded, non-executable
  natural-language intent. The backend already skips `modality: natural_language` conditions.

## 6. Suggested phasing

1. **Integration only:**
   - teaching preview and entered/left highlighting (3.1)
   - header/table rule authoring with preview and no-op detection (3.2)
   - session comparison (3.4)
   - fragile ticks (3.3)
   - non-LLM Challenger cards (3.5)
2. **Small API work:**
   - `GET /boundary-proposals/{id}`
   - per-case before/after states in `/preview`
   - a non-persisting condition preview (today every proposal POST persists a row)
   - conditions in the consequence projection
3. **Research and validation:**
   - row-value and entity-type conditions
   - registered steering presets
   - an LLM Challenger
   - Each needs held-out evaluation and a user study comparing rule-first and counterexample-first
     guidance on the two scenarios above.
