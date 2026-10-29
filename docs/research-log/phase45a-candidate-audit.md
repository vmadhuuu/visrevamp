# Phase 45A — Candidate-retrieval audit and reachable-headroom accounting

**Development only. No held-out data opened. No production changes. No models fitted.**

This is the pre-flight audit requested before Phase 45. It answers whether a secondary-repair
experiment has enough reachable headroom to be worth running.

## Bottom line

**Phase 45 as specified should not be run.** The correct secondary entity is retrieved for only
**4.6%** of residual cells. A TELLER-style reranker — LLM or otherwise — cannot rank a candidate
that was never retrieved.

Your own criterion was: *recommend an LLM reranker only if the correct candidate is usually
retrieved but the ranker cannot distinguish it.* **The opposite holds.** Failure mode A
(candidate missing) accounts for **95.4%** of the residual opportunity.

**A reframed Phase 45 is worth running.** The best free, provider-free candidate source is not
external retrieval at all — it is **entities GRASP already predicts elsewhere in the same
population**, which reaches 15.5% recall against 4.6%, and lifts the reachable one-mode ceiling
from +0.0018 to **+0.0055** corpus F1.

---

## 1. Candidate-retrieval resources found

### 1.1 The one real candidate source

**`data/mammotab25/annotation_runs/mcr-b430012d-.../predictions/part-ranker.parquet`**

| | |
|---|---|
| Rows | 84,907 — full corpus |
| Cells with a parsed candidate list | **71,127 (83.8%)** |
| Candidates per cell | mean 5.5, median 8, max 8 |
| Retrieval method | `wikidata_wbsearchentities` (100% of 393,828 records) |
| Fields per candidate | `uri`, `label`, `description`, `aliases`, `types`, `retrieval_score`, `ranker_score`, `semantic_similarity`, `ranker_signals`, `kg_source` |
| Field coverage | label 100%, description 95.1%, aliases 24.2%, **types 0%** |
| Available at inference time | **No** — a cached artifact for this corpus |
| Can generate candidates for an unseen mention | **No** — would need a live `wbsearchentities` call |
| Cost to use offline | Free; 393,828 records parse in seconds |

### 1.2 A genuine second system

**`external_baselines/adfr_grasp_published/evaluation/targets.parquet`** carries
`luna_predicted_entity_uri` — **96.6% coverage, 23,489 distinct QIDs** — from the project's own
`gpt-5.6-luna` annotation runs, plus a `system_disagreement` flag. A real independent opinion,
and exactly the cross-model agreement signal Phase 45 wanted.

**It adds nothing.** On residual cells LUNA is correct 1.1% of the time, and its hits are a
**strict subset** of the candidate-list hits — the union is identical to the candidate list alone
(162 cells either way).

### 1.3 Usable context metadata

`inferred_semantic_type` (7 values), `column_name` (773), `challenge_tags` (48),
`normalized_value`, `normalized_header`, `row_context`, `schema_context` — all 100% populated on
the evaluation table.

### 1.4 Confirmed absent

| Resource | Status |
|---|---|
| `candidate_list`, `alternatives`, `conflicting_evidence` on GRASP predictions | **0% populated** |
| `evidence`, `explanation` on GRASP predictions | 100% filled but **1 distinct value** — import boilerplate |
| Wikidata label/alias → QID index | **none in repo** |
| BM25 / FAISS / vector / search index | **none** (`data/models/` holds only `boundary-minilm`, the sentence encoder for the semantic channel) |
| SPARQL / Wikidata retrieval cache | **none** |
| GRASP's own KG endpoint | config references `wikidata-semtab2025-multilingual` at `localhost:7002` — **not available here** |

## 2. Leakage and reproducibility assessment

**The candidate lists are clean.** Retrieval is by `wbsearchentities` on the mention string, not
from gold. The control test proves it — a gold-leaking index would show uniformly near-100%
recall:

