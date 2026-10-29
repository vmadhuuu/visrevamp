import type { SemanticLandscapeCluster } from "../types";

export const readableNeighborhoodLabel = (value: string) => {
  const primary = value.split(" · ")[0]?.trim() || "Mixed context";
  return primary === "Sparse / unclear context"
    ? "Mixed / unclear context"
    : primary;
};

const titleCase = (value: string) =>
  value.replace(/\b\w/g, (character) => character.toLocaleUpperCase());

const disambiguatedNeighborhoodLabel = (
  cluster: SemanticLandscapeCluster,
  repeatedBase: boolean,
) => {
  const base = readableNeighborhoodLabel(cluster.label);
  if (!repeatedBase) return base;
  const terms = new Set(
    cluster.common_context_terms.map((term) => term.trim().toLocaleLowerCase()),
  );
  const has = (...values: string[]) => values.some((value) => terms.has(value));

  if (base === "Airports / transport") {
    if (has("australia")) return "Australian airports";
    if (has("italy", "france")) return "European transport";
    if (has("international", "international airport"))
      return "International airports";
  }
  if (base === "Government / politics") {
    if (has("conservative")) return "Conservative politics";
    if (has("liberal", "labor", "labour"))
      return "Liberal and labor politics";
  }
  if (base === "Sports / leagues") {
    if (has("men") && has("women")) return "Men’s and women’s sports";
    if (
      has("league") &&
      cluster.common_context_terms.some((term) => /^20\d{2}$/.test(term))
    )
      return "League seasons";
  }

  const qualifier = cluster.label.split(" · ")[1]?.trim();
  if (qualifier && !/^\d+$/.test(qualifier)) {
    const categoryParts = base.split(" / ");
    const category =
      categoryParts[categoryParts.length - 1]?.toLocaleLowerCase() ?? "context";
    return `${titleCase(qualifier)} ${category}`;
  }
  const distinctiveTerm = cluster.common_context_terms.find(
    (term) =>
      term.length > 2 &&
      !base.toLocaleLowerCase().includes(term.toLocaleLowerCase()) &&
      !/^20\d{2}$/.test(term),
  );
  return distinctiveTerm ? `${base} — ${titleCase(distinctiveTerm)}` : base;
};

/**
 * Dataset-agnostic display names for global or local semantic clusters. This never merges or
 * reassigns membership, and the final collision fallback guarantees one visible name per ID.
 */
export const buildNeighborhoodDisplayLabels = (
  clusters: SemanticLandscapeCluster[],
) => {
  const baseCounts = new Map<string, number>();
  for (const cluster of clusters) {
    const base = readableNeighborhoodLabel(cluster.label);
    baseCounts.set(base, (baseCounts.get(base) ?? 0) + 1);
  }
  const used = new Map<string, number>();
  return new Map(
    clusters.map((cluster) => {
      const base = readableNeighborhoodLabel(cluster.label);
      const candidate = disambiguatedNeighborhoodLabel(
        cluster,
        (baseCounts.get(base) ?? 0) > 1,
      );
      const occurrence = (used.get(candidate) ?? 0) + 1;
      used.set(candidate, occurrence);
      return [
        cluster.cluster_id,
        occurrence === 1 ? candidate : `${candidate} — context ${occurrence}`,
      ];
    }),
  );
};
