# Oracle-review simulation policy (6.2)

This policy was frozen in `protocol.json → oracle_simulation_6_2` before any inference. It describes an offline
simulation, **not a user study**: no person reviews anything during it, and no claim about human reviewers follows from it.

## Inputs and isolation

- **References.** Only the resolved references of the two independent human reviewers are used
  (`references/resolved/R1_text.json`). Without them the simulation writes `summary/oracle_status.json` = **BLOCKED**.
  Benchmark labels and model outputs are never substituted.
- **Pool.** The adjudicated text occurrences. Each convention is one review population, and it is the boundary of any
  propagation.
- **What the oracle answers.** It is queried on **one occurrence at a time** and returns:
  - the resolved reference (an entity QID, *no link*, or *undecidable*, which is applied as *withhold*);
  - the reviewers' recorded reason.

  Nothing else reads a reference. `Oracle.queried` must equal the set of reviewed occurrences, which is asserted.
- **Selection.** Each seed (1…25) gives one random permutation of the pool, and every condition uses the same
  permutation. This keeps the primary comparison matched in selection order and in the information each condition
  receives. Comparing review-selection strategies would be a separate experiment, and it is not run.
- **Budgets.** 0, 10, 20, 30, 40, 50 and 60 judgments over the pool. Any oracle query costs one judgment, whether it
  confirms, corrects, or verifies.
- **Initial state.**
  - Primary: B2's automatic result, the same for all conditions.
  - Secondary: S1 and S2 starting from B0.

## Conditions

| | On a queried occurrence |
|---|---|
| **S1 Instance-only** | The occurrence takes the oracle's answer. *Withhold* leaves it unchanged. |
| **S2 Fixed-scope propagation** | As S1. In addition, when the answer changes the occurrence from X to Y, every **unreviewed** occurrence of the same convention whose current annotation is X becomes Y. The rule is fixed and label-blind. |
| **S3 Convera-guided** | If the occurrence is already right, it is recorded as confirmed. Otherwise the system goes through the steps below. |
| **S3_no_reason** (ablation) | S3 with an empty reason, given only the expected outcome. It measures what the free-text reason adds. |

S3 handles an occurrence that is not already right as follows:

1. It records a **`wrong_target` challenge** through the real API, with the expected outcome (`set_entity` and the QID,
   `set_nil`, or `withhold`) and the oracle's reason.
2. It **diagnoses the challenge** with the system's own rules.
3. It calls **P3 only** when the routed first action is a semantic refinement. P3 answers are recorded by dependency
   key and replayed.
4. It **previews** the refinement over the whole convention.
5. It applies the **authorization policy** (below). On acceptance it authorizes and recompiles.
6. Otherwise it **falls back** to the one-occurrence correction: an exact decision on the queried occurrence.

Every attempt is kept in `raw/oracle_steps_<condition>.jsonl`: challenges, diagnoses, P3 answers, rejections and their
reasons, and verifications.

## Authorization policy (S3, predeclared)

A refinement is authorized only if **all** of the following hold:

- **(a)** Its expectation check on the challenged occurrence is *achieves*.
- **(b)** It changes no previously reviewed occurrence to anything other than that occurrence's known oracle answer.
- **(c)** If it changes unreviewed occurrences, the first **V = 2** of them in the seed's order are verified by oracle
  queries, which are **charged to the same budget** (verification stops when the budget is exhausted). Every verified
  occurrence must end at its oracle answer.

Everything else is rejected and recorded. Every judged occurrence ends at its oracle answer, including verified ones.
The policy never reads the reference of an occurrence it did not query.

## Metrics

- **Final annotation accuracy** at every budget. Denominator: the decidable references in the pool.
- **Area under the learning curve.** The trapezoid over the budgets, divided by the budget range.
- **Repair precision** of all changes at the largest budget.
- **Harmful propagated changes.** Occurrences correct before a propagation and wrong after it, excluding the queried
  occurrence. Reported as counts and percentages.
- **Refinement accounting:**
  - challenges, and their diagnosed sources;
  - challenges routed to P3, executable refinements, and refinements reaching unreviewed occurrences;
  - refinements rejected by clause (a), (b) or (c);
  - refinements authorized, and their beneficial and harmful extra changes;
  - challenges resolved by instance correction.
- **Uncertainty.** Paired per-seed differences, with a cluster bootstrap over conventions (2,000 resamples).

No composite score is defined.

## Fairness notes

- **Same information.** All conditions receive the same queried answers. S1 and S2 cannot use the free-text reason,
  while S3 passes it to P3. The S3_no_reason ablation measures that difference instead of assuming it away.
- **Hidden harm stays hidden.** A propagation can harm an occurrence the oracle never revealed. The harm is counted
  post hoc in the metrics; the policy never sees it.
- **Cost.** S3 calls the live model only for P3 answers, and for contextual answers that a refinement's recompile
  needs and that are not yet recorded. Each is asked once and recorded, so repeating a seed replays rather than
  resamples.
