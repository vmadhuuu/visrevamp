# Research recommendation: does human-guided contextual repair add value beyond autonomous AI?

**Short answer.** In this pilot a strong autonomous agent already does the part VisRevamp was
built around, deciding *where* a correction applies, at near-oracle quality and for cents per
population. Its failures are almost all about *what the right target is under an unstated
convention*: granularity, metonymy, compound-cell conventions, historical entities, and NIL
relative to an old KB. A reviewer's plausible value lies in **stating conventions, adjudicating
suspect gold, and authorizing bulk changes**, not in drawing boundaries. VisRevamp's framing
should change accordingly.

## Scope of the evidence

- **Model and budget.** `gpt-6-astra`, one run per task. Spend $10.88 of the $20 cap ($9.46
  metered + $1.42 conservatively booked for requests whose usage was lost).
- **Pilot size.** Per dataset: 40 random occurrences, 6–9 populations, 4–6 oracle seeds.
- **Selection.** The challenge populations were selected with gold (reported separately from
  the random ones).
- **Adjudication.** Failure categories are the author's own, unblinded judgment.
- **No humans were studied.** Every "reviewer could…" statement below is a hypothesis.

## 1. Which datasets satisfy the conditions for contextual bulk repair?

- **AIDA: yes.** 404 cross-document heterogeneous populations of size ≥5, and 218 that mix NIL
  and linked targets. The heterogeneity is genuine contextual metonymy (place / team / state).
- **Tough Tables: structurally yes, but artificially.** 432 cross-family heterogeneous
  populations of size ≥5, but adversarial homonyms and synthetic misspellings dominate. 34% of
  occurrences are in noise copies, and 22 families straddle the official Valid/Test split.
- **BioDivTab: no.** 8 heterogeneous populations, 1 of them cross-source. Repetition is mostly
  augmentation. Its value is as a probe of **annotation conventions** and gold errors.
- **WikiWiki: untestable.** S3 access is denied. Even if accessible, links are unverified
  hyperlinks with no offsets.
- **No dataset provides naturally occurring erroneous links.** The only candidate found is
  Wikipedia disambiguation-link fixes (feasibility only).

## 2. Do strong agents make meaningful linking errors with full context?

- **Against gold, yes on two of three datasets.** B1 accuracy: 2T 0.975, BioDivTab 0.55,
  AIDA 0.675.
- **As reasoning errors, rarely.** Of 32 B1 errors, about 1 is clearly the agent's fault (a
  wrong namesake). The rest:
  - unstated conventions (16);
  - NIL drift or gold omissions, where the agent found a real matching item (5);
  - probable gold errors (6);
  - KG drift (2);
  - correct deferrals on corrupted or absent evidence (2).
- **Anonymized headers did not hurt.** 2T cells with only anonymized headers were linked
  correctly from row context.
- **On AIDA, a convention-trained linker beats the frontier model.** REL scores 0.725 vs the
  agent's 0.675 against AIDA gold. Replacing REL links with agent links would be net −1.

## 3. Can autonomous agents safely infer correction boundaries?

- **Given a correct target: yes.**
  - Oracle-seed boundary F1: 1.00 (2T), 0.93 (BioDivTab), 0.94 (AIDA).
  - Zero correct links broken, except the 6 from a BioDivTab gold inconsistency that no method
    or human could resolve.
  - The rules it writes are explicit and checkable.
- **End to end, scope was never the failure.** The agent partitioned populations by context,
  including **multi-target partitions** (AIDA `Pakistan`, `England`; 2T `Corning`, `Paul Davis`).
  The current VisRevamp boundary model can't express those. With agent-proposed seeds, every
  precision loss traced back to a target that departed from gold convention.

## 4. Repair leverage, and harm from careless propagation

- **Leverage is large when initial links are context-free.** 2T: +122 net, 0 broken, about
  $0.007 per net repair. BioDivTab: +19 net, 0 broken.
- **Leverage is modest when initial links come from a contextual system.** AIDA: +12 net on
  challenge populations, but −5 on random populations.
- **Blanket propagation is costly.**
  - On identical oracle seeds it broke 7 / 24 / 6 correct links (2T / BioDivTab / AIDA), against
    0 / 6* / 0 for the LLM judge (*the gold inconsistency).
  - On AIDA's agent-proposed seeds, blanket would turn +6 into **−26**.
- **The cheap topic/header filter is a serious baseline for text** (AIDA F1 0.89, 1 break) but
  weak for tables (2T F1 0.31).

