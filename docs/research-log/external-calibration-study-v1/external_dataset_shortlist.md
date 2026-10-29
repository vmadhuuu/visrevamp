# External calibration corpus shortlist

Status: supporting provenance record, updated 2026-08-16. The R2 archive was downloaded to `/private/tmp` for the authorized no-call format audit and was not added to the repository. No predictions or model/API calls were generated. The canonical R2 experiment is frozen in `wikidatatables2024_r2_experiment_contract.md`.

## Independence and provenance audit

Repository evidence was treated conservatively: presence in the repository, use in documentation, or use while developing prompts, retrieval, risk rules, or the interface is enough to mark a corpus as potentially contaminated. Absence from the repository is not proof that a model provider has never seen a benchmark.

| Corpus | Evidence of prior VisRevamp use | Development roles observed | Eligibility as untouched external test |
|---|---|---|---|
| Synthetic fixtures | Checked-in fixtures, tests, and UI examples | Interface, transactional workflow, heuristics, tests | Rejected: artificial and development-used |
| BioDivTab 2021, Wikidata and DBpedia variants | Checked-in data/manifests and documented ingestion/annotation workflows | Interface, prompt, candidate/retrieval, pipeline, manual inspection, benchmark development | Rejected: development-used |
| Tough Tables R2, Wikidata and DBpedia variants | Checked-in data/manifests and documented ingestion/annotation workflows | Interface, prompt, candidate/retrieval, pipeline, manual inspection, benchmark development | Rejected: development-used |
| MAmmoTab25 / SemTab 2025 | Frozen manifests, prompts, candidate artifacts, targeted/random/verifier outputs, token logs, and acceptance analysis | Prompt, grouping/ranking, risk-region design, annotation experiment, manual inspection, evaluation | Rejected: labels influenced design; explicitly exploratory |
| T2Dv2 | No repository reference found in the audit | None found | Candidate, subject to a pre-execution contamination attestation |
| WikidataTables 2024 | No repository reference found in the audit | None found | Candidate, subject to license and model-contamination gates |
| tBiomed | No repository reference found in the audit | None found | Candidate, but version/count ambiguity must be resolved |
| S2abEL | No repository reference found in the audit | None found | Scientifically independent, but task/knowledge-base incompatible |

The audit covered interface development, heuristic and prompt development, risk-region construction, annotation experiments, manual inspection, and evaluation. The repository does not prove that every checked-in corpus received paid calls; the eligibility decision does not depend on that distinction.

### Repository evidence inspected

The provenance decision is grounded in the checked-in dataset manifests and documentation plus these frozen MAmmoTab25 artifacts:

- `backend/data/mammotab25/benchmark/semtab-2025-round-1/manifest.json` and its table, target, group, membership, and CEA ground-truth files;
- `backend/data/mammotab25/external_baselines/adfr_grasp_published/manifest.json` and frozen GRASP predictions;
- `backend/data/mammotab25/analysis/grasp-agentic-repair-pilot-v1/` repair requests, targeted/random/verifier raw outputs, joined evaluation, execution reports, and cost records;
- `backend/data/mammotab25/analysis/grasp-acceptance-policy-v1/` canonical table, provenance, validation, policy summaries, report, and retrospective frontier;
- `backend/data/mammotab25/analysis/grasp-verification-risk-v1/`, `cross-table-v1/`, and `small-attention-v1/` risk, component, pattern, and decision artifacts;
- the MAmmoTab workspace adapter/panel and repository documentation that expose the corpus during interface development;
- the checked-in BioDivTab and Tough Tables Wikidata/DBpedia datasets, manifests, fixtures, tests, and documented ingestion/annotation paths.

The acceptance-policy provenance confirms `target_id` as the stable frozen join key, no GRASP confidence, uncalibrated self-reported repair/verifier confidence, stored candidate rank/retrieval/semantic evidence, and stored token/cost metadata. Those observations define the proposed external runtime contract; no MAmmoTab outcome or threshold is transferred as a deployable predictor.

## Candidate comparison

### 1. T2Dv2 — fallback outside the active R2 contract

