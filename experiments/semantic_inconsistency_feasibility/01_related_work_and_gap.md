# 01: Related work and gap

## Method and caveats

- **Search.** A targeted search in October 2026, run by a sub-agent, covering IEEE VIS/TVCG,
  EuroVis/CGF, CHI, ACL-family venues, ISWC/ESWC/SemTab, VLDB/SIGMOD and recent preprints.
- **Verification.** Every entry cited here was checked against a primary page or a search result.
  Partly verified items are flagged.
- **Full notes.** About 60 papers, 20 detailed entries, URLs/DOIs, the dataset facts and the
  unverified list are in [related_work_notes.md](related_work_notes.md).
- **Not exhaustive.** This is a feasibility review, not a systematic review. A missed 2026 preprint
  is a real risk (see "Risks").

## Closest prior work: technique, tasks, evaluation, limitation for us

| Work | Actual technique | Analysis tasks it supports | Evaluation | Limitation relative to our idea |
|---|---|---|---|---|
| **Variation n-grams** (Dickinson & Meurers, EACL 2003) | Find strings recurring with different labels; longer identical context → more likely error than ambiguity | Corpus-wide gold consistency checking (POS, later syntax) | Manual precision on the Penn Treebank | **Our detectors A1/A2 are this method with QIDs.** It has no KB, no cause types and no interface. |
| **Annotation Error Detection** (Klie, Webber & Gurevych, CL 2023) | Reimplements 18 AED methods (variation, model-based, training dynamics, vector space, ensembles); `nessie` package | Rank likely label errors (classification, token, span) | 9 datasets, precision/recall-style metrics | Treats a label as right or wrong: no convention, drift or ambiguity distinction, no KB structure, no interaction. These are the obvious detection baselines. |
| **EAGLET** (Jha, Röder & Ngonga Ngomo, ESWC 2017 + demo) | Rule set derived from existing EL gold standards; semi-automatic checking of NER/EL gold; human review of flags | Find EL gold-standard errors (overlaps, missing/inconsistent marking, outdated URIs) | Manual; up to 88% error-detection accuracy | **EL gold auditing already exists.** But it imposes one normative convention rather than surfacing competing ones, covers text only (no tables) and has minimal visualization. The exact rule list is unverified. |
| **ELEVANT** (Bast, Hertel & Prange, EMNLP 2022 demo) and **EMNLP 2023 evaluation** | Web tool: per-benchmark/per-linker errors by category (metonymy, demonym, partial name, NIL, …); side-by-side text view | Analyse *system* errors against gold | Benchmarks; 2023 paper adds guidelines (demonym → country) | Gold assumed correct; gold problems visible only indirectly. The 2023 paper already says some AIDA-CoNLL disagreements stem from **"outdated ground truth annotations"**. |
| **VEX** (Heinzerling & Strube, ACL 2015 demo) | Visual EL error analysis (brackets, clusters) | System-vs-gold inspection | Demo | System-error-centric. |
| **CleanCoNLL** (Rücker & Akbik, EMNLP 2023); **CoNLL#** (2024); Reiss et al. 2020; CrossWeigh 2019 | Use AIDA entity links + Wikidata types and cross-checks to flag NER label errors, then adjudicate manually | One-off curation of CoNLL-03 (7.0% of labels changed in CleanCoNLL) | Re-annotated corpus; NER accuracy | **Already audits the same corpus (AIDA/CoNLL) using its entity links**; country vs national team is a known case. Output is a cleaned dataset, not a reusable diagnostic method. Covers the NER layer, not EL convention analysis. |
| **VariErr NLI** (Weber-Genzel et al., ACL 2024); **EVADE** (2025/26) | Annotators/LLMs explain labels and judge others' explanations, separating *error* from *human label variation* | Error vs legitimate variation | 500 MNLI items; GPT-4 beats classic AED, humans beat GPT-4 | **The "error vs legitimate ambiguity" distinction is an established research question.** It needs new annotation rounds and covers NLI only. |
| **LLM label-error detection** (Nahum et al., EMNLP 2025) | LLM ensemble × prompts; confident consensus against gold → flag | Find label errors; re-estimate model performance | TRUE benchmark; 6–21% label errors | Strong automatic competitor. Not EL/CEA; no cause taxonomy. |
| **LabelInspect** (Liu et al., TVCG 2019); **DataDebugger** (Xiang et al., VAST 2019); **Reweighter** (VIS 2024); Bäuerle et al. (EuroVis 2020); **VISTA** (VIS 2025) | Visual + model-guided identification and correction of mislabeled items (projections, confusion views, propagation) | Find and fix noisy labels | Case studies, quantitative propagation; few user studies | Flat classification/segmentation labels; error = wrong label; no KB semantics or cause types. |
| **LabelVizier** (Zhang et al., PacificVis 2023) | Notebook VA workflow: profile, validate and relabel technical-text annotations whose requirements changed | Annotation-flaw validation at several scales | Two use cases, four expert reviews | The closest VIS-venue paper on text-annotation flaws, including *requirement change* (≈ convention change). No entities or KB. |
| **Revolt** (Chang, Amershi & Kamar, CHI 2017); **Structured Labeling** (Kulesza et al., CHI 2014) | Crowd disagreement → explanations → categories; requester sets label boundaries post hoc. Concept evolution via structured grouping. | Elicit or stabilize conventions **at labeling time** | Crowd experiments; lab study | **"Use disagreement to surface conventions" is prior art.** It works on new data during labeling, not on a released single-gold benchmark tied to a KB. |
| **Dataset Cartography** (Swayamdipta et al., EMNLP 2020) | Training-dynamics data maps (a visualization) | Find ambiguous / mislabeled items | 4 datasets | Model-centric; not convention-aware. |
| **TempEL** (Zaporojets et al., NeurIPS D&B 2022) | Time-stratified Wikipedia snapshots 2013–2022 | Measure EL *model* degradation from KB drift | Up to 17.9% drop for new entities | Quantifies drift for models, not how drift corrupts *existing gold*. |
| **Profiler** (Kandel et al., AVI 2012); **Wrangler** (CHI 2011); HoloClean, Raha/Baran, Deequ | Automatic anomaly detection + coordinated views; constraint-based detection and repair | Tabular data-quality assessment | User studies / benchmarks | Cell, tuple and constraint errors. Two gold labels disagreeing *because of a convention* is not an object of analysis there. |
| **Dataset papers** (Tough Tables, ISWC 2020; BioDivTab, OM 2022; MammoTab, SemTab 2022 / ISWC 2025) | Benchmark construction; 2T critiques SemTab 2019 annotations; BioDivTab reports ~1% expert-estimated error | — | — | No systematic published audit of CEA ground-truth consistency was found. MammoTab gold is automatic (Wikipedia hyperlinks) and unaudited. |

