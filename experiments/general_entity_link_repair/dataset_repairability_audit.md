# Dataset repairability audit

Offline, no model calls. Gold labels are used here only for auditing. CSV/JSON files are in
[outputs/audit/](outputs/audit/): `dataset_inventory.csv`, `mention_population_statistics.csv`,
`heterogeneous_populations.csv`, `populations_<ds>.parquet`, `context_coverage.json`,
`aida_mapping_validation.json`.

**Definitions.**

- **Occurrence.** One gold-annotated target: a table cell or a text span. BioDivTab header-cell
  targets (617) are excluded from the statistics.
- **Population.** All occurrences sharing a normalized surface string. Two keys are reported:
  - _exact_: whitespace-trimmed;
  - _conservative_: NFKC, case-folded, whitespace collapsed, surrounding quotes/brackets/periods
    removed. Diacritics, inner punctuation, word order and abbreviations are kept.
- **Distinct targets.** Connected components of gold answer sets. A cell's alternative QIDs
  (2T lists up to 30+ per cell) and "NIL or Q…" alternatives therefore don't count as
  heterogeneity.
- **Cross-family heterogeneity.** The distinct targets occur in more than one _source family_.
  Families group augmented or noisy copies of one source table, label-blind, by cell-value
  overlap. A news article is its own family.

## 1. Inventory

|                           | Tough Tables (2T) WD                                                                                                                                                                         | BioDivTab                                                      | AIDA CoNLL-YAGO                                                                                                                             | WikiWiki                                                                          |
| ------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------- |
| Status                    | loaded                                                                                                                                                                                       | loaded                                                         | loaded (Wikidata derivative)                                                                                                                | **blocked**                                                                       |
| Source / version          | Zenodo 7419275, v3.0 (2021-06-30)                                                                                                                                                            | fusion-jena/BiodivTab v0.2 (SemTab 2021 R3)                    | HF `cyanic-selkie/aida-conll-yago-wikidata` rev 577cd1ae; official MPI zip refused scripted download (HTTP 403)                             | S3 objects return 403 AccessDenied; GitHub issue #1 (2024-04-02) reports the same |
| License                   | CC BY 4.0                                                                                                                                                                                    | CC BY 4.0                                                      | annotations CC BY-SA 3.0; Reuters CoNLL-2003 text is under the RCV1 agreement and is redistributed by the derivative (**licensing caveat**) | CC BY-SA 4.0 (docs)                                                               |
| Containers                | 180 tables                                                                                                                                                                                   | 50 tables                                                      | 1,393 articles                                                                                                                              | —                                                                                 |
| Occurrences               | 667,244                                                                                                                                                                                      | 31,468 (30,851 non-header)                                     | 34,923 spans                                                                                                                                | —                                                                                 |
| Target KB                 | Wikidata 2022-05-21                                                                                                                                                                          | Wikidata 2021                                                  | QIDs mapped from 2023 Wikipedia titles                                                                                                      | —                                                                                 |
| NIL                       | 0.55% of cells                                                                                                                                                                               | 0.05% of non-header cells                                      | 20.4% of spans                                                                                                                              | —                                                                                 |
| Source families           | 60                                                                                                                                                                                           | **13** (= 13 collected tables; 37 augmented)                   | 1,393 (1 duplicated-text pair)                                                                                                              | —                                                                                 |
| Authentic context         | Benchmark headers **anonymized** (`col0…`). Real headers and titles recovered for 124/180 tables by label-blind content matching to the 2T GitHub source CSVs (URI columns discarded unread) | Real headers in every table; no captions                       | Full article, headline, CoNLL NER tags                                                                                                      | —                                                                                 |
| Existing imperfect links  | none (C)                                                                                                                                                                                     | 211 interactive-Codex predictions, not reproducible (not used) | none (C)                                                                                                                                    | —                                                                                 |
| Frozen initial links used | context-free Wikidata top-1 lookup                                                                                                                                                           | context-free Wikidata top-1 lookup                             | **REL** (public API, wiki-2019 ED) on the gold spans                                                                                        | —                                                                                 |

**Verified conventions that change results**

- **BioDivTab.** Header cells are CEA targets. Targets are `(table, raw_row, col)` while GT is
  `(table, col, raw_row)`; this was verified by label comparison against Wikidata.
- **2T.** Gold commonly accepts large alternative QID sets. **22 of 60 families span the
  official Valid/Test split**, so derived variants of one source sit on both sides. This study
  splits by family instead (≈25% dev by hash).
- **AIDA mapping.** 400/400 sampled distinct entities resolve to the same QID through live
  Wikipedia (page ID or redirect-followed title). NIL and "title could not be mapped" can't be
  told apart in the derivative; zero rows have a title without a QID.

