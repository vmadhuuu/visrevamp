# Archived: the original README

Superseded by the repository README on 2026-09-26. Kept because it records the phase-by-phase narrative and the full annotation-pipeline command set as they stood when each phase landed. **Relative links were rewritten when this file moved here.**

---

VisRevamp is a runnable human–AI research prototype for inspecting and selectively repairing CEA
(cell entity) and CTA (column type) annotations. It emphasizes evidence, propagation boundaries,
explicit approval, provenance, exceptions, optimistic locking, and undo—not a claim of
state-of-the-art annotation accuracy.

The vertical slice includes two ambiguity fixtures, Parquet records, DuckDB paging, SQLAlchemy
state, a configurable `hybrid_evidence_v1` strategy, cached Wikidata-like entities, FastAPI
OpenAPI, a fixed-viewport React/MUI workspace, natural-language scope confirmation, and end-to-end
apply/undo behavior. Architecture details are in [docs/architecture.md](../architecture.md).

The boundary editor is the main interface at `/`. Its page, state, and evidence helpers live
in `frontend/src/features/repair-boundary`, with the coordinated views in
`frontend/src/components`. The `/boundary-editor` URL also opens the same interface.

The two-row workspace contains seven views: review queue, Review Context Map, table context,
entity decision, boundary inspection, teaching/authorization, and consequences. View 5 is the
Repair Boundary Inspector: a stable contextual mosaic for inspecting the shared conservative graph result. Teaching
and authorization are independent; new cases start undecided. Saving a boundary does not execute
a repair. The implementation audit and remaining phases are in
[docs/repair-boundary-workflow.md](../repair-boundary-workflow.md).

After updating an existing installation, run `cd backend && .venv/bin/alembic upgrade head`.
Migration 0012 preserves historical snapshots and marks their original state semantics.

Phase 2 adds whitelisted multi-view context features, cached local MiniLM embeddings, and a sparse
contextual kNN graph (k=15). Phase 3 now uses this graph for discounted hard-clamped include/exclude
propagation, conservative abstention, and one shared inference result for Views 5 and 6. Suggestions
require explicit authorization. Sensitivity has not started. Setup/representation details
are in [docs/research-log/phase2-boundary-graph.md](phase2-boundary-graph.md); inference, measured offline
tradeoffs, latency, validation and files changed are in
[docs/research-log/phase3-boundary-inference.md](phase3-boundary-inference.md).

Phase 3.5 refines only graph evidence-to-state decisions with stricter support/connection gates and
weighted local agreement. A development-only threshold sweep selects the active conservative graph
variant before evaluation on disjoint mention populations. Margin veto/gate variants are compared
offline. Results, operating-point curves, limitations and changed files are in
[docs/research-log/phase35-boundary-refinement.md](phase35-boundary-refinement.md).
Phase 4 adds the compact Boundary Spectrum, independent teaching/authorization marks, shared
case selection across Views 2/3/5/6, and read-only graph-path explanations. Inference parameters
remain frozen. Full-population cases outside the current review region can be inspected but cannot
be authorized through that region. Screenshots, exact display mapping, validation, and limitations
are in [docs/phase4-boundary-spectrum.md](../phase4-boundary-spectrum.md).

Phase 5 adds Teach Next in View 6: an inspectable four-component graph query score, coordinated
case selection, and disposable supporting/counterexample teaching previews through the same frozen
inference pipeline. Preview requests write no semantic state; real teaching remains independent
of authorization. The exact formula, offline random/uncertainty-only/Teach Next comparison,
latency, tests and limitations are in [docs/phase5-boundary-teaching.md](../phase5-boundary-teaching.md).
Phase 6 has not started.

The [end-to-end workflow audit](../repair-boundary-workflow-audit.md) includes real-source
screenshots and regression fixes. Boundary teaching and authorization work; complete repair
evaluation still requires saved-boundary apply integration, prediction refresh and execution provenance.

