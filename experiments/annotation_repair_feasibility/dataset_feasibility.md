# Dataset feasibility

All figures are computed by `src/audit.py` (outputs in `outputs/audit/*.json`) unless they are
quoted from the dataset papers. "Initial links" are the frozen outputs of the label-blind prior
linker described in §4. They are the annotations being repaired.

## Summary

| | WikiWiki | S2abEL | AIDA CoNLL-YAGO | AIDA → CleanCoNLL | WNED-CWEB (ZELDA) | WNED-WIKI (ZELDA) |
|---|---|---|---|---|---|---|
| Status | **Blocked** (HTTP 403 everywhere; §1) | Loaded | Loaded | Loaded (§3b) | Loaded (§3c) | Loaded (§3d) |
| Container | Wikipedia paragraph | Table cell in an ML paper | Reuters article | same as AIDA | ClueWeb page | Wikipedia article |
| Link provenance | Hyperlinks + spaCy extra mentions; **no link validation** | Two annotators, EL κ ≈ 0.61–0.66 | Expert (Hoffart et al. 2011) | Expert semi-automatic relabeling (Rücker & Akbik 2023) | **Automatic** (Google FACC1), sampled by Guo & Barbosa 2018 | Wikipedia hyperlinks (editors) |
| KB | Wikidata | Papers with Code (archived) | Wikidata (mapped) | Wikidata (mapped) | Wikipedia (ZELDA inventory, 820k) | Wikipedia (ZELDA inventory) |
| Test mentions (ours) | — | 2,828 | 5,614 | 5,614 (5,490 aligned) | 7,324 | 4,806 |
| Usable as repair ground truth | No | Partially | Partially | **Best available** (expert-corrected) | No: automatic, i.e. WikiWiki-like | Partially (editor links, conventions) |

