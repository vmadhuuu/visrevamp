# Anticipated observations (written before any session, 2026-11-30)

These are **expectations to watch for, not findings.** They come from the interface's wording and design, not from
participants. Use them to know what to look at during sessions. After each session, mark each item **seen / not seen /
opposite** with participant IDs. Only what was actually observed goes into the results. A wrong expectation is
interesting in its own right, so keep it.

Commit this file before the first session. The timestamp then shows these were predictions made in advance, and the
paper can honestly say "we expected X; we observed Y".

Legend: **Signal** = what you would see or hear if the expectation holds.

---

## A. Likely to help

| # | Expectation | Why we expect it (UI basis) | Signal | Task | Seen in |
|---|---|---|---|---|---|
| H1 | The preview counts make consequences concrete | Repair Impact shows repair counts; the local fix says "Local: nothing else changes"; the challenged mention shows "Challenged; unchanged by this preview" | Participants cite a count or "nothing else changes" when justifying their T4 choice; high R2 | T2, T4 | |
| H2 | Source text settles the T3 error quickly | "Get a grip, **people**." reads as a form of address once seen in its sentence (View 2, "Show it in its source") | Participants open View 2 before challenging; they say "they're talking *to* people"; high R6 | T3 | |
| H3 | Linked highlighting helps find contrasting mentions | "show usages ›" and "Highlight these mentions in Views 1, 2 and 4" | Participants click a usage group, then compare two highlighted mentions in View 2 | T2 | |
| H4 | Seeing "the AI's words" next to their own builds trust in T1 | Interpretation shows "In the AI's words", with flags where the AI filled in or differs from their intent | Participants read the flagged parts and accept or revise based on them | T1 | |
| H5 | Undo and History lower the cost of authorizing | Apply is versioned, and History keeps provenance | Comments like "I can always undo it"; fast T5; high R7 | T5 | |

## B. Likely to confuse

| # | Expectation | Why we expect it (UI basis) | Signal | Task | Seen in |
|---|---|---|---|---|---|
| C1 | Vocabulary load: *convention, reading, interpretation, refinement, proposal, withhold*, and **approve vs. authorize** | Each term has a precise meaning in the system, but they are close in everyday English | "What's the difference between approving and authorizing?"; hesitation at the T5 button; this may hit software engineers without annotation background harder | T1, T5 | |
| C2 | The scope distinction is the conceptual hurdle | "Correct one mention" vs. a convention; the hint "An outcome-level fix would leave the misreading in place" assumes a model of readings vs. outcomes | T4 partials: they preview both fixes but cannot say what else the AI-revised reading changes; low R1 | T4 | |
| C3 | View 4's two layouts and the flow diagram need the tutorial | Novel encoding (petal field, Context vs. Proposed-entity layout) | Hovering without reading it off; asking what position or petals mean; R4/R5 below R6 | T2, T4 | |
| C4 | Status labels such as "not inspected" and "indeterminate" are unclear | Terse labels for evidence states ("not inspected:", "the affected checks are indeterminate") | Questions about what was or wasn't checked (the workbook's example row already anticipates this) | T2–T4 | |
| C5 | Wikidata IDs are opaque | Q- and P-IDs appear in fields and placeholders; the prepared convention text has a QID until it is re-recorded | Confusion at "Q…"; non-Wikidata users skip the target check | T1, T2 | |
| C6 | The challenge entry point is hard to find | Challenging starts from a specific repair, not a global button | T3 hint about how to challenge, after they already found the wrong repair | T3 | |
| C7 | The screen is dense, especially on remote screen-share | Four views, a consequence panel and a drawer on one page | Squinting or zooming; asking where something is; long first-look pauses | All | |
| C8 | Waiting on model calls feels uncertain | "Interpreting…" and "Finding a reusable refinement…" are live in T1 | "Is it doing anything?"; clicking again during the wait | T1, T4 | |

## C. Interesting things to watch

| # | Question | What to record | Seen in |
|---|---|---|---|
| I1 | **Local fix or AI-revised reading?** Do participants prefer the safe one-mention fix or the broader refinement? Software engineers might treat the refinement like a refactor and the local fix like a patch. With n ≈ 6, report choices only and **do not claim group differences**. | Choice and stated reason per participant | |
| I2 | **Counts or evidence?** Do participants judge by the numbers alone, or open the evidence (View 2, View 3) before deciding? | Which views were used before each decision | |
| I3 | **Other defensible challenges in T3.** Some may challenge a different mention, e.g. "people" meaning a specific group. This shows ambiguity in the convention itself, not participant error. | The mention and their reason, verbatim | |
| I4 | **Analogies participants reach for.** Expect code-review language from engineers: preview = diff, authorize = merge, History = git log. Useful for the discussion section if it appears. | Quotes | |
| I5 | **Unprompted verification.** After authorizing in T5, do they check the count or History without being asked? | Yes/no; what they checked | |
| I6 | **Intent vs. AI reading in T1.** How often does the interpretation flag a mismatch with what they wrote, and do they revise or accept it? | Their convention text, flags shown, and the action taken | |
| I7 | **Unused parts.** Because tasks are given to them, participants may never use View 1's queue or hexmap. That is fine, but note it so the paper does not claim those views were evaluated. | Views never touched | |

