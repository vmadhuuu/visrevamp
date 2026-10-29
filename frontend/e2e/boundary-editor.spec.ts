import { expect, test, type Page } from "@playwright/test";
import { boundaryInferenceFixture } from "../src/test/boundaryInferenceFixture";
import type { BoundaryTeachingWitness, RepairBoundary } from "../src/types";
import { boundaryDevelopmentRegion } from "../src/test/developmentFixture";

const screenshotDirectory = "../docs/screenshots/boundary-archipelago";

function installBoundaryApi(page: Page, populationSize = 24) {
  let boundary: RepairBoundary | null = null;
  const versions: RepairBoundary[] = [];

  return page.route(/^https?:\/\/[^/]+\/api\//, async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;

    if (path === `/api/risk-regions/${boundaryDevelopmentRegion.id}`) {
      await route.fulfill({ json: boundaryDevelopmentRegion });
      return;
    }

    if (path === "/api/boundary-interaction-events" && request.method() === "POST") {
      const body = request.postDataJSON();
      await route.fulfill({ status: 201, json: { ...body, id: `interaction-${Date.now()}`, received_at: body.timestamp } });
      return;
    }

    if (path === "/api/repair-boundaries" && request.method() === "POST") {
      const body = request.postDataJSON() as Omit<RepairBoundary, "id" | "membership" | "boundary_version" | "created_at" | "updated_at" | "status" | "provenance_events">;
      const included = [...new Set(body.explicitly_included_ids)].sort();
      const excluded = [...new Set(body.explicitly_excluded_ids)].sort();
      const deferred = body.deferred_ids;
      const undecided = boundaryDevelopmentRegion.case_ids.filter((id) => !included.includes(id) && !excluded.includes(id) && !deferred.includes(id)).sort();
      boundary = {
        ...body,
        id: "boundary-fixture",
        state_semantics_version: 2,
        membership: {
          included,
          excluded,
          deferred,
          undecided,
          ambiguous: [],
        },
        boundary_version: 1,
        created_at: "2026-08-16T00:00:00Z",
        updated_at: "2026-08-16T00:01:00Z",
        status: "draft",
        provenance_events: [],
      };
      versions.push(boundary);
      await route.fulfill({ status: 201, json: boundary });
      return;
    }

    if (path === "/api/consequence-projections") {
      // Explicit UI composition fixture, never evaluation results or inference.
      const body = request.postDataJSON();
      const included: string[] = body.authorized_include_ids;
      const excluded: string[] = body.authorized_exclude_ids;
      const deferred: string[] = body.explicitly_deferred_ids;
      const target = body.proposed_correction.decision === "nil" ? null : body.proposed_correction.proposed_entity?.entity_id ?? body.proposed_correction.current_entity?.entity_id;
      const unchanged = included.filter(id => boundaryDevelopmentRegion.cases.find(item => item.annotation_id === id)?.current_predicted_entity?.entity_id === target);
      const changed = included.filter(id => !unchanged.includes(id));
      const unreviewed = boundaryDevelopmentRegion.case_ids.filter(id => !included.includes(id) && !excluded.includes(id) && !deferred.includes(id));
      const metric = (value: number) => ({ value, basis: "computed" });
      const coverage = { count: metric(included.length + excluded.length), fraction: metric((included.length + excluded.length) / 24) };
      await route.fulfill({ json: {
        would_change: metric(changed.length), unchanged: metric(unchanged.length), exceptions: metric(excluded.length), explicitly_deferred: metric(deferred.length), unreviewed: metric(unreviewed.length),
        would_change_annotation_ids: changed, unchanged_annotation_ids: unchanged, exception_annotation_ids: excluded, explicitly_deferred_annotation_ids: deferred, unreviewed_annotation_ids: unreviewed,
        divergent_label: metric(0), nil_mismatch: metric(0), annotator_disagree: metric(0), divergent_label_annotation_ids: [], nil_mismatch_annotation_ids: [], annotator_disagree_annotation_ids: [],
        similarity_spread: { minimum: metric(0), median: metric(0), maximum: metric(0) }, trusted_coverage_current: coverage, trusted_coverage_projected: coverage, trusted_coverage_corpus_current: coverage, trusted_coverage_corpus_projected: coverage,
        verification_calls: metric(0), compute_cost: metric(0), computation_cost_method: "UI fixture; no provider calls", population: { count: metric(24), definition: "Explicit UI fixture" },
      } }); return;
    }

    if (path === "/api/boundary-proposals" && request.method() === "POST") {
      const body = request.postDataJSON();
      // Explicit UI fixtures, not model predictions or an inference benchmark.
      const cases = [...boundaryDevelopmentRegion.cases, ...Array.from({ length: Math.max(0, populationSize - 24) }, (_, i) => ({ ...boundaryDevelopmentRegion.cases[0], annotation_id: `spectrum-fixture-${i}`, table_id: `fixture-table-${i}`, row_index: i }))];
      const ids = cases.map(item => item.annotation_id);
      const inference = boundaryInferenceFixture(ids, body, ids.map((_, index) => index % 3 === 0 ? "likely_include" : index % 3 === 1 ? "likely_exclude" : "unresolved"));
      inference.inspection_cases = cases;
      inference.inspection_version = "illustrative-ui-fixture-not-a-benchmark";
      for (const node of inference.nodes) {
        const root = node.include_support ? body.positive_example_ids[0] : node.exclude_support ? body.counterexample_ids[0] : null;
        if (!root) continue;
        const witness: BoundaryTeachingWitness = { teaching_case_id: root, path_case_ids: node.case_id === root ? [root] : [node.case_id, root], connection_strength: 1, first_hop_channels: node.case_id === root ? {} : { semantic: 0.86, schema: 0.9, candidate: 0.18, prediction: 0.5, lexical: 1 }, leading_channels: node.case_id === root ? [] : ["semantic", "schema"] };
        if (node.include_support) node.supporting_witness = witness;
        else node.counterexample_witness = witness;
      }
      await route.fulfill({
        status: 201,
        json: {
          inference,
          id: "proposal-fixture",
          region_id: boundaryDevelopmentRegion.id,
          boundary_id: body.boundary_id,
          boundary_version: body.boundary_version,
          working_state_fingerprint: "0123456789abcdef",
          repair_action: body.repair_action,
          suggestions: boundaryDevelopmentRegion.case_ids.map((caseId, index) => ({
            case_id: caseId,
            suggestion: index % 3 === 0 ? "likely_include" : index % 3 === 1 ? "likely_exclude" : "unresolved",
            positive_similarity: index % 3 === 0 ? 0.8 : 0.3,
            negative_similarity: index % 3 === 1 ? 0.8 : 0.3,
            margin: index % 3 === 2 ? 0 : 0.5,
            reason: "Deterministic fixture proposal",
            similarity_components: { semantic: 0.6 },
          })),
          generated_from_positive_examples: body.positive_example_ids,
          generated_from_counterexamples: body.counterexample_ids,
          conditions_used: body.contextual_conditions,
          algorithm_version: "conservative-context-graph-v2",
          parameters: {},
          generated_at: "2026-08-25T00:00:00Z",
        },
      });
      return;
    }

    if (path === "/api/boundary-teaching/next") {
      const recommendation = { case_id: boundaryDevelopmentRegion.case_ids[2], suggestion: "unresolved", score: .8, components: { uncertainty: .9, influence: 1, representativeness: .8, diversity: .4 }, reason: "Representative of 12 unresolved neighbors", explanations: ["Representative of 12 unresolved neighbors"] };
      await route.fulfill({ json: { base_result_key: "shared-graph-result", graph_key: "phase2-graph", query_version: "boundary-query-v1", configuration: {}, recommendation, rankings: [recommendation], authorized_fallback: false, excluded_counts: {}, message: recommendation.reason, runtime_ms: 1 } });
      return;
    }
    if (path === "/api/boundary-teaching/preview") {
      const body = request.postDataJSON();
      const outcome = { result_key: "temporary-fixture", counts: { likely_include: 12, likely_exclude: 0, unresolved: 12 }, transition_counts: { likely_include: 4, likely_exclude: 0, unresolved: 0 }, remaining_unresolved: 12, proposals_changed: 4, changed_case_ids: [body.case_id, boundaryDevelopmentRegion.case_ids[5], boundaryDevelopmentRegion.case_ids[8], boundaryDevelopmentRegion.case_ids[11]], inference_ms: 3 };
      await route.fulfill({ json: { base_result_key: "shared-graph-result", graph_key: "phase2-graph", case_id: body.case_id, supporting: outcome, counterexample: { ...outcome, counts: { likely_include: 8, likely_exclude: 4, unresolved: 12 }, transition_counts: { likely_include: 0, likely_exclude: 4, unresolved: 0 } }, material_change_definition: "Category changes in explicit UI fixtures, not inference performance", runtime_ms: 6 } });
      return;
    }

    if (path.endsWith("/versions")) {
      await route.fulfill({ json: versions });
      return;
    }

    if (path.endsWith("/provenance")) {
      await route.fulfill({
        json: boundary ? [{
          id: "event-1",
          boundary_id: boundary.id,
          boundary_version: 1,
          event_type: "created",
          actor: "boundary-editor-user",
          timestamp: boundary.updated_at,
          before_state: null,
          after_state: {},
          reason: "Created in the repair-boundary editor",
          metadata: {},
        }] : [],
      });
      return;
    }

    if (path === "/api/repair-boundaries/boundary-fixture" && boundary) {
      await route.fulfill({ json: boundary });
      return;
    }

    await route.fulfill({ status: 404, json: { detail: `No fixture for ${request.method()} ${path}` } });
  });
}

