# Final evaluation: confirmations before annotation (2026-11-29, policy approved)

Nothing held-out has been inferred or scored, no source text has been sent to a provider, and both reference sheets are
blank. The reference policy in `protocol.json` is **FINAL**: the author approved it on 2026-11-29 with four clarifications,
which are now in the sheets, the decision points and `protocol.json → references.policy_clarifications`.

## 1. Annotation sheets: categories and reason codes

Each row records one **category**, a **Wikidata item** only where the category needs one, **one reason code** valid for
that category, and an optional note. The page is `references/review.html`; its export is applied with
`annotation_sheets.py apply`, which refuses invalid rows.

**Reference method: AI-suggested, author-confirmed** (the author's decision, 2026-11-29, before the protocol freeze).
- Blind Claude annotators propose a decision for every row. They are a different model family and prompt from ConVera's
  OpenAI models, and they see only what the page shows: the policy, the occurrence and its context.
- The suggestions are validated by the same rules and frozen once in `references/suggestions.json`.
- The page shows each suggestion with "Use suggestion". Nothing is pre-filled, and the sheet holds only the author's
  decision.
- `annotation_sheets.py status` reports how often the author kept a suggestion unchanged, changed its category, or
  changed only its item or reason code. Anchoring is disclosed as a limitation.

| Governor category | Item | Reason codes |
|---|---|---|
| OFFICE | the office's QID (never the person's) | J_IN_PHRASE · J_IN_ARTICLE · J_VIA_HOLDER_KG |
| GENERIC | none (policy: general concept Q132050) | G_ROLE · G_CLASS |
| WITHHOLD | none | W_NO_JURISDICTION · W_AMBIGUOUS · W_NO_KG_ITEM |
| NOT_APPLICABLE | none | NA_NON_POLITICAL · NA_OTHER_TITLE · NA_PART_OF_NAME · NA_OTHER_SENSE |
| NO_LINK | none | N_NON_REFERENTIAL |
| CANNOT_JUDGE | none (note required) | U_UNCLEAR |

| Liberal category | Item | Reason codes |
|---|---|---|
| FEDERAL / PROVINCIAL_STATE / OTHER_JURISDICTION | the party's QID | E_ELECTION_IN_TABLE · E_PARTY_FORM_IN_TABLE · E_MEMBER_KG · E_DISTRICT_UNIQUE |
| WITHHOLD | none | W_GEOGRAPHY_ONLY · W_NO_ELECTORAL_CONTEXT · W_NO_KG_ITEM |
| NOT_APPLICABLE | none | NA_NOT_A_PARTY |
| CANNOT_JUDGE | none (note required) | U_UNCLEAR |

**Approved clarifications** (2026-11-29; built into the policy text, the reason codes and `conventions_draft.json`):
1. **Officeholders (J_VIA_HOLDER_KG):** Wikidata may establish the jurisdiction only when the office corresponds to the
   person **and** to the historical period the source describes. Otherwise WITHHOLD.
2. **Offices sought:** an office being sought counts as the office (OFFICE).
3. **Other titles:** governor-general, lieutenant governor (NA_OTHER_TITLE) and non-political governors
   (NA_NON_POLITICAL) are NOT_APPLICABLE.
4. **Liberal electoral evidence:** a uniquely identifiable electoral district (E_DISTRICT_UNIQUE) or established
   legislative membership (E_MEMBER_KG) counts when it corresponds to the relevant election or historical period.
   Geography alone stays W_GEOGRAPHY_ONLY.

## 2. How a judgment maps to an outcome (`protocol.json → reference_policy`)

