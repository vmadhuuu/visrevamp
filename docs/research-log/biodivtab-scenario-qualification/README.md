# BioDivTab scenario qualification (2026-10-17)

## Scope and provenance

The [official BioDivTab benchmark](https://github.com/fusion-jena/BiodivTab) contains two
related tables with genuine CSV headers: `0bc67e05a4d14011a2cf3fca2f869495` and
`1d09a099d3964602aca9425adcde89cd`. The first reproduces all 100 rows and headers of
`input_data/data.world/dataworld_10/dataworld_10 (4).xlsx`; the second is a modified copy with
the same original headers. They are two benchmark tables, not independent data sources.
Neither table supplies a caption in the benchmark CSV. No caption or header has been invented.

The mention **Actinobacteria** occurs in 52 official CEA targets across these tables: 26 in
`phylum` and 26 in `class`. The official acceptable links are respectively
[`Q130914`](https://www.wikidata.org/wiki/Q130914) and
[`Q26262282`](https://www.wikidata.org/wiki/Q26262282). This rank distinction is meaningful
even though both cells may occur in the same row and have identical text. The benchmark's 2021
taxonomic choice should be described as its frozen reference, not as a guarantee that all
current taxonomies use the same name or rank.

An offline pass through the existing `OpenAIAnnotationProvider` using model `gpt-5.6-terra`
and prompt `semantic_annotation_v1` produced [52 source-backed predictions](predictions.json).
It received the authentic header and row values, **not** benchmark labels. None of the 52
predicted URIs matches its benchmark target. The returned `label_text` is especially unsafe:
for example, a predicted `Actinobacteria` label accompanied `Q25326`, whose actual Wikidata
item is [Mollusca](https://www.wikidata.org/wiki/Q25326). Other returned identifiers resolve
to [Bacteria](https://www.wikidata.org/wiki/Q10876),
[Analytica software](https://www.wikidata.org/wiki/Q4751143), and
[amber](https://www.wikidata.org/wiki/Q25381). These are observations from one bounded pass,
not a stable error rate. The model's numeric `confidence` is a provider output, not calibrated
confidence.

Concrete instances from the saved pass:

| Table / CSV row | Genuine header | Same source row context | Current predicted URI | Frozen benchmark link |
| --- | --- | --- | --- | --- |
| `0bc67…`, 1 | `phylum` | `Bifidobacteriales`, `Bifidobacterium` | `Q25326` (Mollusca) | `Q130914` |
| `0bc67…`, 1 | `class` | same row | `Q25326` (Mollusca) | `Q26262282` |
| `1d09a…`, 1 | `phylum` | `Bifidobacteriales`, genus `unknown` | `Q10876` (Bacteria) | `Q130914` |
| `1d09a…`, 1 | `class` | same row | `Q4751143` (Analytica) | `Q26262282` |

Thus a single correction to `Q130914` applies to multiple phylum cells across tables and
must **not** reach the visually similar class cells. The class predictions are also wrong, but
fixing them is a separate repair to `Q26262282`. A same-mention rule would cause collateral
damage. The original headers provide useful context; missing context is not the reason a
reviewer is needed.

The previously ingested table `11a0fb6a86ba4fef9dbb904fa851066b` offers a separate,
single-cell error: at CSV row 67 under `taxon_class`, `Mammalia,Rucervus eldii thamin` was
predicted as `Q646488`, whereas its accepted benchmark links include `Q20908359` and `Q7377`.
It does not supply a verified recurring repair population, so it is a diagnosis example only.
Another apparent error in that table, `Mammalia,Dasyprocta leporina` now linked to `Q267132`,
was caused by a recorded `demo-session` repair; its earlier prediction `Q775170` matches the
benchmark. It must not be counted as an automated annotation failure.

## Actual boundary transfer pilot

The [pilot results](boundary-pilot.json) use all 52 predictions as input to the existing local
MiniLM graph and frozen `harmonygnn-r1-v1` inference. The authentic headers and full source
row values were supplied; no benchmark labels were supplied to the graph. All results are
**machine proposals only**, with no authorization or repair applied.

| Human input | Proposed phylum changes | Incorrect class proposals | Remaining unresolved |
| --- | ---: | ---: | ---: |
| One phylum supporting example | 15 / 26 | 7 / 26 | 30 |
| One support and one class counterexample | 1 / 26 | 0 | 50 |
| Phylum supports from both tables | 26 / 26 | 23 / 26 | 3 |
| Two supports and two class counterexamples | 2 / 26 | 0 | 48 |
| Explicit scope `header = phylum`, one support | 15 / 26 | 0 | 37 |
| Explicit scope `header = phylum`, support from each table | 26 / 26 | 0 | 26 |

This is a **transfer limitation**, not a success claim for two-sided boundary learning:
counterexamples prevent harmful proposals but also suppress most valid propagation. The
existing structured header condition plus two human supports does yield the benchmark-aligned
26-cell proposal; the 26 class cells remain unchanged and unresolved by *this* repair. A
counterexample outside a structured condition cannot currently enter the same inference request.
Do not retune HarmonyGNN or thresholds from this one development scenario. First reproduce on
other mentions and a held-out header-rich corpus, then compare frozen policy, header-gated
policy, and any proposed algorithmic change with fixed splits and harmful-change counts.

## Simplified proposed workspace

```text
Find a potential error
  Actinobacteria · 52 target cells · 2 tables
  Phylum and class cells share text; linked IDs disagree with their source context.
  [Inspect an example]

Inspect and correct
  Source table: 0bc67… · row 1
  Headers: phylum | class | order | genus
  Values:  Actinobacteria | Actinobacteria | Bifidobacteriales | Bifidobacterium
  Selected: phylum · current link Q25326 (Mollusca)
  Correct this cell to Q130914 (Actinobacteria, benchmark phylum) [Continue]

Decide where it applies
  One graph of the 52 cells. A mark is a source cell; color shows Proposed / Review /
  Protected. Select a mark to see its original row and real headers in one context card.
  [Teach: This should change] [Teach: This should stay] [Not sure / Defer]
  Optional scope: [Only cells under the genuine phylum header]
  Show the actual change in proposed counts after each action.

Review impact
  If approved: 26 phylum links change to Q130914; 26 class links stay as they are.
  Each line shows table, row, header, before URI and after URI.
  [Inspect exception] [Back to teaching] [Authorize 26 changes]
```

### One complete walkthrough, with computed outcomes

1. **Find.** The reviewer sees the 52-cell opportunity and one real row. They understand that
   the same name occurs under two different rank headers and open the first phylum cell.
2. **Inspect.** The original row shows `phylum = Actinobacteria`,
   `class = Actinobacteria`, and `order = Bifidobacteriales`. Its current URI resolves to
   Mollusca despite the model's misleading text label. The reviewer chooses `Q130914` for
   this phylum cell and continues.
3. **Teach.** With this as a supporting example, the frozen graph proposes 15 phylum cells
   **and seven class cells**. The reviewer sees the class examples and restricts this repair
   to cells under the genuine `phylum` header; the seven harmful proposals disappear. They
   inspect the second table and teach its row-1 phylum cell as another support. The computed
   proposal now contains all 26 phylum cells across both tables, with no class cells.
   Class cells remain unresolved for a later class-specific repair. The counts are from
   `boundary-pilot.json`, not invented interface behavior.
4. **Review.** A proposed consequence list would show 26 actual before → `Q130914` links and
   26 unchanged class links, including both row-1 examples above. The reviewer must still
   inspect and authorize the final set; the offline pilot did not apply it. The class cells
   must not be described as correct or already linked to the target.

The graph should not default to a dense wall of encodings. Show one selected case's source
context, three plain-language proposal states, and one next action. Keep model scores and edge
diagnostics behind an evidence disclosure. The source row is read in the same way in diagnosis,
teaching, and before/after review; benchmark gold stays private in the user workflow.

## Coordinate correction and evaluation boundary

The official target file has 31,468 unique CEA coordinates in `(table,row,column)` order.
The ground-truth file has 33,405 coordinates in `(table,column,row)` order; transposing the
latter matches all 31,468 targets. Of those targets, 617 address row-zero CSV headers. The
current semantic store holds headers as metadata, so 30,851 targets are data-cell eligible.
The manifest now declares the transposition, target filter, and minus-one row translation.
Private references for the eight already imported BioDivTab tables were refreshed from 1,188
CEA + 174 CTA to 2,948 CEA + 174 CTA; prediction annotations and MAmmoTab data were untouched.
This is **not** a claim of a full 31,468-target official BioDivTab evaluation.

## Runtime integration and coordinated workspace

The two source tables and all 52 frozen predictions have now been imported into the normal
runtime. The importer checks each prediction against the original CSV row, mention, and header;
the original model label and rationale remain in annotation evidence. A small source-verified
Wikidata cache resolves display names by URI, so the misleading `Q25326` model label displays
as Mollusca. Benchmark ground truth remains outside the review API. The normal BioDivTab
opportunity and boundary APIs expose the same 52 source-backed cells. The current runtime graph
proposes 21 cells from one phylum support, versus 22 in the offline pilot; this discrepancy is
recorded and no threshold or model has been adjusted to conceal it. With a genuine-header
`phylum` scope and one support from each source table, the normal proposal contains 26 phylum
cells and leaves all 26 class cells unresolved. The normal consequence API reports 26 would
change, 26 unreviewed, zero protected, and zero deferred. No repair was applied.

The current interface is one persistent workspace: a compact Opportunity queue and context ×
annotation matrix, a Source diagnosis panel with authentic headers and entity comparison, the
original graph-based Repair teaching view, and an expandable source-backed consequence list.
Selecting a mark or consequence row updates the same source inspector. The matrix and graph
can be expanded in place; there is no automatic stage navigation. Graph petals use genuine
target headers as display groups when those headers are available and distinct. This changes
visual organization only; inference and evaluation data stay unchanged. Entity selection now
leaves the teaching set empty; the reviewer marks both supports explicitly before making the
26-cell proposal. Screenshots are in `workspace-diagnosis.png`, `workspace-teaching.png`,
`workspace-consequences.png`, and `workspace-unresolved.png`.

## Harder same-header candidate: DC-9-30

The official Wikidata BioDivTab benchmark has 12 CEA targets for the identical mention
`DC-9-30` under the genuine `aircraft_make_model` header, across six tables. The six tables
repeat two distinct source incident rows. Incident `207369` has the accepted link
[`Q221414`](https://www.wikidata.org/wiki/Q221414), the broader Douglas DC-9 family;
incident `202076` has [`Q15627793`](https://www.wikidata.org/wiki/Q15627793), the specific
Douglas DC-9-30 series. Thus a header-only rule cannot reproduce the benchmark distinction.
This is **not yet a qualified repair scenario**: only two unique source rows are present,
the different specificity may reflect benchmark annotation policy rather than a contextual
semantic difference, and no frozen CEA predictions or propagation results have been checked
for these targets. The parallel DBpedia benchmark even labels the second row NIL, reinforcing
the need to inspect reference quality before using this case in a user study. It is a useful
stress-test candidate, not evidence that the current graph solves same-header ambiguity.
