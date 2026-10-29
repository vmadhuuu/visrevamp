# WikidataTables 2024 R2 experiment contract

Contract version: `wikidatatables2024-r2-experiment-v1`  
Freeze date: 2026-08-16  
Status: prospective design only; not executed  
Authority: this file is the canonical source for the WikidataTables 2024 R2 experiment. If another external-study document differs, this contract controls.

Archive audit addendum (2026-08-16): the public archive was inspected in `/private/tmp`, not added to the repository. It contains 78,745 tables and exactly 1,237,548 unique CEA targets. The physical coordinate order is `table,row,column`; row counts the CSV header as 0 and column is zero-based, so the internal transform is `row - 1`. Target and gold coordinates reconcile one-to-one. Target SHA-256: `85e9f33ce912aaa03766a4630f7e69ac39a97639323fb489b7cb5026ab7e476d`.

Pre-call unblock addendum (2026-08-16): internal academic analysis is permitted under the conservative use policy in `../cross-dataset-transfer-v1/r2-unblock/licensing_and_redistribution.md`; redistribution of raw tables or reconstructable table-context derivatives is not cleared. Label-blind comparison with all 30,500 R1 Test/Valid tables found 45 exact and nine near pairs, involving 51 R2 tables and 53 R1 tables. Their components are excluded before sampling. The 14 oversized similarity buckets are non-informative padding-sentinel bands and are deterministically discarded; zero informative oversized buckets remain unresolved. Runtime roots now fail closed if gold directories are visible, while all six gold-vault files are unreadable to the ordinary process. These resolutions do not authorize a call.

## 1. Frozen research claim

> VisRevamp allocates limited human attention and expensive AI computation to annotations where repair has the greatest expected value.

This experiment directly tests the expensive-AI allocation part of the claim by comparing VisRevamp risk targeting with simple random allocation under equal Terra compute. It does not manipulate or evaluate a human-review intervention, so it cannot by itself establish the human-attention part of the claim.

## 2. Primary experiment

| Element | Frozen decision |
|---|---|
| Corpus | WikidataTables 2024 R2, CEA only |
| Sample | 18,500 eligible CEA targets selected without official labels |
| Initial annotation | GPT-5.6 Luna produces the initial prediction for every sampled target |
| Targeting | The frozen, label-blind VisRevamp risk-selection method selects a limited repair subset |
| Targeted repair arm | GPT-5.6 Terra repairs 1,000 risk-selected targets |
| Evaluation-only random arm | GPT-5.6 Terra repairs 1,000 targets sampled simply and without replacement from the same label-blind eligibility frame |
| Compute equality | Exactly 1,000 planned Terra calls per arm, the same retry rule, prompt, schema, parameters, candidate evidence, and dollar-accounting rule |
| Primary acceptance rule | Accept a valid non-abstaining Terra change; preserve the Luna prediction for retain, abstention, or terminal call failure |
| Verifier | Excluded from the primary experiment; optional later ablation only |
| Official labels | Evaluator-only, joined after all predictions, risk scores, arm assignments, calls, and primary actions are frozen |

The two repair arms must be disjoint. Freeze the 1,000 risk-selected target IDs first, then draw the random arm uniformly without replacement from the same eligible corpus after removing those IDs solely to prevent duplicate calls. The random arm is an evaluation control and must not appear as a deployed VisRevamp action or interface feature.

The initial Luna inference may use the frozen request grouping/deduplication machinery to amortize calls. Every one of the 18,500 targets must still receive a traceable Luna prediction. Grouping may not add a propagation rule, change risk eligibility, or use labels. If the R2 adapter cannot demonstrate target-complete traceability, use the no-dedup upper request plan.

## 3. Research workflow versus evaluation-only controls

### Research workflow

