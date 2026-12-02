# Instructions for Reviewer {reviewer}

Thank you for reviewing. You are one of **two** people who did not build this system and did not write the conventions.
Please work **alone**, and do not compare answers with the other reviewer until both of you have finished both sheets.
Your answers become the reference labels the study is scored against. Nothing in these sheets has been filled in for
you, by a person or by a model.

This package contains exactly three files:

| File | What to do |
|---|---|
| `INSTRUCTIONS.md` | This document. Read it first. |
| `R1_text_referents.csv` | Fill in: 136 text items. |
| `R2_table_referents.csv` | Fill in: 91 table items. |

## Rules

- **Fill in only the two CSV files in this package.** Edit them in a spreadsheet program, and save them as CSV (UTF-8)
  with the same file names and columns (see *Saving the files* below).
- **Look nothing up in Convera/VisRevamp, in the benchmark files, or in any model.** That includes ChatGPT, Claude,
  Gemini, Copilot and similar tools.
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

**Reading the table rows.** The `header` and each line of `rows_with_cell` list the columns in the same order, separated
by ` | `. An empty slot in the header means the source table has no verified header for that column. The header text is
the source's own; it can look odd (for example a year split into "86" and "1886"), and that is how the table was
published.

## Effort

| Sheet | Items | Rough time |
|---|---|---|
| R1 | 136 | about 2.5 hours |
| R2 | 91 | about 1.5 hours |

You can stop and resume at any time; just save the file.

## Saving the files

- **Only fill the last five columns** (`referent_qid`, `referent_is_none` or `not_established`, `undecidable`,
  `confidence`, `reason`). Do not edit, add or delete rows, and do not edit the `item` column.
- **Spreadsheet programs.**
  - In **LibreOffice Calc** or **Google Sheets**, open or import the file as *UTF-8, comma-separated*, and save or
    download it as CSV.
  - In **Excel**, use *File → Import* (Data → From Text/CSV) with file origin *UTF-8*, and save as
    *CSV UTF-8 (Comma delimited)*.
  - The table rows contain line breaks inside a cell; that is expected.
- **Keep the file names** `R1_text_referents.csv` and `R2_table_referents.csv`.

## Returning your files

1. When both sheets are complete, **stop editing them**. They are frozen from then on.
2. Send both CSV files to the study author only, not to the other reviewer, and say that you are **Reviewer {reviewer}**.
3. The author will check that every row is filled validly, and may return a sheet to you with a list of rows to
   complete. Only blank or invalid rows are listed. You will not be told any answer.

## Afterwards: resolving disagreements

When both reviewers have returned their sheets, the author compares them and sends both of you the list of items where
your answers differ. Agreement is computed before this step and reported as it is.

- Meet with the other reviewer, and resolve each listed item together, citing the text.
- Write the agreed answer in the resolution sheet the author sends you. It has the same columns, one row per
  disagreeing item, and your joint `reason`.
- If you cannot agree, ask a third person who has seen neither answer, and say so in `reason`.
- Do not change your own original sheets during or after this step.
