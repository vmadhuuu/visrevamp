import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { AnnotationCase, BoundaryCorrection, ConsequenceProjection } from "../../types";
import { ConsequenceDiffView } from "./ConsequenceDiffView";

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
