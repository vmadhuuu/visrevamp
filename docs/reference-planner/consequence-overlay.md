# View 4 consequence overlay: design, prototype slice, and the multi-target question

**Status.** A working prototype slice for the planner (text governance) cases.
- Boundary mode (the original View 4) is unchanged and the default; Consequences is the second tab
  (`&view4=consequences` opens it directly).
- Consequences mode is drawn by the original evidence field's engine and styling with planner
  semantics (decision 241). The encoding table below predates that; decision 241 is authoritative.
- HarmonyGNN and the frozen experiments are untouched. No LLM calls were made.

Decision log: `docs/decisions.md` entry 223.

## 1. What exists (inspected)

**Boundary mode, the existing View 4.**
- `PetalGraphView` → `BoundaryInspectionView` → `EvidenceField` (an SVG renderer of about 1,900
  lines).
- **Layout** (`computeFieldLayout`, pure):
  - the radius is the backend graph path distance to the seed or teaching example, −ln(connection),
    on a square-root scale;
  - petals are angular sectors sized by count;
  - a 160-tick collision pass follows, after which each exact radius is restored and the drawing is
    fitted to the frame.
- **Petals** (`contextRows`) group by table schema: the column of the value, plus real headers or
  the table width. This is label-blind.
- **Rings** are the backend proposal (Change / Review / Keep); **cores** are the human decision.
- **Witness edges** are the stored strongest paths.
- **Interaction:**
  - wheel zoom, double-click reset;
  - brush, which opens the selection card;
  - hover, which goes to `hoverStore` and links to View 2;
  - click selects the case (View 2 follows the shared selection).

**For planner regions,** the field needs a `BoundaryInference`, which exists only after an entity
correction. Its petals collapse to one, because every bridged "table" has the same Before / Mention /
After schema.

**Planner API.**
- `POST /cases/{id}/preview` returns a `RepairPlan` and never writes.
- Each `PlanOutcome` carries:
  - `status`, `current` and `proposed`;
  - `reason` and `decided_by`;
  - `blocked[{decision_id, would_assign, by}]`;
  - `conflicting[{decision_id, proposed, contradicted_by}]`;
  - `dispute`.
- Occurrences map to workspace cases 1:1 (`reference-plan:<occurrence id>`).

## 2. What is preserved

- **Boundary mode:** layout, petals, cores, AI-proposal rings, witness edges, zoom, brushing, the
  selection card and the panel below, byte for byte.
