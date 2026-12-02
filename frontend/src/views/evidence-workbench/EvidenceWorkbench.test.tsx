import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within, waitFor, cleanup } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { useEffect, useState } from "react";
import { api } from "../../services/api";
import { mockPlannerApi, plans, renderGoverned, convention as conventionFixture, savedDecision, selectedCaseFor } from "../../test/referencePlanFixtures";
import { boundaryDevelopmentRegion as developmentRegion } from "../../test/developmentFixture";
import { useGovernance, GovernanceContext, type Governance, type Refinement } from "../../governance/context";
import { EvidenceWorkbench, AnnotationIntent, RefinementReview, AuthorityDecisionPanel, EntityDiagnosisView, AiEvidenceDetective } from "./EvidenceWorkbench";
import biodivtab from "../../../../backend/app/reference_planner/fixtures/biodivtab-actinobacteria.json";
import england from "../../../../backend/app/reference_planner/fixtures/england.json";
import { GovernanceProvider } from "../../governance/GovernanceContext";
import { currentLabel } from "../../governance/model";
import { referencePlanApi } from "../../services/referencePlanApi";
import recorded from "../../test/compilationFixture.json";
import type { AnnotationCase, Compilation, Interpretation, PlanCase, RepairPlan, ScopeReport, ScopeSuggestion, WhatIfDiff, EvidenceQuestion, EvidenceQuestionResponse, LensWorkspace, LinkedCellContext, RuntimeCandidate } from "../../types";
import losAngeles from "../../../../backend/app/reference_planner/fixtures/mammotab-los-angeles.json";
import { partitionCandidates, candidateGroups, dimensionContribution, partitionDimensions, buildEntityEvidence, evidenceQuestionRequest, baselineWorkspace, withRecordedChecks } from "./evidenceModel";

describe("EvidenceWorkbench.governance", () => {
  afterEach(() => vi.restoreAllMocks());

  const props = { correction: null, readOnly: false, onCorrection: vi.fn() };

  function RequestDecisionFocus() {
    const governance = useGovernance();
    return <button type="button" onClick={() => governance?.requestFocus("decision", "aida:1008:0")}>refine this mention</button>;
  }

  describe("View 3 workflows", () => {
    it("is unchanged for ordinary regions: no tabs, entity correction only", () => {
      vi.spyOn(api, "evidenceQuestions").mockReturnValue(new Promise(() => undefined));
      render(<QueryClientProvider client={new QueryClient()}><EvidenceWorkbench item={developmentRegion.cases[0]} {...props} /></QueryClientProvider>);
      expect(screen.queryByRole("tablist")).toBeNull();
      expect(screen.getByRole("button", { name: "Keep current" })).toBeEnabled();
    });

    it("offers convention and one-mention choices; the decision card opens on request; no legacy entity correction", async () => {
      vi.spyOn(api, "evidenceQuestions").mockReturnValue(new Promise(() => undefined));
      mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview);
      const item = { ...developmentRegion.cases[0], dataset_metadata: { occurrence_id: "aida:1008:0", working_annotation_label: "Working (AIDA)" } };
      renderGoverned(<><EvidenceWorkbench item={item} {...props} /><RequestDecisionFocus /></>, "wall-street", "aida:1008:0");
      expect(await screen.findByTestId("intent-choice-convention")).toHaveAttribute("aria-selected", "true");
      expect(screen.getByTestId("intent-choice-one-mention")).toHaveAttribute("aria-selected", "false");
      expect(screen.queryByTestId("authority-decision-panel")).toBeNull();
      await userEvent.click(screen.getByRole("button", { name: "refine this mention" }));
      expect(await screen.findByTestId("authority-decision-panel")).toBeInTheDocument();
      expect(screen.getByTestId("entity-diagnosis-panel")).toHaveFocus();
      await userEvent.click(screen.getByTestId("intent-choice-one-mention"));
      expect(await screen.findByTestId("authority-decision-panel")).toBeInTheDocument();
      await userEvent.click(screen.getByTestId("intent-choice-convention"));
      expect(screen.queryByTestId("authority-decision-panel")).toBeNull();
      await userEvent.click(screen.getByTestId("intent-choice-one-mention"));
      // The legacy entity correction (machine boundary) is not offered in a governed region.
      expect(screen.queryByTestId("open-entity-correction")).toBeNull();
      expect(screen.queryByTestId("entity-diagnosis")).toBeNull();
      expect(props.onCorrection).not.toHaveBeenCalled();
    });
  });
});

/**
 * View 3 A · Teach by examples, on a real table (BioDivTab cells) and a real text (AIDA "England").
 * The suggestion and the draft preview are the backend's own output for the recorded BioDivTab
 * examples (src/test/compilationFixture.json, "taught"); the agent is never called.
 */