test.use({ viewport: { width: 1920, height: 1080 } });

test("teaches and saves a dataset-independent repair boundary", async ({ page }) => {
  const executionRequests: string[] = [];
  page.on("request", (request) => { if (request.method() === "POST" && /\/(apply|undo)$/.test(new URL(request.url()).pathname)) executionRequests.push(request.url()); });
  await installBoundaryApi(page);
  await page.goto(`/?region=${boundaryDevelopmentRegion.id}`);

  await expect(page.getByTestId("semantic-context-map")).toBeVisible();
  await expect(page.getByTestId("semantic-context-map")).toHaveAccessibleName(/selected review task/);
  await expect(page.getByText("Choose the intended entity first")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  expect(await page.evaluate(() => document.documentElement.scrollHeight <= window.innerHeight)).toBe(true);
  const panels = await page.getByTestId("decision-boundary-region").evaluate((element) => [...element.children].map((child) => {
    const bounds = child.getBoundingClientRect();
    return { width: bounds.width, right: bounds.right, bottom: bounds.bottom };
  }));
  expect(panels[0].width).toBeGreaterThanOrEqual(220);
  expect(await page.getByTestId("boundary-inspection-panel").evaluate(element => element.getBoundingClientRect().width)).toBeGreaterThanOrEqual(390);
  const mapBounds=await page.getByTestId("repair-context-view").boundingBox();
  const queueBounds=await page.getByTestId("review-queue").boundingBox();
  const decisionBounds=await page.getByTestId("decision-boundary-region").boundingBox();
  const tableBounds=await page.getByTestId("table-context-panel").boundingBox();
  const sourceViewportBounds=await page.getByTestId("source-context-viewport").boundingBox();
  const sourceTableBounds=await page.getByTestId("source-context-table").boundingBox();
  const inspectorBounds=await page.getByTestId("boundary-inspection-panel").boundingBox();
  expect(mapBounds!.width).toBeGreaterThanOrEqual(390);
  expect(queueBounds!.width).toBeGreaterThanOrEqual(218);
  expect(await page.getByTestId("review-queue").evaluate(element=>element.scrollWidth<=element.clientWidth)).toBe(true);
  expect(Math.abs(mapBounds!.height-decisionBounds!.height)).toBeLessThanOrEqual(1);
  expect(tableBounds!.x).toBe(mapBounds!.x);
  expect(tableBounds!.width).toBeGreaterThan(mapBounds!.width+decisionBounds!.width);
  expect(tableBounds!.y).toBeGreaterThanOrEqual(mapBounds!.y+mapBounds!.height);
  expect(sourceTableBounds!.width).toBeGreaterThanOrEqual(sourceViewportBounds!.width-4);
  expect(inspectorBounds!.x).toBeGreaterThan(mapBounds!.x+mapBounds!.width);
  expect(inspectorBounds!.width).toBeGreaterThanOrEqual(510);
  expect(inspectorBounds!.y).toBe(mapBounds!.y);
  for (const panel of panels) {
    expect(panel.right).toBeLessThanOrEqual(1920);
    expect(panel.bottom).toBeLessThanOrEqual(1080);
  }
  await page.setViewportSize({width:1440,height:1080});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
  for(const testId of ["repair-boundary-panel","consequence-progress-panel"]){
    const bounds=await page.getByTestId(testId).boundingBox();
    expect(bounds!.x+bounds!.width).toBeLessThanOrEqual(1440);
  }
  expect(await page.getByTestId("review-queue").evaluate(element=>element.scrollWidth<=element.clientWidth)).toBe(true);
  await page.screenshot({path:`${screenshotDirectory}/responsive-1440.png`});
  await page.setViewportSize({width:1920,height:1080});
  await page.screenshot({ path: `${screenshotDirectory}/region-view.png` });

  await page.getByTestId("pattern-case-tough-artur").click();
  await expect(page.getByTestId("table-context")).toContainText("Artur Rasi-zadə");
  await expect(page.getByRole("cell", { name: "New Azerbaijan Party", exact: true })).toBeVisible();
  await page.screenshot({ path: `${screenshotDirectory}/contextual-inspection.png` });

  await page.getByTestId("pattern-case-mammo-ourimbah").click();
  await page.getByRole("button", { name: "Keep current", exact: true }).click();
  await page.getByText("Advanced", { exact: true }).click();
  await expect(page.getByTestId("boundary-inspection-panel")).toBeVisible();
  await expect(page.getByTestId("human-boundary-summary")).toHaveAccessibleName(/0 included, 0 excluded, 0 deferred, 24 undecided/);
  await expect(page.getByTestId("entity-candidates-panel")).toBeVisible();
  await page.getByRole("button", { name: "Include", exact: true }).click();
  await page.getByRole("button", { name: "Use as supporting example", exact: true }).click();
  await page.getByTestId("pattern-case-mammo-ford").click();
  await page.getByRole("button", { name: "Exclude", exact: true }).click();
  await page.getByRole("button", { name: "Use as counterexample", exact: true }).click();
  await page.getByTestId("pattern-case-bio-quercus").click();
  await page.getByTestId("pattern-case-bio-amanita").click({ modifiers: ["Shift"] });
  await page.getByRole("complementary").getByRole("button", { name: "Defer", exact: true }).click();
  await expect(page.getByTestId("propose-scope")).toBeEnabled();
  await page.getByTestId("propose-scope").click();
  await expect(page.getByTestId("proposal-composition")).toBeVisible();
  await expect(page.getByText("Unsaved")).toBeVisible();
  await page.getByTestId("semantic-cluster-fixture-organization-context").press("Enter");
  await expect(page.getByRole("button", { name: "Accept in pattern" })).toBeEnabled();
  const authorizationBeforePreview = await page.getByTestId("human-boundary-summary").getAttribute("aria-label");
  await page.getByRole("button", { name: "Accept in pattern" }).click();
  await expect(page.getByRole("status", { name: "Preview proposal acceptance" })).toBeVisible();
  await expect(page.getByTestId("human-boundary-summary")).toHaveAttribute("aria-label", authorizationBeforePreview!);
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(page.getByTestId("human-boundary-summary")).toHaveAttribute("aria-label", authorizationBeforePreview!);
  await page.getByRole("button", { name: "Accept in pattern" }).click();
  await page.getByRole("button", { name: "Confirm acceptance" }).click();
  await expect(page.getByTestId("human-authorized-excluded")).toContainText("3");
  await expect(page.getByTestId("teaching-counter-count")).toContainText("1");
  await expect(page.getByTestId("spectrum-case-mammo-ford")).toHaveAttribute("data-authorization", "excluded");
  await expect(page.getByTestId("spectrum-case-mammo-ford")).toHaveAttribute("data-teaching", "counterexample");

  const fixedBoundaryContent = page.getByTestId("repair-boundary-fixed-content");
  expect(await fixedBoundaryContent.evaluate((element) => element.scrollHeight <= element.clientHeight)).toBe(true);
  expect(await fixedBoundaryContent.evaluate((element) => element.scrollWidth <= element.clientWidth)).toBe(true);
  expect(await page.getByTestId("repair-boundary-panel").evaluate((element) => element.scrollHeight <= element.clientHeight)).toBe(true);
  expect(await page.getByTestId("repair-boundary-panel").evaluate((element) => element.scrollWidth <= element.clientWidth)).toBe(true);
  await page.mouse.move(10, 10);
  await page.screenshot({ path: `${screenshotDirectory}/boundary-editing.png` });

  await page.getByRole("button", { name: "Save boundary version" }).click();
  await expect(page.getByText("Scope saved as boundary version 1. No repair was executed.")).toBeVisible();
  await expect(page.getByText("draft · v1")).toBeVisible();
  await page.screenshot({ path: `${screenshotDirectory}/saved-boundary.png` });
  expect(executionRequests).toEqual([]);
});

test("Boundary Spectrum inspects independent states and coordinates existing views", async ({ page }) => {
  const executions: string[] = [];
  page.on("request", request => { if (/\/(apply|undo)$/.test(new URL(request.url()).pathname)) executions.push(request.url()); });
  await installBoundaryApi(page);
  await page.goto(`/?region=${boundaryDevelopmentRegion.id}`);
  const panel = page.getByTestId("boundary-inspection-panel");
  await expect(panel).toContainText("Choose an intended entity in View 4 to inspect its repair boundary.");
  await panel.screenshot({ path: "../docs/screenshots/boundary-flow/before-repair.png" });
  const [supporting, counterexample, , selected] = boundaryDevelopmentRegion.case_ids;
  await page.getByTestId(`pattern-case-${supporting}`).click();
  await page.getByRole("button", { name: "Keep current", exact: true }).click();
  await page.getByText("Advanced", { exact: true }).click();
  await page.getByRole("button", { name: "Use as supporting example", exact: true }).click();
  await expect(page.getByTestId(`spectrum-case-${supporting}`)).toHaveAttribute("data-teaching", "positive_example");
  await page.getByRole("button", { name: "Exclude", exact: true }).click();
  await expect(page.getByTestId(`spectrum-case-${supporting}`)).toHaveAttribute("data-authorization", "excluded");
  await expect(page.getByTestId(`spectrum-case-${supporting}`)).toHaveAttribute("data-suggestion", "likely_include");
  await page.getByTestId(`spectrum-case-${counterexample}`).click();
  await page.getByRole("button", { name: "Use as counterexample", exact: true }).click();
  await expect(page.getByTestId(`spectrum-case-${counterexample}`)).toHaveAttribute("data-teaching", "counterexample");
  await expect(page.getByTestId(`spectrum-case-${counterexample}`)).toHaveAttribute("data-authorization", "undecided");
  await expect(page.getByTestId(`spectrum-case-${counterexample}`)).toHaveAttribute("data-suggestion", "likely_exclude");
  const before = await page.getByTestId("human-boundary-summary").getAttribute("aria-label");
  await page.getByTestId(`spectrum-case-${selected}`).press("Enter");
  await expect(page.getByTestId("table-context")).toHaveAttribute("data-selected-case-id", selected);
  await expect(page.getByTestId("table-context").locator('tr[aria-current="true"]')).toHaveAttribute("data-case-id", selected);
  await expect(page.getByTestId(`pattern-case-${selected}`)).toHaveAttribute("data-primary-selected", "true");
  await expect(page.getByTestId("repair-boundary-panel")).toHaveAttribute("data-selected-case-id", selected);
  await expect(page.getByTestId("human-boundary-summary")).toHaveAttribute("aria-label", before!);
  await page.getByText("Why this proposal?", { exact: true }).click();
  await expect(page.getByTestId("spectrum-case-details")).toContainText("semantic row context and schema context");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth && document.documentElement.scrollHeight <= window.innerHeight)).toBe(true);
  expect(await panel.evaluate(element => element.scrollWidth <= element.clientWidth && element.scrollHeight <= element.clientHeight)).toBe(true);
  await panel.screenshot({ path: "../docs/screenshots/boundary-flow/spectrum.png" });
  await page.screenshot({ path: "../docs/screenshots/boundary-flow/coordinated-workspace.png" });
  expect(executions).toEqual([]);
});

