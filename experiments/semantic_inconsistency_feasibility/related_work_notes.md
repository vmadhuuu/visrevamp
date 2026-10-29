# Semantic Inconsistency Atlas: Literature Review Notes (go/no-go)

Compiled 2026-10-27. Every entry in sections A–G was checked against at least one search result or primary page
(ACL Anthology, publisher, arXiv, DBLP-equivalent, or the PDF itself). Items I could only partly verify are
flagged inline or listed in section I ("Unverified"). "Verified via" = what I actually looked at.

Legend: **[CLOSE]** = detailed entry (closest competitors). Others are one-liners.

---

## A. Annotation error detection (AED) in NLP

**[CLOSE] A1. Dickinson & Meurers. "Detecting Errors in Part-of-Speech Annotation." EACL 2003, pp. 107–114.**
URL: https://aclanthology.org/E03-1068/
- *Technique:* variation n-grams: find a string that recurs in the corpus with different tags; when the
  surrounding context is identical (longer shared n-gram), the variation is likely an error, not ambiguity.
  Context length acts as a heuristic separating "ambiguity" (short context) from "error" (long identical context).
- *Tasks:* corpus-wide consistency checking of gold POS (later: syntactic, discontinuous annotation; DECCA project).
- *Evaluation:* WSJ Penn Treebank, manual precision checks on flagged variations.
- *Relevance:* This is exactly "same mention+context, different gold label", only for POS tags. It is the
  algorithmic ancestor of our same-string-different-entity detector. No KB, no typed taxonomy of causes, no VA.

**[CLOSE] A2. Klie, Webber & Gurevych. "Annotation Error Detection: Analyzing the Past and Present for a More
Coherent Future." Computational Linguistics 49(1):157–198, 2023. DOI 10.1162/coli_a_00464.**
URL: https://aclanthology.org/2023.cl-1.4 ; arXiv 2206.02280
- *Technique:* survey + reimplementation of 18 AED methods (variation-based, model-based, training-dynamics,
  vector-space, ensembling), unified formal task definition and evaluation protocol; open-source package (nessie).
- *Tasks:* ranking/flagging likely errors for text classification, token and span labelling.
- *Evaluation:* 9 English datasets; precision/recall-style metrics on flagged errors.
- *Limitations for us:* treats label as right/wrong; no cause taxonomy (convention vs drift vs ambiguity),
  no entity-linking/KB-aware structure, no interactive analysis. Gives us baselines, not an interface.

**A3. Reiss et al. "Identifying Incorrect Labels in the CoNLL-2003 Corpus." CoNLL 2020, pp. 215–226.**
https://aclanthology.org/2020.conll-1.16 — >1,300 incorrect NER labels of 35,089; semi-supervised ensemble
flagging + manual review. Same corpus as AIDA-CoNLL (NER layer, not EL layer).

**A4. Wang et al. "CrossWeigh: Training Named Entity Tagger from Imperfect Annotations." EMNLP-IJCNLP 2019,
pp. 5154–5163.** https://aclanthology.org/D19-1519/ — k-fold cross-checking to flag/re-weight noisy NER labels;
corrected ~5% of CoNLL-03 test sentences.

**[CLOSE] A5. Rücker & Akbik. "CleanCoNLL: A Nearly Noise-Free Named Entity Recognition Dataset." EMNLP 2023,
pp. 8628–8645.** https://aclanthology.org/2023.emnlp-main.533 ; https://github.com/flairNLP/CleanCoNLL
- *Technique:* uses the AIDA entity-link layer + Wikidata to derive/verify NER types, automatic consistency
  checks, then manual adjudication of flagged cases; adds an EL layer. Corrected 7.0% of English CoNLL-03 labels.
- *Relevance:* Directly exploits entity links to find *NER* inconsistencies on the AIDA corpus, and explicitly
  touches the country-vs-national-team case (AIDA linking a mention to a country instead of the team was corrected —
  reported in secondary summaries; the paper notes Wikidata-category-derived types can mislead).
- *Limitations for us:* one-off curation, output is a cleaned dataset not a reusable diagnostic tool; NER-type
  focus; no visualization, no KB temporal-drift analysis.

**A6. Rueda, Álvarez Mellado & Lignos. "CoNLL#: Fine-grained Error Analysis and a Corrected Test Set for
CoNLL-03 English." LREC-COLING 2024, pp. 3718–3728.** https://aclanthology.org/2024.lrec-main.330 — adds
document-level annotation, categorises model errors, adjudicated corrected test set.

**A7. Northcutt, Jiang & Chuang. "Confident Learning: Estimating Uncertainty in Dataset Labels." JAIR 70:1373–1411,
2021.** https://www.jair.org/index.php/jair/article/view/12125 — joint noisy/true label estimation; cleanlab.

**A8. Northcutt, Athalye & Mueller. "Pervasive Label Errors in Test Sets Destabilize ML Benchmarks." NeurIPS 2021
Datasets & Benchmarks.** https://arxiv.org/abs/2103.14749 — CL flags + crowd validation; avg 3.3% test errors in 10
datasets; benchmark rankings change.

**A9. Swayamdipta et al. "Dataset Cartography: Mapping and Diagnosing Datasets with Training Dynamics." EMNLP 2020,
pp. 9275–9293.** https://aclanthology.org/2020.emnlp-main.746 — confidence/variability "data maps" (a scatter-plot
visualization) separating easy / ambiguous / hard-to-learn (often mislabeled) items.

**A10. Weber & Plank. "ActiveAED: A Human in the Loop Improves Annotation Error Detection." Findings of ACL 2023,
pp. 8834–8845.** https://arxiv.org/abs/2305.20045 — AED with human corrections in the loop.

