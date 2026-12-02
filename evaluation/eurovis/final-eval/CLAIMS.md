# Claims: supported and not supported (as of 2026-12-01)

"Supported" means by evidence that exists now.

## 6.1 Semantic repair quality (51 conventions, 460 occurrences; recorded runs)

**Supported**
- Convera decides 58.1% (79/136) of Reddit EL occurrences, 62.7% (42/67) of Mewsli-9 occurrences and 93.4% (240/257) of
  MAmmoTab cells. It withholds the rest with a recorded reason.
- All 117 proposed changes cite verified source quotations, and all 115 entity links name a candidate present in the
  recorded Wikidata facts. This is traceability, not correctness.
- Context changes the outcome of the same convention: B1 and B2 differ on 45/129 Reddit EL noun occurrences and 46/67
  Mewsli-9 occurrences.
- In news text, the context-free baseline overturns 51.0% (25/49) of benchmark-agreeing annotations, against 14.3%
  (7/49) for Convera.
- Benchmark agreement is comparable to the existing annotations, not better: Reddit EL 38 vs 37 of 53; Mewsli-9 48 vs 49
  of 67; MAmmoTab 123 vs 132 of 257.
- Disagreement with the benchmarks partly reflects their own labelling policies. On MAmmoTab, 43 of Convera's 54 changes
  come from two conventions with a granularity difference.
- Against **unvalidated LLM-judge** references, Convera's changes are mostly correct on Reddit EL (35/41) and MAmmoTab
  (39/54), and its accuracy is higher than the existing annotations' (75.2 vs 49.6; weighted 87.5 vs 77.9). The bootstrap
  intervals are wide.

**Not supported**
- That Convera is a better entity linker, or improves benchmark accuracy.
- Any convention-relative correctness claim stated as human-validated. The 6.1 references are one LLM judge's, with no
  human check.
- Mewsli-9 convention-relative superiority without qualification: fewer than half of its changes yield the judge's
  reference (8/19).

## 6.2 Counterexample-guided repair and refinement

**Supported (limited-budget simulation, recorded; LLM-judge references)**
- Under **ConVera (frozen routing)** (the original simulation's "S3"), no challenge reached refinement (0 of 390). That condition equals instance-only correction.
- Fixed-scope propagation made 558 additional changes. 213 of them (38.2%) turned a correct annotation incorrect, and it
  ends at or below instance-only correction.
- In the post hoc **ConVera (EX-1, exploratory)** condition, refinements were authorized 28 times. They came from 4 challenged occurrences and 2
  conventions (verb uses of "report" and "power"), and each reached exactly one other occurrence, which was then
  oracle-verified. No unverified occurrence changed. The accuracy difference from instance-only correction (87.1 vs
  86.6) is within the intervals and is explained by where verification judgments landed, not by generalization.
- The refinement mechanism is implemented and inspectable end to end: diagnosis, P3 with failure class, preview with
  change causes, authorization policy, and the history of every attempt.

**Not supported (by existing evidence)**
- That verified refinement generalizes to unseen occurrences. Untested so far.
- That refinement beats propagation in general. In "power", label propagation harmed two correct links that the verified
  refinement preserved; in "report" the two tie. This is n = 2 conventions.
- Any human-reviewer claim. The simulation's oracle is not a person.

**Held-out focused evaluation (S1–S5; run 2026-12-01; AI references, unvalidated: amendments A-3, A-4)**

Supported (agreement with AI references; 25 review orders over one split; Governor 26 and Liberal 51 test occurrences):
- Governor: ConVera's initial annotations link the holder, not the office (1/26 agree; the decision to link agrees on 24/26).
  Test agreement at the end: S1 3.8%, S2 = S3 64.0% (no harm), S4 90.5%, S5 59.4%.
- S5 is bimodal across review orders: in 17/25 orders an authorized refinement corrected 15–25 test mentions; in 8 it
  corrected ≤2 (4 authorized nothing). 193 of 253 proposals were rejected by clause (a), 175 of them because the preview
  lacked recorded knowledge-graph facts; 10 failed verification.
- The pre-registered S5-vs-S3 harm contrast is +0.56 per order (seed bootstrap [0.36, 0.76]; article cluster [0, 1.68]):
  S5 was more harmful than S3, not less. All of it is one mention (an office being sought, withheld by refinements stated
  around named officeholders). 11 of 41 authorized S5 refinements had nothing to verify.
- Liberal: S5 never reached P3 (every challenge diagnosed insufficient evidence) and preserved 51/51 with decisions
  unchanged; S2 harmed 3.4 per order, S3 none; S4 harmed 1.1 and changed the decision behind 15.2 unchanged cells
  (decision agreement 35.3 → 27.8% at 97.8% outcome agreement).
- Re-inference control: 2/58 Governor and 2–3/118 Liberal annotations change without any refinement.

Not supported:
- That verified refinement beats verified propagation, or unguarded refinement, on agreement or harm here.
- Any human-validated correctness claim (the references are AI-generated, unvalidated), and anything about withheld or
  out-of-scope references (none exist in these populations).
- Population-level generalization (one split; the intervals are over review orders).

## 6.3 Case studies

**Supported now:** only the workflow draft on the development case "power". It shows diagnosis routing and a local
correction with previewed consequences. It does not show a reusable refinement.

**PENDING:** Governor (contextual targets across jurisdictions) and Liberal (selective generalization and preservation
across tables). These need the recorded runs. The paper may describe only the analytical observations those runs
actually produce.

## 6.4 Usability evaluation

**PENDING.** The protocol and data workbook are ready (`../usability-study/`). Results must be reported as a formative
usability evaluation with n participants, with no effectiveness or comparative claims.

## Reproducibility

**Supported:** every recorded result before the held-out 6.2 run replays offline. The pre-decision-318 packages replay identically with
`REFERENCE_COMPAT_PRE_318=1` (393/393 final-study B2 rows checked). The final evaluation's implementation is frozen by
code digests (16 files).

**Not supported (held-out 6.2 run):** full offline replay. All provider answers and live Wikidata answers are stored,
but an offline replay (2026-12-01, provider disabled) reproduces Liberal S5 exactly and the other S4/S5 runs only up to each
review order's first authorized refinement. After it, later refinement requests differ from the recorded ones and would be
asked again. The reported S4/S5 numbers are the recorded live run, not a deterministic replay. S1–S3 use no
provider and were identical across both full runs.
