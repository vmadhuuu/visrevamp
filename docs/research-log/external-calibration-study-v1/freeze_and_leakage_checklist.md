# External calibration freeze and leakage checklist

Protocol: `wikidatatables2024-r2-experiment-v1`  
Status: blank pre-execution checklist; completing it does not authorize spending.

The freeze officer must mark every required item, record evidence in `split_manifest_template.json`, and sign before final-test labels are unlocked. The canonical authority is `wikidatatables2024_r2_experiment_contract.md`. A failed item stops the run; it is not waived silently.

## A. Corpus, license, and contamination

- [ ] Exact corpus version, authoritative URL, release date, DOI, and file hashes are recorded.
- [ ] Dataset packaging license and underlying table/knowledge-graph terms permit the planned research use.
- [ ] Published table and target counts have been reproduced using metadata only.
- [ ] BioDivTab, Tough Tables, MAmmoTab25, and synthetic fixtures are excluded from confirmatory splits.
- [ ] Repository search and team attestation found no prior inspection/use of the selected external components, or every exposed component is listed and excluded.
- [ ] Public-model benchmark exposure is documented as an unresolved limitation, not claimed absent without evidence.
- [ ] Knowledge-graph snapshot and URI-equivalence policy are frozen; no current-KG mapping silently replaces snapshot labels.
- [ ] The selected task is CEA or the predeclared equivalent key-cell entity link; no new task has been introduced.

## B. Identifiers and component-disjoint splitting

- [ ] Every target has a unique `dataset_version/table_id/row/column/task` identifier.
- [ ] An independent steward produced and hashed a coordinate-only target manifest; the policy/model team cannot access the corresponding gold URI field.
- [ ] Duplicate, missing, malformed, and excluded target counts are recorded.
- [ ] Component construction used only raw/source metadata and no gold entity or correctness.
- [ ] Exact fingerprints, near-duplicate similarities, source groups, and template groups are archived.
- [ ] Connected components are indivisible and have stable SHA-256 identifiers.
- [ ] No source, table, duplicate, near-duplicate, or recurring-template edge crosses a split.
- [ ] Split assignment used PCG64 seed `20260917` and only the declared label-blind balance variables.
- [ ] Pilot/development/calibration/final proportions and deviations are recorded.
- [ ] Development, calibration, and final test each contain at least 30 effective components.
- [ ] Component, table, and target assignment artifacts are hashed.

## C. Label custody

- [ ] Pilot labels are inaccessible until pilot predictions and parser outputs are hashed.
- [ ] Pilot records are excluded from training, calibration, threshold selection, and confirmatory reporting.
- [ ] Development labels become available only after the pilot feasibility gate.
- [ ] Calibration labels become available only after model structure and feature transformations are frozen.
- [ ] Final-test labels are encrypted or held by an independent steward.
- [ ] Policy/model processes have no filesystem, database, API, or environment access to final-test labels.
- [ ] Label filenames, row order, counts, or missingness cannot leak outcomes into runtime features.
- [ ] Every label access is logged and hashed.
- [ ] Final-test unlock requires freeze-officer signature and timestamp.

## D. Base predictions and candidate evidence

- [ ] GPT-5.6 Luna snapshot, prompt, schema, parameters, grouping/dedup mapping, and 18,500-target scope are frozen.
- [ ] A traceable Luna prediction exists for all 18,500 targets and is hashed before repair allocation.
- [ ] Candidate knowledge-graph snapshot, index, retrieval query, top-k, and ranker are frozen.
- [ ] Candidate generation does not inject the official label or filter to targets whose gold is retrievable.
- [ ] Empty, all-wrong, and missing candidate lists remain in the study.
- [ ] Candidate score definitions and scales are documented; unavailable scores stay missing.
- [ ] Candidate artifact and candidate-request mapping are hashed.
- [ ] Any base-annotation or retrieval dollar cost has been dry-run estimated and deducted from the same study ceiling.

## E. Equal-budget Terra repair arms