**[CLOSE] A11. Weber-Genzel, Peng, de Marneffe & Plank. "VariErr NLI: Separating Annotation Error from Human Label
Variation." ACL 2024, pp. 2256–2269.** https://aclanthology.org/2024.acl-long.123
- *Technique:* two-round protocol: annotators give label + explanation, then judge validity of others'
  label–explanation pairs; errors = invalid labels, variation = valid divergent labels.
- *Evaluation:* 500 MNLI items, 1,933 explanations, 7,732 validity judgements; AED methods underperform GPT-4,
  which underperforms humans.
- *Relevance:* This is the most direct prior statement of our "separate errors from legitimate ambiguity" goal.
  Limitations: NLI only, needs fresh multi-annotator rounds, no KB/convention/drift categories, no VA.

**A12. Zuo, Plank & Peng. "EVADE: LLM-Based Explanation Generation and Validation for Error Detection in NLI."
Findings of ACL 2026 (pp. 1286–1300 per Anthology preview); arXiv 2511.08949.** LLMs replace VariErr's human rounds.

**[CLOSE] A13. Nahum, Calderon, Keller, Szpektor & Reichart. "Are LLMs Better than Reported? Detecting Label Errors
and Mitigating Their Effect on Model Performance." EMNLP 2025.** https://arxiv.org/abs/2410.18889 ;
https://aclanthology.org/2025.emnlp-main.1360.pdf
- *Technique:* ensemble of LLMs × diverse prompts; flag items where confident LLM consensus disagrees with gold;
  route to experts or filter.
- *Evaluation:* TRUE factual-consistency benchmark; 6–21% label error rates; corrected labels shift reported
  model performance up.
- *Relevance:* the "LLM-as-label-error-detector" competitor. Not EL/CEA, no cause taxonomy, no interface.

**A14. Merdjanovska & Akbik. "Token-Level Metrics for Detecting Incorrect Gold Annotations in NER." Findings of
EMNLP 2025, pp. 15292–15304.** https://aclanthology.org/2025.findings-emnlp.827/ — training-dynamics metrics best.
**A15. Merdjanovska, Aynetdinov & Akbik. "NoiseBench." EMNLP 2024, pp. 18182–18198.**
https://aclanthology.org/2024.emnlp-main.1011 — real (expert/crowd/LLM/distant) noise on CoNLL-03.
**A16. Bernier-Colborne & Vajjala. "Annotation Errors and NER: A Study with OntoNotes 5.0." arXiv 2406.19172 (2024).**
**A17. Klie, Eckart de Castilho & Gurevych. "Analyzing Dataset Annotation Quality Management in the Wild."
Computational Linguistics 50(3):817–866, 2024.** https://aclanthology.org/2024.cl-3.1 — 591 dataset papers; ~30% subpar QM.

---

## B. Entity-linking benchmark quality and conventions

**[CLOSE] B1. Jha, Röder & Ngonga Ngomo. "All That Glitters Is Not Gold – Rule-Based Curation of Reference Datasets
for Named Entity Recognition and Entity Linking." ESWC 2017, LNCS 10249, pp. 305–320.**
https://link.springer.com/chapter/10.1007/978-3-319-58068-5_19 ; demo: "Eaglet – a NER and EL Gold Standard Checking
Tool", ESWC 2017 Satellite Events, LNCS 10577, pp. 149–154, DOI 10.1007/978-3-319-70407-4_28.
- *Technique:* derive uniform annotation rules from analysis of existing gold standards; EAGLET semi-automatically
  checks a corpus against those rules (secondary sources: 8 error types; e.g. missing/overlapping/inconsistent
  marking, wrong/outdated URIs) and presents flagged annotations for human review.
- *Evaluation:* manual evaluation, up to 88% accuracy in detecting errors; BENGAL paper cites them as finding up to
  38,453 erroneous annotations across GERBIL benchmarks.
- *Relevance:* This is "rule-checking EL gold" — already done. Limitations: rule-based, rules are the authors'
  normative conventions (it imposes one convention instead of surfacing competing ones); NIF/DBpedia-era; no
  table data; no cross-instance clustering; no drift model; minimal visualization.
  (Full-text rule list not retrieved — AKSW server refused connection.)

**[CLOSE] B2. van Erp, Mendes, Paulheim, Ilievski, Plu, Rizzo & Waitelonis. "Evaluating Entity Linking: An Analysis
of Current Benchmark Datasets and a Roadmap for Doing a Better Job." LREC 2016, pp. 4373–4379.**
https://aclanthology.org/L16-1693/
- *Technique:* dataset-level profiling of EL benchmarks (entity overlap, dominance/popularity, types, NIL, KB
  version, annotation conventions); recommendations (document guidelines, KB version, etc.).
- *Relevance:* names our problem categories (conventions, KB versions) at benchmark level, but no per-instance
  detection or tooling.

**B3. Ling, Singh & Weld. "Design Challenges for Entity Linking." TACL 3:315–328, 2015.**
https://aclanthology.org/Q15-1023/ — shows there is no standard definition of EL; dataset inconsistencies stem from
missing guidelines (metonymy, nested/common nouns, NIL handling); notes Wikipedia drift makes comparisons hard.

**B4. Rosales-Méndez, Hogan & Poblete. "Fine-Grained Evaluation for Entity Linking." EMNLP-IJCNLP 2019 (D19-1066).**
https://aclanthology.org/D19-1066/ — survey shows no consensus on "what EL should link"; fine-grained categorisation
of mention/link types (incl. metonymy-like cases), re-annotation of ACE2004, KORE50, VoxEL; fuzzy recall.
(The "What should entity linking link?" phrase is from their slides/AMW workshop; the EMNLP paper is the citable one.)

**B5. Braşoveanu, Rizzo, Kuntschik, Weichselbraun & Nixon. "Framing Named Entity Linking Error Types." LREC 2018.**
https://aclanthology.org/L18-1040/ — error taxonomy incl. KB errors, dataset errors, annotator errors, NIL, evaluation
errors; 4 systems × 3 gold standards; only KORE50 judged high quality.