describe("ExampleBuilder", () => {
  afterEach(() => vi.restoreAllMocks());

  const taught = recorded.taught;
  const scopeOf = (planCase: PlanCase): ScopeReport => ({ conditions: [], exceptions: [], in_scope: planCase.occurrences.map((o) => o.id), indeterminate: [], occurrences: planCase.occurrences.length, examples: [], agreement: {} });

  /** Publishes what View 4 would show, so the test can see the what-if the builder hands over. */
  function Shown() {
    const governance = useGovernance() as Governance;
    return <output data-testid="shown-artifact">{governance.compiled ? `${governance.compiled.interpretation_state}:${governance.compiled.id}` : "none"}</output>;
  }

  function renderBuilder(planCase: PlanCase, { available = false, highlight = null as Governance["highlight"] } = {}) {
    const saved = { case_id: planCase.id, decisions: {}, warnings: [], fingerprint: "x", committed: false,
      counts: { changed: 0, retained: planCase.occurrences.length, blocked: 0, conflicting: 0, unresolved: 0 },
      outcomes: planCase.occurrences.map((o) => ({ occurrence_id: o.id, status: "retained", current: currentLabel(planCase, o), proposed: currentLabel(planCase, o),
        reason: "", decided_by: [], conflicting: [], blocked: [], dispute: {} })) } as unknown as RepairPlan;
    const authorized = conventionFixture({ id: "conv_taught", case_id: planCase.id, statement: "taught", version: 2, status: "authorized", state: "authorized" });
    const api = {
      case: vi.spyOn(referencePlanApi, "case").mockResolvedValue(planCase),
      decisions: vi.spyOn(referencePlanApi, "decisions").mockResolvedValue([]),
      preview: vi.spyOn(referencePlanApi, "preview").mockResolvedValue(saved),
      conventions: vi.spyOn(referencePlanApi, "conventions").mockResolvedValue([]),
      status: vi.spyOn(referencePlanApi, "compilerStatus").mockResolvedValue(available
        ? { available: true, reason: "", model: "test-model" } : { available: false, reason: "No compiler model is configured.", model: null }),
      interpretations: vi.spyOn(referencePlanApi, "interpretations").mockResolvedValue([]),
      latest: vi.spyOn(referencePlanApi, "latestCompilation").mockResolvedValue(null),
      scope: vi.spyOn(referencePlanApi, "exampleScope").mockResolvedValue(scopeOf(planCase)),
      suggest: vi.spyOn(referencePlanApi, "suggestScope").mockResolvedValue(taught.suggestion as unknown as ScopeSuggestion),
      agent: vi.spyOn(referencePlanApi, "suggestConvention"),
      previewDraft: vi.spyOn(referencePlanApi, "previewDraft").mockResolvedValue(taught.preview as unknown as Compilation),
      authorize: vi.spyOn(referencePlanApi, "authorizeDraft").mockResolvedValue({ convention: authorized, interpretation: {} as Interpretation }),
      createDecision: vi.spyOn(referencePlanApi, "createDecision"),
      authorizedConvention: authorized,
    };
    const occurrence = planCase.occurrences[0];
    const tree = (
      <GovernanceProvider caseId={planCase.id} onSelectOccurrence={vi.fn()}
        selectedCase={{ annotation_id: `reference-plan:${occurrence.id}`, dataset_metadata: { occurrence_id: occurrence.id } } as unknown as AnnotationCase}>
        <AnnotationIntent />
        <Shown />
        {highlight && <Setter highlight={highlight} />}
      </GovernanceProvider>
    );
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        {tree}
      </QueryClientProvider>,
    );
    return api;
  }

  /** Sets a cross-view selection (as View 1 or View 4 would) once governance is available. */
  function Setter({ highlight }: { highlight: NonNullable<Governance["highlight"]> }) {
    return <GovernanceContext.Consumer>{(g) => { if (g && !g.highlight) queueMicrotask(() => g.setHighlight(highlight)); return null; }}</GovernanceContext.Consumer>;
  }

  const row = (id: string) => screen.getAllByTestId("example-row").find((item) => item.getAttribute("data-occurrence") === id)!;
  /** The composer is View 3 A's default; the occurrence list opens on demand. */
  const open = async () => { const composer = await screen.findByTestId("example-builder"); await userEvent.click(within(composer).getByTestId("browse-examples")); return composer; };
  const details = async () => { if (!screen.queryByTestId("edit-details")) await userEvent.click(screen.getByTestId("write-details")); };
  /** "Adopt this convention" (authorize its text) opens only once there is a preview. */
  const review = async () => { if (!screen.getByTestId("example-authorize").hasAttribute("open")) await userEvent.click(within(screen.getByTestId("example-authorize")).getByText("Adopt this convention")); };

  describe("View 3 A · the intent composer (Teach by examples)", () => {
    it("on real table cells: shows each cell in its row with provenance, marks examples, and suggests the separating column", async () => {
      const planCase = biodivtab as unknown as PlanCase;
      const api = renderBuilder(planCase);
      await open();
      const [applies1, applies2, notApplies, unsure] = taught.examples;
      // The cell, its header, its row neighbours and its table provenance.
      const cell = row(applies1.occurrence_id);
      expect(cell).toHaveTextContent("phylum:");
      expect(cell).toHaveTextContent("Actinobacteria");
      expect(cell).toHaveTextContent(/table [0-9a-f]{8} · row \d+ · original table/);
      await userEvent.click(within(cell).getByTestId("judge-applies"));
      await userEvent.click(within(row(applies2.occurrence_id)).getByTestId("judge-applies"));
      await userEvent.click(within(row(notApplies.occurrence_id)).getByTestId("judge-does_not_apply"));
      await userEvent.click(within(row(unsure.occurrence_id)).getByTestId("judge-unsure"));
      expect(screen.getByTestId("example-counts")).toHaveTextContent("2 applies · 1 does not apply · 1 unsure");
      // Marked examples stay visible, traceable and removable as compact chips.
      expect(screen.getAllByTestId("example-chip").map((chip) => [chip.getAttribute("data-occurrence"), chip.getAttribute("data-judgment")]))
        .toEqual(taught.examples.map((e) => [e.occurrence_id, e.judgment]));
      // The scope endpoint is asked with the examples and their provenance.
      await waitFor(() => expect(api.scope).toHaveBeenLastCalledWith(planCase.id, expect.objectContaining({
        examples: taught.examples.map(({ occurrence_id, judgment, origin }) => ({ occurrence_id, judgment, origin })) })));
      await userEvent.click(screen.getByTestId("suggest-scope"));
      await waitFor(() => expect(api.suggest).toHaveBeenCalled());
      expect(screen.getByTestId("edit-details")).toBeInTheDocument(); // a suggestion opens the details it filled
      const when = await screen.findByTestId("when-0");
      expect(within(when).getByLabelText("Field")).toHaveValue("feature:column_header");
      expect(within(when).getByLabelText("Values")).toHaveValue("phylum");
      expect(screen.getByTestId("suggestion-note")).toHaveTextContent("Every “applies” example has");
      expect(screen.getByTestId("interpretation-summary")).toHaveTextContent("column_header is one of “phylum”");
      expect(api.createDecision).not.toHaveBeenCalled();
    });

    it("without an agent, says so and the reviewer authors WHEN / THEN by hand; preview is non-destructive and shown as a what-if; authorizing is explicit", async () => {
      const planCase = biodivtab as unknown as PlanCase;
      const api = renderBuilder(planCase);
      await open();
      await userEvent.click(within(row(taught.examples[0].occurrence_id)).getByTestId("judge-applies"));
      expect(await screen.findByTestId("agent-unavailable")).toHaveTextContent("AI interpretation is not configured here");
      expect(screen.getByTestId("agent-unavailable")).toHaveAttribute("title", "No compiler model is configured.");
      expect(screen.queryByTestId("intent-steps")).toBeNull();
      await userEvent.type(screen.getByLabelText("Annotation intent"), "A taxon name links to the taxon of its column's rank");
      expect(screen.getByTestId("interpret-with-ai")).toBeDisabled();
      expect(screen.queryByTestId("preview-example-convention")).toBeNull(); // no preview before there is something to preview
      await details();
      // WHEN: column header is phylum, by hand.
      await userEvent.click(screen.getByTestId("add-when"));
      const when = screen.getByTestId("when-0");
      await userEvent.selectOptions(within(when).getByLabelText("Field"), "feature:column_header");
      await userEvent.selectOptions(within(when).getByLabelText("Add a value"), "phylum");
      // THEN: the taxon name (P225 from the cell's text) at the rank its column names (P105 mapped).
      await userEvent.type(screen.getByLabelText("Target description"), "the taxon of the rank its column names");
      const name = screen.getByTestId("then-constraint-0");
      await userEvent.type(within(name).getByLabelText("Wikidata properties"), "P225");
      await userEvent.click(screen.getByTestId("add-constraint"));
      const rank = screen.getByTestId("then-constraint-1");
      await userEvent.type(within(rank).getByLabelText("Wikidata properties"), "P105");
      await userEvent.selectOptions(within(rank).getByLabelText("Value from"), "field_map");
      await userEvent.selectOptions(within(rank).getByLabelText("Value field"), "feature:column_header");
      await userEvent.click(within(rank).getByTestId("fill-map"));
      const maps = within(rank).getAllByTestId("map-row");
      const phylum = maps.find((m) => (within(m).getByLabelText("When the field is") as HTMLInputElement).value === "phylum")!;
      await userEvent.type(within(phylum).getByLabelText("Mapped entity id"), "Q38348");
      await userEvent.type(within(phylum).getByLabelText("Mapped entity label"), "phylum");
      for (const other of maps.filter((m) => m !== phylum)) await userEvent.click(within(other).getByLabelText("Remove mapping"));
      expect(screen.queryByTestId("example-blocked")).toBeNull();
      // Authorizing needs a current preview and a reason: there is nothing to adopt before a preview.
      expect(screen.queryByTestId("authorize-example-convention")).toBeNull();
      await userEvent.click(screen.getByTestId("preview-example-convention"));
      await waitFor(() => expect(api.previewDraft).toHaveBeenCalled());
      const sent = api.previewDraft.mock.calls[0][1];
      expect(sent.body.applies_when).toEqual([{ field: "feature", key: "column_header", op: "in", values: ["phylum"], clause: "column_header is one of “phylum”", origin: "" }]);
      expect(sent.body.target.constraints.map((c) => [c.properties, c.compare, c.value.source, c.value.parse])).toEqual([[["P225"], "text", "field", "text"], [["P105"], "entity", "field", "entity"]]);
      expect(sent.convention.applies_when).toContain(sent.body.applies_when[0].clause);
      expect(await screen.findByTestId("example-preview")).toHaveAttribute("data-current", "true");
      expect(screen.getByTestId("example-agreement")).toHaveTextContent("2 agree · 1 disagree");
      expect(screen.getByTestId("shown-artifact")).toHaveTextContent("draft:preview_fixture"); // View 4 shows it as a what-if
      await review();
      expect(screen.getByTestId("authorize-example-convention")).toBeDisabled(); // no reason yet
      // An edit after the preview makes it outdated: authorize waits for a new preview.
      await userEvent.type(screen.getByLabelText("Abstain when"), "no single taxon has the name");
      expect(screen.getByTestId("example-preview-outdated")).toBeInTheDocument();
      await userEvent.type(screen.getByLabelText("Authorization reason"), "the rank comes from the column");
      expect(screen.getByTestId("authorize-example-convention")).toBeDisabled();
      await userEvent.click(screen.getByTestId("preview-example-convention"));
      await waitFor(() => expect(screen.getByTestId("authorize-example-convention")).toBeEnabled());
      api.conventions.mockResolvedValue([api.authorizedConvention]); // the backend now lists it as authorized
      await userEvent.click(screen.getByTestId("authorize-example-convention"));
      await waitFor(() => expect(api.authorize).toHaveBeenCalled());
      const authorized = api.authorize.mock.calls[0][1];
      expect(authorized.reason).toBe("the rank comes from the column");
      expect(authorized.examples).toEqual([{ occurrence_id: taught.examples[0].occurrence_id, judgment: "applies", origin: "View 3 list" }]);
      expect(authorized.suggestion_id).toBeNull(); // nothing claims to be the agent's
      // The authorized convention becomes the adopted one; its reading (next step: approve it) shows below its text.
      const adopted = await screen.findByTestId("convention-conv_taught");
      expect(within(adopted).getByTestId("interpretation-conv_taught")).toBeInTheDocument();
      expect(screen.getByTestId("shown-artifact")).toHaveTextContent("none"); // the what-if is withdrawn
      expect(screen.queryByTestId("example-builder")).toBeNull();
      await userEvent.click(screen.getByTestId("new-convention"));
      expect(screen.getByLabelText("Annotation intent")).toHaveValue(""); // the composer is ready for the next convention
      expect(api.createDecision).not.toHaveBeenCalled();
    });

    it("a reading whose Wikidata relation does not hold says so in one sentence, offers Revise, and keeps the detail under Details", async () => {
      const planCase = biodivtab as unknown as PlanCase;
      const api = renderBuilder(planCase, { available: true });
      const body = taught.body as unknown as Interpretation["body"];
      const unsupported = [{ element: "target.constraints[0]", message: "No currency in Wikidata is linked to Federal Reserve System by “issued by”.",
        detail: "no currency (Q8142) has P2378 = Federal Reserve System (Q53536); in Wikidata, currency items are linked to Federal Reserve System by P562 (central bank/issuer)" }];
      api.agent.mockResolvedValue({ suggestion_id: "sug_x", body, proposed_by: { kind: "agent", model: "test-model", prompt_version: "v", relations_checked: true, unsupported } });
      await screen.findByTestId("example-builder");
      await userEvent.type(screen.getByLabelText("Annotation intent"), "money links to the US dollar, the currency the Federal Reserve issues");
      await waitFor(() => expect(screen.getByTestId("interpret-with-ai")).toBeEnabled());
      await userEvent.click(screen.getByTestId("interpret-with-ai"));
      const note = await screen.findByTestId("reading-ungrounded");
      expect(note).toHaveTextContent("This reading would repair nothing: No currency in Wikidata is linked to Federal Reserve System by “issued by”.");
      expect(within(note).getByText(/P562 \(central bank\/issuer\)/).closest("details")).not.toHaveAttribute("open"); // ids only under Details
      await userEvent.click(within(note).getByTestId("revise-interpretation"));
      expect(screen.getByLabelText("Annotation intent")).toHaveFocus();
      expect(screen.getByTestId("suggestion-note")).toHaveTextContent("Say more concretely which entity you mean");
    });

    it("Interpret with AI: one explicit request; the answer is summarized as WHEN / THEN, editable, and only a proposal (nothing approved)", async () => {
      const planCase = biodivtab as unknown as PlanCase;
      const api = renderBuilder(planCase, { available: true });
      const body = taught.body as unknown as Interpretation["body"];
      api.agent.mockResolvedValue({ suggestion_id: "sug_live", body, proposed_by: { kind: "agent", model: "test-model", prompt_version: "convention-compiler-v2" } });
      const approve = vi.spyOn(referencePlanApi, "approveInterpretation");
      await screen.findByTestId("example-builder");
      // A quick example: the occurrence selected in Views 1, 2 or 4, marked without opening the list.
      await userEvent.click(await screen.findByTestId("mark-selected-applies"));
      expect(screen.getByTestId("example-chip")).toHaveAttribute("data-judgment", "applies");
      await userEvent.type(screen.getByLabelText("Annotation intent"), "A taxon name links to the taxon of its column's rank");
      await waitFor(() => expect(screen.getByTestId("interpret-with-ai")).toBeEnabled());
      expect(api.agent).not.toHaveBeenCalled(); // never automatic
      await userEvent.click(screen.getByTestId("interpret-with-ai"));
      await waitFor(() => expect(api.agent).toHaveBeenCalledTimes(1));
      expect(api.agent.mock.calls[0][1].examples).toEqual([{ occurrence_id: planCase.occurrences[0].id, judgment: "applies", origin: "View 3 list" }]);
      const summary = await screen.findByTestId("interpretation-summary");
      expect(summary).toHaveTextContent("column_header is one of “phylum”, “class”");
      // The summary is plain: the Wikidata check is behind Details; an inference is flagged in one line.
      expect(summary).not.toHaveTextContent("P225");
      expect(within(summary).getByTestId("reading-assumption-note")).toHaveTextContent("It assumes one thing your text does not say");
      expect(screen.queryByTestId("suggestion-note")).toBeNull();
      expect(screen.getByTestId("proposed-reading")).toHaveTextContent("Proposed reading");
      expect(screen.queryByTestId("edit-details")).toBeNull(); // the editors stay behind "Edit"
      await userEvent.click(screen.getByTestId("preview-example-convention"));
      await screen.findByTestId("example-preview");
      await review();
      await userEvent.type(screen.getByLabelText("Authorization reason"), "as I meant it");
      await waitFor(() => expect(screen.getByTestId("authorize-example-convention")).toBeEnabled());
      await userEvent.click(screen.getByTestId("authorize-example-convention"));
      await waitFor(() => expect(api.authorize).toHaveBeenCalled());
      expect(api.authorize.mock.calls[0][1].suggestion_id).toBe("sug_live"); // the server decides whether it is still the agent's
      expect(approve).not.toHaveBeenCalled();
    });

    it("Interpret with AI recovers the intent: one line, coverage folded away, a question only where the AI's reading departs from the words, the words pre-selected", async () => {
      const planCase = england as unknown as PlanCase;
      const api = renderBuilder(planCase, { available: true });
      const ids = planCase.occurrences.map((o) => o.id);
      const req = (origin: string, text: string, clause = "", authority: "human" | "agent" | "approved" = "agent") => ({ text, kind: "target" as const, clause, origin, authority });
      const kinds = [
        { id: "k1", name: "“England” in match reports", description: "the side playing", occurrence_ids: ids.slice(0, 3), treatment: "Link to the national team of the report's sport.",
          basis: "stated" as const, clause: "national team", literal_treatment: "", quote: "England beat", quote_occurrence_id: ids[0],
          requirement: req("intent:stated:k1", "Usage “England” in match reports: the national team.", "national team"), literal_requirement: null,
          fidelity: { verdict: "consistent" as const, reviewer_words: "", explanation: "" }, approval_requirement: null },
        // Decision 320: the fidelity check found this usage redefines the target; it is withheld until approved.
        { id: "k2", name: "“England” as a place", description: "the country", occurrence_ids: ids.slice(3, 5), treatment: "Link to the country.",
          basis: "inferred" as const, clause: "", literal_treatment: "", quote: "in England", quote_occurrence_id: ids[3],
          requirement: req("intent:inferred:k2", "Usage “England” as a place: the country."), literal_requirement: null,
          fidelity: { verdict: "redefines_target" as const, reviewer_words: "always the national team", explanation: "Your words always link the national team." },
          approval_requirement: req("intent:approved:k2", "Usage “England” as a place: the country.", "", "approved") },
        { id: "k3", name: "“England” in a team name", description: "part of a name", occurrence_ids: ids.slice(5, 6), treatment: "Link to the named team.",
          basis: "conflict" as const, clause: "always the national team", literal_treatment: "Link to the national team.", quote: "England A", quote_occurrence_id: ids[5],
          requirement: req("intent:conflict:k3", "Usage “England” in a team name: the named team."),
          literal_requirement: req("intent:literal:k3", "Usage “England” in a team name: the national team.", "always the national team", "human"), fidelity: null, approval_requirement: null },
      ];
      const principle = req("intent:principle", "The reviewer's intent: Link “England” to what it refers to in each report.");
      // As the server applies it: the conflict on the reviewer's words, the flagged usage withheld.
      const body = { summary: "s", applies_when: [{ field: "surface", key: null, op: "in", values: ["England"], clause: "" }], outside_scope: [], exceptions: [],
        target: { description: "the England meant", entity: null, instance_of: [], constraints: [], contextual: true, clause: "" }, abstain_when: "", assumptions: [],
        semantic_requirements: [principle, kinds[0].requirement, kinds[2].literal_requirement!] } as unknown as Interpretation["body"];
      api.agent.mockResolvedValue({ suggestion_id: "sug_i", body, proposed_by: { kind: "agent", model: "test-model", prompt_version: "v+intent-v2" },
        intent: { principle: "Link “England” to what it refers to in each report.", kinds, principle_requirement: principle, read: ids.length, total: ids.length,
          unassigned: ids.slice(6), model: "test-model", prompt_version: "intent-map-v3", cached: false, principle_fidelity: { verdict: "consistent", reviewer_words: "", explanation: "" },
          replaced: {}, fidelity_checked: true } });
      await screen.findByTestId("example-builder");
      await userEvent.type(screen.getByLabelText("Annotation intent"), "England is always the national team");
      await waitFor(() => expect(screen.getByTestId("interpret-with-ai")).toBeEnabled());
      await userEvent.click(screen.getByTestId("interpret-with-ai"));
      const summary = await screen.findByTestId("intent-summary");
      // One line of intent, one line of coverage; the usages are folded away; two questions (the conflict and the
      // departure the check found), each with the reviewer's words pre-selected and the reason shown.
      expect(within(summary).getByTestId("intent-principle")).toHaveTextContent("Link “England” to what it refers to in each report.");
      expect(within(summary).getByTestId("intent-coverage")).toHaveTextContent(`Sorts 6 of ${ids.length} mentions into 3 usages · 2 filled in from your intent`);
      expect(within(summary).getByTestId("intent-usages").closest("details")).not.toHaveAttribute("open");
      expect(summary).toHaveAttribute("data-questions", "2");
      expect(within(summary).getByTestId("intent-choice-k3-words")).toBeChecked();
      expect(within(summary).getByTestId("intent-choice-k2-words")).toBeChecked();
      expect(within(summary).getByTestId("intent-why-k2")).toHaveTextContent("Your words always link the national team.");
      expect(within(summary).getByTestId("intent-question-k2")).toHaveTextContent("As you wrote: “always the national team”");
      // The reading does not repeat what the summary says.
      expect(screen.getByTestId("interpretation-summary")).not.toHaveTextContent("Usage “England”");
      // A usage highlights its mentions in Views 1, 2 and 4.
      await userEvent.click(within(within(summary).getByTestId("intent-usage-k2")).getByText("“England” as a place"));
      // Approving the AI's reading is explicit, and changes exactly that requirement in what is previewed.
      await userEvent.click(within(summary).getByTestId("intent-choice-k2-intent"));
      await userEvent.click(within(summary).getByTestId("intent-choice-k3-intent"));
      expect(within(summary).getByTestId("intent-choice-k3-intent")).toBeChecked();
      await userEvent.click(screen.getByTestId("preview-example-convention"));
      await waitFor(() => expect(api.previewDraft).toHaveBeenCalled());
      const calls = api.previewDraft.mock.calls;
      const sent = (calls[calls.length - 1][1].body.semantic_requirements ?? []) as Array<{ origin?: string; authority?: string }>;
      expect(sent.map((r) => r.origin)).toEqual(["intent:principle", "intent:stated:k1", "intent:approved:k2", "intent:conflict:k3"]);
      expect(sent.slice(2).map((r) => r.authority)).toEqual(["approved", "approved"]);
    });

    it("on real text: shows the mention in its passage and imports the selection made in Views 1 or 4", async () => {
      const planCase = england as unknown as PlanCase;
      const ids = planCase.occurrences.slice(2, 5).map((o) => o.id);
      renderBuilder(planCase, { highlight: { label: "selected in View 4", ids } });
      await open();
      const first = row(planCase.occurrences[0].id);
      expect(first.querySelector("mark")).toHaveTextContent(planCase.occurrences[0].surface);
      expect(first).toHaveTextContent(planCase.occurrences[0].document_title.slice(0, 20));
      await waitFor(() => expect(screen.getByTestId("import-selection")).toHaveTextContent("Use selection (3)"));
      await userEvent.click(screen.getByTestId("import-selection"));
      expect(screen.getAllByTestId("example-row").map((r) => r.getAttribute("data-occurrence"))).toEqual(ids);
      await userEvent.click(within(screen.getByTestId("bulk-marks")).getByTestId("bulk-does_not_apply"));
      expect(screen.getAllByTestId("example-row").map((r) => r.getAttribute("data-judgment"))).toEqual(["does_not_apply", "does_not_apply", "does_not_apply"]);
      expect(screen.getAllByTestId("example-row")[0]).toHaveTextContent("marked from View 4 selection: selected in View 4");
    });
  });
});

