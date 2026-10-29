# Persistent semantic annotation pipeline

## Lifecycle

An `AnnotationRun` moves through:

```text
created → preparing → ready_to_submit → submitted → in_progress → importing
        → completed | partially_completed | failed | cancelled
```

Synchronous runs use `created → preparing → in_progress → terminal`. An `AnnotationTask` stores the
exact input payload and hash, target IDs, prompt version, stable Batch `custom_id`, raw response,
tokens, latency, retry count, and error. Invalid output fails one task without aborting successful
siblings. Import checks task status and stable annotation IDs, making repeated result imports
idempotent.

CEA grouping keys are:

```text
normalized surface form
+ target column ID
+ preliminary CTA URI
+ normalized selected row-context signature
```

Every covered cell still receives a separate `Annotation` pointing to the shared task.

## CTA schema (`cta_v1`)

```json
{
  "task_type": "CTA",
  "target_column_id": "column_id",
  "predicted_type": {
    "uri": "knowledge graph URI",
    "label": "human-readable label",
    "kg_source": "wikidata"
  },
  "alternative_types": [
    {
      "uri": "knowledge graph URI",
      "label": "label",
      "kg_source": "wikidata",
      "model_score": 0.0
    }
  ],
  "model_score": 0.0,
  "uncertainty": "low",
  "evidence": [
    {
      "kind": "header",
      "reference": "column header",
      "explanation": "brief supplied-evidence explanation"
    }
  ],
  "conflicting_evidence": [],
  "requires_review": false,
  "rationale": "brief rationale"
}
```

The deterministic sampler covers frequent values, rare categories, lexical/length outliers,
numeric extremes, coarse lexical clusters, and evenly distributed records, bounded by
`CTA_MAX_SAMPLE_ROWS`.

## CEA schema (`cea_candidate_ranking_v1`)

```json
{
  "task_type": "CEA",
  "annotation_task_id": "task_id",
  "selected_candidate": {
    "uri": "URI present in supplied candidates",
    "label": "label",
    "kg_source": "wikidata"
  },
  "decision": "selected",
  "alternative_candidates": [],
  "model_score": 0.0,
  "uncertainty": "medium",
  "evidence": [
    {
      "kind": "row_context",
      "reference": "supplied context",
      "explanation": "brief explanation"
    }
  ],
  "conflicting_evidence": [],
  "requires_review": true,
  "rationale": "brief rationale"
}
```

`selected_candidate` is nullable for `ambiguous` and `no_valid_candidate`. A selected URI not
present in the prepared candidate set fails validation and is never persisted as a validated link.
Each candidate preserves URI, KG source, label, description, aliases, types, relevant properties,
retrieval score, and retrieval method. `CEA_MAX_ENTITY_CANDIDATES` bounds the merged/deduplicated
candidate list.

## Ground-truth boundary

Preparation queries only benchmark target coordinates for CEA scope; it never queries
`accepted_uris`. Prompt payloads contain raw values, context, and independently retrieved KG
candidates plus an explicit `benchmark_ground_truth: excluded` marker. Predictions, benchmark
references, human corrections, and propagated corrections remain separate records/concepts.

## Batch format

Prepared JSONL uses `/v1/responses` and:

```text
custom_id = annotation_run_id:task_type:annotation_task_id
```

Result ordering is ignored. Successful lines are validated and imported even if other lines fail
or expire. Full submission requires `--confirm-submit`. The interface never calls OpenAI or KG
providers.

## MammoTab25 hybrid CEA

The full MammoTab archive is streamed into partitioned Parquet and registered in DuckDB. The official
SemTab 2025 subset is indexed separately for evaluation: all 870 table files are retained, while only
the 826 tables containing the 84,907 CEA targets participate in target-level scoring. Reference labels
are never joined into candidate, grouping, prompt, prediction, or UI paths.

The no-paid-call preparation sequence is:

```bash
.venv/bin/python -m app.cli mammotab ingest-benchmark
.venv/bin/python -m app.cli mammotab create-run --force-new-run
.venv/bin/python -m app.cli mammotab build-groups --run-id RUN_ID
.venv/bin/python -m app.cli mammotab build-benchmark-groups
.venv/bin/python -m app.cli mammotab calibrate-benchmark --run-id RUN_ID
```

The run must request the configured `MAMMOTAB_ANNOTATION_MODEL` (currently `gpt-5.6-luna`). The
calibration performs real, cached Wikidata candidate retrieval but no OpenAI request. It persists
sample composition, measured prompt/envelope tokens, grouping compression, projected Batch calls,
projected spend, safety margin, and `paid_calls_submitted: false`. The output envelope is used only
to measure the strict response schema and is not an annotation.

Approval is a separate durable state transition:

```bash
.venv/bin/python -m app.cli mammotab approve-budget \
  --run-id RUN_ID \
  --approved-limit 85 \
  --approval-note "explicit user approval"
```

This command still makes no provider call. Every later Batch submission additionally requires
`--confirm-submit`; immediately before upload, the guard checks actual spend plus projected shard
spend against the lower of the approved limit and the configured hard-cap reserve. Completed model
requests are keyed by model, prompt version, and payload hash so imports and retries remain idempotent.

Persisted predictions distinguish `candidate_ranker`, `luna`, representative, propagated, exception,
human-verified, human-corrected, unresolved, and failed states. The interface only reads these saved
artifacts. A group correction previews its actual stored member/table count, requires explicit group
approval, and remains undoable through an append-only event.
