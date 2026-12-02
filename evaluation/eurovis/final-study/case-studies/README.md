# Final-study case studies (6.3)

These are researcher-driven analytical walkthroughs by the authors' AI assistant, on genuine data with recorded
inference. **No participants were involved.**

- **Selection.** Both cases were chosen by the predeclared rule (`protocol.json`, amendment 2) from B2's replayed plans
  (`candidates.json`).
- **Challenges.** They were fixed in `PLAN.json` before capture. Their wording is flagged for the authors' confirmation.
- **Capture.** `frontend/eurovis-capture-study/casestudies.spec.ts` drove the real interface on the study's recordings.
  - Two reviewer Wikidata searches were recorded once (`recordings/kg-search.json`). No model was called during
    capture.
  - Both walkthroughs stop at **Review for authorization**: nothing was authorized.
- **Record.** Everything the interface showed is in `observed.json`.

## A: Reddit *children* (text): one convention, different outcomes by context

The convention: *"children" links to what it refers to in the comment or its thread*. That is the specific entity
when it names or stands for one, otherwise the general concept *child* (Q7569). B2's frozen reading, approved
unchanged, produces three different outcomes across the 17 occurrences:

| Context (B2's reading) | B2 action | View 4 card |
|---|---|---|
| "children generally … should not be affected by adults' private conduct" (`dt2tige:4`) | **keep**: the current link already is the convention's target, Q7569 | "stays as it is" |
| "the reported group of pediatric flu-death victims" (`du8ekcb:11`) | **withhold**: the particular group has no Wikidata item (`not_represented`) | "withheld" |
| "the particular children of the people being criticized" (`ee7i54c:2`) | **withhold**: P2a was uncertain whether the convention applies | "withheld" |
| "the particular children of killed journalist Jamal Khashoggi" (`9r2d2v:2`) | **withhold**: no verified candidate (`candidate_missing`) | "withheld" |
| "we need to stop interviewing [[children]] after traumatic events" (`dz6n92h:2`) | **set_entity**: NIL → *child* (Q7569) | the one proposed repair |

**View 4 summary:**

- 1 occurrence would change and 16 stay.
- "Already the target 8 · Held back 8 · Repair 1".
- Child goes from 15 to 16 occurrences; NIL goes from 2 to 1.

**Challenge.** The single proposed repair reads as consistent with the convention, so by the rule it was challenged with
the expected outcome read from the text: *Link to child (Q7569)*, which is the proposal itself. What the system did:

- **Diagnosis.** It diagnosed the challenge as **"the wrong candidate was chosen → Set the right entity"**
  (`incorrect_target`), with one routed option.
- **Preview.** The target-correction preview reported **"Achieves what you expected: link it to the named entity"**,
  changing 1 occurrence.

**Finding (a defect, reported, not fixed).** The diagnosis does not notice that the reviewer's expected entity *is*
the one already selected. `diagnose_one` falls through to `incorrect_target`. The preview's expectation check is
right; the diagnosis text is wrong.

## B: MAmmoTab *Cycling* (table): one reusable proposal across three tables

**The proposal.** B2 proposes to change 28 of 36 cells in the "Sport" column of three multi-sport results tables, from
GRASP's links to *cycle sport* (Q2215841):

| GRASP's link | Cells |
|---|---|
| *cycling* (Q53121) | 24 |
| *cycling at the Summer Paralympics* (Q1065017) | 2 |
| a similarly named item (Q19704499) | 2 |

The other 8 already carry *cycle sport* and are kept.

**What the screens show:**

- **View 2.** The selected cell (`6TM94K4F` row 33, "Cycling" under **Sport**; event "Men's 100 kilometre team time
  trial") with its verified original header, GRASP's ranked candidates, and the same mention in 8 other tables.
- **View 3.** The convention and B2's reading ("Approved · 28 repairs proposed in View 4 · read in context: 36 apply").
- **View 4.** The consequence field across Tables A, B and C, and the outcome flow: cycling 24 → Repair 28 → cycle
  sport 36.

**Challenge.** By the researcher's reading, the Sport column establishes the sport, so no proposal contradicts the
convention. By the rule, the first proposal was challenged with the expected outcome *cycle sport* (Q2215841), equal
to the proposal. As in A:

- the diagnosis said "the wrong candidate was chosen → Set the right entity";
- the preview said "Achieves what you expected", changing 1 occurrence;
- the bar read **"1 repair prevented · only the challenged occurrence · 35 unchanged"**.

The phrase "repair prevented" appears where the decision merely makes the proposed repair explicit, which reads
confusingly. It is reported as observed.

**Post-hoc context.** This was read only after the capture, from the benchmark diagnostics (`../summary/benchmark_agreement.json`).
- MAmmoTab's CEA ground truth does **not** use *cycle sport* for these cells. It uses another item (Q5198408) in 17 and
  no link in 11.
- So this reusable proposal disagrees with the benchmark on all 28 cells.
- Whether it is right **under the convention** is exactly what the independent reviewers' sheet R2 asks. All 28 cells
  are in the sample's T1 stratum.

This is the concrete case the paper should show: a single reusable proposal reaches 28 cells in three tables. Its
reach is visible before authorization, and its correctness is **not** settled by the system.

## Screenshots

| File | What |
|---|---|
| `screenshots/CS-*-0-workspace.png` | Views 1–4 on opening the case |
| `screenshots/CS-*-1-view1-opportunities.png` | View 1 |
| `screenshots/CS-*-2-view2-source.png` | View 2 |
| `screenshots/CS-*-3-view3-reading.png` | View 3 |
| `screenshots/CS-*-4-view4-field.png` | View 4 after approval |
| `screenshots/CS-*-5-card-*.png` | the inspected occurrences |
| `screenshots/CS-*-6/7/8-*.png` | the challenge with the expected outcome, the routed option, and the preview |
