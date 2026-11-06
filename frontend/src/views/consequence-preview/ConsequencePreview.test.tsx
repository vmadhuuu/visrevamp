import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { AnnotationCase, BoundaryCorrection, ConsequenceProjection } from "../../types";
import { ConsequenceDiffView } from "./ConsequencePreview";
import { impactSegments, percent } from "./previewModel";

describe("ConsequenceDiffView", () => {
  const item = {
    annotation_id: "case:1",
    dataset_id: "example",
    table_id: "example:table-a",
    row_index: 2,
    column_index: 1,
    surface_value: "Actinobacteria",
    current_predicted_entity: { entity_id: "Q10876", uri: "Q10876", label: "Bacteria", kg_source: "Wikidata" },
    candidate_entities: [],
    row_context: { values: ["Bifidobacteriales", "Actinobacteria"] },
    column_context: { header: "phylum" },
    table_context: { headers: ["order", "phylum"] },
    risk_signals: {}, related_case_ids: [], region_ids: [], review_status: "flagged", dataset_metadata: {},
  } satisfies AnnotationCase;
  const correction = {
    target_case_id: item.annotation_id, task_type: "CEA", surface_value: item.surface_value,
    decision: "replace", current_entity: item.current_predicted_entity,
    proposed_entity: { uri: "Q130914", label: "Actinobacteria" }, selection_source: "search",
  } satisfies BoundaryCorrection;

  describe("source-backed consequence comparison", () => {
    it("labels hypothetical proposals and links a genuine header and before/after URI to the selected case", () => {
      const onCaseSelect = vi.fn();
      const projection = {
        would_change_annotation_ids: [item.annotation_id],
        unchanged_annotation_ids: [], exception_annotation_ids: [],
        explicitly_deferred_annotation_ids: [], unreviewed_annotation_ids: [],
      } as unknown as ConsequenceProjection;
      render(<ConsequenceDiffView cases={[item]} correction={correction} projection={projection} hypothetical selectedCaseId={null} onCaseSelect={onCaseSelect} />);
      expect(screen.getByText(/If machine proposals were approved/)).toBeInTheDocument();
      expect(screen.getByText("phylum")).toBeInTheDocument();
      expect(screen.getByText("order: Bifidobacteriales")).toBeInTheDocument();
      expect(screen.getByTitle("order: Bifidobacteriales · phylum: Actinobacteria")).toBeInTheDocument();
      expect(screen.getByText(/Bacteria · Q10876/)).toBeInTheDocument();
      expect(screen.getByText(/Actinobacteria · Q130914/)).toBeInTheDocument();
      fireEvent.click(screen.getByRole("button", { name: /phylum · Actinobacteria/ }));
      expect(onCaseSelect).toHaveBeenCalledWith(item.annotation_id);
    });
  });
});

describe("impactSegments", () => {
  const projection = (ids: Partial<Record<"would_change" | "unchanged" | "exception" | "explicitly_deferred" | "unreviewed", string[]>>, population = 10) => ({
    would_change_annotation_ids: ids.would_change ?? [],
    unchanged_annotation_ids: ids.unchanged ?? [],
    exception_annotation_ids: ids.exception ?? [],
    explicitly_deferred_annotation_ids: ids.explicitly_deferred ?? [],
    unreviewed_annotation_ids: ids.unreviewed ?? [],
    population: { count: { value: population, basis: "computed" }, definition: "test population" },
  }) as unknown as ConsequenceProjection;

  describe("repair impact segments", () => {
    it("partitions the backend population into five outcomes with the population as denominator", () => {
      const result = impactSegments(projection({ would_change: ["a", "b"], unchanged: ["c"], exception: ["d"], explicitly_deferred: ["e"], unreviewed: ["f", "g", "h", "i", "j"] }), false);
      expect(result.segments.map((segment) => [segment.key, segment.ids.length])).toEqual([
        ["change", 2], ["already", 1], ["protected", 1], ["deferred", 1], ["unresolved", 5],
      ]);
      expect(result.total).toBe(10);
      expect(result.overlaps).toBe(0);
    });

    it("never double-counts a cell reported in two outcomes", () => {
      const result = impactSegments(projection({ would_change: ["a"], exception: ["a", "b"], unreviewed: ["c"] }, 3), true);
      expect(result.segments.find((segment) => segment.key === "protected")!.ids).toEqual(["b"]);
      expect(result.covered).toBe(3);
      expect(result.overlaps).toBe(1);
      expect(result.segments.slice(-1)[0]!.label).toMatch(/Not proposed/);
    });

    it("formats small shares visibly", () => {
      expect(percent(1, 400)).toBe("<1%");
      expect(percent(0, 400)).toBe("0%");
      expect(percent(50, 200)).toBe("25%");
    });
  });
});
