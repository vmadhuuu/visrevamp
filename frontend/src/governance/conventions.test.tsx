/**
 * Annotation conventions across the views: the human states intent (View 3 A), decisions may cite an
 * authorized convention (View 3 B), the planner previews the decisions (View 4), and the intent is
 * shown beside the source (View 2) and in the queue (View 1). Recorded text never executes on its
 * own: writing or authorizing a convention previews, plans and saves no decision.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import mammotabDataset from "../../../backend/app/reference_planner/fixtures/datasets/mammotab.json";
import losAngeles from "../../../backend/app/reference_planner/fixtures/mammotab-los-angeles.json";
import { referencePlanApi } from "../services/referencePlanApi";
import { caseSummaries, convention, mockPlannerApi, plans, renderGoverned, savedDecision } from "../test/referencePlanFixtures";
import type { AnnotationCase, PlanCase, PlanDataset, ReferenceDecision, RepairPlan } from "../types";
import { AnnotationIntent, AuthorityDecisionPanel } from "../views/evidence-workbench/EvidenceWorkbench";
import { GovernanceOverview } from "../views/opportunity-overview/OpportunityOverview";
import { ConsequenceOverlay } from "../views/petal-graph/consequence/ConsequenceOverlay";
import { ReferenceEvidenceStrip } from "../views/source-context/SourceContextExplorer";
import { citable, intentOf } from "./convention";
import { currentLabel } from "./model";
import { GovernanceProvider } from "./GovernanceContext";

afterEach(() => vi.restoreAllMocks());

const draft = convention();
const authorized = convention({ id: "conv_ok", version: 2, status: "authorized", state: "authorized" });

describe("convention model", () => {
  it("lets a decision cite only an authorized convention, and names the intent behind decisions", () => {
    const referenced = convention({ id: "conv_x", status: "authorized", state: "referenced", implemented_by: ["dec_1"] });
    expect(citable([draft, authorized, referenced, convention({ id: "conv_r", status: "retracted", state: "retracted" })]).map((item) => item.id))
      .toEqual(["conv_ok", "conv_x"]);
    const cites = savedDecision({ kind: "defer", scope: { kind: "annotation", occurrence_ids: ["a"] }, rationale: "r", convention_id: "conv_x" });
    const oneOff = savedDecision({ kind: "defer", scope: { kind: "annotation", occurrence_ids: ["b"] }, rationale: "r" });
    expect(intentOf([cites, oneOff, cites], [draft, referenced])).toEqual({ cited: [referenced], uncited: 1 });
  });
});

describe("View 3 · A Annotation intent, B Repair decision (text)", () => {
  it("records a written convention as a draft only: no preview, plan or decision call", async () => {
    const api = mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview);
    const create = vi.spyOn(referencePlanApi, "createConvention").mockResolvedValue(draft);
    renderGoverned(<><AnnotationIntent /><AuthorityDecisionPanel /></>, "wall-street", "aida:1008:0");
    const user = userEvent.setup();
    // No convention yet: View 3 opens on the composer.
    expect(await screen.findByTestId("example-builder")).toBeInTheDocument();
    expect(screen.getByTestId("annotation-intent")).toHaveTextContent("How should these mentions be annotated?");
    await user.click(screen.getByTestId("write-convention"));
    await user.type(screen.getByLabelText("Convention statement"), "Wall Street means the markets");
    await user.type(screen.getByLabelText("Authority"), "guideline §4");
    await user.click(screen.getByTestId("save-convention"));
    await waitFor(() => expect(create).toHaveBeenCalledWith("wall-street", expect.objectContaining({ statement: "Wall Street means the markets", authority: "guideline §4" })));
    expect(await screen.findByText(/saved as a draft/)).toHaveTextContent("nothing is planned or applied");
    // Only the saved plan is (re)loaded: no draft decision was ever previewed.
    expect(api.preview.mock.calls.every(([, body]) => body.draft_decisions.length === 0)).toBe(true);
    expect(api.create).not.toHaveBeenCalled();
  });

  it("shows a draft as text only, which cannot be cited until authorized", async () => {
    mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview, [], [draft]);
    const authorize = vi.spyOn(referencePlanApi, "authorizeConvention").mockResolvedValue(authorized);
    renderGoverned(<><AnnotationIntent /><AuthorityDecisionPanel /></>, "wall-street", "aida:1008:0");
    const user = userEvent.setup();
    const card = await screen.findByTestId("convention-conv_test");
    expect(within(card).getByTestId("convention-state")).toHaveTextContent("Draft · text only");
    expect(card).toHaveTextContent("guideline §4");
    // Section B: a draft is not offered as a convention to implement.
    await user.click(within(await screen.findByRole("radiogroup", { name: "Entity" })).getAllByTestId("entity-card")[1]);
    const select = screen.getByLabelText("Convention this decision implements");
    expect(within(select).getAllByRole("option").map((option) => option.textContent)).toEqual(["No convention: a one-off decision"]);
    expect(screen.getByTestId("decision-convention")).toHaveTextContent("authorize one in A first");
    await user.click(within(card).getByTestId("authorize-conv_test"));
    expect(authorize).toHaveBeenCalledWith("conv_test", expect.objectContaining({ expected_version: 1 }));
  });

  it("lets a decision cite an authorized convention; the preview and the saved decision carry the citation", async () => {
    const api = mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview, [], [authorized]);
    renderGoverned(<><AnnotationIntent /><AuthorityDecisionPanel /></>, "wall-street", "aida:1008:0");
    const user = userEvent.setup();
    // The authorized convention is the adopted one: its authorized text, with its reading below.
    const adopted = await screen.findByTestId("convention-conv_ok");
    expect(adopted).toHaveAttribute("data-state", "authorized");
    expect(within(adopted).getByTestId("convention-state")).toHaveTextContent("Authorized");
    expect(adopted).toHaveTextContent(/text v\d/);
    await user.click(within(await screen.findByRole("radiogroup", { name: "Entity" })).getAllByTestId("entity-card")[1]);
    await user.type(screen.getByLabelText("Rationale"), "the guideline names the markets");
    await user.selectOptions(screen.getByLabelText("Convention this decision implements"), "conv_ok");
    expect(screen.getByTestId("decision-implements")).toHaveTextContent("implements ““Wall Street” names");
    await user.click(screen.getByTestId("preview-reference-decision"));
    await waitFor(() => expect(api.preview).toHaveBeenLastCalledWith("wall-street", { draft_decisions: [expect.objectContaining({ convention_id: "conv_ok" })] }));
    await user.click(await screen.findByTestId("save-reference-decision"));
    await waitFor(() => expect(api.create).toHaveBeenCalledWith("wall-street", expect.objectContaining({ convention_id: "conv_ok" })));
  });
});

/** A real MAmmoTab table case (genuine headers) with one saved decision citing a referenced convention. */
function renderTableCase() {
  const planCase = losAngeles as unknown as PlanCase;
  const [first] = planCase.occurrences;
  const decision: ReferenceDecision = savedDecision({ kind: "confirm_current", scope: { kind: "annotation", occurrence_ids: [first.id] },
    rationale: "the column header says City", convention_id: "conv_city" }, { id: "dec_city" });
  const referenced = convention({ id: "conv_city", case_id: planCase.id, statement: "In a City column, “Los Angeles” is the city, not a team.",
    applies_when: "column header City", status: "authorized", state: "referenced", implemented_by: ["dec_city"] });
  const plan: RepairPlan = {
    case_id: planCase.id, decisions: { dec_city: 1 }, warnings: [], fingerprint: "test", committed: false,
    counts: { changed: 0, retained: planCase.occurrences.length, blocked: 0, conflicting: 0, unresolved: 0 },
    scope_members: { dec_city: { in: [first.id], excluded: [], stopped: [] } }, reach: { dec_city: { in: 1, excluded: 0, stopped: 0 } },
    outcomes: planCase.occurrences.map((occurrence) => ({ occurrence_id: occurrence.id, status: "retained", current: currentLabel(planCase, occurrence),
      proposed: currentLabel(planCase, occurrence), reason: "", decided_by: occurrence.id === first.id ? ["dec_city"] : [], conflicting: [], blocked: [], dispute: {} })),
  } as unknown as RepairPlan;
  vi.spyOn(referencePlanApi, "case").mockResolvedValue(planCase);
  vi.spyOn(referencePlanApi, "decisions").mockResolvedValue([decision]);
  vi.spyOn(referencePlanApi, "preview").mockResolvedValue(plan);
  vi.spyOn(referencePlanApi, "conventions").mockResolvedValue([referenced]);
  vi.spyOn(referencePlanApi, "datasets").mockResolvedValue([mammotabDataset as unknown as PlanDataset]);
  vi.spyOn(referencePlanApi, "cases").mockResolvedValue([]);
  vi.spyOn(referencePlanApi, "contextMap").mockResolvedValue({ dataset_id: "mammotab", available: false });
  const cases = planCase.occurrences.map((occurrence, index) => ({ annotation_id: `reference-plan:${occurrence.id}`, table_id: `reference-plan:${occurrence.document_id}`,
    row_index: index, column_index: 1, surface_value: occurrence.surface, dataset_id: "reference-planner-mammotab",
    dataset_metadata: { occurrence_id: occurrence.id, reference_plan_case: planCase.id } }) as unknown as AnnotationCase);
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <GovernanceProvider caseId={planCase.id} selectedCase={cases[0]} onSelectOccurrence={vi.fn()}>
        <ReferenceEvidenceStrip /><AnnotationIntent /><AuthorityDecisionPanel />
        <ConsequenceOverlay cases={cases} selectedCaseId={cases[0].annotation_id} onCaseSelect={vi.fn()} />
      </GovernanceProvider>
    </QueryClientProvider>,
  );
}

