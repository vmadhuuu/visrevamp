# Section 6.1: corrections to the current draft

The current draft is `section6_1_v4.tex` with `results_tables.tex` (session scratchpad, 2026-11-27). **Every number in
the draft's Table 1 reproduces exactly** when recomputed independently from the raw predictions, the benchmark labels and
the LLM-judge references (`backend/scripts/eurovis/final_eval/section61.py` → `results_6_1.json`). The problems are how
numbers are labelled and missing denominators, not wrong values. The replacement table is `table_6_1.tex` (every rate with
its k/n; also `table_6_1.md`).

## Corrections

1. **Changes versus entity links (the main inconsistency).** The draft says "proposing 44, 19, and 54 changes" (117 in
   all) and then "All 115 proposed entity links". Both are right, but they count different things: 117 changes = 115
   entity links + 2 no-link (NIL) changes, both in Reddit EL. Replace the grounding sentence with:
   > All 117 proposed changes cite source quotations that verify against the input; each of the 115 entity links also
   > names a candidate whose label appears in the recorded Wikidata facts (Reddit EL 42 of 42, Mewsli-9 19 of 19,
   > MAmmoTab 54 of 54). This check establishes that each proposal is traceable to evidence a reviewer can inspect, not
   > that it is correct.

   The new table splits Changed into *Ent.+NIL* (Reddit EL 42+2; nouns 39+2; Mewsli-9 19+0; MAmmoTab 54+0).
2. **"Coverage" had two meanings.** In the decisions it meant decided occurrences; elsewhere it meant how much of a
   population has a reference. Rename the decisions column **Decided** (set an entity, set no link, or keep), and report
   reference coverage separately. Add to the setup paragraph:
   > Benchmark labels exist for 53 of the 136 Reddit EL occurrences (the 2-of-3 annotator majority) and for every Mewsli-9
   > and MAmmoTab occurrence. LLM-judge references cover all 136 Reddit EL and 67 Mewsli-9 occurrences and a stratified
   > sample of 91 of the 257 MAmmoTab cells.
3. **Documents.** "136 occurrences from 121 Reddit comments" should read "**121 Reddit posts and comments**". The
   documents are both kinds. Mewsli-9 (65 articles) and MAmmoTab (60 tables) are correct.
4. **MAmmoTab LLM-judge numbers: weighted versus unweighted.** "weighted to the full collection, 72.2% of Convera's
   changes (39/54)" mixes the two. All 54 changes were judged, so 39/54 is an exact count, not a weighted estimate. Only
   accuracy, recall and harm involve the sampled kept cells. Replace with:
   > On MAmmoTab, all 54 of Convera's changes were judged and 39 yield the reference (72.2%). Weighted to the 257 cells by
   > inverse inclusion probability, accuracy is 87.5% for Convera and 77.9% for GRASP (on the 84 decidable sampled cells,
   > unweighted: 72.6%, 61/84, versus 44.0%, 37/84).
5. **Ambiguous "43 of them".** "only 7 of Convera's 54 changes match the benchmark, and two conventions account for 43 of
   them" reads as 43 of the 7. Replace with:
   > only 7 of Convera's 54 changes match the benchmark; 43 of the 54 changes come from two conventions, both differing
   > in granularity.
6. **Convention-relative harm was missing.** Benchmark harm was reported but convention-relative harm was not. The new
   table adds it:
   - Convera: Reddit EL 6.7% (4/60), nouns 6.9% (4/58), Mewsli-9 14.3% (5/35), MAmmoTab 7.7% (weighted; 15 harmful changes,
     14 of them J2 League season links and 1 Córdoba);
   - fixed target: nouns 17.2% (10/58), Mewsli-9 77.1% (27/35).

   Suggested sentence:
   > Against the LLM-judge references, Convera's changes make a correct annotation incorrect in 6.7% of cases on Reddit EL
   > (4/60) and 14.3% on Mewsli-9 (5/35), compared with 17.2% and 77.1% for the fixed-target baseline.
7. **Undecidable references.** "31 of them because the referent has no Wikidata item" is correct. Add the other 3:
   > and 3 because the sense is covered neither by the convention's concept nor by a specific entity (two gold medals,
   > one electrical power).
8. **Per-convention comparison denominator.** "more often on 13 conventions, less often on 10, and equally on 25" should
   say "**of the 48 conventions with benchmark labels**" (3 Reddit EL conventions have none).
9. **Kinds of reference: say it once, plainly.** Add to the setup:
   > We use three kinds of reference, never interchangeably: benchmark gold (the datasets' own labels, a post hoc
   > diagnostic that follows other labelling policies), LLM-judge references (one LLM annotator under our conventions,
   > unvalidated), and human references (the first author's, used only in Section 6.2's new populations). No human
   > reference exists for the 460 occurrences of this section.
10. **Section 6.2 label clash.** The retained limited-budget simulation calls ConVera's condition "S3", while the focused
    evaluation's S3 is propagation with verification. In the paper, label the simulation's conditions *Instance-only*,
    *Fixed-scope propagation* and *ConVera (frozen routing)* / *ConVera (EX-1, exploratory)*, and keep S1–S5 for the
    focused evaluation only. The simulation numbers in `section6_2.tex` (75.2 → 86.6; 86.0 with 213/558 = 38.2% harmful;
    precision 74.6% = 424/568; 87.1 for EX-1; from the existing annotations 71.4 and 74.5, with 320/1444 harmful)
    reproduce from `llm-judge/summary/oracle_*.json`.

## Unchanged (verified)

Coverage and withheld counts with reasons (Reddit EL 19/19/19; Mewsli-9 15/5/5; MAmmoTab 0/3/14), benchmark accuracy,
precision, recall and harm for every method and population, B1/B2 differences (45 of 129; 46 of 67), the fixed-target
contrast, the 0-of-33 B1 news changes, and every LLM-judge precision, recall and accuracy.
