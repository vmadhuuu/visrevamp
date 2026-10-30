# Cross-dataset governance feasibility: does human governance improve annotation repair?

**Main question.** How often do human decisions about repair scope, exceptions, annotation
policy, reference authority or missing targets improve annotation-repair outcomes beyond ordinary
corrections and strong automated baselines?

**Short answer.** The answer differs by decision type.

- **Policy and reference-authority decisions: often needed, but their value is unmeasured.**
  - They are the largest class of residual disagreement on AIDA (45% of ReFinED's disagreements,
    plus 17% where the second expert reference sides with the model).
  - They are also large on MAmmoTab25 (24% by a strict rule; 40% of GRASP's disagreements are
    cells the gold marks NIL).
  - Their *value cannot be measured* here. It is relative to the reference you score against, and
    the references disagree.
- **Consequence preview is clearly necessary** whenever a decision reaches more than one
  annotation.
  - Every simulated generalisation without it was strongly net-negative: −157 to −587 net per
    dataset.
  - A one-decision NIL policy without its real KB inventory would have damaged 1,287 correct links.
  - Whether a human preview is *cheap enough* is unmeasured.
- **Scope and exception decisions authored by a person add almost nothing** beyond stop-aware
  propagation driven by ordinary confirmations: −6 to +20 net at 50 judgments.
- **Missing-target provision is valuable.** It accounts for 27–54% of the simulated repairs. But
  each act reaches few annotations, and a search-capable agent was never tested against it.

| Interaction | Decision |
|---|---|
| Impact-aware selection | **GO as an engine, not as a EuroVis contribution** |
| Scope and exception governance | **NO-GO as a contribution**; keep as safety constraints |
| Policy and reference authority | **GO, conditional on adjudication and a real-reviewer study** |
| Missing-target provision | **PIVOT**: a required feature, not a contribution |
| Consequence preview | **GO, conditional on a timing study** |
| Petal-based applicability inspection | **NO-GO as a boundary editor; PIVOT** into an encoding of a decision's consequence partition |

**Recommended primary EuroVis contribution: one integrated interaction.** Governing what counts
as correct means:
- choosing a reference authority or policy at an explicit scope;
- seeing the exact consequence partition before committing, with conflicts visible;
- undoing with provenance intact.

This is what the reference planner prototype already does for two cases. Impact-aware selection
and missing-target provision are supporting components. Boundary teaching, HarmonyGNN and
petal-as-boundary-editor should not be claimed (§8).

---

## 0. Evidence base and safeguards

**What was run here (free, offline, no paid calls).**
- A dataset inventory checked against disk (`outputs/inventory.json`).
- A need classification and prevalence count for seven reference sets (`outputs/opportunities.json`).
- Ten-trial simulations on the four ReFinED test pools:
  - direct correction, blanket propagation and stop-aware propagation;
  - repairs decomposed by need;
  - each run scored against the other expert reference (`outputs/interventions.json`).
- A one-decision NIL policy on AIDA.
- A knowledge-base drift check on MAmmoTab25.
- Preview break-even, recomputed from Track A's runs.
- A first look at MedMentions, which had no data before this study.

**Reused, not rerun.** W1b, Track A, Phase 2, the semantic-inconsistency study, the general
entity-link repair pilot and the MAmmoTab corpus evaluation (Phase 47). Every reused number
cites its file.

**Safeguards.**
- **No test labels inform any decision, apart from the simulated reviewer's answers.** Those are
  test reference labels, as in every earlier phase, and only for the items it is asked about.
  - The one label-reading rule (the NIL inventory) reads train and dev references only. Those
    stand in for a documented KB inventory.
  - The selector is label-free: its error estimate is 1 − ReFinED's margin.
  - Reference labels are used for scoring and for classifying disagreements only.
- **No human judgments were invented.**
  - "Reviewer" always means the simulated oracle that answers with the reference label.
  - "Convention" means a rule mined from dev, or written from published documentation.
- **Disagreement is not treated as model error.** Every count below is a *disagreement with a
  reference*. Where a second reference or an internal inconsistency exists, it is reported as
  *contested*. "Repair" and "damage" are relative to the named reference.
- **Datasets without data are not counted as evaluated.**
  - Tough Tables and BioDivTab have only pilot predictions (~190 cells each), so they get a
    structural assessment only.
  - MedMentions has a weak prior linker only.
  - WikiWiki remains blocked (HTTP 403) and is not part of this study.

---

## 1. Inventory (task 1)

