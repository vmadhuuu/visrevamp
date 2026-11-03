import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../../services/api";
import { mockPlannerApi, plans, renderGoverned } from "../../test/referencePlanFixtures";
import { boundaryDevelopmentRegion as developmentRegion } from "../../test/developmentFixture";
import { EvidenceWorkbench } from "./EvidenceWorkbench";

afterEach(() => vi.restoreAllMocks());

const props = { correction: null, readOnly: false, onCorrection: vi.fn() };

describe("View 3 workflows", () => {
  it("is unchanged for ordinary regions: no tabs, entity correction only", () => {
    vi.spyOn(api, "evidenceQuestions").mockReturnValue(new Promise(() => undefined));
    render(<QueryClientProvider client={new QueryClient()}><EvidenceWorkbench item={developmentRegion.cases[0]} {...props} /></QueryClientProvider>);
    expect(screen.queryByRole("tablist")).toBeNull();
    expect(screen.getByRole("button", { name: "Keep current" })).toBeEnabled();
  });

  it("opens on the decision menu and form; entity correction opens from a link and is unchanged", async () => {
    vi.spyOn(api, "evidenceQuestions").mockReturnValue(new Promise(() => undefined));
    mockPlannerApi("wall-street", plans.wallStreetSaved, plans.wallStreetCleanconllPreview);
    const item = { ...developmentRegion.cases[0], dataset_metadata: { occurrence_id: "aida:1008:0", working_annotation_label: "Working (AIDA)" } };
    renderGoverned(<EvidenceWorkbench item={item} {...props} />, "wall-street", "aida:1008:0");
    expect(screen.queryByRole("tablist")).toBeNull();
    expect(await screen.findByTestId("decision-menu")).toBeInTheDocument();
    expect(await screen.findByTestId("authority-decision-panel")).toBeInTheDocument();
    await userEvent.click(screen.getByTestId("open-entity-correction"));
    expect(screen.getByText("Working (AIDA)")).toBeInTheDocument();
    expect(screen.queryByTestId("authority-decision-panel")).toBeNull();
    // The entity-correction view's own Keep current (the decision bar has one too).
    await userEvent.click(within(screen.getByTestId("entity-diagnosis")).getByRole("button", { name: "Keep current" }));
    expect(props.onCorrection).toHaveBeenCalledWith("keep", expect.anything(), "current");
    // Any action in the menu returns to the decision form.
    await userEvent.click(screen.getByTestId("decision-action-defer"));
    expect(await screen.findByTestId("authority-decision-panel")).toBeInTheDocument();
    expect(screen.queryByText("Working (AIDA)")).toBeNull();
  });
});