1. Construct the label-free R2 target manifest and component-disjoint splits.
2. Generate and freeze Luna initial annotations for all 18,500 targets.
3. Generate and freeze candidate evidence and runtime features without labels.
4. Apply the frozen VisRevamp risk-selection method.
5. Allocate 1,000 Terra calls to the highest-priority eligible targets under the frozen rule.
6. Freeze Terra outputs and primary accept/preserve actions.
7. Only then permit the evaluator to join official labels and calculate outcomes.

### Evaluation-only baseline

The evaluator creates a disjoint, simple-random 1,000-target control from the same eligible corpus and gives it the identical Terra repair treatment. This arm exists only to estimate the equal-compute targeting contrast. It is not a deployed policy, user-facing workflow, recommendation, or interface control.

Preserve-all and the frozen Luna initial predictions are zero-additional-Terra descriptive anchors. They do not replace the equal-budget random primary baseline. No verifier, second repair model, or additional acceptance policy is part of the primary comparison.

## 4. Component-disjoint partitions and call quotas

Construct components without gold labels from source/generator metadata when present, exact normalized table hashes, header/cell MinHash, schema signatures, target-surface overlap, recurring templates, and cross-links to R1 or MAmmoTab25. A component is indivisible and cannot cross partitions.

Use PCG64 seed `20260917` and allocate whole components to:

| Partition | Target share | Planned targets | Targeted Terra calls | Random Terra calls | Label access |
|---|---:|---:|---:|---:|---|
| Pilot | 10% | 1,850 | 100 | 100 | Locked until all pilot label-free artifacts are hashed |
| Development | 30% | 5,550 | 300 | 300 | Available only after the pilot gate |
| Calibration | 30% | 5,550 | 300 | 300 | Available only after features/model specification are frozen |
| Final test | 30% | 5,550 | 300 | 300 | Inaccessible until the complete experiment and analysis freeze is signed |
| **Total** | **100%** | **18,500** | **1,000** | **1,000** |  |

Quotas may deviate only when intact components make exact counts impossible. Any deterministic deviation rule must be frozen before labels are accessible and must preserve equal Terra-call counts between arms. If equal counts cannot be achieved, stop rather than silently rebalance from outcomes.

## 5. Label and leakage boundary

Official labels must not influence:

- Luna initial predictions or prompt construction;
- target eligibility, exclusions, risk features, risk scores, or target selection;
- candidate generation, candidate rank, evidence fields, or whitelist membership;
- Terra prompts, schemas, parameters, retry decisions, or response validation;
- arm assignment, budgets, acceptance rules, thresholds, or stopping rules;
- component construction or split assignment; or
- any feature added after final-test labels are opened.

The policy/model process receives only coordinate-only targets and runtime evidence. Gold QIDs, original correctness, repair correctness, repair/damage outcomes, gold candidate rank, and retrospective frontier membership are evaluator-only fields. Artifact hashes and an independent label-access log are required before final-test unlock.

Audit disclosure: the 2026-08-16 format audit opened the public gold file for aggregate coordinate reconciliation and printed eight leading rows. Those labels were not used to build components, sampling, features, policies, or thresholds, but the auditing process is therefore ineligible to act as the independent final-test custodian. A separate steward must re-extract and lock final-test labels before prospective execution.

## 6. Outcomes and primary metrics

For each Terra-treated target, compare the frozen Luna prediction, accepted Terra result, and official label only during evaluation:

- **Repair:** Luna incorrect and accepted Terra result correct.
- **Damage:** Luna correct and accepted Terra result incorrect.
- **Wrong-to-wrong:** Luna incorrect and accepted Terra result different but incorrect.
- **Correct-to-correct:** Luna correct and accepted Terra result different but correct.
- **Preserved error/correct:** Terra retains, abstains, or fails and the Luna result is respectively incorrect/correct.

Primary metrics, reported separately by arm and as targeted minus random, are:

1. errors repaired;
2. correct annotations damaged;
3. net error reduction, `repairs - damages`;
4. repair precision, `repairs / (repairs + damages + wrong_to_wrong)` for accepted consequential changes;
5. cost per net correction, `realized arm Terra cost / net error reduction`, undefined when net reduction is nonpositive; and
6. targeted-versus-random improvement under equal compute, principally the difference in net error reduction with component-bootstrap uncertainty.

