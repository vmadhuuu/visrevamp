# Annotation-repair feasibility: does boundary teaching generalize beyond semantic tables?

An isolated research experiment. It imports backend code read-only and modifies no application
code.

**Start with [research_decision.md](research_decision.md) (verdict: PIVOT).** The follow-up
experiment on *which items to verify* is in [w1a_selection.md](w1a_selection.md)
(`src/selection.py`, free methods only). The strong-linker (ReFinED) follow-up and the GO / PIVOT / NO-GO
call are in [w1b_refined.md](w1b_refined.md). Track A (where human knowledge adds value beyond
ReFinED: conventions, reference authority, LLM examples vs conventions) is in
[track_a_human_knowledge.md](track_a_human_knowledge.md). Then read:
- [dataset_feasibility.md](dataset_feasibility.md)
- [failure_taxonomy.md](failure_taxonomy.md)
- [baseline_comparison.csv](baseline_comparison.csv)
- [boundary_ablation.csv](boundary_ablation.csv)
- [qualitative_cases.jsonl](qualitative_cases.jsonl)
- `figures/`

**Scope of the evidence.**
- WikiWiki is inaccessible (HTTP 403 on every route tried; `dataset_feasibility.md` §1).
- Datasets used:
  - **S2abEL** (scientific tables);
  - **AIDA CoNLL-YAGO** (news), also scored against **CleanCoNLL**'s expert-corrected links
    (`aidaclean`);
  - **WNED-CWEB** (web pages, automatic FACC1 gold) and **WNED-WIKI** (Wikipedia hyperlink
    gold), both from the ZELDA bundle.
- The text sets were chosen from a survey of what recent EL papers evaluate on
  (`dataset_feasibility.md` §0).
- Human feedback is **simulated from reference labels**; no human study was run.
- Scoring uses the reference labels. CleanCoNLL is the only independently corrected one; the
  adjudication queues are built but not adjudicated.

## Phase 0: how the existing VisRevamp boundary works

File references are to `backend/app/boundary_graph/` unless stated otherwise.

**Features (`features.py`, `representation.py`).** A whitelisted case (mention, column header,
header row, row values, caption, table name, current prediction, candidates) becomes five
channels:
- semantic: MiniLM ONNX on "Mention / Column / header: value / caption / name";
- schema: TF-IDF of headers;
- candidate;
- prediction;
- lexical: character n-grams.

The fused vector uses weights 0.50 / 0.20 / 0.15 / 0.10 / 0.05.

**Graph (`graph.py`).**
- One graph per population, i.e. the same dataset, task and normalized surface.
- Exact k-NN with k = 15. Edge i–j requires:
  - both cases have context;
  - semantic cosine ≥ 0.45, *or* schema cosine ≥ 0.65 with named headers;
  - fused cosine ≥ 0.35.
- Edges are symmetrized with max. The thresholds are code constants.

**HarmonyGNN (`harmony_model.py`, `harmony_core.py`).**
- An edge-gated GCN with attention, trained *offline* with masked teacher–student
  self-supervision (`reproduce/step2_train_harmony.py`). The backend only runs inference from a
  frozen, checksummed checkpoint.
- Scoring: `cos(z, mean z_pos) − cos(z, mean z_neg)`, i.e. a nearest prototype on the GNN
  embedding.
- R1 gates decide which candidates change:
  - one-sided: the strongest product-weight path to a positive must be ≥ 0.85, and dominance
    ≥ 0.9;
  - two-sided: additionally local share ≥ 0.95 and relative support ≥ 0.94.
- Deferred cases never enter inference; they are excluded only in the consequence scope
  (`sim/scope.py`).

**Scope.**
- A `RepairBoundaryVersion` stores intent, positives, counterexamples, explicit
  include/exclude/defer, and structured conditions (row value, header, type, surface, table).
- Natural-language intent is never executed.

**Benefit and damage.** `sim/metrics.py`; gold is used only offline. Previews are gold-free
consequence counts.

