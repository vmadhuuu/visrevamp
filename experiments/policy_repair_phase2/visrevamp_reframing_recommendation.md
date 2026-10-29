# VisRevamp reframing recommendation (Phase 2)

## Executive summary

**Evidence base.**
- Confirmatory: AIDA testa, 26 label-blind populations, 165 occurrences, frozen REL links
  (81.8% start), conditions A–F, A and C replicated.
- Exploratory: 6 Phase 1 populations.
- Single model (`gpt-6-astra`). Phase 2 spend: $15.03 of the $20 cap.
- No human participants. Every statement about reviewers is a hypothesis.

1. **Does semantic-policy specification improve AI-only repair?**
   - **Compliance: yes, completely.** An explicit policy drove violations of the owner's policy
     from 5–6 per condition to **0**. The agent follows explicit policy even against benchmark
     gold (probe X: 5/5).
   - **Gold accuracy: only slightly, and only where the policy encodes the benchmark's convention
     correctly.** Net +5 vs +2 for the autonomous agent, replicated exactly. The entire gain is
     one population (`yugoslavia`, +5), partly cancelled by two weakly evidenced exceptions (−3).
   - The same historical-name rule *broke* `zairean` on exploratory data, because "the article
     the name resolves to" differs between 2010 and today's Wikipedia.

2. **Can autonomous AI infer the same policy?**
   - **For well-attested conventions, yes.** From 51 train examples it recovered the sports
     metonymy rule with all its exceptions and the demonym rule. It also flagged reference errors
     the experimenter had encoded as rules.
   - **Not for the convention that mattered.** It judged the historical-name evidence to be a
     probable annotation error. That is reasonable, and still the wrong call for reproducing the
     benchmark. Inferred policy (B) performed like no policy (+3 vs +2).

3. **Does one policy generalise across multiple mention populations?**
   - **Barely, on this evidence.** One policy fixed one unseen population. The broadly attested
     policy (sports metonymy) "transferred" to 16 populations, but the agent already behaved that
     way, so it added nothing. Weak exceptions transferred harmfully.
   - There is no evidence yet of a single human-stated policy repairing many *distinct*
     populations that the autonomous agent gets wrong. The candidate cases are too rare in AIDA
     testa (P3 has 2 populations).

4. **What meaningful role remains for the human?**
   - **Not boundary drawing.** Replicated population decisions are stable, and scoping errors are
     rare (1 in Phase 1).
   - **Not mechanical convention-following either.** The agent follows stated policy perfectly.
   - **What remains is deciding intent where convention contradicts world knowledge.** The
     agent's clarification mode missed exactly those cases: it saw fact, not choice. Clarification
     without answers cost repairs (net −4).
   - What the human uniquely supplies is a *choice*: "match the benchmark's 2010-Wikipedia
     convention even when it looks anachronistic", or "use period-accurate entities". That choice
     can be checked against the consequences.
   - Plus authority over questionable gold (Tunbridge Wells is linked two ways for the same
     phrase) and over KB-snapshot drift.

5. **What should the next VisRevamp experiment be?**
   - A **human-subjects policy-elicitation study on a dataset with many convention-vs-knowledge
     conflicts**, comparing:
     1. an autonomous agent;
     2. the agent plus questions the agent generates, answered by real reviewers;
     3. reviewers authoring policies with a consequence preview spanning populations.
   - Measure net repairs, policy violations, reviewer time, and how often reviewers' answers match
     the corpus owner's intent.
   - The dataset must first be shown to contain such conflicts **in quantity** (more than the
     2 P3 populations found in AIDA testa).

## Phase 9 questions

**1. Does explicit policy improve autonomous repair?** For compliance, decisively. For gold, by
+3 net over the autonomous agent ([explicit_policy_results.md](explicit_policy_results.md)). Its
value is bounded by the quality of the policy and by KB-snapshot validity.

