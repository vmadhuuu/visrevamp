# Agent guide

VisRevamp is an evidence-centric annotation repair prototype. Preserve user control: every
correction must produce a preview, recommended items still require approval, hard exclusions stay
visible, apply is transactional/version-checked, and undo preserves history.

Backend code is in `backend/app`; mutable semantic state is SQLAlchemy/PostgreSQL, raw rows are
Parquet queried through DuckDB, and propagation weights live in YAML. Frontend code is React/MUI
in `frontend/src`, with TanStack Query cache invalidation and TanStack Virtual rows.

Before handing off changes run:

```bash
cd backend
.venv/bin/ruff check app tests
.venv/bin/pytest -q
cd ../frontend
npm run lint
npm test
npm run build
```

Do not add provider calls to rendering or propagation preview, label heuristic scores as calibrated
confidence, use transient UI positions as IDs, silently apply CTA/CEA changes, fabricate benchmark
data/results, or remove provenance on undo. Update `docs/decisions.md` when a research assumption
affects behavior and add tests for propagation boundary changes.