- **Ordinary regions** show no mode switch at all.
- **In Consequences mode the same machinery is reused, not reimplemented:**
  - `computeFieldLayout` (radial placement, collision pass, exact radius, frame fitting);
  - `contextRegions` (petal geometry);
  - wheel zoom with double-click reset;
  - a d3 brush that feeds the existing group filter (View 2's filter stepper);
  - click selection through the shared `selectCase` (View 2 follows);
  - hover reported to `hoverStore`.
- **The teaching and authorization panel stays visible.** The Entity correction workflow
  (Keep / Replace / NIL) is untouched.

## 3. Visual encoding (Consequences mode)

| Channel | Encodes | Notes |
|---|---|---|
| Position: petal | the occurrence's **context group**: a label-free grouping (document, desk, subreddit) or, when that cannot separate the mentions, View 4's "Similar context" clusters; tiny groups fold into one "other" petal | Label-free; never an outcome or reference label |
| Petal shape | a separate leaf on a stem from the decision hub; its **area grows with its count** (every mention takes the same packing cell) | Petals are spread evenly around the hub with clear gaps (decision 240) |
| Position in a petal | typicality: the group's most typical context at the petal's heart, the least typical toward its edges | Decision-free and selection-free |
| Stem | decision influence: thicker = a larger share of the petal governed by the shown decisions | Hover a stem or the hub to emphasise those mentions |
| Petal label | name, count, a distribution bar (current labels with no decision; the five outcomes under one) and its consequence in words ("45 → NIL", "3 blocked") | Screen-space, past the petal tip |
| **Core** | the **current working annotation's target** | Identity colour from 4 validated slots (violet, orange, aqua, magenta); a 5th target or more is grey "other"; NIL is hollow; a missing target has a dashed outline; letter key shown at zoom ≥2 and in the legend |
| **Ring** | the **planned outcome** | changed: thick blue; retained: thin green; blocked: green with a bar across the glyph; conflicting: a split ring (one arc per competing target, in target colours) with an amber outer ring; unresolved: dashed grey. Never colour alone. With no decision, rings are neutral grey |
| **Chips** | where the outcome points | one chip (the proposed target) for a change; one chip per competing target for a conflict |
| **Halo** (comparison) | the outcome differs between A and B | dashed dark amber; the petal is tinted with a dashed outline, its label says "N differ A/B", and mentions that do not differ recede |
| **Bins** (large or crowded petals) | label-blind spatial groups of about nine mentions: core = current-label mix, ring = outcome mix, count in the middle | Zooming in (or clicking a bin) shows each mention at its fixed position |
| Inspection card | occurrence, status, current → proposed, the planner's reason, decisions that decided / blocked / conflict, disputing sources, and A-vs-B *why* | hover or selection |
| A/B list | the differing occurrences grouped by pattern (petal, A outcome, B outcome, responsible decisions); click highlights them in Views 1–4 | the overlay's table view |

**Colours.**
- Status colours are the existing outcome grammar: blue = change, green = keep, amber = needs a
  human, grey = no decision.
- Target hues were chosen from the validated categorical palette *avoiding* those status hues, and
  checked with the dataviz validator. It passes; colour-blind separation is in the 6–8 band (aqua
  vs magenta), so the letter key and legend text are the required secondary encoding.

**Why the core is the current annotation, not the proposed target.** The glyph then reads as
before (core) → after (chip) under a status (ring). A changed occurrence shows two colours; a
retained one shows one.

**AI predictions.**
- Model predictions are evidence, not the working label.
- In Consequences mode they appear as "disagrees with current: …" in the card (from
  `PlanOutcome.dispute`). They are not a ring: the ring now carries the planned outcome.
- The HarmonyGNN proposal ring stays in Boundary mode, where it means what it always meant.

## 4. Stable positions (requirement 4)

- **Positions are a pure function of** (source container, context text, focus).
- **The plan is not an input to `consequenceLayout`:**
  - no reference label;
  - no prediction;
  - no outcome;
  - no evaluation field.
- **So A and B are drawn on identical coordinates by construction.** Switching candidates repaints
  glyphs only.
- **Tests check this three ways:**
  - identical positions across recomputation;
  - identical positions after scrambling every reference and prediction label in the case;
  - identical DOM transforms before and after the A/B switch, in Vitest and in e2e against the real
    backend.
- **Changing the focus does move the field,** as moving the seed does in Boundary mode. Comparison
  holds the focus fixed.

## 5. Comparing two candidates (requirement 5)

- **A** is the saved plan, or a draft the reviewer pinned ("Pin draft as A").
- **B** is the draft currently in View 3's Reference authority tab, or the saved plan.
- Both are `POST /preview` results.
- `compareOutcomes(A, B)` lists exactly the occurrences whose status or target differs:
  - each marked `status`, `target` or `status+target`;
  - each with a *why*, e.g. "A: retained → NIL (dec_saved) · B: conflicting → NIL vs Organization
    for Security and Co-operation in Europe (Q81299) (dec_saved vs draft-1)".
- A/B buttons flip the glyphs in place; halos, petal tints and the list show where they differ.

**Functional case on OSCE.** Saved CleanCoNLL authority (A) against a draft NIL policy "link what
ReFinED links" (B): 3 occurrences differ, all in one document's petal, all conflicting. These are
exactly the mentions where CleanCoNLL keeps NIL.

## 6. Data contracts

**Frontend** (`frontend/src/views/petal-graph/consequence/consequenceModel.ts`):

```ts
type OverlayTarget  = { key; letter; text; color; kind }       // from the case's own labels, plan-independent
type OverlayOutcome = { caseId; occurrenceId; status; currentKey; proposedKey; towards: string[];
                        reason; decidedBy: string[]; blocked: PlanBlock[]; conflicting; disputedBy: string[] }
type OutcomeDiff    = { caseId; occurrenceId; a; b; change: "status" | "target" | "status+target"; why }
type OverlayItem    = { caseId; occurrenceId; group; groupLabel; distance }   // layout input: no labels
```

**Backend:** none changed. The overlay uses the existing `/preview`, `/cases/{id}` and
`/decisions` endpoints.

**Proposed for the next slice:**
- `PlanOutcome.group_id`: which arm of a partitioned decision decided it (§9).
- `Plan.layout_hint`: the context distance computed server-side, so table regions can use the same
  measure.

## 7. The smallest slice (built)

| Piece | File | Lines |
|---|---|---|
| Contract, target legend, A/B comparison, petal summary | `consequence/consequenceModel.ts` | pure |
| Stable layout via `computeFieldLayout` | `consequence/consequenceLayout.ts` | pure |
| SVG renderer (petals, glyphs, zoom, brush, card, legend) | `consequence/ConsequenceField.tsx` | |
| Container: candidates, pin, counts, A/B list | `consequence/ConsequenceOverlay.tsx` | |
| Mode switch (planner regions only) | `PetalGraphView.tsx`, `view4Mode.ts` | |
| One governance provider for Views 2–4 (no DOM) | `app/BoundaryEditorPage.tsx` | 3 lines moved |

**Tests.**
- **`consequenceLayout.test.ts`:** stable layout; label-blind; one petal per document; focus on the
  pole; every glyph inside its own petal.
- **`consequenceModel.test.ts`** (on recorded real planner output):
  - all statuses encoded;
  - blocked carries its constraint;
  - conflicts keep both targets;
  - A/B differences with why;
  - per-petal summary.
- **`ConsequenceOverlay.test.tsx`:**
  - conflicts visible in the glyph, petal and list;
  - inspection names both decisions;
  - positions unchanged on A/B;
  - blocked and unresolved encodings;
  - preview-only (create / revert / retract never called);
  - selection only.
- **`PetalGraphView.mode.test.tsx`:**
  - ordinary regions unchanged;
  - Boundary is the default;
  - Consequences swaps only the field;
  - the panel stays;
  - clicking glyphs never calls `onDecide`.
- **e2e `reference-governance.spec.ts`:** a new test on OSCE against the real backend. It checks
  conflicts, stable positions across A/B, the card, zero writes and the ledger size unchanged. The
  two existing tests still pass and cover Keep / Replace / NIL.
- **Fixture:** `wallStreetConstraintPreview` was added to `referencePlans.json` by the recording
  script. It is the walkthrough's real blocked / unresolved plan.

**Not in the slice:**
- partitioned (multi-target) decisions;
- apply;
- table regions (MAmmoTab) in Consequences mode;
- petal-level brushing into a decision's scope or exceptions;
- animation between candidates;
- dark mode for the new hues.

## 8. How this differs from a sorted consequence table

**A table sorted by status or target answers "what changes?" as well as the field does.** The
field adds four things a table does not give without extra work, and they are hypotheses until
compared with a table in a study:

1. **Where outcomes cluster in context.**
   - Petals are source containers, so "all three conflicts are in one document" is visible as one
     tinted petal.
   - In a table it needs a group-by on a column the reviewer must think to add.
2. **Out-of-pattern items within a context.**
   - A changed glyph among retained ones in the same petal, or close to the focus, is an exception
     candidate.
   - In a sorted table the two sit in different sort blocks.
3. **Flicker comparison at fixed positions.**
   - A/B switches outcomes in place, and differences are halos where they occur.
   - A table either interleaves two columns or re-sorts, which moves rows.
4. **Brush to scope.** A brushed region of the field is a candidate scope or exception list in one
   gesture. The filter is wired here; turning it into a scope is the next slice.

**Where the table is as good or better.**
- **Small cases** (OSCE: 11; Wall Street: 10). Every occurrence fits in a list, which the overlay
  also provides (the A/B list).
- **Exact reading of labels and reasons.**
- **Wherever the radius is uninformative.** With short context windows, token-Jaccard puts most
  mentions near the rim (visible in the OSCE screenshot), so radius adds little for these two cases.

The field's advantage should show only on populations with several contexts and tens to hundreds
of occurrences, such as MAmmoTab's "Liberal" (322 cells, 14 tables) and "Labor" (167, 10). **That
is the condition for the comparison study.** Measure time and errors on "find the contexts where A
and B disagree" and "find exceptions to a scope" against a sorted, grouped table.

## 9. MAmmoTab25 Labor / Liberal: one context-conditioned decision, several targets

**What the data show** (`experiments/governance_feasibility/src/gf_multitarget.py`):
- **The gold is consistent within each table:**
  - "Labor" → the state branch of that table's election (WA, Vic, Qld, SA, NT; one table national);
  - "Liberal" → Liberal Party of Canada, Quebec Liberal Party, Liberal Party of Australia (WA, Vic,
    SA divisions) or Liberal Party (UK), one per table.
- **GRASP is inconsistent within tables.** It mixes the national party and the branch in one table
  (e.g. 14 national + 9 WA branch).
- **The federal and Quebec "Liberal" tables also differ in layout** (column 2 vs column 1 of three).
  That is exactly what View 4's original layout petals separate.

**Required planner capability: a *partitioned decision*.**
1. **Scope:** a surface plus `partition_by: "document" | "layout" | condition`. The decision has
   one *arm* per group.
2. **A target per arm:**
   - either explicit (`targets: {group_id: PlanLabel}`, supplied by a person);
   - or *proposed* by a label-free resolver, e.g. "the most specific candidate proposed in this
     group".

   Proposed arms are recommendations. Each needs approval, so no arm applies silently (AGENTS.md).
3. **Precedence:** each arm acts at its group's level (a document arm = document level), so
   per-mention decisions still win.
4. **Outcomes carry `group_id`.** The preview groups counts by arm.
5. **Validation:**
   - every arm's target must be a KB id, `missing`, or NIL;
   - groups with no approved arm stay *unresolved*, never silently retained;
   - arms with conflicting targets for the same occurrence are *conflicting*.
6. **Overlay:** each petal is an arm. The petal label shows its target and approval state, so the
   radial field becomes the arm editor (this is where §8's brush-to-scope applies).

**Evaluation.**
- **Split:** the frozen Phase 40 population split, reproduced (0 of 1,105 held-out populations
  differ). Labor and Liberal are development populations; they motivated the rules.
- **Eligible populations, chosen label-free:** ≥5 cells, ≥2 tables, and ≥2 distinct GRASP
  proposals. Development has 381; held-out has 238 (5,109 cells, 81% of them in populations whose
  gold needs more than one target).
- **No rule reads a label.** The simulated reviewer answers from the gold only for the cells it is
  asked about, and every answer is an action.

| Held-out (238 populations) | Net | Damaged | Actions | Net per action |
|---|---|---|---|---|
| GRASP as published | 0 | 0 | 0 | — |
| Single target: GRASP's population majority | **−664** | 837 | 0 | — |
| Single target: one reviewed seed per population | +433 | 421 | 238 | 1.82 |
| Context-conditioned, automatic resolver (most specific proposal per table), 1 authorisation | **−231** | 370 | 238 | −0.97 |
| Same, with a 5-item preview before authorising | +389 | **0** | 684 | 0.57 |
| Same, each table's arm approved by checking one changed cell | +348 | **0** | 567 | 0.61 |
| Partitioned decision, reviewer supplies each table's target | **+1,856** | 177 | 1,762 | 1.05 |
| Partitioned by View 4 layout petals instead of tables | +1,725 | 151 | 1,566 | 1.10 |

**On the held-out populations that need several targets (178; analysis subset):** single target
+13 net; per-table targets +1,423.

**Labor and Liberal (development), net:**

| | Labor | Liberal |
|---|---|---|
| Single target (reviewed) | +16 | **−103** |
| Automatic resolver | +117 | +17 |
| Resolver with per-arm checks | +117 (8 actions) | +36 (11) |
| Per-table targets | +128 (10) | +85 (14) |

**Reading.**
- **Multi-target decisions are necessary where populations are genuinely multi-target.** Single
  target nets +13 on those held-out populations, and −103 on Liberal.
- **An automatic context-conditioned rule does not generalise.** The resolver that fixes Labor
  (+117, no damage) is net-negative on held-out (−231). Branch-of-party nesting is rare; most
  multi-target populations are homonyms the resolver cannot order.
- **A preview or per-arm approval makes it safe** (0 damage) **but cheap only where it applies:**
  0.57–0.61 net per action.
- **The highest net comes from a person supplying each context's target.** That is about one action
  per table, about 1 net per action. This is the same order as perfect direct correction (≤1 per
  judgment), and below VisRevamp's 1.61 per judgment on the whole MAmmoTab corpus.
- **The value of a partitioned decision is therefore mostly safety and reach in large tables,**
  not efficiency per action. It is efficient only when one arm covers many cells (Labor: 13–24
  cells per table).
- **Layout petals are about as good a partition as tables** (1.10 vs 1.05 net per action). That is
  modest support for keeping View 4's contextual petals as the arm structure.

**LLM-generated rules: not run (paid; needs your approval).**
- **Design:**
  - one call per held-out eligible population;
  - input: the population's cells with row context, grouped by table, and GRASP's proposals;
  - output: a context-conditioned rule (per-table or per-condition targets).
- **Targets need ids.** GRASP published no candidates, so the LLM needs a candidate list per cell
  (Wikipedia priors from ReFinED's local files, free) or a search tool.
- **Estimate:** about 3k input and 1k output tokens per population at the configured
  `gpt-6-astra` rates is about $0.09 per population. 238 held-out plus about 20 development
  populations to check the prompt is **about $20–25**.
- **Comparison:** against the rows above, on the same held-out populations and actions.
- Earlier evidence (research_decision.md, arm E) suggests an LLM matches or beats propagation rules
  from the same seeds. It has not been tested on multi-target table populations.

## 10. Open questions and limitations

- **The radius:**
  - lexical context distance is weak for short contexts;
  - the backend graph distance (Boundary mode) would be better but needs an inference without a
    correction;
  - an embedding distance would need the experiment embeddings in the backend.
- **Two targets per glyph** (core and chips) is the density limit. Five or more distinct targets
  fold into "other", which a Liberal-sized population would hit.
- **Dark mode** for the new target hues is not selected or validated.
- **Simulated reviewer and gold scoring** throughout §9. MAmmoTab gold is one reference, with the
  NIL and inconsistency caveats in `experiments/governance_feasibility/governance_feasibility_report.md`.
- **Example selection:** Labor and Liberal were looked at before the rules were written. They are
  development populations and are not counted in any held-out number.
