# Architecture

VisRevamp separates offline preparation from the interactive repair path.

Offline, a dataset adapter validates a manifest, writes source records to Parquet, and stores stable
dataset/table/row/column/cell IDs. A separate resumable annotation run samples CTA context, groups
context-equivalent CEA targets, retrieves and caches bounded KG candidates, prepares structured
Responses API tasks, and persists validated predictions before dependency indexes are built.
`GenericTabularAdapter`, `BioDivTabAdapter`, and
`ToughTablesAdapter` share the same interface; the latter two refuse to invent absent benchmark
files or ground truth.

Online, the browser requests bounded row pages. DuckDB projects and paginates Parquet without
loading a complete dataset into application memory. PostgreSQL owns mutable annotations,
dependencies, correction/propagation state, exceptions, history, and provenance. SQLite is an
explicit single-process demo/test fallback.

```mermaid
flowchart LR
  M[Manifest + source files] --> A[Dataset adapter]
  A --> P[(Parquet records)]
  A --> I[Offline annotation preparation]
  I --> KG[Cached Wikidata + DBpedia candidates]
  KG --> OA[Explicit Responses or Batch API job]
  OA --> V[Pydantic validation + idempotent import]
  V --> S[(PostgreSQL state)]
  UI[React workbench] --> API[FastAPI]
  API --> D[DuckDB page query]
  D --> P
  API --> S
  API --> E[hybrid_evidence_v1]
  E --> S
  E --> PR[Preview only]
  PR --> UI
  UI -->|approved decisions| TX[Atomic apply]
  TX --> S
  TX --> PV[Append-only provenance]
```

Mock annotations are restricted to tests and the explicit synthetic demo. Production annotation
uses strict CTA and candidate-ranking CEA schemas, stable Batch `custom_id` values, bounded
SDK/HTTP retries, persistent KG/request caches, and run/task token accounting. No API key is needed
to inspect raw data or saved results. Remote KG providers use HTTPX timeouts and graceful
partial-result behavior; the normal rendering path serves only local state.

Candidate generation first narrows to the corrected column and configured cap, then computes
interpretable value, candidate, structure, type, and row-context features. The preview never calls
an LLM. Apply validates the previewed table version, records each before/after state, mutates only
accepted candidates in one transaction, increments the version, and appends provenance. Undo
restores the recorded states and adds a new provenance event.
