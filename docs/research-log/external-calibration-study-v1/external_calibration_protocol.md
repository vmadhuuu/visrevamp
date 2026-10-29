# Prospective external calibration protocol

Protocol version: `external-calibration-v2`  
Design date: 2026-08-16  
Status: supporting methods document; not executed

The [WikidataTables 2024 R2 experiment contract](wikidatatables2024_r2_experiment_contract.md) is the sole authority for the active experiment’s corpus, models, sample, arm sizes, call budget, metrics, and scope. This document supplies supporting statistical and leakage procedures and cannot expand that contract.

## Purpose

The frozen research claim is that VisRevamp allocates limited human attention and expensive AI computation to annotations where repair has the greatest expected value. The active R2 experiment directly tests the AI-allocation part by comparing 1,000 label-blind risk-targeted Terra repairs with 1,000 simple-random Terra repairs under equal compute. The random arm is evaluation-only. Human-attention effectiveness requires a later human study.

The prospective questions are:

1. Does risk targeting repair more errors or achieve greater net error reduction than simple random allocation at the same Terra budget?
2. What repair, damage, wrong-to-wrong, and correct-to-correct outcomes occur in each arm?
3. Can runtime-only features estimate repair and damage well enough to justify later counterfactual previews?

The study makes no prior claim that targeting or calibration will succeed.

## Unit and outcome taxonomy

The unit is one eligible CEA target, identified by `dataset_version/table_id/row_index/column_index/CEA`. Let `O` be the frozen Luna prediction, `P` the Terra result, and `Y` the official label set. Labels enter only after all label-free artifacts and actions are frozen.

| Outcome | Condition |
|---|---|
| Repair | `O` incorrect and accepted `P` correct |
| Damage | `O` correct and accepted `P` incorrect |
| Wrong-to-wrong | `O` incorrect and accepted `P` different but incorrect |
| Correct-to-correct | `O` correct and accepted `P` different but correct |
| Preserved error | Terra retains, abstains, or fails and `O` is incorrect |
| Preserved correct | Terra retains, abstains, or fails and `O` is correct |

The primary rule accepts a valid non-abstaining Terra change and otherwise preserves Luna. `predict_nil` is a proposal only if the R2 gold format supports NIL; otherwise the frozen schema must forbid it.

## Label-blind components and splits

Build union-find components before outcome access from source/generator identifiers when available, exact normalized table hashes, header/cell MinHash, schema signatures, target-surface overlap, recurring templates, and cross-links to R1 or MAmmoTab25. Never use gold QIDs, correctness, or outcome balance. Components remain indivisible.

Use PCG64 seed `20260917` and target 10% pilot, 30% development, 30% calibration, and 30% final test: 1,850/5,550/5,550/5,550 targets. Assign whole components using only label-blind balance fields. The 1,000 targeted and 1,000 random Terra calls are apportioned 100/300/300/300 per arm across those partitions, subject only to preregistered indivisible-component deviations and exact equality between arms.

The final-test labels remain encrypted or under an independent steward until the adapter, candidates, Luna predictions, risk features, target list, both arm lists, Terra outputs, primary actions, calibration specification, metrics, and analysis code are hashed.

## Frozen annotation and allocation

- GPT-5.6 Luna is the initial annotator for every one of the 18,500 sampled targets.
- The frozen VisRevamp label-blind risk method selects 1,000 Terra repair targets.
- A disjoint simple-random sample of 1,000 eligible targets receives identical Terra repair treatment as an evaluation-only baseline.
- Both arms use the same prompt, model snapshot, parameters, schema, candidate evidence, retry rule, and accounting.
- The verifier receives zero calls and is not a primary baseline or feature. It is eligible only for a separately approved later ablation.

Only one identical retry for a transport or schema failure is permitted. Semantic dissatisfaction does not trigger a retry. Failures and abstentions remain explicit and charged at realized cost.

## Runtime-only features

`runtime_feature_contract.json` is normative. Included predictors must exist before official labels are available and must have a source artifact. Official labels, correctness, outcomes, gold candidate rank, retrospective frontier membership, and final-test-selected features or thresholds are forbidden.

The primary feature set may use frozen candidate scores/margins, whitelist membership, candidate-set size, table/context completeness, component recurrence summaries, risk/quarantine reasons, Terra structured action, Terra self-reported confidence as an explicitly uncalibrated signal, and call metadata. Raw identifiers and entity URIs are trace fields, not learned high-cardinality predictors. Missingness remains explicit.

Verifier fields are schema-compatibility placeholders with `primary_model_use: false`; they cannot enter primary fitting, targeting, acceptance, or reporting.

## Calibration analysis

If event counts permit, fit an L2-regularized multinomial logistic model for repair/damage/wrong-to-wrong/correct-to-correct on development components, choose regularization by grouped development cross-validation, and apply Platt-style calibration on calibration components. Use a separate binary damage calibration as a safety audit. Isotonic calibration is only a sensitivity analysis when at least 200 events exist in every calibrated class.

With only 2,000 repair calls, rare-damage calibration is expected to be underpowered. Fewer than 50 damage events in calibration or final test triggers an explicit underpowered result; it does not authorize more calls, threshold relaxation, or final-test redesign.

## Baselines and metrics

The primary baseline is the equal-call simple-random Terra arm. Preserve-all and Luna-only are descriptive zero-additional-Terra anchors. Risk targeting without a learned acceptance model may be reported as the actual primary rule. Complete-verifier and agreement baselines are excluded.

Primary metrics are errors repaired, correct annotations damaged, net error reduction, repair precision, cost per net correction, and targeted-minus-random improvement under equal compute. Report component-bootstrap uncertainty, all denominators, failures/abstentions, calls, tokens, and dollars. Cost per net correction is undefined when net improvement is nonpositive.

Probability-quality metrics are exploratory unless event gates pass: multiclass/classwise Brier score, log loss, fixed-bin ECE, repair/damage calibration slope and intercept, reliability diagrams, and damage AUPRC against prevalence. Use 2,000 component-bootstrap replicates with seed `20260923`.

## Success and failure interpretation

Targeting support requires a positive targeted-minus-random difference in net error reduction under exactly equal Terra calls, accompanied by repairs, damages, precision, and uncertainty. Strong confirmatory support requires the component-bootstrap lower 95% bound to exceed zero. A positive point estimate alone is suggestive, not conclusive.

Report failure or inconclusiveness if targeting does not beat random, damage erases repair benefit, costs differ materially despite the equal-call rule, components are too few, calibration event gates fail, probabilities are unstable across components, dataset/KG reconciliation changes the task, leakage controls fail, or the approved cost stop cannot be honored. Negative results are scientifically informative.

## Cost and scope

The current no-call estimate is $11.3324 expected and $25.8703 upper for local lexical candidate retrieval, 1,542 independent-target Luna Batch requests, and the two Terra arms. The frozen candidate design uses no embedding or retrieval API; local storage/indexing remains unpriced. The 1,850-target Luna pilot alone is $0.5681 expected and $0.7089 upper using public Batch pricing. See the canonical contract for line items and current-price assumptions.

This protocol authorizes no calls or execution. Propagation heuristics, additional repair models, full-corpus Terra execution, the verifier in the primary experiment, simulator work, boundary teaching, and interface/application changes are out of scope.
