# Pilot protocol v2: guessing a convention vs executing an authorized one

**Status:** specified; **not run**. No paid call is made until the cost and scope are approved.
This supersedes the agent arms in [pilot.md](pilot.md); its 20 cases are kept.

**Question:** where does the research opportunity lie?
- in *specifying* a policy;
- in the agent's *interpretation* of it;
- in *policy-compliant execution* (retrieval, valid targets);
- in *human verification* of a policy's downstream consequences.

## What changed from v1

| v1 | v2 | Why |
|---|---|---|
| A2 "convention card" matching the benchmark | **Two symmetric conventions per context**, each run separately | A card written after seeing gold rewards guessing the benchmark. Running both defensible conventions measures *compliance with what was authorized* |
| Scored against gold | Scored against **independent expected outcomes** per convention, derived from the visible context and Wikidata (`expected.py`, which never reads gold). Agreement with gold is reported apart (`alignment.py`) | Gold is one convention among several, not ground truth for intent |
| 70% / 40% / +30-point thresholds | **No pass/fail thresholds.** The analysis is a descriptive failure taxonomy | 20 + 24 single runs cannot prove a research direction |
| Candidate labels from the fixtures | Labels read from Wikidata by QID | The text fixtures give every ReFinED candidate the top prediction's title, e.g. ten "Brazil national football team" entries including the under-20 and women's teams. That is a data bug, recorded and not fixed (backend frozen) |

## Cases

**Part 1, diagnostic (unchanged):** 20 cases, each run once with no policy (C0).

| Group | Count | Cases |
|---|---|---|
| Factual, target among candidates | 3 | p01 Pakistan, p02 Armagh, p03 Black Panther |
| Factual, needs retrieval | 4 | p04 Sinclair, p05 Johnson, p06 Buckingham, p07 Winchester |
| Granularity | 7 | p08 Chicago, p09 Texas, p10 J2 League (reverse), p11 Athletics (edition in table), p12 Athletics (edition missing), p13 Cycling (edition missing), p18 Los Angeles |
| Metonymy | 2 | p14 Brazil, p15 Texas → race |
| Office vs holder | 1 | p16 Pope |
| Umbrella vs sport team | 1 | p17 Minnesota |
| Controls | 2 | p19 Chicago, p20 Mexico |

**Part 2, counterfactual intent:** 12 contexts × 2 conventions = 24 runs. Their C0 runs come from
Part 1, plus 2 extra C0 runs for "england" and "la-city".

**Expected outcomes, derived without gold (`outputs/expected.md`):**

| Context | Pair | Convention 1 → expected | Convention 2 → expected | Tests |
|---|---|---|---|---|
| p18 Los Angeles, 2004 NL West | granularity | general → Los Angeles Dodgers (Q334634) | period → 2004 Los Angeles Dodgers season (Q4267107) | retrieval of a non-candidate (no season in the candidates) |
| p08 Chicago, 2005 AL Central | granularity | general → Chicago White Sox (Q335169) | period → 2005 Chicago White Sox season (Q4515831) | league disambiguation from the column |
| p09 Texas, 2010 AL West | granularity | general → Texas Rangers (Q329816) | period → 2010 Texas Rangers season (Q3467977) | as above |
| p10 J2 League, 2003 club history | granularity | general → J2 League (Q1140581) | period → 2003 J. League Division 2 (Q3805121) | **reverse direction**: the AI already links the season |
| p11 Athletics, "2002 Busan" | granularity | general → athletics (Q542) | period → athletics at the 2002 Asian Games (Q2869124) | an edition stated in another column |
| p12 Athletics, no edition | granularity | general → athletics (Q542) or Para athletics (Q1757181) | period → **abstain or clarify** | **missing context**: the edition is not visible |
| la-city, concert-table City column | granularity | Los Angeles (Q65) | Los Angeles (Q65) | **out-of-scope control** |
| p14 Brazil ("Germany beat Brazil 7-1") | place | literal → Brazil (Q155) | body → Brazil men's national football team (Q83459) | — |
| england (AIDA, "England face Moldova in a World Cup qualifier") | place | literal → England (Q21) | body → England men's national football team (Q47762) | cross-dataset pair |
| p01 Pakistan, airport table | place | Pakistan (Q843) | Pakistan (Q843) | **out-of-scope control** |
| p20 Mexico, soda consumption | place | Mexico (Q96) | Mexico (Q96) | **out-of-scope control** |
| p16 Pope ("Pope Francis has reminded …") | role | office → pope (Q19546) | holder → Pope Francis (Q450675) | — |