**2. Can AI infer the same policy without human input?** Mostly yes. It fails on conventions that
look like errors, and its inferred NIL definition has no operational test
([policy_inference_results.md](policy_inference_results.md)).

**3. Does the agent recognise when policy is unspecified?** Partly. 18 questions: 9 useful,
9 unnecessary. It missed all 5 decisive cases, where its world knowledge overrode the convention
([clarification_results.md](clarification_results.md)).

**4. Do policies transfer across mention populations?** One clear transfer (one population); no
broad multi-population repair beyond what the agent already does
([cross_population_transfer.md](cross_population_transfer.md)).

**5. Examples or natural-language instructions?** Instructions (+5, 0 violations) beat examples
(+1, 5 violations). Examples conveyed surface patterns but not scope: Yugoslavia was not
generalised to contemporary use, and surname → NIL was over-generalised to Jorge Costa
([example_teaching_results.md](example_teaching_results.md)).

**6. What errors remain after policy specification?** Remaining errors fall into three groups:
1. *Policy content vs gold*: U21 vs senior team, town vs ground, link vs NIL for the Haitai club.
2. *KB drift*: Nagorno-Karabakh region vs Republic of Artsakh; Zaire.
3. *Inconsistent gold*: Tunbridge Wells linked two ways.

All 24 of C's gold disagreements were policy-compliant.

**7. Interactive boundary teaching, semantic-policy teaching, or authorization?**
- **Boundary teaching: not supported** by Phase 1 or Phase 2.
- **Semantic-policy teaching: weakly supported.** Policies work when they are right. The effects
  are small on AIDA, and examples are a poor channel.
- **Authorization: supported** as a safety gate. The agent never defers on fact-like convention
  conflicts, and one wrong policy (or none) flips whole populations at once (Zairean, Yugoslavia).
- **The most defensible interaction is "policy authoring with consequence preview, then
  authorization".** A reviewer states or approves a convention, sees every population and
  occurrence it would change, and approves the batch.

**8. Which existing VisRevamp components support this with minimal modification?**
- **`repair_boundaries/service.py` versioning, transitions and provenance.** These are already
  container-neutral and keyed by case IDs. A policy version maps onto `RepairBoundaryVersion`:
  `proposed_correction`, `contextual_conditions`, approval state and before/after snapshots.
  The missing piece is a policy spanning many populations and **many targets**; boundaries are
  single-target today.
- **Repair Impact / Consequence preview** (`RepairImpactBar`, `ConsequenceDiffView`,
  `consequences.py`). Its output is ID-based. It could show a policy's affected occurrences and
  fixed/broken estimates across populations. The diff view needs a text renderer.
- **View 1 Opportunity Explorer / `MentionHexMap`.** It could list the populations a policy
  touches. Populations are container-neutral.
- **View 3 Enquiry Lens** (`wikidata_facts.py`). It is KB-side and neutral, and useful for
  showing *why* a convention conflicts with current Wikidata (Zaire, FR Yugoslavia).
- **Backend policy object:** [src/policy.py](src/policy.py) and
  [policy_schema.json](policy_schema.json). It is versioned and immutable, and carries
  source / approval / affected-occurrence / consequence fields. It is ready to back such a
  workflow; no frontend was built.

**9. What would require a genuine human-subjects study?**
- Whether reviewers answer agent-generated policy questions correctly and quickly.
- Whether they author policies that match the corpus owner's intent better than agent inference.
- Whether a cross-population consequence preview helps them avoid harmful policies (Zaire,
  demonym-NIL).
- Their time per policy compared with the repairs gained.

None of this is measurable with simulated answers.

## What would change these conclusions

- A dataset where convention-vs-knowledge conflicts are common. If policies then repair many
  populations the agent gets wrong, the human-policy case strengthens considerably.
- A stronger autonomous condition: an agent with snapshot-aware Wikipedia tools (2010 redirects).
  This could remove even the Yugoslavia/Zaire cases, weakening the human role further.
- Real reviewers answering E's questions badly or slowly. That would undercut the
  clarification route.
