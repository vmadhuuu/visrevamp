# 6.2 Counterexample-guided semantic refinement: results

Source: `raw/refinement_6_2.json`, produced by `scripts/eurovis/refine.py`. The scenarios are listed in `scenarios_6_2.json`.

- **How scenarios were chosen.** A frozen rule picked them before any gold was read and before any P3 call. Each case
  was examined until its first contradiction was found, up to six scenarios. None of the three MAmmoTab tables had a
  challengeable counterexample, so all six scenarios are Reddit cases.
- **How P3 was reached.** P3 was called through the API (`POST /challenges/{id}/agent-revision`). In View 4, a
  "Wrong entity" challenge offers only a per-occurrence entity choice and never reaches P3 (see
  `case-studies/README.md`). P3 is reachable from View 4 only for "Out of scope" challenges, which is S6 here.

| ID | Case | Challenge | Baseline outcome of the challenged occurrence | P3 outcome | Additional affected occurrences | Repair / scope-only changes | Accepted examples kept | Recompile = preview |
|---|---|---|---|---|---|---|---|---|
| S1 | game | wrong_target: the idiom "lift our game" keeps its link to *game* | does not apply (link kept) | `no_generalization`: "already represented by the existing idiom requirement" | — | — | — | — |
| S2 | him | wrong_target: the referent is Trump; *Fidel Castro* was kept because no candidate was found | **VOID**: with the accepted examples in the prompt, the re-read now proposes Trump | `no_generalization` (a retrieval failure, not a reading problem) | — | — | — | — |
| S3 | history | wrong_target: "make their mark on history" is the general sense; *History of the United States* is wrong | does not apply (link kept) | **refinement**: an expression counts as an idiom only when "history" itself is non-referential; the requirement replaces an intent usage rule | **0** | 1 / 0 (11 unchanged) | per the check, yes; but `b1k11o:6` was already not proposed in this baseline | **yes** (0 mismatches; 0 new calls, 24 judgments reused) |
| S4 | it | wrong_target: "watch it" is *The Prestige*; *It (Phish video)* was kept because no candidate was found | abstains: no candidate | `no_generalization` (candidate availability) | — | — | — | — |
| S5 | life | wrong_target: the idiom "in my life" keeps its link to *Personal life* | does not apply (link kept) | `no_generalization`: "already captured by the exclusion" | — | — | — | — |
| S6 | love | outside_scope: in "Love Lukaku", *love* is the verb and does not refer to Lukaku | proposed: *Romelu Lukaku* | `no_generalization`: verbal use cannot be excluded, because the **intent map** lists "love the MCU movies" as a stated positive usage | — | — | — | — |

## Measures (n = 6 scenarios; 5 valid)

| Measure | Value |
|---|---|
| P3 returned an executable reusable refinement | 1 of 5 valid (S3); 1 of 6 including the void scenario |
| ... that affects at least one additional occurrence nobody challenged | **0 of 5** |
| Actual repair changes vs scope-only changes (S3) | 1 vs 0 |
| Challenged occurrence handled as intended (S3) | yes: *History of the United States* → *history* (Q309) |
| Contradictions introduced into reviewed occurrences | 0, as far as the partition shows (S3: 11 unchanged) |
| Preview vs authorized recompile | identical (S3) |
| Outcomes that could not be generalized | 4 of 5. Two are idioms whose link is kept by the planner's withhold semantics (S1, S5); one is a retrieval failure (S4); one comes from an intent-stage misreading that P3 defended (S6) |
| P3's diagnosis of the cause | Correct for S4 (candidate selection). For S1 and S5 it noted the reading already excludes idioms but missed that the existing link is kept. For S6 it defended the misread intent |
| P3 refinements that over-generalize or rest on incidental lexical or metadata cues | 0 |
| Deterministic alternatives offered | **S6.** An exact exception (affects exactly 1); four shared-context conditions. Two of the conditions match only the challenged occurrence: next word "Lukaku" (incidental lexical) and the thread id (metadata). Two would over-generalize: subreddit = sports (3 occurrences) and kind = comment (6). **Wrong-target scenarios.** A per-occurrence target correction or "unresolved" |
| Semantic-quality rubric (R-6.2) | **pending independent review** (`adjudication/packet_6_2_refinements.md`) |

## Observations that qualify the measures

- **S3 is not evidence of generalization.** Its refinement re-reads every in-scope occurrence (`re_inference: full`,
  12 re-read in 4 calls), because it replaces an existing intent requirement rather than adding one. So the
  added-requirement guard against variance (decision 288) did not apply. The partition still changed only the
  challenged occurrence. On this population the refinement therefore behaves exactly like an exception.
- **Example-conditioned baselines differ from 6.1's B.** Accepted examples are part of P2's dependency key, so adding
  them re-reads the population.
  - **S2 became void.** The challenged occurrence moved from "abstain" to "proposed Trump".
  - **S3.** Accepted example `b1k11o:6` was proposed in 6.1 but not in the example-conditioned baseline.
  - **The check cannot see this.** The "preserves accepted examples" check compares the refinement with its own
    baseline, so it cannot report an accepted example the baseline already failed to propose.