test("Boundary Spectrum renders 561 inspectable cases without changing authorization scope", async ({ page }, testInfo) => {
  await installBoundaryApi(page, 561);
  await page.goto(`/?region=${boundaryDevelopmentRegion.id}`);
  await page.getByRole("button", { name: "Keep current", exact: true }).click();
  await page.getByText("Advanced", { exact: true }).click();
  await page.getByRole("button", { name: "Use as supporting example", exact: true }).click();
  await expect(page.locator('[data-testid^="spectrum-case-"][data-suggestion]')).toHaveCount(561);
  // Actual browser timing on explicit UI stress fixtures, not an inference benchmark.
  const measurement = await page.evaluate(async () => {
    const started = performance.now();
    document.querySelector('[data-testid="spectrum-case-spectrum-fixture-536"]')!.dispatchEvent(new MouseEvent("click", {bubbles:true}));
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    return { population: 561, selection_to_second_frame_ms: performance.now() - started, metric: "Native case click to second animation frame, including coordinated views; UI fixtures only, no inference measurement." };
  });
  await testInfo.attach("spectrum-selection-profile", { body: JSON.stringify(measurement, null, 2), contentType: "application/json" });
  await expect(page.getByTestId("table-context")).toHaveAttribute("data-selected-case-id", "spectrum-fixture-536");
  await expect(page.getByTestId("spectrum-case-spectrum-fixture-536")).toBeInViewport();
  await expect(page.getByTestId("spectrum-case-details")).toContainText("Inspection only: outside this review region.");
  await expect(page.getByRole("button", { name: "Include", exact: true })).toBeDisabled();
  await expect(page.getByRole("button", { name: "Use as supporting example", exact: true })).toBeDisabled();
  await expect(page.getByTestId("human-boundary-summary")).toHaveAccessibleName(/0 included, 0 excluded, 0 deferred, 24 undecided/);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth && document.documentElement.scrollHeight <= window.innerHeight)).toBe(true);
  await page.getByTestId("boundary-inspection-panel").screenshot({ path: "../docs/screenshots/boundary-flow/population-561.png" });
});

