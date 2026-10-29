# Research decision: VisRevamp repair boundaries beyond semantic tables

## Verdict: **PIVOT**

The hypothesis under test was that *teaching repair boundaries* (positive, negative and deferred
examples plus an authorized scope, inferred with the HarmonyGNN graph) is what makes human
feedback valuable beyond a strong LLM. On this evidence it is **not supported**. The conclusion
held on all four datasets (one table set, three text sets) and under an expert-corrected
reference for AIDA.

**What survives.**
- Human feedback is clearly valuable beyond the autonomous agent once there are about 5 or more
  judgments.
- Restricting propagation to the same surface population is what prevents collateral damage.
- VisRevamp's gates are *conservative*: on the full pools, the lowest damage of any non-LLM
  propagating arm on every dataset. They are not *efficient*: on all four datasets (five
  references) a same-surface cosine threshold nets more at 50 judgments.

**What does not survive.** Every component specific to VisRevamp is matched or beaten by simpler
methods under equal feedback:
- HarmonyGNN: identical decisions to the same gates without the GNN, on all five references;
- negative examples: they helped only an *unrestricted* graph. Within VisRevamp they cost
  repairs and prevented no damage;
- authorized scope: at most ±0.4 net;
- the boundary itself: an LLM inferring rules from the *same seeds* matched or beat it in 16 of
  the 17 (dataset, budget) cells where E ran. The exception is AIDA under CleanCoNLL at 20
  judgments: −0.2 net, against a trial sd of 1–2.

**Where the measured human value lies.** In *what* the right target or convention is: supplying
targets that retrieval missed, and stating conventions the evidence does not contain. It does not
lie in drawing the boundary.

This is not a NO-GO for human-governed repair. It is a NO-GO for "boundary teaching with a GNN"
as the paper's contribution.

## What this evidence is, and is not

**Datasets** (details in `dataset_feasibility.md`).
- **WikiWiki was not evaluated.** It is blocked: HTTP 403 on every S3 endpoint and on unsigned
  `aws s3`. No mirror exists on Hugging Face, Kaggle, Zenodo, the Wayback Machine or the two
  GitHub forks.
