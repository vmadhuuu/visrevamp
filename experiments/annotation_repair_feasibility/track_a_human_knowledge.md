# Track A: does human knowledge add value beyond a strong linker?

**Question.** ReFinED is a strong, context-aware linker. After it, which residual disagreements
need knowledge that only a person can supply? How many annotations would one human decision
affect? And which interaction would make that value usable?

**Short answer: PIVOT, with a narrow GO.**
- Human knowledge measurably helps in two places:
  1. **Policy and authority decisions about the reference.** Examples: the NIL policy, and which
     expert reference to follow.
  2. **Supplying targets the evidence does not contain.**
- It does not help measurably for context-level conventions (sports metonymy, demonyms,
  capitals). ReFinED already applies the dominant ones, and dev-mined scope rules do not
  transfer to test.
- It also does not help by generalising individual corrections into conventions automatically.
  That is destructive unless every generalisation is previewed, and a preview pays off only if
  checking a consequence is much cheaper than a judgment.

## Setup and evidentiary status

- **Data.**
  - ReFinED (`aida_model`) initial links from W1b, for the same mentions as before.
  - The **test** split is scored.
  - Conventions, examples and prompts were derived from **dev** or from published documentation
    only.
- **References.**
  - AIDA has two expert references: the original and CleanCoNLL. This is the only place where
    benchmark error can be separated from model error by measurement.
  - CWEB references are automatic (FACC1). WNED-WIKI references are Wikipedia hyperlinks.
- **No human took part.**
  - "Reviewer" means the simulated oracle.
  - "Convention" means a rule written or mined from dev, simulating a person who knows the
    dataset's policy.
  - All error classes below are relative to the references; nothing is adjudicated.
- **Entity types** come from ReFinED's bundled Wikidata class tables. Candidate targets come from
  ReFinED's top-k and the Wikipedia anchor prior p(e|m). Both are label-free, offline and never
  gold-derived (`src/refined_types.py`).
- **Paid calls.** One run of 60 calls on CWEB, approved at an estimate of $7.34; actual cost
  **$5.59**.
  - Total spend is now **$17.38** of the $29.40 approved.
  - The ledger is `outputs/cost_ledger.jsonl` (steps `TrackA-L0/L1/L2`).
- **Code and outputs.**
  - Classification: `src/human_knowledge.py` → `outputs/human_knowledge/disagreements_*.parquet`,
    `disagreement_summary.json`.
  - Conventions: `src/conventions.py` → `conventions.json`.
  - Propagation constraints: `src/convention_constraints.py` → `convention_constraints.csv`.
  - LLM arms: `src/llm_conventions.py` → `llm/`, `llm_conventions.json`.
  - Summary: `track_a_summary.json`.

## 1. What the strong linker's residual disagreements are (item 1)

Every ReFinED link that disagrees with the reference is classified by:
- **the relation** between ReFinED's entity and the reference entity;
- **whether the reference target was available as evidence**;
- **for AIDA, three-way arbitration** against the second expert reference.

The primary class answers "who could fix it". Test split:

| Primary class | AIDA | AIDA→CleanCoNLL | CWEB | WNED-WIKI |
|---|---|---|---|---|
| ReFinED errors | 899 | 821 | 2,057 | 789 |
| **Reference-disputed** (the other expert reference agrees with ReFinED, or the reference links the same entity for that surface elsewhere) | **151 (17%)** | 94 (11%) | n/a (one reference) | n/a |
| **Convention-dependent** (NIL policy for entities named like the mention; metonymy; granularity; demonym; event/season; concept linking) | **401 (45%)** | **373 (45%)** | 276 (13%) | 164 (21%) |
| **External knowledge** (reference target not in ReFinED's candidates or the Wikipedia prior) | 99 (11%) | 108 (13%) | 510 (25%) | **353 (45%)** |
| Context disambiguation, target available (same-name homonyms; NIL vs a differently named entity) | 206 (23%) | 200 (24%) | 394 (19%) | 159 (20%) |
| Other model error, target available | 42 (5%) | 46 (6%) | **877 (43%)** | 113 (14%) |

**The recurring disagreements a human would recognise:**
- **NIL policy is the largest single issue on AIDA.**
  - 558 of 899 errors (62%) are ReFinED links where AIDA says NIL; 432 of 821 (53%) under
    CleanCoNLL.
  - 400 of those AIDA cases link to an entity *named like the mention*: 189 people, 72
    organisations, 69 places. Examples: `OSCE`, `LIFFE`, `Lear Corp`, `NHTSA`.
  - CleanCoNLL's paper states the policy: "Rare entities that at time of labeling had no
    corresponding Wikipedia article are unlabeled in AIDA."
  - This is a KB-snapshot policy, not a fact recoverable from the text.
- **Expert references disagree with each other.**
  - On 257 test mentions, CleanCoNLL changed AIDA's label: 172 NIL→entity, 84 entity→entity
    (mostly country → national team), 1 entity→NIL.
  - ReFinED sides with CleanCoNLL in 134 cases and with AIDA in 56.
- **Metonymy and granularity:** country vs national team, city or state vs club, capital vs
  government, town vs club, university vs athletic team, place vs a wider or narrower place.
  - 70–120 errors per dataset.
  - ReFinED already applies the dominant AIDA convention: it predicts a national team 227 times on
    AIDA dev, and the predicted entity is exactly CleanCoNLL's in 210 cases (AIDA's in 198).
- **Wikipedia linking style (WNED-WIKI):**
  - 101 errors point to a season or edition article, e.g. "New Orleans" → *2007–08 New Orleans
    Hornets season*, or "Great Britain" → *Great Britain at the 1920 Summer Olympics*.
  - They span 68 surfaces in 29 documents, and the target is usually absent from the evidence.
