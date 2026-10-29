# WikidataTables 2024 R2 cost reconciliation

Updated 2026-08-16. The canonical allocation remains Luna on all 18,500 sampled targets, 1,000 targeted Terra repairs, 1,000 evaluation-only random Terra repairs, and no verifier.

The earlier approximately $30 estimate was a historical MAmmoTab baseline-only projection over 84,907 targets. The superseded $120.09 R2 design applied Terra repair and verification to all 18,500 targets. Neither is the current experiment.

Archive inspection supports 18,500 independent Luna targets batched 12 per request, or 1,542 requests—not the earlier projected 946 requests that assumed cross-target semantic deduplication. Current July 30, 2026 prices more than offset the increased Luna request count: Luna standard is $0.20/$1.20 per million input/output tokens and Batch is 50% lower; Terra is $2/$12.

The current full-study expected cash API cost is **$11.3324** and the conservative upper is **$25.8703**, both with a 15% retry reserve and no embedding or retrieval API call. The 1,850-target Luna-only pilot is **$0.5681 expected** and **$0.7089 upper** using current public Batch pricing. Local candidate-index infrastructure remains unpriced, and authenticated account pricing remains unverified. Complete line items are in `../cross-dataset-transfer-v1/r2_cost_plan.csv`; the mirrored CSV here is retained for existing links.

No calls were made. Candidate-bearing Luna payloads are not executable until a frozen 2024-compatible evidence source exists. Terra target IDs are frozen later, after Luna outputs and label-blind risk scores, but before any Terra call.
