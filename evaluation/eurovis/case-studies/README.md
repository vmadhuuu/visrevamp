# 6.4 Visual analytics case studies

## How the walkthroughs were made

- **Researcher-driven, not a study.** The authors' AI assistant performed these analytical walkthroughs on the authors'
  behalf, on held-out cases. No participant was involved, and nothing here measures human performance.
- **Recorded data only.** Every screenshot comes from the real interface, driven by
  `frontend/eurovis-capture/casestudies.spec.ts` (`npx playwright test -c playwright.eurovis.config.ts`), against a
  test-mode backend.
  - The backend replays only this evaluation's recorded Wikidata answers and model answers.
  - The provider key is blanked, so nothing can reach a live model.
- **Seeded state.** The convention, the frozen P1 reading and any accepted examples are authorized through the endpoint
  that View 3's "Authorize convention" calls. Every later step is the interface.

## Case study 1 · Context-dependent inference, then a challenged boundary (Reddit "history", 12 mentions)

- **Review population.** The 12 Reddit mentions of "history" that View 1 queues. They are label-blind selected and
  linked by ReFinED.
- **Convention.** This is the frozen noun template: "'history' links to what it refers to: the specific entity when it
  names or stands for one, otherwise the general concept history (Q309); idioms and unresolvable referents stay
  unlinked." It has two accepted examples, `dssdis9:3` and `b1k11o:6`, both "… in history".
- **Starting problem.** ReFinED links 4 mentions to *History of the United States*, 1 to *Jewish history*, 5 to
  *history* and leaves 2 unlinked.

| Step | Screenshot | What it shows |
|---|---|---|
| 1 | `history-1-view3-reading.png` | View 3. The reading has a contextual target and its "Meaning" requirements, including the intent's usage rules |
| 2 | `history-2-proposals.png` | After approval, every in-scope mention is read in context. View 4's flow (subreddit → current → outcome → proposed entity) and the "before → after" legend give *History* 5 → 6 and *History of the United States* 4 → 2. One convention yields different outcomes across mentions: kept, repaired, withheld as an idiom, or abstaining |
| 3 | `history-3-card-possessor-error.png` | Selecting the "Taiwan" ribbon and glyph opens the card *History of the United States → Taiwan* for "This is truly a milestone in my country's **history**". The post-hoc analysis classes this repair as an error: the possessor was chosen instead of its history |
| 4 | `history-4-card-challenged.png` | "The next president is going to make their mark on **history**" is read as an idiom ("Does not apply"). Its existing link to *History of the United States* stays |
| 5 | `history-5-wrong-entity-fixes.png` | Challenged as "Wrong entity", the interface offers only **Set the right entity**: a per-occurrence choice, or a Wikidata search. It does not ask P3 |

**Through the API: the same challenge and P3 (6.2, S3).**

- **The refinement.** P3 proposed a reusable refinement: a set expression counts as an idiom only when "history" is
  itself non-referential. The contrastive check reported it as supported.
- **The A/B partition.** 1 repair change (→ *history*, Q309), 0 scope-only, 11 unchanged.
- **The authorized recompile.** It equalled the preview.
- **What this shows.** No other occurrence was affected, so here the refinement behaves like an exact exception.

**Limitations.**

- The screenshots show the example-conditioned compile. Accepted examples change P2's inputs, so this compile has 3
  repairs, not 6.1's 4.
- One accepted example (`b1k11o:6`) is not proposed in it.

## Case study 2 · A counterexample with no valid reusable rule (Reddit "love", 9 mentions)

- **Convention.** The noun template with *love* (Q316). There are no accepted examples (the one proposal is the
  challenged one).
- **Starting problem.** ReFinED leaves 6 of the 9 mentions unlinked and links 3 to *love*. B proposes one repair:
  "**Love** Lukaku, his passion and drive …" → *Romelu Lukaku*.

| Step | Screenshot | What it shows |
|---|---|---|
| 1 | `love-1-card.png` | The card *NIL → Romelu Lukaku*, with the comment in View 2. View 3's reading shows the recovered principle "Link 'love' to the specific object of affection …". **This intent misreads the convention** ("what it refers to"), and it was not flagged as a conflict |
| 2 | `love-2-options.png` | Challenged "Out of scope", with the reviewer's note. **Fix A** excludes only this mention. **Fix B** is a deterministic shared-context rule, "Not when the next word is 'Lukaku'". It reaches 1 mention and is labelled a *wording match*: an incidental lexical cue, not a semantic distinction |
| 3 | `love-3-exception-preview.png` | Fix A previewed as B1: "1 repair prevented · only the challenged occurrence · 8 unchanged". The flow and the legend show *Romelu Lukaku* removed |

**P3, through the API (6.2, S6), and the deterministic conditions.**

- **P3 refused (`no_generalization`).** Its stated reason was that the intent map lists "love the MCU movies" as a
  positive usage. P3's refusal is not visible in these screenshots.
- **Other conditions, from `/suggestions`.** Two further deterministic conditions would reach unrelated mentions:
  subreddit = sports (3) and kind = comment (6).

**What this shows.** View 4 makes it visible that a "reusable" rule offered for this counterexample reaches only the
challenged mention (Fix B, wording match). The broader conditions reach mentions the reason does not cover. The
underlying error came from the intent stage, and neither P3 nor the interface surfaced that.

## Case study 3 · A table: city versus two teams by column (MAmmoTab "Los Angeles", 40 cells, 17 tables)

- **Convention.** The frozen table template: "link to the entity the cell denotes in its table: read the column
  header, the caption and the rest of the row".
- **Starting problem.** GRASP links 23 cells to *Los Angeles* (city), 14 to the *Dodgers* and 3 to the *Angels*.

| Step | Screenshot | What it shows |
|---|---|---|
| 1 | `losangeles-1-proposals.png` | All 40 cells are read in context ("40 apply"), and 3 repairs are proposed. The flow groups by table: 18 cells in one division-winners table, and concert or venue tables |
| 2 | `losangeles-2-row-in-table.png` | View 2 shows the cell in its real table (`SDQMMGHJ`, row 13, column **AL West**, verified original headers). The repair is *Los Angeles Dodgers → Los Angeles Angels*, because AL West is the Angels' division; the NL West cells stay *Dodgers* |
| 3 | `losangeles-3-proposed-entity.png` | Proposed-entity layout. The petals are the proposed targets; the rim records each occurrence's target under A ("13 from A: Los Angeles Dodgers · 12, Los Angeles 1") |

**Limitations.** MAmmoTab's ground truth links these cells to season entities ("2004 Los Angeles Dodgers season").
Under that policy all three repairs are still wrong, and 18 cells of this table are wrong in both A and B. The
convention, as worded, did not ask for season granularity. A reviewer would need a second convention to get it, such as
the season-entity convention kept as a development test fixture (`tests/fixtures/conventions/mammotab-los-angeles.json`).

## What none of the case studies shows

- No refinement in this evaluation reached an additional, unchallenged occurrence. The protocol's six scenarios did
  not yield one.
- The repository's earlier development walkthrough on Reddit "people" did reach two additional occurrences
  (`e2e/review-suggestions.spec.ts`), but that case was used during development and is not evaluation evidence.