| Dataset | Source records | Model predictions | Reference(s) | Evidence for governance | Completed experiments | Status here |
|---|---|---|---|---|---|---|
| **AIDA CoNLL-YAGO** | 34,923 mentions; full Reuters articles (licensed) | **ReFinED** (dev+test 11,530); prior linker (all); REL (129 pilot links) | AIDA (expert, 2010 KB) | ReFinED top-k + scores; Wikipedia prior; **second expert reference** | W1a, W1b, Track A, Phase 1–2 policy, semantic inconsistency | **Evaluated at scale** (strong linker) |
| **CleanCoNLL** | same mentions | same | CleanCoNLL re-annotation (11,318 dev+test aligned) | lets AIDA errors be arbitrated three ways | as above (`aidaclean`) | **A second reference for AIDA, not a dataset** |
| **WNED-CWEB** | 11,116 mentions, ClueWeb pages (licensed) | ReFinED `aida_model` (general model not run: disk) | FACC1 (automatic) | top-k, prior | W1b, Track A, one paid LLM pool (70 errors) | Evaluated at scale; reference automatic |
| **WNED-WIKI** | 6,765 mentions, Wikipedia | ReFinED `aida_model` | Wikipedia hyperlinks | top-k, prior | W1b, Track A | Evaluated at scale |
| **MAmmoTab25** | 84,907 SemTab 2025 CEA targets (870 tables) | **GRASP** (Qwen3-Next-80B agentic linker, published) | SemTab gold (14,820 NIL) | **no candidates or scores published**; anonymised headers; no source pages | Phase 47 corpus repair, error decomposition, semantic inconsistency (50 cases) | **Evaluated at scale** (strong LLM linker); this study adds the need classification |
| **S2abEL** | 8,429 cells, 303 ML papers | context-free prior linker only | two annotators, κ≈0.61 | prior candidates; PwC archive misses 14% of targets | research_decision, W1a | Weak linker only |
| **MedMentions** | 203,282 st21pv mentions, 4,392 abstracts | **context-free prior linker only, built here** (test accuracy 0.479) | st21pv and full: one team, two policies | none; UMLS is licence-restricted | **none before this study** | **Structural first look**; no strong linker |
| **Tough Tables** | 667,244 cells | lookup linker on 193 pilot cells; a 7-row bundled submission | Wikidata with alternative sets | adversarial homonyms; 34% synthetic misspellings | general-EL pilot (40 cells), semantic inconsistency (1/40 genuine) | **Not evaluated at scale** (no predictions) |
| **BioDivTab** | 31,468 cells; 13 source tables, 37 augmented copies | lookup on 187 pilot cells; 211 interactive Codex predictions (not reproducible) | Wikidata | real headers | general-EL pilot, scenario qualification | **Not evaluated at scale** |

**What is missing for a governance study.**
- **Only AIDA has two independent references.**
  - MedMentions' two versions share annotators and differ only in which spans are linked:
    st21pv drops 30,248 of 70,405 test spans and changes the concept of 1.
  - Elsewhere "contested" can only be *indicated*, through a reference contradicting itself.
- **No dataset ships the policy as an operational artefact** (the KB-snapshot inventory, linking
  guidelines). §4.4 shows why that matters.
- **No real reviewer data exists for any dataset.**

---

## 2–3. Repair opportunities, their needs, and prevalence at three levels (tasks 2–3)

**Units.**
- **Level 1:** every evaluated annotation (test split; MAmmoTab: all targets).
- **Level 2:** model–reference disagreements.
- **Level 3:** distinct repair opportunities, i.e. patterns of "same text, same model label, same
  reference label".

An opportunity is *mixed* when the same text with the same model label is right elsewhere, or
needs a different fix. A blanket fix there would damage something.

**Need assignment.** Each disagreement gets one primary need, first match wins:
1. **Contested reference:** the other expert reference agrees with the model, or the reference is
   NIL here but links the model's entity for the same text elsewhere.
2. **Policy / authority:** NIL or KB-snapshot naming; link scope; metonymy; granularity; demonym;
   event or season edition.
3. **Missing target:** the reference target is absent from the candidates and the Wikipedia
   anchor prior.
4. **Scope / counterexample:** the target is available but the opportunity is mixed.
5. **Ordinary correction:** everything else.

