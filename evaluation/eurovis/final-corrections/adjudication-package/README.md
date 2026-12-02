# Instructions for independent reviewers

Thank you for reviewing. You are one of **two** people who did not build this system and did not write the conventions.
Please work **alone**. Do not compare answers with the other reviewer until you have both finished every sheet.

Your judgments are the evidence. Nothing in these sheets has been filled in for you, by a person or by a model.

## Before you start

- **Your folder.** Work only in your own folder: `reviewer_A/` or `reviewer_B/`. Edit the CSV files in a spreadsheet
  program and save them as CSV, keeping the same names and columns.
- **Do not open `keys/`.** It says which system produced which outcome, and how the sets were labelled before you saw
  them. Open it only after both reviewers have finished.
- **Do not look anything up in the system.** Do not use VisRevamp/Convera, benchmark files, or model explanations. You
  may look up Wikidata (wikidata.org) to find or check an item's Q-number.
- **The convention decides, not your preference.** Judge each item only against the convention printed in its row.
  Ignore what you would have done, and what any benchmark says.
- **Use `cannot_tell` only when the source genuinely does not settle it.** Explain why in `notes`.

## The sheets

Do them in any order. Suggested order and rough effort:

| Sheet | Items | What you decide | Effort |
|---|---|---|---|
| `S1_referents_reddit.csv` | 155 | What the highlighted word refers to under the convention | ~2–3 h |
| `S2_r1_heldout_XY.csv` | 48 | Whether each of two outcomes (X, Y) is right under the convention | ~1 h |
| `S3_r1_nil.csv` | 2 | Whether "no link" is right. **Already answered by S1; see below** | 0 |
| `S4_refinements_6_2.md` + `S4_refinements_6_2_ratings.csv` | 6 scenarios | The quality of a proposed rule change | ~30 min |
| `S5_intent_fidelity.csv` | 140 | Whether a restatement keeps the meaning of the convention | ~1.5 h |
| `S6_failure_sources.csv` | 16 | Why a challenged outcome went wrong | ~30 min |

### S1: referents

Each row shows a convention, the comment with the word in `[[double brackets]]`, its thread title, and the current link.
Fill exactly **one** of the following:

- `referent_qid`: the Wikidata Q-number of what the word refers to **under the convention**;
- `referent_is_none`: put `yes` when the convention says it stays unlinked (it refers to nothing, or its referent cannot
  be established);
- `cannot_tell`: put `yes` when the text genuinely does not settle it.

Then fill `error_if_current_wrong` (from the list below), `confidence` (`high` or `low`), and a short `note` quoting the
words that decide it.

Values for `error_if_current_wrong`, filled only when the current link is not your referent:

- `wrong_entity`;
- `wrong_granularity`;
- `should_not_apply`;
- `should_apply`;
- `span_error`.

Some rows have a value in `also_answers`. Your S1 answer for that row is also used for the named S3 item.

*Example (not from the sheet).* Convention: "“bank” links to what it refers to in the comment … otherwise the general
concept bank (the financial institution)". Text: "I sat by the river [[bank]] all afternoon."

- The word means a riverbank, not the named general concept.
- If you judge that the riverbank sense is what the word "stands for", put the Wikidata item for a riverbank in
  `referent_qid`. Look it up; do not guess the number.
- If you read the convention as requiring the named general concept, write that in `notes` and choose the value you
  believe the convention prescribes.

### S2: held-out comparison (X and Y)

Each row shows a mention, its current link, and two outcomes, X and Y. Two versions of the system produced them, in a
hidden order that changes from row to row.

- `X_under_convention` and `Y_under_convention`: `correct`, `incorrect` or `cannot_tell`. Is the **resulting**
  annotation what the convention prescribes?
  - "KEEP the current link" is correct only if the current link is what the convention prescribes.
- `harmful`: `X`, `Y`, `both` or `neither`. An outcome is harmful when it **replaces a correct annotation with an
  incorrect one**, or removes a correct link. Keeping an existing error is not harmful; it is a missed repair.
- **Tables.** "When the table does not establish which one, the cell stays as it is."
  - Changing a cell that the row does not disambiguate is incorrect.
  - A finer-grained entity (a season, a state branch of a party) is correct only if the row establishes it.
- Many rows have `same_final_label` = True. Both outcomes then give the same annotation, so judge them the same way.

*Example.* Current link "Paris (France)". X = "KEEP the current link"; Y = "CHANGE to Paris Hilton". The text: "[[Paris]]
posted another selfie". Under a convention linking the entity the word names:

- X is `incorrect`, a missed repair;
- Y is `correct`;
- `harmful` is `neither`.

### S3: NIL items

Both rows are occurrences that are also in S1 (see `answered_by_S1_item`). You may **leave S3 blank**. The scoring then
uses your S1 answer: "no link" is correct exactly when you put `referent_is_none` = yes there. If you do fill S3
(`correct`, `incorrect` or `cannot_tell`), both answers are kept, and a mismatch is reported to you both.