## 2. Population statistics (conservative key)

|                                          | 2T                       | BioDivTab            | AIDA                |
| ---------------------------------------- | ------------------------ | -------------------- | ------------------- |
| Unique mentions                          | 68,685                   | 1,774                | 10,344              |
| Mentions occurring ≥2 / ≥5 / ≥10         | 36,872 / 24,424 / 7,215  | 970 / 473 / 245      | 4,287 / 1,409 / 560 |
| Occurrences in mentions ≥2               | 635,431 (95%)            | 30,047 (97%)         | 28,866 (83%)        |
| Population size p50 / p90 / p99 / max    | 2 / 10 / 60 / 125,354    | 2 / 17 / 385 / 1,773 | 1 / 6 / 39 / 469    |
| **Heterogeneous populations**            | 1,551 (4.2% of repeated) | **8** (0.8%)         | 594 (13.9%)         |
| … only within one source family          | 1,026                    | 7                    | 23                  |
| … **cross-family**, size ≥5              | 432                      | 1                    | 404                 |
| … mixing NIL and linked targets          | 0                        | 0                    | 218                 |
| Occurrences in heterogeneous populations | 55,320                   | 608                  | 11,809              |

Exact-key figures differ by <5% (see the CSV), so the conclusions don't depend on normalization.

**Augmentation and noise inflate repetition.**

- 2T: 34% of occurrences are in the 41 `tough/misspelled` synthetic-noise tables. One cell
  value recurs 125k times. Two-thirds of 2T's heterogeneous populations are confined to a single
  family.
- BioDivTab: 97% of occurrences are in repeated mentions, but most repetition is copies of 13
  tables.
- 2T context: authentic headers cover 38% of occurrences and 22% of heterogeneous-population
  occurrences. 994/1,551 heterogeneous populations have no authentic header at all.

## 3. What the heterogeneity actually is

- **AIDA: genuine, contextual, cross-document.** This is mostly metonymy between places, states
  and sports teams.
  - `England`: country / national football, rugby and cricket teams.
  - `Pakistan`: cricket team 77× vs country 50×.
  - `Chicago` (7 targets), `Washington` (8 incl. NIL), `World Cup` (13 incl. NIL).
  - Mixed in are organisation acronyms and NIL vs linked conflicts (`Jordan`, `Labour`,
    `foreign ministry`).
  - Readers can usually resolve these from the sentence and headline.
- **2T: real but adversarially constructed.**
  - Homonym place names: `Springfield` (19 targets), `Monticello` (15), `San José`, `Medina`.
    Each is disambiguated by a state/country cell in the same row.
  - Namesakes: `Paul Davis`, `Ben Chapman`.
  - Misspelled copies of the same values: `new yorkk`, `russiaa`.
- **BioDivTab: almost none, and mostly artifacts.**
  - Month vs year: augmentation renamed a `Month` column to `Year`, and the gold switches
    between _September_ and _2015_ accordingly.
  - Rank-level taxa: `Actinobacteria` phylum vs class, distinguished by column.
  - Sequence-specific items: `16S ribosomal RNA` → 99 items.
  - A gold inconsistency: `DC-9-30` → _DC-9_ vs _DC-9-30_ for identical cells.
  - Only `Delaware` (state vs river basin, by column) is cross-family.

## 4. Suitability ranking (observed, not by popularity)

1. **AIDA.** Many cross-document heterogeneous populations, real NIL mixing, authentic context,
   and a realistic contextual linker (REL) available for initial links. Caveats: Reuters text
   licensing, the official files couldn't be fetched by script, and NIL is defined against a
   2010-era KB.
2. **Tough Tables.** Abundant heterogeneity, but it is adversarially designed and partly
   synthetic noise. The anonymized headers turn out not to matter for a strong agent (see the
   baseline results). There are no real existing links, so the initial corpus comes from a weak
   lookup linker.
3. **BioDivTab.** **Deprioritize** for bulk-repair boundaries: 8 heterogeneous populations, 1
   cross-family. It is still useful as a probe of _annotation conventions_, which dominate its
   errors.
4. **WikiWiki.** Not evaluable (access blocked). Even if accessible, its documented format has
   no mention offsets and its links are unverified Wikipedia hyperlinks.

Heterogeneous gold establishes _propagation risk only_. Actual repair opportunities depend on
initial-link errors, measured in the repair results.

**Optional source (feasibility only).** Wikipedia's edit tag `disambiguator-link-added`
(2.73M tagged edits) marks edits that introduce links to disambiguation pages. The human fix is a
later retargeting revision, so naturally occurring (erroneous link, human correction) pairs could
be mined by diffing tagged revisions against later ones in namespace 0. This is the only
candidate source of category-A "naturally occurring" erroneous links found; it was not built.
