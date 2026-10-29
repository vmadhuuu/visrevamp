import { api } from "./api";
import type { BoundaryInteractionEvent, BoundaryInteractionType } from "../types";

type InteractionContext = {
  regionId: string;
  boundaryId?: string;
  boundaryVersion?: number;
};

export function recordBoundaryInteraction(
  context: InteractionContext,
  eventType: BoundaryInteractionType,
  details: Partial<Omit<BoundaryInteractionEvent, "event_type" | "region_id" | "timestamp">> = {},
) {
  void api.recordBoundaryInteraction({
    event_type: eventType,
    region_id: context.regionId,
    boundary_id: context.boundaryId || null,
    boundary_version: context.boundaryVersion || null,
    actor: "boundary-editor-user",
    timestamp: new Date().toISOString(),
    metadata: {},
    ...details,
  }).catch(() => undefined);
}