The [Views 5–7 UX simplification](../boundary-ux-simplification.md) replaces spectrum columns and
the radial controls with a boundary mosaic, three common actions, Advanced disclosure and a compact
consequence preview. Save remains separate from the visibly unavailable saved-boundary Apply action.

Provision the local encoder once from `backend/` with
`.venv/bin/python scripts/setup_boundary_encoder.py`; subsequent graph preparation runs offline.
An explicit TF-IDF baseline remains available without the model.

## Quick start (no API key, no Docker)

Python 3.12 and Node 18+ are supported (Node 20+ is recommended).

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/alembic upgrade head
.venv/bin/python -m app.cli ingest --manifest ../data/manifests/synthetic.yaml
.venv/bin/uvicorn app.main:app --reload
```

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173` to use the boundary editor; API docs are at
`http://127.0.0.1:8000/docs`. Select a dataset and review opportunity to inspect evidence,
teach membership, and save a boundary version.

The synthetic ingestion also seeds a canonical mixed-decision boundary-teaching example. Open:

```text
http://127.0.0.1:5173/?region=synthetic-boundary-teaching-region&boundary=synthetic-boundary-teaching-boundary
```

It contains Included organization-name cases, Excluded publication/astronomical exceptions, and
Deferred ambiguous cases. Saving creates a new repair-boundary version; it does not preview, run,
or apply a repair.

## PostgreSQL with Docker

```bash
docker compose up --build
cd frontend && npm install && npm run dev
```

Compose starts PostgreSQL and FastAPI. Copy `.env.example` to `.env` only when running backend
commands on the host against Compose. Run migrations with:

```bash
cd backend
DATABASE_URL=postgresql+psycopg://visrevamp:visrevamp@localhost:5432/visrevamp .venv/bin/alembic upgrade head
```

## BioDivTab and ToughTables data

The checked-in manifests now point to the two local Wikidata corpora under
`data/manifests/external`. Import a small research-prototype slice first:

```bash
cd backend
.venv/bin/python -m app.cli ingest --manifest ../data/manifests/biodivtab.yaml --table-limit 8
.venv/bin/python -m app.cli ingest --manifest ../data/manifests/toughtables.yaml --table-limit 8
```

The command is idempotent. Raise the limit later, or omit `--table-limit` to import every table.
BioDivTab contains 50 tables. The local ToughTables-WD corpus contains 180 tables and roughly
667,000 CEA references, so a limited slice is preferable while iterating on the interface.

Benchmark labels are stored in a separate evaluation-only table. They have no API route, never
appear in the interface, and are never included in model prompts. Annotation is a persistent
offline preparation stage: selecting a table only reads raw rows, saved run status, saved tasks,
and saved annotations.

Apply the annotation-pipeline migration after updating:

```bash
.venv/bin/alembic upgrade head
```

Create `backend/.env` for real annotation work:

```dotenv
OPENAI_API_KEY=...
OPENAI_ANNOTATION_MODEL=gpt-5.6-terra
OPENAI_VALIDATION_MODEL=gpt-5.6-sol
OPENAI_REASONING_EFFORT=low
ANNOTATION_EXECUTION_MODE=batch
CTA_MAX_SAMPLE_ROWS=20
CTA_MAX_OUTPUT_TOKENS=900
CEA_MAX_ENTITY_CANDIDATES=10
CEA_MAX_OUTPUT_TOKENS=800
```

`gpt-5.6-terra` is the full-dataset default. Pass `--model gpt-5.6-sol` for a quality comparison or
`--model gpt-5.6-luna` for a lower-cost ablation. The application never substitutes the
`gpt-5.6` alias.

### One-table synchronous annotation

This command performs real Responses API requests and persists validated CTA/CEA results:

```bash
.venv/bin/python -m app.cli annotations run \
  --dataset biodivtab \
  --table-limit 1 \
  --model gpt-5.6-terra \
  --execution-mode sync
```