Also report calls attempted/completed, retries, abstentions/failures, tokens, realized dollars, correct-to-correct changes, and denominators. The component, not the individual annotation, is the resampling unit. No favorable result may be inferred from a point estimate whose uncertainty includes no improvement.

## 7. Calibration role and statistical limitation

Development, calibration, and final-test partitions remain mandatory so label-free expected-value models can be developed and calibrated without final-test leakage. Any probability model uses only the frozen runtime feature contract. Thresholds or model specifications may use development and calibration outcomes only and must be frozen before final-test labels are opened.

The 2,000-call repair budget is an initial allocation experiment, not a guarantee of precise rare-damage calibration. Under the previous unverified planning assumption of approximately 1% damage events per repair call, it yields about 20 damages overall and about six each in calibration and final test. That is below the earlier 50-event confirmatory criterion. Damage calibration must therefore be reported as underpowered unless the observed label-access-independent event gate is met; this contract does not authorize more calls to repair that limitation.

## 8. No-call cost contract

The estimate uses frozen MAmmoTab usage, frozen Phase 3 Terra usage, prices checked against current official documentation on 2026-08-16, and a 15% retry/failure allowance. “Calls” are logical API request records, not Batch container jobs.

The label-blind R2 manifest freezes 18,500 independent target records batched at up to 12 per request: exactly `ceil(18,500 / 12) = 1,542` planned Luna requests. This batching does not share a semantic decision across targets. A 15% reserve permits up to 1,774 Luna attempts and 1,150 attempts in each Terra arm. Token estimates use the frozen realized mean of 10,003.427 input and 3,360.827 output tokens per 12-item Luna request. Terra expected tokens use the Phase 3 mean and upper costs use p95 tokens.

| Stage | Targets | Logical calls expected / upper | Model | Input tokens/call expected / upper | Output tokens/call expected / upper | Passes | Expected cost | Upper cost |
|---|---:|---:|---|---:|---:|---:|---:|---:|
| Candidate retrieval | 18,500 | 18,500 local lookups | frozen Wikidata/local | 0 | 0 | 1 | $0.0000 API fee | $0.0000 API fee; local infrastructure unpriced |
| Initial annotation | 18,500 | 1,542 planned / 1,774 attempts | `gpt-5.6-luna` Batch | 10,003.427 | 3,360.827 | 1 | $5.3498 | $10.6995 |
| VisRevamp targeted repair | 1,000 | 1,000 planned / 1,150 attempts | `gpt-5.6-terra` | 674.543 / 1,651.000 | 104.336 / 274.500 | 1 | $2.9913 | $7.5854 |
| Evaluation-only random repair | 1,000 | 1,000 planned / 1,150 attempts | `gpt-5.6-terra` | 674.543 / 1,651.000 | 104.336 / 274.500 | 1 | $2.9913 | $7.5854 |
| **Total paid model cost** |  | **3,542 planned LLM requests** |  |  |  |  | **$11.3324** | **$25.8703** |

Current price basis:

- Luna standard: $0.20/M input and $1.20/M output; Luna Batch: $0.10/M and $0.60/M after the documented 50% discount.
- Terra: $2/M input and $12/M output.

The frozen snapshot-faithful lexical candidate design requires no embeddings or retrieval API. Its local storage and indexing cost is not yet priced; it cannot be treated as zero total infrastructure cost merely because its API fee is zero.

