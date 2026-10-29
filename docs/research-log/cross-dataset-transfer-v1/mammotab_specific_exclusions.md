# MAmmoTab-specific observations excluded from general transfer claims

The following fields or observations may remain traceable in development artifacts but must not drive the general interface or prospective R2 target ranking:

- MAmmoTab25 validation/test split names, group IDs, component IDs, benchmark table IDs, and target IDs as learned categories.
- Official QIDs, original correctness, repair outcomes, error prevalence, the retrospective 116-case frontier, and membership in the 86-error/30-correct region.
- The learned risk score, oracle evaluation field, harmful-transfer count, repairable-error count, and any threshold selected from official outcomes.
- The MAmmo-specific quarantine label `person_role_or_profession_confusion`, validation error rates embedded in quarantine metadata, and any other mechanism tag inferred from MAmmo labels.
- GRASP identity, GRASP-specific NIL/error rates, or the assumption that another base annotator has GRASP’s failure distribution.
- MAmmo benchmark’s generic `colN` headers, Wikipedia-table provenance, or recurring mentions such as “Ford,” “Athletics,” “Liberal,” and numbered road surfaces as universal semantic-table patterns.
- Phase 3 Terra prompts, self-reported confidence, candidate-support behavior, or verifier agreement as calibrated safety estimates.
- Any shared correction inferred from a recurring MAmmo surface. Only the observable need to inspect or split contextual exceptions transfers.

Dataset-agnostic features may reuse the underlying form of evidence—surface shape, candidate count/rank/margin, context completeness/agreement, recurrence, and heterogeneity—provided they are recomputed label-blind on R2 and retain explicit missingness.
