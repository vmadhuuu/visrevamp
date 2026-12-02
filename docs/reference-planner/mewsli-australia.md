# Case study · “Australia” in WikiNews (Mewsli-9)

Recorded by `frontend/e2e/mewsli-walkthrough.spec.ts` against the real test-mode backend (decision 303). Nothing is
stubbed and no model is called. Data: 42 mentions of “Australia” in 40 English WikiNews articles; ReFinED's links are
the annotation under review; Mewsli-9's own links are withheld and played no part in choosing the story.

## The question

A country's name in the news can mean the country, its government, or one of its national teams. ReFinED links 34 of
the 42 mentions to the country and 8 to five national teams (cricket, rugby union, rugby sevens, soccer, netball).

## 1 · Overview

![Overview](screenshots/mewsli-australia-1-overview.png)

View 1 queues the 15 recurring names; View 4 places the 42 mentions by document, coloured by the AI's entity.

## 2 · The mention, in its article

![Article](screenshots/mewsli-australia-2-article.png)

“XVIII Commonwealth Games competition ends”: *“Australia received its largest medal haul in Commonwealth Games
history.”* The medals are the country's delegation's, across all sports, but the AI linked it, at 0.489, to the
netball team (the sentence before reports a netball final). The country is the AI's second candidate.

## 3 · Usages: where this context sits

![Usages](screenshots/mewsli-australia-3-usages.png)

The match words (*match*, *defeating*, *cricket*, *cup*, *game*) gather the team-linked mentions on the left; the
selected mention sits apart, with *largest* and *history*.

![Usages V2](screenshots/mewsli-australia-4-usages-v2.png)

On the axis poled on the netball link, the selected mention is alone at the right; its words are its own.

## 4 · Convention and one correction, previewed

![Preview](screenshots/mewsli-australia-5-preview.png)

Convention: *“A country's name means its national team only when that team is the side playing; a country's medals,
people or places mean the country.”* The one-off decision cites it, picks the country from the AI's candidates and is
scoped to this mention. View 4 shows exactly one change and 41 unchanged; nothing is written before Save.

## 5 · Saved

![Saved](screenshots/mewsli-australia-6-saved.png)

The decision is recorded with its convention and can be retracted or undone with its history kept.

## Limits

- The convention is recorded text; applying it to the other 41 mentions needs the contextual compiler, which calls a
  model and was not run here.
- Mention spans are the WikiNews authors' links (linking with given spans, as for MSNBC and Reddit).
- The article text is re-extracted by the repository's own cleaner; it reads like Mewsli's but is not byte-identical.
