import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import type { AnnotationCase, RepairOpportunity, RiskRegion } from "../src/types";

/**
 * Smoke test of the live review path against the real test-mode backend (synthetic data):
 * select an opportunity in View 1 → inspect its evidence in Views 2–3 → choose a correction →
 * preview the backend proposal (View 4) and consequence projection (Repair Impact), without
 * saving or applying anything.
 *
 * Test mode ingests no real dataset, so the review queue is empty. Only the three queue-listing
 * reads are stubbed, with tasks that point at real backend regions; region, evidence questions,
 * proposal and consequence requests all hit the backend. The dataset key is "toughtables" so the
 * queue reads match the stubs; consequence projections follow the region's own dataset whatever
 * the key (MAmmoTab consequences need the MAmmoTab runtime, which test mode does not load).
 */

const TEACHING_REGION = "synthetic-boundary-teaching-region";
const SMOKE_REGION = "smoke-springfield-region";

async function regions(request: APIRequestContext): Promise<{ teaching: RiskRegion; smoke: RiskRegion }> {
  const teaching = (await (await request.get(`/api/risk-regions/${TEACHING_REGION}`)).json()) as RiskRegion;
  const existing = await request.get(`/api/risk-regions/${SMOKE_REGION}`);
  if (existing.ok()) return { teaching, smoke: (await existing.json()) as RiskRegion };
  // A second, clearly labelled test task: copies of the synthetic "Springfield" cases under fresh ids.
  const cases: AnnotationCase[] = teaching.cases
    .filter((item) => item.surface_value === "Springfield")
    .map((item) => ({ ...item, annotation_id: `smoke-${item.annotation_id}`, related_case_ids: [] }));
  const created = await request.post("/api/risk-regions", {
    data: { region_id: SMOKE_REGION, dataset_id: teaching.dataset_id, name: "Springfield (smoke-test copy)", cases },
  });
  if (created.status() === 201) return { teaching, smoke: (await created.json()) as RiskRegion };
  // Another worker created it concurrently: read theirs.
  const raced = await request.get(`/api/risk-regions/${SMOKE_REGION}`);
  expect(raced.ok(), `creating the smoke region failed: ${created.status()} ${await created.text()}`).toBe(true);
  return { teaching, smoke: (await raced.json()) as RiskRegion };
}

function task(region: RiskRegion, mention: string): RepairOpportunity {
  const tables = [...new Set(region.cases.map((item) => item.table_id))];
  return {
    id: `smoke-task-${region.id}`,
    source_risk_region_id: region.id,
    dataset_id: region.dataset_id,
    title: region.name,
    problem_statement: "Smoke-test task",
    proposed_repair_action: "Reconsider recurrent cases with inconsistent predictions.",
    assessment_prompt: "",
    readiness: "repair_ready",
    readiness_reasons: [],
    evidence_summary: {},
    metadata: {},
    case_count: region.case_ids.length,
    table_count: tables.length,
    annotation_types: ["CEA"],
    pattern_count: region.patterns?.length ?? 0,
    review_priority: 1,
    review_task_id: `smoke-${region.id}`,
    surface_mention: mention,
    review_type: "Ambiguous Entity",
    case_ids: region.case_ids,
    table_ids: tables,
    occurrence_count: region.case_ids.length,
    context_group_count: 1,
    priority_score: 1,
    priority_components: {},
    why_surfaced: "smoke test",
    created_at: region.created_at,
    updated_at: region.updated_at,
  };
}

async function stubQueue(page: Page, tasks: RepairOpportunity[]) {
  await page.route("**/api/real-boundary-workspace/datasets/*/opportunities", (route) => route.fulfill({ json: tasks }));
  await page.route("**/api/real-boundary-workspace/datasets/*/explore", (route) =>
    route.fulfill({ json: { scope: "available_tasks", scope_description: "smoke test", tasks: [] } }));
  await page.route("**/api/real-boundary-workspace/datasets/*/semantic-map", (route) =>
    route.fulfill({ status: 404, json: { detail: "no semantic map in the smoke test" } }));
}

test("smoke: select an opportunity, inspect evidence, preview a repair without committing", async ({ page, request }) => {
  const { teaching, smoke } = await regions(request);
  await stubQueue(page, [task(smoke, "Springfield"), task(teaching, "Triumph")]);
  const commits: string[] = [];
  page.on("request", (item) => {
    const path = new URL(item.url()).pathname;
    if (item.method() !== "GET" && (/^\/api\/repair-boundaries/.test(path) || /\/(apply|undo)$/.test(path))) commits.push(path);
  });

  await page.goto("/?dataset=toughtables");

  // View 1: both tasks listed; the first repair-ready one opens automatically.
  const queue = page.getByTestId("opportunity-explorer");
  await expect(queue.getByRole("button", { name: /Springfield/ })).toBeVisible();
  await expect(page.getByText("“Springfield” · Springfield (smoke-test copy)")).toBeVisible();

  // Select the other opportunity.
  await queue.getByRole("button", { name: /Triumph/ }).click();
  await expect(page.getByText(`“Triumph” · ${teaching.name}`)).toBeVisible();

  // Views 2-3: the selected source cell and its candidate evidence.
  const source = page.getByTestId("source-diagnosis");
  await expect(source.getByTestId("selected-source-cell")).toContainText("Triumph");
  const evidence = page.getByTestId("entity-diagnosis-panel");
  await expect(evidence.getByText("Which entity does “Triumph” refer to?")).toBeVisible();
  await expect(evidence.getByTestId("candidate-partition")).toBeVisible();

  // Choose the compared candidate: the backend proposes a boundary and projects its consequences.
  const proposal = page.waitForResponse((r) => r.url().endsWith("/api/boundary-proposals") && r.request().method() === "POST");
  const projection = page.waitForResponse((r) => r.url().endsWith("/api/consequence-projections") && r.status() === 200);
  await evidence.getByRole("button", { name: "Use this entity" }).click();
  expect((await proposal).status()).toBe(201);
  const consequences = await (await projection).json();
  expect(consequences).toHaveProperty("would_change");

  // View 4 and the Repair Impact panel show the preview; the drawer lists source cells.
  await expect(page.getByTestId("repair-scope-region")).toBeVisible();
  await expect(page.getByTestId("impact-bar")).toBeVisible();
  await page.getByRole("button", { name: "Inspect consequences" }).click();
  await expect(page.getByTestId("consequence-drawer")).toHaveAttribute("data-open", "true");
  await expect(page.getByTestId("source-consequence-diff")).toBeVisible();

  // A preview never commits: no boundary save, apply or undo request was made.
  expect(commits).toEqual([]);
});