- **Link-scope convention (CWEB, WNED-WIKI):** ZELDA has no NIL references and links common
  nouns; AIDA (and ReFinED's AIDA-tuned model) does not.
  - ReFinED left 365 CWEB named-entity mentions unlinked.
  - It also left 373 lower-case concept mentions unlinked.
  - **Part of this is an artefact of using `aida_model` on web text** (see W1b).

## 2. Model errors, benchmark inconsistencies and valid alternatives (item 2)

**AIDA, which has two expert references, is the only place this is measurable.**
- **Benchmark inconsistencies where the model is right: at least 134 of 899 errors (15%).**
  ReFinED equals CleanCoNLL's expert correction.
  - **Within-reference inconsistency:** for 83 of the 400 NIL disputes, the entity ReFinED chose is
    linked elsewhere by the same reference (including the train split). The NIL is therefore not
    a KB absence.
  - **Example:** `OSCE` (dev, 3 documents). AIDA leaves all 11 mentions NIL. CleanCoNLL links 8
    and leaves 3 NIL, all three in a document where it links 5 other `OSCE` mentions.
- **Valid alternatives under a stated policy: 401 (45%).**
  - Mostly the KB-snapshot NIL policy (330 cases where both references say NIL).
  - The rest are metonymy and granularity choices on which the two expert references themselves
    differ, e.g. `Scottish` in a World Cup qualifier: AIDA *Scotland*, CleanCoNLL *Scotland
    national football team*.
- **Likely genuine model errors (target available, both references agree): about 250 (28%).**
  - Examples: a cricket scorecard's `C. Hooper` linked to *Chip Hooper* (both references NIL);
    `Tehran` ("the Tehran government") linked to *Iran* (both references: the city);
    `CALIFORNIA` in MLB standings linked to the state (both references: the Angels).
  - Another 99 (11%) need a target nobody offered.

**CWEB and WNED-WIKI (one automatic reference): not separable by measurement.**
- **Indicators only:**
  - The context-free prior linker agrees with ReFinED against the reference in 334 CWEB and 174
    WNED-WIKI errors.
  - In the paid CWEB pool, the LLM deliberately *kept* 36–47 of 70 "errors". Read in context,
    several look like reference errors, not model errors:
    - "degrees in `English`" → reference *England*;
    - "3-0 win over league-leaders `Alloa`" → reference *Alloa* (town);
    - `New York` near Syracuse/Onondaga → reference *New York City*;
    - `Germany` in a football-game score → reference the country.
- **CWEB "damage" and "error" counts are therefore upper bounds on model fault.**

## 3. What a human could supply that the agent does not have (item 3)

| Knowledge type | Typical case | Size (test errors) | One decision covers |
|---|---|---|---|
| **Policy / authority**: which reference or KB snapshot governs NIL | `OSCE`, `Lear Corp`, Korean baseball clubs NIL in AIDA, linked in CleanCoNLL | AIDA 558 NIL disputes; CleanCoNLL 432 | Potentially hundreds (one policy), but only with the KB inventory or a rule the model can apply |
| **Explicit convention with scope** | "ZELDA has no NIL: link every name"; "national teams named by country link to the team" | CWEB 729 unlinked names; WNED 138 | Up to hundreds where the convention is dataset-level; context-level ones are already learned by ReFinED |
| **External domain knowledge** (renames, local entities, season articles) | `Haitai` → *Kia Tigers*, `OB` → *Doosan Bears*; season articles in sports biographies | 11–45% of errors | Usually one entity; one pattern at best |
| **Contextual constraint / exception** | "one sense per document", "in this table, place names are clubs" | Small | A document or a table |

**One individual judgment reaches a handful of errors at most** (surface patterns, i.e. same
surface, same wrong label, same fix; test):

| | AIDA | CleanCoNLL | CWEB | WNED-WIKI |
|---|---|---|---|---|
| Errors in patterns of ≥2 / ≥5 | 56% / 21% | 52% / 14% | 53% / 23% | **16% / 3%** |
| Patterns needed to cover half the errors | 127 | 134 | 283 | 318 |
| Largest patterns | 18, 15, 11 | 12, 11, 9 | 24, 15, 14 | 10, 9, 6 |

## 4. LLM: autonomous vs individual corrected examples vs explicit convention (item 4)

**Design (paid, CWEB only).**
- **Pool:** 201 test mentions, sampled label-blind from 7 random documents (30 per document); 70
  are ReFinED errors.
- **Shared input across all arms:** context, ReFinED's link, and candidates (ReFinED top-k plus
  the Wikipedia prior, with titles, types and descriptions).
- **The three arms:**
  - **L0:** nothing more.
  - **L1:** plus 12 reviewer verdicts on dev mentions chosen by the label-free W1b selector (10
    corrections, 2 confirmations).
  - **L2:** plus a 4-rule convention with scopes (`prompts/conventions_cweb.txt`): no NIL, default
    sense, language adjectives → country, colleges → university.

| | Fixed | Damaged | Wrong→wrong | Net | Abstained | "NIL" decisions | Cost |
|---|---|---|---|---|---|---|---|
| L0 autonomous | 5 | 12 | 14 | **−7** | 1 | 20 (7 damaged a correct link) | $1.69 |
| L1 + 12 corrected examples | 5 | 11 | 14 | **−6** | 1 | 22 (6 damaged) | $2.16 |
| L2 + explicit convention | 6 | 4 | 8 | **+2** | 23 | **0** | $1.73 |

- **The convention's effect is damage prevention, not repair.**
  - L2 removed every NIL decision, cutting damage from 12 to 4.
  - The examples did not transmit the same policy, even though 4 of the 12 were NIL → entity
    corrections.
  - None of the arms repairs much: the remaining errors are mostly absent targets, homonyms the
    reference resolves differently, or likely reference errors the LLM declines to copy.
- **Earlier weak-linker runs agree** (`research_decision.md`).
  - The autonomous agent's residuals were missing targets, unstated conventions and NIL disputes.
  - LLM rules from in-population corrected examples matched propagation.
  - Examples transmit *targets*; they do not transmit *policies*.
- **Not run:** the AIDA/CleanCoNLL LLM pool (25 errors in 245 mentions, underpowered), by your
  choice.

## 5. How many annotations a convention affects: net, damage, unresolved (item 5)

