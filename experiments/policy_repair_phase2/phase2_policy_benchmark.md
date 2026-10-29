# Phase 2 semantic-policy benchmark

Question: can explicit, reusable semantic policies stop an autonomous agent from making incorrect
corpus-level repairs, and what does human specification add?

## 1. Phase 1 audit

Independent re-implementation: [src/audit_phase1.py](src/audit_phase1.py) →
[outputs/phase1_audit.json](outputs/phase1_audit.json).

**Numbers reproduced from the raw outputs**

| | B1 correct / 40 | B2 fixed / broken / wrong→wrong |
|---|---|---|
| AIDA | 27 | 13 / 6 / 3 |
| Tough Tables | 39 | 122 / 0 / 11 |
| BioDivTab | 22 | 19 / 0 / 28 |

All match the Phase 1 reports.

**Target vs affected-set attribution.** A non-gold-correct repair is a *target* error when the
proposed QID is gold-acceptable for no occurrence of the population. It is an *affected-set*
error when the QID is right for some occurrences but this one was wrongly included.
- 47 of the 48 non-gold-correct repairs are **target** errors: Zairean 5, St Louis 2,
  England 1, voicee 11, Delaware 28.
- **1 is an affected-set error**: AIDA `Costa`. The footballer was the right target for the other
  Costa mentions, but the agent also included the headline mention, which gold marks NIL.
- **Correction to Phase 1:** "0 scope errors observed" should read 1.

**Contamination**
- **AIDA documents.** 37 near-duplicate pairs (token Jaccard ≥ 0.8), all templated sports
  tables. 8 cross train↔validation and 2 sit within validation. 2 within-test pairs could have
  double-counted in Phase 1's held-out set (minor).
- **Tough Tables families.** One family is under-merged: dev table `85NMVD7U` has 0.78
  containment with held-out `FNPV259X`, plus 4 more pairs ≥ 0.5. Phase 1 ran one dev link task on
  it. Prompts were never tuned on dev, so the practical effect is nil.
- **BioDivTab families.** Clean (maximum cross-split containment 0.02).
- **Phase 1 AIDA dev (testa).** No agent ever ran on it. One testa population (`portugal`) was
  *selected* using gold heterogeneity, but its outputs were never generated or inspected.

**Reproducibility.**
- Re-running the control agent on Phase 1's `zairean` population did *not* reproduce Phase 1's
  5 broken links; it deferred instead.
- Independent replicates of A and of C on all 26 confirmatory populations produced **identical
  final links** (0/165 disagreements each), despite different text, timing and cost
  ([outputs/eval/aida_testa.replicates.json](outputs/eval/aida_testa.replicates.json)).
- So the `zairean` change is best attributed to the **prompt/schema difference** (Phase 2 adds a
  `policy_questions` slot; see §5), not to sampling noise. Population-level decisions look stable
  across runs. Prompt wording, however, can flip a whole population.

## 2. Split (grouped by document, surfaces tracked)

| Role | Data | Gold use |
|---|---|---|
| Policy development | AIDA **train** (946 docs) | Read to write policies (C), choose examples (D) and build the inference sample (B) |
| **Confirmatory evaluation** | AIDA **testa** (216 docs), minus the 6 docs that near-duplicate train or another testa doc, minus `portugal` | Scoring only, after every condition had run |
| Exploratory replication | AIDA **testb** populations from Phase 1 (`zairean`, `england`, `pakistan`, `costa`, `washington`, `st louis`) | Already inspected in Phase 1, so *not confirmatory* |
| Not run | Tough Tables, BioDivTab | See §6 |

**Evaluation populations.** 26 testa populations, 176 occurrences in 75 documents. They were
selected **label-blind** before any gold was seen, by category detectors that use only surface
form, desk topic and the Wikidata type of the top label-search hit
([src/select_eval.py](src/select_eval.py); selection hash in
`outputs/eval/populations.frozen.sha256`).

| Category | Candidates in testa | Selected | Populations |
|---|---|---|---|
| P1 sports metonymy | 145 | 16 | benin, montreal, sweden, czech republic, gloucestershire, warwickshire, hong kong, baltimore, oakland, bulgaria, moscow, tunbridge wells, northern ireland, sarajevo, london, el salvador |
| P2 demonym | 47 | 5 | haitai (detector false positive: a company), libyan, panamanian, rwandan, turkish |
| P3 historical state | **2** | 2 | yugoslavia, nagorno-karabakh |
| Control (no detector) | 279 | 3 | rugby union, amsterdam, federal reserve |

- Two detector false positives (`muralitharan`, `nationsbank`) were removed by tightening the
  type rules *before* any gold was viewed.
- `haitai` survived and is kept, not hand-edited.
- **P3 can't support quantitative conclusions** (2 populations in all of testa).

