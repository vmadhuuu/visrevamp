# 08: Go / no-go recommendation

## Decision: **NO-GO** for a full EuroVis 2027 paper on the "Semantic Inconsistency Atlas"

Criteria 1 and 3 fail and Criterion 4 is unsupported. The brief requires a no-go if any of 1, 3 or 4
fails.

## Criteria

| # | Criterion | Verdict | Evidence |
|---|---|---|---|
| 1 | ≥ 2 independent datasets with repeatable, **independently verifiable** inconsistencies beyond duplicates and typos | **Not met (one dataset; verification pending)** | **AIDA:** 40 of 72 reviewed held-out populations show suspected genuine inconsistencies (32 LLM-concordant). They recur across documents (26/40 with ≥ 2 independent families on both sides), in 9 patterns. **MammoTab:** 10/50, mostly isolated wrong targets; 0/6 random heterogeneous populations genuine; recurring conventions weak. **Tough Tables:** 1/40. **BioDivTab:** 0 held-out; its known cases come from 1–2 original tables. **No human verification was done**, so nothing is confirmed. |
| 2 | Non-trivial prevalence | **AIDA: moderate. Others: low.** | AIDA: 58% of random heterogeneous populations (95% CI 32–81%); hundreds of mentions, roughly 1–5% of mentions (very uncertain). MammoTab: 0% of random heterogeneous populations and ~20% of detector-flagged ones. Tough Tables and BioDivTab: negligible. |
| 3 | At least one significant task remains demonstrably hard for SQL + tables + LLM | **Not met** | A $1, 20-call LLM analyst with read-only SQL: discovered most AIDA patterns; made per-population judgements as good as or better than the experimenter review; explained detector disagreements; cited no fabricated evidence. Method C reached κ = 0.78 with the experimenter on AIDA and caught an experimenter error. The residual gaps are prevalence scoping (an estimation and labeling problem) and one cross-population convention split in AIDA. That split was not shown to be beyond an LLM given a derived "use" attribute, which was not tested. |
| 4 | A specific visual encoding/interaction that plausibly overcomes that limitation | **Unsupported** | The best concept, a use-class × target-kind convention matrix with policy preview (07), is a pivot/confusion-matrix variant. It rests on one observed instance. Its likely competitor (LLM + the same derived column) was not beaten, or even tested. |
| 5 | Feasible within ~1 month | **No for a rigorous paper** | A prototype is feasible. But human adjudication of 224 packets (~8–15 reviewer-hours by two qualified people), a derived use-class pipeline, and a controlled study against an LLM + table baseline do not fit in a month alongside writing. |

## Answers to the brief's three questions

1. **Prevalence.**
   - **Yes in AIDA:** real-looking, recurring, consequential at benchmark scale.
   - **Weak or absent elsewhere.** MammoTab's heterogeneity is dominated by legitimate homonymy and
     piped-link specificity, which the tables cannot resolve without their source pages.
2. **Analytical difficulty.**
   - **Mostly no.** The cheapest listing (heterogeneous populations in AIDA) is already 58% genuine,
     and a strong LLM with SQL diagnoses well.
   - What remains hard is scoping and quantifying. That needs adjudication, not perception.
3. **Visualization opportunity.**
   - **Narrow and unproven:** cross-population convention comparison along a derived "use"
     attribute.

## What would change this decision

- **Human adjudication confirms a second dataset.** Two reviewers confirm (κ reported) recurring
  inconsistencies in a second dataset with independent sources. Candidates: MammoTab with page
  provenance restored from the 2022 per-page JSON release, or another human-annotated EL corpus.
- **A test against the strongest competitor.** Cross-population convention splits turn out to be
  common (more than a handful per dataset) *and* an LLM given the derived use column still misses
  them while analysts with a convention matrix find them.

Either would make this a **conditional go**. Neither can be established within the month.

## Recommended alternatives

- **Not a EuroVis full paper:** this study points away from a new visualization.
- **A dataset-quality paper on AIDA-CoNLL entity-linking gold.**
  - Contents: the nine recurring patterns, human adjudication using the ready packets, the
    `zairean` drift correction, and LLM-vs-human audit agreement.
  - Venue: an NLP or semantic-web resource or evaluation track (LREC-COLING, ISWC resources, an
    EMNLP findings / data track).
  - This is where the evidence actually is.
  - Prior art to engage: CleanCoNLL, CoNLL#, Bast et al. 2023, EAGLET.
- **For VisRevamp.** This study plus Phase 2 suggest the human contributes *policy decisions on
  conventions*, not discovery. If a VIS paper is wanted, the stronger angle is the Phase 2
  recommendation: a human-subjects study of policy authoring with consequence preview. That is a
  different paper from this atlas.

## Caveats on the decision itself

- **Single unblinded LLM review.** All precision and prevalence figures rest on the experimenter
  review (an LLM, not blind) and are corroborated only by a second LLM.
- **Small, wide samples.** 72 AIDA and 50 MammoTab cases; intervals are wide.
- **Partial MammoTab coverage.** MammoTab is a 10% table sample without page provenance. Its
  negative result could change if provenance were restored.
- **Single runs.** Each LLM baseline ran once; a different prompt or budget could do better or
  worse.
- **The no-go is robust to these caveats.** Better human labels would most likely *raise* confidence
  in AIDA's inconsistencies (supporting the dataset paper) without making SQL + LLM baselines worse
  at finding them.
