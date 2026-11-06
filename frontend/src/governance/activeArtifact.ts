/**
 * Which consequence artifact the workspace is showing, decided in ONE place so View 4's field and
 * the bottom dock never show different results. Priority:
 * 1. refinement: a reviewer-drafted refinement with a complete preview (B), compared with the
 *    compiled baseline it was previewed on (A);
 * 2. draft: View 3's unsaved decision draft, or a convention being taught by examples (a draft
 *    preview: interpretation_state "draft"), compared with the saved plan;
 * 3. compiled: the compiled proposal of an interpretation (saved decisions + eligible proposals);
 * 4. saved: the saved decisions alone.
 * Every artifact names its version and authorization state; none is applied to annotations.
 */
import type { Governance } from "./context";
import type { RepairPlan } from "../types";

export type ArtifactKind = "refinement" | "compiled" | "draft" | "saved";

export type Artifact = {
  kind: ArtifactKind;
  /** Short name, as View 4's header and the dock both show it. */
  label: string;
  /** Exactly which versions produced it. */
  version: string;
  /** Who has authorized it; never "applied". */
  authorization: string;
  authorized: boolean;
  plan: RepairPlan | undefined;
};

type Inputs = Pick<Governance, "caseId" | "compiled" | "refinement" | "previewing" | "plan" | "savedPlan" | "decisions">;

export function savedArtifact(governance: Inputs): Artifact {
  const active = governance.decisions.filter((decision) => decision.status === "active");
  const versions = active.map((decision) => `${decision.id} v${decision.version}`).join(", ");
  return { kind: "saved", label: `Saved plan · ${active.length} ${active.length === 1 ? "decision" : "decisions"}`, plan: governance.savedPlan,
    version: versions || "no saved decision", authorization: "saved human decisions", authorized: true };
}

/** The shown artifact, and the baseline it is compared with (refinement and draft only). */
export function activeArtifacts(governance: Inputs): { primary: Artifact; baseline: Artifact | null } {
  const saved = savedArtifact(governance);
  const shown = governance.compiled?.case_id === governance.caseId ? governance.compiled : null;
  // A convention being taught by examples: a what-if of an unauthorized draft, never a compiled proposal.
  if (shown?.interpretation_state === "draft")
    return { primary: { kind: "draft", label: "Convention draft (from examples)", plan: shown.plan, version: "unsaved convention draft",
      authorization: "not authorized", authorized: false }, baseline: saved };
  const compiled = shown;
  const refinement = compiled && governance.refinement?.preview.complete && governance.refinement.challenge.interpretation_id === compiled.interpretation_id
    ? governance.refinement : null;
  const compiledArtifact = (plan: RepairPlan | undefined, interpretationVersion: number, compilationId: string): Artifact => ({
    kind: "compiled", label: "Compiled proposal", plan,
    version: `convention ${compiled!.convention_id} v${compiled!.convention_version} · interpretation v${interpretationVersion} · compilation ${compilationId}`,
    authorization: compiled!.interpretation_state === "approved" && !compiled!.stale.length
      ? "approved interpretation · proposals not saved"
      : `${compiled!.interpretation_state} interpretation${compiled!.stale.length ? " · stale" : ""} · proposals not saved`,
    authorized: compiled!.interpretation_state === "approved" && !compiled!.stale.length,
  });
  if (refinement) {
    const baseline = refinement.preview.baseline!;
    return {
      primary: { kind: "refinement", label: "Reviewer-drafted refinement", plan: refinement.preview.candidate_plan,
        version: `challenge ${refinement.challenge.id} on interpretation v${baseline.interpretation_version}`,
        authorization: "reviewer draft · not authorized", authorized: false },
      baseline: { ...compiledArtifact(refinement.preview.baseline_plan, baseline.interpretation_version, baseline.compilation_id), label: "Compiled baseline" },
    };
  }
  if (governance.previewing)
    return { primary: { kind: "draft", label: "Draft decision", plan: governance.plan, version: "unsaved draft", authorization: "not saved", authorized: false }, baseline: saved };
  if (compiled) return { primary: compiledArtifact(compiled.plan, compiled.interpretation_version, compiled.id), baseline: null };
  return { primary: saved, baseline: null };
}

/**
 * View 4's heading state for the shown artifact, never interchangeable with one another: current
 * annotations (nothing proposed), proposed repairs (a compiled proposal, under an authorized or a
 * not-yet-approved interpretation), a what-if preview (a draft or a refinement: not authorized), or
 * saved decisions. Nothing is ever "applied" in this prototype, so no state says so.
 */
export function artifactState(primary: Artifact, governance: Pick<Governance, "compiled" | "decisions">): { label: string; tone: "neutral" | "proposed" | "whatif" | "authorized"; help: string } {
  if (primary.kind === "refinement" || primary.kind === "draft")
    return { label: "What-if preview · not authorized", tone: "whatif", help: "A reviewer draft previewed by the planner. Nothing is saved or applied." };
  if (primary.kind === "compiled") {
    const compiled = governance.compiled!;
    return primary.authorized
      ? { label: `Proposed repairs · authorized interpretation v${compiled.interpretation_version}`, tone: "authorized",
          help: "Repairs the planner proposes under an approved interpretation. Proposals are not saved decisions and nothing is applied to annotations." }
      : { label: `Proposed repairs · interpretation v${compiled.interpretation_version} not approved`, tone: "proposed",
          help: "Repairs the planner proposes under an interpretation that is not (or no longer) approved. Nothing is applied." };
  }
  return governance.decisions.some((decision) => decision.status === "active")
    ? { label: "Saved decisions · not applied", tone: "neutral", help: "The plan of the saved human decisions. Saving never changes an annotation; applying repairs is not available." }
    : { label: "Exploring current annotations", tone: "neutral", help: "No decision or proposed repair yet: the field shows the current annotations in their contexts." };
}
