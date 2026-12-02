import { createContext, useContext } from "react";
import type { AnnotationCase, Challenge, ChallengeOption, Compilation, Convention, ConventionDraft, Example, InterpretationBody, ProposedAction, WhatIf } from "../types";
import type { DecisionAction } from "./decisionForm";
import type { ReferenceGovernance } from "./useReferenceGovernance";

export type Governance = ReferenceGovernance & {
  /** The planner occurrence of the case selected in the workspace, if it is one. */
  selectedOccurrenceId: string | null;
  selectOccurrence: (occurrenceId: string) => void;
  /** The context grouping shared by Views 1, 2 and 4 (`document` or `feature:<name>`). */
  groupingKey: string;
  setGroupingKey: (key: string) => void;
  /** The decision action chosen in View 3's menu; null until the reviewer picks one. */
  action: DecisionAction | null;
  setAction: (action: DecisionAction | null) => void;
  /** True while View 3's form holds typed text that is not saved (previewed or not). */
  formDirty: boolean;
  setFormDirty: (dirty: boolean) => void;
  /** Occurrences emphasised across views (e.g. a problem pattern chosen in View 1). */
  highlight: { label: string; ids: string[] } | null;
  setHighlight: (highlight: { label: string; ids: string[] } | null) => void;
  /**
   * A request from another view (View 4's feedback actions) to bring a view to an occurrence:
   * "evidence" asks View 2 to show its source context, "decision" asks View 3 to show its decision
   * card. Only navigation: no view decides, previews or saves on a request.
   */
  focusRequest: FocusRequest | null;
  requestFocus: (target: FocusRequest["target"], occurrenceId: string) => void;
  /** The occurrence View 3's draft was authored on (set by View 3 while a draft exists). */
  draftAnchor: string | null;
  setDraftAnchor: (occurrenceId: string | null) => void;
  /**
   * EXPERIMENTAL (decision-sensitive verification): an answer chosen in View 4, as an edit of View
   * 3's draft that View 3's own form expresses (exceptions or a scope choice). Only View 3 applies
   * it, to its form, which is then re-previewed like any edit; nothing is saved.
   */
  amendRequest: AmendRequest | null;
  requestAmend: (amendment: DraftAmendment, anchor: string) => void;
  /**
   * The compiled proposal View 4 shows (consequence state): published by View 3 when an
   * interpretation's compilation loads or is compiled. Null in exploration state.
   */
  compiled: Compilation | null;
  setCompiled: (compiled: Compilation | null) => void;
  /** A reviewer-drafted refinement from a View 4 challenge, with its non-destructive preview. */
  refinement: Refinement | null;
  setRefinement: (refinement: Refinement | null) => void;
  /**
   * The draft convention whose preview View 4 shows (published by View 3's builder with that preview): exactly
   * what View 4 may offer to adopt, so a challenge can begin from the preview. Null when no draft is shown.
   */
  draftSource: DraftSource | null;
  setDraftSource: (source: DraftSource | null) => void;
};

/** A previewed draft convention, as it would be authorized: the text, its reading and its examples. */
export type DraftSource = {
  /** The preview (compilation id) this is the source of; adopting is offered only while it is the one shown. */
  previewId: string;
  convention: ConventionDraft;
  body: InterpretationBody;
  examples: Example[];
  suggestionId: string | null;
  /** View 3's own follow-up once the draft is authorized elsewhere (closes the builder, shows the convention). */
  onAdopted: (convention: Convention) => void;
};

/**
 * A challenge's proposed refinement and what it would change. Drafted by a reviewer in View 4;
 * `review` hands it to View 3, where only an explicit authorization makes it active.
 */
export type Refinement = { challenge: Challenge; option: ChallengeOption; action: ProposedAction; preview: WhatIf; review: boolean };

export type FocusRequest = { target: "evidence" | "decision"; occurrenceId: string; nonce: number };
export type DraftAmendment =
  | { kind: "exceptions"; add: string[] }
  | { kind: "scope"; scope: "annotation" | "document" | "group" | "corpus"; grouping_key?: string; needs_justification?: boolean };
export type AmendRequest = { amendment: DraftAmendment; anchor: string; nonce: number };

export const GovernanceContext = createContext<Governance | null>(null);

/** Reference governance when the workspace shows a bridged planner region, otherwise null. */
export const useGovernance = () => useContext(GovernanceContext);

/** The planner case a workspace region was bridged from, if any (backend region_bridge.py). */
export const referencePlanCaseOf = (metadata: Record<string, unknown> | undefined) =>
  typeof metadata?.reference_plan_case === "string" ? metadata.reference_plan_case : null;

export const occurrenceIdOf = (item: AnnotationCase | null | undefined) =>
  typeof item?.dataset_metadata?.occurrence_id === "string" ? item.dataset_metadata.occurrence_id : null;