| Outcome | From | Correct final state | How it is challenged | One-occurrence decision | Scored |
|---|---|---|---|---|---|
| **QID** | OFFICE, FEDERAL, PROVINCIAL_STATE, OTHER_JURISDICTION (row item); GENERIC (Q132050) | that entity | wrong target, expected "link to that entity" | exact label | right iff the final annotation is that QID |
| **NIL** | NO_LINK | no link | wrong target, expected "no link" | exact NIL label | right iff NIL |
| **Withhold** | WITHHOLD | the existing annotation, left unresolved | wrong target, expected "withhold" (diagnosed insufficient evidence) | `defer` | right iff the existing annotation stays |
| **Not applicable** | NOT_APPLICABLE | the existing annotation (outside the convention) | "outside the convention", expected "keep current" (a scope boundary: P3 may propose an exclusion) | `confirm_current` | right iff the existing annotation stays |
| **Undecidable** | CANNOT_JUDGE | none | not challenged (the occurrence keeps its state) | none | excluded from every accuracy denominator; a change is "unresolved" |

Withhold and not applicable share a final state but are **recorded, challenged, decided and reported as different
kinds**. Neither is NIL and neither is undecidable. In propagation (S2/S3), a withholding or non-applicability
propagates per occurrence: each affected occurrence keeps its *own* existing annotation. Supporting this required
amendment **A-1** to the frozen harness (`protocol.json → amendments`): a documented blocker, resolved before any data
existed and tested on synthetic data.

Your policies are **not** sent to the model. P1 receives only the computational convention statement (plain words), so
the reading can stay underspecified. Where it is, a challenge can show it: P3 reports `missing_condition`, and
`existing_condition` when the reading already held the condition and its execution failed.

## 3. Splits, exclusions and challenge pools (exact)

| | Governor | Liberal |
|---|---|---|
| Full population | 81 mentions / 61 articles | 322 cells / 14 tables (round 1) |
| Source-level exclusion | 17 articles (23 mentions) of the development case `mewsli9-en-governor` | 8 tables in ConVera fixtures or evaluations (58PBNSGQ, AHRXXWAU, HIQTTJZY, LMWTTRPK, MEWIXVZA, N3EXNLWE, NFTEGAUE, SPH0U0ZG) |
| Occurrence-level exclusion from held-out metrics | none | 12 cells named in benchmark analyses |
| Evaluation case | 58 mentions / 44 articles | 118 cells / 6 tables |
| **Derivation** | **32** mentions / 22 articles (all held out) | **58** cells / 4 tables (OSPHQ8PC 31+2, YDZQNW3U 14+1, 1IHDFC2Y 7, BCDCA1RO 3; held out + exposed) = 55 held out + 3 exposed |
| **Test** | **26** mentions / 22 articles | **60** cells / 2 tables (L8IM4SKR 39+5, XLYQALCI 12+4) = **51 held out** + 9 exposed |
| Oracle budget per seed | 32 judgments | 58 judgments |

**Eligible challenges:** every derivation occurrence is queried in turn. It becomes a challenge when its current
annotation differs from its reference: for a withhold or not-applicable reference, when the system changed the existing
annotation. The number of challenges is therefore fixed by B2 and the references together, and is known only after both
exist. The maxima are 32 and 58 per seed. Undecidable references are never challenged. Exposed derivation cells may be
queried, but every test metric excludes exposed cells.

## 4. Test contexts and judgments stay unseen until an interpretation is frozen

| Stage | What it reads | Test contexts? | Test judgments? |
|---|---|---|---|
| Original reading (intent, P1, fidelity) | the **derivation view** only (`infer.py`) | no | no |
| B2 starting annotations | the whole case, under the reading already frozen | read, but only to produce starting annotations; they inform no interpretation | no |
| Oracle | derivation references only (it is built without test answers; queries are asserted to be derivation) | no | no |
| Refinement generation (P3), S4/S5 | the challenged derivation occurrence, the frozen reading, the authorized derivation exceptions | no | no |
| Preview and acceptance (a, b, c) | the **derivation view** only (`splitcases.py`); verification queries derivation occurrences only | no | no |
| Applying an authorized interpretation | the **test view**, compiled under the frozen interpretation | yes, first time under it | no |
| S2/S3 propagation | test occurrences' current labels | no (labels only) | no |
| Scoring (`score`, `results62.py`) | test references, after the run | — | yes, only here |

