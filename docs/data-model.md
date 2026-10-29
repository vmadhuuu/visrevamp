# Data model

Stable IDs hash dataset version, source table identifier, source row position, and column identity.
A cell is addressable as `dataset_id / table_id / row_id / column_id`.

```mermaid
erDiagram
  DATASET ||--o{ SEMANTIC_TABLE : contains
  SEMANTIC_TABLE ||--o{ SEMANTIC_COLUMN : defines
  SEMANTIC_TABLE ||--o{ ANNOTATION : carries
  SEMANTIC_COLUMN ||--o{ ANNOTATION : targets
  DATASET ||--o{ ANNOTATION_RUN : prepares
  ANNOTATION_RUN ||--o{ ANNOTATION_TASK : contains
  ANNOTATION_TASK ||--o{ ANNOTATION : produces
  ANNOTATION ||--o{ DEPENDENCY_EDGE : connects
  ANNOTATION ||--o{ CORRECTION_EVENT : corrected_by
  CORRECTION_EVENT ||--|| PROPAGATION_RUN : previews
  PROPAGATION_RUN ||--o{ PROPAGATION_CANDIDATE : ranks
  CORRECTION_EVENT ||--o{ ANNOTATION_HISTORY : records
  CORRECTION_EVENT ||--o{ EXCEPTION_RULE : creates
  SEMANTIC_TABLE ||--o{ PROVENANCE_EVENT : logs
  DATASET {
    string id PK
    string version
    string source
  }
  SEMANTIC_TABLE {
    string id PK
    int current_version
    string parquet_path
  }
  ANNOTATION {
    string id PK
    string annotation_run_id FK
    string annotation_task_id FK
    string task_type
    string target_type
    float model_score
    string uncertainty_category
    int annotation_version
  }
  ANNOTATION_RUN {
    string id PK
    string requested_model
    string returned_model_identifier
    string execution_mode
    string status
    int total_tasks
    int completed_tasks
    int failed_tasks
    int input_tokens
    int cached_input_tokens
    int output_tokens
  }
  ANNOTATION_TASK {
    string id PK
    string annotation_run_id FK
    string task_type
    string target_column_id
    json target_cell_ids
    string context_signature_hash
    string input_payload_hash
    string batch_custom_id
    string status
  }
  PROPAGATION_CANDIDATE {
    string id PK
    float propagation_score
    string category
    json supporting_evidence
    json conflicting_evidence
    string user_decision
  }
```

The schema has task/type discriminators rather than CEA-only tables, so CPA can be added without
replacing correction, dependency, propagation, or provenance records.

`benchmark_references` is evaluation-only and has no relationship to `annotation_runs`,
`annotation_tasks`, or model prompts. `kg_candidate_cache` keys normalized query plus context;
`model_request_cache` keys exact model, reasoning/prompt version, and payload hash.
