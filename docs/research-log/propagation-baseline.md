# Propagation baseline

`hybrid_evidence_v1` is a versioned heuristic baseline, not an accuracy claim. Its configuration is
in `backend/app/propagation/config/hybrid_evidence_v1.yaml`.

Candidate retrieval is bounded by the current table/column and `MAX_PROPAGATION_CANDIDATES`.
Offline edges cover cell membership, normalized-value matches, candidate overlap, and CEA/CTA
support. Feature extraction adds sequence value similarity, Jaccard overlap of neighboring fields,
same-column structure, corrected-candidate overlap, and a coarse type compatibility check.

Positive weights are value/alias .24, row context .20, structure .14, candidate overlap .14,
KG/type .14, and prior repair .14. Unavailable positive groups are removed from the denominator;
they never become support. Conflicts subtract explicit penalties. Thresholds are recommended ≥
.78, review ≥ .45 or mixed evidence, and excluded below .45 or by a hard rule.

Hard exclusions protect active user exceptions and later accepted/corrected annotations. A
same-surface record with conflicting context remains visible as review/excluded. CEA corrections
can create a non-applying CTA review candidate when entity and column types conflict. CTA
corrections include the CTA itself for explicit approval and flag incompatible CEAs; they never
assign one entity to every cell.

Explanations are deterministic renderings of stored supporting, conflicting, and missing evidence
and score contributions. A replacement strategy need only implement candidate generation, feature
extraction, scoring, and categorization while preserving the preview contract and provenance
version fields.

Limitations: initial type mapping is intentionally coarse, row similarity is local categorical
Jaccard, cross-table retrieval is modeled but not enabled in the tiny fixture hot path, and
representative grouping is reason-based rather than a learned summarizer.