| Recall@8 of the gold entity | |
|---|---|
| All 63,880 cells with a list and non-NIL gold | **77.0%** |
| Cells GRASP got **right** | **89.5%** |
| Cells GRASP got **wrong** | **19.3%** |
| **Residual cells after R1** | **4.6%** |

The steep gradient is the signature of genuine surface-form retrieval: it succeeds where the
mention is unambiguous and fails on exactly the hard cells. GRASP's own prediction appears in the
list 81.4% of the time, consistent with GRASP having used the same retrieval.

**LUNA is clean** — LLM output over tables, not gold-derived.

**Reproducibility.** Both are cached artifacts: using them is provider-free and fully
deterministic, satisfying the no-LLM-calls constraint. **But neither is a deployable retriever.**
Neither can produce candidates for a mention outside this corpus without re-running retrieval or
the model. Any Phase 45 result built on them is an offline diagnostic, not a shippable component.

**No gold was used in any candidate source.** Gold appears only in ceiling accounting and recall
measurement.

## 3. Reachable headroom — the decisive numbers

555 development populations. R1 contributes **+1,865** cells. After R1 there are **4,016**
residual incorrect cells, of which **3,527** are fixable by some single entity (489 are NIL or
unfixable).

- Populations with ≥1 secondary mode: **248 / 555**
- Populations with ≥2 secondary modes: **148 / 555**
- Heterogeneous populations: 285, of which **217** have a secondary mode