## 3. Policies, all from train evidence

**Train statistics behind the sports-metonymy policy** ([outputs/dev_evidence/](outputs/dev_evidence/)):

| Context (136 place-vs-team populations, 3,428 occurrences) | → team | → place |
|---|---|---|
| Datelines | 1 | 340 |
| Athlete nationality "( Country )" (sports desk) | 11 | 106 |
| Scores / standings rows (sports desk) | 251 | 27 |
| Match verbs / opponents (sports desk) | 87 | 19 |
| "Country ⟨role⟩" modifiers (sports desk) | 26 | 13 (unresolved) |
| Non-sports articles | 20 | 593 |

**Policy objects** (`policies/explicit_v2/`, schema [policy_schema.json](policy_schema.json)):

| Policy | Category | Evidence | Content (abridged) |
|---|---|---|---|
| sports-metonymy v2 | metonymy | strong | Place names naming a competing side → that side's team. Exceptions: datelines, athlete nationality, venues, non-sports news. "Country ⟨role⟩" is marked unresolved (prefer team, low confidence). |
| demonym-nationality v3 | metonymy | moderate | Demonyms → country. An unnamed individual referred to by demonym → NIL; explicit language references → the language. |
| geopolitical-name-resolution v1 | historical | **weak** (2 train populations) | Link the item for the English Wikipedia article the name resolves to; don't pick a period state by date. |
| nil-reference-kb v1 | NIL | moderate | NIL = absent from English Wikipedia ca. 2010. Link only items with an English Wikipedia article. |
| event-edition-granularity | granularity | none | **Unresolved**: train gold is inconsistent (World Cup: edition 8 vs series 3; Olympic: series 20 vs 1996 Games 9). Never shown to agents. |

**Version history.** `demonym-nationality` v2 and v3 and `sports-metonymy` v2 replaced
illustrative words that happened to be evaluation surfaces ("Rwandan", "Turkish", "Moscow").
This was done *before any run*; v1 stays on disk with provenance notes.

## 4. Leakage controls

- No testa or testb gold, no Phase 1 adjudication and no failure explanation appears in
  agent-visible text. Categories were chosen *because of* Phase 1's exploratory findings, but
  their content comes only from train.
- A scan of every condition prompt for evaluation surfaces (enforced by a test) finds only
  `yugoslavia`, in B and D. It is the sole historical-state evidence in train and is flagged as a
  seen surface.
- The D example contexts were re-selected (v3) to exclude incidental co-mentions. A train results
  line had contained "Czech Republic", "Baltimore" and "Oakland".
- **Input bug, fixed before any evaluation.** B's v1 inference sample and D's v2 examples were
  truncated at 260 characters, dropping the mention from some long tables; the agent itself
  noticed. Rebuilt centred on the mention (B v2, D v3). Inference v1 is kept, unused.
- All agent-visible inputs are hashed in `outputs/frozen_inputs.sha256`.

## 5. Conditions (same model, tools, retrieval, frozen REL links, populations)

| | Agent-visible addition to Phase 1's `repair_v1` prompt (verbatim base) |
|---|---|
| A | none (control) |
| B | 19 conventions the agent inferred beforehand from 51 annotated train occurrences plus corpus metadata, with types factual / dataset convention / unresolved / insufficient reference ($0.43, frozen in `policies/inferred_v2/`) |
| C | the 4 explicit policies |
| D | 13 corrected train examples, no rule text |
| E | instruction to raise `policy_questions` and defer materially affected occurrences |
| F | no LLM: deterministic application of sports-metonymy and nil-reference-kb ([src/rule_baseline.py](src/rule_baseline.py)) |
| E+oracle | **policy-oracle diagnostic**: where E raised a material question, C's links are substituted. *Not a human response.* |
| X | exploratory probe on `zairean` only: a policy that deliberately contradicts AIDA gold |

- **Shared output schema.** All conditions share one schema: Phase 1's plus `policy_questions`,
  with the tail line "Always return policy_questions (an empty list if none)". This makes A
  differ slightly from Phase 1's agent. The difference turned out to matter (exploratory
  `zairean`: A deferred instead of relinking).
- **Cost.** Phase 2 total, every paid call: [outputs/cost_ledger.jsonl](outputs/cost_ledger.jsonl).

## 6. Why Tough Tables and BioDivTab were not run

- **Tough Tables.** Phase 1 found no convention failures beyond one population (`voicee`), with
  0 links broken, so there is no policy question to test. Spending the capped budget on AIDA buys
  more evidence.
- **BioDivTab.** Its convention cases (compound cells, river vs basin) each sit in a single
  source family. Any policy written from "development" rows would come from augmented copies of
  the evaluation table, so no clean confirmatory split exists. This is documented, not run.
