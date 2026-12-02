# 6 Evaluation

We evaluate the computational contributions of Sections 4 and 5 on authentic data, and illustrate the interface
through researcher-driven case studies. We did not conduct a user study. Accordingly, we make no claims about review
speed, cognitive load, usability or human performance (Section 7).

## Setup

**Protocol and freezing.** Before any inference we froze the following (`protocol.json`):

- the datasets and cases;
- one convention template per word class (pronoun, noun, table cell);
- the model (gpt-5.6-sol, low reasoning effort) and the prompt versions;
- the scoring rules and the counterexample-selection rule.

**Readings and recordings.**

- Each case's reading was produced once by the system's own *Interpret with AI* path: intent recovery, P1, and the
  intent's requirements. It was then frozen.
- All model and Wikidata answers were recorded, and every reported number is recomputed offline from these recordings.
- Benchmark references were read only by a scoring script, and only after inference and after the 6.2 scenarios had
  been chosen.

**Cases.** Fourteen held-out cases were never used to develop the contextual stages:

- **11 Reddit EL text populations (155 mentions):** pronouns *him*, *it* and *they*; nouns *game*, *history*, *life*,
  *love*, *man*, *movie*, *women* and *years*.
- **3 MAmmoTab table populations (160 cells):** *Liberal*, *Netherlands* and *Los Angeles*.

Both datasets were selected label-blind, and the baseline annotations under repair are ReFinED's and GRASP's
published links. Five development cases are reported apart.

**What could not be compared.** AIDA, MSNBC and Mewsli-9 do not permit sending text to the provider, so only their
deterministic path could run. WikiHow-Wikidata is not integrated. BioDivTab has only a development case.

## 6.1 Intent-grounded repair quality

**Conditions.** We compare three conditions on identical readings, baselines and Wikidata snapshots:

- **A**, deterministic compilation of the frozen reading;
- **B**, the same reading plus contextual inference (P2a → verified candidates → P2b);
- **A-named**, a deterministic baseline added before any reference was read: the noun conventions' own named
  general-sense target (for example, *history*, Q309), applied wherever the reading's scope holds.

**A and B.**

- **A abstains on all 315 occurrences.** P1 represented every frozen convention, including the table convention, as a
  contextually determined target. The deterministic planner cannot resolve such a target ("no target established").
- **B is the first condition that can act on these conventions.** It proposes 59 repairs, retains 156 annotations as
  already correct, withholds 21 as outside the convention in context, and abstains on 79:
  - 26 uncertain;
  - 53 with no verified candidate.
- **Evidence grounding.** Every B proposal (59 of 59) cites a quotation verified against the source and targets a
  Wikidata item whose obligations passed. 94 model quotations failed verification and were discarded.

**Agreement with references.** Benchmark references bound what we can claim.

- **Tables, which have complete CEA ground truth.**
  - Only 2 of B's 8 proposals match the reference (Wilson 95% CI 0.07–0.59). B corrects 2 of 40 erroneous baseline
    cells and breaks 1 of 120 correct ones (net +1).
  - Most residual errors are granularity mismatches: the ground truth links season entities, a state party branch and
    *Kingdom of* the Netherlands, which our convention did not request. B retains 21 of the 40 erroneous baseline links
    as already correct.
  - Our predeclared assumption that the table convention matches the benchmark's policy therefore did not hold.
- **Reddit nouns, where the 2-of-3 majority labels 43 of 113 mentions.**
  - A-named's proposals agree with the reference on 31 of 32 (0.84–0.99). It corrects 31 of 32 erroneous links and
    breaks none.
  - B's proposals agree on 8 of 17 (0.26–0.69). It corrects 8 of 32 and breaks none.
  - Of B's nine disagreements, six link *movie* to the specific film discussed, as the convention asks, where the
    benchmark links the concept *film*. These are differences of policy, which the references cannot adjudicate.
  - Three are errors under the convention as well: "my country's history" → *Taiwan*; "college football history" →
    *college football*; and the verb in "Love Lukaku" → *Romelu Lukaku*.
- **Reddit pronouns.** The reference labels 1 of 42 mentions, so pronoun repairs are unevaluable against it. All
  correctness judgments under the conventions await the independent adjudication prepared in the package.

**Variance.** Re-running P2 on identical inputs flipped 27 of 315 applicability judgments and changed 13 final labels.
It never changed a selected target (0 of 207).

**Reading.** On these data, contextual inference makes context-dependent conventions executable and keeps every
proposal grounded. Measured against the benchmark references, it is conservative: low coverage, many abstentions, and
lower agreement than a deterministic general-sense target on nouns. We do not claim that it improves repair accuracy.
The development cases show its complementary value:

- On Reddit *money*, a deterministic US-dollar reading proposed 22 repairs, broke 7 of 7 reference-correct links and
  matched the reference on 0 of 8 proposals.
- Contextual inference withheld 23 of the 25 mentions and proposed one repair.