/**
 * View 3 A: an authorized convention's structured interpretation, its approval, and Compile & verify.
 * The interpretations and compilations are the backend's own output for reviewer-authored test
 * interpretations over recorded Wikidata answers (src/test/compilationFixture.json): a table slice
 * (MAmmoTab "Los Angeles") and a text slice (AIDA "England").
 */
describe("InterpretationPanel", () => {
  afterEach(() => vi.restoreAllMocks());

  const slices = {
    table: { planCase: losAngeles as unknown as PlanCase, ...recorded.table },
    text: { planCase: england as unknown as PlanCase, ...recorded.text },
  };
  type Slice = keyof typeof slices;

  function renderIntent(slice: Slice, { interpretations = [] as Interpretation[], available = true, latest = null as Compilation | null } = {}) {
    const { planCase, interpretation, compilation, convention } = slices[slice];
    const authorized = conventionFixture({ id: interpretation.convention_id, case_id: planCase.id, ...convention, version: 2, status: "authorized", state: "authorized" });
    const saved = { case_id: planCase.id, decisions: {}, warnings: [], fingerprint: "x", committed: false,
      counts: { changed: 0, retained: planCase.occurrences.length, blocked: 0, conflicting: 0, unresolved: 0 },
      outcomes: planCase.occurrences.map((o) => ({ occurrence_id: o.id, status: "retained", current: currentLabel(planCase, o), proposed: currentLabel(planCase, o),
        reason: "", decided_by: [], conflicting: [], blocked: [], dispute: {} })) } as unknown as RepairPlan;
    const api = {
      case: vi.spyOn(referencePlanApi, "case").mockResolvedValue(planCase),
      decisions: vi.spyOn(referencePlanApi, "decisions").mockResolvedValue([]),
      preview: vi.spyOn(referencePlanApi, "preview").mockResolvedValue(saved),
      conventions: vi.spyOn(referencePlanApi, "conventions").mockResolvedValue([authorized]),
      status: vi.spyOn(referencePlanApi, "compilerStatus").mockResolvedValue(available
        ? { available: true, reason: "", model: "test-model" } : { available: false, reason: "No compiler model is configured.", model: null }),
      interpretations: vi.spyOn(referencePlanApi, "interpretations").mockResolvedValue(interpretations),
      latest: vi.spyOn(referencePlanApi, "latestCompilation").mockResolvedValue(latest),
      propose: vi.spyOn(referencePlanApi, "proposeInterpretation").mockResolvedValue(interpretation as unknown as Interpretation),
      approve: vi.spyOn(referencePlanApi, "approveInterpretation").mockResolvedValue({ ...(interpretation as unknown as Interpretation), version: 2, status: "approved", state: "approved" }),
      compile: vi.spyOn(referencePlanApi, "compile").mockResolvedValue(compilation as unknown as Compilation),
      createDecision: vi.spyOn(referencePlanApi, "createDecision"),
    };
    const occurrence = planCase.occurrences[0];
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <GovernanceProvider caseId={planCase.id} onSelectOccurrence={vi.fn()}
          selectedCase={{ annotation_id: `reference-plan:${occurrence.id}`, dataset_metadata: { occurrence_id: occurrence.id } } as unknown as AnnotationCase}>
          <AnnotationIntent />
        </GovernanceProvider>
      </QueryClientProvider>,
    );
    return api;
  }

  /** The adopted convention shows its reading panel directly (no disclosure to open). */
  const open = async (slice: Slice) => screen.findByTestId(`interpretation-${slices[slice].interpretation.convention_id}`);
  const table = { interpretations: [slices.table.interpretation as unknown as Interpretation] };
  const text = { interpretations: [slices.text.interpretation as unknown as Interpretation] };

  describe("View 3 · convention interpretation", () => {
    it("asks the agent only on request, and its answer is only a proposal", async () => {
      const api = renderIntent("table");
      const panel = await open("table");
      await userEvent.click(within(panel).getByTestId("propose-interpretation"));
      await waitFor(() => expect(api.propose).toHaveBeenCalledWith("conv_la"));
      expect(api.compile).not.toHaveBeenCalled();
      expect(api.createDecision).not.toHaveBeenCalled();
    });

    it("without a configured agent, says so and still lets the reviewer write the interpretation", async () => {
      renderIntent("table", { available: false });
      const panel = await open("table");
      await waitFor(() => expect(within(panel).getByTestId("propose-interpretation")).toBeDisabled());
      expect(panel).toHaveTextContent("No compiler model is configured.");
      await userEvent.click(within(panel).getByTestId("write-interpretation"));
      expect(within(panel).getByLabelText("Interpretation (JSON)")).toBeInTheDocument();
    });

    it("shows the structured reading with declarative predicates, each clause it quotes, marks inference, and approves this exact version", async () => {
      const api = renderIntent("table", table);
      const panel = await open("table");
      expect(await within(panel).findByTestId("interpretation-state")).toHaveAttribute("data-state", "proposed");
      // The default reading is plain; Details holds the full one with its quoted clauses, checks and assumptions.
      expect(within(panel).getByTestId("reading")).toHaveTextContent("the row's Year is a year");
      expect(within(panel).getByTestId("reading")).not.toHaveTextContent("P5138");
      const body = within(panel).getByTestId("reading-full");
      expect(body).toHaveTextContent("the row's Year is a year");
      expect(body).toHaveTextContent("P5138 = column_header: NL West → Los Angeles Dodgers, AL West → Los Angeles Angels");
      expect(within(body).getAllByTestId("clause-grounded").length).toBeGreaterThanOrEqual(3); // the WHEN clauses and the target quote the convention
      // The club-from-division assumption is an inference, marked as not in the reviewer's text.
      expect(body).toHaveTextContent("Assumption (not in your text): A Los Angeles cell is identified as a club by its division column");
      expect(api.compile).not.toHaveBeenCalled(); // nothing runs before the reviewer approves
      await userEvent.click(within(panel).getByTestId("approve-interpretation"));
      expect(api.approve).toHaveBeenCalledWith("int_la", expect.objectContaining({ expected_version: 1 }));
    });

    it("table: approving compiles that exact version; eligibility against obligations, precedence and the semantic caveat are explicit", async () => {
      const api = renderIntent("table", table);
      const panel = await open("table");
      expect(within(panel).queryByTestId("compile-interpretation")).toBeNull(); // a proposed reading is not compiled before approval
      await userEvent.click(await within(panel).findByTestId("approve-interpretation"));
      await waitFor(() => expect(api.compile).toHaveBeenCalledWith("int_la"));
      expect(api.approve.mock.invocationCallOrder[0]).toBeLessThan(api.compile.mock.invocationCallOrder[0]);
      const result = await within(panel).findByTestId("compilation-result");
      expect(result).toHaveTextContent("18 in scope · 17 eligible proposals (17 retrieved beyond the linkers' candidates) · 0 need review · 1 not eligible");
      expect(within(result).getByTestId("eligibility-eligible-passed")).toHaveTextContent("17");
      expect(within(result).getByTestId("eligibility-not_eligible-failed")).toHaveTextContent("1");
      expect(within(result).getByTestId("precedence")).toHaveAttribute("data-preserved", "true");
      expect(within(result).getByTestId("semantic-caveat")).toHaveTextContent("does not make a link correct");
      // What is held back comes first: the 2019 abstention, with every reason.
      const first = within(result).getAllByTestId(/^assessment-mammotab/)[0];
      expect(first).toHaveAttribute("data-eligibility", "not_eligible");
      expect(within(first).getByTestId("assessment-detail")).toHaveTextContent("no target established: no entity in the knowledge graph");
      await userEvent.click(within(result).getByTestId("eligibility-eligible-passed"));
      const rows = within(result).getAllByTestId(/^assessment-mammotab/);
      expect(rows.every((row) => row.getAttribute("data-eligibility") === "eligible")).toBe(true);
      expect(within(result).getByTestId("assessment-mammotab:SDQMMGHJ:13:3")).toHaveTextContent(/Los Angeles Dodgers \(Q334634\) → 2007 Los Angeles Angels of Anaheim season/);
      expect(api.createDecision).not.toHaveBeenCalled();
    });

    it("text: a proposal that passes every obligation but is contradicted by a human reference needs review and is never called correct", async () => {
      renderIntent("text", { ...text, latest: slices.text.compilation as unknown as Compilation });
      await open("text");
      const result = await screen.findByTestId("compilation-result");
      const row = within(result).getByTestId("assessment-aida:1113:12");
      expect(row).toHaveAttribute("data-eligibility", "needs_review");
      expect(row).toHaveAttribute("data-obligations", "passed");
      expect(row).toHaveTextContent("evidence contradicts");
      const contradiction = within(row).getAllByTestId("evidence-item").find((item) => item.getAttribute("data-stance") === "contradicts");
      expect(contradiction).toHaveTextContent("cleanconll");
      expect(within(row).getByTestId("semantic")).toHaveTextContent("does not establish that the link is correct");
      // Apart from the disclaimers themselves, nothing affirms correctness or calls a proposal "supported".
      const affirmative = (result.textContent ?? "").replaceAll("does not establish that the link is correct", "").replaceAll("does not make a link correct", "");
      expect(affirmative).not.toMatch(/\bsupported\b|\bcorrect\b/i);
    });

    it("reopens on the latest compilation, recomputed by the backend", async () => {
      const api = renderIntent("table", { ...table, latest: slices.table.compilation as unknown as Compilation });
      await open("table");
      expect(await screen.findByTestId("compilation-result")).toBeInTheDocument();
      expect(api.latest).toHaveBeenCalledWith("int_la");
      expect(api.compile).not.toHaveBeenCalled();
    });
  });
});

/**
 * View 3's review of a View 4 refinement: the challenged occurrences and the ones the refinement ALSO
 * changes are listed apart, and authorizing a refinement that reaches beyond the challenge needs an
 * explicit acknowledgement. The interpretation is the backend's own fixture (compilationFixture.json).
 */
