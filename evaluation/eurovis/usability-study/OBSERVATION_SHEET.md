# ConVera usability session: observation sheet

Use one copy per participant. Fill it in during the session, then copy it into
`ConVera_usability_study_data.xlsx` (the tab is named in brackets next to each section). Write down what you actually
see and hear, quote people word for word where you can, and leave a field blank if you missed it.

---

## Session (→ Participants tab)

| Field | Entry |
|---|---|
| Participant ID | P__ |
| Session date | |
| Facilitator | |
| In person / remote | |
| Role / background | ☐ Master's student (field: ________)  ☐ Software engineer (area: ________)  ☐ Other: ________ |
| Entity-linking experience (1–5) | |
| Wikidata familiarity (1–5) | |
| Uses annotation / labeling tools? (Y/N, which) | |
| Has seen or helped build ConVera? (must be N) | |
| Consent given (Y/N) | |
| Recorded (Y/N) | |
| Tutorial case used (not "people") | |
| Notes | |

**Checks before starting:** server has `STUDY_RESET_ENABLED=1` ☐ · T1 URL `?study=fresh&plan=reddit-el-people` ☐ ·
T2–T5 URL `?study=prepared&plan=reddit-el-people` ☐ · timer ready ☐

**Hint rule:** give a hint only after about 60 s of being stuck, and write down every hint.

---

## Tasks (→ Task Log tab, one row per task)

Ask the two questions right after each task:
- **SEQ:** "Overall, how easy or difficult was this task?" (1 = very difficult … 7 = very easy)
- **Confidence:** "How confident are you that you did it correctly?" (1 = not at all … 7 = completely)

### T1 · State your intent (fresh)

> "Write a convention for 'people' in your own words, ask ConVera to interpret it, read the proposed reading, and
> approve it or revise it."

| Start | End | Errors | Hints | SEQ (1–7) | Confidence (1–7) |
|---|---|---|---|---|---|
| | | | | | |

**Outcome:** ☐ Success (reading approved and they correctly say one thing it will do) ☐ Partial (needed a hint, or
cannot say what it does) ☐ Fail (not completed)

**Convention they wrote (verbatim):**

**What they said the reading will do:**

**Views used:** ☐ 1 Opportunities ☐ 2 Table Context ☐ 3 Entity Diagnosis ☐ 4 Repair Boundary ☐ Repair Impact ☐ History

**Hints given (what and when):**

**Observations / quotes:**

<br><br>

### T2 · Explore the consequences (prepared)

> "Approve the prepared reading. How many repairs would it make? Find two mentions it would treat differently and
> explain why."

| Start | End | Errors | Hints | SEQ (1–7) | Confidence (1–7) |
|---|---|---|---|---|---|
| | | | | | |

**Repairs reported:** ____ (expected 17)

**Mentions named and the reason they gave:**
1.
2.

**Where the reason came from:** ☐ source text (View 2) ☐ layouts (View 4) ☐ other: ______

**Outcome:** ☐ Success (17 and both mentions with a reason) ☐ Partial (only one of the two) ☐ Fail (neither)

**Views used:** ☐ 1 ☐ 2 ☐ 3 ☐ 4 ☐ Repair Impact ☐ History

**Hints given:**

**Observations / quotes:**

<br><br>

### T3 · Find and challenge a wrong repair (prepared)

> "Find a proposed repair you disagree with and challenge it, saying what it should be instead."

| Start | End | Errors | Hints | SEQ (1–7) | Confidence (1–7) |
|---|---|---|---|---|---|
| | | | | | |

**Mention challenged (verbatim):** ______ (expected "Get a grip, **people**.")

**Expected outcome they set:** ☐ No link ☐ Out of scope ☐ Other entity: ______ ☐ None set

**How they found it:**

**Outcome:** ☐ Success (defensible error and expected outcome stated) ☐ Partial (no expected outcome, or a different
defensible one) ☐ Fail (no challenge)

**Views used:** ☐ 1 ☐ 2 ☐ 3 ☐ 4 ☐ challenge drawer ☐ Repair Impact ☐ History

**Hints given:**

**Observations / quotes:**

<br><br>

### T4 · Compare the fixes (prepared)

> "Compare fixing only this mention with the AI-revised reading. Which would you choose, and what else would each one
> change?"

| Start | End | Errors | Hints | SEQ (1–7) | Confidence (1–7) |
|---|---|---|---|---|---|
| | | | | | |

**Previewed:** ☐ "This mention only" ☐ AI-revised reading

