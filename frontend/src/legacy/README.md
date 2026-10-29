# Legacy views (not mounted)

Nothing in this folder is reachable from `src/main.tsx`; the live workspace no longer renders it.
These are earlier designs (repair context map, decision threads, review queue, boundary flow,
annotation matrix, consequence progress) kept intact with their tests so their ideas and checks are
not lost. Do not import from here into `src/app` or `src/views`; move a module out (with its
tests) if it is revived. Delete only by explicit decision.
