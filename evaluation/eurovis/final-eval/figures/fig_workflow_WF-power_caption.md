# Workflow figure: DRAFT panels (Reddit "power", fresh run with a plain-language convention)

**Status.** These are draft panels on development data. The run was a single live run whose answers were recorded in
`figure-replay/`; the capture replays them with no model call and reproduces exactly. The final-study recordings were
not touched. Every statement below is read off `case-studies/observed.json → WF-power` or the screens. The panels are in
`case-studies/figure-panels/WF-power/` (a–f).

**Convention, as the reviewer wrote it:** "When a comment uses the word 'power', link it to what the writer means by it:
a specific group or organisation if it stands for one, or the general idea of power if it's used that way. If it
doesn't really refer to anything, leave it unlinked."

- **(a)** The review queue; the task is "power" (7 occurrences).
- **(b)** Document Context shows a mention in its source ("lots of things can **power** an internal combustion
  engine") with the linker's candidates by name. Under this convention the system reads both verb uses as referring to
  nothing.
- **(c)** The Proposed entity layout and Sankey show what the reading would do across all 7 occurrences.
- **(d)** One outcome is still clearly wrong: "I can't believe no one in **power** is taking the climate crisis
  seriously" keeps its link to *Electricity*, because the system held back. The reviewer challenges it in their own
  words, choosing *Wrong entity* and *Link to… power (ability to influence the behavior of others)*.
- **(e)** ConVera diagnoses a retrieval failure ("the right entity was never retrieved"). It routes the challenge to
  *Search again in context*, which re-reads the mention and still finds no target. The remaining fix is *Set the right
  entity*, a decision for this occurrence only.
- **(f)** The preview confirms the correction stays local: 1 change (the challenged occurrence), 6 unchanged; the
  Sankey shows the occurrence now going to *Power (social and political)*.

**What this draft demonstrates:** diagnosis routing, and an occurrence-specific correction whose consequences are
previewed. It does **not** show a reusable refinement: this run offered none, and none is claimed. The reusable case is
shown on the Governor case study.

**Disclosure:** the challenged occurrence was chosen after seeing this run's plan, because it was the one outcome left
clearly wrong. The challenge reason was written for the walkthrough.