**[CLOSE] B6. Bast, Hertel & Prange. "ELEVANT: A Fully Automatic Fine-Grained Entity Linking Evaluation and Analysis
Tool." EMNLP 2022 System Demos, pp. 72–79.** https://aclanthology.org/2022.emnlp-demos.8 ; elevant.cs.uni-freiburg.de
- *Technique:* web tool; per-benchmark, per-linker evaluation broken down by error category (NER FN/FP, wrong
  disambiguation, metonymy, demonym, partial name, rare, NIL…) and entity type; side-by-side display of predictions
  vs ground truth in text.
- *Relevance:* closest *interactive* EL tool. It is system-error-centric: the gold is assumed correct; ground-truth
  problems are only visible indirectly. No cross-instance consistency analysis of the gold.
**[CLOSE] B6b. Bast, Hertel & Prange. "A Fair and In-Depth Evaluation of Existing End-to-End Entity Linking Systems."
EMNLP 2023, pp. 6659–6672.** https://aclanthology.org/2023.emnlp-main.411 ; PDF read:
https://ad-publications.cs.uni-freiburg.de/EMNLP_entity_linking_evaluation_BHP_2023.pdf
- Critical review of benchmarks, new benchmarks *with explicit guidelines* (demonym→country rule, type whitelist via
  Wikidata, alternative spans), metonym/demonym error categories, and explicit statement that on AIDA-CoNLL REL's NIL
  false positives are partly "due to outdated ground truth annotations" (i.e., KB drift).
- Relevance: already articulates convention (demonym/metonym) and drift problems for AIDA. Not a VA system.

**B7. Heinzerling & Strube. "Visual Error Analysis for Entity Linking." ACL-IJCNLP 2015 System Demos, pp. 37–42.**
https://aclanthology.org/P15-4007/ — VEX: web visualization of mention-detection, linking and clustering errors vs
gold (colored brackets, MST clusters). System-error oriented.

**B8. Usbeck et al. "GERBIL: General Entity Annotator Benchmarking Framework." WWW 2015, pp. 1133–1143,
DOI 10.1145/2736277.2741626; journal ext. Röder, Usbeck & Ngonga Ngomo, Semantic Web 9(5), 2018 (DOI 10.3233/SW-170286).**
Journal version adds KB-agnostic URI matching to cope with deprecated/changed gold URIs — a mechanical treatment of drift.

**[CLOSE] B9. Zaporojets, Kaffee, Deleu, Demeester, Develder & Augenstein. "TempEL: Linking Dynamically Evolving and
Newly Emerging Entities." NeurIPS 2022 Datasets & Benchmarks.** https://arxiv.org/abs/2302.02500
- *Technique:* time-stratified yearly Wikipedia snapshots 2013–2022; continual vs new entities.
- *Evaluation:* bi-encoder baselines; up to 3.1% (continual) and 17.9% (new) accuracy drop.
- *Relevance:* quantifies *model* degradation from KB drift; it does not audit how drift corrupts *existing gold*
  (redirects, merges, splits). Notes AIDA is tied to a static ~2010 Wikipedia.

**B10. Gritta, Pilehvar, Limsopatham & Collier. "Vancouver Welcomes You! Minimalist Location Metonymy Resolution."
ACL 2017, pp. 1248–1259.** https://aclanthology.org/P17-1115/ — ReLocaR dataset, critiques earlier metonymy
guidelines. Supports "country vs team" being a convention question.

**B11. Möller, Lehmann & Usbeck. "Survey on English Entity Linking on Wikidata: Datasets and Approaches." Semantic
Web 13(6):925–966, 2022.** DOI 10.3233/SW-212865 — Wikidata EL datasets don't differ in annotation scheme from DBpedia ones.

**B12. Li, Liu, Pandey & Srikanth. "OntoKG: Ontology-Oriented Knowledge Graph Construction with Intrinsic-Relational
Routing." arXiv 2604.02618 (Apr 2026).** Abstract (verified) lists "benchmark annotation auditing" as one application.
Secondary (alphaxiv) summaries claim it audits CleanCoNLL/AIDA-YAGO (national teams mislabeled as LOC,
disambiguation-page links). Those specifics are UNVERIFIED (not in the abstract). Watch this one: recent preprint,
automated type-based auditing of AIDA.

### Tabular (STI / SemTab) datasets themselves (see also "Dataset facts" below)
**[CLOSE] B13. Cutrona, Bianchi, Jiménez-Ruiz & Palmonari. "Tough Tables: Carefully Evaluating Entity Linking for
Tabular Data." ISWC 2020, LNCS, pp. 328–343, DOI 10.1007/978-3-030-62466-8_21.**
https://openaccess.city.ac.uk/id/eprint/24776/ (PDF read)
- Manually curated CEA/CTA benchmark; reports that manual inspection of SemTab 2019 found "malformed and wrongly
  annotated tables" (empty rows mapped to entities; long descriptions mapped to a single entity). Conservative policy:
  if humans can't disambiguate from table context, cell left unannotated. 3,292 mentions with no DBpedia entity.
- Relevance: the dataset paper itself is a quality critique of SemTab; it is not a diagnostic tool.

**B14. Abdelmageed, Schindler & König-Ries. "BiodivTab: Semantic Table Annotation Benchmark Construction, Analysis,
and New Additions." OM 2022 workshop @ISWC 2022, CEUR Vol-3324 (orig. SemTab 2021, CEUR Vol-3103).**
https://ceur-ws.org/Vol-3324/om2022_LTpaper4.pdf (PDF read). Expert review of ~1/3 annotations → ~1% error rate;
multiple valid gold candidates allowed; augmentation creates derived tables (see Dataset facts).