The dated [OpenAI pricing announcement](https://openai.com/index/advancing-the-price-performance-frontier-with-gpt-5-6/) and [Batch API guide](https://developers.openai.com/api/docs/guides/batch) are controlling; older model cards still display stale rates, so account-visible prices must be checked again before approval. The expected and upper totals are below the $250 research target and $300 hard cap. The provisional execution stop remains $45. Taxes, staff time, local storage/compute, and paid snapshot hosting are excluded. The ceiling is not a spending target.

## 9. Verifier status

The verifier has zero calls and zero budget in the primary experiment. Verifier agreement, verifier confidence, complete-verifier policies, and agreement-based acceptance are not primary features or baselines. A later, separately approved ablation may freeze a verifier model, eligible subset, budget, hypotheses, and costs after the primary experiment is complete; it may not be added mid-run.

## 10. Scope lock

This milestone and the primary experiment explicitly exclude:

- propagation heuristics or new propagation mechanisms;
- additional repair models or model-selection arms;
- full-corpus Terra execution;
- verifier execution in the primary experiment;
- repair-campaign simulator implementation;
- interface or application changes;
- boundary-teaching implementation;
- new annotation tasks beyond CEA; and
- threshold or policy redesign after final-test outcomes are observed.

No excluded item is implicitly authorized by the $250 target or $300 hard cap.

## 11. Pre-execution blockers

The pre-call decision is `NO-GO` for submitting the 1,850-target Luna pilot. Exact CEA count, physical format, coordinate mapping, label-blind sampling, MAmmoTab25 checks, R1 overlap, oversized buckets, an operational internal-use policy, and ordinary-process gold isolation are resolved. The selected candidate source is the organizer-recommended March 20, 2024 Wikidata truthy dump v5, used through the frozen local lexical retriever `visrevamp-wd20240320-lexical-v1`. However, the 39 GB source is not materialized or hashed locally, the candidate index does not exist, and candidate coverage is therefore 0/1,850. The exact candidate-bearing Luna payload and token count cannot be produced without fabricating evidence. Authenticated account pricing also remains unverified because only public current pricing is accessible. Terra IDs following Luna ranking are the expected sequential design and are not a pre-Luna blocker.

## 12. Corrected contradiction register

| Document | Prior contradiction | Correction made |
|---|---|---|
| `external_calibration_protocol.md` | T2Dv2 primary; 2:1 allocation; broad first-pass/verifier design; three campaign policies treated as operative | R2 contract made controlling; 1:1 1,000-call Terra arms and no primary verifier/campaign execution |
| `external_dataset_shortlist.md` | T2Dv2 primary and 19,500-target gate | R2 designated active contracted corpus; gate changed to 18,500; T2Dv2 retained only as a broader-study fallback |
| `cost_and_sample_plan.csv` | 19,500/23,000 targets and one repair plus one verifier call per target | Replaced with the 18,500 Luna baseline and two 1,000-call Terra arms |
| `split_manifest_template.json` | Corpus/model unspecified, targeted:random `2:1`, required verifier, open campaign budgets | Frozen R2, Luna, Terra, `1:1`, 1,000 calls per arm, verifier disabled, and primary metrics |
| `runtime_feature_contract.json` | Verifier fields marked as primary-model predictors | Verifier fields retained for schema compatibility but excluded from the primary experiment and primary model |
| `freeze_and_leakage_checklist.md` | Required verifier freeze and verifier/agreement baselines | Verifier checks made optional-later-ablation only; primary equal-budget Terra arms made explicit |
| `wikidatatables2024_r2_feasibility_report.md` and `.json` | 18,500 Terra repair plus 18,500 verifier calls; $120.09 expected | Replaced operative plan with Luna-all plus 1,000 targeted and 1,000 random Terra calls; current no-embedding expected cost is $11.3324 |
| `wikidatatables2024_r2_cost_reconciliation.md` and `.csv` | Recommended Luna repair on all targets and compared broad verifier designs | Marked alternatives historical/superseded and replaced machine-readable operative rows with the frozen contract |

## 13. Single next implementation milestone

Provision sufficient temporary storage; materialize and verify the March 20, 2024 truthy dump and frozen lexical index; then generate, token-count, and review the exact 155-request candidate-bearing Luna pilot JSONL. Exact targeted/random Terra IDs remain a second pre-Terra freeze after Luna outputs and label-blind risk scores exist. No call is authorized by this contract.