describe("RefinementReview", () => {
  afterEach(() => vi.restoreAllMocks());

  const planCase = england as unknown as PlanCase;
  const compiled = recorded.text.compilation as unknown as Compilation;
  const diff = (id: string): WhatIfDiff => ({ occurrence_id: id, changes: ["withdrawn_out_of_scope"], because: ["outside scope"],
    before: { eligibility: "eligible", applicability: "in_scope", obligations: "passed", proposal: null, current: { kind: "nil" }, planner_status: "changed" },
    after: { eligibility: "not_applicable", applicability: "out_of_scope", obligations: "not_applicable", proposal: null, current: { kind: "nil" }, planner_status: "retained" } });

  function Handover({ refinement }: { refinement: Refinement }) {
    const governance = useGovernance();
    const set = governance?.setRefinement;
    useEffect(() => { set?.(refinement); }, [set, refinement]);
    return null;
  }

  function renderReview(diffs: WhatIfDiff[]) {
    vi.spyOn(referencePlanApi, "case").mockResolvedValue(planCase);
    vi.spyOn(referencePlanApi, "decisions").mockResolvedValue([]);
    vi.spyOn(referencePlanApi, "conventions").mockResolvedValue([]);
    vi.spyOn(referencePlanApi, "preview").mockResolvedValue(compiled.plan);
    vi.spyOn(referencePlanApi, "interpretations").mockResolvedValue([recorded.text.interpretation as unknown as Interpretation]);
    const authorize = vi.spyOn(referencePlanApi, "reviseInterpretation");
    const refinement: Refinement = {
      review: true, option: { kind: "scope_restriction" },
      challenge: { id: "chl_t", case_id: "england", convention_id: "conv_en", interpretation_id: "int_en", version: 2, status: "drafted", kind: "outside_scope",
        occurrence_ids: ["aida:1113:12"], feedback: "the place", baseline: { compilation_id: "cmp_en", interpretation_version: 1, convention_version: 2 },
        original: [], action: null, preview: null, resolution: null, created_at: null },
      action: { kind: "scope_restriction", description: "Outside scope when the text before ends with the words “in”", body: recorded.text.interpretation.body as never },
      preview: { complete: true, diffs, summary: { occurrences: 37, changed: diffs.length, unchanged: 37 - diffs.length, by_change: { withdrawn_out_of_scope: diffs.length },
        newly_blocked: 0, needs_review: 0, proposals_before: 1, proposals_after: 1, precedence_preserved: true } },
    };
    const occurrence = planCase.occurrences[0];
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <GovernanceProvider caseId="england" onSelectOccurrence={vi.fn()}
          selectedCase={{ annotation_id: `reference-plan:${occurrence.id}`, dataset_metadata: { occurrence_id: occurrence.id } } as unknown as AnnotationCase}>
          <Handover refinement={refinement} /><RefinementReview />
        </GovernanceProvider>
      </QueryClientProvider>,
    );
    return { authorize };
  }

  describe("View 3 · Review refinement", () => {
    it("lists the occurrences changed beyond the challenge and requires an explicit acknowledgement to authorize", async () => {
      const api = renderReview([diff("aida:1113:12"), diff("aida:1048:4")]);
      await waitFor(() => expect(screen.getByTestId("refinement-why")).toHaveTextContent("You challenged “England” in View 4"));
      // One impact line (repairs and scope-only changes kept apart); which other occurrences change, on request.
      expect(screen.getByTestId("refinement-preview")).toHaveTextContent("2 repairs prevented · 1 of them you did not challenge");
      expect(screen.getByTestId("refinement-beyond")).toHaveTextContent("Show the 1 other occurrence");
      expect(screen.getByTestId("refinement-beyond")).toHaveTextContent("England (aida:1048:4): eligible → not applicable");
      const authorize = screen.getByTestId("authorize-refinement");
      expect(authorize).toBeDisabled();
      // A reason alone is not enough: the additional occurrences must be acknowledged too.
      await userEvent.type(screen.getByTestId("authorization-reason"), "the place, not the team");
      expect(authorize).toBeDisabled();
      // The original intent stays in view; its full reading is in Details, beside the refined one.
      expect(screen.getByTestId("original-intent")).toBeInTheDocument();
      expect(within(screen.getByTestId("refinement-details")).getByTestId("original-convention")).toBeInTheDocument();
      expect(screen.getByTestId("authorization-reason")).toHaveValue("the place, not the team");
      await userEvent.click(screen.getByTestId("acknowledge-beyond"));
      expect(screen.getByTestId("authorize-refinement")).toBeEnabled();
      expect(api.authorize).not.toHaveBeenCalled(); // nothing is authorized until the reviewer clicks
    });

    it("a refinement that changes only the challenged occurrences needs no extra acknowledgement", async () => {
      renderReview([diff("aida:1113:12")]);
      const authorize = await screen.findByTestId("authorize-refinement");
      expect(authorize).toBeDisabled(); // a reason is always required
      await userEvent.type(screen.getByTestId("authorization-reason"), "only this mention");
      expect(authorize).toBeEnabled();
      expect(screen.queryByTestId("refinement-beyond")).toBeNull();
    });
  });
});

describe("AuthorityDecisionPanel", () => {
  afterEach(() => vi.restoreAllMocks());

  describe("View 3 reference authority decisions", () => {
    it("keeps an explicit Wikidata result visible when its label does not contain the search wording", async () => {
      mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview);
      const search = vi.spyOn(referencePlanApi, "entitySearch").mockResolvedValue({ source: "recorded", results: [{ id: "Q27809653", label: "first presidency of Donald Trump", description: "U.S. presidential administration from 2017 to 2021" }] });
      renderGoverned(<AuthorityDecisionPanel />, "wall-street", "aida:1008:0");
      const user = userEvent.setup();
      await user.click(await screen.findByTestId("other-entity"));
      await user.type(screen.getByTestId("candidate-search"), "Trump presidential term");
      await user.click(screen.getByTestId("search-wikidata"));
      await waitFor(() => expect(search).toHaveBeenCalledWith("Trump presidential term"));
      const result = await screen.findByTestId("search-note");
      expect(result).toHaveTextContent("listed above");
      expect(screen.getByTestId("candidate-card")).toHaveAttribute("data-key", "entity:Q27809653");
      await user.click(screen.getByTestId("candidate-card"));
      expect(screen.getByTestId("candidate-card")).toHaveAttribute("aria-checked", "true");
    });
    it("shows evidence provenance visually without presenting support or reach as correctness", async () => {
      mockPlannerApi(
        "osce",
        plans.osceSavedCleanconll,
        plans.osceNilPolicyConflictPreview,
      );
      renderGoverned(<AuthorityDecisionPanel />, "osce", "aida:1034:0");
      const chooser = await screen.findByRole("radiogroup", { name: "Entity" });
      expect(
        screen.getByText("What should “OSCE” refer to?"),
      ).toBeInTheDocument();
      expect(
        screen.getByText(/Source support is evidence, not a correctness score/),
      ).toBeInTheDocument();
      expect(
        within(chooser).getAllByTestId("entity-card").length,
      ).toBeGreaterThanOrEqual(2);
      expect(
        screen.getByText("Potential reach, not guaranteed changes"),
      ).toBeInTheDocument();
      expect(screen.getByTestId("scope-choice-annotation")).toHaveAttribute(
        "aria-checked",
        "true",
      );
      expect(screen.getByTestId("scope-choice-corpus")).toHaveAttribute(
        "data-share",
        "1.00",
      );
    });

    it("asks one policy question where references disagree, validates scope, previews without writing, then saves version 1", async () => {
      const api = mockPlannerApi(
        "wall-street",
        plans.wallStreetSaved,
        plans.wallStreetCleanconllPreview,
      );
      renderGoverned(<AuthorityDecisionPanel />, "wall-street", "aida:1008:0");
      const user = userEvent.setup();
      // AIDA and CleanCoNLL disagree here: one targeted question, one choice per disagreeing reference.
      const question = await screen.findByTestId("policy-question");
      expect(question).toHaveTextContent("Which source governs “Wall Street”?");
      expect(
        within(question).getAllByRole("button", { name: /^Follow/ }),
      ).toHaveLength(2);
      expect(screen.queryByLabelText("Rationale")).toBeNull(); // nothing chosen, nothing to justify yet
      await user.click(within(question).getByTestId("policy-choice-cleanconll"));
      await user.click(
        screen.getByRole("radio", { name: "Every “Wall Street”" }),
      );
      expect(screen.getByTestId("scope-reach")).toHaveAttribute(
        "data-reach",
        "10",
      );
      expect(screen.getByTestId("scope-reach")).toHaveAttribute(
        "data-broad",
        "true",
      ); // called out before saving
      expect(screen.getByTestId("decision-sentence")).toHaveTextContent("Follow");
      await user.type(
        screen.getByLabelText("Rationale"),
        "CleanCoNLL governs this surface",
      );
      expect(screen.getByTestId("decision-form-errors")).toHaveTextContent(
        "needs a written justification",
      );
      expect(screen.getByTestId("preview-reference-decision")).toBeDisabled();
      expect(screen.getByTestId("save-reference-decision")).toBeDisabled();
      await user.type(
        screen.getByLabelText("Justification for applying to every mention"),
        "one expert reference",
      );
      // Preview is one explicit step; until then nothing is previewed and Save stays disabled.
      expect(
        api.preview.mock.calls.filter(([, body]) => body.draft_decisions.length),
      ).toEqual([]);
      expect(screen.getByTestId("save-reference-decision")).toBeDisabled();
      await user.click(screen.getByTestId("preview-reference-decision"));
      await waitFor(() =>
        expect(screen.getByTestId("preview-counts-changed")).toHaveAttribute(
          "data-count",
          "2",
        ),
      );
      for (const status of ["retained", "blocked", "conflicting", "unresolved"])
        expect(
          screen.getByTestId(`preview-counts-${status}`),
        ).toBeInTheDocument();
      const targets = screen
        .getAllByTestId("preview-delta-target")
        .map((item) => item.textContent)
        .sort();
      expect(targets).toEqual([
        "New York Stock Exchange (Q13677)",
        "Wall Street (Q11690)",
      ]);
      expect(api.create).not.toHaveBeenCalled();
      // One primary action at a time: Preview changes, then Save decision.
      await waitFor(() =>
        expect(screen.getByTestId("save-reference-decision")).toBeEnabled(),
      );
      expect(screen.getByTestId("preview-reference-decision")).not.toBeVisible();
      await user.click(screen.getByTestId("save-reference-decision"));
      await waitFor(() => expect(api.create).toHaveBeenCalledTimes(1));
      expect(api.create.mock.calls[0][1]).toMatchObject({
        kind: "select_reference",
        reference: "cleanconll",
        scope: {
          kind: "corpus",
          surface: "Wall Street",
          justification: "one expert reference",
        },
        rationale: "CleanCoNLL governs this surface",
      });
    });

    it("draws each scope's reach and summarises the preview as saved vs draft outcomes and from → to changes, linked to Views 2 and 4", async () => {
      mockPlannerApi(
        "wall-street",
        plans.wallStreetSaved,
        plans.wallStreetCleanconllPreview,
      );
      function Probe() {
        const governance = useGovernance();
        return (
          <span data-testid="probe">
            {governance?.highlight
              ? `${governance.highlight.label}:${governance.highlight.ids.length}`
              : ""}
          </span>
        );
      }
      renderGoverned(
        <>
          <Probe />
          <AuthorityDecisionPanel />
        </>,
        "wall-street",
        "aida:1008:0",
      );
      const user = userEvent.setup();
      await screen.findByRole("radio", { name: "Every “Wall Street”" });
      // Scope chips carry their real reach; this mention is the default; rarer scopes are one click away.
      expect(screen.getByTestId("scope-choice-annotation")).toHaveAttribute(
        "aria-checked",
        "true",
      );
      expect(screen.getByTestId("scope-choice-annotation")).toHaveAttribute(
        "data-share",
        "0.10",
      );
      expect(screen.getByTestId("scope-choice-corpus")).toHaveAttribute(
        "data-share",
        "1.00",
      );
      expect(screen.queryByTestId("scope-choice-similar")).toBeNull();
      await user.click(screen.getByTestId("scope-more"));
      expect(screen.getByTestId("scope-choice-similar")).not.toHaveAttribute(
        "data-share",
      ); // unknown until preview
      await user.click(screen.getByTestId("policy-choice-cleanconll"));
      await user.click(
        screen.getByRole("radio", { name: "Every “Wall Street”" }),
      );
      await user.type(
        screen.getByLabelText("Justification for applying to every mention"),
        "one expert reference",
      );
      await user.type(
        screen.getByLabelText("Rationale"),
        "CleanCoNLL governs this surface",
      );
      await user.click(screen.getByTestId("preview-reference-decision"));
      const summary = await screen.findByTestId("consequence-summary");
      await waitFor(() =>
        expect(
          within(screen.getByTestId("outcome-bar-draft")).getByRole("button", {
            name: /^Changed 2/,
          }),
        ).toBeInTheDocument(),
      );
      expect(
        within(screen.getByTestId("outcome-bar-saved")).queryByRole("button", {
          name: /^Changed/,
        }),
      ).toBeNull();
      const transitions = within(summary).getAllByTestId(
        "consequence-transition",
      );
      expect(transitions.map((row) => row.getAttribute("data-count"))).toEqual([
        "1",
        "1",
      ]);
      await user.click(within(transitions[0]).getByRole("button"));
      expect(screen.getByTestId("probe")).toHaveTextContent(/→.*:1$/);
      await user.click(
        within(screen.getByTestId("outcome-bar-draft")).getByRole("button", {
          name: /^Retained/,
        }),
      );
      expect(screen.getByTestId("probe")).toHaveTextContent(
        "retained (with draft):8",
      );
      await user.click(screen.getByTestId("show-affected"));
      expect(screen.getByTestId("probe")).toHaveTextContent(
        /^affected by the draft:/,
      );
    });

    it("keeps policies behind Policy & authority and shows their conflicts with a saved authority (OSCE)", async () => {
      const saved = savedDecision(
        {
          kind: "select_reference",
          reference: "cleanconll",
          rationale: "CleanCoNLL governs OSCE",
          scope: {
            kind: "corpus",
            surface: "OSCE",
            justification: "one organisation; one policy",
          },
        },
        { id: "dec_saved" },
      );
      const api = mockPlannerApi(
        "osce",
        plans.osceSavedCleanconll,
        plans.osceNilPolicyConflictPreview,
        [saved],
      );
      renderGoverned(<AuthorityDecisionPanel />, "osce", "aida:1034:0");
      const user = userEvent.setup();
      // Both references agree here (only the AI disagrees): no policy question; policies stay closed.
      expect(
        await screen.findByTestId("governance-controls"),
      ).not.toHaveAttribute("open");
      expect(screen.queryByTestId("policy-question")).toBeNull();
      await user.click(screen.getByText("Policy & authority"));
      await user.click(
        within(screen.getByRole("group", { name: "Decision kind" })).getByRole(
          "button",
          { name: "NIL policy" },
        ),
      );
      await user.click(screen.getByRole("button", { name: /refined/i }));
      await user.type(
        screen.getByLabelText("Rationale"),
        "link what ReFinED links",
      );
      await user.click(screen.getByTestId("preview-reference-decision"));
      await waitFor(() =>
        expect(screen.getByTestId("preview-counts-conflicting")).toHaveAttribute(
          "data-count",
          "3",
        ),
      );
      expect(screen.getByTestId("preview-conflicts")).toHaveTextContent(
        "dec_saved wants NIL vs draft-1 wants Organization for Security and Co-operation in Europe (Q81299)",
      );
      expect(api.preview).toHaveBeenLastCalledWith("osce", {
        draft_decisions: [
          expect.objectContaining({ kind: "nil_policy", sources: ["refined"] }),
        ],
      });
      expect(api.create).not.toHaveBeenCalled();
    });

    it("makes an ordinary correction a card, a reason and Preview: this mention by default, no Defer", async () => {
      const api = mockPlannerApi(
        "osce",
        plans.osceSavedCleanconll,
        plans.osceNilPolicyConflictPreview,
      );
      renderGoverned(<AuthorityDecisionPanel />, "osce", "aida:1034:0");
      const user = userEvent.setup();
      const cards = within(
        await screen.findByRole("radiogroup", { name: "Entity" }),
      ).getAllByTestId("entity-card");
      expect(cards.length).toBeGreaterThanOrEqual(2);
      expect(cards.length).toBeLessThanOrEqual(3);
      expect(cards[0]).toHaveAttribute("data-current", "true");
      expect(
        cards.every((card) => card.getAttribute("aria-checked") === "false"),
      ).toBe(true); // leaving it as it is needs no action
      expect(screen.queryByText("Defer")).toBeNull();
      expect(screen.queryByLabelText("Rationale")).toBeNull();
      expect(screen.getByTestId("preview-reference-decision")).toBeDisabled();
      await user.click(cards[1]);
      expect(cards[1]).toHaveAttribute("aria-checked", "true");
      expect(screen.getByTestId("scope-choice-annotation")).toHaveAttribute(
        "aria-checked",
        "true",
      );
      // A one-click reason from the chosen card's evidence; the reviewer can edit it.
      await user.click(screen.getAllByTestId("rationale-suggestion")[0]);
      expect(
        (screen.getByLabelText("Rationale") as HTMLInputElement).value,
      ).not.toBe("");
      await user.click(screen.getByTestId("preview-reference-decision"));
      await waitFor(() =>
        expect(api.preview).toHaveBeenLastCalledWith("osce", {
          draft_decisions: [
            expect.objectContaining({
              kind: "explicit_label",
              label: expect.objectContaining({
                id: cards[1].getAttribute("data-key")!.split(":")[1],
              }),
              scope: { kind: "annotation", occurrence_ids: ["aida:1034:0"] },
            }),
          ],
        }),
      );
      await waitFor(() =>
        expect(screen.getByTestId("save-reference-decision")).toBeEnabled(),
      );
      expect(screen.getByTestId("authority-decision-form")).toHaveAttribute(
        "data-stage",
        "previewed",
      );
      expect(screen.getByTestId("preview-delta-count")).toHaveTextContent(
        /would change/,
      );
      expect(screen.getByTestId("decision-status-note")).toHaveTextContent(
        "annotations stay unchanged",
      );
      // Any edit withdraws the preview: Save always saves exactly what was previewed.
      await user.click(screen.getByTestId("other-entity"));
      await user.click(screen.getByTestId("candidate-missing"));
      expect(screen.getByTestId("save-reference-decision")).toBeDisabled();
      expect(screen.queryByTestId("reference-preview")).toBeNull();
      expect(
        screen.getByLabelText("Describe the missing target"),
      ).toBeInTheDocument();
      expect(api.create).not.toHaveBeenCalled();
    });

    it("keeps the current entity with one click, and marks NIL as a mention with no entity, not a removal", async () => {
      const api = mockPlannerApi(
        "wall-street",
        plans.wallStreetSaved,
        plans.wallStreetCleanconllPreview,
      );
      renderGoverned(<AuthorityDecisionPanel />, "wall-street", "aida:1008:0");
      const user = userEvent.setup();
      const current = (await screen.findAllByTestId("entity-card")).find((card) =>
        card.hasAttribute("data-current"),
      )!;
      await user.click(current);
      expect(screen.getByTestId("decision-sentence")).toHaveTextContent("Keep");
      const nil = screen.getByTestId("entity-nil");
      expect(nil).toHaveAttribute(
        "title",
        expect.stringContaining("the mention stays"),
      );
      await user.click(nil);
      expect(current).toHaveAttribute("aria-checked", "false");
      await user.type(screen.getByLabelText("Rationale"), "no entity");
      await user.click(screen.getByTestId("preview-reference-decision"));
      await waitFor(() =>
        expect(api.preview).toHaveBeenLastCalledWith("wall-street", {
          draft_decisions: [
            expect.objectContaining({
              kind: "explicit_label",
              label: { kind: "nil" },
            }),
          ],
        }),
      );
    });

    it("undoes and retracts saved decisions as new versions; version 1 cannot be undone", async () => {
      const draft = {
        kind: "defer" as const,
        rationale: "later",
        scope: { kind: "annotation" as const, occurrence_ids: ["aida:1008:0"] },
      };
      const first = savedDecision(draft, { id: "dec_a" });
      const api = mockPlannerApi(
        "wall-street",
        plans.wallStreetSaved,
        plans.wallStreetCleanconllPreview,
        [first],
      );
      api.retract.mockResolvedValue({
        ...first,
        version: 2,
        status: "retracted",
      });
      renderGoverned(<AuthorityDecisionPanel />, "wall-street", "aida:1008:0");
      const item = await screen.findByTestId("saved-decision-dec_a");
      expect(within(item).getByRole("button", { name: /^Undo/ })).toBeDisabled();
      await userEvent.click(
        within(item).getByRole("button", { name: /^Retract/ }),
      );
      expect(api.retract).toHaveBeenCalledWith("dec_a", {
        expected_version: 1,
        reason: "retracted by reviewer",
      });
      expect(await screen.findByTestId("governance-notice")).toHaveTextContent(
        "undo restores it",
      );
    });

    it("re-previews an edit once a draft has been previewed (read-only, so View 4 follows), and Save saves exactly the previewed draft", async () => {
      const api = mockPlannerApi("osce", plans.osceSavedCleanconll, plans.osceNilPolicyConflictPreview);
      renderGoverned(<AuthorityDecisionPanel />, "osce", "aida:1034:0");
      const user = userEvent.setup();
      const cards = within(await screen.findByRole("radiogroup", { name: "Entity" })).getAllByTestId("entity-card");
      await user.click(cards[1]);
      await user.type(screen.getByLabelText("Rationale"), "first reason");
      await user.click(screen.getByTestId("preview-reference-decision"));
      await waitFor(() => expect(screen.getByTestId("authority-decision-form")).toHaveAttribute("data-stage", "previewed"));
      // An edit that keeps the decision complete is previewed again, without another click.
      await user.type(screen.getByLabelText("Rationale"), " and more");
      await waitFor(() => expect(api.preview).toHaveBeenLastCalledWith("osce", { draft_decisions: [expect.objectContaining({ rationale: "first reason and more" })] }));
      await waitFor(() => expect(screen.getByTestId("authority-decision-form")).toHaveAttribute("data-stage", "previewed"));
      expect(screen.getByTestId("save-reference-decision")).toBeEnabled();
      expect(api.create).not.toHaveBeenCalled(); // previewing never saves
    });

    it("keeps a previewed draft while another mention is selected to inspect its evidence, until it is discarded", async () => {
      const api = mockPlannerApi("osce", plans.osceSavedCleanconll, plans.osceNilPolicyConflictPreview);
      function Workspace() {
        const [selected, setSelected] = useState("aida:1034:0");
        return <GovernanceProvider caseId="osce" selectedCase={selectedCaseFor(selected)} onSelectOccurrence={setSelected}>
          <button type="button" onClick={() => setSelected("aida:1034:11")}>inspect another</button>
          <AuthorityDecisionPanel />
        </GovernanceProvider>;
      }
      render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><Workspace /></QueryClientProvider>);
      const user = userEvent.setup();
      const cards = within(await screen.findByRole("radiogroup", { name: "Entity" })).getAllByTestId("entity-card");
      await user.click(cards[1]);
      await user.type(screen.getByLabelText("Rationale"), "a reason");
      await user.click(screen.getByTestId("preview-reference-decision"));
      await waitFor(() => expect(screen.getByTestId("authority-decision-form")).toHaveAttribute("data-stage", "previewed"));
      await user.click(screen.getByRole("button", { name: "inspect another" }));
      // The draft and its form stay; View 3 says another mention is being inspected.
      expect(screen.getByTestId("draft-elsewhere")).toBeInTheDocument();
      expect(screen.getByTestId("authority-decision-form")).toHaveAttribute("data-stage", "previewed");
      expect((screen.getByLabelText("Rationale") as HTMLInputElement).value).toBe("a reason");
      await user.click(screen.getByTestId("discard-draft"));
      await waitFor(() => expect(screen.queryByTestId("draft-elsewhere")).toBeNull());
      expect(screen.getByTestId("authority-decision-form")).toHaveAttribute("data-stage", "incomplete");
      expect(api.create).not.toHaveBeenCalled();
    });
  });
});

