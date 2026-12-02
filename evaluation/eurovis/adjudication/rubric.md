# Adjudication rubrics (for independent reviewers)

These rubrics are applied by people who did not author the conventions, the counterexamples or the
system. Do not consult the system's own explanations (P2 "meaning", P3 "distinction" or "rationale")
before you record your judgment. The packets hide the condition (A or B), the benchmark reference and
the model's rationale.

## R-6.1 · Is the planned outcome correct under the convention?

Each item shows:

- the convention;
- the mention in its source context: the comment and its thread title, or the table row with its
  headers and caption;
- the current link;
- the planned outcome: a new link, keep, or leave unlinked/withhold.

| Field | Values |
|---|---|
| `referent` | The Wikidata item the mention refers to under the convention, `none` if the convention says it stays unlinked, or `cannot_tell` |
| `planned_outcome_correct` | `yes` / `no` / `cannot_tell` |
| `error_type` (when `no`) | `wrong_entity` (a different entity of the right kind), `wrong_granularity` (specific vs general concept), `should_not_apply` (the convention excludes it), `should_apply` (it was withheld, but the convention covers it and the referent is clear), `span_error` (the span is not the word the convention is about) |
| `confidence` | `high` / `low` |
| `note` | free text, citing the words of the source that decide it |

Two reviewers judge every item independently. Report Cohen's κ on `planned_outcome_correct`.
Disagreements are resolved by discussion, and the resolution is recorded separately; it does not
overwrite either reviewer's judgment.

## R-6.2 · Refinement quality (one sheet per scenario)

Each sheet shows:

- the convention;
- the challenged occurrence in context, with the reviewer's written reason;
- the refinement's added or changed clause, as text;
- the list of additional affected occurrences, in context.

It does not show P3's own explanation.

| Criterion | Question | Values |
|---|---|---|
| Faithful | Does the refinement express the reviewer's stated reason, and no more? | yes / partly / no |
| Supported | Is the distinction visible in the challenged occurrence's source text? | yes / no |
| Meaningful | Is the distinction semantic, or does it rest on incidental words, metadata or position? | semantic / incidental |
| Executable | Was the refinement compiled and its partition recorded, as the harness reports? (filled in mechanically) | yes / no |
| Additional effects | For each additional affected occurrence: is the new outcome appropriate under the convention plus the reviewer's reason? | beneficial / harmful / neutral / cannot_tell |
| Overgeneralized | Does the refinement reach occurrences the reason does not cover? | yes / no |

A refinement that affects no additional occurrence is recorded as "behaves as an exact exception on
this population". It is not counted as evidence of generalization.