## D. More expectations (added 2026-11-30)

| # | Expectation | Why we expect it (UI basis) | Signal | Task | Seen in |
|---|---|---|---|---|---|
| H6 | "Nothing is applied" lets people explore freely | Previews say "A what-if against the saved plan · not authorized · nothing saved"; after authorizing: "Next: approve its reading. Nothing is applied." | Participants preview several options without hesitating; they say it's safe to try things | T2, T4 | |
| C9 | The two-step order (authorize the text, *then* approve the reading) is surprising | The UI says "authorize its text, then approve its reading" | They think they're done after one step, or expect repairs to apply on approval and are surprised nothing changed | T1, T5 | |
| C10 | Multiple counts on screen make "how many repairs?" ambiguous | Repair Impact shows repairs alongside unchanged / NIL / kept counts | A wrong T2 answer that equals another displayed count. Score it as a *display* issue, not a comprehension failure | T2 | |
| C11 | Stale-preview warnings interrupt the flow | "Changed since this preview: explore again before adopting it." | Participants don't know what changed, or ignore the warning | T4 | |
| C12 | Disabled actions without an obvious reason are dead ends | "Apply repairs · not available", "Not repair-ready" | Clicking a disabled control, then asking why | T2, T5 | |

## E. More things to watch

| # | Question | What to record | Seen in |
|---|---|---|---|
| I8 | **No link vs. Out of scope in T3.** Do participants see a difference between the two outcomes? If they choose at random, the distinction may not be meaningful to users. | Which one and why | |
| I9 | **Natural language or structure?** Do engineers reach for the "Full text editor", conditions or Wikidata properties instead of plain words in T1? | What they used | |
| I10 | **Where they look first after the AI revises the reading.** The changed clause, the count, or the mentions? | First thing looked at or clicked | |

## G. More likely-helpful expectations (added 2026-11-30)

A list of positive expectations makes it easy to see what you hope to see. For each one, look just as hard for the
opposite, and fill in "not seen" as carefully as "seen".

| # | Expectation | Why we expect it (UI basis) | Signal | Task | Seen in |
|---|---|---|---|---|---|
| H7 | Unchanged mentions are as reassuring as changed ones | Mentions that stay put are shown explicitly ("Keeps the current link", "57 unchanged") | Participants check that nothing else broke; they mention fear of collateral damage being addressed | T4 | |
| H8 | Clear authorship labels keep the AI subordinate | "Saved as a new version proposed by you; it must be approved before it carries your authority"; AI-filled parts marked "guidance only, never binding" | Quotes like "I'm still the one deciding"; high R7/R8 | T1, T4, T5 | |
| H9 | The challenge-to-preview round trip doesn't lose people | "← Repair impact" / "Back to the challenge" keep the challenged mention in context | No "where was I?" moments when moving between the preview and the challenge | T3, T4 | |
| H10 | Label-blind evidence gives reasons beyond gut feeling | View 3 shows name match, context fit, other cells and search rank for each candidate | Participants cite a specific evidence item ("context doesn't fit") when challenging | T3 | |
| H11 | Comparing two interpretations side by side helps decide | The Enquiry Lens in View 3 compares two interpretations with recorded checks | Participants decide after looking at both rather than the first one | T3, T4 | |
| H12 | Example-based conditions appeal to engineers | "Conditions from my examples" is deterministic ("no AI") and keeps every "applies" example | Engineers compare it to test cases; they prefer it to free text (see I9) | T1 | |
| H13 | Coordinated selection cuts down hunting | Selecting a mention in View 4 or a usage group shows it in View 2 ("Show it in its source in View 2") | Few searches; participants go from a dot in the layout straight to the sentence | T2, T3 | |
| H14 | ConVera contrasts with find-and-replace | Today's practice (interview Q5) is likely spreadsheets or blanket find-and-replace that changes everything at once | Unprompted comparisons: "find-and-replace would have broken that one". Useful for the paper's motivation if it appears | Interview | |

## H. Improvements participants are likely to suggest (added 2026-11-30)

