import type { BoundaryInference, BoundaryInferenceNode, BoundaryTeachingWitness } from "../../types";

/**
 * Contract validation, not a frontend classifier or parameter control: the proposal must come
 * from one of the backend's frozen live mechanisms — HarmonyGNN + R1 (the offline evaluation's
 * mechanism, the default) or the conservative clamped path it falls back to.
 */
export function isFrozenLiveInference(inference?: BoundaryInference | null) {
  const decision = inference?.parameters.decision;
  const variant = typeof decision === "object" && decision !== null && "variant" in decision ? decision.variant : undefined;
  return (inference?.model_version === "harmonygnn-r1-v1" && variant === "harmony_r1")
    || (inference?.model_version === "conservative-context-graph-v2" && variant === "support");
}

export const SPECTRUM_REGIONS = ["likely_exclude", "unresolved", "likely_include"] as const;
export const proposalLabel = (state: BoundaryInferenceNode["suggestion"]) => ({
  likely_exclude: "Likely exclude", unresolved: "Unresolved", likely_include: "Likely include",
})[state];

/** Display ordering only: the backend suggestion ALWAYS chooses the region. */
export function normalizedEvidenceBalance(node: BoundaryInferenceNode) {
  return node.evidence_mass > 0 ? Math.max(-1, Math.min(1, node.support_balance / node.evidence_mass)) : 0;
}

export function spectrumRegions(nodes: BoundaryInferenceNode[]) {
  return SPECTRUM_REGIONS.map(region => ({
    region,
    nodes: nodes.filter(node => node.suggestion === region).sort((a, b) =>
      normalizedEvidenceBalance(a) - normalizedEvidenceBalance(b)
      || (a.case_id < b.case_id ? -1 : a.case_id > b.case_id ? 1 : 0)),
  }));
}

const channelNames: Record<string, string> = {
  semantic: "semantic row context", schema: "schema context", candidate: "candidate/entity evidence",
  prediction: "prediction state", lexical: "mention text",
};

/** Relative channel ordering explains an existing path; it never determines a suggestion. */
export function witnessContext(witness: BoundaryTeachingWitness) {
  if (witness.path_case_ids.length === 1) return "This case is the fixed teaching example.";
  const leading = witness.leading_channels.map(key => channelNames[key] ?? key).join(" and ");
  const differences = ["candidate", "prediction"].filter(key => witness.first_hop_channels[key] === 0).map(key => channelNames[key]);
  const missing = ["candidate", "prediction"].filter(key => witness.first_hop_channels[key] === null).map(key => channelNames[key]);
  return `${leading ? `The connecting ${witness.path_case_ids.length > 2 ? "first path edge" : "edge"} aligns most in ${leading}.` : "Channel details are unavailable."}${differences.length ? ` Different context on that edge: ${differences.join(" and ")}.` : ""}${missing.length ? ` Unavailable here: ${missing.join(" and ")}.` : ""}`;
}
