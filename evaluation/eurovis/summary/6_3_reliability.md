# 6.3 System reliability and generalizability: results

The checks come from three sources:

- `summary/6_3_reliability.json` (`scripts/eurovis/reliability.py`) and `summary/replay_determinism.json`
  (`scripts/eurovis/replay.py`);
- the 6.2 run;
- the repository's own test suites, run on the evaluated working tree. Their logs are `summary/frontend-*.txt`.

## Checks

| Requirement | Evidence | Result |
|---|---|---|
| Deterministic replay from recorded inference and pinned evidence | The A, B and B-run-2 rows for all 315 held-out occurrences, plus the development rows, are each replayed twice in one process and again in a second process | **byte-identical** in every file. Every case's live summary equals its replay |
| Gold isolation during inference | `infer.py`, `replay.py`, `refine.py`, `named_baseline.py`, `reliability.py` and `packets.py` assert that the gold module was never imported. `tests/test_gold_isolation.py` passes | **held** |
| Candidate / QID validation | 215 P2b selections | 215 of 215 lie within their Wikidata-verified candidate sets. 0 raw out-of-set choices were recorded |
| | 59 B proposals | 59 of 59 have a target with a KG label, and 59 of 59 passed the Wikidata obligations |
| | Quotation verification | 94 model quotations failed verification against the source and were dropped. No "applies" judgment remains without a verified quotation |
| Ambiguous / missing candidates | 53 `candidate_missing` selections | 0 became proposals (all abstain) |
| Incomplete KG snapshot | Fault injection on 14 cases: the facts of every proposed target were deleted | 0 false proposals in 14 of 14. The contextual stage reports itself unavailable for the whole case. This is safe but coarse: the fallback is per case, not per occurrence |
| Invalidation of dependent contextual assessments | Per case, a reading whose semantic key changes, and an added occurrence exception | Semantic change: no judgment reused in 14 of 14 (stage reported unavailable under replay, nothing guessed). Scope-only change: every judgment reused in 14 of 14 |
| Repair vs scope-only changes, distinguished and counted | The S3 partition | disjoint and exhaustive (1 + 0 + 0 + 11 = 12) |
| Same preview vs authorized recompile | S3 | identical per occurrence. The recompile made 0 new model calls |
| Authorization, conflicts, accepted examples, non-destructive operation | Backend suite (625 passed), including `test_refinement.py`, `test_contextual_inference.py`, `test_convention_compilation.py::test_interpret_approve_compile_lifecycle_writes_no_decision_or_annotation` and `test_table_datasets.py::test_table_preview_is_read_only…` | pass. **Caveat:** accepted examples are checked only against the challenge's own baseline (see 6.2) |
| Exact occurrence-ID correspondence, plan ↔ View 4 glyphs; Proposed-entity grouping | e2e `view4-encoding` (Reddit "people": "A → B regroups exactly"; MAmmoTab LA: "17 repairs to 17 season entities regroup exactly"), `repair-flow` ("accounts for every occurrence in A and B"), `review-suggestions` | pass |
| Stable Context positions across A/B | e2e `view4-encoding` (two tests), `consequence-steering` ("radial field never moves or resizes"), and the A/B steps of `reddit-proposed-layout` | pass at a constant field size |
| | e2e `reddit-proposed-layout`, final step | **fails, deterministically** (also when run alone). Opening the group inspector resizes the field (352×313 → 524×405 px), and the Context layout is recomputed for the new size. After the Context → Entity → Context round trip the size differs by a further 1.2 px. Positions are therefore stable across A/B but not across panel resizes |
| Generalization of the shared adapter | One pipeline and one harness ran 11 Reddit text cases and 3 MAmmoTab table cases. `tests/test_source_containers.py` passes (identical planner semantics for text and table) | holds for these two media. Restricted datasets (AIDA, MSNBC, Mewsli-9) ran the deterministic path only |

**Suite totals on the evaluated tree:**

- **Backend:** 625 passed.
- **Frontend unit:** 342 of 343 passed. `SourceContextExplorer.test.tsx` fails because it expects an
  `evidence-no-reference` element that `src/` no longer renders.
- **e2e (full run):** 30 passed, 10 failed, 17 skipped.
  - 8 failures are in the legacy HarmonyGNN boundary editor, outside the four-view contribution.
  - `review-suggestions` timed out under parallel load and passes alone.
  - `reddit-proposed-layout` fails as described above.

## Runtime and cost

**Setup.**

- **Host:** Apple M2, 8 GB RAM, macOS 26.3, Python 3.12.2.
- **Model:** gpt-5.6-sol, reasoning effort low, OpenAI Responses API with structured output.
- **Batching:** P2 sends batches of 8 occurrences, 8 at a time.
- **Wikidata:** live during the measured run.

The provider's price list for this model is not recorded in the repository, so cost is reported in tokens.

| Stage | Calls | Median latency | p90 | Input tokens | Output tokens (of which reasoning) |
|---|---|---|---|---|---|
| Intent recovery (part of P1) | 14 | 12.3 s | 16.2 s | 44,592 | 18,549 (7,441) |
| P1 interpretation | 14 | 9.2 s | 10.5 s | 52,808 | 11,174 (4,340) |
| P2a assess | 107 | 11.5 s | 14.5 s | 260,278 | 132,325 (26,955) |
| P2b select | 92 | 5.9 s | 7.2 s | 579,203 | 54,803 (2,877) |
| P3 refinement | 6 | 5.7 s | 7.1 s | 21,841 | 3,115 (913) |

The P2 counts cover run 1, run 2 and the six example-conditioned baselines of 6.2. Every call succeeded (0 errors).

| Per case (wall-clock) | Range over 14 cases |
|---|---|
| Intent recovery + P1 | 16–34 s |
| A: KG retrieval and planning (live Wikidata) | 0.6–1.9 s |
| B: contextual stage, run 1 (9–60 occurrences) | 18–28 s. Concurrency keeps this roughly flat in case size |
| Offline replay of A/B planning | 1–16 ms |
| What-if preview from pinned judgments (replay) | 2.4–15.5 ms (median of 5) |
| P3 + what-if, when the refinement forces a full re-read (S3) | 34 s |
| P3 + what-if, no generalization | 5–7 s |
| Rendering of View 4 | not measured separately. The e2e walkthroughs, including rendering, complete in 2–20 s per scenario |

**Bottlenecks observed.**

- Provider latency dominates. A case needs about 50–60 s of model time before its first B preview.
- Retrieval coverage is the main quality bottleneck: 53 of 315 occurrences abstain because no verified candidate holds
  the referent. Examples include *Donald Trump* for "him" and *The Prestige* for "it".
- Restricted datasets get no contextual stage.
- A refinement that replaces, rather than adds, a requirement forces a full re-read, which brings back run-to-run variance.