**B15. Marzocchi, Cremaschi, Pozzi, Avogadro & Palmonari. "MammoTab: a giant and comprehensive dataset for Semantic
Table Interpretation." SemTab 2022, CEUR Vol-3320 paper 3.** https://ceur-ws.org/Vol-3320/paper3.pdf (PDF read).
**B16. Cremaschi, Belotti, D'Souza & Palmonari. "MammoTab 25: A Large-Scale Dataset for Semantic Table Interpretation –
Training, Testing, and Detecting Weaknesses." ISWC 2025 Part II, pp. 131–148, DOI 10.1007/978-3-032-09530-5_8.**
Best Resource Paper ISWC 2025. "Detecting weaknesses" = per-table tags for system failure analysis (homonymy,
acronyms, NIL, size), *not* gold-quality auditing.
**B17. Hassanzadeh, Cremaschi, D'Adda, Jiomekong Azanzi, Bikim & Jiménez-Ruiz. "Results of SemTab 2025." CEUR Vol-4144.**
https://ceur-ws.org/Vol-4144/om2025-SemTab-paper0.pdf (PDF read).
- I found **no systematic, published audit of ground-truth error rates across SemTab/STI datasets** (only dataset-paper
  motivations, reviewer comments, and changelogs). Search-result note: SemTab 2024 report says redirects/sameAs
  can give a cell multiple valid gold answers (seen in snippet of CEUR Vol-3889 paper0; not read in full).

---

## C. Human label variation / disagreement

**C1. Aroyo & Welty. "Truth Is a Lie: Crowd Truth and the Seven Myths of Human Annotation." AI Magazine 36(1):15–24,
2015.** DOI 10.1609/aimag.v36i1.2564 — disagreement as signal; CrowdTruth metrics.
**C2. Plank. "The 'Problem' of Human Label Variation: On Ground Truth in Data, Modeling and Evaluation." EMNLP 2022,
pp. 10671–10682.** https://aclanthology.org/2022.emnlp-main.731 — HLV vs error; calls for separating them.
**C3. Uma, Fornaciari, Hovy, Paun, Plank & Poesio. "Learning from Disagreement: A Survey." JAIR 72:1385–1470, 2021.**
DOI 10.1613/jair.1.12752.
**C4. Pavlick & Kwiatkowski. "Inherent Disagreements in Human Textual Inferences." TACL 7:677–694, 2019.**
https://aclanthology.org/Q19-1043/ — disagreement persists with more raters/context: not noise.
(VariErr, A11, operationalises C2.) Note: these assume multi-annotator raw labels; AIDA/2T/MammoTab ship a single
aggregated gold (AIDA's paper reports 21.1% initial two-annotator disagreement but the raw labels aren't released).

---

## D. Visual analytics for dataset/label auditing and ML error analysis

**[CLOSE] D1. Liu et al. (Shixia Liu group). "An Interactive Method to Improve Crowdsourced Annotations"
(LabelInspect). IEEE TVCG 25(1), 2019 (VAST 2018).** https://computer.org/csdl/trans/tg/2019/01/08440116-abs.html
- *Technique:* learning-from-crowds model picks uncertain instances + unreliable workers; confusion view, constrained
  projection of uncertain instances in context, worker-reliability scatter; expert verifications propagate through model.
- *Evaluation:* two case studies. *Limitations:* needs per-worker raw labels; flat classification labels; no KB.
  (Full author list not shown in the results I saw — see Unverified.)

**[CLOSE] D2. Xiang, Ye, Xia, Wu, Chen & Liu. "Interactive Correction of Mislabeled Training Data." IEEE VAST 2019,
DOI 10.1109/VAST47406.2019.8986943 (DataDebugger).** https://orca.cardiff.ac.uk/id/eprint/124542/
- *Technique:* user-selected trusted items; bi-level optimisation propagates corrections; incremental t-SNE,
  hierarchical overview.
- *Evaluation:* quantitative + case studies (tens of thousands of items). *Limitations:* classification labels,
  "error = wrong label", no cause typing, no KB semantics.

**D3. Yang et al. (incl. S. Liu). "Interactive Reweighting for Mitigating Label Quality Issues" (Reweighter).
IEEE TVCG 30(3):1837–1852, 2024 (VIS 2024).** DOI 10.1109/TVCG.2023.3345340 ; arXiv 2312.05067.
**D4. Bäuerle, Neumann & Ropinski. "Classifier-Guided Visual Correction of Noisy Labels for Image Classification
Tasks." Computer Graphics Forum (EuroVis) 2020.** https://diglib.eg.org/handle/10.1111/cgf13973 (seen in results; not opened).

**[CLOSE] D5. Chang, Amershi & Kamar. "Revolt: Collaborative Crowdsourcing for Labeling Machine Learning Datasets."
CHI 2017.** DOI 10.1145/3025453.3026044
- *Technique:* Vote → Explain → Categorize: crowd disagreement identifies ambiguous items; workers explain and
  create semantic categories; requesters decide label boundaries *post hoc* without upfront guidelines.
- *Evaluation:* crowd experiments vs traditional labeling; accuracy comparable without guidelines, higher cost.
- *Relevance:* already "uses disagreement to elicit conventions" — at *labeling time*, for new data. We'd be doing
  post hoc convention recovery from a released single-gold dataset.

**[CLOSE] D6. Kulesza, Amershi, Caruana, Fisher & Charles. "Structured Labeling for Facilitating Concept Evolution in
Machine Learning." CHI 2014, pp. 3075–3084 (Best Paper).**
- *Technique:* labelers group items into named clusters while labeling so evolving concept definitions stay consistent.
- *Evaluation:* five experiments incl. controlled lab study; more consistent labels under concept evolution.
- *Relevance:* "concept evolution" ≈ our convention drift within an annotator; prevention, not post hoc diagnosis.