Use `--table-id TABLE_ID` instead of `--table-limit 1` to select an exact table. The equivalent
short alias is:

```bash
.venv/bin/python -m app.cli annotate \
  --dataset biodivtab \
  --table-id TABLE_ID \
  --model gpt-5.6-terra \
  --execution-mode sync
```

### Cost estimate

Estimation is local and makes no OpenAI or KG request:

```bash
.venv/bin/python -m app.cli annotations estimate \
  --dataset biodivtab \
  --model gpt-5.6-terra \
  --execution-mode batch
```

It reports table/CTA/raw-CEA/grouped-CEA counts, grouping reduction, estimated tokens, the pricing
snapshot, and estimated cost. Pricing is configurable with
`ANNOTATION_INPUT_PRICE_PER_MILLION`, `ANNOTATION_CACHED_INPUT_PRICE_PER_MILLION`, and
`ANNOTATION_OUTPUT_PRICE_PER_MILLION`.

### Batch preparation and execution

Preparation retrieves and caches bounded Wikidata/DBpedia candidates and writes JSONL, but does
not call OpenAI:

```bash
.venv/bin/python -m app.cli annotations prepare-batch \
  --dataset biodivtab \
  --table-limit 3 \
  --model gpt-5.6-terra
```

Copy the returned run ID, then inspect the exact JSONL path:

```bash
.venv/bin/python -m app.cli annotations inspect-batch --run-id RUN_ID
```

Submission is the paid step and always requires explicit confirmation:

```bash
.venv/bin/python -m app.cli annotations submit-batch \
  --run-id RUN_ID \
  --confirm-submit
```

Check and import:

```bash
.venv/bin/python -m app.cli annotations status --run-id RUN_ID
.venv/bin/python -m app.cli annotations import-results --run-id RUN_ID
```

Retry only failed/expired tasks:

```bash
.venv/bin/python -m app.cli annotations retry-failed --run-id RUN_ID
.venv/bin/python -m app.cli annotations submit-batch \
  --run-id RUN_ID \
  --confirm-submit
```

The corresponding ToughTables preparation command is:

```bash
.venv/bin/python -m app.cli annotations prepare-batch \
  --dataset toughtables \
  --model gpt-5.6-terra
```

Use `--resume RUN_ID` on `prepare-batch` or `run` to resume a run, and
`--force-new-run` only when a distinct experiment is intended. Successful batch lines are matched
by stable `custom_id`, so unordered and partial results import safely and idempotently.

### MammoTab25 full-corpus calibration

MammoTab uses a separate hybrid CEA path. It streams the full archive into Parquet/DuckDB, indexes
the official SemTab subset for accuracy evaluation, and groups repeated mention-context targets before
candidate ranking. The configured paid adjudicator is `MAMMOTAB_ANNOTATION_MODEL=gpt-5.6-luna`.

```bash
.venv/bin/python -m app.cli mammotab ingest-benchmark
.venv/bin/python -m app.cli mammotab create-run --force-new-run
.venv/bin/python -m app.cli mammotab build-groups --run-id RUN_ID
.venv/bin/python -m app.cli mammotab build-benchmark-groups
.venv/bin/python -m app.cli mammotab calibrate-benchmark --run-id RUN_ID
```

These steps make no OpenAI call. Budget approval is durable but also makes no paid call:

```bash
.venv/bin/python -m app.cli mammotab approve-budget \
  --run-id RUN_ID --approved-limit 85 --approval-note "explicit user approval"
```

Actual submission remains separately gated by `--confirm-submit`. See
[docs/annotation-pipeline.md](../annotation-pipeline.md) for ground-truth isolation, caching,
budget-stop, correction propagation, and resume semantics.

### Offline GRASP verification-risk audit