- Text sets were chosen from what recent EL papers evaluate on (survey in
  `dataset_feasibility.md` §0):
  - **AIDA CoNLL-YAGO** (Reuters news, expert gold), and the same mentions scored against
    **CleanCoNLL** (EMNLP 2023) expert-corrected links (`aidaclean`);
  - **WNED-CWEB** (web pages; gold *automatically* derived from Google's FACC1 annotation). This
    is the closest available analogue to WikiWiki's unverified links;
  - **WNED-WIKI** (Wikipedia; gold = Wikipedia hyperlinks, WikiWiki's own first stage).
- **S2abEL** is scientific *tables*, not text.

**Initial annotations.** Frozen outputs of a label-blind, context-free prior linker. Test
accuracy: S2abEL 0.570, AIDA 0.605, CWEB 0.670, WNED-WIKI 0.747. These are real system errors,
not naturally occurring human annotation errors.

**Human feedback is simulated.**
- The "reviewer" answers each selected seed with the reference label of that dataset.
- **No human participated.** Every statement about reviewers is a hypothesis.

**Ground truth.**
- Scoring uses the reference labels. CleanCoNLL is the only independently corrected reference.
  The blinded adjudication queues (60 items per dataset) have **not** been adjudicated.
- CWEB and WNED-WIKI references are automatic. Measured "damage" there can be repair.

**Protocol.**
- Same label-blind pool and the same nested seed order for arms B–E.
- 5 trial seeds; budgets 2, 5, 10, 20, 50.
- D thresholds calibrated on dev only and frozen (`outputs/calibration_frozen.json`). ZELDA has
  no dev split, so CWEB and WNED-WIKI documents were split 30/70 dev/test by a hash of the
  document id.
- C uses the backend's frozen thresholds unchanged.
- LLM arms (A, E) ran on a label-blind 20-population pool per dataset (S2abEL 102 mentions / 76
  errors; AIDA 95 / 29; CWEB 111 / 50; WNED-WIKI 73 / 28).
- **E on CWEB and WNED-WIKI ran only at 20 judgments** (5 trials), because of the $10 cap.
- The free arms also ran on the full test pools (S2abEL 1,710 mentions / 869 errors; AIDA 4,112
  / 1,547; AIDA-CleanCoNLL 4,106 / 1,684; CWEB 4,875 / 1,738; WNED-WIKI 1,610 / 606).

**LLM.**
- `gpt-6-astra`, reasoning effort "low".
- 317 billed calls, 0 failures. **$9.40** of the $10 cap. A on `aidaclean` was a $0 cache replay
  (identical prompts).
- Prompts are in `prompts/`, the ledger in `outputs/cost_ledger.jsonl`, and responses are cached
  under `data/cache/llm`.

## Headline results

**Net gain (benefit − damage) on the LLM pools at 20 judgments; mean of 5 trials (sd in
brackets), damage in parentheses.** A uses 0 judgments.

| Arm | S2abEL | AIDA | AIDA-CleanCoNLL | CWEB | WNED-WIKI |
|---|---|---|---|---|---|
| A agent alone, verified, conservative | +18 (0) | +1 (7) | +1 (7) | +16 (3) | +1 (5) |
| A+B agent, then reviewer on seeds | +29.2 (0) | +7.2 (4.6) | +7.2 (4.6) | +22.2 (2.4) | +7.2 (4.0) |
| B direct correction only | +14.2 (0) | +5.6 (0) | +5.6 (0) | +8.8 (0) | +7.0 (0) |
| **C VisRevamp, pos+neg+scope** | +36.8 [3.8] (0) | +16.8 [0.8] (0) | **+16.4** [1.1] (0) | +27.8 [2.8] (0) | +12.4 [0.9] (0.4) |
| D0 same-surface blanket | +57.0 (2.2) | **+20.0** (2.4) | +17.8 (2.4) | +46.0 (1.8) | +15.2 (2.6) |
| D1 same-surface embedding threshold | +53.0 (1.0) | +19.8 (0) | **+18.2** (0) | +44.8 (0) | +13.8 (0.6) |
| D2 k-NN label spreading (pos+neg) | +41.0 (2.0) | +16.8 (0) | +15.4 (0) | +39.4 (0) | **+16.0** (1.8) |
| **E LLM-inferred rules from the same seeds** | **+57.6** [5.7] (0.2) | +18.4 [0.9] (0) | +16.2 [2.2] (0) | **+47.0** [4.6] (0) | +15.2 [1.3] (0) |

- E's LLM cost per run at 20 judgments: $0.18–0.43 (about $0.01–0.02 per judgment).
- E's damage was 0 on every text dataset at every budget run.
- Full curves are in `figures/net_gain_vs_budget.png`, `figures/benefit_vs_damage.png` and
  `figures/quality_vs_coverage.png`. All rows, including 50 judgments, are in
  `baseline_comparison.csv`.

**Collateral damage on the full test pools at 50 judgments** (`boundary_ablation.csv`; net
(damage)):

| Arm | S2abEL | AIDA | AIDA-CleanCoNLL | CWEB | WNED-WIKI |
|---|---|---|---|---|---|
| B direct only | +36.4 (0) | +18.4 (0) | +19.4 (0) | +18.2 (0) | +20.4 (0) |
| C1/C2/C3/Cx (every VisRevamp variant, with and without GNN) | +52.2 (0) | +65.6 (2.0) | +70.8 (0.4) | +55.8 (0.2) | +26.0 (1.6) |
| C3 + simulated-oracle bulk authorization | +52.2 (0) | +66.0 (1.6) | +71.2 (0) | +56.0 (0) | +27.6 (0) |
| D1 same-surface embedding threshold | +83.8 (0.8) | **+73.4** (7.2) | **+77.2** (6.8) | +106.4 (2.6) | +30.0 (6.2) |
| D0 same-surface blanket | **+101.2** (3.6) | +62.6 (31.8) | +68.8 (30.4) | **+129.0** (33.4) | +24.4 (19.2) |
| D1g cross-surface embedding threshold | +76.2 (11.4) | +14.2 (44.4) | +26.6 (44.0) | +82.0 (2.4) | **+30.4** (3.0) |
| D2n global k-NN label spreading | +100.2 (53.4) | +32.2 (13.4) | +38.4 (10.2) | +99.0 (3.4) | +25.2 (3.0) |

## Answers to the nine questions

**1. What failures remain after a strong retrieval-augmented agent?**
- Most of them. The conservative verified agent's net: S2abEL +18 of 76 errors (0 damage); CWEB
  +16 of 50 (3 damage); AIDA +1 of 29 (7 damage); WNED-WIKI +1 of 28 (5 damage).
- The residuals are:
  1. **the reference target is not among the retrieved candidates** (32 of 58 S2abEL residuals,
     11 of 21 AIDA);
  2. **unstated conventions** (SST-2 → GLUE, Li-GRU → GRU; on WNED-WIKI "medium pace" → *Seam
     bowling*, where the agent chose *Fast bowling* five times);
  3. **reference NIL decisions the agent disputes.** Kim Do Hoon and Tallinna Pank are NIL in
     AIDA, and the agent linked them. The earlier version of this memo called these "arguably
     stale". **CleanCoNLL's expert re-check kept both as NIL**, so we now count them as legitimate
     reference decisions the agent overrode;
  4. genuine agent errors (e.g. CWEB `A329` road and `SC` = South Carolina unlinked to NIL).
- **Caveat.** Our agent had no search tool. A search-capable agent would likely close part of
  gap 1.
- Its verbal confidence is uninformative: "high" accompanied 51 reference disagreements on
  S2abEL, 25 on AIDA, 15 on CWEB and 21 on WNED-WIKI.

**2. Are these errors systematic enough for propagation to matter?**
- It depends on the dataset, and this is the main new finding across datasets:

| | S2abEL | AIDA | CWEB | WNED-WIKI |
|---|---|---|---|---|
| Errors in repeated patterns (same surface, same wrong label, same fix) | 69% | 67% | 68% | **23%** |
| Mean errors per repeated pattern | 3.8 | 3.4 | 4.7 | 2.7 |

- Where errors repeat (S2abEL, AIDA, CWEB), propagation roughly triples to quintuples the value
  of 20 direct corrections.
- On WNED-WIKI, errors are mostly one-offs. At 50 judgments every propagating arm on the full pool
  nets +24 to +31 against +20 for direct correction alone.

**3. Can human positive/negative examples improve the repair decision boundary?**
- Positives, yes: they supply the target.
- Negatives help only where propagation is otherwise unrestricted (D2 vs D2n on the LLM pools: up
  to +11 net on S2abEL, +8.2 on AIDA). Within VisRevamp C they prevented **no** damage on any
  dataset, and removed correct repairs at 50 judgments on S2abEL (−4.2) and AIDA (−1.8).
- Why negatives cannot help C: `outputs/c_gate_diagnostic.json` shows **every** candidate C
  withheld, on all five references, failed the same check: fused-similarity path connection
  ≥ 0.85. Withheld but should have changed vs. correctly withheld:

| | S2abEL | AIDA | AIDA-CleanCoNLL | CWEB | WNED-WIKI |
|---|---|---|---|---|---|
| should have applied | 112 | 28 | 19 | 100 | 25 |
| correctly withheld | 45 | 29 | 38 | 9 | 21 |

- Under the expert-corrected AIDA reference the gate looks better (2:1 correct withholds).
- On CWEB it is mostly a cost (11:1 wrong withholds).
- The gate is a similarity threshold, not taught knowledge, and none of its decisions depend on
  the seeds' negatives.

**4. Does authorized scope reduce collateral damage beyond standard automatic propagation?**
- *Restricting to the seed's surface population* does, decisively, on the news text.
  - On AIDA at 50 judgments, cross-surface embedding propagation damaged 44 correct links, against
    0.4–2.0 for C and about 7 for a same-surface cosine threshold. This holds under either
    reference.
- On CWEB and WNED-WIKI, cross-surface methods were *not* harmful (2–3 damaged).
  - Blanket same-surface propagation was the damaging arm there: CWEB 33 damaged, WNED-WIKI 19 of
    a 44-repair benefit.
  - The protection needed is therefore dataset-dependent.
- The *learned* scope adds essentially nothing beyond the population restriction: at most 0.4
  net, and 0 on every full pool. An oracle authorization gate improved C by at most +1.6.
- On the full pools C has the lowest damage of any non-LLM propagating arm, but makes far fewer
  repairs. At 50 judgments a same-surface cosine threshold nets more on all 5 references:
  - CWEB +106 vs +56;
  - S2abEL +84 vs +52;
  - AIDA +73 vs +66 (CleanCoNLL +77 vs +71);
  - WNED-WIKI +30 vs +26.

**5. Does a strong LLM infer equally good boundaries from the same feedback?**
- **Yes, within noise or better.**
  - At 20 judgments E nets more than C on S2abEL (+57.6 vs +36.8), CWEB (+47.0 vs +27.8),
    WNED-WIKI (+15.2 vs +12.4) and AIDA (+18.4 vs +16.8).
  - It is level on AIDA-CleanCoNLL (+16.2 vs +16.4, sd ≈ 1–2).
  - Its damage was 0 on all text datasets.
- It produced inspectable rules with explicit exceptions, for example:
  - `milan`: city when a newsroom location, keep AC Milan in football;
  - `hartford`: NHL team, not the city.
- It also crossed table columns where C's similarity gate stopped (e.g. `Li-GRU` across several
  column headers of one paper).
- E costs about $0.01–0.02 of LLM spend per human judgment, with no training.

**6. Do the gains generalize across documents, entities and datasets?**
- The *ordering* is consistent across four datasets, three domains and two AIDA references:
  - a population restriction or its equivalent is needed somewhere;
  - the GNN adds nothing (identical decisions everywhere);
  - negatives and scope add nothing within the population-restricted method;
  - E is at least as good as C within one trial sd.
- The magnitudes are not. The value of *any* propagation is large where errors repeat (S2abEL,
  CWEB, AIDA) and small where they do not (WNED-WIKI).
- Cross-document generalization is built in: most test populations span several documents, and
  seeds propagated across them. We did not run a seen- vs unseen-entity breakdown.
- WikiWiki itself was not run. CWEB (automatic gold) and WNED-WIKI (hyperlink gold) are its
  nearest stand-ins.

**7. Is the algorithm genuinely transferable beyond tabular entity linking?**
- *Mechanically*, yes. The backend graph and HarmonyGNN ran unchanged on three text datasets via
  an adapter: NER tag (AIDA) or a constant as column header, left/right context as row values,
  document title as caption.
- *Scientifically*, the transfer has nothing to transfer: on every dataset the GNN embedding never
  changed a decision, and every population graph in the LLM pools was fully connected.
- What transfers is task-independent and simple: surface populations, a similarity gate, and
  "only change unreviewed members".

**8. Which decisions would benefit from a visual interface rather than text-only review?**
Not boundary drawing: the LLM's text rules did that as well as the graph. Plausible candidates,
untested:
- **(a) Convention choice across populations.** A matrix of surface × use × target, showing which
  convention applies where. Examples: GLUE vs. task, variant vs. parent, country vs. team, seam
  vs. fast bowling.
- **(b) Consequence preview of a proposed rule.** Counts and examples of what the rule would
  change, by document and column, before authorization. This is where a blanket rule's damage
  would be caught (CWEB: 33 damaged at 50 judgments).
- **(c) Reference-authority decisions.** Examples: VOC vs. VOC 2007 for the same class cells; NIL
  vs. a now-existing entity.
- Whether visualization beats a text summary of E's rule plus sampled consequences for these is
  **unmeasured**.

**9. Is the contribution distinct from prior work?**
- *Klie et al., ACL 2020* (human-in-the-loop EL with recommenders): about *annotating*, not
  repairing populations. Distinct, but it already shows that human + recommender beats either
  alone.
- *CleanCoNLL* (Rücker & Akbik, EMNLP 2023): semi-automatic, expert-checked relabeling of
  CoNLL-03 using its AIDA links. This is a direct precedent for *governed bulk annotation repair*
  of entity-linked text, done offline by the dataset authors.
- *VISTA* (TVCG / VIS 2025; validation of foundation-model *image* labels with human expertise):
  the closest visual-analytics framing; it covers segmentation labels, not entity links. We read
  only its abstract.
- *Re²-DocRED* (EACL 2026; training-free LLM pipeline with user-specified reasoning and schema
  constraints): directly occupies "user-specified reasoning + LLM repairs annotations at scale".
  That is the space arm E demonstrates works.
- *Prompted weak supervision (EuroVis 2025)*: **we could not locate this paper** and do not
  characterize it.
- A paper claiming that *learned graph boundaries* beat an LLM rule baseline is not supported by
  our data. A paper about *governance of LLM-proposed bulk repairs* would need to show human value
  that CleanCoNLL-style offline relabeling and Re²-DocRED do not provide: interactive authority
  over conventions and the reference, with consequence preview.

## Recommended pivot

**From:** "a human teaches the boundary; a GNN generalizes it".

**To:** "an LLM proposes target-and-scope rules from a few human decisions; the human governs
conventions, supplies missing targets, and authorizes bulk changes against a consequence
preview".

Concretely:
1. **Replace HarmonyGNN** in the propagation path with E-style rule inference. Keep a
   same-surface population restriction and a similarity floor as hard safety constraints.
   - The GNN can be removed with identical results on all datasets.
   - AGENTS.md's invariants (preview, approval, visible exclusions, transactional apply,
     provenance) remain the right product constraints.