**[CLOSE] D7. Zhang, Xuan, Dima, Sexton & Ma. "LabelVizier: Interactive Validation and Relabeling for Technical Text
Annotations." IEEE PacificVis 2023, pp. 167–176, DOI 10.1109/PacificVis56936.2023.00026.**
https://arxiv.org/abs/2303.17820
- *Technique:* notebook-based HITL workflow: error profiling, validation of three error types, relabeling at
  multiple scales for multi-label technical text (weak/crowd labels whose *requirements changed*).
- *Evaluation:* two use cases + four expert reviews.
- *Relevance:* closest VIS-venue paper on text-annotation flaws incl. requirement change. No KB/entities.

**D8. Xuan, Wang, He, Ono, Gou, Ma & Ren. "VISTA: A Visual Analytics Framework to Enhance Foundation Model-Generated
Data Labels." IEEE TVCG 31(10):6991–7003, 2025 (VIS 2025).** arXiv 2507.09008 — open-vocab segmentation labels.
**D9. Wang, Zhao, Hong, Askin & Maciejewski. "A Simulation-based Approach for Quantifying the Impact of Interactive
Label Correction for Machine Learning." IEEE VIS 2025.**
https://aa.ieeevis.org/year/2025/program/paper_efeed64e-a269-420a-a742-b9816bd710fd.html
**D10. EvoVis: "A Visual Analytics Method to Understand the Labeling Iterations in Data Programming." IEEE TVCG
31(3), 2025.** DOI 10.1109/tvcg.2024.3370654 (authors not checked).
**D11. Battogtokh et al. "Visual Analytics for Fine-grained Text Classification Models and Datasets" (SemLa).
CGF 43(3), EuroVis 2024.** https://diglib.eg.org/handle/10.1111/cgf15098 — supports dataset annotation/debugging
for many closely related labels (granularity issue analogue).
**D12. Schmidt, Keim & Dennig. "Dissecting Atomic Facts: Visual Analytics for Improving Fact Annotations in Language
Model Evaluation." arXiv 2509.01460 (2-page poster, 2025).** — VA concept explicitly for "annotation
inconsistencies" (fact decomposition granularity). Small, but on-topic and from a EuroVis-active group.
**D13. Wu, Ribeiro, Heer & Weld. "Errudite: Scalable, Reproducible, and Testable Error Analysis." ACL 2019,
pp. 747–763.** https://aclanthology.org/P19-1073/ — DSL-defined error groups, counterfactual rewriting; user study.
**D14. Görtler et al. "Neo: Generalizing Confusion Matrix Visualization to Hierarchical and Multi-Output Labels."
CHI 2022, DOI 10.1145/3491102.3501823.** — hierarchical confusions (relevant to coarse-vs-specific granularity).
**D15. Tenney et al. "The Language Interpretability Tool." EMNLP 2020 Demos, pp. 107–118.**
https://aclanthology.org/2020.emnlp-demos.15
**D16. Hohman, Wongsuphasawat, Kery & Patel. "Understanding and Visualizing Data Iteration in Machine Learning."
CHI 2020 (Chameleon).** https://machinelearning.apple.com/research/understanding-visualizing-data-iteration-machine-learning
— compare dataset versions (relevant to KB/dataset versioning).
**D17. Kandel, Parikh, Paepcke, Hellerstein & Heer. "Profiler." AVI 2012, pp. 547–554, DOI 10.1145/2254556.2254659.**
**D18. Kandel, Paepcke, Hellerstein & Heer. "Wrangler." CHI 2011.** https://idl.uw.edu/papers/wrangler — previewed
transforms + auditable histories (design precedent for our preview/approve/undo).
**D19. Chung, Kraska, Polyzotis, (Tae), Whang. "Slice Finder." ICDE 2019, pp. 1550–1553.** (author list differs by source)
**D20. Eyuboglu et al. "Domino: Discovering Systematic Errors with Cross-Modal Embeddings." ICLR 2022.**
https://arxiv.org/abs/2203.14960
**D21. Wang, Liu & Zhang. "Visual Analytics For Machine Learning: A Data Perspective Survey." IEEE TVCG 30(12):7637–7656,
2024.** DOI 10.1109/TVCG.2024.3357065 — 143 papers; data-quality improvement is one of six tasks.

---

## E. Data quality / repair systems; KG quality

**E1. Rekatsinas, Chu, Ilyas & Ré. "HoloClean: Holistic Data Repairs with Probabilistic Inference." PVLDB 10(11), 2017.**
arXiv 1702.00820 (page range/DOI differ across sources: 1190–1201 vs 1190–1203).
**E2. Mahdavi et al. "Raha: A Configuration-Free Error Detection System." SIGMOD 2019, DOI 10.1145/3299869.3324956;
Mahdavi & Abedjan. "Baran: Effective Error Correction via a Unified Context Representation and Transfer Learning."
PVLDB 2020.**
**E3. Schelter et al. "Automating Large-Scale Data Quality Verification" (Deequ). PVLDB 11(12):1781–1794, 2018.**
DOI 10.14778/3229863.3229867.
**E4. "Data Validation for Machine Learning." SysML 2019 (Google, TFX).** https://research.google/pubs/pub47967/
(author list not fully confirmed — see Unverified).
**E5. Paulheim. "Knowledge Graph Refinement: A Survey of Approaches and Evaluation Methods." Semantic Web 8(3):489–508,
2017.** DOI 10.3233/SW-160218.
**E6. Färber, Bartscherer, Menne & Rettinger. "Linked Data Quality of DBpedia, Freebase, OpenCyc, Wikidata, and YAGO."
Semantic Web 9(1):77–129, 2018.** DOI 10.3233/SW-170275.
**E7. Ferranti et al. "Formalizing and Validating Wikidata's Property Constraints using SHACL+SPARQL." Semantic Web
journal, 2024.** https://semantic-web-journal.net/node/3378 ; plus Ferranti et al. ISWC 2025 on repair strategies
for Wikidata constraint violations (https://aic.ai.wu.ac.at/~polleres/publications/ferr-etal-2025ISWC.pdf; title not
recorded from results — check before citing).
Relevance: these handle *cell/tuple/triple* errors with constraints; none treat "two gold annotations of the same
mention disagree because of an annotation convention" as an object of analysis.