**Caveats, disclosed:**
- **Recordings:** the derivation view replays a copy of the case's recordings. Those contain the test occurrences' B2
  answers, but only per occurrence, and they are never requested for derivation occurrences or passed to P3.
- **Wikidata snapshot:** the pinned snapshot is the case's, so it may hold entity facts first retrieved for test
  occurrences. These are Wikidata facts, not source contexts or judgments.
- **The annotator:** the author sees test contexts while annotating, which is necessary to write the references, and
  never sees ConVera's new outputs before finishing. The AI suggester saw the same page content and no ConVera output.
  Inference ran before annotation (authorized 2026-11-29); its outputs are recorded but not shown to the author until the
  sheets are complete. The simulation's oracle is automated from the sheets.

## 5. Matched verification (S3 and S5)

- **Same budget, same rule:** V = 2, charged to the seed's judgment budget (stopping when it is exhausted).
- **What gets verified:** the first two unreviewed **derivation** occurrences, in seed order, that the candidate would
  change.
- **S3 accepts** a propagation only if every verified occurrence's reference equals what the propagation gives it (and
  is decidable).
- **S5 accepts** a refinement only if (a) the expectation check achieves, (b) no reviewed occurrence is contradicted, and
  (c) every verified occurrence ends at its reference.
- **Verified occurrences** end at their references either way.
- **When the candidate changes no other derivation occurrence:** nothing can be verified and no judgment is spent.
  - S3 applies the propagation, which can still reach test occurrences.
  - S5 authorizes if (a) and (b) hold, and the frozen interpretation is then applied to the test view.
  - The rule is the same for both conditions, so they stay matched.
  - These acceptances are reported separately as `accepted_without_verification` (`section6_2/contrast_6_2.json`),
    because their effect on unseen occurrences is unverified by construction. Generalization is measured on exactly
    these test changes.

## 6. Original results and naming

- **Original results:** the experiment's original results stay as recorded under their original routing:
  - Section 6.1;
  - the limited-budget simulation (`final-study/llm-judge/summary/oracle_*.json`, `raw/oracle_steps_*`);
  - EX-1.

  They replay on current code with `REFERENCE_COMPAT_PRE_318=1` (393/393 B2 rows identical). Nothing was re-run or
  overwritten.
- **Naming in the paper:**

  | Original simulation | Paper label |
  |---|---|
  | S1 | Instance-only correction |
  | S2 | Fixed-scope propagation |
  | S3 | **ConVera (frozen routing)** |
  | S3_no_reason | ConVera (frozen routing, no reason) |
  | S3_explore | ConVera (EX-1, exploratory) |

  S1–S5 refer only to the focused evaluation. The recorded files keep their original keys, and this table is the
  mapping.

## 7. The two frontend test failures

| Test | Cause | Affects the case studies? | Affects the usability study? |
|---|---|---|---|
| `SourceContextExplorer` "says plainly when there is no human reference" | View 2 no longer shows a "No human reference" row (removed in commit 2edf737) | No. Display only; every case-study step (source text, candidates, challenge, previews) works | No task depends on it. Participants are simply not told explicitly that no human reference exists; the README and tutorial can say so |
| `EvidenceWorkbench` "on real table cells … suggests the separating column" | The test expects an element (`interpretation-summary`) the reworked View 3 no longer renders; every earlier step passes (marking examples, "Suggest scope", the suggestion note) | No. Neither case study uses "Teach by examples"; Liberal approves the reading and challenges in View 4 | No. T1 states intent on a text case with "Interpret with AI"; the table example builder is not a task |

Both remain as recorded defects (one awaiting approval). Neither blocks an interaction the case studies or the usability
study require.

## 8. Outcome vs decision agreement (amendment A-2)