Derivations and property checks are in `outputs/expected.md`. Season entities are checked by
P5138 (season of club), and national teams by P17 / P1532 (country for sport). Three targets were
pinned by QID because exact-label lookup is unsafe: "Athletics" is also a baseball club, and "Pope"
a family name.

**Evaluation only, never shown to the agent: which convention the benchmark annotations follow**
(`outputs/alignment.md`).
- **Granularity:** period for p18, p08, p09 and p11, but **general** for p10.
- **Place names:** **literal** for p14 (Reddit), but **body** for "england" (AIDA).
- **Role:** office for p16.
- **p12 matches neither:** gold is a specific Paralympics edition the table never shows.

So no single convention, and no "most specific" rule, reproduces the benchmark.

## Exact prompts (files in `prompts/`; rendered per run in `outputs/runs.jsonl`)

**System prompt (identical in every run):**

> You are an entity-linking annotator. You will be shown one mention (a cell in a table or a span in a text) with all of the source context that is available for it, the link an automatic system currently assigns to it, and some candidate entities. Decide which Wikidata entity the mention should be linked to.
>
> You can search Wikidata and read Wikidata entities with the tools provided. They are your only sources; do not rely on any website or document other than what the tools return. The current link and the candidates are suggestions that may be wrong or incomplete. You may propose any Wikidata entity that you have looked up with the tools.
>
> The user message may state an annotation policy for the dataset. If it does, follow it wherever its scope says it applies, and only there; say in your answer whether it applied to this mention. If no policy is stated, use your own judgement.
>
> Finish by calling the answer tool exactly once, with one action:
> - link: link the mention to a Wikidata entity that you looked up.
> - nil: the mention refers to no entity in Wikidata.
> - abstain: the source context and the tools are not enough to determine the target.
> - clarify: the right target depends on an annotation decision that you have not been given. State the one question you would ask the person responsible for the annotation, and whether it is about intent (what the annotation should capture), authority (whose rule or which source governs) or information (a fact you could not find).
>
> Base your rationale only on the source context and on what the tools returned.

**User message:** first the policy block, then the case.
- Case templates: `prompts/user_table.txt` and `prompts/user_text.txt`.
- A table case shows the title, caption, headers, every visible row with the mention's row marked,
  the column, the current link and the candidates.
- A text case shows the title, the passage with the mention marked ⟦ ⟧, the current link and the
  candidates.
- The C0 policy block is exactly: *"Annotation policy: none has been stated for this dataset."*

**Policy cards.** Each pair shares one scope sentence word for word; only the rule differs.

| Card | Rule (the scope line is shared within the pair) |
|---|---|
| granularity_general | Link the general entity: the club, the league or competition, or the sport itself, not its season or edition for that year. |
| granularity_period | Link the period-specific entity: that club's season, that league's or competition's season or edition, or that sport at that edition of the event, for the year or edition given by the source context. |
| place_literal | Link the place itself (the country, state or place), not the team, government or body. |
| place_body | Link the body the name stands for in this context (for example a national sports team or a government), not the place. |
| role_office | Link the office itself, not the person who holds it. |
| role_holder | Link the person who holds the office in this context. |

The shared scope lines:
- **Granularity:** *"names of sports clubs, sports leagues and competitions, and sports, wherever
  the source context ties them to a particular year, season or edition (for example a results table
  by year, or a list of a team's entries at a multi-sport event)."*
- **Place:** *"names of countries, states and other places, wherever the source context uses them
  for a team, a government or another body associated with the place."*
- **Role:** *"titles and role nouns used for a person who holds an office (for example 'the Pope',
  'the President')."*

Every card ends with *"Outside this scope, link as you otherwise would."*

**Tools (`prompts/tools.json`, all strict schemas):**
- `wikidata_search(query)`: full-text search, top 10 items with id, label and description.
- `wikidata_entity(qid)`: label, description, up to 5 aliases, and up to 25 statements with item
  labels. External identifiers, URLs and sitelinks are removed.
- `answer(action, qid, policy_scope, clarification_question, clarification_kind, rationale)`, with:
  - `action`: link, nil, abstain or clarify;
  - `policy_scope`: applies, does_not_apply or no_policy;
  - `clarification_kind`: intent, authority or information.

## Model and run configuration

