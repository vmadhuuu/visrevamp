# Repair Boundary Flow visual system

This presentation revision follows the accepted Phase 5 implementation. It changes layout and visual
encoding only. Conservative graph inference, graph construction, Teach Next scoring and preview,
authorization semantics, versioning, stale-version protection, provenance, undo, save-without-execute,
and the offline evaluation harness are unchanged. Phase 6 is not implemented.

## Five-stage workspace

The desktop workspace reads left to right: **Review → Understand → Decide → Bound → Act**.

1. View 1 is a narrow review queue.
2. View 2 keeps a minimum width of 390 px in the upper analytical row.
3. View 4 is its equal-height peer in that row and retains the existing candidate model and actions.
   View 3 spans the full width beneath Views 2 and 4, giving source-table inspection more horizontal
   room while preserving the left-to-right Context → Decide relationship above it.
4. View 5 is a minimum 510 px boundary stage and receives the largest flexible column.
5. Views 6 and 7 share the action stage vertically.

The canvas has a 1640 px desktop minimum. Narrower windows scroll the analytical workflow rather than
compressing View 2 or View 5 into unreadable panels.

## View 5: Repair Boundary

The flow/membrane presentation was replaced after review showed that it suggested movement and a
continuous boundary that do not exist in the CEA task. View 5 now uses a D3 context-by-recommendation
matrix. Its columns answer the actual review question: change to the target entity, review manually,
or keep the current entity. A stacked overview preserves population counts; context small multiples
preserve individual occurrences; and a focus lens exposes the stored row values for comparison.
Generic schema headers such as `col1` and `col2` are not presented as semantic explanations.

The matrix borrows the overview/detail and visual-guidance pattern used in visual-interactive
labeling research, but does not introduce a learned projection or a new classifier. Position is
categorical backend recommendation, never probability or calibrated confidence. Human membership
fill and teaching marks remain independent, and selecting matrix marks never mutates the boundary.

Context neighborhoods use exact runtime equality of dataset ID, target header, and ordered table
headers. If schema is unavailable, grouping falls back to source table. If the inspection response
contains no case context at all, those cases enter a single explicit **Context unavailable** overview;
its tooltip says this does not imply contextual similarity. No support score, proposal state, gold
field, visual position, or transient UI identifier determines neighborhood membership.

Within every context row, frozen backend `node.suggestion` partitions cases into **Change**, **Review**,
and **Keep** lanes. D3 band scales establish the categorical lanes; a linear count scale draws the
context-size bars; and the top stacked strip provides a population overview. These positions encode
recommendation classes only. They have no metric distance and do not imply confidence.

At ordinary populations every occurrence remains visible as an individually selectable glyph. Above
90 occurrences the matrix uses count bars to reduce clutter while retaining every canonical case in
the interaction model. Selecting a context opens a scrollable focus lens with surface value, row index,
neighboring row values, proposal class, human state, and teaching marks. Context labels are neutral
ordinals (Context A, B, and so on); frequent stored row values provide cues without claiming a learned
semantic cluster. No cases are sampled from interaction.

## View 6: Boundary Dial

The selected occurrence sits at the center. Equal-angle sectors encode actions rather than scores:
**Approve Scope**, **Mark Exception**, and **Teach Next**. An inner ring shows human include, exclude,
defer, and undecided composition by count. Human state and teaching border remain independent.

Approve Scope uses the existing conservative confirmation: only editable, undecided
`likely_include` cases are previewed. Existing human decisions, proposed-outside cases, and unresolved
cases remain untouched. Exception is human exclusion only. Teach Next opens the same frozen backend
query and counterfactual preview. Detailed teaching and authorization controls remain under Advanced.

## View 7: Impact Flow

The backend consequence projection supplies four human-scope branches:

- Change: `would_change_annotation_ids`;
- Preserve: unchanged plus exception IDs;
- Defer: explicitly deferred IDs;
- Unresolved scope: unreviewed/not-authorized IDs.

Branch width is the number of IDs. A secondary hatch shows the proportion that backend inference calls
machine-unresolved; it never changes the primary human-scope branch. A compact hatch key can select
those machine-unresolved cases. Clicking any branch or small-population occurrence uses the shared
cross-view selection. Save Boundary remains separate from disabled Apply Repair; saving never executes.

## Limitations

Schema equality is interpretable structural context, not a learned graph community. Ribbons do not
show graph edges or pairwise similarity, and left-to-right distance has no metric meaning. Very large
selected neighborhoods require vertical scrolling in the occurrence lens. The 150-case writable-region
cap and the unconnected saved-boundary execution contract remain unchanged.

Browser screenshots use explicit UI fixtures, not research benchmark data. They demonstrate rendering
and interaction at 24, 100, 500 and 561 occurrences without making accuracy claims.