**Method.** A simulated convention-knower mines conventions on dev for each reference:
- **Scope:** context × NER tag or case × ReFinED's entity type × name match.
- **Transformation:** unlink; switch to the related entity of a type; or link to the usual
  referent.
- **Selection:** a rule is kept if it nets ≥3 on dev and fixes at least twice what it breaks.
- Rules are then frozen and applied to test.

| | Conventions kept | Test in scope | Fixed | Damaged | Unresolved errors in scope | Net | Test errors |
|---|---|---|---|---|---|---|---|
| AIDA (scored on AIDA) | 9 | 24 | 3 | 4 | 7 | **−1** | 899 |
| CleanCoNLL (scored on CleanCoNLL) | 5 | 14 | 3 | 0 | 3 | **+3** | 821 |
| CWEB | 3 | 2,099 | 278 | 6 | 286 | **+272** | 2,057 |
| WNED-WIKI | 1 | 138 | 14 | 0 | 25 | **+14** | 789 |

**Where conventions reached many mentions:**
- **Every large gain is one dataset-level policy:** "names the linker left unlinked should be
  linked to their usual Wikipedia referent". CWEB +270 with 0 damage; WNED +14 with 0 damage.
  - **This is a model–dataset convention mismatch**, which the general ReFinED model would
    probably not have. It should not be counted as evidence for interactive human value.
- **Context-level conventions transfer from dev to test on AIDA in only a handful of mentions.**
  - **Why:** inside every large scope the errors are a minority, and their right answer is
    entity-specific. For example, news/PER/ReFinED-person-named-like-mention: 51 of 369 dev
    mentions wrong; on test, 95 of 95 errors there are unresolved by any type transformation.
  - What separates them is "is *this* person in the 2010 KB?" or "which Hooper?". That is
    entity-level knowledge, not a convention.
- **Conventions are reference-relative:** the same dev-mined rule scores differently under AIDA
  and CleanCoNLL whenever the two references disagree.

## 6. Can conventions become propagation constraints? (item 6)

