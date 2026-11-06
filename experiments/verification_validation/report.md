# Decision-sensitive verification (DSV): go/no-go

**Verdict: NO-GO as a research contribution in its current form. GO for one strong-agent pilot
(needs approval for paid calls) and for a small real-reviewer study only if that pilot leaves
questions that an agent cannot answer.**

All results below are **preliminary**:
- the reviewers are simulated from gold (an oracle, plus a 15%-noise variant);
- no human took part and no model was called;
- the protocol is in [README.md](README.md), and the numbers are in `outputs/summary.md`,
  `outputs/results.json` and `outputs/automation.json`.

## What was evaluated

**Populations:** held-out and label-blind.
- **Tables:** 24 MAmmoTab populations, 471 gold-labelled cells. GRASP's links are 321 correct.
- **Text:** 8 Reddit EL populations, 44 gold-labelled mentions. ReFinED is 32 correct.
- **Held out:** every demonstration case, including "Los Angeles" and "Liberal", on which the
  ranking was designed.
- **MSNBC yields no held-out population**, because ReFinED's links are consistent there. The text
  arm is therefore small and underpowered.

**Setting:** every method starts from the AI's links plus one human bulk draft. Two drafts were
tested: "every X → the dominant gold target", and the naive "every X → the AI's majority link".
Every further action is one question answered or one mention verified.

**Methods, all choosing from the same question pool (the unchanged module):**
- DSV's own ranking;
- largest reach first;
- AI uncertainty;
- context diversity;
- random selection (10 seeds);
- the best possible question, chosen with gold (an upper bound, not a method);
- mention-level active review (uncertainty or random), the classic baseline.

## Findings

1. **DSV can only undo damage; it never adds a repair.**
   - Every answer is "keep", "make exceptions" or "change the scope". No answer can name a new
     target.
   - So repairs stay at the draft's level (81 on tables) for every question method at every budget.
   - All the gain is collateral damage removed from the human's own draft (31 → 0).
   - Mention-level review keeps adding repairs:

     | Tables, after the draft | Net repairs at B=8 |
     |---|---|
     | Every question method | +81 |
     | Uncertainty-ordered mention review | +117 |
     | Random mention review | +106.5 |
     | Mention review without any draft (9 mentions) | +93 |

   - Paired over populations at B=8, DSV minus mention review is −1.50 per population
     [95% CI −2.46, −0.62].
2. **DSV does not select better questions than simple baselines.**
   - Tables, after one question:

     | Selection | Net repairs |
     |---|---|
     | Largest reach | +75 |
     | Diversity | +75 |
     | DSV | +64 |
     | Random | +62.2 |
     | Uncertainty | +55 |

   - Largest reach and diversity are significantly better than DSV (−0.46 per population
     [−0.88, −0.08]); DSV is indistinguishable from random (+0.08 [−0.17, +0.41]).
   - By B=5 every question method reaches the same ceiling, because pools are small (median 5
     questions).
   - On text, every difference is within ±1 mention.
3. **Most questions changed nothing.**
   - Of 123 DSV questions, 100 were answered "keep the draft".
   - Each question covered 4.7 mentions on average, so answering it correctly means reading them.
     Counting those mentions as cost, DSV inspects 537 table mentions to gain +31 net repairs.
     Mention review inspects 185 to gain +67.
4. **Ranking is dominated by a count term, but not by reach.**
   - The score's Spearman correlation with the number of affected mentions is −0.38 (median), and
     the top question was never the largest-reach one.
   - In 24 of 24 pools, the top question was the most *balanced* split, which is also a count.
   - The evidence terms (coherence, contrast, dispute) act only as tie-breakers.
   - With no visible reference, "dispute" is always 0.
5. **The useful answers were already available to the AI, but a naive rule can't pick them out.**
   - Every amending answer that restored links (17 of 17 and 19 of 19) restored the AI's *own*
     links in a group where they were coherent.
   - A no-human rule that "trusts the AI where it is coherent" removes all the damage. But it also
     removes 28 correct repairs: net +53 against the simulated human's +81.
   - So whether a strong agent with full context can make this distinction is the open RQ1.
6. **Group answers amplify reviewer error.** With 15% wrong answers, DSV's final net on tables falls
   from +81 to +68.7, and the curve stops being monotone: +68.2 after two questions, +58.4 after
   three. A wrong group answer moves about 4.7 mentions at once.