Preserving an existing annotation does not establish correct applicability reasoning. The harness therefore records the
semantic decision behind every annotation (link / nil / withhold / outside, from the planner action), and scoring
reports, per reference kind, at B2 and at the end:
- **outcome agreement:** the annotation equals the reference's correct final state;
- **decision agreement:** the decision equals the reference's kind;
- **both**, and **outcome without decision:** the right annotation for a different reason, e.g. a not-applicable
  occurrence kept as a link.

The frozen harness recorded only labels, so this was a documented blocker. A-2 changes recording and scoring only
(`protocol.json → amendments`), and it is tested on synthetic data.

## 9. Results template

`backend/scripts/eurovis/final_eval/results62.py` writes `section6_2/table_6_2.tex` and `.md`, and
`section6_2/contrast_6_2.json`.
- **Table 6.2:** counterexamples; accepted generalizing changes; verification judgments; test beneficial, harmful,
  lateral, preserved, applicability-only, unresolved and unchanged-wrong (mean per seed); failed previews; rejections by
  clause.
- **Table 6.2b:** outcome agreement, decision agreement, both, and outcome without decision (%, test), at B2 and at the end.
- **Populations:** both tables have Governor, Liberal and joint rows (joint = sum of counts).
- **The contrast:** the pre-registered S5-vs-S3 harmful-test contrast, per population and jointly, with a seed bootstrap.
  Seeds are review orders over one fixed split, so these intervals describe variability across review orders, not
  population-level generalizability. Governor adds a cluster bootstrap over its 22 test articles; Liberal's 2 test tables
  are too few to resample. The accepted-without-verification counts are reported alongside.
- **Before the run:** it writes dashes, so the layout is fixed now. After `experiment.py run`, re-running it fills the
  table directly.

## 10. References used by the run (amendment A-3)

On 2026-11-30 the author asked Claude to complete the evaluation without row-by-row confirmation. The run therefore uses
`references/AI_governor.csv` and `references/AI_liberal.csv`, written verbatim from `references/suggestions.json`
(blind Claude annotators under the approved policy, frozen before any result existed). The author's `R_*.csv` stay blank.
- Every result records `protocol.references.kind`: "AI references, unvalidated". They are not human or independent
  ground truth; results are agreement with these references.
- The suggesters chose an entity for every row: no Governor row is NIL, withhold or not applicable, and no Liberal row
  is withhold or not applicable. 6.2 can therefore test repair toward entities and preservation of correct links, not
  the preservation of withheld or excluded decisions.
- To switch to author-confirmed references: confirm the sheets on `references/review.html`, set `references.sheets`
  back to `R_*.csv`, re-run `experiment.py run` and `results62.py`.

## 11. Harness defect found in the first run (amendment A-4)

The first full run (2026-11-30) was checked before anything was reported, and it had a harness defect.
- **The defect.** Each authorized refinement reached the test view by authorizing a *new* convention there. From a
  run's second application onward, two conventions applied to every test occurrence. The planner correctly withholds an
  unresolved convention overlap, so most test mentions reverted to their existing annotation.
- **Example.** Governor S5, seed 2: one refinement moved 25 of 26 test mentions from link to withhold.
- **Effect.** S4/S5 test outcomes after a run's first refinement measured the harness, not the refinement.
- **The fix.** One test-view convention per run, revised in place. Any overlap now aborts the run.
- **Replay.** The first run also read Wikidata live without keeping the answers, so it cannot replay offline. A-4
  keeps them under `recordings/kg-experiment/`.
- **Re-run.** The discarded outputs are in `discarded/run-2026-11-30-pre-A4/`, and all five conditions were re-run
  with the same seeds, split, references and recorded provider answers.
- **Unaffected.** The product code, prompts, preview and acceptance policy did not change.
- **Replay check (2026-12-01).** An offline replay of the corrected run, with the provider disabled and outputs in
  scratch only, reproduced Liberal S5 exactly (S1–S3 use no provider and were identical across both full runs). The other S4/S5
  runs matched only up to each review order's first authorized
  refinement; later P3 requests did not match their recordings. The S4/S5 results are therefore the recorded live run,
  not a deterministic replay, and `CLAIMS.md` says so.