---

## F. Provenance, disagreement, KG versioning visualization

**F1. Ragan, Endert, Sanyal & Chen. "Characterizing Provenance in Visualization and Data Analysis: An Organizational
Framework of Provenance Types and Purposes." IEEE TVCG 22(1):31–40, 2016 (VAST 2015), DOI 10.1109/TVCG.2015.2467551.**
**F2. Disagreement visualization:** AMRICA (AMR inter-annotator disagreement viz, GitHub nsaphra/AMRICA);
EffiARA (arXiv 2504.00589) annotator-agreement graphs/heatmaps — tooling, not VA research for single-gold datasets.
**F3. KG evolution:** Wikidated 1.0 (Wikidata revision-history dataset, 2012–2021); TKGEvolViewer (interactive
temporal-KG visualization); Li et al. "Knowledge Graphs in Practice: Characterizing their Users, Challenges, and
Visualization Opportunities" (arXiv 2304.01311; VIS 2023 per my knowledge — venue not re-verified) calls for temporal
KG visual designs. None connect KB revisions to *benchmark gold validity*.

---

## G. Gap analysis (skeptical)

### Already covered (do NOT claim as novel)
1. **Same-string/same-context → different label detection.** Variation n-grams (Dickinson & Meurers 2003) do exactly
   this; Klie et al. 2023 reimplement it with 17 other AED methods. Our "same mention+context, different QID" detector
   is variation-n-gram AED with entity IDs. Renaming it "semantic inconsistency" is terminology, not novelty.
2. **Rule-checking EL gold standards.** EAGLET (Jha et al. 2017) semi-automatically checks NER/EL gold against
   uniform rules with human review; GERBIL handles deprecated URIs.
3. **Convention categories for EL** (metonymy/country-vs-team, demonyms, NIL, granularity, "what to link").
   Ling et al. 2015, van Erp et al. 2016, Rosales-Méndez et al. 2019, Braşoveanu et al. 2018, Bast et al. 2023
   (with explicit guideline rules and metonym/demonym categories), Gritta 2017 (metonymy guidelines).
4. **KB drift breaking EL.** TempEL (model-side), Bast et al. 2023 ("outdated ground truth" on AIDA-CoNLL),
   GERBIL URI matching, Tough Tables changelog (entities removed because they no longer exist in Wikidata).
5. **Auditing AIDA/CoNLL specifically.** Reiss 2020, CrossWeigh 2019, CleanCoNLL 2023 (uses the AIDA links and
   Wikidata), CoNLL# 2024, OntoKG 2026 (claimed). The country-vs-national-team issue is a textbook example.
6. **Separating error from legitimate variation.** Plank 2022 (position), VariErr 2024 (protocol + dataset), EVADE
   2025/26 (LLM version), CrowdTruth, Pavlick & Kwiatkowski.
7. **LLM-based label error detection.** Nahum et al. EMNLP 2025; VariErr/EVADE; GPT-4 beats classical AED on VariErr.
8. **Interactive label auditing/correction VA.** LabelInspect, DataDebugger, Reweighter, Bäuerle 2020, LabelVizier,
   VISTA, VIS 2025 label-correction simulation; data maps (cartography) as a visual diagnostic.
9. **Eliciting conventions from disagreement / concept evolution.** Revolt (CHI 2017) and Structured Labeling
   (CHI 2014) — at labeling time.
10. **EL error visualization.** VEX (2015), ELEVANT (2022) — system-vs-gold, by error category.
11. **Preview/approve/auditable-history editing.** Wrangler, Profiler, provenance frameworks (Ragan 2016).

### What appears genuinely uncovered (after accounting for terminology)
- **No VA/VIS system targets entity-linking or CEA *gold* consistency.** All VIS label-quality systems found
  (LabelInspect, DataDebugger, Reweighter, LabelVizier, VISTA, SemLa) operate on flat class labels for
  classification/segmentation; EL tools (VEX, ELEVANT) treat the gold as correct and visualize *system* errors.
  EAGLET/CleanCoNLL/CoNLL# are one-off curations or rule checkers with minimal UI. I found no VIS/EuroVis/CHI paper
  on table-annotation (CEA) ground-truth auditing at all.
- **Cause attribution across categories within one framework.** Prior work detects "likely error" (AED) or
  separates "error vs variation" (VariErr, NLI only). Nobody (that I found) attributes a disagreement among gold
  entity labels to *convention* (country vs team; historical state vs continuant; coarse vs specific) vs *KB drift*
  (redirect/merge/split between dump dates) vs *augmentation/duplication artefacts* vs *error* vs *contextual
  ambiguity*, using KB structure (Wikidata P31/P279, P361, replaced-by/followed-by, redirect history) as evidence.
  This is the defensible core — but the categories themselves are known; the novelty is the operational
  evidence model + interface, not the taxonomy.
- **Cross-dataset convention comparison** (AIDA vs 2T vs BiodivTab vs MammoTab: do they encode the same mention
  type with different conventions?). van Erp 2016 compares datasets in aggregate; no instance-level cross-dataset
  convention view found.
- **Gold drift auditing over KB versions** (which gold QIDs are now redirects/merged/deleted, and does that create
  apparent inconsistencies?) — only changelog-level handling (2T) and URI-equivalence matching (GERBIL).
- **Scale for STI:** MammoTab gold is auto-derived from Wikipedia hyperlinks (no human adjudication), ~28M linked
  cells; no published audit of its gold quality. This is a real, unclaimed application target.

