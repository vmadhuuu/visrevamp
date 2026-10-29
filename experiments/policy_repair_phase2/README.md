# Phase 2: semantic policies for autonomous entity-link repair

This experiment asks whether explicit, reusable semantic policies stop an autonomous agent from
making corpus-level repairs that are wrong under the corpus's conventions, and what human
specification adds. It builds on [../general_entity_link_repair](../general_entity_link_repair)
(Phase 1). Phase 1 code and frozen data are reused **read-only**; no Phase 1 result was changed.

Start with [visrevamp_reframing_recommendation.md](visrevamp_reframing_recommendation.md), which
contains the executive summary.

| Document | Content |
|---|---|
| [phase2_policy_benchmark.md](phase2_policy_benchmark.md) | Phase 1 audit, split, populations, policies, leakage controls, conditions |
| [policy_inference_results.md](policy_inference_results.md) | B: agent-inferred conventions |
| [explicit_policy_results.md](explicit_policy_results.md) | C: explicit policies |
| [example_teaching_results.md](example_teaching_results.md) | D: corrected examples |
| [clarification_results.md](clarification_results.md) | E: agent-initiated clarification (+ policy-oracle diagnostic) |
| [cross_population_transfer.md](cross_population_transfer.md) | Transfer of each policy to unseen populations |
| [comparison_summary.md](comparison_summary.md) | A–F side by side, costs, exploratory replication, conflict probe |
| [policy_schema.json](policy_schema.json), [src/policy.py](src/policy.py) | Versioned policy representation |

## Reproduce

Run from this directory with `PY="../../backend/.venv/bin/python -I"`.

```bash
$PY src/audit_phase1.py                       # Phase 1 audit (free)
$PY src/mine_dev_conventions.py               # train-only convention evidence (free)
$PY src/select_eval.py                        # label-blind testa populations (free)
$PY src/initial_links_phase2.py outputs/eval/occ_ids.txt data/initial_links_rel_testa.parquet   # REL (free, slow)
$PY src/build_policies.py                     # policies/examples/inference sample from train
$PY src/conditions.py infer                   # B inference (paid, ~$0.43)
$PY src/conditions.py prompts                 # frozen prompts (hashes in prompts/prompt_hashes.json)
$PY src/conditions.py tasks outputs/tasks/aida_testa.jsonl
$PY src/conditions.py dry-run outputs/tasks/aida_testa.jsonl
$PY src/conditions.py run outputs/tasks/aida_testa.jsonl --conditions A,B,C,D,E      # paid (~$9)
$PY src/conditions.py run outputs/tasks/aida_testa.jsonl --conditions 'A#2,C#2'      # replicates
$PY src/rule_baseline.py outputs/tasks/aida_testa.jsonl data/initial_links_rel_testa.parquet outputs/runs/aida_testa.F.outputs.jsonl
$PY src/evaluate_phase2.py outputs/tasks/aida_testa.jsonl data/initial_links_rel_testa.parquet
$PY src/replicate_variance.py outputs/tasks/aida_testa.jsonl data/initial_links_rel_testa.parquet
../../backend/.venv/bin/pytest -q tests -p no:cacheprovider
```

Exploratory testb runs use `--links ../general_entity_link_repair/data/corpus/aida/initial_links_rel.parquet`
with `outputs/tasks/aida_testb_exploratory.jsonl` and `aida_testb_conflict_probe.jsonl` (condition X).

## Outputs

- `outputs/runs/`: raw agent outputs, one JSONL per task set × condition. They include the trace,
  usage, cost, resolved model and prompt hash.
- `outputs/cost_ledger.jsonl`: every paid call.
- `outputs/eval/`:
  - per-occurrence CSV and summary JSON;
  - the compliance worksheet and **hand labels** (author judgment, unblinded);
  - clarification diagnostics;
  - replicate comparison.
- `policies/`: frozen policy versions (explicit, inferred, unresolved), examples, inference
  sample. `outputs/frozen_inputs.sha256` hashes all agent-visible inputs.

The model is `gpt-6-astra` with medium reasoning effort, the same as Phase 1 (`../general_entity_link_repair/configs/model.json`).
