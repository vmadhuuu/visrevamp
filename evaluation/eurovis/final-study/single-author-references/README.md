# Single-author references: what to fill in

**Status, 2026-11-23: 0 of 227 rows confirmed.** Table 1's correctness and the 6.2 simulation stay BLOCKED until you
finish.

This folder holds the final study's references under **amendment SA-1** (`AMENDMENT_SA1.json`, decision 311). You, the
first author, adjudicate every item, assisted by the preliminary AI suggestions you supplied.

- **Not independent ground truth.** The paper must describe these references exactly that way.
- **No agreement statistic.** None is computed.

| Folder | Contents | Edit? |
|---|---|---|
| `received/` | The two AI-suggestion files, byte-identical to what you supplied (`RECEIVED.json` holds their sha256) | Never |
| `author_confirmation/` | `R1_author_confirmation.csv` (136 text items) and `R2_author_confirmation.csv` (91 table cells) | **Yes: fill these** |
| `resolved/` | Written by `single_author.py resolve` from your sheets | Never |

## What each row needs

Each row shows the item's context, then the AI's suggestion: `ai_suggestion`, `ai_confidence` and `ai_reason`. Fill in
`author_status`, and the other columns as follows:

| `author_status` | Use it when | Also fill |
|---|---|---|
| `confirmed` | The AI's suggested QID or "no link" is right under the printed convention | Nothing. `author_reason` is optional. Leave the answer columns empty, or repeat the same answer. |
| `corrected` | The answer is different, or the AI gave none: "(no answer: AI could not assign one)" | Exactly one of `referent_qid` (a Wikidata Q-number) or `referent_is_none` / `not_established` = `yes`. Add `author_reason` (one sentence quoting the deciding words). |
| `undecidable` | You cannot decide, even after reading the whole comment and thread title, or the whole table excerpt | `author_reason` (why). No answer. |

**The rules the convention sets:**

- **Text.** The specific entity when the mention names or stands for one. The convention's named general concept
  (its Q-number is printed) only for the general sense. `referent_is_none` when it refers to nothing, or when the text
  does not establish its referent.
- **Tables.** The entity at the granularity the row establishes. Use `not_established` when the table does not settle
  which same-named entity is meant: the cell then stays as it is.
- **No Wikidata item.** If you know the entity but Wikidata has no item for it, use `undecidable` and say so.

**What the resolver rejects:**

- **Confirming a placeholder.** 96 rows carry an AI "undecidable" placeholder (61 text, 35 tables). The AI's own
  reasons say these are *not* genuine undecidables, so `confirmed` is rejected on them: use `corrected` or
  `undecidable`.
- **Unconfirmed answers.** An AI answer you did not confirm is never used.

## Keeping it as independent as one author can

- **Decide first.** Read the context and decide before you look at `ai_suggestion`. Hiding the three `ai_` columns
  while you read helps.
- **Sources.** Do not consult Convera's outputs, the benchmark files or any model. Wikidata and Wikipedia are fine.
- **Places to check with care:**
  - **Cycling.** All 28 cycling cells carry the suggestion *cycle sport* (Q2215841), which is also Convera's proposal
    in case study B.
  - **Text QIDs.** Every AI text QID is the convention's general concept; the AI never resolved a specific referent,
    including all 7 *she* pronouns.
  - **Minnesota.** The AI suggests the state (Q1527) for all 4 cells and flags them "verify header"; check them.

## Afterwards (from `backend/`)

```bash
P=scripts/eurovis/final_study
.venv/bin/python -I $P/single_author.py resolve    # checks every row; lists invalid or pending items
.venv/bin/python -I $P/single_author.py score      # Table 1 -> summary/table1_single_author.json, figures/table1_*
.venv/bin/python -I $P/single_author.py simulate   # 6.2, ONCE; P3 is asked live for unrecorded keys (needs the provider key)
.venv/bin/python -I $P/single_author.py plot       # Figure 1
```

**Saving.** Save the sheets as CSV (UTF-8, as Excel's "CSV UTF-8" does) with the same columns.

**Partial confirmation.** Text and tables are independent: when R1 is complete, the text rows of Table 1 and the whole
of 6.2 can run before R2 is done.

**Rough effort.** About 2–3 hours for R1 and 1–1.5 hours for R2.

## Easier: the review page (decision 313)

Instead of editing the CSVs, decide on a page that shows one item at a time. It covers R1, R2 and the Mewsli-9 sheet R3,
and it never shows the AI suggestions.

```bash
cd backend
.venv/bin/python -I scripts/eurovis/final_study/review_page.py build    # then open the page it prints in your browser
```

- **Saving.** Decisions autosave in the browser. Press **Export decisions** now and then; it saves
  `convention_review_decisions.json` to your Downloads folder.
- **Writing them into the sheets.** From `backend/`:

```bash
.venv/bin/python -I scripts/eurovis/final_study/review_page.py apply ~/Downloads/convention_review_decisions.json --dry-run
.venv/bin/python -I scripts/eurovis/final_study/review_page.py apply ~/Downloads/convention_review_decisions.json
```

- **What `apply` does.** It fills only the author columns, and it never overwrites a different existing decision unless
  you pass `--replace`. It prints counts of decided, pending and invalid rows from the resolvers' own checks. You can
  apply partial exports as often as you like.