7. **Abstentions and conflicts were never exercised.** They stayed at 0 in every run, because a
   single draft never conflicts. That planner capability is untested here.

## The Los Angeles "NL West" question

- **"Team, not city" is answerable from the source context.** The table is headed
  "Year · AL East · AL Central · AL West · NL East · NL Central · NL West", and its rows are
  division winners. GRASP already linked 12 of the 13 NL West cells to the Dodgers. So the question
  only protects the cells from the reviewer's over-broad draft. **Automation opportunity, not proof
  of unique human value.**
- **Gold is neither the city nor the club.**
  - Every NL West and AL West cell has a distinct per-year entity: almost certainly the
    "<year> Los Angeles Dodgers/Angels season" articles, though the names were not verified offline.
  - GRASP is 0 of 18 there, and in two AL West rows it even says Dodgers.
  - The demo answer "No, keep their current link" therefore repaired nothing.
- **What the case really needs is a convention.** The question is "should division-winner cells
  link the team-season article?", which is intent or authority. The question space cannot express
  it, and the candidates contain no season entities. This is the strongest candidate for genuine
  human value that the audit found.

## Leakage and accounting audit

| Area | Finding |
|---|---|
| App and planner inputs | Gold is withheld (tests `test_gold_isolation.py`, `test_table_datasets.py`); the DSV module reads only the review case |
| Candidate generation | KG cache filled by label-blind cell-text searches (pipeline, Aug 4–5); text uses ReFinED's top-k. The KG cache has no season entities, so some golds are unreachable by any automatic candidate |
| Population selection | Demonstration MSNBC/Reddit cases were selected by gold disagreement (held out here). Evaluation populations are label-blind |
| Restored table context | Headers and captions come from `mammotab.duckdb`, which also holds `cea_ground_truth` / `cta_ground_truth`. The code reads only `rows`, `columns` and `tables`. Real headers are information GRASP did not see: an asymmetry the agent baseline must mirror |
| Text mention spans | Taken from gold annotations (MSNBC gold spans; Reddit annotators' span union). The evaluation is linking-only |
| Gold-derived fixtures | The AIDA cases' working annotation *is* expert gold (AIDA vs CleanCoNLL). Usable as demonstrations, not for accuracy |
| Simulation | The oracle reviewer and the "dominant gold target" draft use gold by design: feasibility only |
| Human-action accounting | The module has none. A group answer counts as 1 action whatever its size; scope answers to "every mention" also need a written justification; 81% of answers changed nothing |

## What remains unproven

- That any human answer here required intent or authority rather than context the agent already
  had (the only candidate found is the team-season convention).
- Whether a strong agent with full context, a KG lookup and clarifications matches the simulated
  human. The agent baseline is specified in the README and was not run.
- Real reviewers' accuracy, time and trust on group questions; the 15%-noise result suggests
  sensitivity.
- Text. There are only 8 small populations, and MSNBC yields none.

## Minimum next steps

**1. Strong-agent pilot (needs approval for paid calls), offline, before any human study.**
- Run the specified agent on the same 32 held-out populations.
- Arms: agent alone; and agent answering the DSV questions, escalating to a human.
- Outcome: how many questions the agent answers correctly, and how its escalations split across
  intent, authority and information.
- Cost estimate before running: about 270 question calls plus about 1,000 mention calls.

**2. Real-reviewer study, only if step 1 leaves questions the agent cannot answer.**

| Element | Choice |
|---|---|
| Design | Within-subject, counterbalanced |
| Reviewers | 8–12 with annotation experience |
| Material | 12 held-out table and 8 text populations not seen during design |
| Draft | Each reviewer writes their own bulk draft |
| Budget | 5 actions after the draft |
| Arms | DSV questions, uncertainty-ordered mention review, and the agent-escalated questions |
| Measures | Net repairs, collateral damage, mentions inspected, time, answer accuracy against gold, and which escalations reviewers judged to need intent or authority |

- Powering for +1 net repair per population needs roughly 20 populations per reviewer at the
  observed variance.

Until then, describe DSV as an exploratory damage-control aid for the reviewer's own bulk draft,
not as evidence of human value.
