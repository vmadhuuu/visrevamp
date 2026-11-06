# Validating decision-sensitive verification (DSV)

The verdict is in [report.md](report.md). Results are in `outputs/summary.md` and
`outputs/results.json`.

Nothing here changes the app, the planner or the frozen experiments. The experimental module
`backend/app/reference_planner/experimental/verification.py` is called unchanged.

```bash
cd backend
.venv/bin/python -I ../experiments/verification_validation/simulate.py   # builds outputs/populations.json once (~2 min)
.venv/bin/python -I ../experiments/verification_validation/analyze.py
```

## Held-out, label-blind protocol

1. **Populations** (`populations.py`) are built in memory; no fixture file is written.
   - Tables: MAmmoTab cells whose column header is verified in the original table.
     - The annotation under review is GRASP's published links.
     - Evidence is Wikidata candidates from the label-blind KG cache.
   - Text: MSNBC and Reddit EL mentions.
     - The annotation under review is ReFinED's links.
     - Evidence is ReFinED's top-k candidates.
   - Selection reads only AI-observable signals:
     - inconsistency of the AI's links across containers;
     - low confidence;
     - NIL mixed among links;
     - a name-like surface.
   - Gold is attached afterwards, in a separate field, for scoring only.
2. **Held out:** every surface of a shipped demonstration case. These are the curated AIDA, MSNBC
   and Reddit cases and the three MAmmoTab cases on which the ranking was designed. MSNBC yields no
   held-out population, so the text arm is Reddit EL only.
3. **Scoring:** only populations with at least 4 gold-labelled mentions are scored.
   - A mention is correct when its final label is in the gold's accepted set.
   - **Net repairs** = correct after − correct before.
   - **Collateral damage** = mentions that were right and became wrong.
   - **Abstentions** = mentions left unresolved or in conflict.
4. **Equal action budgets.** Every method starts from the same state: the AI's links plus one human
   draft (a bulk intent such as "every X → T").
   - One action is one question answered or one mention verified.
   - `mention_uncertainty_nodraft` spends the draft's action on one more mention.
   - "Inspected" counts the mentions an answer covers. This is a second cost model, because a
     group answer is not free to give correctly.
5. **Drafts:**
   - `gold_intent`: the population's most frequent gold label, the simulated reviewer's dominant
     intent.
   - `ai_majority`: the AI's most frequent link, the naive same-text rule. It uses no gold.
6. **Simulated reviewers are preliminary only.**
   - The oracle picks the answer with the most correct plan.
   - A noisy variant flips 15% of answers.
   - These are feasibility results, not evidence about humans.

## Strong-agent baseline (specified, not run: it needs paid calls, which require approval)

**Goal:** can an agent with all the context a reviewer has resolve the same questions, or the same
mentions, without a human?

- **Inputs, identical to the reviewer's and never gold:**
  - for text, the full document text;
  - for tables, the real table: all rows, verified headers, caption and table id;
  - the mention or cell, the AI's current link, and the candidates with descriptions;
  - the draft decision and the DSV question with its answers;
  - a KG lookup tool: Wikidata search and entity description.
- **Outputs:** one of the question's answers, *or* a proposed target for the group or mention, *or*
  "needs human: intent", *or* "needs human: authority", with a one-line reason. Abstaining is allowed.
- **Clarifications:** the agent may ask the human; each question asked counts as one human action
  under the same budget.
- **Arms:**
  - agent alone;
  - agent + DSV questions answered by the agent, with escalations to the human;
  - human (simulated now, real later) + DSV;
  - mention-level active review.
- **Fairness:**
  - the same held-out populations and the same candidate pool;
  - the prompt is frozen before any result is seen;
  - temperature 0 and one model version, recorded;
  - cost and token logs.
- **Pilot size:** 24 table + 10 text populations × ≤ 8 questions is about 270 agent calls, plus
  per-mention calls (about 1,000 mentions). Estimate the cost before running and ask for approval.
- **Primary outcome:** net repairs per human action. Secondary: how agent escalations split across
  intent, authority and information.

## Question classes for RQ3 (applied to every question asked)

- **Information already available:** the answer follows from the source context, the AI's own
  coherent links or KG facts. This is an automation opportunity, not unique human value.
- **Intent:** how far a decision should reach, or which target a convention prefers. For example,
  should a division-winner cell link the club or the club's season?
- **Authority:** which source or policy governs, for example a KG snapshot or a reference annotation.