### Risks / reviewer objections to pre-empt
- "This is AED + a UI" — must show what VA adds over ranked AED lists (cause attribution, convention discovery,
  cross-instance comparison) with a user/expert study, and benchmark detection against Klie et al.'s methods and an
  LLM-ensemble baseline (Nahum et al.).
- "VariErr/EVADE already separate error from variation" — need to argue single-gold, KB-grounded setting where
  re-annotation rounds are infeasible.
- Mammotab "gt" derives from Wikipedia editors' hyperlinks; inconsistencies there are partly *Wikipedia linking
  conventions*, not annotator errors — framing must reflect that.
- OntoKG (2026) and CleanCoNLL show automated KB-typed auditing of AIDA is active; a preprint could appear at any
  time. VIS 2025 had a full "VA for AI" label-quality cluster (VISTA, label-correction simulation).

**Verdict (lit only): Conditional GO.** No direct competitor exists as a VA system for EL/CEA gold inconsistency with
cause attribution, but nearly every component is prior art. The paper must be positioned as a design study / VA
system contribution whose novelty is the KB-grounded evidence model for *why* gold labels disagree, evaluated on
the four datasets, with honest crediting of AED, EAGLET, VariErr, ELEVANT, CleanCoNLL and Revolt.

---

## H. Dataset facts (verified from primary sources where stated)

### MammoTab (2022, "MammoTab 22") — source: paper PDF CEUR Vol-3320 paper3 (read in full text), Zenodo 7014472, GitHub, docs
- **(a) CEA ground truth:** fully automatic from Wikipedia wikitext. Pipeline step iv: a cell is an entity mention
  "only if the entire cell is a link"; step viii: "for each Wikipedia link, the related Wikidata entity is extracted".
  QID lookup via LamAPI (docs: qid-enrichment page: link-target title → QID dictionary `entities_diz_<dump>.json`;
  stats include `entities_not_found`). Redirect handling is **not documented** anywhere I could read.
  CTA = most specific Wikidata class shared by most rows (≥60% for columns ≥5 rows; all rows if <5).
  No human verification of CEA is described.
- **(b) NIL / UNKNOWN:** UNKNOWN = cells "containing multiple links or additional words around the link" — possibly
  mentions but "uncertain", so marked UNKNOWN (paper, step iv). NIL = cells containing Wikipedia **red links**
  (links to non-existent pages) (paper, step x). The docs (nil-detection page) describe NIL detection as "if a
  title/link is not present the mention is NIL", using all titles from the dump (`all_titles.pickle`).
- **(c) Dump/date:** Wikipedia XML dump **enwiki 20220720** (paper footnote 10: dumps.wikimedia.org/enwiki/20220720/).
  Wikidata version is inconsistent across sources: paper says **v. 20220520**, Zenodo says **v. 20220708**, docs say
  **v. 20220511**. 980,254 tables from 21,149,260 pages (2,803,424 tables detected; kept those with ≥3 linked cells in
  a column). Docs example for V2 uses enwiki-20220520 dump names (example only).
- **(d) Source page titles:** YES (2022). Paper Listing 1: one JSON document **per Wikipedia page** with `wiki_id`,
  `title`, and per-table `caption`, `header`, `link` (raw link targets per cell), `text`, `target_col`, `entity` (QIDs),
  `types`, `col_types`, `col_type_perfect`. Zenodo has two zips: `mammotab_dataset.zip` (1.9 GB; presumably these
  JSONs) and `mammotab_dataset_semtab.zip` (1.2 GB, SemTab CSV format). I did not open the zips to confirm a `json/`
  folder name.
- **(e) License:** inconsistent: paper text says **CC BY-SA 4.0**; Zenodo 7014472 record says **CC BY 4.0**;
  pipeline code is **AGPL-3.0** (GitHub unimib-datAI/mammotab; original code at bitbucket.org/disco_unimib/mammotab).
### MammoTab 24 / 25 ("full")
- MammoTab 24 (SemTab 2024): 2,500-table subset (2,000 train / 500 test), Wikidata v. 20240401 (docs).
- MammoTab 25: Zenodo 16562700 (v1, 29 Jul 2025): `mammotab_full.zip` (14.6 GB) + `mammotab25.ttl`; **license on Zenodo:
  GNU AGPL v3.0 only** (unusual for data). Paper: 838,930 tables from >63M English Wikipedia pages (docs say V2 =
  888,372 tables — inconsistent). Adds per-table metadata (column typing, NIL flags, stats), 4 LLM prompt templates,
  "JSON side-cars for contextual information" (Zenodo). Wikipedia dump date and Wikidata version for V2 are **not stated**
  on Zenodo or docs pages I read. Docs announce V3 (2026) with "LLM-based disambiguation, improved NIL handling".
- SemTab 2025 MammoTab track: Round 1 ≈870 tables, 84,907 annotated cells; NIL allowed as answer; format
  `tab_id,row,col,QID`; P/R/F1 scoring.

### Tough Tables (2T) — source: ISWC 2020 PDF (read), Zenodo 7419275, GitHub vcutrona/tough-tables
- **Two construction modes:** (1) CTRL_DBP and some TOUGH_HOMO tables **generated by DBpedia SPARQL queries**
  (entity column + label column randomly from rdfs:label/foaf:name/dbo:alias); gold = the query's URIs.
  (2) Real/web tables (CTRL_WIKI, TOUGH_WEB/MISC/T2D/MISSP) **manually revised and annotated**: Wikipedia hyperlinks
  used as gold ("we trust Wikipedia as a correct source"), with manual rules: pick most relevant link per column
  context, **copy a hyperlink to all repeated values**, manually add missing links (e.g., genre "Dance"→Dance music);
  T2D subset re-annotated on all columns. Wikipedia URL → dbr: by string replacement, else manual lookup, else blank.
  Unresolvable/ambiguous cells left **unannotated** (conservative). 3,292 mentions (42 tables) have no DBpedia entity.
