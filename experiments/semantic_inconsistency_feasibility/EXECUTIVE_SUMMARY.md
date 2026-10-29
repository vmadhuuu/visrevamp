# Executive summary: Is semantic annotation inconsistency a EuroVis problem?

**Decision: NO-GO for a full EuroVis 2027 paper.** The evidence supports a dataset-quality paper on
AIDA-CoNLL gold instead.

**Evidence base.**
- **Datasets:** four. AIDA-CoNLL (35K mentions), a 10% table sample of MammoTab 25 (2.6M labelled
  cells), Tough Tables (667K cells) and BioDivTab (31K cells).
- **Partition:** held-out populations only; all earlier VisRevamp examples were forced into dev.
- **Detectors:** frozen before the held-out run.
- **Review:** 164 cases reviewed.
- **Spend:** $14.12 of the $15 cap.
- **No human reviewers.** Blind packets are ready for two reviewers. Every "inconsistency" below is
  **suspected**, judged by an LLM (the experimenter, not blind) and corroborated by a second LLM.

**1. Which two datasets contain the strongest evidence?**
- **AIDA-CoNLL is strong.** MammoTab is a distant second.
- **MammoTab:** genuine cases are mostly isolated wrong links; its heterogeneity is dominated by
  legitimate homonymy and Wikipedia piped links, which the tables cannot resolve without their
  (unshipped) source pages.
- **Tough Tables:** ambiguity is designed (1/40 genuine).
- **BioDivTab:** 0 held-out genuine cases; its known issues sit in 1–2 original tables copied by
  augmentation.

**2. How many independently verified inconsistencies were found?**
- **Zero human-verified.** Human verification is pending.
- **Suspected:**
  - AIDA 40 of 72 reviewed populations: 32 where both LLMs agree, 2 duplicate-record
    contradictions;
  - MammoTab 10 of 50: 5 where both agree;
  - Tough Tables 1;
  - BioDivTab 0.
- **No knowledge-base drift case met the dated-evidence bar.**
- **Correction to Phase 2.** Dated Wikipedia revisions show `Zairean` already redirected to a
  separate *Zaire* article in 2010. AIDA's "Zairean → DRC" is therefore an annotation convention,
  not the drift Phase 2 claimed.

**3. How frequent are they across independent sources?**
- **AIDA:** 7 of 12 random heterogeneous populations (95% CI 32–81%).
  - In 26 of 40 genuine populations, both labels are supported by ≥ 2 independent documents.
  - Nine recurring patterns:
    - NIL vs linked for identical templates;
    - country vs national team in the same use;
    - disambiguation-page targets;
    - team vs city in standings;
    - wrong homonymous club;
    - anachronistic successor clubs in duplicated results;
    - venue granularity;
    - ethnic group vs region;
    - metonymic capitals.
  - Affected mentions: hundreds, roughly 1–5% (very uncertain).
- **MammoTab:** 0 of 6 random heterogeneous populations; about 20% of detector-flagged ones.

**4. Which were legitimate contextual ambiguity?**
- **Most heterogeneity overall:**
  - AIDA 24/72 reviewed cases;
  - MammoTab 31/50, plus 9 underdetermined piped-link cases;
  - Tough Tables 37/40.
- Typical examples: city vs team by sport, homonymous people and cities, month vs year columns in
  BioDivTab.
  - The experimenter initially mislabelled the BioDivTab cases as errors; Method C caught it.
- **The main LLM–LLM confusion** (10 cases) is convention vs legitimate context. That is exactly
  what human adjudication must settle.

**5. How well do SQL/rules and LLM baselines detect and explain them?**

*Detection precision* (share of reviewed cases judged genuine):

| Method | AIDA | MammoTab |
|---|---|---|
| Random heterogeneous populations | 58% | 0% |
| Any detector | 66% | 25% |
| Identical-context rule | 93% | 15% |
| Largest-populations SQL listing | 38% | 17% |
| Composite ranking | 70% | 0% |
| Per-case LLM diagnosis (Method C) | 85% (κ = 0.78 vs experimenter) | 75% |

*Explanation:*
- **LLM analyst with read-only SQL** (20 calls, ~$1 per dataset):
  - found 4–5 of the 9 AIDA patterns;
  - judged populations as well as or better than the experimenter review (it found errors the
    review missed);
  - cited no fabricated evidence.
- **LLM ranked report:** recovered the standings pattern the analyst missed.
- **Failures:**
  - prevalence counts that equate population size with inconsistent units (a 2,314-unit MammoTab
    claim for mostly legitimate variation);
  - no cross-population link between opposite conventions.

**6. Which important analysis tasks remain unresolved?**
- **(a) Scoping and prevalence:** which units are inconsistent, how many, with what uncertainty.
  This is an adjudication and estimation problem.
- **(b) Cross-population convention comparison along a "use" attribute that is not stored.**
  Example: club-nationality parentheticals labelled as the national team for Armenia, Azerbaijan,
  Moldova and Wales but as the country for Romania. One clear instance was observed.
- **(c) Table annotations whose determining context (the source page) is missing.** Not a
  visualization problem.

**7. What visualization technique could improve them?**
- **A use-class × target-kind convention matrix** with context drill-down, use-class reassignment
  and policy preview.
- It is a pivot/confusion-matrix variant: novel as an *integrated workflow*, not as an encoding.
- It rests on one observed instance and was not shown to beat an LLM given the same derived column.
- A provenance/timeline view has no unresolved task to serve: no confirmed drift; duplicates are
  caught by rules.

**8. Should we pursue this as a EuroVis 2027 paper?**
- **No.**
  - Criterion 1: only one strong dataset, and it is unverified.
  - Criterion 3: SQL + LLM already handle discovery, distinction, explanation and detector
    disagreement.
  - Criterion 4: no proven visual mechanism.
  - Criterion 5: rigorous human verification plus a controlled study does not fit in a month.
- **Recommended instead:**
  1. Run the prepared two-reviewer adjudication on AIDA and submit a **dataset-quality paper**
     (patterns, verified prevalence, LLM-vs-human audit agreement) to an NLP or semantic-web
     resource track.
  2. For VisRevamp, pursue the Phase 2 direction: human policy authoring with consequence preview.
- **What would revive the idea:** human-confirmed recurring inconsistencies in a second independent
  dataset, *and* evidence that cross-population convention splits are common and missed by an LLM
  given the derived use attribute.
