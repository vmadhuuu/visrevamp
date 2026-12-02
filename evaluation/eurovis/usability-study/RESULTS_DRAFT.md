# 6.4 Formative Usability Evaluation (draft)

> **Status.** The method text is final apart from the participant numbers. Every `[__]` is filled from `summary.md`,
> which `python analyze.py` generates from the real workbook. **The results contain no claims yet.** Write the findings
> only from the real sessions, including the negative ones. When this goes in, change the Section 6 intro, which
> currently says "We did not run a user study."
>
> Figures: use `figures/fig_us_*.pdf` from `analyze.py`, never the files in `figures/placeholder/`.

We ran a formative usability evaluation to find usability problems and to check whether first-time reviewers can
complete ConVera's governed-repair workflow. It is not a controlled study: there is no comparison condition and no
hypothesis test, and we report all results descriptively.

**Participants.** [N] participants took part: [n] master's students in [fields] and [n] software engineers working on
[areas]. None had been involved in ConVera's development. They rated their prior experience with entity linking at a
median of [__] (1–5) and their familiarity with Wikidata at a median of [__] (1–5); [n] had used annotation tools before.
Sessions were [in person / remote with screen sharing], lasted about [__] minutes, and were recorded with consent.
[Compensation, if any. IRB / exemption statement.]

**Procedure.** Each session began with a 10-minute guided tour on a separate tutorial case (Reddit "money") covering
the four views, the challenge drawer, previews and History. Participants then completed five tasks while thinking aloud
(T1–T5, Table [X]) on 58 occurrences of "people" in Reddit comments and posts. T1 started from an empty case, in which
participants wrote their own convention. T2–T5 started from a shared prepared convention, with recorded model answers
replayed so that every participant saw identical proposals. The facilitator gave a hint only after about 60 s without
progress and logged every hint. After the tasks, participants completed the System Usability Scale (SUS) [Brooke
1996] and eight ConVera-specific statements (1–7), followed by a semi-structured interview.

**Tasks.**
- **T1, state intent:** write a convention in one's own words, have it interpreted, and approve or revise the reading.
- **T2, explore consequences:** report how many repairs the reading makes and explain why two mentions are treated
  differently.
- **T3, challenge:** find a repair one disagrees with and challenge it, saying what it should be instead.
- **T4, compare fixes:** preview a one-mention fix and the AI-revised reading, and say what else each would change.
- **T5, authorize and check:** authorize the chosen fix and confirm its effect.

Success criteria were fixed before the first session (supplementary material).

**Measures.**
- **Per task:** outcome (success / partial / fail), time, errors and hints, the Single Ease Question (SEQ, 1–7) [Sauro
  and Dumas 2009], and confidence (1–7).
- **Usability issues:** rated on Nielsen's severity scale (0–4) [Nielsen 1994].
- **Interviews and think-aloud notes:** coded into themes with an affinity diagram.

## Results

**Task completion (Figure [X]a).** Across the five tasks, participants achieved [__] full successes out of [5N]
attempts. Completion scores (success = 1, partial = 0.5) ranged from [__] (T[_]) to [__] (T[_]).
[Per task, one sentence each: what most participants did and where the partial results or failures came from. T3:
how many identified "Get a grip, people." and set an expected outcome. T4: how many correctly stated that the
one-mention fix leaves the other 57 unchanged.]

**Time, ease and confidence (Figure [X]b–d).** Mean task times ranged from [__] min (T[_]) to [__] min (T[_]). Mean
SEQ ranged from [__] (T[_]) to [__] (T[_]); [describe the hardest task and the observed reason]. Confidence
[tracked / diverged from] ease: [one sentence].

**SUS (Figure [Y]).** SUS scores had a mean of [__] (SD [__], range [__]–[__]). [Relate this to the commonly cited
average of 68 [Sauro 2011] and the adjective anchors of Bangor et al. [2009] without overclaiming from n = [N].]

**ConVera ratings (Figure [Z]).** [Report the highest and lowest items by median, e.g. "Participants agreed most that
… (R[_], median [__]) and least that … (R[_], median [__])." Tie R1/R2 (scope and consequence awareness) back to T2
and T4 behaviour.]

**Usability issues.** We logged [__] distinct issues: [__] major (severity 3), [__] minor and [__] cosmetic, [and no /
__] catastrophic. [List the top 2–3 issues by severity × frequency with the view involved, and say which ones were
fixed after the study if any.]

**Themes.** [Two to four themes from the affinity diagram, each supported by quotes from at least two participants (Pxx).
Candidate theme codes to check against the data, not to assume: consequence awareness before authorizing; one-mention
vs. convention-wide scope; trust in AI-revised readings; use of source context.]

**Limitations.** The sample is small ([N]) and drawn from [student / engineering] backgrounds rather than professional
curators. Participants worked on one development case with a 10-minute tutorial. The facilitator was a ConVera author.
The study measures usability, not repair accuracy or efficiency against other tools.

## Figure captions (draft)

- **fig_us_tasks:** Task results for [N] participants. (a) Outcome per task. (b) Time in minutes. (c) Single Ease
  Question (1 = very difficult, 7 = very easy). (d) Confidence (1–7). Dots are participants; black bars are means.
- **fig_us_sus:** SUS scores per participant (dots) and mean (bar). The solid line marks the commonly cited average of 68
  [Sauro 2011]; dashed lines mark the adjective anchors OK, Good and Excellent [Bangor et al. 2009].
- **fig_us_ratings:** Agreement with eight ConVera-specific statements (1–7), centered on the neutral response. The
  median is shown on the right.

## References to add

- J. Brooke. SUS: a "quick and dirty" usability scale. 1996.
- A. Bangor, P. Kortum, J. Miller. Determining what individual SUS scores mean: adding an adjective rating scale. JUS 2009.
- J. Sauro. A Practical Guide to the System Usability Scale. 2011.
- J. Sauro, J. S. Dumas. Comparison of three one-question, post-task usability questionnaires. CHI 2009.
- J. Nielsen. Severity ratings for usability problems. 1994 (or Usability Inspection Methods, 1994).
