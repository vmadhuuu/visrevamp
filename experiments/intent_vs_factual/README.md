# Factual vs intent-governed entity repair

Assessment: [report.md](report.md). Pilot protocol and cost: [protocol_v2.md](protocol_v2.md), which
supersedes [pilot.md](pilot.md). It is not run, because it needs approval for paid calls.

This folder:
- reads the held-out populations of `../verification_validation`, which stays unchanged;
- makes free Wikidata reads, cached in `outputs/wikidata.json`, outside the app;
- uses gold only to characterise errors, never as an agent input.

```bash
python3 -I experiments/intent_vs_factual/audit.py                         # error clusters + context-only search
python3 -I experiments/intent_vs_factual/classify.py                      # factual (A) vs convention (B) classes
backend/.venv/bin/python -I experiments/intent_vs_factual/la_case.py      # Los Angeles: retrieval vs convention
python3 -I experiments/intent_vs_factual/select_pilot.py                  # 20 pilot cases: inputs (no gold) + key
python3 -I experiments/intent_vs_factual/expected.py                      # independent expected outcomes (no gold)
python3 -I experiments/intent_vs_factual/alignment.py                     # evaluation only: which convention gold follows
python3 -I experiments/intent_vs_factual/build_runs.py                    # the 46 runs' exact inputs, with the leak guard
```

The exact prompts, cards and tool schemas are in `prompts/`.

Outputs hold licensed or derived text (Reddit passages and MAmmoTab cells), so keep `outputs/` out
of git.