**Task-independent:** the graph builder, prototype scoring, path connection, R1 gates and the
"change only unreviewed members" rule.
**Table-specific:** the schema channel, header/row conditions, row-pair context.
**Entity-linking-specific:** candidates, NIL state, prediction channel.

**Adapter used here for text (AIDA, CWEB, WNED-WIKI).** NER tag (AIDA) or the constant
`mention` (ZELDA) → column header; left/right context → row values; document title → caption.

**What this study found about the graph.**
- On every dataset, every evaluated population graph was fully connected.
- **Every** candidate C withheld failed the 0.85 fused-similarity path gate
  (`outputs/c_gate_diagnostic.json`).
- The GNN embedding never changed a decision (C2 ≡ Cx in `boundary_ablation.csv`).

## Arms

| Arm | What it gets | Implementation |
|---|---|---|
| A | No human input. Mentions + context + current label + KB candidates; audit, then verifier | `src/llm_arms.py`, `prompts/A_*_v1.txt` |
| A+B | A, then the reviewer's direct corrections on the seeds | `src/llm_arms.py:with_direct` |
| B | Reviewer corrections on the seeds only | `src/methods.py:direct` |
| C1/C2/C3 | Backend graph + HarmonyGNN + R1 (pos / pos+neg / pos+neg+seed-consistent scope) | `src/methods.py:visrevamp` |
| Cx | Same graph and gates, fused-feature prototype, **no GNN** | same |
| C3o | C3 + simulated-oracle bulk authorization (+1 judgment per population) | `src/evaluate.py:oracle_authorization` |
| D0 | Majority seed target applied to the whole surface population | `src/methods.py:blanket` |
| D1p / D1g | MiniLM cosine ≥ τ; same surface / any surface with the same current label | `src/methods.py:emb_threshold` |
| D2 / D2n | Label spreading on a global k-NN (k = 10) MiniLM graph; pos / pos+neg | `src/methods.py:knn_lp` |
| E | LLM infers rule, exceptions and scope from the **same seeds**, then applies them | `src/llm_arms.py:run_E`, `prompts/E_rules_v1.txt` |

**Controls.**
- Label-blind pools: `src/protocol.py`, seed 2026.
- Nested, label-blind seed order; 5 trials (`configs/experiment.json`).
- D thresholds calibrated on dev only and frozen (`outputs/calibration_frozen.json`).
- C thresholds are the backend's frozen constants.
- Seeds are counted as direct, never as propagated.
- Gold paths are guarded (`common.assert_no_gold_path`).
- Prompts contain no reference labels except the simulated reviewer's verdicts on the seeds.

## Layout

```
configs/experiment.json        splits, seeds, budgets, LLM model/prices/$10 cap
prompts/                       versioned LLM prompts (A audit, A verify, E rules)
src/common.py                  paths, gold guard, budget-capped cached LLM client + ledger
src/build_corpora.py           S2abEL, AIDA, ZELDA CWEB/WNED-WIKI -> shared mention schema, prior-linker initial links
src/cleanconll.py              AIDA re-referenced against CleanCoNLL ('aidaclean'): alignment + gold
src/features.py                Wikidata KB enrichment (AIDA), backend runtime features, MiniLM embeddings
src/audit.py                   dataset audit + blinded adjudication queues (reads gold)
src/protocol.py                pools, seed order, simulated reviewer
src/methods.py                 arms B, C*, D*
src/llm_arms.py                arms A and E (paid)
src/evaluate.py                metrics, dev calibration, free-arm runner
src/evaluate_llm.py            scores A / A+B / E from logged outputs; A residual analysis
src/taxonomy.py                failure-category prevalence and recurrence
src/gate_diagnostic.py         which HarmonyGNN/R1 gate withholds C's candidates
src/qualitative.py             qualitative_cases.jsonl
src/aggregate.py               baseline_comparison.csv, boundary_ablation.csv, figures, graph diagnostics
src/wikiwiki.py                WikiWiki access check, streaming audit, stratified sampler (blocked)
tests/test_protocol.py         offline tests
data/raw/                      downloads (S2abEL, PwC archive, ZELDA, CleanCoNLL masked annotations); untrusted, never executed
data/corpus/, data/gold/       method-visible corpora / evaluation-only labels
data/cache/                    embeddings, backend graph cache, Wikidata and LLM response caches
outputs/                       audit, runs, llm logs, ledger, adjudication queues, diagnostics
```