2. **Make convention and target decisions first-class review objects**, not individual cell
   corrections. The measured value of a seed was the label it carried.
3. **Target datasets where errors repeat.** WNED-WIKI shows that when errors are one-offs, no
   propagation method does much better than direct correction.
4. **Evaluate against a real competitor next.** Compare:
   - a search-tool agent (A with search);
   - that agent + E-style rules from 5–20 human decisions;
   - the same + a consequence-preview interface.
   Use **real reviewers** and an **adjudicated** reference. CleanCoNLL already provides one for
   AIDA; adjudicate the queues in `outputs/adjudication/` for the others (two reviewers, κ
   reported).

## What would change this verdict

**Toward GO for boundary teaching:**
- A dataset where C or another learned boundary beats E and a same-surface threshold on
  adjudicated labels, at equal judgments, by more than one trial sd.
- Plausible places to look:
  - very large populations, where per-mention LLM calls become expensive (the cost argument for a
    graph);
  - modalities where an LLM cannot read the context.
- Neither condition occurs in the four datasets tested.

**Toward NO-GO for the human-governed framing as well:**
- If a search-capable agent closes the "target not retrieved" gap, *and* adjudication shows the
  convention disagreements are reference errors rather than legitimate alternatives, then the
  remaining human value is small.
- Against this so far: CleanCoNLL's experts sided with the reference, not the agent, on the AIDA
  NIL disputes we examined.

## Limitations

- **Simulated reviewer and reference-label scoring.**
  - CleanCoNLL (AIDA only) is the one expert-corrected reference. It left the ranking unchanged.
  - CWEB and WNED-WIKI gold is automatic, and a seed transmits its convention whether or not it
    is right.
- **Small LLM pools.** 20 populations per dataset; a one-run agent (A was not repeated).
- **E coverage.** E ran 5 trials at every budget on S2abEL and both AIDA references, but only at
  20 judgments on CWEB and WNED-WIKI ($10 cap).
- **Weak initial annotations.** A context-free prior linker inflates the room for repair relative
  to a strong linker. The prior study found AIDA leverage collapses when REL links are repaired.
- **Split deviations.**
  - S2abEL: one fixed topic split instead of the official 10 folds; no paper-text context;
    archived KB missing 14% of gold targets.
  - ZELDA test sets: our hashed 30/70 dev/test split is not an official split.
- **Agent design.** A had no search tool, a fixed candidate list, and reasoning effort "low".
- **No seen/unseen-entity breakdown; WikiWiki not run; Re²-DocRED not investigated.**