- **Noise:** NOISE1 = real misspelling lists, 10 variants per table (10%→100%); NOISE2 = random character noise.
  Variants are near-duplicates of base tables (shared gold).
- **KG:** DBpedia 2016-10; validated against a private DBpedia replica. **Wikidata version (2T_WD):** converted with
  `to_wikidata.py` using DBpedia `wd-sameas-all-wikis` (2020.08.01), `interlanguage_links_en`, `transitive_redirects_en`;
  later re-targeted to Wikidata 20220521 (v3.0).
- **Known issues:** v2.0/v3.0 changelogs remove CEA entities "no longer in Wikidata"; v1.0 removed duplicates and
  wrong-value rows, fixed headers; README warns gold "may differ in different executions, due to the unsorted results
  of SPARQL queries". License **CC BY 4.0** (Zenodo; component sources keep their own terms).

### BiodivTab — source: OM@ISWC 2022 PDF (read)
- 50 tables = **13 real** tables (BExIS, BEFChina, data.world) + **37 augmented** derivatives.
- **Manual annotation** by the authors against **live Wikidata, September 2021**: candidates via Wikidata search,
  manual selection; when no single choice possible, **all plausible candidates are kept as gold**. Biodiversity
  experts reviewed ~1/3 of annotations → ~1% error rate, then annotation continued without further review. No IAA
  reported (future work: multi-annotator + inter-rater agreement). CTA for taxa uses P105 taxon rank (expert survey).
- **Augmentation** (Table 3): merge/separate columns, add typos, fix typos, "Disambiguate" (replace concepts with more
  accurate ones, e.g. state → river it stands for), abbreviate, alter (drop) columns. → derived tables share/alter gold;
  a direct source of duplicated records with potentially conflicting labels.
- 2022 additions: DBpedia gold derived from Wikidata via Wikipedia links + owl:sameAs, manually verified.
- License: data **CC BY 4.0**, code Apache-2.0 (github.com/fusion-jena/BiodivTab).

### AIDA CoNLL-YAGO — source: Hoffart et al. EMNLP 2011 PDF (read), MPI download page
- Hoffart, Yosef, Bordino, Fürstenau, Pinkal, Spaniol, Taneva, Thater & Weikum. "Robust Disambiguation of Named
  Entities in Text." EMNLP 2011, pp. 782–792. https://aclanthology.org/D11-1072/
- **Process:** all CoNLL-2003 proper-noun mentions in 1,393 Reuters articles hand-annotated with YAGO2 entities;
  "Each mention was disambiguated by two students and resolved by us in case of conflict." Table 1: 34,956 mentions,
  **7,136 mentions with no entity**, **initial annotator disagreement 21.1%**. Raw per-annotator labels not released.
- **KB snapshot:** YAGO2; AIDA system used English Wikipedia **2010-08-17** for features (the paper does not state
  the snapshot as the annotation KB explicitly; YAGO2 itself derives from Wikipedia of that era).
- **Distribution:** aida-yago2-dataset.zip (updated 2013-11-21: Freebase MIDs + Wikipedia IDs added; mapping by
  M. Ciaramita), built locally from original CoNLL-2003 files; TSV with token, mention, YAGO2 name, Wikipedia URL,
  Wikipedia ID, Freebase MID. **License CC BY-SA 3.0** (MPI page).
- **--NME--:** the paper's "mentions with no entity" (out-of-KB) category; the literal `--NME--` marker in the TSV
  is from the README inside the zip, which I could NOT retrieve — treat the exact string as unverified-from-source.

### HF derivative cyanic-selkie/aida-conll-yago-wikidata
- https://huggingface.co/datasets/cyanic-selkie/aida-conll-yago-wikidata — "automatically generated (with a few manual
  corrections)" from **Wikidata and Wikipedia dumps dated March 1, 2023**. Mapping uses **wiki2qid**
  (github.com/cyanic-selkie/wiki2qid), which maps titles/pageids → QIDs from Wikipedia SQL dumps `page`, `page_props`,
  and `redirect` (redirects map to the same QID; pages without Wikidata items get null QID). `qid` null if the entity
  didn't exist in Wikidata; `pageid`/`title` null if not in English Wikipedia. Fields: document_id, text, entities
  [start, end, tag (PER/LOC/ORG/MISC), qid, pageid, title]. Splits: train 946 docs/23,374 entities (18,540 with QID);
  val 216/5,912 (4,791); test 231/5,608 (4,481). License CC BY-SA 3.0. Card is inconsistent about byte vs code-point
  offsets. Implication: original 2010 Wikipedia titles resolved via a **2023** redirect table → silent drift
  (merged/renamed pages) is baked into the QIDs, undocumented.

---

## I. Unverified / partially verified
- LabelInspect full author list (only "Liu et al." and TVCG 25(1) 2019 abstract page confirmed).
- "Data Validation for Machine Learning" (SysML 2019) — Google page confirmed, author list as returned omitted Breck;
  do not cite authors until checked.
- Slice Finder author list (4 vs 5 authors across sources).
- HoloClean exact page range/DOI (two variants).
- OntoKG's specific AIDA-YAGO/CleanCoNLL audit findings (only from AI-generated alphaxiv summaries).
- EAGLET's exact rule/error-type list ("8 error types" from a 2025 Scientific Data paper's description).
- Claim that "~48.6% of CoNLL test errors are metonymy" — seen only in a search summary; the attributed paper
  (Ayoola et al. 2022, arXiv 2207.04106) does not contain "metonym" in its text. Do not use.
- "Knowledge Graphs in Practice" (Li et al.) venue (VIS 2023) — from memory, not re-verified.
- Ferranti et al. ISWC 2025 exact title.
- SemTab 2024 report statement on redirects/sameAs giving multiple valid gold answers (snippet only).
- `--NME--` literal string (README not retrieved).