**Setup.**
- D1n (W1b's stop-aware nearest-seed propagation) on the full test pools, 10 trials, simulated
  reviewer, HarmonyGNN untouched.
- Seeds come from the label-free boundary selector and from random order.
- Results below are at 50 judgments, net (damage).

| | D1n | + context scope as cannot-link | + one sense per document (must-link) | + lift each correction to its convention, no preview | + lift with 5-item consequence preview (actions) |
|---|---|---|---|---|---|
| AIDA, boundary seeds | 85 (11) | 83 (6) | 86 (11) | **−502 (707)** | 99.5 (13) [+71 actions] |
| CleanCoNLL, boundary | 80 (2) | 74 (2) | **93** (2) | −503 (668) | 101.6 (2) [+82] |
| CWEB, boundary | 241 (0) | 241 (0) | **261** (0) | −144 (488) | 277.7 (0) [+62] |
| WNED-WIKI, boundary | 44 (8) | 44 (8) | 44 (8) | −113 (171) | 64.9 (8) [+51] |
| AIDA, random seeds | 14.5 (4.4) | 14.3 (3.7) | 16.4 (4.4) | −446.7 (542) | 19.6 (9.9) [+23.5] |

**What this shows:**
- **Yes, conventions can act as constraints, and the cheap ones are safe but small.**
  - A context scope used as a cannot-link mask halves damage on AIDA (11 → 6) at a cost of 2
    repairs.
  - "One sense per document" as a must-link adds +1 to +20 (CleanCoNLL +13, CWEB +20) with no
    extra damage.
- **Turning corrections into conventions automatically is destructive.**
  - It costs −98 to −503 net, damaging up to 707 correct links.
  - A seed's type change (place → team, entity → NIL) is almost never a valid rule for its whole
    scope.
- **A consequence preview makes generalisation safe.** The reviewer checks 5 sampled consequences
  and authorises only if at least 4 are right.
  - It adds +14.5 to +36.7 net over D1n, but costs 51–82 extra actions.
  - **Break-even:** with a good selector, an extra plain judgment is worth 0.9–3.7 net. The
    preview pays off only if checking one previewed consequence costs at most **0.14–0.47 of a
    judgment** (0.5–1.8 with random seeds).
  - **A quick visual confirm against the source context could plausibly meet that bar; a full
    re-judgment would not.** This is a testable interface requirement, not a measured result.

## 7. Real examples that motivate the views (item 7)

All examples are from **dev** unless marked. Counts are mentions.

1. **`OSCE`: reference authority and internal inconsistency** (AIDA, 11 mentions, 3 documents).
   - ReFinED links all 11 to *OSCE*. AIDA marks all 11 NIL. CleanCoNLL links 8 and leaves 3 NIL,
     inside a document where it links the others.
   - *Source-context view:* show the 11 mentions with each reference's label side by side.
   - *Workbench:* the decision is "which policy governs", not "what is OSCE".
2. **`Wall Street`: two expert references flip in both directions** (AIDA, 10 dev + 2 test).
   - In one article AIDA says *NYSE* for all 6 mentions; CleanCoNLL says *Wall Street* for the
     headline and *NYSE* for the other 5.
   - In another article it is reversed: for one mention AIDA says *Wall Street* and CleanCoNLL
     *NYSE*.
   - *Petal:* one surface splits into "street / place" and "exchange" subgroups, and the human
     sets the convention once.
3. **Korean baseball clubs: NIL policy plus external knowledge** (AIDA, one results report: 24
   mentions of 8 clubs).
   - AIDA leaves 22 NIL; CleanCoNLL links all 24.
   - ReFinED matches CleanCoNLL on 16. It misses `OB` (*Oriental Brewery*; CleanCoNLL *Doosan
     Bears*, a renamed club) and leaves `Hyundai` and `Ssangbangwool` unlinked.
   - Renames (`Haitai` → *Kia Tigers*) are knowledge a human supplies.
   - *Workbench:* target supply with provenance.
4. **`Scottish` / national teams: a convention the two expert references disagree on** (AIDA).
   - In a World Cup qualifier report: AIDA *Scotland*, CleanCoNLL and ReFinED *Scotland national
     football team*. CleanCoNLL's paper calls AIDA's choice an error.
   - *Petal:* a convention spanning many surfaces (`Belgian`, `England`, `Japan`), where the human
     picks the authority.
5. **`CALIFORNIA` in MLB standings: a context convention the strong linker misses** (AIDA, 11).
   - ReFinED → the state; both references → *Los Angeles Angels*.
   - In prose ("At `California`, Tino Martinez's homer…") AIDA keeps the state while CleanCoNLL
     says the team.
   - *Source-context view:* table vs prose.
   - *Petal:* "results-table cell" vs "prose" subgroups. Small: 17 dev mentions over 6 surfaces.
6. **`C. Hooper` in a county cricket scorecard: genuine model error under NIL policy** (AIDA, 1
   dev + 1 test).
   - ReFinED links *Chip Hooper*; both references NIL.
   - *Workbench:* reject a namesake link; the "same name, different person" evidence must be
     visible.
7. **`New Orleans` in a basketball career-statistics table: linking-style convention, targets
   absent** (WNED-WIKI, 9 dev mentions in one article).
   - Each table row links to a different season article (*2003–04 … 2008–09 New Orleans Hornets
     season*, 6 distinct targets). ReFinED links the city.
   - Label-copy propagation cannot express this: every row has a different target.
   - The convention ("career-table team cells link to that season's team article") plus a title
     lookup would.
8. **`English` in faculty bios: an automatic-reference error** (CWEB, 15 errors in 11 documents,
   13 in dev).
   - "degrees in `English`": the reference says *England*; ReFinED says *English language*.
   - The human decision is to repair the benchmark, not the model.
   - *Petal:* one surface, one wrong reference pattern, many documents.
9. **`Alloa` on a football club's site: the model right, the reference wrong** (CWEB, 4 dev).
   - "3-0 win over league-leaders `Alloa`": the reference says the town; ReFinED says *Alloa
     Athletic F.C.*
   - *Source-context view:* the sentence settles it at a glance; this is the kind of cheap check §6
     requires.
10. **`Tehran`: a capital standing for the government** (AIDA, 4).
    - "the `Tehran` government": both references → the city; ReFinED → *Iran*.
    - A one-line convention ("link the literal place") with small reach.

## Assessment

**Does human-supplied knowledge add value beyond strong automated reasoning?** Yes, but not where
the original VisRevamp hypothesis placed it.

- **Where the value lies:**
  - **Authority and policy over the reference.**
    - It is the largest class on AIDA: 62% of ReFinED's errors are NIL disputes, and 15% are
      cases where the other expert reference sides with ReFinED.
    - Reasoning cannot resolve these; someone must decide which policy or reference governs.
    - Once stated, a dataset-level policy changes many labels. On CWEB the "no NIL" policy is
      worth +270 as a rule; in the LLM prompt it removed 20 damaging NIL decisions.
  - **Targets missing from the evidence** (11–45% of errors). Reach is low (mostly singletons,
    especially WNED-WIKI) and partly closable by a search tool.
- **Where it does not:**
  - context-level conventions (ReFinED already applies them);
  - individual corrected examples as carriers of policy;
  - drawing boundaries;
  - automatic generalisation from corrections.

**Which interaction would make that value possible:**
1. **Policy and authority decisions as first-class review objects.**
   - The view needs to put conflicting evidence side by side: model link, each reference's label,
     how the same entity is labelled elsewhere, and the policy text.
   - Every decision shows a consequence count before it applies (`OSCE`, `Wall Street`, Korean
     clubs).
   - This is the evidence-workbench case.
2. **Previewed generalisation, only if checks are cheap.**
   - A correction may be lifted to a convention only through a preview of sampled consequences in
     their source context.
   - That pays off only if a check costs about 0.15–0.5 of a judgment, so the source-context view
     must make the check a glance (`Alloa`, `English`).
   - The petal view fits here: subgroups of one surface or convention, each previewable.
3. **Target supply with provenance** (renames, season articles), plus "one sense per document" as
   a free default constraint.

**Verdict: PIVOT, with a narrow GO.**
- **GO:**
  - human governance of reference policy and authority;
  - cheap consequence preview as the gate for generalising corrections;
  - document-level must-link plus the W1b stop-aware propagation.
- **NO-GO as a contribution:**
  - context-level convention teaching;
  - automatic correction-to-convention generalisation;
  - LLM-with-examples as a carrier of policy.
- **What the claim now rests on:** "humans help where the benchmark itself is contested". That
  must be validated against *adjudicated* labels with *real* reviewers, because every number here
  is relative to references we have shown to be inconsistent.

## Caveats

- **Simulated reviewer and dev-simulated conventions.** No human judged anything. The CleanCoNLL
  quotes come from its paper (via ar5iv).
- **`aida_model` was used for CWEB and WNED-WIKI.** The NIL and link-scope findings there are
  partly a model–dataset mismatch.
- **Heuristic error classes.** They come from coarse Wikidata types and title nesting, not
  adjudication. Spot checks matched the intended categories, but there is no measured accuracy.
- **Small paid evidence.** One CWEB pool (70 errors), one run, 3 arms; AIDA was not run.
- **Preview break-even** assumes the simulated reviewer answers checks perfectly. The cost ratio
  is a requirement, not a measurement.
- **Self-consistency.** The dev-mined conventions use the same features as the scope masks, so
  the two analyses are not independent.

## Next steps (no new spend needed)

1. **Adjudicate.** 60–100 items from the reference-disputed and NIL-policy classes, 2 reviewers,
   report κ. This settles how much of the "human value" is benchmark repair.
2. **Run the general ReFinED model** on CWEB and WNED-WIKI (needs about 4 GB of disk). This
   removes the model–dataset NIL artefact before any further convention claims.
3. **Time a preview check vs a judgment** with 2–3 people on the existing examples. This decides
   whether the §6 break-even holds.
