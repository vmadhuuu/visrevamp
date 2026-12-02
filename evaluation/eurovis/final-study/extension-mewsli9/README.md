# Extension E-1: Mewsli-9 English WikiNews

This is a third held-out dataset for the final study's Section 6.1 (decision 312). It is frozen separately, and the final
study's own files are unchanged.

## What it is

| | |
|---|---|
| Dataset | Mewsli-9, English WikiNews subset. CC BY 2.5; attribute WikiNews. |
| Annotations under repair | ReFinED `aida_model`, on the WikiNews authors' own link spans |
| Benchmark (post hoc, secondary) | The Mewsli-9 links: the authors' own links, resolved to Wikidata |
| Population | 17 noun conventions, 67 occurrences, 65 articles (`case_selection.json`) |
| Selection | Label-blind builder ranks 16–164, filtered by rules R1–R4. Every rank's decision is in `protocol.json`. Article-level split. |
| Code, model, prompts | Byte-identical to the final study (digests in `protocol.json`): `gpt-5.6-sol`, reasoning effort `low` |
| Provider authorization | The first author, 2026-11-26. Given through `REFERENCE_PROVIDER_AUTHORIZED_DATASETS=mewsli9-en`, for this process only |
| Live run | One run: 89 calls, 0 errors. Tokens: 220,577 input, 51,280 output. Gold was never imported. |
| Offline replay | Byte-identical, 17/17 |

## Results (benchmark agreement, post hoc; `summary/benchmark_agreement.json`)

| Condition | Coverage | Changed | Agreement | Precision | Recall | Harm |
|---|---:|---:|---:|---:|---:|---:|
| ReFinED (B0) | n/a | n/a | **73.1%** (49/67) | n/a | n/a | n/a |
| Fixed target (B1) | 100% (67/67) | 53.7% | 40.3% (27/67) | 8.3% (3/36) | 16.7% (3/18) | 51.0% (25/49) |
| Convera (B2) | 62.7% (42/67) | 28.4% | 71.6% (48/67) | 31.6% (6/19) | 33.3% (6/18) | 14.3% (7/49) |

Other measured results:

- **Abstention sources:** no Wikidata item 15, no verified candidate 5, uncertain 5.
- **Grounding:** 19/19.
- **B1 and B2 disagree** on 46 of 67 occurrences.

Per convention, Convera compared with ReFinED is better on 6, tied on 6 and worse on 5.

**What this does not show.** Convera does not exceed ReFinED's benchmark agreement here either. What it shows is that
applying the general concept without context overturns half of the agreeing annotations in news text, and Convera
overturns about one in seven. Convention-relative correctness is BLOCKED until sheet R3 is decided.

## Your sheet

`references/R3_mewsli9_author.csv` has 67 rows. It shows the convention, the article title and an excerpt with the
mention marked `[[…]]`. It shows no model suggestion, no Convera output and no benchmark link.

| `author_status` | Fill |
|---|---|
| `decided` | Exactly one of `referent_qid` (a Q-number) or `referent_is_none` = `yes`. `author_reason` is optional. |
| `undecidable` | `author_reason` (why) |

The convention asks for the specific entity when the mention stands for one, and the named general concept otherwise.
Use `referent_is_none` when the mention refers to nothing, or when the text does not establish its referent.

Then run, from `backend/`:

```bash
.venv/bin/python -I scripts/eurovis/extension_mewsli9/score_mx.py    # summary/table1_mewsli9.json
```

## Reproducing (from `backend/`)

```bash
X=scripts/eurovis/extension_mewsli9
.venv/bin/python -I $X/build_population_mx.py                                      # done
REFERENCE_PROVIDER_AUTHORIZED_DATASETS=mewsli9-en .venv/bin/python -I $X/ext.py infer_fs.py   # LIVE, done once
.venv/bin/python -I $X/ext.py replay_fs.py
.venv/bin/python -I $X/ext.py summarize_fs.py
.venv/bin/python -I $X/ext.py benchmark_fs.py                                      # post hoc
.venv/bin/python -I $X/build_reference_sheet_mx.py                                 # never overwrites author entries
```
