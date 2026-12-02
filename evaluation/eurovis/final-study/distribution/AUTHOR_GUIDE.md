# Author guide: running the independent reference review

This guide covers the final study's reference sheets (R1 text, R2 tables) and how they get to the two independent
reviewers and back.

- **Run every command from `backend/`.**
- **`P`** means `scripts/eurovis/final_study`.
- **The study folder.** Paths below that start with `distribution/` or `references/` are inside
  `evaluation/eurovis/final-study/`.

## 1. What to send

| Send to | File | sha256 |
|---|---|---|
| Reviewer A only | `distribution/Convera_review_Reviewer_A.zip` | `1a51cf7b…aac39ef` |
| Reviewer B only | `distribution/Convera_review_Reviewer_B.zip` | `8f3302fc…0dfd49a` |

**Contents.** Each ZIP holds one folder, `Reviewer_A/` or `Reviewer_B/`, with three files:

- `INSTRUCTIONS.md`: the judging rules of `references/README.md`, verbatim, plus how to save and return the files.
- `R1_text_referents.csv`: 136 items, blank.
- `R2_table_referents.csv`: 91 items, blank.

The two packages are identical except for the reviewer letter.

**Excluded on purpose:**

- `references/keys/`, which maps items to occurrences and table strata;
- `sample_design.json`, which describes the table sample by system action;
- every prediction, benchmark label and recording;
- the other reviewer's folder.

**Checks.** The packager `$P/package_reviewers.py` checks all of the following and records them in
`distribution/PACKAGE_CHECK.json`:

- every row reproduces exactly from its source (comment and thread title; caption, verified header and rows);
- every row has exactly one `[[mention]]`, and table rows have one `→` row;
- each noun convention names its general concept's Q-number, and the recorded Wikidata label and description match;
- no other Q-number appears, and no Q-number of any baseline, prediction, candidate or benchmark label appears;
- the item order is grouped by convention and seeded-random inside each convention, never sorted by stratum.

**Context.** Reviewers see at least the context the system saw: the whole comment instead of a window, and several table
rows instead of only the target row.

**Before you send.** Rebuild and check the packages; it is byte-deterministic:

```bash
.venv/bin/python -I $P/package_reviewers.py
```

**Choosing reviewers.** Use two different people who did not build Convera and did not write the conventions. Send each
ZIP separately, with no cc. Ask them not to use any AI tool; Wikidata and Wikipedia are allowed.

## 2. What reviewers complete

Both CSVs, every row. The first five columns are read-only context.

| Column | R1 (text) | R2 (tables) |
|---|---|---|
| `item` | T001–T136. Must not change. | C001–C091. Must not change. |
| `convention`, `subreddit`, `thread_title`, `comment_with_mention` / `convention`, `caption`, `header`, `rows_with_cell` | Context. The scorer ignores edits to these. | Same. |
| `referent_qid` | The Q-number the mention refers to under the convention | The Q-number the cell denotes in its row |
| `referent_is_none` (R1) / `not_established` (R2) | `yes` if it stays unlinked (refers to nothing, or the referent is not established) | `yes` if the table does not establish which entity is meant |
| `undecidable` | `yes` if they cannot decide | Same |
| `confidence` | `high` or `low` | Same |
| `reason` | One sentence quoting the deciding words, never mentioning a system | Same |

**The scorer's validity rule:**

- exactly one of `referent_qid`, the none/not-established column and `undecidable` is filled;
- a Q-number must match `Q[1-9][0-9]*`.

**What the answer is.** The answer compared between reviewers (κ) is the categorical one: the Q-number, none, or
undecidable.

**What `reason` is used for.** It becomes the simulated reviewer's reason in 6.2.

## 3. Collecting the returned files

Save each reviewer's returned CSVs in their own folder **outside the repository**, for example `~/convera-returns/A/`.
Keep the original file names.

```bash
.venv/bin/python -I $P/reviewer_returns.py check A ~/convera-returns/A      # writes nothing
```

**What `check` reports:** counts and item IDs only, never an answer. It covers:

- missing, duplicate or unknown items;
- rows without exactly one valid answer, without `confidence`, or without `reason`;
- edited context columns (a warning only).

**If rows are blank or invalid,** send the reviewer only the item IDs to complete. Never send an answer or a hint.

When `check` reports `"ok": true`, install the files:

```bash
.venv/bin/python -I $P/reviewer_returns.py install A ~/convera-returns/A
```

`install` copies the two files into `references/reviewer_A/`.

- **Byte-order mark.** It strips the mark that Excel's "CSV UTF-8" adds, which the scorer cannot read. Every other byte
  is kept.
- **Frozen.** It refuses to overwrite a sheet that already holds judgments.
- **Reviewer B.** Repeat with `B`.

> After installing, **never rerun `build_reference_sheets.py`** (README step 5). It rewrites `reviewer_A/` and
> `reviewer_B/` with blank sheets. The blanks stay recoverable from the ZIPs.

## 4. Scoring and resolving disagreements

```bash
# a. Agreement BEFORE resolution: Cohen's kappa, percent agreement, disagreeing items
.venv/bin/python -I $P/score_references.py
#    -> summary/reference_agreement.json. Record kappa now; it is the number the paper reports.

# b. Draft the resolution sheets (one row per disagreeing item, with both answers and reasons)
.venv/bin/python -I $P/reviewer_returns.py resolution-template
#    -> distribution/resolution/R1_text_referents.csv and R2_table_referents.csv
```

**Resolving.**

- **Who.** Send both reviewers the resolution sheets. They meet, and fill the joint answer columns for each row:
  `referent_qid`, or the none/not-established column, or `undecidable`; then `confidence` and `reason`.
- **Deadlock.** If they cannot agree, a third person who has seen neither answer decides, and `reason` says so.
- **Where it goes.** Save the completed files as `references/resolution/R1_text_referents.csv` and
  `references/resolution/R2_table_referents.csv`. Keep the columns; the scorer ignores the extra context and answer
  columns.

**Finishing.** Rerun the scorer:

```bash
.venv/bin/python -I $P/score_references.py
```

- **Complete.** A sheet becomes `complete` only when both reviewers filled every row validly and every disagreement has
  a resolution.
- **Output.** Only then does it write `references/resolved/R1_text.json` and `R2_table.json`.
- **κ.** It is always computed on the reviewers' original sheets, never on the resolution.

## 5. Running the blocked measurements

```bash
.venv/bin/python -I $P/score_fs.py      # Table 1: repair precision, error-correction recall, final accuracy (R1 + weighted R2)
.venv/bin/python -I $P/oracle_sim.py    # 6.2: S1/S2/S3, 25 seeds, budgets 0–60 (needs resolved R1 with reasons)
.venv/bin/python -I $P/plot_fig1.py     # Figure 1
```

`oracle_sim.py` calls the refinement agent (P3) live for each refinement it has not seen before, so it needs the provider
key, as `infer_fs.py` did. Its answers are recorded, and later runs replay them. Run it **once**: the protocol allows
no repeated evaluation.

Then replace the `[BLOCKED]` entries in `RESULTS.md` and `SECTION6_DRAFT.md` with the new numbers, and report κ
before resolution.

## 6. Do not

- fill, edit or "tidy" any judgment yourself;
- use a model to answer, check or pre-fill items;
- tell a reviewer what the system or the benchmark says;
- show a reviewer the other's answers before both sheets are frozen;
- change `keys/`, the conventions, the sample, or the scoring rules after seeing any answer.