- **Version and source:** T2Dv2, the second Web Data Commons table-to-knowledge-base gold standard, published at the [authoritative Web Data Commons page](https://webdatacommons.org/webtables/goldstandardV2.html).
- **Publication:** Ritze and Bizer, *Matching Web Tables to DBpedia — A Feature Utility Study*, EDBT 2017 ([paper](https://openproceedings.org/2017/conf/edbt/paper-148.pdf)).
- **License:** The correspondence files are offered under Apache License 2.0. The underlying web tables remain subject to Common Crawl/Web Data Commons terms; both notices must be retained.
- **Scale:** 779 manually classified web tables in total; 237 tables have DBpedia instance correspondences. The release reports 25,119 row-to-instance, 618 property, and 237 class correspondences.
- **Knowledge graph and tasks:** DBpedia 2014; row/entity matching plus class and property correspondences. For the calibration study, each annotated row-to-instance correspondence becomes one entity target anchored to its key cell. This is equivalent to CEA only for the designated key column, not arbitrary multi-column CEA.
- **Label and context format:** Entity files contain a DBpedia URI, key value, and row index. Table JSON supplies rows and available surrounding-page metadata. A stable study identifier can be derived from the release file name plus row and key-column indices.
- **Source/component metadata:** Original web-table files and surrounding metadata support document/source grouping; normalized headers and cell text support duplicate/template detection.
- **Original system predictions:** No frozen GRASP predictions were found. A future execution would have to freeze a base annotator before labels are revealed.
- **Existing GRASP compatibility:** The frozen MAmmoTab adapter cannot be run unchanged. The generic VisRevamp repair request and whitelist schema can represent DBpedia entities, but a label-blind ingestion/base-prediction adapter and a frozen DBpedia candidate index are required. This is preprocessing/configuration work, not a new annotation task.
- **Candidate retrieval:** Prefer a versioned DBpedia 2014 label/alias/type index matching the gold snapshot. Do not silently map labels to current Wikidata: temporal drift and incomplete `owl:sameAs` links could corrupt the outcome definition.
- **Preprocessing effort:** Moderate: parse table JSON/correspondences, define the key-cell target, normalize DBpedia URIs, construct component metadata, and validate a label-blind candidate snapshot.
- **Contamination/overlap risk:** No VisRevamp use was found. It is an older public benchmark, so model-training exposure is possible. Web-source overlap with other benchmarks must be measured using label-free URLs and table fingerprints.
- **Decision:** **Fallback for a separately contracted external study.** It offers strong repository-level independence, manual real-web labels, stable identifiers, and a clear research license, but it is not the corpus selected by the active WikidataTables R2 contract.

### 2. WikidataTables 2024 R2 — active contracted corpus, conditional execution

- **Version and source:** WikidataTables 2024 R1 and R2, [Zenodo record 14207232](https://zenodo.org/records/14207232), DOI `10.5281/zenodo.14207232`, published 2024-11-22.
- **Publication:** SemTab 2024 challenge report ([official proceedings paper](https://sem-tab-challenge.github.io/2024/semtab2024-proceedings/paper0.pdf)).
- **License:** The Zenodo record directs users to Wikidata and does not state an unambiguous package-wide redistribution license. The frozen operational policy permits cited internal academic analysis but not redistribution of raw tables or reconstructable derivatives. Wikidata-only candidate data are [CC0](https://www.wikidata.org/wiki/Wikidata:Licensing).
- **Scale:** Archive inspection verifies 78,745 R2 tables and exactly 1,237,548 unique R2 CEA targets. Label-blind comparison against 30,000 R1 Test and 500 R1 Valid tables found 45 exact and nine near pairs; the 51 linked R2 tables are excluded before sampling.
- **Knowledge graph and tasks:** Wikidata; CEA, CTA, and CPA. The study uses only the existing frozen CEA scope.
- **Label and context format:** `DataSets/Test/targets/cea_targets.csv` contains headerless table/row/column coordinates; the header-counting row is one-based for data (`internal_row = external_row - 1`) and the column is zero-based. `gt/cea_gt.csv` adds one canonical Wikidata URI and reconciles one-to-one with all 1,237,548 coordinates.
- **Source/component metadata:** Tables are generated through an enhanced SPARQL process. Generator/template signatures, normalized headers, and surface/entity-text overlap can define components; web-document provenance is not expected.
- **Original system predictions:** No frozen GRASP outputs were found.
- **Existing GRASP compatibility:** Task and Wikidata identifiers closely match the MAmmoTab pathway, but the current adapter and run manifest are MAmmoTab-specific. A label-blind SemTab ingestion adapter/configuration and candidate snapshot are still required.
- **Candidate retrieval:** Frozen design `visrevamp-wd20240320-lexical-v1` over the organizer-recommended March 20, 2024 truthy Wikidata dump v5; deterministic local label/alias FTS retrieval, no embeddings/live API, and no gold-derived injection. The 39 GB source/index remains to be materialized and hashed.
- **Preprocessing effort:** Low to moderate. The 43.5 MB public archive was inspected only in `/private/tmp`; its exact target format and counts are now verified. A frozen candidate snapshot remains the material preprocessing dependency.
- **Contamination/overlap risk:** No VisRevamp use was found. The corpus is generated rather than naturally sampled and was public before the frozen GRASP/MAmmoTab work, creating possible benchmark/model exposure and recurring-template dependence.
- **Decision:** **Active corpus under a conditional execution gate.** Counts, mapping, components, R1/MAmmoTab overlap checks, all 14 oversized-bucket dispositions, ordinary-process label isolation, and internal-use policy are complete. Pilot submission remains blocked by the unmaterialized candidate index/exact payload and account-visible price verification.

### 3. tBiomed — reserve candidate

- **Version and source:** tBiomed v1.0, [Zenodo record 10283103](https://zenodo.org/records/10283103), with a later record at [Zenodo 10996334](https://zenodo.org/records/10996334).
- **Publication:** KG2Tables/tBiomed description ([open-access paper](https://openaccess.city.ac.uk/id/eprint/34826/1/KG2Tables_TGDK_2025.pdf)).
- **License:** CC BY 4.0 on the v1.0 Zenodo record.
- **Scale:** The v1.0 record describes 26,778 entity and horizontal-relation tables, with a 20% validation fold carrying ground truth. Published sources disagree on version-specific counts: the later paper reports 16,211 tables and 556,397 CEA annotations, while challenge sources use other train/test totals. Counts cannot be frozen until the exact release is reconciled.
- **Knowledge graph and tasks:** Wikidata; CEA, CTA, CPA, table description, and relation annotation. Only CEA is in scope.
- **Label and context format:** Generated tables with target/gold files; exact version-specific identifier fields require metadata inspection.
- **Source/component metadata:** KG2Tables generator configuration, query/template, entity domain, headers, and normalized table content should define components.
- **Original system predictions:** None found.
- **Existing GRASP compatibility:** Semantic identifiers and CEA task are compatible, but a release-specific adapter is required.
- **Candidate retrieval:** Frozen Wikidata snapshot; no gold-conditioned candidate construction.
- **Preprocessing effort:** Moderate because release versions, folds, counts, and test-label availability conflict.
- **Contamination/overlap risk:** Generated/template-heavy and publicly available before current model work. Later test ground truth may be unavailable, making final evaluation impossible.
- **Decision:** Reserve only. Resolve version, accessible labels, and component metadata before considering it over the fallback.

### 4. S2abEL — rejected for this study

- **Version and source:** S2abEL release ([official repository](https://github.com/allenai/S2abEL)).
- **Publication:** EMNLP 2023, *S2abEL: A Dataset for Entity Linking from Scientific Tables* ([paper](https://aclanthology.org/2023.emnlp-main.186.pdf)).
- **License:** Apache License 2.0.
- **Scale:** 732 machine-learning paper tables, 8,429 entity-disambiguation cells, 52,257 cell type annotations, and 9,565 source annotations.
- **Knowledge graph and tasks:** Papers with Code entities, including out-of-KB cases; entity linking, typing, and source attribution.
- **Label and context format:** Cell/table annotations plus captions and paper context; stable release identifiers are available.
- **Source/component metadata:** Paper/document identity provides strong component boundaries.
- **Original system predictions:** Benchmark baselines exist, but no VisRevamp/GRASP predictions were found.
- **Existing GRASP compatibility:** No. The entity universe and candidate evidence are specialized to machine-learning artifacts, not Wikidata/DBpedia. A defensible mapping is incomplete and would change the annotation task.
- **Candidate retrieval and preprocessing:** Requires a new Papers with Code index and task-specific prompting; high effort and outside the frozen scope.
- **Contamination/overlap risk:** Scientifically independent of VisRevamp, though public-model exposure remains possible.
- **Decision:** Rejected. Its independence does not compensate for changing the knowledge graph, candidate system, and task semantics.

## Screened but not shortlisted

TURL/WikiTable corpora were screened out because the [official repository](https://github.com/sunlab-osu/TURL) reports that the original hosted data link is no longer available and its processed entity-linking evaluation excludes cases whose gold entity is absent from the candidate set. That conditioning would bias abstention, retrieval-failure, and damage estimates.

## Recommendation and execution gates

Use **WikidataTables 2024 R2** for the active 18,500-target experiment defined by `wikidatatables2024_r2_experiment_contract.md`. T2Dv2 remains a fallback only for a separately versioned study if R2 fails an execution gate; switching corpora is not the same confirmatory run. BioDivTab, Tough Tables, MAmmoTab25, and synthetic data may be used only for software dry runs with no confirmatory claims.

Before any paid execution, R2 must pass all of these gates:

1. License and source notices are archived in the immutable manifest.
2. The completed metadata/format audit remains hash-reproducible: 78,745 tables, 1,237,548 unique CEA targets, and the table/row/column coordinate transform.
3. At least 18,500 eligible CEA targets can be allocated component-disjointly to the frozen pilot/development/calibration/final-test partitions.
4. A label-blind, snapshot-faithful Wikidata candidate source and GPT-5.6 Luna initial annotator are frozen without gold candidate injection.
5. Exact and near-duplicate links to R1 and MAmmoTab25 are component-linked or excluded before splitting.
6. The 1,000 targeted and 1,000 evaluation-only random Terra allocations remain equal, label-blind, and disjoint.

If any gate fails, do not tune around it. Move to the conditional fallback or report that no defensible untouched corpus is currently available.
