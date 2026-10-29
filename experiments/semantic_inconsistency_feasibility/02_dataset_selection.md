# 02: Dataset selection

## Summary

- **Studied:** four datasets. All were already local, so nothing large was downloaded.
  - AIDA-CoNLL, Tough Tables and BioDivTab reuse the Phase 1 imports.
  - **MammoTab 25** comes from the backend's existing DuckDB ingest of the full 2025 release (838,930
    tables). It is the additional dataset the brief allowed for. Its labels come from many independent
    Wikipedia editors, so its provenance is unlike the other three.
- **Strongest candidates for "two independent datasets": AIDA and MammoTab.**
  - Both are real, human-produced annotations over authentic source context, with many independent
    sources.
  - Tough Tables is partly generated from SPARQL queries and partly hand-annotated. Its noisy table
    variants share one gold and are *designed* to be ambiguous.
  - BioDivTab has only 13 original tables (37 augmented copies). Augmented copies are never counted as
    independent evidence.
- **WikiWiki** was considered and is still blocked (S3 403 in Phase 1). No other dataset was
  substituted.

## Dataset records

| | **AIDA-CoNLL** | **MammoTab 25 (10% table sample)** | **Tough Tables (2T-WD v3)** | **BioDivTab** |
|---|---|---|---|---|
| Origin / version | Hoffart et al. EMNLP 2011. Used here: HF derivative `cyanic-selkie/aida-conll-yago-wikidata` (rev 577cd1ae) | Cremaschi et al. ISWC 2025 (MammoTab 25 "full", Zenodo 16562700); local ingest in `backend/data/mammotab25` | Cutrona et al. ISWC 2020; Zenodo 7419275 v3.0 | Abdelmageed et al. SemTab 2021 / OM 2022; GitHub fusion-jena v0.2 |
| Gold process | Two students per mention, conflicts resolved by authors; initial disagreement 21.1%; raw per-annotator labels **not released** | **Automatic**: a cell is a mention only if the *whole cell* is a Wikipedia link; the link target is mapped to a QID. NIL = red link; UNKNOWN = multiple links or extra words (excluded here) | Mixed: SPARQL-generated tables (gold = query URIs) plus real web tables annotated manually from Wikipedia links; DBpedia → Wikidata conversion via sameAs + redirects | Manual, by the authors, against live Wikidata (Sept 2021); several valid candidates may be listed; experts reviewed ~1/3 and found ~1% errors |
| Source context | Full Reuters article text (1996) | Full table rows and headers; **no source page title** in the local copy (the 2022 release had per-page JSON; the 2025 SemTab-format ingest drops it) | Full tables; real headers recovered for 124/180 tables in Phase 1 | Full tables |
| Identifier system | YAGO2 / Wikipedia titles → QIDs (mapping from 2023-03-01 dumps) | Wikidata QIDs | Wikidata QIDs (often several acceptable per cell) | Wikidata QIDs (some `NIL,Q…`) |
| KB snapshot | YAGO2 / enwiki ~2010 for annotation; **QIDs from a 2023 mapping**, so title drift between 2010 and 2023 is baked in silently | enwiki dump date for v25 not stated (2022 release: enwiki 20220720) | DBpedia 2016-10 → Wikidata 20220521 | Wikidata Sept 2021 |
| Units studied | 34,923 mentions (all) | 2,585,625 labeled/NIL cells in 84,123 tables (DuckDB `hash(table_id) % 10 = 0`); 1,599,970 UNKNOWN cells excluded | 667,244 non-header cells | 30,851 non-header cells |
| Independent source families | 1,393 documents → 1,366 families (near-duplicate clustering, 5-gram Jaccard ≥ 0.5; 18 multi-document families) | 84,024 tables with targets. No page provenance; within each candidate group, tables with identical rows for the mention are merged (see 04) | 180 tables → 60 families (Phase 1 value-overlap clustering) | 50 tables → **13 families** |
| Licence | CC BY-SA 3.0 (annotations); Reuters RCV1 agreement for text | AGPL-3.0 on Zenodo (unusual for data); 2022 release CC BY / CC BY-SA (inconsistent) | CC BY 4.0 | CC BY 4.0 data, Apache-2.0 code |
| Augmentation / duplication | Some near-duplicate Reuters stories (18 multi-doc families; Phase 2 found 8 train↔validation near-duplicates) | Wikipedia reuses tables and templates across pages, but this cannot be traced without page IDs | NOISE1/NOISE2 variants of base tables (same gold) | 37 of 50 tables are augmentations; one augmentation, "Disambiguate", deliberately *changes* concepts (e.g. state → river) |
| Prior documented quality issues | Reiss 2020, CrossWeigh, CleanCoNLL (NER layer); Bast et al. 2023 report "outdated ground truth" in AIDA-CoNLL EL | None found (gold quality unaudited) | 2T paper criticises SemTab 2019 gold; changelogs drop entities missing from Wikidata; README: gold may vary across SPARQL executions | ~1% expert-estimated error; no inter-annotator agreement |

Unit counts come from `data/units_summary.json`. Dataset facts come from the papers and records cited
in [related_work_notes.md](related_work_notes.md#h-dataset-facts-verified-from-primary-sources-where-stated).

## Heterogeneous populations (any incompatible answers; before any detector)

| | AIDA | MammoTab sample | Tough Tables | BioDivTab |
|---|---|---|---|---|
| Mention populations (keys) | 10,344 | 936,283 | 68,685 | 1,774 |
| Heterogeneous populations | 594 | 51,357 | 1,551 | **8** |
| Units in heterogeneous populations | 11,809 | 1,015,559 | 55,320 | 608 |

- **Heterogeneity is an upper bound, not a prevalence.**
  - Most of it is expected to be legitimate ambiguity: "Washington", person-name collisions, table
    rows referring to different years.
  - In MammoTab it also includes many short or generic strings. Numeric, date, one-letter and
    placeholder strings are excluded from detection by a frozen rule (`fcommon.is_generic`).

## Why these two are primary

| Dataset | Role | Reason |
|---|---|---|
| **AIDA** | Primary | Human annotation; full context; a known convention debate (metonymy, demonyms); dated provenance available, since its gold titles are 2010 Wikipedia titles and dated revisions can be fetched. |
| **MammoTab** | Primary | Scale; many independent editors and pages; real web tables. Its "annotations" are editorial hyperlinks, not purpose-made annotations, so inconsistency there means *inconsistency in Wikipedia's linking*, inherited by a benchmark. No page provenance: independence can only be approximated. |
| **Tough Tables** | Secondary / negative control | Its ambiguity is largely constructed (homonym tables, misspelling variants), and its gold lists alternatives. |
| **BioDivTab** | Secondary | Only 8 heterogeneous populations in the whole dataset. Any finding there rests on ≤ 13 original tables. |