test("Teach Next previews disposable alternatives and commits teaching without authorization", async ({ page }) => {
  await installBoundaryApi(page);
  const writes: string[] = [];
  page.on("request", request => {
    if (/\/repair-boundaries$|\/(apply|undo)$/.test(new URL(request.url()).pathname)) writes.push(request.url());
  });
  await page.goto(`/?region=${boundaryDevelopmentRegion.id}`);
  await page.getByRole("button", { name: "Keep current", exact: true }).click();
  await page.getByText("Advanced", { exact: true }).click();
  await page.getByRole("button", { name: "Use as supporting example", exact: true }).click();
  await expect(page.getByRole("button", { name: "Teach Next", exact: true })).toBeEnabled();
  const before = await page.getByTestId("human-boundary-summary").getAttribute("aria-label");
  await page.getByRole("button", { name: "Teach Next", exact: true }).click();
  const panel = page.getByTestId("teach-next-panel");
  await expect(panel.getByTestId("teaching-preview-supporting")).toBeVisible();
  await expect(panel).toContainText("Representative of 12 unresolved neighbors");
  const selected = boundaryDevelopmentRegion.case_ids[2];
  await expect(page.getByTestId("table-context")).toHaveAttribute("data-selected-case-id", selected);
  await expect(page.getByTestId(`pattern-case-${selected}`)).toHaveAttribute("data-primary-selected", "true");
  await expect(page.getByTestId(`spectrum-case-${selected}`)).toHaveAttribute("data-teaching", "none");
  await expect(page.getByTestId("human-boundary-summary")).toHaveAttribute("aria-label", before!);
  await panel.getByRole("button", { name: "If supporting example", exact: true }).click();
  await expect(page.locator('[data-preview-changed="true"]')).toHaveCount(4);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth && document.documentElement.scrollHeight <= window.innerHeight)).toBe(true);
  await page.getByTestId("teach-next-panel").screenshot({ path: "../docs/screenshots/boundary-flow/teaching-preview.png" });
  await page.screenshot({ path: "../docs/screenshots/boundary-flow/coordinated-preview.png" });
  expect(writes).toEqual([]);
  await panel.getByRole("button", { name: "Close teaching preview", exact: true }).click();
  await expect(page.locator('[data-preview-changed="true"]')).toHaveCount(0);
  await expect(page.getByTestId(`spectrum-case-${selected}`)).toHaveAttribute("data-teaching", "none");
  await expect(page.getByTestId("human-boundary-summary")).toHaveAttribute("aria-label", before!);
  await page.getByRole("button", { name: "Teach Next", exact: true }).click();
  await expect(panel.getByTestId("teaching-preview-supporting")).toBeVisible();
  await panel.getByRole("button", { name: "Use as counterexample", exact: true }).click();
  await expect(page.getByTestId(`spectrum-case-${selected}`)).toHaveAttribute("data-teaching", "counterexample");
  await expect(page.getByTestId(`spectrum-case-${selected}`)).toHaveAttribute("data-suggestion", "likely_exclude");
  await expect(page.getByTestId(`spectrum-case-${selected}`)).toHaveAttribute("data-authorization", "undecided");
  await expect(page.locator('[data-preview-changed="true"]')).toHaveCount(0);
  expect(writes).toEqual([]);
});