These are development data and are not used as evidence of generalization.

## 6.2 Counterexample-guided semantic refinement

**Protocol.** Under the frozen rule, each held-out case's B decisions were read in a fixed order, and the first one
contradicting the convention was challenged, up to six scenarios. The three table cases yielded no counterexample that
P3 accepts, so all six scenarios are on Reddit.

**Scenarios.**

- One scenario became void. Adding the accepted examples re-read the population, and the challenged occurrence's
  baseline outcome changed.
- Of the remaining five:
  - P3 returned an executable reusable refinement for one (*history*: an expression is an idiom only when "history" is
    itself non-referential).
  - It returned `no_generalization` for four:
    - two idioms whose existing links are kept because "does not apply" withholds rather than unlinks;
    - one retrieval failure;
    - one convention that the intent stage had misread ("Love Lukaku": P3 deferred to an intent principle of "the object
      of affection").
- P3's diagnoses of these four were mixed:
  - In the retrieval case it correctly located the failure in candidate selection.
  - In the two idiom cases it noted that the reading already excludes idioms, but missed that the plan keeps the
    existing link.
  - In the *love* case it defended the misread intent.
- No refinement relied on incidental lexical or metadata cues.
- The deterministic alternatives did. For "Love Lukaku" they offered a rule keyed on the next word, a thread
  identifier, and conditions on subreddit and post type that would reach 3 and 6 unrelated mentions.

**The one refinement.**

- **Partition.** 1 repair change (the challenged occurrence, now *history*), 0 scope-only changes, 11 unchanged.
- **Accepted examples.** Preserved as checked.
- **Authorized recompile.** Identical to its preview, with no new model calls.
- **Generality.** It reached no further occurrence, so on this population it behaves like an exact exception. We
  therefore have no evidence from held-out data that P3 generalizes beyond the challenged occurrence.
- **Re-inference.** Because the refinement replaced an intent requirement rather than adding one, the what-if re-read
  all 12 occurrences. The variance safeguard for added requirements did not apply.
- **Independent review.** Rubric judgments (faithful, supported, meaningful, appropriate additional effects) are
  pending independent review.

## 6.3 System reliability and generalizability

**Determinism.** Replaying the recordings reproduced every per-occurrence plan byte for byte, within and across
processes, and matched the live run.

**Retrieval and candidate checks.**

- Every P2b selection lay within its Wikidata-verified candidate set (215 of 215).
- Ambiguous or missing candidates never became proposals.

**Fault injection.**

- Deleting the Wikidata facts of every proposed target produced no false proposals in 14 of 14 cases. The contextual
  stage instead reported itself unavailable for the whole case.
- Changing a reading's semantic key never reused a pinned judgment.
- A scope-only change (an occurrence exception) reused all of them.

**Interface tests.**

- The View 4 tests confirm exact occurrence-ID correspondence between plans and glyphs, exhaustive accounting in the
  repair flow, and exact Proposed-entity regrouping.
- They also confirm stable Context positions across A/B at a fixed field size.
- One test fails deterministically: opening the group inspector resizes the field, and the Context layout is recomputed
  for the new size.
- In View 4, a *wrong entity* challenge offers only a per-occurrence entity choice. P3 is reachable from the interface
  only for *out of scope* challenges.

**Generalization.** The same adapter, planner and views served text and tables without modification.

**Runtime.** Measured on an Apple M2 with live Wikidata:

- **Model time.** Intent recovery and P1 take 16–34 s per case. P2 takes 18–28 s per case for 9–60 occurrences,
  because batches run concurrently. P3 takes 5–7 s.
- **Offline work.** What-if previews from pinned judgments take 2–16 ms, and deterministic planning takes about 1–2 s
  with live Wikidata.
- **Tokens.** The evaluation used about 0.96 M input and 0.22 M output tokens.
- **Bottlenecks.** Provider latency dominates. Candidate retrieval limits quality: 53 abstentions lack a verified
  candidate even where the referent is named, such as *Donald Trump* or *The Prestige*.

## 6.4 Visual analytics case studies

Three researcher-driven walkthroughs on held-out data, with recorded answers and no live model, illustrate what the
coordinated views reveal (Figures X–Y).

1. **Reddit *history*.** The repair flow and entity legend expose how one convention yields different outcomes across
   twelve mentions. The occurrence card exposes a wrong possessor-for-history repair before authorization.
2. **Reddit *love*.** View 4 shows that the only rule offered for a counterexample is a wording match reaching just
   that mention, and previews the exact exception as one prevented repair with nothing else changed. The underlying
   error came from intent recovery, which no view flagged.
3. **MAmmoTab *Los Angeles*.** View 2 shows a cell in its verified table, and the AL West / NL West columns distinguish
   *Angels* from *Dodgers*. The Proposed-entity layout's rim records each occurrence's prior target. All three proposed
   team links nonetheless differ from the benchmark's season entities.

These walkthroughs demonstrate capabilities, not effects on reviewers.