describe("Views 2-4 on a genuine-header table", () => {
  it("shows the same convention beside the cell, as referenced by its decision, and as the intent View 4 evaluates", async () => {
    renderTableCase();
    expect(await screen.findByTestId("cell-source")).toHaveTextContent("in column City");
    const beside = await screen.findByTestId("view2-conventions");
    expect(beside).toHaveTextContent("In a City column");
    expect(within(beside).queryByTestId("convention-state")).toBeNull();  // View 2 shows no state badge (it read as an approved repair)
    expect(beside.querySelector("[data-state]")).toHaveAttribute("data-state", "referenced");  // the state is still carried
    const card = screen.getByTestId("annotation-intent");
    expect(card).toHaveTextContent("cited by dec_city");
    expect(await screen.findByTestId("cites-convention")).toHaveTextContent("In a City column");
    const intent = await screen.findByTestId("overlay-intent");
    expect(intent).toHaveTextContent("Intent: “In a City column");
    expect(intent).toHaveAttribute("data-cited", "1");
    // No compliance score: only the planner's outcome counts and the decisions behind them.
    expect(screen.getByTestId("consequence-overlay")).not.toHaveTextContent(/complian/i);
  });
});

describe("View 1", () => {
  it("marks the populations that have a convention, by the furthest state reached", async () => {
    mockPlannerApi("england", plans.wallStreetSaved, plans.wallStreetSaved);
    vi.spyOn(referencePlanApi, "cases").mockResolvedValue(caseSummaries().map((item) =>
      item.id === "osce" ? { ...item, convention_states: { draft: 1, referenced: 1 } } : item.id === "england" ? { ...item, convention_states: { draft: 1 } } : item));
    renderGoverned(<GovernanceOverview />, "england", "aida:1054:0");
    expect(within(await screen.findByTestId("population-osce")).getByTestId("item-convention")).toHaveAttribute("data-state", "referenced");
    expect(within(screen.getByTestId("population-england")).getByTestId("item-convention")).toHaveAttribute("data-state", "draft");
    expect(within(screen.getByTestId("population-washington")).queryByTestId("item-convention")).toBeNull();
  });
});
