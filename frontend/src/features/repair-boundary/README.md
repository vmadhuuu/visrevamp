# Frozen protocol pin — do not move or edit

`boundarySpectrum.ts` stays at this exact path with unchanged content. Five frozen benchmark
protocols record its path and SHA-256 (`docs/benchmarks/phase5/protocol.json`,
`docs/benchmarks/{workflow-audit,boundary-archipelago,boundary-ux}/frozen-sources.json`,
`docs/benchmarks/workflow-audit/setup.json`), and `backend/scripts/evaluate_boundary_teaching.py`
refuses to run if it changes. The rest of the former `features/repair-boundary/` folder moved to
`src/views/*`, `src/state`, `src/styles`, `src/services` and `src/lib` (see `ARCHITECTURE.md`).
Changing this file requires re-freezing those protocols.