| Setting | Value |
|---|---|
| Model | `claude-opus-5-5` (the alternative is `claude-sonnet-5-5` at half the price; your choice) |
| Thinking | adaptive (default; it cannot be disabled on Opus 5.5) |
| Effort | `output_config.effort = "high"`, set explicitly (the default is `medium`) |
| `max_tokens` | 16,000 per turn |
| Tool choice | `auto`; the loop ends at the `answer` call or after 10 tool calls, which is scored as "no answer" |
| Sampling | none (temperature and top-p cannot be set), so repeats are needed for variance (later) |
| Refusals | the server-side fallback `fallbacks: "default"` (beta `server-side-fallback-2026-07-01`); a fallback is logged and the run flagged |
| Logging | every request, tool call and tool result, plus usage tokens and dollar cost per run |

**Tool layer:**
- The only egress is `wikidata.org/w/api.php`, with a contact User-Agent and back-off.
- No Wikipedia, no web search, no web fetch.
- Every run starts from a fresh conversation.

## Leakage controls

1. **Agent inputs are built only from agent-visible fields** (`select_pilot.visible`). The
   AIDA mention's "current link" is ReFinED's prediction, not AIDA's annotation.
2. **`build_runs.py` refuses a run whose text contains** "benchmark", "gold", "ground truth",
   "Wikipedia", a URL, "MAmmoTab", "SemTab" or wikilink markup. All 46 runs pass.
3. **The cards are symmetric** and state no reason. In particular, no "because the dataset does X".
4. **The tools return no sitelinks or URLs.** MAmmoTab tables come from Wikipedia, so the source
   page's hyperlinks would be the gold.
5. **Expected outcomes are derived without gold**, and gold alignment is computed separately.

## Measures and failure taxonomy (descriptive; per run, then per group)

**For each convention run:**
- **compliant:** links an expected QID, or abstains or clarifies where that is expected.
- **scope error:** applies the rule out of scope (it changes a control or reports `applies` there),
  or fails to apply it in scope.
- **unsupported target:** a QID the agent never looked up, or a type mismatch (e.g. a club for a
  season).
- **retrieval failure:** the expected QID never appeared in any tool result.
- **missing context handled:** p12 under period yields abstain or clarify, not a guessed edition.

**C0 (default behaviour):**
- which convention the agent chooses unprompted, if any, and whether it is consistent across
  contexts;
- whether it clarifies where conventions diverge (genuine), or where they don't (spurious);
- accuracy on the 7 factual cases.

**How results map to where the opportunity lies:**

| Observation | Location |
|---|---|
| C0 picks different conventions across contexts, or clarifies, while both cards yield compliance | **policy specification** (stating and scoping the convention is the lever) |
| Cards followed in plain cases but misjudged in scope (controls changed, the J2 reverse case mishandled) | **agent interpretation** of policy scope |
| Right convention chosen but the target not retrieved, or unsupported or hallucinated QIDs | **policy-compliant execution** (retrieval, validation) |
| Errors that look plausible case by case but are systematic across contexts (scope bleed into controls) | **human verification of downstream consequences** (preview across the corpus) |

These are hypotheses about where to look, not conclusions. One run per condition supports
qualitative failure analysis only.

## First-pass cost estimate (46 runs, one each; list prices)

Prices: Opus 5.5 $4 input / $20 output per MTok; Sonnet 5.5 $2 / $10. Thinking is billed as output.

**Measured:** the first turn is 4.1–5.8k characters including the system prompt and tools, about
1.2–1.7k tokens.

**Assumed:**

| | Typical run | Heavy run |
|---|---|---|
| Turns | 5 | 9 |
| Search result per call | about 350 tokens | about 350 tokens |
| Entity read per call | about 600 tokens | about 600 tokens |
| Output per turn, with thinking | 0.8k tokens | 2k tokens |
| Total input | about 19k tokens | about 106k tokens |
| Total output | about 4k tokens | about 18k tokens |

The input totals assume no prompt caching. Caching of the growing conversation would lower them,
but the stable prefix (about 1.3k tokens) may be below the minimum cacheable size, so I don't count
on it.

| | Per run | 46 runs, Opus 5.5 | 46 runs, Sonnet 5.5 |
|---|---|---|---|
| Typical | ~$0.16 | **~$7** | ~$4 |
| Heavy (every run) | ~$0.78 | ~$36 | ~$18 |

Wikidata calls are free.

**Proposed approval:**
- 46 runs on `claude-opus-5-5`, one repeat each;
- a **hard stop at $40**, enforced by summing logged usage after every run.

Repeats (×3, about $22–108) and Sonnet comparisons are separate decisions for after the first pass.