Phase 1 builds a frozen pattern-level feature table from the immutable published GRASP output,
saved candidate/ranker evidence, table context, recurrence, and the existing safe propagation
boundary. Table IDs and recurring normalized mentions are isolated with connected-component
train/validation/test splits before ground truth is opened. Luna disagreement is evaluated only as
an optional external baseline and is absent from the primary feature table.

```bash
cd backend
.venv/bin/python -m app.cli mammotab audit-grasp-risk \
  --run-id mcr-b430012d-fe99-4c24-90ab-44fc9a38e623
```

The command performs no inference or provider call and does not modify either prediction source or
the live verification queue. Outputs are written under
`backend/data/mammotab25/analysis/grasp-verification-risk-v1/`.

### Offline selective-evidence audit

Phase 2 reuses the frozen Phase 1 component splits and treats the saved Luna/ranker result as a
hidden independent critic. A policy may see that result only after spending one simulated machine
investigation. Validation chooses the policy configuration; the test component is evaluated once
across the requested machine and human budgets.

```bash
cd backend
.venv/bin/python -m app.cli mammotab audit-selective-evidence \
  --run-id mcr-b430012d-fe99-4c24-90ab-44fc9a38e623
```

This command is fully offline: it makes no provider calls, changes no predictions, and does not
touch the live queue or interface. The JSON report, Markdown verdict, and visualization-ready
machine/human traces are written under
`backend/data/mammotab25/analysis/grasp-selective-evidence-v1/`.

### Offline semantic-patch leverage audit

Phase 2.5 mines interpretable, cross-mention correction templates on the frozen training split,
then simulates seed review, label-blind counterexample selection, refinement, abstention, and
held-out evaluation at 95%, 98%, and 99% empirical precision gates.

```bash
cd backend
.venv/bin/python -m app.cli mammotab audit-semantic-patches \
  --run-id mcr-b430012d-fe99-4c24-90ab-44fc9a38e623
```

The audit is offline and leaves predictions, the live queue, and the interface unchanged. Reports,
the patch catalog, membership records, refinement traces, and case studies are written under
`backend/data/mammotab25/analysis/grasp-semantic-patch-v1/`.

### Offline hierarchical correction compiler audit

Phase 2.6 first audits Phase 2.5 seed fairness, then supplies every correction unit with the same
Phase 2 selective-evidence seed stream. It compiles cell, similarity, exact-context, recurring
pattern, and semantic-patch scopes; validation derives fixed propagation thresholds, and every
held-out boundary probe consumes a human decision.

```bash
cd backend
.venv/bin/python -m app.cli mammotab audit-hierarchical-compiler \
  --run-id mcr-b430012d-fe99-4c24-90ab-44fc9a38e623
```

The command performs no provider calls and changes no application state. Results, component
bootstrap intervals, decision traces, and scope-boundary traces are written under
`backend/data/mammotab25/analysis/grasp-hierarchical-compiler-v1/`.

### Offline diagnostic repair policy audit

Phase 2.7 treats a human correction as diagnostic evidence rather than permission for broad label
propagation. It compares exact correction with pattern splitting, quarantine, cached-candidate
policy repair, and richer-context routing under the same frozen Phase 2 seed stream. Correction and
risk containment are reported separately, and all reusable policy gates are frozen on train and
validation data before held-out evaluation.

```bash
cd backend
.venv/bin/python -m app.cli mammotab audit-diagnostic-repair \
  --run-id mcr-b430012d-fe99-4c24-90ab-44fc9a38e623
```

The audit makes no provider calls and changes no predictions or application state. Its policy
catalog, JSON/Markdown reports, decision and proposal traces, annotation outcomes, bootstrap
intervals, and case studies are written under
`backend/data/mammotab25/analysis/grasp-diagnostic-repair-v1/`.

### Phase 3 targeted agentic repair dry run

