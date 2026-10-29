# View 5 restoration check

The project directory has no local Git revision history: it is untracked under a Git repository rooted at `/Users/madhu`. Thus no original View 5 commit can be identified or checked out. The archived [earlier workspace screenshot](../../screenshots/unified-workspace/coordinated-boundary.png) and [design note](../../decisions.md) show the original radial field with distance rings, colored repair regions, central teaching node, evidence paths, layout petals, and direct teaching controls. The surviving `EvidenceField.tsx` still implements those features. The identifiable recent View 5 code change was in `contextRows`: authentic target headers replaced the earlier layout petals. Decision 188 restores grouping by ordered genuine source schema and target column; headerless tables with the same width and target column share a petal. The old screenshot confirms that a 10-column petal spanned six tables. No backend, graph algorithm, inference, threshold, or evaluation file was changed.

## Controlled comparison

Both captures were made at the same browser viewport (1600 × 1000) in the normal runtime and expanded View 5. The capture sequence selected dataset BioDivTab, region `biodivtab:region:2e3d0a937b9a:da19ea412737c9`, source case `biodivtab:ann_4d3e628abae264`, target `http://www.wikidata.org/entity/Q130914`, two explicit supporting examples (`biodivtab:ann_4d3e628abae264`, `biodivtab:ann_8b04800fc53d4c`), and scope `column_header = phylum`. Neither capture saved or applied a repair.

| Check | Before: target-header petals | After: exact-schema petals |
| --- | --- | --- |
| Source cases | 52; identical case-ID digest `6fb6fe403233edabce426a233b544af55e4d4da7d9b20b8f79d3cbe8e7db847e` | Same |
| API proposal | 26 likely include, 0 likely exclude, 26 unresolved | Same |
| Target, teaching examples, scope, selected case | As specified above | Same |
| Graph viewport | `0 0 807.359375 736.28125` | Same |
| Machine suggestions, teaching roles, authorization states | Identical for all 52 cells | Identical |
| Rendered node positions | Target-header groups | Source-layout groups; all 52 positions changed |

The position differences are caused by the frontend petal-grouping code. They are **not** evidence of different predictions or a different repair population. The earlier MAmmoTab screenshot and this BioDivTab state use different datasets and tasks, so their different radial shape and node count cannot be attributed to code changes. The current three-area panel allocation also differs from that older screenshot; this restoration leaves the surrounding layout alone pending a separate design review.

## Captures

- [Before: View 5](before-view5.png) and [full workspace](before-workspace.png); [state trace](before-trace.json).
- [After: View 5](after-view5.png) and [full workspace](after-workspace.png); [state trace](after-trace.json).

The trace records API state and rendered graph marks, including position, suggestion, teaching role, and authorization. Regression tests check that different genuine source schemas remain distinct even with the same target header, and that matching headerless table layouts share a petal without changing inference nodes.