Classes 1–3 reuse Track A's classifier (`human_knowledge.py`). MAmmoTab uses the same rules on
lookups extracted for it; MedMentions and S2abEL use reduced rules (in each loader's docstring).

| | Linker | L1 annotations | L2 disagreements (rate) | L3 opportunities (size ≥2) | Errors in repeated opportunities | Errors in mixed opportunities |
|---|---|---|---|---|---|---|
| AIDA | ReFinED | 5,614 | 899 (16.0%) | 550 (152) | 56% | 17% |
| AIDA → CleanCoNLL | ReFinED | 5,608 | 821 (14.6%) | 534 (143) | 52% | 23% |
| WNED-CWEB | ReFinED | 7,324 | 2,057 (28.1%) | 1,285 (309) | 53% | 10% |
| WNED-WIKI | ReFinED | 4,806 | 789 (16.4%) | 712 (50) | **16%** | 14% |
| **MAmmoTab25** | GRASP | 84,907 | 20,635 (24.3%) | 13,486 (2,282) | 46% | **35%** |
| S2abEL | prior (weak) | 2,828 | 1,217 (43.0%) | 603 (223) | 69% | 27% |
| MedMentions | prior (weak) | 40,157 | 20,932 (52.1%) | 12,417 (3,589) | 58% | 17% |

**Primary need, as a share of disagreements (share of all annotations in brackets):**

| | Contested reference | Policy / authority | Missing target | Scope / counterexample | Ordinary correction |
|---|---|---|---|---|---|
| AIDA | **16.8%** (2.7%) | **44.6%** (7.1%) | 11.0% (1.8%) | 4.0% (0.6%) | 23.6% (3.8%) |
| AIDA → CleanCoNLL | 11.4% (1.7%) | **45.4%** (6.7%) | 13.2% (1.9%) | 4.1% (0.6%) | 25.8% (3.8%) |
| WNED-CWEB | n/m | 13.4% (3.8%) | 24.8% (7.0%) | 3.2% (0.9%) | **58.6%** (16.5%) |
| WNED-WIKI | n/m | 20.8% (3.4%) | **44.7%** (7.3%) | 2.8% (0.5%) | 31.7% (5.2%) |
| MAmmoTab25 | 0.9%* (0.2%) | 23.9% (5.8%) | 28.8%† (7.0%) | 3.6% (0.9%) | 42.8% (10.4%) |
| S2abEL (weak) | 3.2%* | 3.8% | 57.8% | 11.4% | 23.7% |
| MedMentions (weak) | 0.4%* | n/m | 90.6%‡ | 7.2% | 1.8% |

**Notes on the table.**
- **n/m:** not measurable. CWEB and WNED-WIKI have one reference with no NIL; UMLS granularity
  needs the licensed hierarchy.
- **\*:** internal-inconsistency indicator only. There is no second reference.
- **†:** relative to the Wikipedia anchor prior only, because GRASP published no candidates.
  Wikidata-only entities count as absent, so this is an upper bound on GRASP's retrieval gaps.
- **‡:** a weak-linker artefact. 90% of MedMentions disagreements are text the train split never
  links to the reference concept. This says the prior linker is weak, not that humans must supply
  90% of targets.

**What the prevalence says.**
- **Policy decisions dominate where the reference encodes a policy the model does not share.**
  - AIDA: **62% of ReFinED's disagreements (558/899) are NIL disputes.** The reference says NIL
    and ReFinED links. 330 of them link an entity named like the mention.
  - MAmmoTab25: **8,160 of 20,635 (40%) are NIL disputes.** GRASP links a cell the gold marks
    NIL.
  - The strict rule counts only 1,503 of these as policy (named like the cell). The rest are
    "ordinary" only because the rule cannot tell an unlinked cell from a wrong link.
  - MAmmoTab's documentation in our materials does not say whether NIL means "no KB entity" or
    "not hyperlinked in the source page". That is itself the unanswered governance question.
- **The same policy patterns recur across datasets:**
  - *event/edition granularity*: MAmmoTab 2,292 disagreements; WNED-WIKI 56; AIDA, whose own gold
    is inconsistent here (Phase 2: World Cup edition 8× vs series 3×);
  - *metonymy* (place ↔ team, institution ↔ place): MAmmoTab 313; CWEB 125; AIDA 28;
    WNED-WIKI 16;
  - *geographic granularity*: MAmmoTab 731; CWEB 78; WNED-WIKI 36; AIDA 18.
- **Contested references are measurable only on AIDA.** There, 151 of 899 (17%) of ReFinED's
  "errors" are cases where CleanCoNLL agrees with ReFinED, or where AIDA links the same entity for
  the same text elsewhere. Under CleanCoNLL the share is 11%.
- **Scope/counterexample is rarely the *primary* need (3–4% on strong linkers).** But 10–35% of
  disagreements sit in mixed opportunities, so most fixes must *stop* somewhere. MAmmoTab is
  highest: 35%; 2,912 correct cells share text and model label with an error.
- **Repetition is the precondition for any leverage.** WNED-WIKI's 16% (712 opportunities for 789
  errors) means almost every intervention there is one act per annotation.

---

## 4. Incremental effect of each intervention (task 4)

**Baselines.**
- **Direct correction (B):** the simulated reviewer judges the items picked by the label-free
  impact-aware selector; only those items change.
- **Stop-aware propagation (D1n):** B, plus nearest-seed propagation within a population that
  stops at confirmations (W1b).
- **Blanket (D0):** B plus same-text propagation with no stopping, shown for the damage D1n avoids.

All arms use 50 judgments, the full ReFinED test pools, and the mean of 10 trials. Net = repairs −
damage, scored against the dataset's reference.

### 4.1 Baselines and stop-aware propagation

| | B: net | D0 blanket: net (damage) | **D1n: net (damage)** | D1n net per judgment | Damage avoided by stopping (D0 → D1n) | Annotations changed by D1n |
|---|---|---|---|---|---|---|
| AIDA | 30 | 66 (38) | **85** (11) | 1.70 | 27 | 115 |
| AIDA → CleanCoNLL | 34 | 47 (54) | **80** (2) | 1.60 | 52 | 93 |
| WNED-CWEB | 45 | 256 (11) | **241** (0) | 4.82 | 11 (blanket nets 15 more) | 241 |
| WNED-WIKI | 39 | 15 (35) | **44** (8) | 0.88 | 27 | 77 |
| MAmmoTab25 (Phase 47, HarmonyGNN + R1; 1,846 judgments) | — | — | **+2,969** (85) | 1.61 | — | 3,185 |

- Stop-aware propagation multiplies direct correction by 1.1× (WNED-WIKI) to 5.4× (CWEB).
- It avoids 11–52 damaged links relative to blanket propagation under the same judgments.
- CWEB is the exception, as in W1b: its populations are homogeneous enough that blanket nets 15
  more, for 11 damaged links.
- Using confirmations as stopping evidence is what keeps it safe. That is an *automatic* use of
  ordinary judgments, not a separate human decision.
- On MAmmoTab, all 85 damaged cells were in heterogeneous populations, and homogeneous
  populations gave 2,040 repairs with 0 damage (`docs/final-corpus-evaluation.md`).

### 4.2 What each need contributes to the simulated repairs (D1n at 50 judgments)

