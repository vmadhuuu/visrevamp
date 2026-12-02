# ConVera formative usability evaluation: study setup

This is a **usability evaluation, not a controlled user study.** Its aim is to find usability problems and check that a
first-time reviewer can complete ConVera's governed-repair workflow. Results are reported descriptively (completion,
time, ease, SUS, issues, quotes). There are no hypotheses, no comparison condition and no inferential statistics. Data
goes into `ConVera_usability_study_data.xlsx` in this folder.

## Participants

- **Who:** 5–8 people. Five usually surface most problems in a formative test, and up to eight if the issues keep
  changing.
- **Background:** people who annotate or curate data or work with entity linking, for example NLP, database or
  visualization graduate students, or data curators. Entity-linking experience is not required; record it.
- **Not eligible:** anyone who helped build ConVera.
- **Logistics:** in person or remote with screen sharing. About 60 minutes, recorded with consent. Use your institution's
  usual consent / IRB process (typically exempt for usability work).

## Materials

- **ConVera:** the server runs with `STUDY_RESET_ENABLED=1`, and the same recorded inference is used for everyone.
- **Case:** Reddit "people", 58 occurrences of "people" in Reddit comments and posts. It is a development case, which is
  fine for usability.
- **Two start states** (decision 316):
  - `?study=fresh&plan=reddit-el-people` is an empty case where the participant writes their own convention. This is
    used for Task 1, and its interpretation is a live model call (≈3 calls per participant).
  - `?study=prepared&plan=reddit-el-people`: everyone continues from the same prepared convention and accepted examples.
    This is used for Tasks 2–5. The recorded answers replay identically, so every participant sees the same proposals.
- **Tutorial case:** a different case (for example Reddit "money") for the 10-minute guided tour, so that participants
  never practise on the task case.
- **Observer:** this workbook, a timer, and the task cards (the instructions in the workbook's Tasks tab).

## Session plan (≈60 min)

| Time | Step |
|---|---|
| 5 | Consent, recording, background (Participants tab) |
| 10 | Guided tour on the tutorial case: the four views, the challenge drawer, previews, History. Think-aloud practice. |
| 30 | Tasks T1–T5, think-aloud. A hint is given only after about 60 s of being stuck, and every hint is logged. |
| 5 | SUS questionnaire, then the eight ConVera ratings |
| 5–10 | Semi-structured interview (Interview tab) |

## Tasks

Success criteria are fixed in advance; the full wording is in the workbook's Tasks tab.

| Task | Mode | What the participant does | Success looks like |
|---|---|---|---|
| T1 State your intent | fresh | Writes a convention for "people" in their own words, interprets it, reads the proposed reading, approves or revises it | Reading approved, and they can say one thing it will do |
| T2 Explore the consequences | prepared | Approves the reading; reports how many repairs it would make; finds two mentions treated differently and explains why | 17 repairs; two contrasting mentions with a reason from the source or the layouts |
| T3 Challenge a wrong repair | prepared | Finds a repair they disagree with and challenges it, saying what it should be | "Get a grip, **people**." (a form of address) challenged as No link / Out of scope |
| T4 Compare the fixes | prepared | Previews "this mention only" and the AI-revised reading; says what else each changes; chooses | Both previewed; knows only the challenged mention changes (57 unchanged); justified choice |
| T5 Authorize and check | prepared | Authorizes the chosen fix and checks the result | Authorized with a reason; confirms 16 repairs or finds it in History |

## Measures (all in the workbook)

- **Per task:**
  - outcome (Success / Partial / Fail), giving a score of 1 / 0.5 / 0;
  - time;
  - errors and hints;
  - the Single Ease Question (1–7) and confidence (1–7), asked right after each task;
  - the views used, and quotes.
- **After the session:**
  - SUS, 10 items (1–5), scored 0–100;
  - eight ConVera-specific ratings (1–7) on: one-mention vs convention-wide fixes, knowing the consequences before
    authorizing, the diagnosis, the two View 4 layouts and the flow diagram, the source view, control, and trust;
  - the interview.
- **Usability issues:** one row per problem observed, with Nielsen severity 0–4, the view, the number of participants
  affected, and the proposed fix.

## Analysis and reporting

The Summary tab computes:
- per-task completion rate, full successes, mean time, mean SEQ, confidence and hints;
- SUS (mean, median, range);
- rating means and medians;
- issue counts by severity.

Report these descriptively with n. Code the interview and observations into themes (affinity diagram). Rank the issues
by severity × frequency. In the paper, call it a formative usability evaluation with n participants; do not claim
effectiveness or compare against other tools.

## Before the first session

1. **Pilot with 1–2 people** (data not reported); fix the task wording and timing.
2. **Make the prepared convention plain language.** Its recorded text currently reads "…links to people (Wikidata
   Q2472587)…". Re-record it once in a reviewer's own words with no QID, as was done for the Power figure (≈10 model
   calls), so that participants never see an ID in the convention. Re-check the T2–T5 numbers (17 / 57 / 16) after
   re-recording and update the success criteria if they change.
3. Confirm the server runs with `STUDY_RESET_ENABLED=1`. Each session URL then resets the case.
4. Prepare the tutorial case and the printed task cards.
