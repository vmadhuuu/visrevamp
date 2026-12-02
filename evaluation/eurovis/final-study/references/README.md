# Instructions for the two independent reviewers (final study)

Thank you for reviewing. You are one of **two** people who did not build this system and did not write the conventions.
Please work **alone**, and do not compare answers with the other reviewer until both of you have finished both sheets.
Your answers become the reference labels the study is scored against. Nothing in these sheets has been filled in for
you, by a person or by a model.

## Rules

- **Work only in your own folder**, `reviewer_A/` or `reviewer_B/`. Edit the CSV files in a spreadsheet program and save
  them as CSV, keeping the same file names and columns.
- **Do not open `keys/`, `resolved/` or anything outside `references/`.** They contain what the systems produced and
  which item is which.
- **Look nothing up in Convera/VisRevamp, in the benchmark files, or in any model.**
  - Wikidata (wikidata.org) is allowed, to find or check an item's Q-number.
  - Wikipedia is allowed, to understand what an entity is.
- **The convention printed in each row decides.** Judge each item only under that convention. Do not judge by what you
  would have linked, or by what a benchmark would say.

## Sheet R1: text (`R1_text_referents.csv`)

Each row shows:

- a convention;
- the subreddit and the thread title;
- the whole comment, with the word under review in `[[double brackets]]`.

Fill **exactly one** of the following:

| Column | Put | When |
|---|---|---|
| `referent_qid` | a Wikidata Q-number, e.g. `Q7188` | What the bracketed word refers to under the convention: the specific entity when it names or stands for one, otherwise the general concept the convention names |
| `referent_is_none` | `yes` | The convention says it stays unlinked: it refers to nothing (an interjection, a form of address, part of an idiom), or the text does not establish its referent |
| `undecidable` | `yes` | You cannot decide even after reading the whole comment and the thread title. Say why in `reason`. |

Then fill:

- `confidence`: `high` or `low`;
- `reason`: one short sentence that quotes the words that decide it (for example *"'the government' = 'Trudeau's
  government' in the previous sentence"*).

Write the reason in your own words. It is the reason a simulated reviewer gives later, so it must not mention any
system.

Notes:

- **The general concept is named in the convention** (for example *"government (Wikidata Q7188)"*). Use exactly that
  Q-number when the general sense is meant.
- **"Referent cannot be established" means `referent_is_none`, not `undecidable`.** Under these conventions such
  occurrences stay unlinked. Use `undecidable` only when you cannot tell which of these answers the convention
  prescribes.
- **Do not guess a Q-number.** Look it up. If you know the entity but Wikidata has no item for it, put `undecidable` and
  explain in `reason`.

## Sheet R2: tables (`R2_table_referents.csv`)

Each row shows:

- the table convention;
- the table's caption and header;
- some of its rows, with the cell under review in `[[double brackets]]` on the row marked `→`.

Fill **exactly one** of the following:

| Column | Put | When |
|---|---|---|
| `referent_qid` | a Q-number | The entity the cell denotes in this row: a place, team, party, person, season, and so on, at the granularity the row establishes |
| `not_established` | `yes` | The table does not establish which of the same-named entities is meant. Under the convention the cell then "stays as it is". |
| `undecidable` | `yes` | You cannot decide. Explain in `reason`. |

Then fill `confidence` and `reason` as for R1.

A finer entity is the answer only if the row establishes it. For example, "Liberal" in a row that shows a Canadian
province establishes that province's Liberal party, not the federal party.

## Effort

| Sheet | Items | Rough time |
|---|---|---|
| R1 | 136 | about 2.5 hours |
| R2 | about 100 (a stratified sample) | about 1.5 hours |

## After both of you have finished

1. **Freeze your files** and do not change them afterwards.
2. **Run the scorer:**
   `cd backend && .venv/bin/python -I scripts/eurovis/final_study/score_references.py`.
   It reports Cohen's κ and percent agreement per sheet, and lists the items you disagree on.
3. **Resolve every disagreement together**, citing the text. Write the agreed answer in
   `resolution/R1_text_referents.csv` or `resolution/R2_table_referents.csv`, using the same columns and one row per
   disagreeing item, with your joint `reason`. If you cannot agree, ask a third person who has seen neither answer, and
   say so in `reason`.
4. **Run the scorer again.** A sheet is *complete* only when both of you filled every row validly and every disagreement
   has a resolution. Only then does it write `resolved/`, which the study's scoring and simulation read.
5. Report κ **before** resolution, together with the results.

The sample design (`sample_design.json`) explains which table cells were sampled and why. It shows only counts per
group, never any system's output for an item.