## Reproduce

Run from this directory with the backend venv. Downloaded data are only read, never executed.
S2abEL's pickled candidate files are deliberately not loaded.

```bash
PY=../../backend/.venv/bin/python
# data (free)
mkdir -p data/raw/s2abel data/raw/pwc_archive
curl -sSL -o data/raw/s2abel/release_data.tar.gz https://github.com/allenai/S2abEL/raw/main/data/release_data.tar.gz   # sha256 03691d39...
mkdir -p data/raw/s2abel/x && tar -xzf data/raw/s2abel/release_data.tar.gz -C data/raw/s2abel/x
curl -sSL -o data/raw/pwc_archive/methods.parquet  https://huggingface.co/datasets/pwc-archive/methods/resolve/fd7c1cd6bb715116ec3c20e10651616da99ff1aa/data/train-00000-of-00001.parquet
curl -sSL -o data/raw/pwc_archive/datasets.parquet https://huggingface.co/datasets/pwc-archive/datasets/resolve/994583626a421babe1288db5d8ea6e34c00bd9fa/data/train-00000-of-00001.parquet
mkdir -p data/raw/zelda/x data/raw/cleanconll
curl -sSL -o data/raw/zelda/zelda_full.zip https://nlp.informatik.hu-berlin.de/resources/datasets/zelda/zelda_full.zip   # 477 MB
unzip -q data/raw/zelda/zelda_full.zip -d data/raw/zelda/x
for s in test dev; do curl -sSL -o data/raw/cleanconll/cleanconll_annotations.$s \
  https://raw.githubusercontent.com/flairNLP/CleanCoNLL/bedc569f0983ddd39c2c729fb5df64be710bcab4/data/cleanconll_annotations/cleanconll_annotations.$s; done
# AIDA comes from ../general_entity_link_repair (see its README)
D="s2abel aida aidaclean cweb wnedwiki"
$PY -I src/wikiwiki.py check                       # records the 403s
$PY -I src/build_corpora.py s2abel aida cweb wnedwiki
$PY -I src/features.py kb aida                     # Wikidata, cached
$PY -I src/features.py embed s2abel aida cweb wnedwiki
$PY -I src/cleanconll.py                           # after aida is built and embedded
$PY -I src/audit.py s2abel aida cweb wnedwiki
$PY -I src/evaluate.py calibrate $D                # dev only -> outputs/calibration_frozen.json
$PY -I src/evaluate.py run $D                      # free arms, 5 trials x 5 budgets
# paid arms (cached; replays cost $0; the cap is enforced against outputs/cost_ledger.jsonl)
$PY -I src/llm_arms.py A $D
$PY -I src/llm_arms.py E s2abel aida aidaclean --budgets 2 5 10 20 50 --seeds 11 23 37 41 53
$PY -I src/llm_arms.py E cweb wnedwiki --budgets 20 --seeds 11 23 37 41 53
$PY -I src/evaluate_llm.py $D
$PY -I src/taxonomy.py $D && $PY -I src/gate_diagnostic.py $D
$PY -I src/qualitative.py $D && $PY -I src/aggregate.py $D
../../backend/.venv/bin/pytest -q tests -p no:cacheprovider
../../backend/.venv/bin/ruff check src tests --line-length 140
```

**Spend.** $9.40 of the $10 cap across 317 billed `gpt-6-astra` calls (reasoning effort low),
0 failures, recorded in `outputs/cost_ledger.jsonl`:
- first round (S2abEL, AIDA): $6.18;
- second round (113 calls): A on CWEB + WNED-WIKI $1.48; E on AIDA-CleanCoNLL $0.23 (the rest
  replayed from cache); E at 20 judgments on CWEB $0.96 and on WNED-WIKI $0.55.

The remaining $0.60 was left unspent; extending E to the other CWEB / WNED-WIKI budgets needs a
larger budget.