Background positions (one line each in the notes):
- EL convention critiques: Ling, Singh & Weld (TACL 2015); van Erp et al. (LREC 2016);
  Rosales-Méndez et al. (EMNLP 2019); Braşoveanu et al. (LREC 2018); Gritta et al. on location
  metonymy (ACL 2017).
- Label variation: Plank (EMNLP 2022); Uma et al. (JAIR 2021); Aroyo & Welty (CrowdTruth);
  Pavlick & Kwiatkowski (TACL 2019).
- Model and data iteration: Neo (CHI 2022) for hierarchical confusions; Hohman et al.
  (CHI 2020) for data iteration.
- Provenance: Ragan et al. (TVCG 2016).

## What is already covered (not claimable as novel)

| # | Already covered | Prior work |
|---|---|---|
| 1 | **Detecting same-string/same-context label variation** | Variation n-grams; Klie et al. Our Methods A1/A2 are this idea applied to QIDs. |
| 2 | **Rule-checking EL gold standards** | EAGLET, with GERBIL handling deprecated URIs |
| 3 | **The convention categories themselves**: metonymy (country vs team), demonyms, NIL policy, granularity, "what to link" | Ling 2015, van Erp 2016, Rosales-Méndez 2019, Braşoveanu 2018, Bast 2023 (with explicit rules) |
| 4 | **KB drift as a source of EL disagreement** | TempEL (models); Bast 2023 ("outdated ground truth" on AIDA); Tough Tables changelogs |
| 5 | **Auditing AIDA/CoNLL specifically, including with entity links and Wikidata** | Reiss 2020, CrossWeigh, CleanCoNLL, CoNLL#; plus an April 2026 preprint (OntoKG) whose AIDA claims are unverified |
| 6 | **Separating annotation error from legitimate variation** | VariErr; EVADE; the human-label-variation literature |
| 7 | **LLMs as label-error detectors** | Nahum et al. 2025; VariErr/EVADE |
| 8 | **Interactive visual label auditing and correction** | LabelInspect, DataDebugger, Reweighter, Bäuerle 2020, LabelVizier, VISTA, data maps |
| 9 | **Surfacing conventions from disagreement** | Revolt, Structured Labeling (at labeling time) |
| 10 | **Preview / approve / auditable history for data edits** | Wrangler, Profiler, provenance frameworks |

## What appears uncovered after accounting for terminology

1. **No VIS/EuroVis/CHI system audits entity-linking or CEA *gold* consistency.**
   - The VIS label-quality systems work on flat class labels.
   - The EL tools (VEX, ELEVANT) analyse system errors against a gold standard assumed correct.
   - EAGLET and CleanCoNLL have little or no visual analysis.
   - This is an **application gap**. On its own it is a weak basis for a VIS contribution
     ("tool X for dataset Y").
2. **Cause attribution with KB evidence.** No system was found that attributes a disagreement among
   gold entity labels to each of:
   - convention;
   - KB drift, with dated evidence;
   - duplication or augmentation;
   - error;
   - legitimate ambiguity.

   **The categories are known; only the operational evidence model is not.**
3. **Instance-level convention comparison across sources or datasets** (e.g. do AIDA and MammoTab
   encode country-vs-team differently?). van Erp et al. compare datasets only in aggregate.
4. **Auditing gold validity across KB versions** (gold titles that redirected differently, merged
   or deleted items). Prior work offers only changelogs and URI-equivalence matching.

## Risks for a EuroVis submission

- **"This is AED plus a UI."** Reviewers will expect:
  - comparison with variation-n-gram/AED baselines and an LLM-ensemble baseline;
  - evidence that the visual design changes analyst outcomes.

  This study's Phases 6–8 test exactly that (see 06–08).
- **Fast-moving competition.** CleanCoNLL, CoNLL#, Nahum et al. 2025, EVADE and an April 2026
  preprint (OntoKG) show that automated, KB-typed auditing of AIDA/CoNLL is active. VIS 2025 had a
  label-quality cluster.
- **MammoTab's gold is Wikipedia editors' hyperlinks.** Its inconsistencies are partly Wikipedia
  linking practice (link the first mention, link the team or the country), not annotation errors.
  Any claim about "annotation inconsistency" there must be framed accordingly.

**Gap verdict from the literature alone.**
- The *application* gap (EL/CEA gold auditing with KB-grounded cause attribution) is real.
- The *visualization* novelty is not established by the literature. It depends on whether a specific
  analysis task remains hard for SQL plus a strong LLM.
- That is an empirical question, addressed in 06–08, not a literature question.