| Share of D1n's repairs whose disagreement is… | AIDA | CleanCoNLL | CWEB | WNED-WIKI |
|---|---|---|---|---|
| policy / authority | **42%** (40 of 96) | 34% (28/82) | 9% (21/241) | 21% (11/52) |
| missing target (absent from all evidence) | 27% (26) | 30% (25) | 33% (79) | **54%** (28) |
| ordinary correction | 19% (18) | 21% (17) | **59%** (141) | 25% (13) |
| scope / counterexample | 7% (7) | 11% (9) | 0% | 0% |
| contested reference | 5% (5) | 4% (3) | — | — |

**How to read this.** The simulated reviewer already supplies any target and applies the
reference's policy, one judgment at a time. So:
- **Missing-target provision is not an extra intervention in this simulation; it is built in.**
  27–54% of what propagation achieves depends on a person (or a search tool) providing a target
  the linker never offered. A reviewer restricted to choosing among candidates would lose it.
- **Policy is already transmitted per item, within one text population.** 42% of AIDA's
  propagated repairs are NIL reversions or metonymy fixes copied to identical text. What a
  *policy decision* adds is reach *across* texts (§4.4).

### 4.3 Scope and exception decisions beyond stop-aware propagation

| Increment over D1n at 50 (net; damage change) | AIDA | CleanCoNLL | CWEB | WNED-WIKI | Human actions |
|---|---|---|---|---|---|
| + context scope as a cannot-link mask | −2 (−5 damage) | −6 (0) | 0 (0) | 0 (0) | 1 decision |
| + one sense per document (must-link) | +1 | +13 | +20 | 0 | 1 decision (or a default) |
| + generalise each correction to its convention, **no preview** | **−587** (707 damaged) | **−583** (668) | **−385** (488) | **−157** (171) | 51–82 |
| + generalise, **5-item preview** before authorising | +14.5 | +21.6 | +36.7 | +20.9 | +71 / +82 / +62 / +51 |

Source: `annotation_repair_feasibility/outputs/human_knowledge/convention_constraints.csv`,
boundary-linker_q order, 10 trials.

**Reading.**
- Explicit human scope adds −6 to +20 net, and the best of it ("one sense per document") is a
  *default*, not a reviewer insight.
- The LLM rule-inference arm (E) matched or beat the graph boundary in 16 of 17 cells, with 0
  damage on text (`research_decision.md`).
- Phase 2 found 1 affected-set (scope) error among 48 non-gold repairs.
- **Conclusion:** scope authoring is not where human value lies. Seeing the consequences of a
  generalisation *is* (row 3 vs row 4).

### 4.4 Policy and reference-authority decisions

**(a) A reference-authority decision changes what "repaired" means.** The D1n run that follows
one expert reference loses this much when scored against the other:

| | Following AIDA | Following CleanCoNLL |
|---|---|---|
| D1n net, scored against the reference followed | 85 | 80 |
| Same changes, scored against the other reference | 76 (−11%) | 68 (−15%) |
| Direct correction B, same comparison | 30 → 28 | 34 → 26 |

Under the two references, 257 test mentions (4.6%) have different labels. ReFinED agrees with
CleanCoNLL in 134 of them and with AIDA in 56 (Track A).

**An authority decision cannot be scored without an adjudicated truth.** Choosing the reference
you are scored against is trivially "100% correct". This is the central evidentiary limit of the
whole study.

**(b) A one-decision NIL policy: high reach, destructive without its inventory.**