Phase 3 freezes the Phase 2.7 quarantine boundary and prepares richer, label-free repair requests
only for that boundary. Each request contains the cell, row/schema/table context, current GRASP
prediction, cached candidate evidence, and quarantine reason. Candidate decisions are URI-whitelisted;
unsupported identifiers become unresolved. The dry run also freezes a same-compute random control
and a prospective whole-component confirmatory region.

```bash
cd backend
.venv/bin/python -m app.cli mammotab prepare-agentic-repair-pilot \
  --run-id mcr-b430012d-fe99-4c24-90ab-44fc9a38e623
```

This command only creates request files, hashes, token/cost estimates, and an evaluation protocol.
It cannot submit paid requests. Artifacts are written under
`backend/data/mammotab25/analysis/grasp-agentic-repair-pilot-v1/`.

The original synthetic workflow remains available:

```bash
.venv/bin/python -m app.cli ingest --manifest ../data/manifests/synthetic.yaml
.venv/bin/python -m app.cli build-indexes --dataset synthetic
.venv/bin/python -m app.cli benchmark-propagation --dataset synthetic
```

## Providers

Mock annotations remain test/demo-only. Explicit offline jobs use the OpenAI Responses API with
strict Pydantic structured outputs, exact requested/returned model identifiers, configurable
reasoning effort, token accounting, and a model/prompt/payload cache. CEA performs cached
Wikidata/DBpedia retrieval before model ranking. API keys remain backend-only; normal UI reads
never contact OpenAI or KG endpoints.

The interface chooses the newest completed run for a table, then the newest partially completed
run, otherwise the newest pending run. A compact selector allows switching saved runs. Pending
tasks are distinct from cells with no annotation target, and raw rows remain usable throughout.
See [docs/annotation-pipeline.md](../annotation-pipeline.md) for schemas and lifecycle details.

## Verification

```bash
cd backend
.venv/bin/ruff check app tests
.venv/bin/pytest -q
cd ../frontend
npm run lint
npm test
npm run build
npx playwright install chromium
npm run e2e
```

Verified locally on 2026-07-30:

- Backend: see the current completion report (one dependency deprecation warning is expected).
- Frontend: see the current completion report.
- Ruff and ESLint: **passed**.
- TypeScript/Vite production build: **passed**; 479.62 kB main chunk.
- Playwright Chromium E2E: **1 passed** in 5.2 s.

Actual synthetic fixture benchmark from the documented command:

```json
{
  "cells": 960,
  "annotations": 10,
  "dependency_edges_examined": 30,
  "candidates_returned": 6,
  "candidate_generation_ms": 7.176,
  "scoring_ms": 50.376,
  "total_ms": 331.318,
  "command_total_ms": 421.963,
  "peak_memory_mb": 3.303
}
```

This is a local engineering measurement, not a latency guarantee or accuracy result.

## Provenance export

The API supports JSON, JSONL, and CSV:

```text
GET /api/tables/{table_id}/provenance
GET /api/tables/{table_id}/provenance?format=jsonl
GET /api/tables/{table_id}/provenance?format=csv
```

The CLI also supports `export-provenance --table-id ... --format jsonl`.

## Current limitations

- CLI/API process lifecycle is persistent and resumable, but candidate preparation is not yet a
  separate distributed worker queue.
- Wikidata search results do not always include rich type/property claims; the stored candidate
  schema preserves empty fields when an endpoint does not return them.
- The cost report uses configurable character-based input estimates before candidate retrieval;
  actual usage replaces the run cost after results import.
- Benchmark target coordinates define the CEA annotation scope, but accepted benchmark URIs are
  never queried during task preparation or included in prompts.
- The frontend loads rows in 250-record increments inside its vertical/horizontal scroll region.
- No full BioDivTab or ToughTables paid batch should be submitted until sample outputs and both
  full-dataset estimates are reviewed.

The current lower-band boundary interface is documented in [Repair Boundary Archipelago](../boundary-archipelago.md).

The current five-stage visual workflow is documented in [Repair Boundary Flow](../repair-boundary-flow.md).
