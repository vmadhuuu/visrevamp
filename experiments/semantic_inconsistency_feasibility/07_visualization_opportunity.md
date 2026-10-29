# 07: Visualization opportunity

Written after the baseline evaluation (06). No visualization was built.

## Unresolved tasks after the baselines

| Unresolved task | Question the analyst needs answered | Why automation is unreliable here | Why a filtered table is cumbersome |
|---|---|---|---|
| **U1 Cross-population convention comparison** | "Is the *same kind of use* labelled the same way across different mention strings and sources?" Example: club-nationality parentheticals `( Armenia )`, `( Azerbaijan )`, `( Moldova )`, `( Wales )` → national team, `( Romania )` → country. | The relevant attribute, the mention's *use* (club affiliation, dateline, competitor, headline, standings row), is not a column. B3 judged each population separately and called the parentheticals isolated errors. No baseline connected them to Romania's opposite labelling. | A table has one row per mention or per population. Seeing that 5 populations × 1 use × 2 target kinds disagree needs a pivot on a derived attribute, then drill-down into contexts. |
| **U2 Scoping and prevalence** | "Which units are the inconsistent ones, how many independent records do they affect, how sure are we?" | LLMs conflated population size with inconsistent units (2,314-unit claim, 06). Detectors have 20–70% precision. | This is a labeling and estimation problem. A view can show uncertainty, but the bottleneck is adjudication effort, not perception. |
| **U3 Source-page context for table annotations** | "Why does 'Archery' link to *archery at the 2010 Asian Games* here and to *archery* there?" | The determining context (the Wikipedia page holding the table) is absent from the released data. | No representation recovers missing provenance. **This is not a visualization problem.** |

Only **U1** has a plausibly visual component. U2 needs better labels and estimators; U3 needs data
that does not exist locally.

## Concept 1: Convention matrix (populations × use × target kind)

**What it shows.**
- **Rows:** mention populations (keys) grouped into *use classes*. A use class is derived per
  mention from local cues: grammatical role, desk/header, typography such as parentheticals or
  datelines, table column semantics.
- **Columns:** coarse target kinds (country, national team, club, city, venue, NIL, disambiguation
  page, historical state).
- **Cells:** units per (use class × kind), by independent families.
- **Highlighting:** a use class whose units spread over ≥ 2 kinds is highlighted. Selecting a cell
  opens contexts side by side, with dated KB evidence.

**Relationships visible at once:**
- a use class's target-kind distribution;
- the same use across many mention strings;
- independent-source support.

**Interactions that would change reasoning:**
- re-assigning a context to a different use class, which immediately re-splits the matrix;
- accepting a candidate policy (e.g. "club parenthetical → country") and seeing which units it would
  relabel, with a preview and approval (the VisRevamp model).

**Evidence that could demonstrate improvement.** A controlled study with planted and natural
cross-population convention splits. Measure:
- recall of splits found;
- false splits claimed;
- time.

Compare against (a) an SQL+table environment and (b) the B3 LLM analyst given the same derived
use-class column.

**Prior art and novelty.**
- **Neo (CHI 2022)**: hierarchical confusion matrices.
- **Revolt / Structured Labeling**: conventions from disagreement.
- **LabelVizier**: multi-scale relabeling.
- **Profiler**: anomaly-annotated coordinated views.

The encoding is essentially a **pivot table / confusion-matrix variant**. The novelty would be the
*use-class derivation* (computational) tightly coupled to KB-typed targets and policy preview: **a
new integrated workflow, not a new visual encoding**.

**Critical risk.**
- Once the use-class column exists, a sortable pivot table, or an LLM given that column, may find
  the same splits.
- U1 was observed once in AIDA (club parentheticals) and weakly in MammoTab (position abbreviations,
  party branches).
- The 06 evidence does not show the matrix would beat "LLM + derived column".

## Concept 2: Provenance-aware disagreement view (duplicates and KB time)

**What it shows.**
- Units of a population as glyphs, grouped by source family (near-duplicate documents or tables).
- A timeline lane per answer entity: inception, dissolution, redirect history, dated title status.

**What it targets:**
- **T5:** the same record with different labels, e.g. `gold coast` (Chargers vs Titans, founded
  2007);
- **T4:** drift.

**Why it is weak.**
- **T4 had zero confirmed held-out cases.**
- **T5 is detected deterministically:** A2 precision 0.93 on AIDA, explained well by LLMs.
- The anachronism is caught by one Wikidata lookup (Method C and B3 both did).
- **There is no unresolved task left for this view.** It would be dataset analysis with little
  visualization novelty.

## Overall assessment of the visualization contribution

| Question | Concept 1 | Concept 2 |
|---|---|---|
| New visual encoding? | No (matrix / pivot) | No (timeline + grouping) |
| New interaction technique? | Possibly: use-class reassignment with live re-splitting and policy preview | No |
| New computational method coupled to the view? | Use-class derivation + KB typing | Dated KB provenance (exists in prior tools in spirit) |
| New integrated workflow? | Yes, plausibly | Marginal |
| Or mainly dataset analysis? | Partly | **Mostly** |
| Supported by this study's evidence? | **One clear instance** (AIDA club parentheticals), not shown to beat LLM + derived column | **No unresolved task** |
