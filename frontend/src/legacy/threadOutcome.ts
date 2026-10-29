import { consequenceColor, direction, ink } from "../styles/semanticColors";

/** What applying the boundary does to an occurrence's link (from the backend projection). */
export type ThreadOutcome = "excluded" | "deferred" | "unauthorized" | "verified" | "changes";

/** Top → bottom from keep to change, matching the human-decision stage it follows. */
export const outcomeOrder: ThreadOutcome[] = ["excluded", "deferred", "unauthorized", "verified", "changes"];

// Outcomes follow the consequence colours: the link changes (repair blue), is confirmed as already
// correct (ink), is kept by an explicit exclusion (exclude red), deferred, or not decided yet.
export const outcomeMeta: Record<ThreadOutcome, { label: string; short: string; color: string }> = {
  excluded: { label: "Excluded · current link kept", short: "Excluded", color: consequenceColor.preserve },
  deferred: { label: "Deferred · no change", short: "Deferred", color: consequenceColor.defer },
  unauthorized: { label: "Not decided yet · no change", short: "Not decided yet", color: direction.neutral.line },
  verified: { label: "Already correct · no change", short: "Already correct", color: ink.secondary },
  changes: { label: "Link changes to the target", short: "Changes", color: consequenceColor.repair },
};
