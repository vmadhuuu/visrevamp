# View 1: comparing the evidence behind review tasks

The analytical task is to scan recurring mentions, distinguish different current assignments from
available candidate alternatives and missing evidence, then choose a population to inspect. View 1
has roughly 190–220 px of horizontal space. The overview therefore uses an aligned matrix of small
quantitative glyphs, with names and counts as labels and explanation on demand.

## Research grounding

These are design transfers from published work, not claims that those studies evaluate this
implementation. Award status is verified against the authors' publication records.

| Primary source | Relevant idea | Transfer to View 1 |
| --- | --- | --- |
| Gratzl et al., [LineUp: Visual Analysis of Multi-Attribute Rankings](https://vdl.sci.utah.edu/publications/2013_infovis_lineup/), IEEE InfoVis 2013; **Best Paper Award** | Aligned attribute views and interactive ranking reveal information hidden by a composite rank. | Each mention has the same three evidence columns. Column sorting supports comparison; the original priority rank remains visible. We do not reproduce weighted score editing. |
| Lex et al., [UpSet: Visualization of Intersecting Sets](https://www.visdesignlab.net/publications/2014_infovis_upset/), IEEE InfoVis 2014; **2024 10-Year InfoVis Test of Time Award** | A matrix supports relationships between memberships and quantitative attributes. | Keep simultaneous signals visible, even when the queue assigns one primary category. This is an evidence matrix, not an UpSet intersection plot: rows are mentions, not set intersections. |
| Gschwandtner and Erhart, [Know Your Enemy: Identifying Quality Problems of Time Series Data](https://www.cvast.tuwien.ac.at/sites/default/files/bibcite/465/publik_269873.pdf), IEEE PacificVis 2018 | Connect detected quality problems with visual exploration and source values so people can distinguish errors from unusual valid data. | Keep the review cue linked to its observed counts and source context. Different links are a reason to inspect, not a correctness judgment. |
| Kim and Heer, [Assessing Effects of Task and Data Distribution on the Effectiveness of Visual Encodings](https://idl.uw.edu/papers/task-data-effectiveness), EuroVis 2018 | Encoding effectiveness depends on the analytical task and data distribution. | Evaluate recognition and cross-row comparison separately. A visually interesting overview is insufficient evidence of usability; the narrow layout and highly skewed distributions need testing. |
| Xuan et al., [VISTA: A Visual Analytics Framework to Enhance Foundation Model-Generated Data Labels](https://pmc.ncbi.nlm.nih.gov/articles/PMC12490709/), IEEE TVCG 2025, Section V / Figure 4 | The Issue Pattern View combines a matrix with compact glyphs for combinations of issue signals. | Give every row a consistent evidence signature. We do not import their discretized metric bins or error-rate encodings, which this queue's evidence does not justify. |

The three glyphs below are an adaptation for this application. The cited papers do not establish
that this combination is novel or that it outperforms the previous design.

## Visual encoding contract

| Column | Marks and data | Comparison task |
| --- | --- | --- |
| Assigned | Proportional branching ribbons distribute linked cells among current entity assignments. Thickness is the fraction of linked cells assigned to each entity. Shades follow frequency within a row; a plus identifies an aggregate tail. | Compare dominant and divided assignments. Branches describe the current distribution, rather than changes over time or repair outcomes. |
| Cached | Two aligned count bars: already assigned cached entities and other cached entities. Every row uses the same entity-count domain, with direct used/other counts. Loading-cap information remains in hover/accessibility descriptions; the bottom axis and visible cap marker are omitted. | Distinguish used and alternative stored entities without suggesting candidate rank or probability. |
| Status | Three horizontal point tracks: NIL (diamond), absent prediction (hatched square), and no cached candidates (open circle). Position uses an explicitly labeled log1p percentage scale with ticks at 0, 10 and 100. | Separate explicit NIL from absent evidence and make small positive percentages visible through position. |

Gray hollow marks at zero are zero counts, not correctness checks. Unknown evidence has a question
mark; partial populations retain a dagger. The current-assignment set can contain entities absent
from the cache, so the assignment count need not equal the used-candidate count. Candidate details
disclose membership explicitly. Numeric labels support the plots rather than replacing them.

The primary category is indicated by a frame in its column. This records the existing category;
it does not recompute classification from the glyph. All three columns remain visible, so a missing
candidate task can also show different current links. The legend is shared across rows.

Each row retains its mention, occurrence count and original priority rank. Selecting a row opens
its source context in the existing workspace. “Inspect evidence” discloses entity identities,
counts, candidate descriptions, table/context counts, the original review reason and ranking inputs.
Column headers and the sort selector change display order only. Filter and sort survive region
loading, and reset when the dataset changes.

## Quantities and limits

For observed occurrence records O, let n_j be the count linked to entity j, N = sum(n_j), z the
explicit NIL count, a the absent-prediction count, and c the no-candidate count.

- Assignment j ribbon thickness = 20 × n_j / N SVG units. A zero-linked population
  has an empty-set mark, with its NIL/absent-prediction status still visible.
- Link-sort value = 1 − max(n_j) / N; N = 0 is unavailable and sorts after known values. This
  descriptive statistic is distinct from the priority component `prediction_disagreement`.
- The status track positions are log(1 + 100 × z/|O|), log(1 + 100 × a/|O|), and
  log(1 + 100 × c/|O|), each divided by log(101). Their percentages can overlap and are not summed.
- Gap-sort value remains max((z + a)/|O|, c/|O|). Candidates sort by stored distinct-entity count.
- Missing structured evidence or no observed records produces question marks, not zero marks.
  Unavailable records are excluded from proportions.

Up to four assignment branches are drawn; with more entities, the last combines the tail and has
a plus marker. Individual branches follow decreasing frequency; the aggregate remains last even
if its combined count is larger. The printed count and expanded details include every entity.
Thickness retains exact linked-cell shares; no artificial minimum width inflates rare assignments.

The candidate bars count unique stored identities, not cells. Their shared domain is at least eight
and grows to accommodate larger observed sets. MammoTab's loading limit is supplied explicitly by
the backend (`candidate_limit = 8`), rather than inferred from counts. Other adapters can leave it
unknown. Hover and accessible descriptions distinguish the loading cap from the source pool's
unknown size; the visible cap bracket, ellipsis, bottom axis and “entities · cap” caption are removed
at the user's request. “8 cached” therefore does not mean only eight possible entities exist. Membership count can
still discriminate tasks with the same cap; it is not a measure of calibrated ambiguity.

Small status values are expanded by the disclosed logarithmic transform, rather than by inflated
fill lengths. Zero is a point on every track, never a check mark. Hover descriptions give exact
counts and percentages; the shared guide explains the nonlinear scale. Every glyph has an
accessible description, and row selection, sorting and brushing support keyboard operation.

Evidence is aggregated from unique stored cases in the task's occurrence population, excluding
unrelated contextual neighbors. Wikidata URL/QID forms are normalized before deduplicating entity
identities. No provider calls, gold labels, inferred confidence or benchmark outcomes enter these
encodings. Approval, preview, propagation and undo behavior are unchanged.

## Evaluation to perform with reviewers

Compare the prior design and this matrix using the same mentions and time limit. Counterbalance
order; include dominant-link outliers, evenly divided links, many candidates, overlapping missing
signals, absent records, and distinct entities sharing the same label.

Measure accuracy and time for: identifying why a row was surfaced; finding the most divided current
links; distinguishing candidate availability from uncertainty; identifying rows with both link and
candidate gaps; and finding source evidence for a decision. Also ask participants to explain a
mark in their own words. These are proposed study tasks, not completed user-study results.

Implementation checks cover exact proportions, overlap, rare assignments, small gaps, tail aggregation, unknown
states, sorting, stable identity selection, and filtering. Browser verification uses the live queue
and checks all three categories at the actual narrow panel sizes.

## Curated review and brushable discovery

View 1 has two modes. **Recommended** retains the category-balanced shortlist and its priority
scores. **Explore** exposes MammoTab's eligible recurring mentions before the category cap. This
pool is not the whole corpus: existing eligibility rules still require 5–150 occurrences,
non-generic/non-numeric mentions, sufficient stored prediction coverage, and a review signal.
Source context and repair readiness are assessed only when a task is opened. Other adapters use
the available-task pool and disclose this narrower coverage.

The interaction borrows VISTA's distribution brushing idea, rather than copying its label metrics.
Three horizontal distributions are stacked vertically to fit the 190–220px panel:

| Axis | Quantity | Reading |
| --- | --- | --- |
| Occurrences | Unique task cells | Potential reach, not predicted repair benefit |
| Assignments differ | `100 × (1 − largest linked group / linked cells)` | Difference among linked cells; contextual differences can be legitimate |
| Unlinked cells | `NIL + absent predictions`, in cells | The two mutually exclusive assignment statuses; cache absence does not inflate this axis |

Positive values use logarithmic horizontal axes, fixed to the full pool. Occurrences start at the
pool's minimum count; percentage differences retain the 100% endpoint. Zero has a separate clickable
bucket on the latter two axes, divided from positive values by a scale-break mark. Histogram height
uses square-root task counts (explicitly labeled), preserving rare bins without manufacturing a
uniform distribution. Gray shows the pool, teal shows tasks matching all active filters, with the
same fixed vertical reference. Hover supplies raw task counts and original numeric bin bounds.
Empty bins remain empty.

Candidate-cache presence is a separate three-state visual facet with proportion bars: at least one
stored candidate, no stored candidates in observed evidence, or unknown. The presence state does
not imply complete per-cell coverage. This separates a typically binary cache signal from numeric
unlinked-cell counts. Unknown metric buttons can explicitly select unavailable evidence. Without
a range or unknown-only filter, unavailable values remain included; a numeric range excludes them.

Ranges are inclusive and combine with cache/category filters by intersection. Drag within a
histogram or adjust its handles; keyboard arrows, Page Up/Down and Home/End operate in original
units. Click zero to select precisely zero, or click it again to clear that axis. Double-click
clears one axis; Reset ranges clears ranges, unknown-only selections and the cache facet. Candidate
count stays in the row matrix but is not a discovery axis because the retrieval cap makes many
counts identical. Log/square-root scales are a testable response to skew, not a claim that the
underlying data are evenly distributed.

A live match count communicates filtering. Priority is the default ordering and does not change
with brushing. The current task stays pinned when outside filters or Recommended, without joining
those counts. Loading is incremental in batches of 40; the match count refers to the complete
filtered pool. Mode and ranges survive task loading. Selecting a discovery row loads the entire
original occurrence population; it does not scope a correction to the brush. Lazy opening does
not create a repair boundary, approve suggestions, or apply corrections. Bookmarks can restore
an explored task. Late task-open responses cannot replace a newer task or dataset selection.

Evaluation should compare task-finding speed and metric interpretation at actual panel widths,
including unknown values, zero gaps, correlated ranges, selected tasks outside filters, and users
who return to Recommended. Claims about faster discovery or higher repair benefit require a study.
