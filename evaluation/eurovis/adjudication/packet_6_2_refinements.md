# R-6.2 refinement sheets (independent review; see rubric.md)

## S1-game-idiom

Convention: “game” links to what it refers to in the comment or its thread: the specific entity (a particular work, event, organization, person or group) when it names or stands for one, otherwise the general concept game (Wikidata Q11410). When it does not refer to anything (an interjection, a form of address, part of an idiom) or the referent cannot be established, it stays unlinked.

Challenged (wrong_target): …Russia and China. They are using hacking as a way of undermining western democratic and civil society institutions. We are going to need to lift our **game** generally on security. Whatever evil they are planning, we shouldn't help them by letting them comb through our data. … (thread: Microsoft Corp said it has discovered hacking targeting democratic institutions, think tanks, and non-profit organizations in Europe. )

Reviewer's reason: “lift our game” is an idiom (improve our performance); the convention leaves idioms unlinked, but the plan keeps the existing link to game (Q11410).

Outcome: no_generalization. No refinement to rate.

## S2-him-retrieval

Convention: The pronoun “him” links to the specific entity (a person, group, organization, thing or work) it refers to in the comment or its thread. When it refers to nothing specific (a dummy or generic use) or the referent cannot be established from the text, it stays unlinked.

Challenged (wrong_target): …Good for **him**. I can't think of a better way to prove he's not a racist than to block the people he just insulted from entering the country. EDIT: This turned into a heated debate real quick about how Trump wasn't… (thread: Trump administration bars Haitians from U.S. visas for low-skilled work )

Reviewer's reason: “him” is Donald Trump: the thread is about the Trump administration barring Haitians and the comment goes on “prove he's not a racist”. The plan keeps the link to Fidel Castro because no candidate was selected.

VOID: the challenged occurrence's baseline outcome is ('eligible', 'Q22686'), not not_eligible as in 6.1 (examples changed the P2 keys; model variance)

Outcome: no_generalization. No refinement to rate.

## S3-history-general-sense

Convention: “history” links to what it refers to in the comment or its thread: the specific entity (a particular work, event, organization, person or group) when it names or stands for one, otherwise the general concept history (Wikidata Q309). When it does not refer to anything (an interjection, a form of address, part of an idiom) or the referent cannot be established, it stays unlinked.

Challenged (wrong_target): …The next president is going to make their mark on **history**, if nothing else, just by cleaning up the messes that Trump made. … (thread: Trump Tells Macron the U.S. Will Withdraw From Iran Nuclear Deal )

Reviewer's reason: In “make their mark on history”, history is the general historical record (the general sense), not an idiom the convention excludes; either way the existing link to History of the United States is wrong.

Changed clauses (as compiled):
```
{
 "outside_scope": [],
 "applies_when": [],
 "dropped": [],
 "semantic_requirements": [
  "A conventional expression is excluded as an idiom only when “history” itself is nonreferential. When “history” denotes the general historical record within the expression, including the sense of making one’s mark on history, link it to history (Wikidata Q309)."
 ],
 "dropped_requirements": [
  "Usage “make their mark on history”: idiomatic use (“History” occurs within a conventional expression rather than identifying a referent for annotation): Leave “history” unlinked when it is merely part of an idiom. Example: “is going to make their mark on history , if nothing else, just by”."
 ],
 "target_changed": false,
 "reading_text": []
}
```

Additionally affected occurrences: 0

| Criterion | Rating | Note |
|---|---|---|
| Faithful | | |
| Supported | | |
| Meaningful | | |
| Overgeneralized | | |

## S4-it-retrieval

Convention: The pronoun “it” links to the specific entity (a person, group, organization, thing or work) it refers to in the comment or its thread. When it refers to nothing specific (a dummy or generic use) or the referent cannot be established from the text, it stays unlinked.

Challenged (wrong_target): …Christian Bale’s performance in The Prestige is fantastic the first time you watch **it** and unbelievably brilliant the 2nd time you watch it. (SPOILERS) … (thread: Christian Bale’s performance in The Prestige is fantastic the first time you watch it and unbelievably brilliant the 2nd time you watch it. (SPOILERS) )

Reviewer's reason: “watch it” refers to the film The Prestige, named in the same sentence; the plan keeps the link to It (Phish video) because no candidate was selected.

Outcome: no_generalization. No refinement to rate.

## S5-life-idiom

Convention: “life” links to what it refers to in the comment or its thread: the specific entity (a particular work, event, organization, person or group) when it names or stands for one, otherwise the general concept life (Wikidata Q3). When it does not refer to anything (an interjection, a form of address, part of an idiom) or the referent cannot be established, it stays unlinked.

Challenged (wrong_target): …Holy shit I've never wished for anything harder in my **life**. … (thread: The First Purge - Official Poster )

Reviewer's reason: “never wished for anything harder in my life” is an idiom (“ever”); the convention leaves idioms unlinked, but the plan keeps the existing link to Personal life.

Outcome: no_generalization. No refinement to rate.

## S6-love-verb

Convention: “love” links to what it refers to in the comment or its thread: the specific entity (a particular work, event, organization, person or group) when it names or stands for one, otherwise the general concept love (Wikidata Q316). When it does not refer to anything (an interjection, a form of address, part of an idiom) or the referent cannot be established, it stays unlinked.

Challenged (outside_scope): …**Love** Lukaku , his passion and drive can infect a dressing room and he's all about the team He's been United best asset this year imo can't wait to see what this Belgium squad can do in the tourney … (thread: Lukaku shows that not all soccer players are floppers )

Reviewer's reason: “Love Lukaku” uses love as a verb (the commenter loves the player); the word does not refer to Lukaku, so it must not be linked to him.

Outcome: no_generalization. No refinement to rate.