### S4: refinement scenarios

`S4_refinements_6_2.md` shows, for each scenario:

- the convention;
- the challenged mention;
- the **reason given for the challenge**;
- the rule change the system proposed;
- the other mentions it reaches.

Some scenarios have no rule change to rate ("no_generalization"). Leave those rows blank except `notes`.

**Note on the reasons.** They were drafted by the AI assistant that helped build the evaluation, not by a human
reviewer. Judge whether each reason is itself right, and say so in `notes` if it is not.

Fill in `S4_refinements_6_2_ratings.csv`:

| Column | Question | Values |
|---|---|---|
| `faithful` | Does the rule express the reason, and no more? | `yes` / `partly` / `no` |
| `supported` | Is the distinction visible in the challenged mention's text? | `yes` / `no` |
| `meaningful` | Is the distinction about meaning, or about incidental words or position? | `semantic` / `incidental` |
| `overgeneralized` | Does the rule reach mentions the reason does not cover? | `yes` / `no` |
| `additional_effects` | For each other mention it reaches, is the new outcome right under the convention plus the reason? | One value per mention, separated by `;`: `beneficial` / `harmful` / `neutral` / `cannot_tell` |

### S5: intent fidelity

Each row shows a convention and one **statement** that restates part of it: a principle, a usage rule, or a
requirement. Decide whether the statement keeps the convention's meaning.

| `verdict` | When |
|---|---|
| `consistent` | Says the same thing, perhaps more specifically, without changing what gets linked |
| `redefines_target` | Changes **which entity** counts as the target (e.g. links the person *who is loved* instead of what "love" refers to) |
| `widens_scope` | Applies the convention to mentions it does not cover |
| `narrows_scope` | Excludes mentions it covers |
| `contradicts` | Says the opposite of a clause (e.g. "keep the link" where the convention says "stays unlinked") |
| `cannot_tell` | The convention does not settle it |

Fill `reviewer_words_quoted` with the convention's words your verdict rests on, and `confidence` (`high` or `low`).

*Example.* Convention: "“game” links … otherwise the general concept game (Q11410) … idioms stay unlinked."

- Statement "Link “game” to the sports team that plays the game" → `redefines_target`.
- Statement "Link every “game”, including idioms, to Q11410" → `widens_scope`.

### S6: failure sources

Each row is a challenged outcome. It shows:

- the convention and the source text;
- the current link and what the system did (`system_outcome`);
- the facts the system had (`trace_in_context`, `verified_candidates`): the only Wikidata items it was allowed to
  choose from;
- the challenge as it was posed (`challenge_concern`, `challenge_says_it_should_be`).

**About the traces and challenges.**

- The traces are those of the first evaluation's run.
- The challenges were written by the implementing AI assistant as test cases. If a challenge is itself wrong under the
  convention, put `no` in `challenge_is_valid` and explain.

Decide where the outcome actually went wrong:

| `true_source` | When |
|---|---|
| `semantic_applicability` | The question is a boundary of the convention's meaning (does it govern this use, and how) |
| `incorrect_target` | The right entity **was** among the verified candidates, and another was chosen |
| `retrieval` | The right entity exists in Wikidata but was **not** among the verified candidates |
| `insufficient_evidence` | The text does not settle it, so nothing should be proposed |
| `intent_misinterpretation` | The system's reading of the convention changed what the convention says |
| `cannot_tell` | — |

Also fill `semantic_boundary` (`yes` or `no`): is this a genuine boundary of the convention's meaning?

## After both reviewers finish: agreement and disagreements

1. **Freeze your files.** Do not change them after this point. They are the record of independent judgment.
2. **Compute agreement and list the disagreements.** Run:

   ```
   cd backend && .venv/bin/python -I scripts/eurovis/final_corrections/score_adjudication.py
   ```

   It reports, per sheet, Cohen's κ, percent agreement and the disagreeing items. The output goes to
   `../summary/adjudication_scores.json`.
3. **Resolve the disagreements.** Discuss each one, citing the text, and record the agreed value. Use
   `resolution/<sheet>.csv`: the same columns, one row per disagreeing item, with a `notes` entry giving the reason.
   - Your original files stay unchanged.
   - If you cannot agree, ask a third person who has not seen either answer. Record their value, and say so in
     `notes`.
4. **Score.** Run the script again. A sheet is `complete` only when both of you filled every row and every
   disagreement has a resolution. Report κ **before** resolution, together with the resolved results.
5. **Then open `keys/`, if you wish.** It shows which system was X or Y, and the labels the assistant had given S5 and
   S6. `keys/KEY_S6_failure_sources.json` notes a known problem with one item (F14). Please judge it from the trace you
   see, not from the key.

## What this package does not contain

- No benchmark gold;
- no model explanations or confidence;
- no AI-filled judgment.

`review_sheet_B.md` from the first evaluation is deliberately **not** included, because it shows the model's own
reasoning. The scoring script reads the systems' outcomes only to score your judgments; it never fills them.
