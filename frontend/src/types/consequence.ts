/** Backend consequence projections (Consequence Preview Panel). */
export type EstimationBasis = "computed" | "estimated" | "unavailable";

export type ConsequenceMetric = {
  value: number | null;
  basis: EstimationBasis;
};

export type ConsequenceCoverage = {
  count: ConsequenceMetric;
  fraction: ConsequenceMetric;
};

export type ConsequenceSimilaritySpread = {
  minimum: ConsequenceMetric;
  median: ConsequenceMetric;
  maximum: ConsequenceMetric;
};

export type ConsequenceProjection = {
  would_change: ConsequenceMetric;
  exceptions: ConsequenceMetric;
  explicitly_deferred: ConsequenceMetric;
  unreviewed: ConsequenceMetric;
  unchanged: ConsequenceMetric;
  divergent_label: ConsequenceMetric;
  nil_mismatch: ConsequenceMetric;
  annotator_disagree: ConsequenceMetric;
  similarity_spread: ConsequenceSimilaritySpread;
  trusted_coverage_current: ConsequenceCoverage;
  trusted_coverage_projected: ConsequenceCoverage;
  trusted_coverage_corpus_current: ConsequenceCoverage;
  trusted_coverage_corpus_projected: ConsequenceCoverage;
  verification_calls: ConsequenceMetric;
  compute_cost: ConsequenceMetric;
  computation_cost_method: string;
  population: {
    count: ConsequenceMetric;
    definition: string;
  };
  would_change_annotation_ids: string[];
  unchanged_annotation_ids: string[];
  exception_annotation_ids: string[];
  explicitly_deferred_annotation_ids: string[];
  unreviewed_annotation_ids: string[];
  divergent_label_annotation_ids: string[];
  nil_mismatch_annotation_ids: string[];
  annotator_disagree_annotation_ids: string[];
};
