# 03: Inconsistency taxonomy (operational definitions)

## Unit of analysis

A **case** is one *mention population*: all units in one dataset that share the conservative mention
key (Phase 1 normalization: NFKC, case-fold, whitespace collapse, edge-punctuation strip).

A case enters the study only if its reference answers are **incompatible**:

- An answer is the set of acceptable QIDs, plus NIL if NIL is acceptable.
- Two answers are compatible if the sets intersect. Tough Tables and BioDivTab list alternatives, so a
  cell labelled `Q1 Q2` does not conflict with one labelled `Q2`.
- Incompatibility is necessary, never sufficient, for an inconsistency.

## Categories

Each case receives **one primary category**: the one explaining most of the disagreement among the
units shown. A case may also carry secondary notes.

**"Genuine inconsistency"** below means T2 (with no coherent policy), T3, T4 or T5.

| Code | Name | Operational test | Evidence required | Counted as inconsistency? |
|---|---|---|---|---|
| **T1** | Legitimate contextual variation | The units refer to different entities, and the source context of each unit identifies its entity. Examples: a city vs its team; two different people; a ship vs a place. | Context showing the difference (different role, sport, period, co-mentions); entity definitions that fit each context. | **No** |
| **T2** | Annotation-convention disagreement | The units are used the **same way**, in the same grammatical/semantic role, but labels follow different conventions. Conventions seen so far: country vs national team; historical state vs continuant; coarse vs specific; NIL vs linked; event vs edition. | Shared role (same sentence pattern, same column semantics). Both targets must plausibly fit that role under *some* policy. | **Only when no coherent policy explains the split.** If a coherent policy does explain it (e.g. "team when it competes, country in a dateline"), the case is **T1**. |
| **T3** | Apparent reference-label error | A label is incompatible with its mention *and* context: wrong person, wrong place, a different kind of thing, a disambiguation page, or a typo-like slip. | The target's own definition contradicts the context. An LLM preferring another link, or today's Wikidata label differing, is **not** sufficient. | **Yes (suspected)** |
| **T4** | Knowledge-base temporal drift | The difference arises from KB or Wikipedia change: a title that redirected differently at annotation time; items merged, split or deleted; an entity added after the snapshot (so NIL then, linked now). | **Historical provenance is mandatory:** a dated Wikipedia revision (`wikipedia_at`), a Wikidata item redirect, or dataset changelog evidence. A plausible-sounding story is not enough; without provenance the case is T6. | **Yes**, but it is an artefact of the KB version, not of annotator judgement. |
| **T5** | Duplicate / augmentation inconsistency | Equivalent or near-equivalent source records (same document text, same row, augmented table copy) carry incompatible labels. | Identical or near-identical context (detector A2), or shared source family. Augmented copies count **once** per original family. | **Yes** (provable as an inconsistency; which label is right may stay open) |
| **T6** | Unverifiable / underdetermined | Several targets remain plausible: context too thin (one table cell, a headline), entity definitions overlap, or a convention is needed that the dataset never documented. | — | **No**: never forced into an error category |

## Decision order

The categories overlap, so they are applied in this order:

1. **Provable duplicates first.** Identical context with incompatible labels is **T5**. Whether the
   cause was also a convention or an error is recorded as a note.
2. **T4 only with dated evidence.** If the case otherwise looks like T4, it becomes T6.
3. **T1 when context explains everything.** If every unit's context identifies its own entity, the
   case is T1, even when the targets are related (team vs city) or the population mixes kinds.
4. **Same role, same thing.** If units with the *same* role refer to the same thing but are labelled
   differently:
   - **T3** if one label contradicts the context outright;
   - **T2** if each label is defensible under some convention.
5. **Otherwise T6.**

## Evidence attached to every case

These items are preserved in `candidates.csv` and the adjudication packets:

- **Each shown unit:**
  - its context (AIDA ±25 tokens; tables: the header plus the row's other cells);
  - source id and source family;
  - role (AIDA NER tag; table header).
- **Each reference answer:** label, description, instance-of classes, coarse kind, enwiki title,
  redirect status, inception and dissolution dates.
- **Relation between the two largest answers.** This is computed from Wikidata, is descriptive, and is
  not a verdict. Values:
  - `nil_vs_linked`
  - `merged_items`
  - `historical_succession` (replaces / replaced-by / follows, or shared-name historical state)
  - `part_whole` (subclass, part of, located in, parent taxon, country)
  - `team_vs_place`
  - `same_kind_distinct`
  - `different_kind`
- **For AIDA:** the 2010 status of the gold Wikipedia titles (`wikipedia_at`, 2010-08-17) and their
  2023→2026 resolution. This is the historical provenance that T4 requires.
- **Which detectors flagged the case, and their scores.** This is kept *out of* the blind review
  packet.
- **Uncertainty:**
  - Reviewers record confidence (low / medium / high).
  - The LLM records an uncalibrated `self_reported_strength`.
  - Neither is a probability.

## Verification tiers (05_verification_report.md)

| Tier | Meaning | Who/what establishes it |
|---|---|---|
| **V0 deterministic** | Provably inconsistent: identical normalized context with incompatible answers, not explained by an item redirect. Proves that *the reference is self-inconsistent*, not which label is wrong. | Code (detector A2 plus redirect check) |
| **V1 human-verified** | Two independent qualified reviewers agree on the category after blind review. | **Pending:** no human reviewers in this study |
| **V2 LLM-concordant (unverified)** | The experimenter review (Claude, an LLM, not blind to the detectors) and Method C (gpt-6-astra) independently give the same category, with cited evidence. | Two different LLMs. **Not** independent human verification. |
| **V3 single-LLM judgement (unverified)** | Only one of the two reviews supports it, or they disagree. | — |

Nothing below V1 is reported as a **confirmed error**.