for (const population of [24, 100, 500]) {
  test(`repair boundary flow at ${population} cases retains stable context and explicit states`, async ({ page }) => {
    await installBoundaryApi(page, population);
    await page.goto(`/?region=${boundaryDevelopmentRegion.id}`);
    await page.getByRole("button", { name: "Keep current", exact: true }).click();
    await expect(page.locator('[data-testid^="spectrum-case-"][data-suggestion]')).toHaveCount(population);
    await expect(page.getByRole("button", { name: "Use as supporting example", exact: true })).toBeHidden();
    const landscape = page.getByTestId("boundary-inspection-panel");
    const positions=await landscape.getByTestId("boundary-context-tile").evaluateAll(elements=>elements.map(element=>element.getAttribute("data-neighborhood-id")));
    const before = await landscape.getByTestId("boundary-context-tile").evaluateAll(elements => elements.map(element => [element.getAttribute("data-neighborhood-id"), element.getAttribute("data-case-ids")]));
    await page.getByText("Advanced", { exact: true }).click();
    await page.getByRole("button", { name: "Use as supporting example", exact: true }).click();
    await expect(page.getByTestId("shared-inference-counts")).toContainText("Likely include");
    await expect(page.getByTestId("teaching-support-count")).toHaveText("1");
    expect(await landscape.getByTestId("boundary-context-tile").evaluateAll(elements => elements.map(element => [element.getAttribute("data-neighborhood-id"), element.getAttribute("data-case-ids")]))).toEqual(before);
    expect(await landscape.getByTestId("boundary-context-tile").evaluateAll(elements=>elements.map(element=>element.getAttribute("data-neighborhood-id")))).toEqual(positions);
    await page.getByRole("button", { name: "Mark selected as exception", exact: true }).click();
    await expect(page.getByTestId("teaching-counter-count")).toHaveText("0");
    await expect(page.getByTestId("teaching-support-count")).toHaveText("1");
    await page.getByText("Advanced", { exact: true }).click();
    await expect(page.getByRole("button", { name: "Include", exact: true })).toBeHidden();
    await expect(page.getByRole("button", { name: "Apply Repair", exact: true })).toBeDisabled();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    expect(await landscape.evaluate(element => element.scrollHeight <= element.clientHeight && element.scrollWidth <= element.clientWidth)).toBe(true);
    await page.screenshot({ path: `../docs/screenshots/boundary-flow/population-${population}.png` });
    await landscape.screenshot({ path: `../docs/screenshots/boundary-flow/inspector-${population}.png` });
    if(population>60){
      const island=landscape.getByTestId("boundary-context-tile").filter({has:page.getByTestId(`spectrum-case-${boundaryDevelopmentRegion.cases[0].annotation_id}`)});
      const inspect=island.getByRole("button",{name:/Inspect context group/});
      await expect(inspect).toHaveAttribute("aria-expanded","false");
      const firstCase=(await island.getAttribute("data-case-ids"))!.split(",")[0];
      await inspect.click();
      await expect(inspect).toHaveAttribute("aria-expanded","true");
      await expect(page.getByTestId("table-context")).toHaveAttribute("data-selected-case-id",firstCase);
      await page.screenshot({path:`../docs/screenshots/boundary-flow/drilldown-${population}.png`});
    }
  });
}

