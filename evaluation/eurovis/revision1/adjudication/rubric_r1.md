# Revision 1 adjudication rubric (for independent human reviewers)

**Who.** Two reviewers who did not build VisRevamp and did not write the conventions. Work independently, then
reconcile disagreements and record both original judgments. Do **not** open
`KEY_r1_heldout.DO_NOT_OPEN_BEFORE_ADJUDICATING.json` until both reviewers are finished.

**What you judge.** Each row shows a convention, a mention in its source (a Reddit thread title and passage, or a table
row) and its current link. `packet_r1_heldout.csv` also gives two outcomes, X and Y, produced by two versions of the
system in hidden order. Judge each outcome **only against the convention as written**, not against what you think the
benchmark says or what you would have preferred.

| Field | Values | Meaning |
|---|---|---|
| `X_under_convention`, `Y_under_convention` | `correct` / `incorrect` / `cannot_tell` | Is the resulting annotation what the convention prescribes for this mention? "Keep the current link" is correct only if the current link is what the convention prescribes. Use `cannot_tell` only when the source genuinely does not settle it. |
| `harmful` | `X` / `Y` / `both` / `neither` | An outcome is harmful when it **replaces a correct annotation with an incorrect one**, or removes a correct link. Keeping an existing error is not harmful (it is a missed repair). |
| `correct_under_convention` (`packet_r1_nil.csv`) | `correct` / `incorrect` / `cannot_tell` | Is removing the link (NIL) what the convention prescribes here? |
| `notes` | free text | Especially when the convention itself is ambiguous for this mention. |

**Guidance.**

- *Specific vs. general sense (nouns).* The convention links the specific entity the word names or stands for, and
  otherwise the named general concept. Linking a related entity is **incorrect**, for example:
  - the country *whose* history it is;
  - the person *who is* loved;
  - the team *in* a game.
- *Stays unlinked.* "When it does not refer to anything (an interjection, a form of address, part of an idiom) or the
  referent cannot be established, it stays unlinked."
  - Where the mention refers to nothing, a NIL outcome is correct.
  - Where the referent merely cannot be established, both "no link" and "keep the current link" are acceptable **only
    if** the current link is not itself wrong.
- *Tables.* "When the table does not establish which one, the cell stays as it is." Changing a cell the row does not
  disambiguate is incorrect. A finer-grained entity (a season, a state branch of a party) is correct only if the row
  establishes it.

Save filled copies as `packet_r1_heldout.<reviewer>.csv` and `packet_r1_nil.<reviewer>.csv`. Then
`backend/.venv/bin/python -I backend/scripts/eurovis/revision1/adjudicated_r1.py` joins them with the key and reports,
per condition (O, R) and per reviewer, the outcomes judged correct and harmful, with inter-reviewer agreement.
No model reads or fills these files.
