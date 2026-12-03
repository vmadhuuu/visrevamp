# VisRevamp

**A human-in-the-loop interface for repairing table-annotation errors at scale.**

A reviewer corrects **one** cell and makes **one** scope judgment. VisRevamp builds a contextual
graph over every other occurrence of that mention, proposes a repair _boundary_, shows it, and
requires explicit authorization before anything is applied. The unit of work is the boundary, not
the individual annotation — which is why two judgments can repair many cells.

---

## Working on the code

- [ARCHITECTURE.md](ARCHITECTURE.md): code layout, frontend ↔ backend communication, data flow.
- [VIEW_MAP.md](VIEW_MAP.md): each view's purpose, files, inputs, outputs, and which file to edit.
- [RESEARCH_ROADMAP.md](RESEARCH_ROADMAP.md): what is implemented vs. tested in experiments vs. proposed.

---

## Run the application

Python 3.12, Node 20+.

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/alembic upgrade head
.venv/bin/python scripts/setup_boundary_encoder.py          # once; graph prep is offline after
.venv/bin/python -m app.cli ingest --manifest ../data/manifests/synthetic.yaml
.venv/bin/uvicorn app.main:app --reload
```

Second terminal:

```bash
cd frontend && npm install && npm run dev
```

Open `http://127.0.0.1:5173` (API docs at `http://127.0.0.1:8000/docs`). The boundary editor is
the main interface. A canonical mixed-decision example:

```text
http://127.0.0.1:5173/?region=synthetic-boundary-teaching-region&boundary=synthetic-boundary-teaching-boundary
```

For a reproducible convention → challenge → scope-refinement walkthrough, see the [Reddit “money” system demo](docs/reference-planner/reddit-money-challenge-demo.md) and its focused Playwright replay. A separate [Reddit “he” demo](docs/reference-planner/reddit-he-demo.md) shows one-off correction and bounded propagation.

View 3's **Enquiry Lens** places the selected mention and its row context above two possible entity
interpretations. Its evidence fork shows the checks that distinguish them: agreement, explicit
contradiction, or unknown. Selecting a finding reveals the exact properties, source, identifiers,
and comparison rule. Excluded candidates stay in a compact group, and one inspection action
highlights the relevant cells in View 2. The lens starts from recorded checks and adds validated AI
findings after the selected case settles. The backend uses its existing `OPENAI_API_KEY` (or
`OPEN_API_KEY`) with `EVIDENCE_DETECTIVE_MODEL=gpt-6-luna` by default; set
`ENABLE_EVIDENCE_DETECTIVE=false` to disable model calls. If the model is unavailable or abstains,
the recorded checks remain visible. The lens never chooses or applies a repair.

Saving a boundary creates a version; it does not execute a repair.

**PostgreSQL instead of SQLite:** `docker compose up --build`, then run migrations with
`DATABASE_URL=postgresql+psycopg://visrevamp:visrevamp@localhost:5432/visrevamp .venv/bin/alembic upgrade head`.

---

## Sub-experiments

All offline. None makes a provider call or changes application state.

### Propagation mechanism

Run from `backend/`:

| Script                                                     | What it measures                                          |
| ---------------------------------------------------------- | --------------------------------------------------------- |
| `.venv/bin/python scripts/evaluate_boundary_inference.py`  | Propagation operator accuracy on mention populations      |
| `.venv/bin/python scripts/evaluate_boundary_refinement.py` | Authorization gate sweep; produces operating-point curves |
| `.venv/bin/python scripts/evaluate_boundary_teaching.py`   | Teach Next vs random vs uncertainty-only                  |
| `.venv/bin/python scripts/plot_boundary_refinement.py`     | Renders the operating-point figures                       |
| `.venv/bin/python scripts/profile_boundary_graph.py`       | Graph construction latency and memory                     |

### Offline GRASP audits

Run from `backend/`, all with `--run-id mcr-b430012d-fe99-4c24-90ab-44fc9a38e623`:

| Command                                                 | What it does                                                                     |
| ------------------------------------------------------- | -------------------------------------------------------------------------------- |
| `.venv/bin/python -m app.cli mammotab audit-grasp-risk` | Frozen pattern-level risk features with component-isolated splits                |
| `... audit-selective-evidence`                          | Treats the second annotator as a hidden critic under machine/human budgets       |
| `... audit-semantic-patches`                            | Mines cross-mention correction templates, evaluates at 95/98/99% precision gates |
| `... audit-hierarchical-compiler`                       | Compiles cell → similarity → context → pattern → patch scopes                    |
| `... audit-diagnostic-repair`                           | Correction as diagnostic evidence rather than propagation permission             |

Outputs land under `backend/data/mammotab25/analysis/<audit-name>/`.

### Benchmark scoring

```bash
cd backend
.venv/bin/python -m app.cli mammotab evaluate-grasp-published      # score the published GRASP baseline
.venv/bin/python -m app.cli mammotab evaluate-offline              # score a local run
.venv/bin/python -m app.cli benchmark-propagation --dataset synthetic
```

### Annotation pipeline (costs money)

Real annotation needs `backend/.env` with `OPENAI_API_KEY`. Estimation is local and free:

```bash
.venv/bin/python -m app.cli annotations estimate --dataset biodivtab --model gpt-5.6-terra
```

Submission always requires an explicit `--confirm-submit`. See
[docs/annotation-pipeline.md](docs/annotation-pipeline.md).

---

## Checks

```bash
cd backend && .venv/bin/ruff check app tests && .venv/bin/pytest -q
cd ../frontend && npm run lint && npm test && npm run build
```

---

## Documentation

|                                                                                                                              |                                                                      |
| ---------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------- |
| [docs/architecture.md](docs/architecture.md)                                                                                 | System design                                                        |
| [docs/data-model.md](docs/data-model.md)                                                                                     | Schemas and storage                                                  |
| [docs/repair-boundary-workflow.md](docs/repair-boundary-workflow.md)                                                         | Historical seven-view workflow and repair semantics                  |
| [docs/research-log/biodivtab-scenario-qualification/README.md](docs/research-log/biodivtab-scenario-qualification/README.md) | Current three-area workspace and source-backed BioDivTab walkthrough |
| [docs/modern-graph-backbone.md](docs/modern-graph-backbone.md)                                                               | The HarmonyGNN backbone and why it ships                             |
| [docs/authorization-calibration.md](docs/authorization-calibration.md)                                                       | R1, the authorization policy                                         |
| [docs/decisions.md](docs/decisions.md)                                                                                       | Every research assumption that affects behaviour                     |
| [docs/research-log/](docs/research-log/)                                                                                     | **Completed experiments**, including the negative results            |

`docs/research-log/README.md` indexes each finished experiment with what it asked, what it
concluded, and whether it shipped. Several are negative results that explain why the final design
looks the way it does.