test("Approve boundary previews and confirms only resolved editable undecided proposals", async ({ page }) => {
  await installBoundaryApi(page);
  const executed: string[] = [];
  page.on("request", request => { if (/\/(apply|undo)$/.test(new URL(request.url()).pathname)) executed.push(request.url()); });
  await page.goto(`/?region=${boundaryDevelopmentRegion.id}`);
  await page.getByRole("button", { name: "Keep current", exact: true }).click();
  await page.getByText("Advanced", { exact: true }).click();
  const [a, b, unresolved, deferred] = boundaryDevelopmentRegion.case_ids;
  await page.getByRole("button", { name: "Use as supporting example", exact: true }).click();
  await page.getByRole("button", { name: "Exclude", exact: true }).click();
  await page.getByTestId(`spectrum-case-${b}`).click();
  await page.getByRole("button", { name: "Use as counterexample", exact: true }).click();
  await expect(page.getByTestId(`spectrum-case-${b}`)).toHaveAttribute("data-teaching", "counterexample");
  await page.getByRole("button", { name: "Include", exact: true }).click();
  await page.getByTestId(`spectrum-case-${deferred}`).click();
  await page.getByRole("button", { name: "Defer", exact: true }).click();
  await expect(page.getByTestId(`spectrum-case-${deferred}`)).toHaveAttribute("data-suggestion", "likely_include");
  await page.getByText("Advanced", { exact: true }).click();
  const before = await page.getByTestId("human-boundary-summary").getAttribute("aria-label");
  await page.getByRole("button", { name: "Approve Scope", exact: true }).click();
  await expect(page.getByRole("status", { name: "Preview proposal acceptance" })).toContainText("Accept 6 includes and 0 excludes?");
  await expect(page.getByTestId("human-boundary-summary")).toHaveAttribute("aria-label", before!);
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(page.getByTestId("human-boundary-summary")).toHaveAttribute("aria-label", before!);
  await page.getByRole("button", { name: "Approve Scope", exact: true }).click();
  await page.screenshot({ path: "../docs/screenshots/boundary-flow/approval-preview.png" });
  await page.getByRole("button", { name: "Confirm acceptance", exact: true }).click();
  await expect(page.getByTestId(`spectrum-case-${a}`)).toHaveAttribute("data-authorization", "excluded");
  await expect(page.getByTestId(`spectrum-case-${b}`)).toHaveAttribute("data-authorization", "included");
  await expect(page.getByTestId(`spectrum-case-${deferred}`)).toHaveAttribute("data-authorization", "deferred");
  await expect(page.getByTestId(`spectrum-case-${unresolved}`)).toHaveAttribute("data-authorization", "undecided");
  await expect(page.getByTestId(`spectrum-case-${boundaryDevelopmentRegion.cases[4].annotation_id}`)).toHaveAttribute("data-authorization","undecided");
  await expect(page.getByTestId("human-boundary-summary")).toHaveAccessibleName(/7 included, 1 excluded, 1 deferred, 15 undecided/);
  await expect(page.getByRole("button", { name: "Apply Repair", exact: true })).toBeDisabled();
  await page.getByRole("button", { name: "Save boundary version", exact: true }).click();
  await expect(page.getByText("draft · v1")).toBeVisible();
  await expect(page.getByTestId("shared-inference-counts")).toBeAttached();
  await expect(page.getByRole("button", { name: /Not authorized: 15 computed annotations/ })).toBeVisible();
  await page.screenshot({ path: "../docs/screenshots/boundary-flow/approved-saved.png" });
  await page.getByTestId("consequence-progress-panel").screenshot({path:"../docs/screenshots/boundary-flow/impact-quilt.png"});
  await page.getByTestId("repair-boundary-panel").screenshot({path:"../docs/screenshots/boundary-flow/compass.png"});
  await page.getByRole("button", { name: /Not authorized: 15 computed annotations/ }).click();
  await expect(page.getByTestId("table-context")).toHaveAttribute("data-selected-case-id", unresolved);
  await expect(page.getByTestId("repair-boundary-panel")).toHaveAttribute("data-selected-case-id", unresolved);
  await expect(page.getByTestId(`pattern-case-${unresolved}`)).toHaveAttribute("data-primary-selected", "true");
  await expect(page.locator('[data-testid^="spectrum-case-"][aria-pressed="true"][data-authorization="undecided"]')).toHaveCount(15);
  await page.screenshot({ path: "../docs/screenshots/boundary-flow/consequence-highlight.png" });
  expect(executed).toEqual([]);
});