| Scenario | Cells | Corpus F1 | vs R1 only |
|---|---|---|---|
| GRASP baseline | — | 0.7570 | — |
| **R1 only (confirmed)** | +1,865 | **0.7789** | — |
| + 1 secondary mode, **perfect** retrieval | +1,104 | 0.7919 | **+0.0130** |
| + 2 secondary modes, **perfect** retrieval | +1,633 | 0.7982 | **+0.0192** |
| + 1 secondary mode, **actual** retrieval (spec'd source) | +157 | 0.7808 | **+0.0018** |
| + 2 secondary modes, **actual** retrieval | +162 | 0.7808 | +0.0019 |

Only **53 of 555 populations (9.5%)** have any correct secondary entity retrieved at all.
Retrieval captures **14.2%** of the one-mode ceiling. Two modes barely beat one, because almost
no population has even one retrievable secondary entity.

**Every "actual retrieval" row still assumes a perfect reranker, perfect grouping, perfect
boundary and oracle acceptance.** They are upper bounds on Phase 45, not forecasts.

### Failure decomposition, computed in advance

Of the 3,527 fixable residual cells, using the spec'd source:

| Mode | Share |
|---|---|
| **A — candidate never retrieved** | **95.4%** |
| B — present but not ranked first by the existing ranker | 3.6% |
| C + D — correct entity ranked first, so grouping/authorization could even apply | **≤ 1.0%** |

The decomposition Phase 45 was designed to produce is already determined: **A dominates**, and
C and D are unreachable at this recall. This is the whole answer.

## 4. Recommended retrieval method

**Not external retrieval — corpus-internal.** Tested here, free, observable, provider-free:

| Candidate pool | Recall | 1-mode cells | Corpus F1 |
|---|---|---|---|
| This cell's own `wbsearchentities` list *(Phase 45 spec)* | 4.6% | +157 | 0.7808 |
| **Entities GRASP predicts elsewhere in the same population** | **15.5%** | **+434** | **0.7840** |
| + candidate lists of other cells in the population | **16.3%** | **+460** | **0.7844** |
| + this cell's own list | 16.3% | +460 | 0.7844 |

**3.4× the recall of the specified source**, and it costs nothing: in a heterogeneous population
GRASP frequently already predicts the correct second entity *for other cells* — the residual
cells simply got the wrong one of the two. That is precisely the "aggregate residual cells that
independently support the same alternative QID" structure Phase 45 hypothesized, and the evidence
for it is already in the corpus.

Note the last row: **this cell's own candidate list adds nothing on top of the population pool.**

### If external retrieval is pursued later

1. **Re-query `wbsearchentities` with different formulations** — the existing lists were
   retrieved on the raw mention alone. Row/column context or normalized/alternative surface forms
   could lift recall without any dump. Cheap to test: a few thousand API calls on a residual
   sample. This is where the transposed-context idea belongs — at **retrieval**, not reranking.
2. **A Wikidata label/alias → QID index** from a public dump. Realistic cost: ~80 GB compressed
   dump download, a multi-hour extraction pass, and roughly 2–4 GB for an alias→QID map or 5–8 GB
   with labels and descriptions. A large lift, and only worth it if (1) shows retrieval
   formulation is not the bottleneck.
3. **Type-constrained retrieval** using `inferred_semantic_type` and CTA column types — requires
   an index first, and `types` is 0% populated on existing candidates.

## 5. Corrected evaluation protocol (2J vs 3J)

Your correction is adopted. Three conditions, with first- and secondary-repair contributions
reported separately so a changed first repair cannot masquerade as multi-repair gain:

| Condition | Judgment 1 | Judgment 2 | Judgment 3 |
|---|---|---|---|
| **Baseline** | seed correction | second teaching example | — |
| **2J-secondary** | seed correction | accept/reject/select secondary mode | — |
| **3J-secondary** | seed correction | second teaching example | accept/reject/select secondary mode |

This matters more than it looks. The second teaching example is what makes evidence one-sided or
two-sided, and under R1 the one-sided branch is **ungated** — the source of R1's confirmed +56 on
held-out. In **2J-secondary** the first repair falls back to a seed-only one-sided session, so its
first-repair contribution differs from baseline by construction. Reporting the two contributions
separately is required, not optional.

## 6. Should Phase 45 run?

**As specified: no.** Reachable ceiling +0.0018 F1, against 95.4% failure mode A. An LLM reranker
addresses mode B, which is 3.6% of the opportunity.

**Reframed around corpus-internal candidates: yes, with tempered expectations.** Ceiling +0.0055
F1 on development. Every prior phase realized 10–25% of its oracle ceiling, which puts a realistic
outcome near **+0.001 to +0.002 F1** — comparable to Phase 42's gated operator (+0.001) and
Phase 44's acquisition ceiling (+0.0003).

Whether that is material is your call. What makes it worth running anyway is that it is the first
mechanism to attack the **action space** (Phase 38's Ceiling 1 → Ceiling 2 gap, +0.0535 corpus
F1), which every phase since 38 has identified as the dominant remaining headroom and none has
touched. The perfect-retrieval ceiling here (+0.0130 on development alone) confirms the
opportunity is real; retrieval is what stands in the way.

**Recommended scope for Phase 45 proper:**

1. Candidates from the **population-internal pool** (GRASP predictions elsewhere in the
   population + other cells' candidate lists). Provider-free, reproducible.
2. Rank with the **existing five-channel representation** plus cross-cell agreement and score
   margin — no LLM, per your constraint.
3. Group supporting residual cells into a proposed secondary boundary; one reviewer judgment
   accepts or rejects the whole mode.
4. Evaluate under all three budget conditions above, development only.
5. Report the A–D decomposition against the population-internal pool, where the baseline is
   83.7% mode A rather than 95.4%.

**Do not pursue an LLM/TELLER reranker.** The diagnostic does not meet your stated precondition.

## Artifacts

- `docs/research-log/benchmarks/phase45a-audit/ceiling.json` — per-population residual and mode accounting
- `docs/research-log/benchmarks/phase45a-audit/reachable.json` — perfect vs actual retrieval ceilings
- `docs/research-log/benchmarks/phase45a-audit/internal-pools.json` — corpus-internal pool recall
- `docs/research-log/benchmarks/phase45a-audit/luna.json` — second-system contribution
- `docs/research-log/benchmarks/phase45a-audit/scripts/`
