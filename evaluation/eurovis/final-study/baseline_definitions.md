# Baselines and conditions (6.1)

All conditions run on the same occurrences, the same source context, and the same recorded Wikidata snapshot. Whenever
a condition is undefined for part of the population, its results are reported on the matched subset where it exists,
next to the other conditions on that same subset.

| | Name in the paper | What it is | Defined for | Resulting annotation |
|---|---|---|---|---|
| **B0** | Existing annotations | The recorded link under repair: ReFinED `aida_model` (text) or GRASP's published submission (tables) | every occurrence | the baseline label |
| **B1** | Fixed-target convention | The convention's own named general concept (for example *history* → Q309), compiled deterministically with no model wherever B2's frozen reading's scope predicates hold | **noun conventions only** (20 of 21 text conventions). Pronoun and table conventions name no fixed target, and none is invented for them. | the named concept where the plan proposes it; otherwise the baseline |
| **B2** | Convera automatic | intent recovery → P1 reading → intent-fidelity check → the intent applied with no reviewer approval (flagged items are withheld) → P2a/P2b contextual inference over verified Wikidata candidates, with one recovery pass → planning | every occurrence | `set_entity` → the proposed entity; `set_nil` → no link; `keep`, `outside_scope`, `withhold` → the baseline label retained |

## Terms

- **Change.** The resulting annotation differs from the baseline.
- **Resolved decision (coverage).** B2 decides `set_entity`, `set_nil`, or `keep`. `keep` means the planner affirms that
  the current link already is the convention's target.
- **Not resolved.**
  - `outside_scope`: the convention does not govern the occurrence, so its current link stays.
  - `withhold`: an abstention. Its source is one of `candidate_missing`, `not_represented`, or `uncertain`.

  Both are reported separately, so a method cannot gain coverage by retaining everything.
- **B0** is not a decision procedure, so its coverage is reported as n/a.
- **Repair precision, error-correction recall, final accuracy, harmful changes.** Defined in
  `protocol.json → metrics_6_1` against the independent references. For tables, the convention's "stays as it is" makes
  the **baseline** the correct result when the table does not establish the entity.
- **Benchmark agreement.** The same formulas, computed post hoc against the benchmark's own references (Reddit majority,
  MAmmoTab CEA). It is reported only as a secondary diagnostic, never as Table 1.

## Historical context (not pooled)

Revision 1 compared O (the original code) with R (the revised code) on 9 Reddit and MAmmoTab cases. Those cases are now
development cases.

- Benchmark agreement was unchanged.
- Held-out table candidate recall rose from 38/63 to 55/63, because of the `mul`-label fix.

These are earlier, separate measurements and are cited only as such.