These are expected *suggestions*, mostly the flip side of the confusions above. In the workbook, record only
suggestions participants actually made (Interview Q6, and Issues → Proposed fix). Note who suggested what. A suggestion
you came up with yourself is a design fix, not a participant finding.

### Likely suggestions that fit the design

| # | Likely suggestion | Comes from | Possible fix | Seen in |
|---|---|---|---|---|
| S1 | "Explain the terms": hover definitions, or fewer distinct verbs | C1 | Inline glossary tooltips for convention / reading / refinement; consider merging approve and authorize wording | |
| S2 | "Show me where I am in the process" | C9 | A stepper: write → authorize text → approve reading → apply | |
| S3 | "Just give me one number" | C10 | One headline count with a breakdown ("17 repairs = x relinks + y unlinks") | |
| S4 | "What exactly did the AI change?" | I10, workbook example | Show the changed clause highlighted, like a diff, under the title | |
| S5 | "What am I looking at?" in View 4 | C3 | A built-in legend or first-use overlay for the two layouts and the flow diagram | |
| S6 | "Hide the Q-numbers" | C5 | Show labels by default, IDs on hover | |
| S7 | "Why is this greyed out?" | C12 | Tooltip giving the reason on every disabled action | |
| S8 | "Let me challenge right from the list" | C6 | A challenge action on hover or right-click on each repair | |
| S9 | "Is it still working?" | C8 | Progress and a time estimate for model calls, with cancel | |
| S10 | "Too much on screen" | C7 | Collapsible views or a focus mode for one view | |
| S11 | "What changed since my preview?" | C11 | Name the change in the stale-preview warning | |
| S12 | "Undo just this one" after a convention-wide apply | H5 | Per-mention exception after the fact, kept in History | |

### Likely suggestions from engineers in particular

| # | Likely suggestion | Note | Seen in |
|---|---|---|---|
| S13 | Bulk actions: challenge or select several mentions at once | Reasonable; check it doesn't bypass per-item preview | |
| S14 | Keyboard shortcuts | Cheap to add | |
| S15 | Export the change set or audit log (CSV/JSON), diff-style | Fits the provenance design; mention it as future work | |

### Likely suggestions that conflict with the design (record them, don't just adopt them)

These are good discussion material: they show a real tension between speed and control.

| # | Likely suggestion | Why it conflicts | How to discuss it | Seen in |
|---|---|---|---|---|
| S16 | "Show how confident the AI is" (a % score) | The project rule is not to present heuristic scores as calibrated confidence | ConVera shows evidence instead of a confidence number. Report the request and explain the choice | |
| S17 | "Just apply the obvious ones automatically" | Recommended items still require approval; no silent changes | Trade-off between efficiency and control; possible future work: batch approval *after* preview | |
| S18 | "Skip the preview when I'm sure" | Every correction must produce a preview | Same tension; previews could be made faster or more compact rather than skippable | |

## F. Study-procedure effects to anticipate (and mitigate)

These aren't about ConVera, but they will shape the data. Several belong in the paper's limitations.

| # | Risk | Mitigation during sessions |
|---|---|---|
| D1 | **The T1 → T2 switch.** Participants lose the convention they just wrote ("where did my convention go?") | Script it: "For the rest, everyone continues from the same prepared convention so results are comparable." |
| D2 | **Friends are polite.** Classmates and colleagues tend to inflate SUS and ratings and hold back criticism | Say up front: "I need to find what's broken; criticism is the most useful thing you can give me." Always ask interview Q6. Report the relationship in limitations. |
| D3 | **The facilitator is the author.** This adds the same politeness pressure and the risk of leading | Read instructions verbatim from the task cards; give hints only after about 60 s and log them |
| D4 | **Think-aloud fades on hard tasks** (likely T4) | Neutral prompt: "What are you looking at now?" Never "Did you see the …?" |
| D5 | **Fatigue and overrun.** T4–T5 come around minute 40 | Watch the clock. If running long, protect T3–T4 (the core claims) and note any truncation |
| D6 | **Tutorial carryover.** If the "money" tutorial demonstrates a challenge, T3 measures recall more than discoverability | Write down exactly what the tutorial shows and keep it identical for everyone |
| D7 | **Remote-control lag** inflates times and causes mis-clicks | Record in-person / remote per participant; interpret times with that in mind |

---

## After the sessions

For each item, write one line: **seen in Pxx, Pyy / not seen / opposite (what happened instead)**. Then:
- Items seen in at least 2 participants become candidate themes. Check them against the full notes before using them.
- Items not seen or contradicted are reported as such if they bear on a design claim (e.g. if C2 doesn't happen,
  that supports the scope design).
- Anything you observed that is **not** on this list also goes into the results. This list is not a template for the
  findings.