- [ ] GPT-5.6 Terra's immutable returned identifier is recorded for the primary repair model.
- [ ] The common Terra prompt, schema, system instructions, reasoning effort, temperature, token limits, candidates, and retry rule are hashed.
- [ ] Runtime prompts contain no official labels, correctness flags, or gold-conditioned evidence.
- [ ] The frozen label-blind risk method selected exactly 1,000 targeted IDs before outcomes were known.
- [ ] The evaluation-only baseline selected exactly 1,000 disjoint IDs by simple random sampling from the same eligible corpus.
- [ ] Targeted and random quotas are 100/300/300/300 per pilot/development/calibration/final partition, or a label-blind component-deviation record explains an equal-arm adjustment.
- [ ] Equal-call and deterministic dollar-truncation rules are frozen; the random arm is marked evaluation-only and absent from deployment artifacts.
- [ ] The primary verifier budget is exactly zero; no verifier output or agreement feature enters the primary experiment.
- [ ] Only one identical retry for transport/schema failure is permitted.
- [ ] Call failures, abstentions, and missing usage remain explicit records.
- [ ] The $0.5681 pilot expected, $0.7089 pilot upper, provisional $45 stop, and $300 hard stop are reconciled against account-visible prices immediately before execution; the ceiling is not spending authorization.
- [ ] The exact candidate-bearing Luna payload is frozen before Luna; exact targeted/random Terra IDs are frozen at a separate pre-Terra gate after label-blind Luna output and risk scoring.
- [ ] A no-call dry run confirms projected spend remains below the approved stop.
- [x] Label-blind R1 comparison is complete; all 51 linked R2 tables/components are excluded and no linked target is sampled.
- [x] All 14 oversized padding-only buckets have deterministic component/split dispositions; zero informative oversized buckets remain unresolved.
- [x] Runtime preparation rejects visible gold directories; the six-file gold vault is unreadable to the ordinary process.
- [ ] The March 20, 2024 source file, lexical index, per-entity records, and pilot candidate projection have reproducible local hashes.

## F. Runtime feature boundary

- [ ] `runtime_feature_contract.json` is hashed and every included field has a source artifact.
- [ ] Raw identifiers and text are trace/call inputs unless expressly allowed; no new embedding model is introduced.
- [ ] Imputation and normalization are fitted on development only, with missing indicators.
- [ ] Historical MAmmoTab risk scores or label-influenced thresholds are not imported.
- [ ] Any externally trained risk score is cross-fitted in development and frozen before calibration/test application.
- [ ] Official labels, original/proposal correctness, outcomes, gold candidate rank, and retrospective frontier membership are absent from runtime tables.
- [ ] No feature or threshold was added after inspecting final-test outcomes.
- [ ] Runtime feature table is hashed before final-test unlock.

## G. Calibration and policies

- [ ] Multinomial model, regularization grid, grouped development CV, and tie-break rule match the protocol.
- [ ] Platt calibration, damage audit, original-error model, and isotonic event gate match the protocol.
- [ ] Component bootstrap uses 2,000 replicates and seed `20260923`.
- [ ] Fewer than 50 calibration or final-test damage events triggers the declared underpowered outcome without adding calls.
- [ ] The equal-call simple-random Terra arm is the primary baseline; Luna-only and preserve-all are descriptive anchors.
- [ ] Complete-verifier, agreement, additional-model, and campaign-policy baselines are absent from the primary experiment.
- [ ] The primary acceptance rule—accept a valid non-abstaining Terra change; otherwise preserve Luna—is frozen.
- [ ] Thresholds use development/calibration components only.
- [ ] If calibration is underpowered, it is reported rather than repaired through threshold relaxation.
- [ ] Label-free targeted/random actions and stopping points are hashed before final-test unlock.

## H. Statistical analysis and reporting

- [ ] Probability and decision metrics, formulas, denominators, and undefined-value behavior are frozen.
- [ ] The component, not annotation, is the bootstrap/resampling unit.
- [ ] Targeted/random comparisons use equal call and dollar budgets and the same zero-human-intervention budget.
- [ ] The calibration and final-test damage-event counts are checked; failure of the 50-event criterion is labeled underpowered.
- [ ] Predicted trusted coverage follows the operational definition; preservation alone is not trusted.
- [ ] Runtime estimates and retrospective observed outcomes are stored and labeled separately.
- [ ] The empirical benefit–damage frontier is labeled retrospective.
- [ ] The six primary metrics and targeted-versus-random estimand remain unchanged after unlock.
- [ ] Failure and inconclusive results are reported without post-test policy redesign.
- [ ] The analysis is run once; any correction or alternative is versioned and labeled exploratory.

## I. Artifact freeze and signoff

- [ ] Source commit and dirty-worktree patch are archived.
- [ ] Dependency/environment lock hash is recorded.
- [ ] Dataset, component, split, prompt, schema, candidate, output, feature, model, calibration, policy, and analysis hashes are present in the manifest.
- [ ] Immutable copies are write-protected or stored in a content-addressed location.
- [ ] A second reviewer reproduced the manifest hashes and confirmed that final-test labels remain locked.
- [ ] Freeze deviations are empty or explicitly documented as requiring a new preregistration.

Freeze officer: ____________________  
Independent label steward: ____________________  
Second reviewer: ____________________  
Freeze timestamp (UTC): ____________________  
Manifest SHA-256: ____________________  
Decision: [ ] authorize label-free execution  [ ] authorize final-test unlock  [ ] stop

## Prohibited actions reaffirmed

- [ ] No model, embedding, retrieval, or verification calls occurred during protocol design.
- [ ] No corpus was bulk-downloaded during protocol design.
- [ ] No held-out label was loaded into a repair model or runtime feature.
- [ ] No interface, backend application, propagation logic, boundary teaching, or simulator implementation was changed.
- [ ] No additional repair model, full-corpus Terra run, or primary verifier call was introduced.
