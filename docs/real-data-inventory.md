# Real-data inventory for the boundary-teaching workspace

Inventory date: 2026-08-20. Counts below were measured from the local assets and the current
canonical database. Runtime discovery is label-blind. Ground-truth files are listed only so their
evaluation-only status is explicit.

| Dataset | Real assets and local scope | Tables / interactive annotation cases | Prediction and candidates | Context | Evaluation-only fields |
|---|---|---|---|---|---|
| MAmmoTab25 | `data/manifests/external/mammotab_full.zip`; normalized corpus in `backend/data/mammotab25`; published AD Freiburg GRASP subset in `external_baselines/adfr_grasp_published/predictions.parquet` | Full corpus: 838,930 tables, 41,921,484 CEA targets, 4,189,715 CTA targets. Interactive source: official SemTab 2025 evaluation subset with 84,907 CEA predictions. | Qwen/Qwen3-Next-80B-A3B-Instruct, imported unchanged from published GRASP output. Confidence and uncertainty are unavailable. Its published candidate lists are empty. Label-blind grouping/risk fields include recurrence, context homogeneity, prediction agreement and safety reasons. | Canonical Parquet/DuckDB rows, columns, captions and exact coordinates are present. | `ground_truth/CEA`, `ground_truth/CTA`, correctness/outcome columns in evaluation artifacts, oracle labels, learned scores trained on labels, and all benchmark result fields. None are loaded by interactive discovery. |
| Tough Tables | `data/manifests/external/ToughTables-WD_v3/DataSets/ToughTablesR2-WD`; manifest `data/manifests/toughtables.yaml` | 36 validation + 144 test tables. Test targets: 586,118 CEA and 443 CTA coordinates. Current SQL sample has eight validation tables, but real-mode discovery reads the configured test tables/targets directly and loads only one selected 20–150 case region. | The bundled DreamTeam submission is only a seven-row example and is not a complete test prediction source. Real test cases therefore expose `prediction unavailable`, zero candidates and a `missing_prediction` review signal. | Actual source CSV headers, rows, neighboring values and target coordinates are present. | Validation/test `gt` files, accepted entity/type IDs, and correctness. Target coordinate CSVs are legal interactive inputs; labels are not opened by discovery. |
| BioDivTab | `data/manifests/external/BiodivTab/biodivtab_benchmark`; manifest `data/manifests/biodivtab.yaml` | Full physical benchmark: 50 tables, 31,468 CEA targets and 614 CTA targets. Current real local interface subset: eight tables with 211 CEA and 32 CTA model annotations. | `codex-interactive-session` stored predictions. Model score, status, uncertainty category, alternatives and evidence are available when stored; 27 CEA records explicitly report no valid candidate. | Canonical SQL table/column metadata and Parquet rows provide exact source-table context. | Benchmark `gt` files and `BenchmarkReference` accepted URIs. They remain private evaluation records and are never joined by interactive discovery. |

## Interactive/evaluation separation

Interactive discovery may use target text, headers, surrounding row/table context, coordinates,
current predictions, stored candidates, model-provided scores, missing-evidence indicators,
recurrence, and label-blind risk reasons. It must not query `BenchmarkReference`, MammoTab ground
truth Parquet, `gt` directories, correctness columns, oracle values, or evaluation outcomes.

The normal dataset selector contains exactly `MAmmoTab25`, `Tough Tables`, and `BioDivTab`.
Synthetic data remains available only through explicit development/test fixture identifiers.
