import { describe, expect, it } from "vitest";
import type { SemanticLandscapeCluster } from "../types";
import { buildNeighborhoodDisplayLabels } from "./neighborhoodLabels";

const cluster = (
  clusterId: string,
  label: string,
  commonContextTerms: string[],
): SemanticLandscapeCluster => ({
  cluster_id: clusterId,
  label,
  center_x: 0.5,
  center_y: 0.5,
  annotation_count: 10,
  table_count: 2,
  common_context_terms: commonContextTerms,
});

describe("repair-context neighborhood display labels", () => {
  it("gives repeated corpus topics distinct understandable names without changing cluster identity", () => {
    const clusters = [
      cluster("airport-international", "Airports / transport", [
        "international",
        "international airport",
        "airport",
      ]),
      cluster("airport-europe", "Airports / transport · Italy", [
        "italy",
        "france",
      ]),
      cluster("airport-australia", "Airports / transport · Australia", [
        "airport",
        "australia",
      ]),
      cluster("politics-liberal", "Government / politics", [
        "liberal",
        "labor",
      ]),
      cluster(
        "politics-conservative",
        "Government / politics · Conservative",
        ["conservative", "party"],
      ),
      cluster("sports-categories", "Sports / leagues", ["men", "women"]),
      cluster("sports-seasons", "Sports / leagues · 2019", [
        "league",
        "2019",
        "2018",
      ]),
    ];

    const labels = buildNeighborhoodDisplayLabels(clusters);

    expect(Object.fromEntries(labels)).toEqual({
      "airport-international": "International airports",
      "airport-europe": "European transport",
      "airport-australia": "Australian airports",
      "politics-liberal": "Liberal and labor politics",
      "politics-conservative": "Conservative politics",
      "sports-categories": "Men’s and women’s sports",
      "sports-seasons": "League seasons",
    });
    expect(new Set(labels.values()).size).toBe(clusters.length);
  });

  it("enforces unique labels for arbitrary topic vocabularies from any dataset adapter", () => {
    const clusters = [
      cluster("media-news", "Publication / media", ["newspaper", "daily"]),
      cluster("media-music", "Publication / media", ["album", "music"]),
      cluster("taxonomy-plants", "Species / taxonomy", ["orchid", "plant"]),
      cluster("taxonomy-animals", "Species / taxonomy", ["mammal", "animal"]),
      cluster("unresolved-a", "Other context", []),
      cluster("unresolved-b", "Other context", []),
    ];

    const labels = buildNeighborhoodDisplayLabels(clusters);

    expect(labels.get("media-news")).toBe("Publication / media — Newspaper");
    expect(labels.get("media-music")).toBe("Publication / media — Album");
    expect(labels.get("taxonomy-plants")).toBe(
      "Species / taxonomy — Orchid",
    );
    expect(labels.get("taxonomy-animals")).toBe(
      "Species / taxonomy — Mammal",
    );
    expect(labels.get("unresolved-a")).not.toBe(labels.get("unresolved-b"));
    expect(new Set(labels.values()).size).toBe(clusters.length);
  });
});