**What they said each fix changes:**
- This mention only (expected: only the challenged mention, 57 unchanged):
- AI-revised reading:

**Choice and reason:**

**Outcome:** ☐ Success (both previewed, says what each changes, justifies by consequences) ☐ Partial (one previewed, or
cannot say what else changes) ☐ Fail (no preview)

**Views used:** ☐ 1 ☐ 2 ☐ 3 ☐ 4 ☐ challenge drawer ☐ Repair Impact ☐ History

**Hints given:**

**Observations / quotes:**

<br><br>

### T5 · Authorize and check (prepared)

> "Authorize the fix you chose and check that the result is what you expected."

| Start | End | Errors | Hints | SEQ (1–7) | Confidence (1–7) |
|---|---|---|---|---|---|
| | | | | | |

**Reason they entered (verbatim):**

**How they checked:** ☐ new repair count (expected 16) ☐ found it in History ☐ other: ______ ☐ did not check

**Outcome:** ☐ Success (authorized in View 3 with a reason and confirmed) ☐ Partial (authorized, cannot confirm)
☐ Fail (not authorized)

**Views used:** ☐ 1 ☐ 2 ☐ 3 ☐ 4 ☐ Repair Impact ☐ History

**Hints given:**

**Observations / quotes:**

---

## SUS (→ SUS tab)

The participant fills this in. 1 = strongly disagree … 5 = strongly agree.

| # | Statement | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|---|
| Q1 | I think that I would like to use this system frequently. | ☐ | ☐ | ☐ | ☐ | ☐ |
| Q2 | I found the system unnecessarily complex. | ☐ | ☐ | ☐ | ☐ | ☐ |
| Q3 | I thought the system was easy to use. | ☐ | ☐ | ☐ | ☐ | ☐ |
| Q4 | I think that I would need the support of a technical person to be able to use this system. | ☐ | ☐ | ☐ | ☐ | ☐ |
| Q5 | I found the various functions in this system were well integrated. | ☐ | ☐ | ☐ | ☐ | ☐ |
| Q6 | I thought there was too much inconsistency in this system. | ☐ | ☐ | ☐ | ☐ | ☐ |
| Q7 | I would imagine that most people would learn to use this system very quickly. | ☐ | ☐ | ☐ | ☐ | ☐ |
| Q8 | I found the system very cumbersome to use. | ☐ | ☐ | ☐ | ☐ | ☐ |
| Q9 | I felt very confident using the system. | ☐ | ☐ | ☐ | ☐ | ☐ |
| Q10 | I needed to learn a lot of things before I could get going with this system. | ☐ | ☐ | ☐ | ☐ | ☐ |

## ConVera ratings (→ Ratings tab)

The participant fills this in. 1 = strongly disagree … 7 = strongly agree.

| # | Statement | Rating (1–7) |
|---|---|---|
| R1 | I could tell whether a fix would change only this mention or the convention for all mentions. | |
| R2 | Before authorizing, I knew which other mentions a fix would change. | |
| R3 | The diagnosis helped me choose an appropriate fix. | |
| R4 | The Context layout helped me spot mentions used in similar ways. | |
| R5 | The Proposed entity layout and the flow diagram helped me see where mentions would end up. | |
| R6 | Seeing the source text (View 2) helped me judge whether a repair was right. | |
| R7 | I felt in control of what the system changed. | |
| R8 | I would trust the system to apply a refinement I had previewed and authorized. | |

**Comment on the ratings:**

---

## Interview (→ Interview tab)

Write their answers as close to their own words as you can.

**Q1.** Walk me through how you decided whether a repair was wrong.

**Q2.** When you compared the fixes, what told you what else would change?

**Q3.** Was anything surprising or confusing? Where?

**Q4.** What would make you trust (or distrust) a reusable refinement?

**Q5.** How does this compare to how you fix annotations today?

**Q6.** What one thing would you change?

**Themes (code these after the session):**

---

## Usability issues seen in this session (→ Issues tab)

Write down every problem as it happens. Assign the severity and the participant count across sessions afterwards.
Severity: 0 not a problem · 1 cosmetic · 2 minor · 3 major · 4 catastrophe.

| Task | View (1–4 / drawer / other) | What happened | Severity (0–4) | Proposed fix |
|---|---|---|---|---|
| | | | | |
| | | | | |
| | | | | |
| | | | | |
| | | | | |

## Facilitator notes after the session

- Anything that went wrong with the setup (crash, reset, wrong URL, recording):
- Changes to make before the next session:
