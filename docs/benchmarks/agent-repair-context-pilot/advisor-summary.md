# Pilot: can a strong LLM agent repair the existing annotations?

**Question.** GRASP's entity links on MammoTab contain errors. Can a current flagship model
(gpt-6-astra, with live Wikidata search and inspection tools) review and repair them on its own?
And does giving it more legitimate table context, the original column headers, help?

**Design.**
- 200 random targets from 51 tables (main sample), plus 50 hand-picked hard cases (diagnostic).
- For each target the agent saw GRASP's current link and decided keep, replace, NIL or abstain.
- Each target ran twice: once with the benchmark's anonymised table, once with the verified
  original headers added.
- Reference labels were used only for scoring, and an audit confirmed none reached the agent.
- Total cost **$15.52** (cap $20); about 15 minutes to run.

**Findings.**
1. **Real but modest gains.** Accuracy went from 69% to 75% on the random sample: 20 errors
   fixed, 8 correct links broken, net +12 of 200. Only about half of the agent's changes were
   correct (53%). On the hard cases it lifted accuracy from 6% to 32% and broke nothing.
2. **Original headers didn't help.** On the 179 paired targets the result was identical (72.1%
   both ways). Headers improved 2 outcomes and harmed 2, and the final answer was the same in 172
   of 179. In one table the header "Year" pushed the agent away from the correct answer (the
   Daytona 500 race edition) to a calendar year.
3. **The remaining errors are systematic, not random.**
   - **Hidden event conventions:** a cell reading "2011" in an actresses table is labelled as a
     particular critics' awards ceremony. The table never says which awards; that's in the
     Wikipedia page title, which this data lacks. These cases are 17 of the 50 remaining errors.
   - **NIL:** the agent almost never chooses NIL. It fixed 0 of 12 cases where the reference says
     NIL but GRASP linked an entity.
   - **Retrieval:** in 20 of the 50 remaining errors the correct item never appeared in its searches.
4. **The breaks point at label conventions.**
   - 3 of the 8 were granularity choices, such as *Ford (car brand)* vs *Ford Motor Company*.
   - 5 were reference-NIL cells where the agent found a real, exactly matching Wikidata item.

   That suggests some NIL labels mean "unlinked in the source", not "absent from Wikidata". This
   is a hypothesis to verify; the scores were not changed.
5. **Self-reported confidence was useless:** "high"-confidence changes were right 30 times and
   wrong 29.

**What it means.**
- Automation already resolves a meaningful slice of errors cheaply.
- Applying its changes unreviewed would be unsafe: they are about 50% precise, and the misses
  cluster in cases needing a convention or context the table doesn't contain.
- Those clusters (event editions behind years and codes, NIL calls, entity granularity) are where
  human judgement, or a scoped human decision, is most likely to pay off. Within a table, the agent
  answered repeated mentions consistently, including its mistakes.
- That makes "review one decision, apply it to its scope" a reasonable next experiment. **This
  pilot does not test VisRevamp's interface or any human-in-the-loop benefit.**

**Caveats.**
- The sample is small and clustered by table, with one model and one run, so results shouldn't
  be extrapolated to the corpus.
- The agent used live Wikidata, not the benchmark's KG snapshot.
- Page titles and section text, the context the year cells seem to need, aren't available locally
  and couldn't be tested.

Full report and per-target data: `docs/benchmarks/agent-repair-context-pilot/`.
