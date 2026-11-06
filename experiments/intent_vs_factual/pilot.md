# Diagnostic strong-agent pilot (designed, NOT run; needs approval for paid calls)

> Superseded by [protocol_v2.md](protocol_v2.md): the cases are kept, but the agent arms, the
> gold-derived convention cards and the thresholds below are replaced. This file is kept as a record.

**Question:** with full context and KG lookup, which cases does an agent resolve alone (factual), and
which only when an annotation convention is stated (intent-governed)?

## Cases

There are 20 cases in `outputs/pilot_inputs.jsonl`, built by `select_pilot.py`.
- **Agent inputs contain no gold.** The answer key and the audit class are in
  `outputs/pilot_key.json`, evaluation only.
- **Factual:** 7 cases.
  - 3 with the target already among the candidates;
  - 3 politicians missing from the candidates;
  - 1 retrievable by search.
- **Convention:** 11 cases.
  - 4 club or league vs. season, one of them in the reverse direction (J2 League);
  - 3 sport vs. "at the Games", two of them without the edition in the table;
  - 2 metonymy;
  - 1 office vs. holder;
  - 1 umbrella vs. sport team.
- **Controls:** 2 cases the AI already gets right.
- **Media:** 16 table cells and 4 text mentions.

## Agent

- **Model:** `claude-opus-5-5` (default). `claude-sonnet-5-5` is the cheaper alternative, but that
  is your call.
- **Settings:** adaptive thinking, effort `high`, and the default fallback on refusal.
- **Input:** one case, i.e. the mention with all its visible context.
  - Table: every visible row, the verified headers, the caption and the table title.
  - Text: the passage around the mention.
  - Also the AI's current link and the candidates.
- **Tools (client-side, strict schemas):**
  - `wikidata_search(query)`: full-text search, top 20 items with labels and descriptions;
  - `wikidata_entity(qid)`: label, description, and claims as item labels;
  - `answer(...)`, the final structured output:
    - `action`: one of `link`, `nil`, `abstain` or `clarify`;
    - `target_qid` (when it links);
    - `retrieved` (the candidates it found);
    - `clarification` (when it asks): the question, and whether it concerns intent, authority or
      information;
    - `rationale`: one line.
- **Not allowed: Wikipedia, web search and web fetch.**
  - MAmmoTab tables come from Wikipedia pages, so the source page's links would *be* the gold.
  - The two Wikidata tools are the only egress, and the tool layer enforces this.
- **Gold:** never in the prompt, the tools or the tool results.

## Arms (identical inputs and tools)

| Arm | What changes | Human actions |
|---|---|---|
| A1 agent alone | — | 0 (any clarification is logged, unanswered, and scored as an escalation) |
| A2 agent + convention card | one dataset-level card in the system prompt (below) | 1 per dataset (writing the card) |
| A3 agent, clarification answered | as A1; if it asks, the relevant card line is returned as the human's answer | 1 per clarification |

**Convention cards, one per dataset.** They stand in for a dataset owner's stated intent. They are
written once per dataset, not per case, and scoped to their kind of table. The MAmmoTab card:
- per-year results of clubs → the club's season article;
- a sport in a Games participation table → "<sport> at the <edition>";
- a venue or state naming a race → the race;
- a university's sport-specific listings → that sport's team.

The Reddit card:
- country names → the country, even when they stand for a national team;
- role nouns → the office.

**Caveat.** The cards were written after this audit saw gold patterns, so the pilot tests whether
*stating* a convention changes the agent's behaviour, not whether conventions can be discovered.
- The card is deliberately silent on leagues, so the J2 League case tests over-application of the
  season line.
- The Los Angeles case was the demonstration and was never in the held-out set.

## Measures (per class; 3 repeats per run, since sampling parameters are not settable)

1. **Accuracy:** the proposed target is in the accepted set.
2. **Retrieval:** the accepted target appears in the agent's tool results.
3. **Escalation:** the rates of `clarify` and `abstain`, split into:
   - genuine (convention cases, asking about intent or authority);
   - spurious (factual cases or controls).
4. **Convention lift:** A2 − A1 on the convention cases.
5. **No harm:** A2 − A1 on the factual cases, and the controls stay right.
6. **Human actions per correct convention case** in A3.

**Decision rule, fixed before running.** The intent/factual distinction is supported if all three
hold:
- A1 is ≥ 70% correct on the factual cases;
- A1 is ≤ 40% correct on the convention cases;
- A2 lifts the convention cases by ≥ 30 points without losing factual accuracy.

If A1 already solves the convention cases, they were factual precision, not intent.

## Cost estimate (list prices: Opus 5.5 $4 / $20 per MTok, cache reads $0.20; Sonnet 5.5 $2 / $10)

**Per run:**
- Up to 6 turns.
- Input about 36k tokens over all turns: a 2k system prompt and tools, a 0.5k case, and up to 1k
  per tool result. With prompt caching on the stable prefix, about 70% of that is cache reads.
- Output about 10k tokens, including thinking.
- **Opus 5.5:** about $0.25 per run with caching, $0.35 without.
- **Sonnet 5.5:** about half.

| Run set | Runs | Opus 5.5 | Sonnet 5.5 |
|---|---|---|---|
| A1 + A2, 1 repeat | 40 | ~$10–14 | ~$5–7 |
| A1 + A2 + A3, 3 repeats | 180 | ~$45–63 | ~$23–32 |
| Worst case: 25k output per run, no caching | 180 | ~$116 | ~$58 |

Wikidata calls are free. **I'd propose a hard cap of $150, or $75 on Sonnet 5.5.** Start with one
A1 repeat on all 20 cases (about $5–7) to check the logs before spending the rest.
