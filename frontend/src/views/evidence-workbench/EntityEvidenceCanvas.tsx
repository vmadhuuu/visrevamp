import { useMemo } from "react";
import type { AnnotationCase, BoundaryHypothesis, LinkedCellContext } from "../../types";
import { partitionCandidates, type PartitionCandidate } from "./logic/entityPartition";
import { AiEvidenceDetective } from "./AiEvidenceDetective";
import "./EntityEvidenceCanvas.css";

type Props = {
  item: AnnotationCase;
  /** Key of the candidate inspected for "Use this entity". */
  inspectedId: string | null;
  highlightedCandidateIds?: string[];
  linkedCells?: LinkedCellContext;
  onInspect: (candidate: PartitionCandidate) => void;
  onSourceFocus: (indices: number[]) => void;
  /** Highlight from the workspace: View 2 cells and candidates here. */
  onEvidenceFocus: (indices: number[], candidateIds: string[]) => void;
  /** The Enquiry Lens' boundary hypothesis for this cell, when it has one. */
  onHypothesis?: (hypothesis: BoundaryHypothesis | null) => void;
};

/**
 * View 3's one evidence visualization: the Enquiry Lens forks the selected mention into its
 * competing interpretations, from the recorded checks at once and the AI's validated findings when
 * they arrive.
 */
export function EntityEvidenceCanvas({ item, inspectedId, highlightedCandidateIds = [], linkedCells, onInspect, onSourceFocus, onEvidenceFocus, onHypothesis }: Props) {
  const candidates = useMemo(() => partitionCandidates(item), [item]);
  return <div className="evidence-canvas" data-testid="candidate-partition">
    <div className="canvas-body">
      <AiEvidenceDetective item={item} candidates={candidates} inspectedId={inspectedId} linkedCells={linkedCells} onInspect={onInspect} onFocus={onEvidenceFocus} onHypothesis={onHypothesis}
        onSourceFocus={onSourceFocus} highlightedCandidateIds={highlightedCandidateIds} />
    </div>
  </div>;
}
