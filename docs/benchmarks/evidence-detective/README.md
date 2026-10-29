# Evidence Detective behaviour check

A behaviour check on eight recorded cases, not a benchmark. Run on 2026-10-20 with the configured
`evidence_detective_model` (`gpt-6-luna`, low reasoning effort).

- `requests/`: the exact request View 3 builds (frontend `evidenceQuestionRequest`): row,
  adjacent rows, candidates and the deterministic checks already shown. J2 League, ABC, Ford and
  USA were captured from the running workspace (MAmmoTab25, recovered headers). George Reeves,
  Aligarh, Saint-Maurice and Nami_face.jpg come from `agent-repair-context-pilot` payloads
  (`c2_source_context`: verified original headers plus initial search candidates).
- `results.json`: every trial's validated questions, validator rejection reasons, regeneration
  and latency, plus the rule-based baseline.
- `summary.md`: one row per trial.

Reproduce: `cd backend && PYTHONPATH=. .venv/bin/python scripts/evaluate_evidence_detective.py ../docs/benchmarks/evidence-detective/requests ../docs/benchmarks/evidence-detective --trials 2`

## Counts (2 fresh trials per case)

| | LLM detective | Rule-based baseline (pre-decision-201 header templates) |
|---|---|---|
| Cases with a question | 7 of 7 eligible (Nami_face.jpg has one candidate; no call is made) | 5 of 8 (none for Ford, USA, Nami_face.jpg) |
| Trials with a validated question | 14 of 14 | deterministic |
| Validator rejections / regenerations | 0 / 0 | n/a |
| Question kind | 8 existing evidence, 6 external relationship, 0 missing context | fixed templates |
| Investigable in this table vs needs a verified lookup | 5 / 9 | not stated |
| Cites candidate metadata | 12 of 14 | never |
| Latency | 6.0 to 9.6 s | instant |

The automatic "beyond existing checks" flag is true for all 14 questions. That is weak evidence:
View 3's deterministic checks only cover name agreement and edition years here, so almost any
question goes beyond them.

## Reading the outputs (judgement, not a metric)

- **Specific and discriminative:** ABC "Which network aired Marcus Welby, M.D.?" (Program only;
  the 1970 ceremony year is not cited), George Reeves "Which George Reeves is portrayed in
  Hollywoodland?", Ford "Car brand or automotive company?" (with the in-table check "entries like
  Chevy"), Saint-Maurice "Electoral district or French commune?" (cites the cell under a header
  that reads Party, then inspects adjacent rows).
- **Weaker:** USA "Country or album titled USA?" names a contrast the table already settles.
  J2 League "League or season entry?" restates the edition-year check View 3 already shows.
- **Baseline:** its questions are close to the LLM's for the five cases its templates were
  written around, and it has nothing for Ford's unlabelled column or USA. It cannot say where to
  inspect, what is missing, or which candidates differ.

## Limitations seen

- The model never chose `missing_context` on these cases, even for Saint-Maurice (no province in
  the row). It preferred an in-table question about the column.
- For relationship questions it still sometimes quotes a candidate's type ("broadcast television
  network") beside "aired on", despite the prompt. The UI labels these as recorded metadata, not
  as evidence of the relationship.
- Phrasing varies between trials. The validator checks references and uncited row values, not
  usefulness.
- Earlier "No open question" results came from a validator cap of six compared candidates and
  from requiring candidate quotes. Both were removed, which is why rejections are now zero; the
  uncited-value and generic-headline checks did not fire in this run.