## 5. Where do automated repairs fail, and can stronger AI fix it?

| Failure | Share | Stronger AI alone? |
|---|---|---|
| Unstated conventions (granularity, metonymy, compound cells, historical vs continuant, river vs basin) | most | **No.** The rule is absent from the source. It could only be reverse-engineered from gold, which is benchmark-fitting. |
| NIL relative to a 2010-era KB / gold omissions | AIDA 6 | **No.** It is a policy choice. |
| Gold errors and inconsistencies | BioDivTab 5 + DC-9-30 | **No.** Needs correction authority. |
| Factual disambiguation / retrieval | ~1 | Yes, plausibly. |
| Scope (too broad / too narrow / wrong grouping) | 0 observed | — |

- **The agent never deferred on a convention.** It handles policy questions as if they were
  matters of fact. This is the riskiest property for unsupervised bulk application: AIDA
  `Zairean` turned one confident, factually defensible decision into 5 broken links.

## 6. What could reviewers meaningfully contribute?

Hypotheses, ranked by the evidence:
1. **Conventions and policy.** For example: "link player-affiliation modifiers to the country",
   "use the continuant entity for historical names", "link the head concept of compound cells",
   "NIL means absent from the reference KB snapshot". One statement fixes many occurrences across
   populations: Kanawha, Allegheny, Susquehanna and Delaware share one rule. The oracle-seed
   results show the agent generalizes a convention correctly once it is given one (`England`
   4/4, BioDivTab month/year).
2. **Authority over gold.** Flagging inconsistent or wrong references (DC-9-30, Isoleucine →
   L-methionine) instead of propagating them.
3. **Authorization of bulk changes.** The agent's confidence is uninformative ("high" was wrong
   11/38 on AIDA and 18/40 on BioDivTab), and it doesn't defer on conventions. A human gate on
   population-level changes is the natural safety mechanism.
4. **Boundary drawing.** Little evidence of value beyond the agent. It may matter for corrupted
   sources and for domains where context is genuinely insufficient; neither was seen here.

## 7. Does the repair concept work across table and text containers?

- **Conceptually, yes.** The same population → seed → scope → consequence → authorization
  pipeline ran on tables and text through one adapter interface.
- **In the current implementation, not without work.**
  - View 2 must be replaced.
  - Evidence references and graph features are header/row-based and need an adapter and
    recalibration.
  - Coordinates are required in the schema.
  - Boundaries are single-target.
- See [generalization_assessment.md](generalization_assessment.md).

## 8. What should become the primary evaluation?

**Primary dataset: AIDA** (text). It has genuine heterogeneous populations and NIL mixing, and
REL provides a realistic contextual existing-link corpus. Also keep a *policy-adjudicated*
reference alongside AIDA gold.

Caveats to resolve first:
- obtain the official annotations by hand from MPI;
- clarify Reuters text licensing for publication;
- run REL locally or wait for the public API (it returned 502 for 24 of 79 pilot documents,
  which forced a documented, label-blind sample restriction).

Use **2T as a secondary table benchmark**, restricted to authentic (non-noise) families. Drop
BioDivTab as a boundary benchmark and keep it as a convention and gold-quality probe.

**Primary experiment: a convention-elicitation study, not a boundary-drawing study.** Compare,
on the same frozen REL-linked corpus:
- (a) the autonomous agent;
- (b) the agent plus a reviewer's one-sentence convention per population or corpus;
- (c) the agent plus one reviewer seed correction (the current VisRevamp interaction);
- (d) the agent plus reviewer authorization of the agent's proposed partitions.

Measure net correct-link gain, links broken, reviewer actions and time, scored against both
gold and an independently adjudicated policy reference. Requirements:
- conventions written by people who see only dev data;
- real participants, not an oracle;
- the cheap context filter included as a baseline.

**If (b) or (d) don't beat (a) by a margin worth the reviewer's time, the human-guided boundary
contribution should be dropped from the paper's claims.**

The current pilot already suggests (c) adds little *scope* information beyond (a). (c)'s value
would come from the convention the seed carries.

## Limitations

- Small samples (±15 points on n = 40); one model; one run.
- The challenge strata are gold-selected.
- Lookup-linked table corpora exaggerate repair leverage.
- AIDA is restricted to REL-available documents.
- Live Wikidata differs from the benchmarks' KG snapshots (redirects resolved; drift remains).
- Adjudication is single-annotator and should be repeated blind before publication.
- No result here measures human performance.