*The rule* (AIDA's documented policy, made operational): "NIL means the entity had no article in
the annotators' KB". With no 2010 KB inventory available, the reference's own train+dev links
stand in for the inventory. A ReFinED link to an entity named like the mention that the reference
never links outside test reverts to NIL.

| | Reach | Fixed | Damaged | Net |
|---|---|---|---|---|
| Scored against AIDA | 1,774 | 350 | 1,287 | **−937** |
| Scored against CleanCoNLL | 1,774 | 288 | 1,350 | **−1,062** |
| On top of D1n at 50, increment (AIDA / CleanCoNLL) | | | | −957 / −1,077 |

**What this shows.**
- **A policy is only as good as its operationalisation.** The train inventory misses most real
  2010 entities.
- **A policy-level preview pays for itself immediately.** Five sampled consequences would show
  roughly one fix in five, and a 4-of-5 acceptance rule would reject it.
- **Track A's dataset-level CWEB policy shows the opposite case.** "Link names the linker left
  unlinked" was worth **+272 net (6 damaged) for 3 decisions over 2,099 mentions**; on WNED-WIKI
  +14 for 1. But that is a model–dataset mismatch (`aida_model` on web text), and a documented
  dataset property ("ZELDA has no NIL") would fix it with no human.
- **Context-level conventions mined on AIDA dev did not transfer** (−1 net for 9 decisions).

**(c) MAmmoTab25: KB drift explains only a minority of NIL disputes.**
- 355 of the 8,160 cells where GRASP links an entity the gold marks NIL point to a Wikidata item
  newer than every entity the gold uses (above Q112,072,677). 870 point to items above the gold's
  99th percentile.
- The rest of the NIL disputes need a policy decision: what NIL means. Some also need adjudication,
  because the gold is internally inconsistent:
  - **93 columns of three-letter cells** mix NIL and linked cells (662 cells; 421 NIL);
  - **26 year columns** do the same (678 cells; 346 NIL).
- These are inconsistency *indicators*: a column can legitimately mix entities with and without KB
  items.

### 4.5 Net improvement per human action

| Intervention | Actions | Net | Net per action | Damage | Evidence |
|---|---|---|---|---|---|
| Direct correction, 50 judgments | 50 | 30–45 | 0.6–0.9 | 0 | simulated |
| Stop-aware propagation, 50 judgments | 50 | 44–241 | 0.9–4.8 | 0–11 | simulated |
| + context scope / + document must-link | 1 | −6 … +20 | −6 … +20 | ≤ D1n | simulated |
| + generalisation with preview | 51–82 | +15 … +37 | **0.20–0.59** | ≤ D1n | simulated |
| Dataset-level policy (CWEB, documented) | 3 | +272 | 91 | 6 | rule from dev |
| NIL policy without inventory (AIDA) | 1 | −937 | −937 | 1,287 | rule from train+dev |
| Authority choice (AIDA ↔ CleanCoNLL) | 1 | undefined without adjudication | — | — | — |
| Missing target, per opportunity | 1 | mean 1.1 (WNED-WIKI) – 1.9 (MAmmoTab) errors per opportunity | ≈1–2 | — | counts |

**The pattern.**
- Per-item work is worth about 1–5 per action.
- Single policy decisions are worth −937 to +272. The sign depends entirely on whether the policy
  is right and operational, and that is decided by the human together with a consequence preview.

---

## 5. Which interventions are actually necessary (task 5)

| Need | Already handled by a stronger linker? | By documentation? | By a capable LLM? | What remains human |
|---|---|---|---|---|
| **Ordinary correction** | Largely. Prior → ReFinED fixes 1,874 of 2,217 AIDA errors (but adds 556); 1,205 of 2,415 on CWEB | n/a | Mostly (Phase 1: about 1 of 32 agent errors was reasoning) | Verification. Measured value comes from *selection*, not knowledge |
| **Scope / counterexample** | n/a | n/a | **Yes.** E inferred scopes and exceptions with 0 damage on text; oracle-seed boundary F1 0.93–1.0 | Confirmations as stopping evidence (automatic); a preview of any widening |
| **Policy / authority** | Partly. ReFinED learned AIDA's sports metonymy (210/227 team predictions match CleanCoNLL) but not the KB-snapshot NIL policy | **Application, yes**: an LLM given an explicit policy had 0 violations (Phase 2) | **Not the choice.** The agent treats conventions as facts and missed all 5 decisive cases in clarification mode (Phase 2) | **Choosing the policy or authority**, and supplying its operational inventory |
| **Missing target** | No | No | Possibly, with search. **Untested**: every agent here had a fixed candidate list | Supplying renames, local entities and season articles. Low reach |
| **Contested reference** | No, by definition | Sometimes (CleanCoNLL's paper states AIDA's NIL rule) | No: two LLMs disagreed on convention vs context in 10 cases (semantic inconsistency) | **Independent adjudication** |

**Conclusion.** The truly necessary human contributions are:
1. choosing among legitimate policies or authorities;
2. adjudicating contested references;
3. supplying targets no evidence contains (pending a search-agent test);
4. authorising any generalisation after seeing its consequences.

Scope drawing and ordinary correction are increasingly automatable. Their remaining human role is
verification, which selection makes efficient.

---

## 6. Consequence-preview break-even (task 6)

The preview increment in §4.3 costs extra actions. With the impact-aware selector, one more plain
judgment between 20 and 50 is worth 1.50 (AIDA), 1.43 (CleanCoNLL), 3.7 (CWEB) or 0.87 (WNED-WIKI)
net. A sampled preview is worth it only if checking one previewed consequence costs at most:

| | AIDA | CleanCoNLL | CWEB | WNED-WIKI |
|---|---|---|---|---|
| Break-even cost of one check, in plain judgments | **0.14** | **0.18** | **0.16** | **0.47** |

**What these numbers do and do not support.**
- **They are requirements, not savings.** No time was measured, so no claim of human time saved
  is made.
- The simulated checker is perfect; a real one would make errors.
- The planner's preview is different. It shows the exact computed partition (changed / retained /
  blocked / conflicting / unresolved), not sampled items. Its cost is inspection time per
  decision, and its benefit is the damage a wrong decision would do: 937–1,077 net for the NIL
  policy in §4.4(b); 157–587 for unpreviewed generalisation.
- **For decision-level previews the break-even is therefore loose.** A few minutes of inspection
  against hundreds of annotations. For item-level sampled checks it is tight (≤0.14–0.47 of a
  judgment).
- **What must be measured:** the time to inspect a planner preview, and the time to check one
  consequence in source context. Both against a plain judgment, with 2–3 people (Track A next
  step 3).

---

## 7. Authentic case-study examples (task 7)

Selected for showing why a **scope decision, exception, policy choice or consequence inspection**
matters.

**Selection caveats.**
- Examples are from **dev** where a split exists.
- MAmmoTab has no dev split; its examples come from the full SemTab set, so **exclude these
  tables from any later quantitative evaluation of the interface.**
- Counts are mentions or cells; labels are reference-relative.

