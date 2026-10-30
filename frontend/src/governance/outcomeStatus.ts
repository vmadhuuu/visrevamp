import { attention, direction } from "../styles/semanticColors";
import type { OutcomeStatus } from "../types";

/**
 * Planner outcome statuses. Colour follows the repair direction grammar (blue = change, green =
 * keep, grey = no decision) and is always paired with the word, never shown alone. Conflicts use
 * the attention amber because they need a human decision.
 */
export const OUTCOME: Record<OutcomeStatus, { label: string; color: string; help: string }> = {
  changed: { label: "Changed", color: direction.change.human, help: "The working annotation would be replaced." },
  retained: { label: "Retained", color: direction.keep.human, help: "The working annotation stays; nothing wanted to change it." },
  blocked: { label: "Blocked", color: direction.keep.line, help: "The working annotation stays because a decision that would change it was stopped." },
  conflicting: { label: "Conflict", color: attention, help: "Human decisions disagree here; nothing is chosen until one is revised." },
  unresolved: { label: "Unresolved", color: direction.neutral.human, help: "Deferred, missing from the KB, or without a usable label." },
};

export const OUTCOME_ORDER: OutcomeStatus[] = ["changed", "retained", "blocked", "conflicting", "unresolved"];