describe("EntityDiagnosisView", () => {
  const current = { entity_id: "Q25326", uri: "https://www.wikidata.org/wiki/Q25326", label: "Mollusca", description: "phylum of animals", kg_source: "Wikidata", aliases: [], types: ["taxon"], evidence: {} };
  const alternative = { entity_id: "Q130914", uri: "https://www.wikidata.org/wiki/Q130914", label: "Actinobacteria", description: "phylum of bacteria", kg_source: "Wikidata", aliases: [], types: ["taxon"], evidence: {} };
  const item: AnnotationCase = {
    annotation_id: "bio-cell-1", dataset_id: "biodivtab", table_id: "biodivtab:T1", row_index: 3, column_index: 1,
    surface_value: "Actinobacteria", current_predicted_entity: current, candidate_entities: [current, alternative],
    row_context: { values: ["Bacteria", "Actinobacteria", "2019"] }, column_context: { header: "phylum" }, table_context: { headers: ["kingdom", "phylum", "year"] },
    risk_signals: {}, related_case_ids: [], region_ids: [], review_status: "unreviewed", dataset_metadata: {},
  };

  function renderView(onCorrection = vi.fn(), candidates = item.candidate_entities, onSourceFocus = vi.fn()) {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
    const view = (next: AnnotationCase) => <QueryClientProvider client={client}><EntityDiagnosisView item={next} correction={null} readOnly={false} onCorrection={onCorrection} onSourceFocus={onSourceFocus} /></QueryClientProvider>;
    const { rerender } = render(view({ ...item, candidate_entities: candidates }));
    return { onCorrection, onSourceFocus, show: (next: AnnotationCase) => rerender(view(next)) };
  }

  const workspace = { summary_status: { headline: "Bacteria or mollusc?", sufficiency: "narrows" as const, remaining: 1, total: 2, readiness: "narrowed" as const, excluded_by_fact: 1, excluded_by_interpretation: 0, records: 2, lookups: 0 },
    evidence_used: [{ id: "e0", kind: "row_fact" as const, label: "kingdom", value: "Bacteria", detail: "the kingdom of this taxon", columns: [0] }],
    candidate_effect: [], next_step: { kind: "inspect_cells" as const, label: "Inspect the cited cells", columns: [0, 1] }, challengeable_claim: "The kingdom cell decides the phylum." };
  const question = (headline = "Bacteria or mollusc?") => ({ id: "check-1", headline, why: "The kingdom differs.", kind: "existing_evidence" as const, verification: "in_table" as const,
    source_facts: [{ column: 0, relevance: "the kingdom of this taxon" }], source_indices: [0], relation: "kingdom of", relation_subject: 0, candidate_ids: ["Q25326", "Q130914"],
    missing_information: null, inspection: { kind: "row_cells" as const, target: "the kingdom cell" }, candidate_clues: [],
    workspace: { ...workspace, summary_status: { ...workspace.summary_status, headline } } });
  const answer = (headline?: string) => ({ annotation_id: item.annotation_id, evidence_version: "v1", mode: "ai" as const, questions: [question(headline)], rejected: 0 });

  afterEach(() => vi.restoreAllMocks());

  describe("entity diagnosis: one workspace", () => {
    it("shows the recorded checks at once and asks the lens only after the case settles", async () => {
      let resolve!: (value: ReturnType<typeof answer>) => void;
      const request = vi.spyOn(api, "evidenceQuestions").mockReturnValue(new Promise(done => { resolve = done; }));
      renderView();
      const canvas = screen.getByTestId("candidate-partition");
      expect(within(canvas).getByRole("table", { name: "Competing interpretations" })).toBeInTheDocument();
      expect(screen.getByRole("status")).toHaveTextContent("Investigating");
      expect(screen.getByLabelText("Evidence status")).toHaveTextContent("Recorded checks shown while the AI investigates.");
      expect(screen.getByLabelText("Evidence status").querySelector(".fork-open-icon-loading")).toBeInTheDocument();
      expect(screen.queryByText("Insufficient evidence")).not.toBeInTheDocument();
      expect(request).not.toHaveBeenCalled();
      await waitFor(() => expect(request).toHaveBeenCalledTimes(1));
      // Decisions never wait for the AI.
      expect(screen.getByRole("button", { name: "Keep current" })).toBeEnabled();
      resolve(answer());
      expect(await screen.findByRole("button", { name: "Bacteria or mollusc?" })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Question this check" })).toBeInTheDocument();
    });

    it("relates the recorded checks to the candidates before the AI answers", () => {
      vi.spyOn(api, "evidenceQuestions").mockReturnValue(new Promise(() => undefined));
      renderView();
      const fork = screen.getByRole("table", { name: "Competing interpretations" });
      expect(within(fork).getByRole("button", { name: "Name → Actinobacteria: Agrees" })).toBeInTheDocument();
      expect(within(fork).getByRole("button", { name: "Name → Mollusca: No evidence" })).toBeInTheDocument();
    });

    it("inspects a candidate without teaching; the separate action still commits", async () => {
      vi.spyOn(api, "evidenceQuestions").mockReturnValue(new Promise(() => undefined));
      const { onCorrection } = renderView();
      await userEvent.click(screen.getByRole("button", { name: "Actinobacteria, not ruled out · not verified" }));
      expect(onCorrection).not.toHaveBeenCalled();
      expect(screen.getByLabelText("Annotation decision")).toHaveTextContent("phylum of bacteria");
      await userEvent.click(screen.getByRole("button", { name: "Use this entity" }));
      expect(onCorrection).toHaveBeenCalledWith("replace", alternative, "candidate");
    });

    it("keeps a single candidate unconfirmed and Search available", () => {
      vi.spyOn(api, "evidenceQuestions").mockReturnValue(new Promise(() => undefined));
      renderView(vi.fn(), [current]);
      expect(screen.getByText(/One stored candidate; still unverified/)).toHaveTextContent("Checking for alternatives.");
      expect(screen.getByRole("button", { name: "Use this entity" })).toBeDisabled();
      expect(screen.getByRole("button", { name: "Search" })).toBeEnabled();
    });

    it("falls back to the recorded checks when the lens fails, and Retry asks again", async () => {
      const request = vi.spyOn(api, "evidenceQuestions").mockRejectedValueOnce(new Error("provider down"));
      renderView();
      expect(await screen.findByRole("button", { name: "Retry" }, { timeout: 3000 })).toBeInTheDocument();
      expect(screen.getByRole("status")).toHaveTextContent("AI unavailable");
      expect(screen.queryByText("Insufficient evidence")).not.toBeInTheDocument();
      expect(screen.getByRole("table", { name: "Competing interpretations" })).toBeInTheDocument();
      request.mockResolvedValueOnce(answer());
      await userEvent.click(screen.getByRole("button", { name: "Retry" }));
      expect(await screen.findByRole("button", { name: "Bacteria or mollusc?" })).toBeInTheDocument();
      expect(request).toHaveBeenCalledTimes(2);
    });

    it("never shows another case's result, and returning to a case reuses its cached result", async () => {
      const request = vi.spyOn(api, "evidenceQuestions").mockImplementation(async body => answer(`Question for ${body.annotation_id}?`));
      const { show } = renderView();
      expect(await screen.findByRole("button", { name: "Question for bio-cell-1?" }, { timeout: 3000 })).toBeInTheDocument();
      const other = { ...item, annotation_id: "bio-cell-2", surface_value: "Mollusca" };
      show(other);
      expect(screen.queryByRole("button", { name: "Question for bio-cell-1?" })).not.toBeInTheDocument();
      expect(await screen.findByRole("button", { name: "Question for bio-cell-2?" }, { timeout: 3000 })).toBeInTheDocument();
      show(item);
      expect(await screen.findByRole("button", { name: "Question for bio-cell-1?" })).toBeInTheDocument();
      expect(request).toHaveBeenCalledTimes(2);
    });

    it("does not ask for a case the reviewer only passes through", async () => {
      const request = vi.spyOn(api, "evidenceQuestions").mockReturnValue(new Promise(() => undefined));
      const { show } = renderView();
      show({ ...item, annotation_id: "bio-cell-2" });
      show({ ...item, annotation_id: "bio-cell-3" });
      await waitFor(() => expect(request).toHaveBeenCalledTimes(1));
      expect(request.mock.calls[0][0].annotation_id).toBe("bio-cell-3");
    });
  });
});

describe("AiEvidenceDetective", () => {
  const entity = (id: string, label: string, description: string) => ({ entity_id: id, label, description, aliases: [], types: [], evidence: {}, kg_source: "Wikidata" });
  const j2: AnnotationCase = { annotation_id: "recorded:J2", dataset_id: "recorded", table_id: "recorded", row_index: 3, column_index: 2, surface_value: "J2 League",
    current_predicted_entity: entity("Q1", "J2 League", "football league"),
    candidate_entities: [entity("Q1", "J2 League", "football league"), entity("Q21", "2021 J2 League", "23rd season"), entity("Q18", "2018 J2 League", "20th season"), entity("Qn", "J2", "a node package")],
    row_context: { values: ["2001", "Ventforet Kofu", "J2 League"] }, column_context: {}, table_context: { headers: ["Season", "Club", ""] },
    risk_signals: {}, related_case_ids: [], region_ids: [], review_status: "flagged", dataset_metadata: {} };

  const end = (overrides: Partial<NonNullable<LensWorkspace["relationships"]>[number]["left"]>) => ({ source: "row_cell" as const, label: "", value: "", column: null, entity_id: null, entity_label: "", ...overrides });
  const effect = (overrides: Partial<LensWorkspace["candidate_effect"][number]>): LensWorkspace["candidate_effect"][number] => ({
    candidate_id: "x", label: "x", group: "plausible", status: "unresolved", chip: "", reason: "", evidence_ids: [], before: null, current: false, basis: "none", rule: "", relation_ids: [], ...overrides });
  const workspace = (overrides: Partial<LensWorkspace> = {}): LensWorkspace => ({
    summary_status: { headline: "League or 2001 season?", sufficiency: "narrows", remaining: 2, total: 5, excluded_by_fact: 2, excluded_by_interpretation: 1, readiness: "narrowed", records: 4, lookups: 1 },
    evidence_used: [],
    candidate_effect: [
      effect({ candidate_id: "Q1", label: "J2 League", status: "supported", reason: "names the league", current: true, basis: "fact", rule: "Name check: match", relation_ids: ["r2"] }),
      effect({ candidate_id: "Q2001", label: "2001 J. League Division 2", group: "search_suggested", status: "supported", reason: "season dated 2001", basis: "fact", rule: "row 2001 = point in time 2001", relation_ids: ["r1"] }),
      effect({ candidate_id: "Q21", label: "2021 J2 League", group: "ruled_out", status: "contradicted", reason: "2021 season", basis: "fact", rule: "row 2001 ≠ point in time 2021", relation_ids: ["r0"] }),
      effect({ candidate_id: "Q18", label: "2018 J2 League", group: "ruled_out", status: "contradicted", reason: "2018 season", basis: "fact", rule: "row 2001 ≠ point in time 2018", relation_ids: ["r0"] }),
      effect({ candidate_id: "Qn", label: "J2", group: "ruled_out", status: "contradicted", reason: "a software package is not a league", basis: "interpretation", relation_ids: ["r3"] }),
    ],
    next_step: { kind: "compare_remaining", label: "Compare the 2 remaining", columns: [] },
    challengeable_claim: "Column 3 names the competition, not one season of it.",
    relationships: [
      { id: "r0", comparator: "differs", left: end({ label: "Season", value: "2001", column: 0 }), right: end({ source: "wikidata", label: "point in time" }),
        members: [{ candidate_id: "Q21", label: "2021 J2 League", value: "2021", status: "contradicted" }, { candidate_id: "Q18", label: "2018 J2 League", value: "2018", status: "contradicted" }] },
      { id: "r1", comparator: "equal", left: end({ label: "Season", value: "2001", column: 0 }), right: end({ source: "wikidata", label: "point in time" }),
        members: [{ candidate_id: "Q2001", label: "2001 J. League Division 2", value: "2001", status: "supported" }] },
      { id: "r2", comparator: "check_match", left: end({ source: "existing_check", label: "Name check", value: "J2 League" }), right: end({ source: "existing_check", label: "Name" }),
        members: [{ candidate_id: "Q1", label: "J2 League", value: "match", status: "supported" }] },
      { id: "r3", comparator: "reading", left: end({ label: "Column 3", value: "J2 League", column: 2 }), right: end({ source: "candidate_record", label: "description" }),
        members: [{ candidate_id: "Qn", label: "J2", value: "a node package", status: "contradicted" }] },
    ],
    ...overrides,
  });
  const question = (ws: LensWorkspace): EvidenceQuestion => ({ id: "check-1", headline: ws.summary_status.headline, why: "The row's season decides.", kind: "existing_evidence",
    source_facts: [{ column: 0, relevance: "the season" }], source_indices: [0], relation: "season of", relation_subject: 2, candidate_ids: ["Q1", "Q2001"], candidate_clues: [],
    missing_information: null, inspection: { kind: "remaining_candidates", target: "remaining" }, verification: "ready_to_decide", sufficiency: ws.summary_status.sufficiency,
    found_candidates: [{ id: "Q2001", label: "2001 J. League Division 2", description: "football league season", properties: {}, source: "Wikidata (live)" }], workspace: ws });

  function renderLens(response: Partial<EvidenceQuestionResponse>, item = j2, linkedCells?: LinkedCellContext) {
    const onFocus = vi.fn(), onInspect = vi.fn();
    const request = vi.spyOn(api, "evidenceQuestions").mockResolvedValue({ annotation_id: item.annotation_id, evidence_version: "v1", mode: "ai", questions: [], rejected: 0, ...response });
    render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><AiEvidenceDetective item={item} candidates={partitionCandidates(item)} inspectedId={null} linkedCells={linkedCells} onInspect={onInspect} onFocus={onFocus} /></QueryClientProvider>);
    return { onFocus, onInspect, request };
  }
  // The recorded checks render at once; the AI's workspace replaces them once its headline appears.
  const aiReady = (headline = "League or 2001 season?") => screen.findByRole("button", { name: headline }, { timeout: 3000 });

  afterEach(() => vi.restoreAllMocks());

  describe("Categorical evidence matrix", () => {
    it("keeps the source value at the root and picks meaningful stored contrasts for ABC, Ford and Saint-Maurice", () => {
      const abc = { ...j2, annotation_id: "recorded:ABC", column_index: 4, surface_value: "ABC", row_context: { values: ["1970", "James Brolin", "Dr. Steven Kiley", "Marcus Welby, M.D.", "ABC"] },
        table_context: { headers: ["Year", "Actor", "Role", "Program", "Network"] }, current_predicted_entity: entity("Q169889", "American Broadcasting Company", "American broadcast television network"),
        candidate_entities: [{ ...entity("Q169889", "American Broadcasting Company", "American broadcast television network"), aliases: ["ABC"] }, entity("Q1057802", "ABC", "node js"), { ...entity("Q781365", "Australian Broadcasting Corporation", "national public broadcaster of Australia"), aliases: ["ABC"] }] } satisfies AnnotationCase;
      const ford = { ...j2, annotation_id: "recorded:Ford", column_index: 3, surface_value: "Ford", row_context: { values: ["6", "Mark Martin", "Roush Racing", "Ford", "Valvoline"] },
        table_context: { headers: ["#", "Driver", "Team", "Column 4 · header unavailable", "Sponsor"] }, current_predicted_entity: entity("Q44294", "Ford Motor Company", "American automotive company"),
        candidate_entities: [entity("Q44294", "Ford Motor Company", "American automotive company"), entity("Q11247279", "Ford", "family name"), entity("Q20827633", "Ford", "car brand owned by Ford Motor Company")] } satisfies AnnotationCase;
      const saint = { ...j2, annotation_id: "recorded:Saint", column_index: 2, surface_value: "Saint-Maurice", row_context: { values: ["Georges-Isidore Delisle", "Liberal", "Saint-Maurice"] },
        table_context: { headers: ["Column 1 · header unavailable", "Name", "Party"] }, current_predicted_entity: entity("Q3462963", "Saint-Maurice", "former federal electoral district in Quebec"),
        candidate_entities: [entity("Q3462963", "Saint-Maurice", "former federal electoral district in Quebec"), entity("Q274327", "Saint-Maurice", "commune in Val-de-Marne, France")] } satisfies AnnotationCase;
      for (const [item, contrast] of [[abc, "Australian ABC"], [ford, "car brand"], [saint, "commune"]] as const) {
        const { unmount } = render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><AiEvidenceDetective item={item} candidates={partitionCandidates(item)} inspectedId={null} onInspect={vi.fn()} onFocus={vi.fn()} /></QueryClientProvider>);
        expect(screen.getByRole("table", { name: "Competing interpretations" })).toHaveTextContent(contrast);
        expect(screen.getByLabelText("Source context")).toHaveTextContent(item.surface_value);
        expect(screen.getByRole("group", { name: "Review question" })).toHaveTextContent(`Which entity does “${item.surface_value}” refer to?`);
        unmount();
      }
    });
    it("compares both interpretations on the same evidence dimensions, one glyph per cell", async () => {
      renderLens({ questions: [question(workspace())] });
      await aiReady();
      const prompt = screen.getByRole("group", { name: "AI investigative question" });
      expect(prompt).toHaveTextContent("League or 2001 season?");
      expect(prompt.querySelector(".inv-question-bubble")).not.toContainElement(within(prompt).getByLabelText("AI-drafted question"));
      const strips = screen.getByRole("table", { name: "Competing interpretations" });
      expect(within(strips).getByRole("button", { name: "J2 League, not ruled out · not verified" })).toHaveTextContent("J2 League");
      expect(within(strips).getByRole("button", { name: "2001 J. League Division 2, not ruled out · not verified" })).toHaveTextContent("2001 season");
      expect(within(strips).getAllByRole("columnheader").map(cell => cell.textContent)).toEqual(["Evidence", "J2 League", "2001 season"]);
      expect(within(strips).getAllByRole("rowheader").map(cell => cell.textContent)).toEqual(["Season year", "Name"]);
      expect(within(strips).getByRole("button", { name: "Season year → 2001 J. League Division 2: Agrees" })).toBeInTheDocument();
      // The season says nothing about the league itself: no evidence, not agreement and not a contradiction.
      expect(within(strips).getByRole("button", { name: "Season year → J2 League: No evidence" })).toBeInTheDocument();
      // The recorded name check and the AI's reading of the same cell are one dimension.
      expect(within(strips).getAllByRole("button", { name: /^Name → J2 League/ })).toHaveLength(1);
      expect(screen.queryByRole("tab")).not.toBeInTheDocument();
    });

    it("names dimensions by what they compare and keeps AI readings distinct and inspectable", async () => {
      const item = { ...j2, table_context: { headers: ["Season", "Program", ""] } };
      const ws = workspace({ relationships: [
        { id: "program", comparator: "names_this", left: end({ label: "Program", value: "Ventforet Kofu", column: 1 }), right: end({ source: "related_entity", label: "competition" }),
          members: [{ candidate_id: "Q2001", label: "2001 J. League Division 2", value: "2001 J. League Division 2", status: "supported" }] },
        { id: "name-reading", comparator: "reading", left: end({ label: "Column 3", value: "J2 League", column: 2 }), right: end({ source: "candidate_record", label: "description" }),
          members: [{ candidate_id: "Q1", label: "J2 League", value: "recurring league", status: "unresolved" }] },
      ] });
      renderLens({ questions: [question(ws)] }, item);
      await aiReady();
      const strips = screen.getByRole("table", { name: "Competing interpretations" });
      expect(within(strips).getByRole("button", { name: "Competition → 2001 J. League Division 2: Agrees" })).toBeInTheDocument();
      expect(within(strips).getByRole("button", { name: "Competition → J2 League: No evidence" })).toBeInTheDocument();
      await userEvent.click(within(strips).getByRole("button", { name: "Name → J2 League: AI reading" }));
      expect(screen.getByText("AI interpretation only; no rule verifies this pair")).toBeInTheDocument();
    });

    it("folds the excluded population into one line instead of a branch", async () => {
      renderLens({ questions: [question(workspace())] });
      await aiReady();
      const line = screen.getByRole("button", { name: "3 excluded candidates" });
      expect(line).toHaveTextContent("3 excluded");
      expect(within(screen.getByRole("table", { name: "Competing interpretations" })).queryByText(/excluded/)).not.toBeInTheDocument();
    });

    it("reveals the rule, values and identifiers of a selected finding", async () => {
      const { onFocus } = renderLens({ questions: [question(workspace())] });
      await aiReady();
      await userEvent.click(screen.getByRole("button", { name: "Season year → 2001 J. League Division 2: Agrees" }));
      expect(onFocus).toHaveBeenLastCalledWith([0], ["Q2001"]);
      expect(screen.getByText("Source year matches the candidate's dated property")).toBeInTheDocument();
      expect(screen.getByRole("link", { name: /Q2001/ })).toHaveAttribute("href", "https://www.wikidata.org/wiki/Q2001");
      await userEvent.click(screen.getByRole("button", { name: "Season year → J2 League: No evidence" }));
      expect(screen.getByText(/Unknown: not agreement, not a contradiction/)).toBeInTheDocument();
      await userEvent.click(screen.getByRole("button", { name: "Close details" }));
      expect(screen.queryByText(/Unknown: not agreement/)).not.toBeInTheDocument();
    });

    it("states competing interpretations without a verdict, and a dimension highlights its source in View 2", async () => {
      const { onFocus } = renderLens({ questions: [question(workspace())] });
      await aiReady();
      expect(screen.getByLabelText("AI assessment")).toHaveTextContent("Competing interpretations; neither is verified.");
      await userEvent.click(screen.getByRole("button", { name: "Season year" }));
      expect(onFocus).toHaveBeenLastCalledWith([0], ["Q21", "Q18", "Q2001"]);
    });

    it("shows a grounded preference as an advisory assessment and opens its exact evidence", async () => {
      const original = workspace();
      const named = { id: "r1", comparator: "names_this" as const, left: end({ label: "Club", value: "Ventforet Kofu", column: 1 }),
        right: end({ source: "related_entity", label: "competition", entity_id: "Q999", entity_label: "Ventforet Kofu" }),
        members: [{ candidate_id: "Q2001", label: "2001 J. League Division 2", value: "2001 J. League Division 2", status: "supported" as const }] };
      const ws = workspace({ relationships: [original.relationships![0], named, ...original.relationships!.slice(2)],
        assessment: { outcome: "favors", favored_candidate_id: "Q2001", relation_ids: ["r1"], assumption: "The Club cell names a participant in this edition." } });
      const { onFocus, onInspect } = renderLens({ questions: [question(ws)] });
      await aiReady();
      const assessment = screen.getByLabelText("AI assessment");
      expect(within(assessment).getByText("Evidence favors 2001 season", { selector: "strong" })).toBeInTheDocument();
      expect(assessment).toHaveTextContent("Assumption · The Club cell names a participant in this edition.");
      expect(screen.getByLabelText("Better supported by this AI assessment")).toBeInTheDocument();
      await userEvent.click(within(assessment).getByRole("button", { name: "competition" }));
      expect(onFocus).toHaveBeenLastCalledWith([1], ["Q2001"]);
      expect(screen.getByText("The retrieved fact names this candidate")).toBeInTheDocument();
      expect(onInspect).not.toHaveBeenCalled();
    });

    it("does not display an unsupported AI preference", async () => {
      const ws = workspace({ assessment: { outcome: "favors", favored_candidate_id: "Q2001", relation_ids: [], assumption: "" } });
      renderLens({ questions: [question(ws)] });
      await aiReady();
      expect(screen.getByLabelText("AI assessment")).toHaveTextContent("neither is verified");
      expect(screen.queryByText(/Evidence favors/)).not.toBeInTheDocument();
    });

    it("shows View 1's dominant existing link without treating its count as a verdict", async () => {
      const linkedCells = { observed_count: 12, total_count: 12, current_links: [
        { id: "Q1", label: "J2 League", count: 10 }, { id: "Q2001", label: "2001 J. League Division 2", count: 2 },
      ] };
      const { request } = renderLens({ questions: [question(workspace({ assessment: { outcome: "competing", favored_candidate_id: null, relation_ids: [], assumption: "The Season cell dates this row." } }))] }, j2, linkedCells);
      await aiReady();
      expect(screen.getByLabelText("AI assessment")).toHaveTextContent("Competing interpretations");
      expect(request.mock.calls[0][0]).toMatchObject({ linked_cells: { current_links: [
        { id: "Q1", label: "J2 League", count: 10 }, { id: "Q2001", label: "2001 J. League Division 2", count: 2 },
      ] } });
    });

    it("keeps a lone remaining candidate unverified", async () => {
      const ws = workspace();
      const lone = workspace({ candidate_effect: ws.candidate_effect.map(effect => effect.candidate_id === "Q2001" ? { ...effect, group: "ruled_out" as const, status: "contradicted" as const } : effect) });
      renderLens({ questions: [question(lone)] });
      await aiReady();
      expect(screen.getByLabelText("AI assessment")).toHaveTextContent("One candidate remains; still unverified.");
      expect(screen.getByRole("button", { name: "4 excluded candidates" })).toBeInTheDocument();
    });

    it("shows at most three evidence dimensions, the same for both candidates", async () => {
      const ws = workspace();
      const pair = (id: string, comparator: "equal" | "same_name" | "check_match", column: number | null, label: string, member: string) => ({ id, comparator,
        left: end({ source: column === null ? "neighbor_rows" as const : "row_cell" as const, label, value: "x", column }), right: end({ source: "wikidata" as const, label: `p${id}` }),
        members: [{ candidate_id: member, label: member, value: "x", status: "supported" as const }] });
      const wide = workspace({ relationships: [pair("a", "equal", 0, "Season", "Q2001"), pair("b", "same_name", 1, "Club", "Q1"), pair("c", "check_match", 2, "League", "Q1"), pair("d", "equal", null, "Adjacent rows", "Q2001"), ...ws.relationships!.slice(0, 1)] });
      renderLens({ questions: [question(wide)] });
      await aiReady();
      const strips = screen.getByRole("table", { name: "Competing interpretations" });
      expect(within(strips).getAllByRole("columnheader")).toHaveLength(3);
      expect(within(strips).getAllByRole("row")).toHaveLength(4);
    });

    it("lists exclusions on demand, and a disputed exclusion returns to consideration until undone", async () => {
      renderLens({ questions: [question(workspace())] });
      await aiReady();
      await userEvent.click(screen.getByRole("button", { name: "3 excluded candidates" }));
      await userEvent.click(screen.getByRole("button", { name: /2021 J2 League/ }));
      expect(screen.getByText("excluded by a checked fact")).toBeInTheDocument();
      expect(screen.getByText("row 2001 ≠ point in time 2021")).toBeInTheDocument();
      await userEvent.click(screen.getByRole("button", { name: "Dispute this exclusion" }));
      expect(screen.getByText("reinstated by you · not verified")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Restore the exclusion" })).toBeInTheDocument();
      await userEvent.click(screen.getByRole("button", { name: "Undo reinstatements" }));
      expect(screen.getByRole("button", { name: "Dispute this exclusion" })).toBeInTheDocument();
    });

    it("offers a found entity for inspection; the reviewer still decides", async () => {
      const { onInspect } = renderLens({ questions: [question(workspace())] });
      await aiReady();
      await userEvent.click(screen.getByRole("button", { name: "2001 J. League Division 2, not ruled out · not verified" }));
      expect(onInspect).toHaveBeenCalledWith(expect.objectContaining({ entity_id: "Q2001", kg_source: "Wikidata (found by lookup)" }));
    });

    it("challenges the stated claim and asks for a different direction", async () => {
      const ws = workspace();
      const { request } = renderLens({ questions: [question(ws)] });
      await aiReady();
      await userEvent.click(screen.getByRole("button", { name: "Question this check" }));
      expect(screen.getByText(ws.challengeable_claim)).toBeInTheDocument();
      request.mockResolvedValueOnce({ annotation_id: j2.annotation_id, evidence_version: "v2", mode: "ai", rejected: 0, questions: [question(workspace({ summary_status: { ...ws.summary_status, headline: "Recurring league or edition?" } }))] });
      await userEvent.click(screen.getByRole("button", { name: "Not relevant" }));
      expect(await screen.findByRole("button", { name: "Recurring league or edition?" })).toBeInTheDocument();
    });

    it("states abstention without inventing a question", async () => {
      renderLens({ mode: "abstained", rejected: 1 });
      expect(await screen.findByText("No grounded AI question; recorded checks shown.", undefined, { timeout: 3000 })).toBeInTheDocument();
      // The recorded checks stay as the fork; no question is invented and nothing is excluded.
      expect(screen.queryByRole("button", { name: "Question this check" })).not.toBeInTheDocument();
      expect(screen.getByRole("table", { name: "Competing interpretations" })).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: /excluded candidates/ })).not.toBeInTheDocument();
    });

    it("does not present an unavailable AI response as an evidence finding", async () => {
      renderLens({ mode: "unavailable" });
      expect(await screen.findByRole("button", { name: "Retry" }, { timeout: 3000 })).toBeInTheDocument();
      expect(screen.getByRole("status")).toHaveTextContent("AI unavailable");
      expect(screen.getByLabelText("Evidence status")).toHaveTextContent("Recorded checks shown.");
    });

    it("shows an intentionally disabled AI as a quiet note, without Retry", async () => {
      for (const reason of ["policy", "not_configured"] as const) {
        renderLens({ mode: "unavailable", unavailable_reason: reason });
        expect(await screen.findByTestId("ai-off-note", {}, { timeout: 3000 })).toHaveTextContent(reason === "policy" ? "not sent to a provider" : "not configured");
        expect(screen.queryByRole("button", { name: "Retry" })).toBeNull();
        expect(screen.getByLabelText("Evidence status")).toHaveTextContent("Recorded checks shown.");
        cleanup();
      }
    });

    it("reports the validated boundary hypothesis for View 4 without showing another panel", async () => {
      const onHypothesis = vi.fn();
      const hypothesis = { column: 0, header: "Season", value: "2001", distinguishes: "season year", candidate_ids: ["Q2001"], why: "This row's Season dates the edition." };
      vi.spyOn(api, "evidenceQuestions").mockResolvedValue({ annotation_id: j2.annotation_id, evidence_version: "v1", mode: "ai", rejected: 0, questions: [{ ...question(workspace()), boundary_hypothesis: hypothesis }] });
      render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><AiEvidenceDetective item={j2} candidates={partitionCandidates(j2)} inspectedId={null} onInspect={vi.fn()} onFocus={vi.fn()} onHypothesis={onHypothesis} /></QueryClientProvider>);
      await aiReady();
      expect(onHypothesis).toHaveBeenLastCalledWith(hypothesis);
      expect(screen.queryByText(/This row's Season dates the edition/)).not.toBeInTheDocument();
    });
  });
});