| # | Example | Dataset | Size | What a human decides | Why visual consequence inspection helps |
|---|---|---|---|---|---|
| 1 | **OSCE**: AIDA NIL ×11; CleanCoNLL links 8 and leaves 3 NIL, in a document where it links the others; ReFinED links all 11 | AIDA dev | 11 mentions, 3 documents | Which authority governs; NIL policy | Preview shows exactly 3 **conflicting** occurrences when CleanCoNLL authority meets a "link what ReFinED links" policy (planner fixture, e2e-tested) |
| 2 | **Wall Street**: AIDA and CleanCoNLL flip between *NYSE* and *Wall Street*, in both directions, across articles | AIDA dev | 10 mentions, 4 documents | Authority with a document scope; a counterexample | The naive "same text, same target" rule changes 8; CleanCoNLL authority changes 2, to **different** targets; a counterexample stops 2 |
| 3 | **Korean baseball clubs**: AIDA NIL for 22 of 24; CleanCoNLL links all; renamed clubs (*Haitai* → *Kia Tigers*) | AIDA dev | 24 mentions, 8 clubs, 1 report | NIL policy plus **missing targets** | One policy decision versus 8 target supplies, shown side by side |
| 4 | **"Scottish" / national teams**: AIDA *Scotland*, CleanCoNLL *Scotland national football team* | AIDA | many surfaces (`Belgian`, `England`, `Japan`) | Which reference's metonymy convention | The convention spans surfaces; a per-surface view hides it |
| 5 | **CALIFORNIA in MLB standings**: both references *Angels*, ReFinED the state; in prose AIDA keeps the state | AIDA | 11 | A context **exception** (table vs prose) | Two subgroups of one text; the exception must stay visible |
| 6 | **"Labor" in Australian state election tables**: GRASP → national party (123/167); gold → the state branch per table (WA 55, Vic 43, Qld 39, SA 16, NT 12) | MAmmoTab | 167 cells, 10 tables | Granularity policy (party vs state branch) whose **target depends on the table** | A single label copy is wrong everywhere; a per-table partition with one target each is right |
| 7 | **"Liberal"**: Canada 134, Quebec 94, Australia (WA) 38, UK 25… GRASP says Canada in 184 | MAmmoTab | 322 cells, 14 tables | **Counterexamples / scope** | A blanket "Liberal → Quebec Liberal Party" fix repairs 54 and **damages 130** correct Canada cells; preview makes that visible |
| 8 | **Sport vs event edition**: "Athletics" (169 cells, 7 tables: gold NIL 94, edition articles such as *Athletics at the 2004 Summer Paralympics* 31, the sport 10; GRASP the sport 166); "Swimming" (55 cells, 5 tables) | MAmmoTab | 224 cells | Edition-granularity **policy**, plus a contested NIL | The same policy question as WNED-WIKI season articles (#11) and AIDA's inconsistent World Cup gold: a cross-dataset policy |
| 9 | **Three-letter country codes in results tables**: gold NIL for 418 cells in 5 tables where GRASP links the country. Anywhere in the gold, three-letter cells link to a country only 66 times | MAmmoTab | 418 cells, 5 tables | One NIL policy with large reach: accept the benchmark's apparent "codes are not linked" convention, or not | One decision, five tables, hundreds of cells; the preview shows that only GRASP disagrees, not the gold |
| 10 | **Mixed NIL columns**: 26 year columns (678 cells) and 93 columns of three-letter cells (662) mix NIL and linked gold in one column; overall 5,337 year-like cells, 760 NIL | MAmmoTab | 1,340 cells | "Are years / codes entities here?" Or is the gold inconsistent? (an indicator; adjudicate) | A column-level pattern, invisible in a ranked list of single errors |
| 11 | **"New Orleans" in a career-statistics table**: each row links a different season article (6 targets); ReFinED links the city | WNED-WIKI dev | 9 mentions, 1 article | Linking-style policy plus **missing targets** | Label copy cannot express it; the rule plus a title lookup can |
| 12 | **"English" in faculty bios**: reference *England*; ReFinED *English language* | CWEB | 15 errors, 11 documents (13 dev) | Repair the **benchmark**, not the model | One wrong reference pattern spread across documents |
| 13 | **"Alloa" on a football club's site**: reference the town; ReFinED the club | CWEB dev | 4 | Reference error | The sentence settles it at a glance: the cheap check §6 requires |
| 14 | **"C. Hooper" in a cricket scorecard**: ReFinED *Chip Hooper*; both references NIL | AIDA | 1 dev + 1 test | Nothing to govern: an **ordinary** model error | The control case: not every disagreement is governance |
| 15 | **Li-GRU → GRU, VOC vs VOC 2007**: variant-vs-parent and dataset-version conventions across tables | S2abEL | documented examples, not counted | Granularity policy | Conventions cross table and column boundaries |
| 16 | **DC-9-30**: identical cells linked to *DC-9* and to *DC-9-30* | BioDivTab | 1 family | Adjudicate the gold | No method or reviewer can be "right" against an inconsistent gold |
| 17 | **"rats", "mice", "expression"**: the reference uses two concepts of the same semantic type for the same string (rats: 21 disagreements in 8 abstracts, 17 agreements; expression: 55 in 30, with 72 the other way) | MedMentions dev | ~260 mentions | UMLS **granularity policy** (needs the licensed hierarchy) | The population is a near-even split; only a policy, not a correction, settles it |
| 18 | **"Arthur Wina"**: gold NIL; GRASP links Q115533539, newer than every gold entity | MAmmoTab | 2 cells (355 such cells overall) | KB-snapshot policy | Drift is explainable only with dated evidence |

**Strongest for a VisRevamp case study.**
- **#1, #2 and #6–#9.** They show a decision whose consequences are a *partition* of one
  population, with conflicts and collateral that a list of single corrections hides.
- **#6 and #7 are the clearest new evidence for scope plus preview.** They come from the
  strongest automatic linker here.
- **#9 and #10 show a policy question and its adjudication question side by side,** in one benchmark.

---

## 8. Feasibility matrix and decisions (task 8)

**Cross-dataset feasibility.** ●: supported by measurement; ◐: indicated or small; ○: absent or
unmeasurable; –: not evaluated (no data).

| | AIDA (+CleanCoNLL) | CWEB | WNED-WIKI | MAmmoTab25 | S2abEL | MedMentions | Tough Tables | BioDivTab |
|---|---|---|---|---|---|---|---|---|
| Strong linker evaluated | ● ReFinED | ● (wrong model variant) | ● | ● GRASP | ○ | ○ | – | – |
| Errors repeat (≥50% in repeated opportunities) | ● 56% | ● 53% | ○ 16% | ◐ 46% | ● 69%* | ● 58%* | – | – (augmentation copies) |
| Impact-aware selection beats baselines | ● (W1b) | ● | ◐ | ◐ (population ranking, Phase 47) | ● (weak) | – | – | – |
| Stop-aware propagation needed (mixed opportunities) | ● 17–23% | ◐ 10% | ◐ 14% | ● 35% | ● 27%* | ◐ 17%* | ● adversarial | ○ |
| Human scope beyond stopping helps | ○ (−6…+13) | ◐ (+20, a default) | ○ 0 | – | – | – | – | – |
| Policy / authority needed | ● 45% + NIL 62% | ◐ 13% | ◐ 21% | ● 24% + NIL 40% | ◐ outKB | ◐ (granularity, unmeasured) | ○ | ◐ (conventions, 1 family) |
| Contested reference measurable | ● two experts | ○ (automatic reference; indicators) | ○ | ◐ (mixed-column indicators) | ◐ | ◐ | ○ | ◐ (DC-9-30) |
| Missing target matters | ◐ 11% | ● 25% | ● 45% | ◐ ≤29% | ● 58%* | –* | – | – |
| Consequence preview needed | ● (lift −587; NIL policy −937) | ● (−385) | ● (−157) | ● (85 damage, all in heterogeneous populations) | ◐ | – | – | – |

\* Weak prior linker: inflated by linker weakness.

### Decisions per interaction

**1. Impact-aware selection: GO as the engine; not a primary contribution.**
- **For:** consistent across five references and two linkers without labelled data. It beats
  random by 3.5–10× in net per judgment and error × size by +14 to +56 (W1b). On MAmmoTab,
  population-level ranking gives 1.61 net per simulated judgment.
- **Against:**
  - it is expected-error-reduction active learning or ActiveClean-style prioritisation, and needs
    no visualisation to work;
  - its gain is in recurrent errors, so on WNED-WIKI it is small;
  - the frontier-probing story is a NO-GO (W1b: removing it changes nothing).
- **Keep it** as View 1's ranking, described as "expected impact", never as calibrated
  confidence.

**2. Scope and exception governance: NO-GO as a contribution; keep as safety constraints.**
- Human-authored scope adds −6 to +20 net over stop-aware propagation, which needs only ordinary
  confirmations.
- LLM rule inference matched the graph boundary.
- Scope errors are rare (1 in 48).
- **What survives** is constraint machinery, already in the planner and needing no further
  research claim:
  - surface-limited scopes;
  - visible exceptions;
  - counterexamples that stop spread;
  - justification for corpus scope.

**3. Policy and reference authority: GO, conditional; the primary contribution candidate.**
- **For:**
  - the largest residual class on the two strongest-evidence datasets: AIDA 45%, plus 17%
    contested; MAmmoTab 24% by the strict rule, 40% of disagreements being NIL disputes;
  - the same policy families recur across text and tables (edition granularity, metonymy,
    granularity, NIL);
  - a single decision reaches hundreds of annotations, in either direction (+272 / −937);
  - LLMs apply stated policies perfectly but do not choose them.
- **Against, and the conditions for a real GO:**
  - *(a)* Its value is reference-relative. No result here says a human chose *better*.
    **Independent two-reviewer adjudication** (κ reported) of AIDA–CleanCoNLL disputes and of
    MAmmoTab NIL disputes is required.
  - *(b)* Only AIDA has two references. Elsewhere "contested" rests on self-inconsistency
    indicators.
  - *(c)* Decisions are few per dataset. The VIS argument must be that *choosing* needs comparison
    across many contexts and references, not that it saves clicks.
  - *(d)* The semantic-inconsistency study found SQL + an LLM discover such patterns well. **The
    study must beat "LLM + table summary + the same preview".**

**4. Missing-target provision: PIVOT, a required feature rather than a contribution.**
- **For:** 11–45% of strong-linker residuals; 27–54% of simulated propagation value depends on
  it.
- **Against:**
  - low reach: about 1–2 errors per opportunity;
  - mostly singletons on WNED-WIKI;
  - a search-capable agent was never tested and may close much of it.
- **Keep** the planner's `missing` label (a target recorded without inventing an id) and add
  provenance. Test against a search agent before claiming anything.

**5. Consequence preview: GO, conditional on a timing study; co-primary with #3.**
- **For:** every generalisation or policy decision without it was destructive:
  - −157 to −587 for lifted conventions;
  - −937 for the NIL policy;
  - −26 for blanket propagation of agent seeds in the general-EL pilot;
  - with it, gains are positive.
- The planner's preview is exact, not sampled.
- **Condition:** measure inspection cost. Item checks must cost ≤0.14–0.47 of a judgment.
  Decision-level previews have a much looser bar, but it is still unmeasured.
- **No time savings may be claimed until then.**

**6. Petal-based repair applicability inspection: NO-GO as a boundary editor; PIVOT.**
- **As a tool to *author* boundaries inside a population: NO-GO.** Boundary probing changes
  nothing (W1b); HarmonyGNN had no effect on any dataset; scope authoring adds little (#2).
- **What is supported is narrower.** Several examples (#2, #6, #7, #8) are populations whose
  correct repair is a *multi-target partition*. MAmmoTab's action-space gap (one population, many
  corrections) is 2.5× its propagation-quality gap (`repair-ceiling-error-decomposition.md`).
- **Pivot:** petals as an *encoding of a decision's consequence partition* within one population.
  Each subgroup shows its outcome (changed / retained / blocked / conflicting / unresolved) and
  target.
- That is part of #5, not a separate contribution. It must be shown to beat a sorted table of the
  same partition.

---

## 9. Recommendation: what deserves to be the primary EuroVis contribution

**Primary:** *visual governance of annotation authority with exact consequence preview.* The
reviewer:
1. compares competing references, predictions and policies across a population in source context
   (View 2);
2. states an authority, NIL or explicit-label decision at an explicit scope with rationale
   (View 3);
3. sees the exact consequence partition, including conflicts and blocked changes, before anything
   is written;
4. commits a versioned, undoable decision.

Interactions #3 and #5 above become one contribution, built on the planner prototype.

**Supporting, not claimed as novel:**
- impact-aware selection, to decide what to look at;
- missing-target supply with provenance;
- stop-aware propagation as a safety default.

**Drop from the claims:**
- boundary teaching;
- HarmonyGNN as a contributor to accuracy (zero measured effect, in every study);
- petals as a boundary editor;
- any time-saving claim.

**What the evaluation must be:**
1. **Adjudication first.**
   - 60–100 AIDA–CleanCoNLL disputes and 60–100 MAmmoTab NIL disputes;
   - two reviewers, κ reported;
   - the queues and packets already exist (`annotation_repair_feasibility/outputs/adjudication/`,
     `semantic_inconsistency_feasibility/packets/`).

   If adjudicators mostly side with one reference, the authority question collapses into
   "use the better reference", and the contribution weakens to benchmark repair.
2. **A within-subjects study.** Conditions:
   - an LLM agent with the policy text;
   - an LLM + table summary + text preview;
   - the VisRevamp views.

   Tasks are authority and NIL decisions on the case-study populations (§7). Measure:
   - agreement with the adjudicated intent;
   - harmful decisions caught before commit;
   - time per decision.
3. **A timing probe:** preview inspection vs a plain judgment (§6).

**The honest risk.** If (1) shows the references are simply right or wrong, rather than
legitimately different, and (2) shows an LLM + text preview matches the views, then there is no
EuroVis contribution in this direction. The resource paper on AIDA gold quality recommended by the
semantic-inconsistency study becomes the better outlet.

---

## 10. Where independent human adjudication is necessary

| What | Size | Why it cannot be settled here |
|---|---|---|
| AIDA vs CleanCoNLL label differences | 257 test mentions (4.6%); 151 ReFinED "errors" contested | Two expert references; choosing one is the question |
| AIDA NIL disputes | 558 test (62% of ReFinED's disagreements) | Needs the 2010 KB inventory or a human judgment per entity |
| MAmmoTab NIL disputes and mixed NIL columns | 8,160 cells; 93 three-letter and 26 year columns mixing NIL and linked | NIL semantics undocumented in our materials; the gold may contradict itself |
| CWEB references | e.g. "English" → *England* (15), "Alloa" (4) | Automatic FACC1 gold: measured "damage" may be repair |
| MedMentions concept granularity | e.g. rats, mice, expression | Needs UMLS hierarchy and a domain expert |
| S2abEL variants and dataset versions | e.g. Li-GRU → GRU, pascal-voc vs pascal-voc-2007 (not counted); EL κ≈0.61 | Unstated convention |

---

## 11. Limitations

- **Simulated reviewer throughout.** It is perfect, instantaneous and follows one reference.
  Every "net" is an upper bound on what a person would achieve with that reference.
- **Heuristic need classes.**
  - They come from coarse ReFinED Wikidata classes and title nesting, spot-checked but not
    validated.
  - MAmmoTab's "missing target" uses only the Wikipedia prior.
  - MedMentions' classes are dominated by the weak linker.
- **ReFinED's `aida_model` was used on web and Wikipedia text**, inflating CWEB's link-scope
  policy class (Track A).
- **One NIL-policy operationalisation was tested.** A real KB inventory might make it positive.
  The point is that the decision is unsafe without one.
- **No strong linker for MedMentions, S2abEL, Tough Tables or BioDivTab.** Tough Tables and
  BioDivTab are structural assessments only.
- **Track A's preview break-even assumes perfect checks and ties its value to one selector.**
- **Example selection used reference labels.** The case-study items must not be reused as
  evaluation items.

## Reproduce

See [README.md](README.md). Outputs:
- `outputs/inventory.json`
- `outputs/opportunities.json` (and per-dataset parquet, git-ignored)
- `outputs/interventions.json`
- `outputs/interventions_runs.csv`
- `outputs/medmentions_build.json`
