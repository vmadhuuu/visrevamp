# Frozen cross-dataset CEA risk-and-repair taxonomy

Status: development analysis frozen; automatic qualitative coding is **not human validated**  
Taxonomy: `visrevamp-cross-dataset-risk-taxonomy-v1`  
R2 labels or outcomes used: no

## Evidence base and denominators

The case table contains 222 available frozen evaluated predictions: 116 MAmmoTab25 risk-region cases, 99 BioDivTab cells from one table, and seven Tough Tables submission rows from two tables. These are the complete locally joinable cases found for this analysis, not representative samples of the three benchmarks.

- MAmmoTab25 has the strongest provenance and ten represented frozen components, but it is deliberately risk-enriched (86/116 originally incorrect).
- BioDivTab predictions came from local Codex interactive sessions rather than a standardized benchmark annotator. Four later values (`22`/`95616`) are obvious test mutations and are retained in the trace table but excluded from prevalence denominators. The remaining denominator is 95 cases in one component.
- Tough Tables has only seven frozen submission rows in two components and no stored candidates or model provenance. All seven match an accepted label. They function mainly as correct counterexamples for noisy surfaces and NIL, not as an error-prevalence estimate.

Therefore `pattern_prevalence.csv` always uses the denominator “available frozen evaluated cases,” reports independent component counts, and must not be read as benchmark-wide prevalence.

## Frozen taxonomy result

| Pattern | Development transfer status | Dataset evidence | General action |
|---|---|---|---|
| Noisy/incomplete/misspelled/abbreviated value | observed in all three | MAmmoTab25, BioDivTab, Tough Tables | stronger candidates; targeted reannotation; defer |
| NIL or insufficient evidence | observed in all three | MAmmoTab25, BioDivTab, Tough Tables | preserve NIL when unsupported; request evidence; defer |
| Conflicting context | observed in two | MAmmoTab25, BioDivTab | inspect multi-level context; split group; reannotate individually |
| Missing/unsuitable/outdated candidate | observed in two | MAmmoTab25, BioDivTab | request evidence; abstain; preserve |
| Structurally heterogeneous or metadata-poor table | observed in two | BioDivTab, Tough Tables | inspect structure; split; defer |
| Ambiguous/homonymous surface | MAmmoTab25 only | MAmmoTab25 | compare candidates/context; defer or approve individually |
| Recurring pattern with contextual exceptions | MAmmoTab25 only | MAmmoTab25 | explicit include/exclude boundary; never share a correction automatically |
| Locally inconsistent annotation | MAmmoTab25 only | MAmmoTab25 | local comparison and targeted individual review |

“Observed in all three” means only that the automatically coded pattern appears in independent components in each of these development datasets. It does not mean that it occurs in every semantic-table corpus. The exact definitions, observable fields, actions, and interface requirements are frozen in `risk_and_repair_taxonomy.json` and the three mapping matrices.

## Safety interpretation

The taxonomy describes review situations, not correction rules. Correct counterexamples occur in every cross-dataset pattern. A repeated surface, noisy spelling, compound cell, missing candidate, or NIL signal may identify review value but cannot determine the replacement entity. The frozen action vocabulary therefore includes preserve, inspect context, request evidence, targeted reannotation, explicit boundary inclusion/exclusion, split, defer, and individual approval/rejection.

All automatic case codes remain researcher-confirmation candidates. `researcher_review_queue.csv` prioritizes multi-coded cases and anomalous provenance; accepting its proposed code is not a prerequisite for retaining the raw case record.

## Frozen transfer method

The R2 primary targeting score is the transparent label-blind audit-priority function already defined in `backend/app/evaluation/grasp_risk_audit.py::_heuristic_risk`. It is not calibrated confidence. The score uses only surface shape, Luna NIL status, frozen candidate availability/rank/margin, surface and context agreement, recurrence/context heterogeneity, prediction consistency, neighbor completeness, and excluded-boundary fraction. Rank is descending score then stable target ID. R2 labels, correctness, and retrospective outcomes are prohibited inputs.

Primary R2 metrics remain repairs, damages, wrong-to-wrong and correct-to-correct changes, net error reduction, repair precision, cost per net correction, and targeted-minus-random net improvement under equal Terra compute. R2 may confirm, fail to confirm, or reveal an uncovered category; it cannot revise this primary taxonomy or ranking after outcomes are opened.

## Frozen artifacts

- `risk_and_repair_taxonomy.json`
- `case_level_coding.csv`
- `pattern_prevalence.csv`
- `pattern_to_runtime_feature.csv`
- `pattern_to_repair_action.csv`
- `pattern_to_interface_requirement.csv`
- `runtime_feature_freeze.json`
- `targeting_and_metrics_freeze.json`
- `researcher_review_queue.csv`
- `freeze_manifest.json`

Reproduce from repository root:

```bash
cd backend
.venv/bin/python -m app.evaluation.cross_dataset_transfer \
  --data-root .. \
  --output-root ../docs/cross-dataset-transfer-v1/frozen-taxonomy
```