describe("entityPartition", () => {
  const entity = (id: string, label: string, description = "", aliases: string[] = []): RuntimeCandidate => ({ entity_id: id, label, description, aliases, types: [], evidence: {}, kg_source: "Wikidata" });
  function caseOf(surface: string, target: number, headers: string[], values: string[], candidates: RuntimeCandidate[]): AnnotationCase {
    return { annotation_id: surface, dataset_id: "recorded", table_id: "recorded", row_index: 0, column_index: target, surface_value: surface,
      current_predicted_entity: candidates[0], candidate_entities: candidates, row_context: { values }, column_context: {}, table_context: { headers },
      risk_signals: {}, related_case_ids: [], region_ids: [], review_status: "flagged", dataset_metadata: {} };
  }

  describe("source-backed candidate partitions", () => {
    it("exposes J2 season conflicts while retaining the generic league as unknown", () => {
      const item = caseOf("J2 League", 2, ["Season", "Club", "League"], ["2001", "Ventforet Kofu", "J2 League"], [
        entity("Q3805121", "J2 League"), entity("2015", "2015 J2 League"), entity("2018", "2018 J2 League"), entity("2021", "2021 J2 League"),
      ]);
      const candidates = partitionCandidates(item);
      const dims = partitionDimensions(item, candidates);
      expect(dims.map(dimension => dimension.id)).toEqual(["name", "year"]);
      expect(candidateGroups(candidates, dims, ["name"])).toHaveLength(1);
      const groups = candidateGroups(candidates, dims, ["name", "year"]);
      expect(groups.find(group => group.states.includes("conflict"))?.candidates).toHaveLength(3);
      expect(groups.find(group => group.states.includes("unknown"))?.candidates).toHaveLength(1);
      expect(dimensionContribution(candidates, dims, ["name", "year"])).toContain("3 explicit conflicts");
    });

    it("treats ABC's absent alias as unknown and leaves the program relation for investigation", () => {
      const item = caseOf("ABC", 4, ["Year", "Actor", "Role", "Program", "Network"], ["1976 (34th)", "Ed Asner", "Axel Jordache", "Rich Man, Poor Man", "ABC"], [
        entity("Q169889", "American Broadcasting Company", "television network", ["ABC"]), entity("Q781365", "Australian Broadcasting Corporation", "national broadcaster"),
      ]);
      const candidates = partitionCandidates(item);
      const dims = partitionDimensions(item, candidates);
      expect(dims.map(dimension => dimension.id)).toEqual(["name"]);
      expect(candidateGroups(candidates, dims, ["name"])).toHaveLength(2);
      expect(dimensionContribution(candidates, dims, ["name"])).toContain("no candidate excluded");
    });

    it("does not invent type or relationship partitions in the other recorded cases", () => {
      const samples = [
        caseOf("Ford", 3, ["#", "Driver", "Team", "Make", "Sponsor"], ["97", "Kurt Busch", "Roush Racing", "Ford", "Sharpie Metallic Silver"], [entity("company", "Ford Motor Company", "automotive company", ["Ford"]), entity("brand", "Ford", "car brand")]),
        caseOf("George Reeves", 2, ["Actor", "Motion Picture", "Character"], ["Ben Affleck", "Hollywoodland", "George Reeves"], [entity("actor", "George Reeves", "American actor"), entity("pianist", "George Reeves", "English pianist")]),
        caseOf("Aligarh", 0, ["Constituency", "Member", "Party"], ["Aligarh", "Satya Pal Malik", "Janata Dal"], [entity("city", "Aligarh", "city"), entity("seat", "Aligarh Lok Sabha constituency", "constituency")]),
        caseOf("Saint-Maurice", 2, ["", "Name", "Party"], ["Georges-Isidore Delisle", "Liberal", "Saint-Maurice"], [entity("district", "Saint-Maurice", "district in Quebec"), entity("commune", "Saint-Maurice", "commune in France")]),
      ];
      for (const item of samples) {
        const candidates = partitionCandidates(item);
        const dims = partitionDimensions(item, candidates);
        expect(dims.map(dimension => dimension.id)).toEqual(["name"]);
        expect(candidateGroups(candidates, dims, ["name"]).every(group => !group.states.includes("conflict"))).toBe(true);
      }
    });

    it("does not assert a partition or NIL answer for Nami's lone current link", () => {
      const item = caseOf("Nami_face.jpg", 0, ["File"], ["Nami_face.jpg"], [entity("Q877964", "Nami", "fictional character")]);
      const candidates = partitionCandidates(item);
      expect(partitionDimensions(item, candidates).map(dimension => dimension.id)).toEqual(["name"]);
      expect(candidateGroups(candidates, partitionDimensions(item, candidates), ["name"])).toHaveLength(1);
    });

    it("does not use a target column header as type evidence without verified header provenance", () => {
      const item = caseOf("Arthropoda", 0, ["Phylum"], ["Arthropoda"], [
        { ...entity("Q1360", "Arthropoda"), types: ["Phylum"] },
        entity("Q1", "Arthropoda"),
      ]);
      expect(partitionDimensions(item, partitionCandidates(item)).map(dimension => dimension.id)).toEqual(["name"]);
      item.table_context.source_header_provenance = { verified: true };
      expect(partitionDimensions(item, partitionCandidates(item)).map(dimension => dimension.id)).toEqual(["name", "type"]);
    });
  });
});

