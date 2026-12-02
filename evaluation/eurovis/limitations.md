# Limitations and implications

## What this evaluation cannot establish

- **Human value.** No user study was run. Nothing here measures review speed, cognitive load, usability,
  trust, or whether reviewers would reach better annotations with VisRevamp than without it.
  - The case studies are researcher-driven walkthroughs on recorded data.
  - The counterexamples in 6.2 were chosen and justified by the authors' AI assistant, acting for the authors
    under a predeclared rule. They are not participant behaviour, and the authors must confirm each written reason
    before the paper cites it.
- **Correctness under the convention.** Where the convention differs from the benchmark's annotation policy (all
  Reddit cases), agreement with the benchmark is not correctness. The independent adjudication packets in
  `adjudication/` are prepared but not filled in. Every claim of the form "the proposal is right" waits on them.
- **Generality of P3.** There are few scenarios, and each population is small (9–60 occurrences). A refinement that
  reaches no further occurrence behaves as an exact exception on that population. That is reported as such, not as
  generalization.
- **Restricted datasets.** AIDA and MSNBC are restricted by licence, and Mewsli-9 by an undeclared policy. They
  received no contextual inference or AI refinement, so the A-vs-B comparison covers only Reddit EL and MAmmoTab.
- **One reading per case.** P1 was sampled once and frozen. Its run-to-run variance was not measured; only P2's was.
  The results are conditional on these readings.
- **Linking with given spans.** Reddit spans are the union of annotator spans. The populations are therefore
  conditioned on an annotator having judged the span an entity mention, and a span-alignment defect is known for
  "he".
- **No corpus application.** The system plans, previews and authorizes; it never writes repaired labels back into a
  dataset. "Repairs" means planned repairs of an authorized proposal.
- **"Stays unlinked" is not executable as unlinking.** A contextual "does not apply" withholds the convention: the
  current link is kept. When a convention asks that an existing link be removed, the planner does not propose that
  removal.

- **The A condition was degenerate as specified.** P1 turned every frozen convention into a contextual target, so the
  deterministic pipeline abstained everywhere. A-named was added before any gold was read and is listed as an
  amendment in `protocol.json`. It exists only for noun conventions.
- **The table policy assumption failed.** MAmmoTab's ground truth uses finer-grained entities (seasons, a state party
  branch, *Kingdom of* the Netherlands) than the frozen table convention asked for. The predeclared table precision
  (2 of 8) mostly measures this mismatch.
- **Some P3 paths are not reachable from the interface.** Five of the six 6.2 challenges were `wrong_target`. The
  harness reached P3 for them through the API, but View 4 offers only a per-occurrence entity choice for that kind.

## What the evaluation establishes

- **The pipeline is deterministic given its recordings.** It is auditable per occurrence: every plan replays byte for
  byte. It stays grounded: every proposal cites a verified quotation and a Wikidata item that passes its obligations.
- **It fails safe on missing evidence.** Missing KG facts, an unrecorded answer, or a changed semantic dependency
  produce no proposals rather than guessed ones.
- **Contextual inference makes context-dependent conventions executable.** It is conservative: 53 of 315 occurrences
  abstain for lack of a verified candidate.
- **The A/B partition is exact.** It separates repair changes from scope-only changes, and an authorized recompile
  equals its preview.

## What remains uncertain

- **Whether contextual inference produces *correct* repairs under a user's convention.** Benchmark agreement is low
  for B. It is partly a policy artefact, which only the pending adjudication can settle.
- **Whether P3 generalizes.** No held-out refinement reached a second occurrence.
- **Whether any of this helps people.**

## Implications for visualization and HCI readers

1. **Make the system's reading of intent visible, and contestable apart from its outcomes.** The worst error found here
   came from intent recovery rewriting the convention ("the object of affection"), not from the per-occurrence model.
   The interface showed the principle but did not flag it as departing from the reviewer's words. Visual steering of
   outcomes cannot fix an error in the reading those outcomes come from.
2. **"Does not apply" and "remove the link" are different actions.** A withhold-only planner silently keeps links the
   reviewer's convention rejects. Consequence views should show what is *kept* as prominently as what changes.
3. **Exact consequence previews expose overreach that confidence scores would hide.** The partition and View 4 made it
   immediately visible that the offered "reusable" rule reached one mention (a wording match), while broader conditions
   reached unrelated ones. The case for visual consequence steering rests on this kind of inspectability. We have not
   measured whether reviewers act on it.
4. **Benchmark gold is a weak proxy for user-specified conventions.** Evaluations of convention-driven repair need
   convention-relative adjudication, and both sources of disagreement (policy vs error) should be reported.
5. **Model variance is a design material.** Pinning, keyed replay and added-requirement re-checks make A/B comparisons
   attributable. Any interaction that changes a dependency key (adding accepted examples, replacing a requirement)
   reintroduces variance. The interface should say so whenever it happens.