**Text-domain consequence.**
- WikiWiki is inaccessible. Its two closest stand-ins are CWEB (automatically produced gold) and
  WNED-WIKI (gold = Wikipedia hyperlinks, WikiWiki's own first stage).
- Both are among the most frequently evaluated EL test sets in recent work (§0).
- AIDA is additionally scored against CleanCoNLL's expert-corrected links. That is the only
  independent check of a reference in this study.

## 0. What recent entity-linking papers evaluate on

A survey of 15 recent EL / ED papers (2022–2026). Venues and dataset lists were taken from the
papers or their ACL Anthology / arXiv pages; ones we could not open are marked.

| Paper | Venue | Text datasets |
|---|---|---|
| ReFinED | NAACL 2022 (Industry) | AIDA, MSNBC, AQUAINT, ACE2004, CWEB, WIKI, WikiLinksNED, ISTEX; EL: + OKE15/16, Reuters-128, RSS-500, Derczynski, KORE50 |
| TempEL | NeurIPS 2022 D&B | its own Wikipedia-snapshot benchmark |
| ZELDA | EACL 2023 | AIDA-B, TWEEKI, Reddit posts/comments, WNED-WIKI, WNED-CWEB, ShadowLinks (top/shadow/tail) |
| INSGENEL | EMNLP 2023 | AIDA, MSNBC, Derczynski, KORE50, Reuters-128, RSS-500, OKE15/16 |
| SpEL | EMNLP 2023 | AIDA testa/testb, + their AIDA/testc |
| CleanCoNLL | EMNLP 2023 | CoNLL-03 / AIDA (relabeled) |
| Bast et al. (ELEVANT authors), "A Fair and In-Depth Evaluation…" | arXiv 2305.14937 (venue unverified) | AIDA, KORE50, MSNBC-updated, News-Fair, Wiki-Fair |
| ChatEL | LREC-COLING 2024 | KORE50, OKE15/16, Reuters-128, RSS-500, ACE2004, MSNBC, WIKI, AQUAINT, CWEB |
| EntGPT | Knowledge-Based Systems | AIDA, MSNBC, AQUAINT, ACE2004, WNED-WIKI, WNED-CWEB, KORE50, OKE15/16, Reuters-128, RSS-500 |
| OneNet | EMNLP 2024 | ACE2004, AIDA, AQUAINT, CWEB, MSNBC, WIKI, ZeShEL |
| LLMAEL | CIKM 2025 | AIDA, MSNBC, AQUAINT, ACE2004, WNED-CWEB, WNED-WIKI |
| Rücker & Akbik, dual-encoder ED | ACL 2025 | AIDA, ZELDA |
| Li et al., adaptive routing | EMNLP 2025 (Industry) | AIDA, MSNBC, ACE2004, AQUAINT, CWEB, WIKI (from search snippet) |
| LELA | arXiv 2026 | ZELDA (AIDA-B), ZeShEL (secondary source) |
| Polat et al., "Select, Don't Train" | ISWC 2026 | ZELDA |

**Recurrence.**
- AIDA: 13 papers;
- WNED-CWEB: 8;
- WNED-WIKI: 8;
- MSNBC: 8;
- AQUAINT and ACE2004: 6 each;
- KORE50: 5;
- the ZELDA bundle: 4.

**Why CWEB and WNED-WIKI, and not the others.** Repair-by-propagation needs repeated surfaces.
Our counts on the ZELDA test files (mentions whose normalized surface occurs ≥ 2 times):

| Test set | Mentions | Share in repeated surfaces | Notes |
|---|---|---|---|
| WNED-CWEB | 11,116 | 70% | automatic gold; long pages |
| AIDA-B | 4,485 | 80% | already used |
| WNED-WIKI | 6,765 | 37% | hyperlink gold |
| Reddit posts / comments | 704 / 638 | 30% / 32% | small |
| TWEEKI | 860 | 32% | small |
| ShadowLinks (3 splits) | ~900 each | 0% | one mention per document by design |

- MSNBC (656 mentions), AQUAINT (727) and ACE2004 (257) are too small for 5-trial pools.
- TweetNERD needs tweet hydration through the X API.
- MedMentions and BC5CDR are biomedical with UMLS / MeSH KBs. They are a different study.
- **MSNBC vs. ELEVANT's `msnbc-updated`** is a second small corrected-reference pair, and a
  candidate for a later robustness check.

**Annotation-error literature using these datasets.**
- CleanCoNLL (EMNLP 2023): AIDA / CoNLL-03.
- Jha, Röder & Ngonga, "All That Glitters Is Not Gold" (ESWC 2017, EAGLET): 13 benchmarks
  including the N3 sets and KORE50.
- Bast et al. (ELEVANT): AIDA NIL gold that is now linkable; MSNBC inconsistencies.
- We found no dedicated noise study of WNED-CWEB / FACC1.

## 1. WikiWiki (highest priority): blocked

**Access: every route tried (2026-10-27).**
- `src/wikiwiki.py check` returns 403 for `test_seen_entities.jsonl`, `test_unseen_entities.jsonl`,
  `glossary.tsv.zip` and `train.jsonl.zip`. The record is in `outputs/wikiwiki/access_check.json`.
- S3 endpoint variants:
  - virtual-hosted and path-style: 403 (`AccessDenied`);
  - `us-east-1`: 403;
  - `us-west-2` and dualstack: 301 back to the bucket;
  - website endpoint: 400;
  - `ListObjectsV2`: 403;
  - `aws s3 ls s3://wiki-wiki/ --no-sign-request`: `AccessDenied`.
  The bucket exists but is no longer public.
- The Wayback Machine CDX API has no capture of `wiki-wiki.s3.amazonaws.com/*` or
  `s3.amazonaws.com/wiki-wiki/*`.
- Hugging Face dataset search (`wikiwiki`, `wiki-wiki`, `wiki_wiki`) finds nothing relevant.
  Kaggle and Zenodo searches also found nothing.
- GitHub:
  - the two forks (`fork-the-planet/…`, `kjdskoi/…`) contain only `download_data.sh`;
  - code search for the bucket URL and file names finds only the original repo;
  - issue #1 (2024-04-02, "403 Forbidden") is open with 0 comments.
- **Remaining routes.** E-mail the authors (Amazon), or reconstruct a WikiWiki-like sample from a
  Wikipedia dump. ZELDA train is already a Wikipedia-hyperlink corpus of this kind, and we use it
  to fit the CWEB / WNED-WIKI prior linker.

**Provenance (paper, §3).**
- Links are Wikipedia hyperlinks mapped to Wikidata IDs. Because "hyperlinks are incomplete",
  additional mentions are detected with spaCy, following Yao et al. 2019.
- Types are the Wikidata instance-of/subclass-of values. For humans, occupation is used.
  Entities without types are discarded.
- Splits:
  - train: 10 M documents, 38.7 M mentions;
  - test (seen): 5 K documents, 19.3 K mentions;
  - test (new entities): 5 K documents, 6.4 K mentions.
- The only human check is of **types**: 443 type labels from 200 contexts, judged 85% precise.
  **Entity links were not validated.**

**Structural issues visible from the documented format** (README example).
- `mention2entity` is a dict keyed by surface string. Repeated occurrences of a surface in a
  paragraph therefore collapse to one entry, with no offsets.
- A single surface can map to a *list* of QIDs, so mention identity is ambiguous by construction.
- Different surfaces can map to the same QID (`Golden Triangle` and `downtown Pittsburgh` →
  Q11331506).
- `entity2type` lists every type of the entity, not the type relevant in context. The paper itself
  filters types per document for pre-training.

**Limitations as repair ground truth.**
- The links are unverified automatic expansion: exactly the kind of annotation one would repair,
  and therefore not usable as gold.
- A WikiWiki study needs a fresh, blinded human adjudication set before any accuracy claim.

**Ready to run.**
- `src/wikiwiki.py audit` and `src/wikiwiki.py sample --size 3000` stream the documented schema.
  They compute:
  - multi-QID entries;
  - surfaces not found verbatim and surfaces occurring more than once;
  - ambiguous surfaces;
  - cross-paragraph entities;
  - multi-type and rare-type mentions;
  - seen-entity overlap.
- The sampler draws an equal-quota stratified sample (ambiguous surface / rare type / multi-type /
  frequent surface / unseen entity / other). It reports full-corpus vs. sample stratum shares so
  estimates can be reweighted.
- The parser is unit-tested on the README example. **No WikiWiki statistics are reported here,
  because none were measured.**

**What would unblock it.**
- Ask the authors (issue #1 or e-mail) for a working link.
- Or rebuild a WikiWiki-like sample from a Wikipedia dump with the paper's recipe. That would be a
  reconstruction and must be labelled as such.

## 2. S2abEL

**Provenance (paper §3.2).**
- Tables and cell types are bootstrapped from SegmentedTables. During annotation, 15% of the
  cell-type labels were changed.
- Two in-house annotators linked cells to Papers with Code, using a 2022/07 dump.
- Candidate suggestions were shown, but annotators were told to search PwC before choosing outKB.
- EL agreement reached κ = 0.66 in the training rounds and κ = 0.606 in a post-hoc check on 5 tables.
- Official protocol: cross-domain folds, with image classification fixed as validation and each
  remaining topic as test in turn.

**Released data.**
- 8,429 EL cells in 303 papers, 11 topics.
- 3,610 cells (42.8%) are outKB (`pwc_url = "0"`).
- 277 distinct inKB targets.

**Our split.**
- One fixed topic split, so thresholds could be frozen on dev:
  - test: `sem_seg, nli, speech_rec, text_class` (2,828 cells);
  - dev: `img_gen, mt` (666);
  - train: the rest (4,935), used only to fit the prior linker.
- Topics were assigned by cell count before any label analysis. **This deviates from the official
  10-fold protocol.**
- No paper or identical table appears in two splits.
- Of test linked cells, 57% refer to an entity seen in train; only 17% of test surfaces were seen.

**KB drift.**
- Papers with Code is shut down; the live site redirects to Hugging Face.
- We use the community archive `pwc-archive/{methods,datasets}` (HF revisions `fd7c1cd6`,
  `994583626`). It has 23,733 entries, including spam rows that we leave uncurated.
- Only **237 of 277** gold targets are in the archive. Missing examples include
  `method/densenet`, `method/batch-normalization` and `method/deeplab`.
- On test, 13% of linked cells (135) have a gold target missing from our KB snapshot. No
  retrieval-based method can propose these targets; a reviewer can.

**Repair-relevant structure (test, exact surface key).**

| | value |
|---|---|
| Initial (prior-linker) accuracy | 0.570 (1,217 wrong of 2,828) |
| Error kinds | missed link 697 · wrong entity 300 · gold missing from KB 135 · spurious link 85 |
| Populations of size ≥ 2 / ≥ 5 | 435 / 91 (1,710 cells) |
| Cross-paper populations ≥ 2 | 163 |
| Heterogeneous-gold populations ≥ 2 | 50 |
| Wrong cells inside *repeated* error patterns (same surface, same wrong label, same fix, n ≥ 2) | **837 of 1,217** (223 patterns, 107 cross-paper, max 21) |
| Populations mixing wrong and correct links | 29 (75 correct cells at risk) |
| Within-table gold "conflicts" (same surface, same table, ≥ 2 targets) | 12 groups / 36 cells |

**Interpretation.**
- Errors are highly repetitive, so propagation has room.
- Collateral risk is low: few populations mix right and wrong links.
- The "conflicts" are mostly legitimate: `en→de` refers to WMT 2015 and WMT 2016 test sets in
  different columns; `test` refers to SICK vs. SNLI.

**Limitations as repair ground truth.**
- Moderate EL agreement (κ ≈ 0.6).
- Variant-vs-parent conventions are not stated. For example, `Li-GRU` is linked to `GRU`, while
  many variants are NIL.
- Granularity inconsistencies (`pascal-voc` vs. `pascal-voc-2007` for the same VOC class-name
  cells across tables).
- KB drift.
- Table-only context in our build. The paper's BM25 context sentences need the raw paper text,
  which the release does not include.

## 3. AIDA CoNLL-YAGO (text substitute)

- Reused from `../general_entity_link_repair`. The HF Wikidata mapping is revision `577cd1ae`.
- Splits: AIDA train (train, prior linker only), testa (dev, 5,916), testb (test, 5,614).
- No duplicate document texts exist across splits.
- 56% of test surfaces were seen in train.

| (test) | value |
|---|---|
| Initial (prior-linker) accuracy | 0.605 (2,217 wrong) |
| Error kinds | missed link 1,593 · wrong entity 573 · spurious link 51 |
| Populations ≥ 2 / ≥ 5 | 941 / 222 (4,112 mentions) |
| Heterogeneous-gold populations ≥ 2 | 125 |
| Wrong mentions in repeated error patterns | **1,476 of 2,217** (440 patterns, 256 cross-document, max 23) |
| Populations mixing wrong and correct links | **84 (475 correct mentions at risk)** |
| Within-document same-surface different-gold groups | 109 groups / 354 mentions (e.g. `england`: country vs. cricket team in one article) |

**Interpretation.**
- AIDA has both repetition and real collateral risk: contextual metonymy inside populations and
  even inside documents.
- This is the condition under which a repair boundary *could* matter.

**Limitations.**
- The gold encodes 2010-era YAGO/Wikipedia conventions (NIL relative to that KB; metonymy rules).
- The prior study found suspected gold inconsistencies in 40 of 72 reviewed populations. They are
  unverified.

## 3b. AIDA re-referenced against CleanCoNLL (`aidaclean`)

- **Source.** github.com/flairNLP/CleanCoNLL at commit `bedc569f`. The masked annotation files
  keep the Wikipedia column; tokens are masked for licence reasons.
- **Alignment** (`src/cleanconll.py`), per document:
  - CleanCoNLL NER spans are aligned to our AIDA mentions on the sequence of redirect-resolved
    targets;
  - equal-length mismatching runs with equal token counts are paired.
- **Coverage.**
  - Test: 5,490 of 5,614 mentions aligned (97.8%); 124 keep the AIDA reference.
  - Dev: 5,828 of 5,916 aligned.
  - 288 test mentions differ only by a Wikipedia rename (same QID) and are not counted as changes.
- **Changes on test: 257 mentions (4.6%).**
  - NIL → entity: 172, e.g. `Turkey` ×8, `U.N. General Assembly`, `US`;
  - entity → entity: 84, e.g. `Kansas City` city → Chiefs; `Taiwan` → Taiwan (island);
    `Englishman` English people → England;
  - entity → NIL: 1.
  - Some entity → entity changes are Wikipedia-era article splits, e.g. `OAKLAND` Oakland
    Raiders → Las Vegas Raiders.
  - The changes are in `outputs/cleanconll/changes.jsonl`.
- **What it does to the study.** On the full test pool the number of initial errors rises from
  1,547 to 1,684. Mentions, initial links, KB and embeddings are identical to `aida`; only the
  reference and the simulated reviewer change.
- **Limitations.**
  - CleanCoNLL's own focus was NER labels; its link corrections are a by-product of that process.
  - Kim Do Hoon and Tallinna Pank remain NIL in CleanCoNLL.

## 3c. WNED-CWEB (`cweb`, from ZELDA)

- **Source.** ZELDA (Milich & Akbik, EACL 2023), `zelda_full.zip` from nlp.informatik.hu-berlin.de
  (477 MB; Last-Modified 2023-02-10).
  - Test set: 320 ClueWeb12 pages, 11,116 mentions.
  - The gold is Google's automatic FACC1 Freebase annotation mapped to Wikipedia, sampled by
    difficulty bracket (Guo & Barbosa 2018). **No human verification of the links is
    reported.**
- **Our build** (`build_corpora.build_zelda`).
  - Documents are split dev/test 30/70 by a hash of the document id only: test 7,324 mentions in
    215 pages.
  - The prior linker is fitted on ZELDA train (Wikipedia hyperlinks; 95k sections). Candidates
    are its top 7 per surface plus NIL.
  - KB: ZELDA's 820,433-entity inventory (title + first-sentence description).
  - There are no NIL gold labels and no NER tags; the text adapter uses the constant
    `mention` as column header.

| (test) | value |
|---|---|
| Initial (prior-linker) accuracy | 0.670 (2,415 wrong) |
| Error kinds | wrong entity 1,895 · missed link 520 |
| Candidate recall | 0.818 |
| Populations ≥ 2 | 1,132 (4,875 mentions) |
| Wrong mentions in repeated error patterns | **1,631 of 2,415** (349 patterns, max 34) |
| Populations mixing wrong and correct links | 96 (422 correct mentions at risk) |
| Within-document same-surface different-gold groups | 14 / 86 mentions |

- **Interpretation.** CWEB has the most repetitive errors of any dataset here. That is where
  propagation has the most room, and where blanket same-surface propagation does the most damage
  (33 links at 50 judgments).

## 3d. WNED-WIKI (`wnedwiki`, from ZELDA)

- **Source.** The ZELDA zip; 319 Wikipedia articles, 6,765 mentions. The gold is the editors'
  hyperlinks, sampled by difficulty bracket.
- **Our build.** As for CWEB: test 4,806 mentions in 227 articles.

| (test) | value |
|---|---|
| Initial (prior-linker) accuracy | 0.747 (1,217 wrong) |
| Error kinds | wrong entity 1,120 · missed link 97 |
| Candidate recall | 0.921 |
| Populations ≥ 2 | 562 (1,610 mentions) |
| Wrong mentions in repeated error patterns | **274 of 1,217 (23%)** (102 patterns, max 17) |
| Populations mixing wrong and correct links | 144 (268 correct mentions at risk) |
| Within-document same-surface different-gold groups | 83 / 200 mentions |

- **Interpretation.** WNED-WIKI errors are mostly one-offs, and same-surface populations are
  often genuinely heterogeneous. Examples include `haifa` city vs. club and `hungary` country vs.
  speedway team in one article. Propagation of any kind adds little there (see
  `research_decision.md`, Q2).

## 4. Frozen initial annotations (what is being repaired)

- A context-free **prior linker** fitted only on the training partition:
  1. normalized surface → most frequent training target, NIL included;
  2. S2abEL only: conservative surface key (citation markers and parentheticals stripped), then
     KB exact name;
  3. otherwise NIL.
- All mentions of one surface receive the same initial label. That makes every population a clean
  "one current label, possibly several correct labels" repair problem.
- These errors are real system errors, not injected noise, but they are **not naturally occurring
  human annotation errors**.
- They resemble automatic-expansion annotations (WikiWiki's spaCy step) more than curated gold.
- Absolute repair leverage is inflated relative to repairing a strong contextual linker. The prior
  study found AIDA leverage shrinks sharply when the initial links come from REL.

## 5. Adjudication queues (blinded; not yet adjudicated)

`outputs/adjudication/{s2abel,aida}_queue_blinded.jsonl`:
- 60 items each: 30 suspicious and 30 matched controls, with the same type tag and
  population-size band.
- Shuffled, with no suspicion flags and no initial label. The unblinding key is in
  `*_queue_key_DO_NOT_SHOW_REVIEWERS.jsonl`.
- Suspicion sources:
  - S2abEL: gold missing from the KB snapshot (18), deviates from its surface majority (12);
  - AIDA: within-document conflict (13), deviates from surface majority (17).

- Queues were also built for:
  - `cweb`: 8 within-document conflicts, 22 deviating from the surface majority;
  - `wnedwiki`: 16 within-document conflicts, 14 deviating from the surface majority.
- For AIDA, CleanCoNLL already provides an independent expert reference (§3b), so no separate
  `aidaclean` queue was built.

**No human has adjudicated these items. Every accuracy figure in this study is relative to the
reference labels (CleanCoNLL for `aidaclean`).**

## 6. Re²-DocRED

Not investigated. The brief makes it conditional on encouraging evidence from the first
datasets. The evidence for boundary teaching specifically was not encouraging (see
`research_decision.md`).