describe("entityEvidence", () => {
  // Source rows and entity wording below are recorded in the MAmmoTab workflow screenshot and
  // docs/benchmarks/agent-repair-context-pilot/data/{payloads.jsonl,case_review_88.csv}.
  // These are visual-design stress cases, not gold labels or a benchmark result.
  function entity(id: string, label: string, description = "", aliases: string[] = []): RuntimeCandidate {
    return { entity_id: id, uri: /^Q\d+$/.test(id) ? `https://www.wikidata.org/wiki/${id}` : null, label, description, aliases, types: [], kg_source: "Wikidata", evidence: {} };
  }
  function annotation(surface: string, target: number, headers: string[], values: string[], current: RuntimeCandidate, alternative: RuntimeCandidate | null): AnnotationCase {
    return { annotation_id: `${surface}-${target}`, dataset_id: "mammotab25", table_id: "recorded-case", row_index: 0, column_index: target, surface_value: surface,
      current_predicted_entity: current, candidate_entities: alternative ? [current, alternative] : [current], row_context: { values }, column_context: {}, table_context: { headers },
      risk_signals: {}, related_case_ids: [], region_ids: [], review_status: "flagged", dataset_metadata: {} };
  }

  describe("adaptive source-to-entity evidence", () => {
    it("puts a comparable J2 League edition-year conflict ahead of shared name agreement", () => {
      const current = entity("Q3805121", "J2 League", "second level of association football in Japan");
      const alternative = entity("fixture:2021-j2", "2021 J2 League", "23rd season of the J2 League");
      const item = annotation("J2 League", 1, ["Season", "League", "Apps"], ["2001", "J2 League", "31"], current, alternative);
      const result = buildEntityEvidence(item, current, alternative);
      expect(result.visible[0].id).toBe("year");
      expect(result.visible[0].current.state).toBe("unknown");
      expect(result.visible[0].alternative.state).toBe("conflict");
      expect(result.visible.find(row => row.id === "name")?.priority).toBe("shared");
    });

    it("keeps Ford brand versus company unresolved when Make is only a suggestive header", () => {
      const current = entity("Q44294", "Ford Motor Company", "American multinational automotive company", ["Ford"]);
      const alternative = entity("Q20827633", "Ford", "car brand owned by Ford Motor Company");
      const item = annotation("Ford", 3, ["#", "Driver", "Team", "Make", "Sponsor"], ["97", "Kurt Busch", "Roush Racing", "Ford", "Sharpie Metallic Silver"], current, alternative);
      const result = buildEntityEvidence(item, current, alternative);
      expect(result.hasDistinction).toBe(false);
      expect(result.visible.map(row => row.id)).toEqual(["name"]);
      expect(result.unverified.some(row => row.id === "column")).toBe(true);
    });

    it("does not resolve two George Reeves identities from a shared name", () => {
      const current = entity("Q342537", "George Reeves", "American actor (1914–1959)");
      const alternative = entity("Q110040889", "George Reeves", "English pianist (1893-1960)");
      const item = annotation("George Reeves", 2, ["Actor", "Motion Picture", "Character"], ["Ben Affleck", "Hollywoodland", "George Reeves"], current, alternative);
      const result = buildEntityEvidence(item, current, alternative);
      expect(result.hasDistinction).toBe(false);
      expect(result.visible[0].id).toBe("name");
      expect(result.visible[0].priority).toBe("shared");
    });

    it("shows Aligarh's constituency header as one-sided lexical context, without declaring a type conflict", () => {
      const current = entity("Q201832", "Aligarh", "city in Aligarh district of Uttar Pradesh, India");
      const alternative = entity("Q371869", "Aligarh Lok Sabha constituency");
      const item = annotation("Aligarh", 0, ["Constituency", "Member", "Party"], ["Aligarh", "Satya Pal Malik", "Janata Dal"], current, alternative);
      const result = buildEntityEvidence(item, current, alternative);
      expect(result.visible[0].id).toBe("column");
      expect(result.visible[0].current.state).toBe("unknown");
      expect(result.visible[0].alternative.state).toBe("match");
      expect(result.visible.every(row => row.current.state !== "conflict" && row.alternative.state !== "conflict")).toBe(true);
    });

    it("leaves Saint-Maurice unresolved without a source location", () => {
      const current = entity("Q3462963", "Saint-Maurice", "former federal electoral district in Quebec, Canada");
      const alternative = entity("Q274327", "Saint-Maurice", "commune in Val-de-Marne, France");
      const item = annotation("Saint-Maurice", 2, ["", "Name", "Party"], ["Georges-Isidore Delisle", "Liberal", "Saint-Maurice"], current, alternative);
      const result = buildEntityEvidence(item, current, alternative);
      expect(result.hasDistinction).toBe(false);
      expect(result.visible.map(row => row.id)).toEqual(["name"]);
    });

    it("does not turn a filename and missing alternative into an asserted NIL answer", () => {
      const current = entity("Q877964", "Nami", "fictional character from One Piece");
      const item = annotation("Nami_face.jpg", 0, ["File"], ["Nami_face.jpg"], current, null);
      const result = buildEntityEvidence(item, current, null);
      expect(result.hasDistinction).toBe(false);
      expect(result.visible).toEqual([]);
      expect(result.unverified.some(row => row.id === "column")).toBe(true);
    });
  });
});

describe("evidenceQuestions", () => {
  const entity = (id: string, label: string, description: string) => ({ entity_id: id, label, description, aliases: [], types: [], evidence: {}, kg_source: "Wikidata" });
  const item: AnnotationCase = {
    annotation_id: "recorded:J2", dataset_id: "recorded", table_id: "T", row_index: 3, column_index: 2, surface_value: "J2 League",
    current_predicted_entity: entity("Q1", "J2 League", "football league"), candidate_entities: [entity("Q1", "J2 League", "football league"), entity("Q2", "2021 J2 League", "23rd season")],
    row_context: { values: ["2001", "Ventforet Kofu", "J2 League"], neighboring_rows: [["2000", "Ventforet Kofu", "J2 League"], ["2001", "Ventforet Kofu", "J2 League"], ["2002", "Ventforet Kofu", "J2 League"]], target_row_offset: 1 },
    column_context: {}, table_context: { headers: ["Season", "Club", "League"] }, risk_signals: {}, related_case_ids: [], region_ids: [], review_status: "flagged", dataset_metadata: {},
  };

  describe("evidence question request", () => {
    it("sends adjacent rows without the selected row, and the deterministic checks already shown", () => {
      const request = evidenceQuestionRequest(item, partitionCandidates(item), { observed_count: 12, total_count: 12,
        current_links: [{ id: "Q1", label: "J2 League", count: 10 }, { id: "Q2", label: "2021 J2 League", count: 2 }] });
      expect(request.neighbor_rows).toEqual([["2000", "Ventforet Kofu", "J2 League"], ["2002", "Ventforet Kofu", "J2 League"]]);
      const season = request.evidence_checks.find(check => check.label === "Season");
      expect(season).toMatchObject({ source_value: "2001", outcomes: { Q1: "unknown", Q2: "conflict" } });
      expect(request.linked_cells).toMatchObject({ observed_count: 12, linked_total: 12, current_links: [{ id: "Q1", count: 10 }, { id: "Q2", count: 2 }] });
    });
  });
});

describe("lensBaseline", () => {
  const entity = (id: string, label: string, description: string) => ({ entity_id: id, label, description, aliases: [], types: [], evidence: {}, kg_source: "Wikidata" });
  const item: AnnotationCase = {
    annotation_id: "recorded:J2", dataset_id: "recorded", table_id: "T", row_index: 3, column_index: 2, surface_value: "J2 League",
    current_predicted_entity: entity("Q1", "J2 League", "football league"), candidate_entities: [entity("Q1", "J2 League", "football league"), entity("Q2", "2021 J2 League", "23rd season")],
    row_context: { values: ["2001", "Ventforet Kofu", "J2 League"] }, column_context: {}, table_context: { headers: ["Season", "Club", "League"] },
    risk_signals: {}, related_case_ids: [], region_ids: [], review_status: "flagged", dataset_metadata: {},
  };

  describe("recorded-check baseline", () => {
    it("draws a conflicting check as a connection but never excludes a candidate", () => {
      const baseline = baselineWorkspace(item, partitionCandidates(item));
      const season = baseline.relationships?.find(relation => relation.comparator === "check_conflict");
      expect(season).toMatchObject({ left: { label: "Season check", value: "2001", column: 0 }, members: [{ candidate_id: "Q2", status: "contradicted" }] });
      expect(baseline.candidate_effect.map(effect => effect.group)).toEqual(["plausible", "plausible"]);
      expect(baseline.summary_status).toMatchObject({ remaining: 2, excluded_by_fact: 0, readiness: "not_narrowed" });
    });

    it("adds a recorded check to the AI workspace only for an attribute the AI did not compare", () => {
      const baseline = baselineWorkspace(item, partitionCandidates(item));
      const season = baseline.relationships!.find(relation => relation.comparator === "check_conflict")!;
      const comparedSeason = { ...baseline, relationships: [{ ...season, id: "ai", comparator: "differs" as const, left: { ...season.left, source: "row_cell" as const, label: "Season" } }] };
      expect(withRecordedChecks(comparedSeason, baseline).relationships!.some(relation => relation.left.label === "Season check")).toBe(false);
      expect(withRecordedChecks({ ...baseline, relationships: [] }, baseline).relationships!.some(relation => relation.left.label === "Season check")).toBe(true);
    });
  });
});
