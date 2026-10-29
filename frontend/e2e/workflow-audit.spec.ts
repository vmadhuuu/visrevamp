import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import type { BoundaryProposal, TeachingPreviewResponse, TeachNextResponse, RepairBoundary, ConsequenceProjection } from "../src/types";

const enabled = process.env.VISREVAMP_WORKFLOW_AUDIT === "1";
const entrypointEnabled = process.env.VISREVAMP_WORKFLOW_ENTRYPOINT === "1";
const directory = "../docs/benchmarks/workflow-audit";
const screenshots = "../docs/screenshots/workflow-audit";
type Scenario = { name: string; mention: string; n: number; region_n: number; region_id: string; seed: string; intended_uri: string; intended_entity: { label: string } | null; counterexample: string | null; region_case_ids: string[]; population_kind: string; error_type: string };
const scenarios: Scenario[] = enabled ? JSON.parse(readFileSync(`${directory}/setup.json`, "utf8")).scenarios : [];
const measurements: Record<string, unknown>[] = [];

async function proposalAfter(page: Page, action: () => Promise<unknown>): Promise<{ proposal: BoundaryProposal; elapsed_ms: number }> {
  const start = performance.now();
  const response = page.waitForResponse(r => r.url().endsWith("/api/boundary-proposals") && r.request().method() === "POST");
  await action();
  const received = await response;
  expect(received.ok()).toBe(true);
  const proposal = await received.json() as BoundaryProposal;
  await expect(page.getByTestId("boundary-inspection-panel")).toHaveAttribute("data-inference-key", proposal.inference!.result_key);
  return { proposal, elapsed_ms: performance.now() - start };
}

async function select(page: Page, id: string) {
  const occurrence = page.getByTestId(`spectrum-case-${id}`);
  await expect(occurrence).toBeAttached();
  const island = occurrence.locator('xpath=ancestor::*[@data-testid="boundary-context-tile"]').getByRole("button", { name: /Inspect context group/ });
  if (await island.getAttribute("aria-expanded") === "false") await island.click();
  await occurrence.click();
  await expect(page.getByTestId("table-context")).toHaveAttribute("data-selected-case-id", id);
  await expect(page.getByTestId("repair-boundary-panel")).toHaveAttribute("data-selected-case-id", id);
  const mapCase = page.getByTestId(`pattern-case-${id}`);
  if (await mapCase.count()) await expect(mapCase).toHaveAttribute("data-primary-selected", "true");
}

test.describe("isolated real-source end-to-end workflow audit", () => {
  test.use({ actionTimeout: 15_000 });
  test.skip(!enabled, "Run only with the isolated audit backend and prepared real-source populations");
  test.describe.configure({ mode: "serial" });
  test.afterAll(() => {
    if (enabled) writeFileSync(`${directory}/browser.json`, JSON.stringify({ method: "Live browser and ordinary live backend API, actual source cases in isolated SQLite. No route mocks. Click-to-visible-result includes debounce, HTTP, backend work and render; single workflow samples are observations, not benchmark distributions.", scenarios: measurements }, null, 2) + "\n");
  });

  for (const scenario of scenarios) test(scenario.name, async ({ page }) => {
    test.setTimeout(240_000);
    mkdirSync(screenshots, { recursive: true });
    const traffic: string[] = [];
    const failed: { url: string; status: number; detail: string }[] = [];
    page.on("request", r => traffic.push(`${r.method()} ${r.url()}`));
    page.on("response", async r => { if (r.status() >= 400 && r.url().includes("/api/")) failed.push({ url: r.url(), status: r.status(), detail: await r.text() }); });
    const loadStart = performance.now();
    await page.goto(`/?dataset=mammotab25&region=${scenario.region_id}`);
    await expect(page.getByTestId("table-context")).toHaveAttribute("data-selected-case-id", scenario.seed, { timeout: 120_000 });
    const viewport = await page.getByTestId("table-context-panel").boundingBox();
    const cell = await page.getByTestId("selected-source-cell").boundingBox();
    expect(cell!.x).toBeGreaterThanOrEqual(viewport!.x);
    expect(cell!.x + cell!.width).toBeLessThanOrEqual(viewport!.x + viewport!.width);
    const loading_ms = performance.now() - loadStart;
    const capture = async (name: string) => page.screenshot({ path: `${screenshots}/${scenario.name}-${name}.png` });
    await capture("01-context");
    const repair = await proposalAfter(page, () => scenario.intended_uri === "NIL"
      ? page.getByRole("button", { name: "Assign NIL", exact: true }).click()
      : page.getByRole("button", { name: new RegExp(`^Choose candidate \\d+: ${scenario.intended_entity!.label}$`) }).first().click());
    expect(repair.proposal.inference!.nodes).toHaveLength(scenario.n);
    expect(repair.proposal.inference!.proposed_correction!.proposed_entity.uri).toBe(scenario.intended_uri);
    expect(repair.proposal.inference!.counts.unresolved).toBe(scenario.n);
    await expect(page.getByTestId(`spectrum-case-${scenario.seed}`)).toHaveAttribute("data-authorization", "undecided");
    await capture("02-repair-spectrum");

    await page.getByText("Advanced", { exact: true }).click();
    const taught = await proposalAfter(page, () => page.getByRole("button", { name: "Use as supporting example", exact: true }).click());
    await expect(page.getByTestId(`spectrum-case-${scenario.seed}`)).toHaveAttribute("data-teaching", "positive_example");
    await expect(page.getByTestId(`spectrum-case-${scenario.seed}`)).toHaveAttribute("data-authorization", "undecided");
    let current = taught.proposal;
    if (scenario.counterexample) {
      await select(page, scenario.counterexample);
      const counter = await proposalAfter(page, () => page.getByRole("button", { name: "Use as counterexample", exact: true }).click());
      current = counter.proposal;
      await expect(page.getByTestId(`spectrum-case-${scenario.counterexample}`)).toHaveAttribute("data-authorization", "undecided");
    }
    await capture("03-taught");
    const nextStart = performance.now();
    const nextResponse = page.waitForResponse(r => r.url().endsWith("/api/boundary-teaching/next"));
    const previewResponse = page.waitForResponse(r => r.url().endsWith("/api/boundary-teaching/preview"));
    await page.getByRole("button", { name: "Teach Next", exact: true }).click();
    const next = await (await nextResponse).json() as TeachNextResponse;
    const next_ms = performance.now() - nextStart;
    let preview_ms: number | null = null;
    let preview_matches_commit: boolean | null = null;
    if (next.recommendation) {
      const preview = await (await previewResponse).json() as TeachingPreviewResponse;
      await expect(page.getByTestId("teaching-preview-supporting")).toBeVisible();
      preview_ms = performance.now() - nextStart;
      const id = next.recommendation.case_id;
      await expect(page.getByTestId("table-context")).toHaveAttribute("data-selected-case-id", id);
      await expect(page.getByTestId(`spectrum-case-${id}`)).toHaveAttribute("data-authorization", "undecided");
      await capture("04-teach-next-preview");
      const committed = await proposalAfter(page, () => page.getByTestId("teach-next-panel").getByRole("button", { name: "Use as supporting example", exact: true }).click());
      expect(committed.proposal.inference!.counts).toEqual(preview.supporting.counts);
      expect(committed.proposal.inference!.result_key).toBe(preview.supporting.result_key);
      preview_matches_commit = true;
      current = committed.proposal;
      await expect(page.getByTestId(`spectrum-case-${id}`)).toHaveAttribute("data-authorization", "undecided");
    } else {
      // Avoid an unhandled timeout for a correctly absent preview request.
      void previewResponse.catch(() => {});
      await expect(page.getByText("No high-impact teaching case identified. Review the current boundary or proceed to authorization.")).toBeVisible();
    }

    await select(page, scenario.seed);
    const scopeStart = performance.now();
    const consequenceResponse = page.waitForResponse(r => r.url().endsWith("/api/consequence-projections") && r.request().postDataJSON().authorized_include_ids.includes(scenario.seed));
    const inferenceRequests = traffic.filter(t => t.includes("POST") && t.endsWith("/api/boundary-proposals")).length;
    await page.getByRole("button", { name: "Include", exact: true }).click();
    const consequence = await (await consequenceResponse).json() as ConsequenceProjection;
    await expect(page.getByRole("button", { name: /^Would change:/ })).toBeVisible();
    const consequence_ms = performance.now() - scopeStart;
    expect(consequence.would_change_annotation_ids).toEqual([scenario.seed]);
    await expect(page.getByTestId("boundary-inspection-panel")).toHaveAttribute("data-inference-key", current.inference!.result_key);
    expect(traffic.filter(t => t.includes("POST") && t.endsWith("/api/boundary-proposals"))).toHaveLength(inferenceRequests);
    const exclude = scenario.counterexample ?? scenario.region_case_ids.find(id => id !== scenario.seed)!;
    await select(page, exclude);
    await page.getByRole("button", { name: "Exclude", exact: true }).click();
    const defer = scenario.region_case_ids.find(id => id !== scenario.seed && id !== exclude)!;
    await select(page, defer);
    await page.getByRole("button", { name: "Defer", exact: true }).click();
    await expect(page.getByTestId(`spectrum-case-${defer}`)).toHaveAttribute("data-authorization", "deferred");
    await capture("05-authorized-consequences");

    const saveStart = performance.now();
    const saveResponse = page.waitForResponse(r => r.url().endsWith("/api/repair-boundaries") && r.request().method() === "POST");
    await page.getByRole("button", { name: "Save boundary version", exact: true }).click();
    const saved = await (await saveResponse).json() as RepairBoundary;
    await expect(page.getByText("Scope saved as boundary version 1. No repair was executed.")).toBeVisible();
    const save_ms = performance.now() - saveStart;
    expect(saved.positive_example_ids).toContain(scenario.seed);
    expect(saved.explicitly_included_ids).toEqual([scenario.seed]);
    expect(saved.explicitly_excluded_ids).toEqual([exclude]);
    expect(saved.explicitly_deferred_ids).toEqual([defer]);
    expect(saved.proposed_correction!.proposed_entity.uri).toBe(scenario.intended_uri);
    expect(traffic.some(t => /\/apply$|\/corrections\//.test(t))).toBe(false);
    await capture("06-saved");
    await page.getByRole("button", { name: "History", exact: true }).click();
    await expect(page.getByText(/Provenance/).first()).toBeVisible();
    await capture("07-history-provenance");
    measurements.push({ ...scenario, loading_ms, boundary_inference_visible_ms: repair.elapsed_ms, teaching_update_visible_ms: taught.elapsed_ms, teach_next_response_ms: next_ms, teach_next_and_preview_visible_ms: preview_ms, consequence_refresh_visible_ms: consequence_ms, save_visible_ms: save_ms, recommendation: next.recommendation?.reason ?? next.message, preview_matches_commit, saved_boundary_id: saved.id, saved_boundary_version: saved.boundary_version, failures: failed, apply_ui_present: await page.getByRole("button", { name: "Apply Repair", exact: true }).count(), apply_ui_available: await page.getByRole("button", { name: "Apply Repair", exact: true }).isEnabled(), source_traffic_count: traffic.length });
  });
});

test("live saved boundary reload, unsaved undo/revert and neutral Teach Next", async ({ page }) => {
  test.skip(!enabled, "Uses the real-source saved audit boundary");
  test.setTimeout(90_000);
  const scenario = scenarios[0];
  const boundaryId = String(measurements[0].saved_boundary_id);
  const requests: string[] = [];
  page.on("request", r => requests.push(`${r.method()} ${r.url()}`));
  await page.goto(`/?dataset=mammotab25&region=${scenario.region_id}&boundary=${boundaryId}`);
  await expect(page.getByTestId("boundary-inspection-panel")).toHaveAttribute("data-inference-key", /.+/);
  const resultKey = await page.getByTestId("boundary-inspection-panel").getAttribute("data-inference-key");
  const saved = await (await page.request.get(`/api/repair-boundaries/${boundaryId}`)).json() as RepairBoundary;
  const id = saved.membership.undecided[0];
  await select(page, id);
  await page.getByText("Advanced", { exact: true }).click();
  await page.getByRole("button", { name: "Defer", exact: true }).click();
  await expect(page.getByTestId(`spectrum-case-${id}`)).toHaveAttribute("data-authorization", "deferred");
  await page.getByRole("button", { name: "Undo last unsaved decision", exact: true }).click();
  await expect(page.getByTestId(`spectrum-case-${id}`)).toHaveAttribute("data-authorization", "undecided");
  await page.getByRole("button", { name: "Exclude", exact: true }).click();
  await page.getByRole("button", { name: "Revert all unsaved changes", exact: true }).click();
  await expect(page.getByTestId(`spectrum-case-${id}`)).toHaveAttribute("data-authorization", "undecided");
  await expect(page.getByTestId("boundary-inspection-panel")).toHaveAttribute("data-inference-key", resultKey!);
  for (const caseId of scenario.region_case_ids) {
    if (await page.getByTestId(`spectrum-case-${caseId}`).getAttribute("data-teaching") === "none") {
      await select(page, caseId);
      await proposalAfter(page, () => page.getByRole("button", { name: "Use as supporting example", exact: true }).click());
    }
  }
  await page.getByRole("button", { name: "Teach Next", exact: true }).click();
  await expect(page.getByText("No high-impact teaching case identified. Review the current boundary or proceed to authorization.")).toBeVisible();
  await page.screenshot({ path: `${screenshots}/small-homogeneous-wrong-qid-08-neutral.png` });
  await proposalAfter(page, () => page.getByRole("button", { name: "Revert all unsaved changes", exact: true }).click());
  await expect(page.getByRole("button", { name: "Save boundary version", exact: true })).toBeDisabled();
  await page.screenshot({ path: `${screenshots}/small-homogeneous-wrong-qid-09-reverted.png` });
  const after = await (await page.request.get(`/api/repair-boundaries/${boundaryId}`)).json() as RepairBoundary;
  expect(after.boundary_version).toBe(saved.boundary_version);
  expect(after.membership).toEqual(saved.membership);
  expect(after.positive_example_ids).toEqual(saved.positive_example_ids);
  expect(requests.some(r => /^POST .*\/api\/repair-boundaries$|^PATCH .*\/api\/repair-boundaries\/|\/apply$/.test(r))).toBe(false);
  writeFileSync(`${directory}/recovery.json`, JSON.stringify({ saved_boundary_id: boundaryId, version: saved.boundary_version, reload_persisted_state: true, undo_and_revert_working_authorization: true, authorization_preserves_inference_key: true, live_exhausted_population_neutral: true, reverted_teaching_to_saved_state: true, no_new_boundary_version_or_execution: true }, null, 2) + "\n");
});

test("ordinary real-data queue entrypoint coordinates the selected source case and active repair", async ({ page }) => {
  test.skip(!entrypointEnabled, "Uses the separate isolated entrypoint backend on port 8002");
  test.setTimeout(180_000);
  mkdirSync(screenshots, { recursive: true });
  await page.goto("/?dataset=mammotab25");
  const queue = page.getByTestId("review-queue");
  await expect(queue.locator('[data-testid^="review-task-"]').first()).toBeVisible({ timeout: 120_000 });
  await queue.locator('[data-testid^="review-task-"]').first().click();
  await expect(page.getByTestId("table-context")).toBeVisible();
  const contextBounds = await page.getByTestId("table-context-panel").boundingBox();
  const cellBounds = await page.getByTestId("selected-source-cell").boundingBox();
  const geometry = await page.getByTestId("source-context-viewport").evaluate(el => ({ width: el.clientWidth, scrollWidth: el.scrollWidth, scrollLeft: el.scrollLeft, rect: el.getBoundingClientRect().toJSON(), cell: el.querySelector('[data-testid="selected-source-cell"]')?.getBoundingClientRect().toJSON(), parent: el.parentElement?.getBoundingClientRect().toJSON() }));
  writeFileSync(`${directory}/source-context-geometry.json`, JSON.stringify(geometry, null, 2) + "\n");
  expect(cellBounds!.x).toBeGreaterThanOrEqual(contextBounds!.x);
  expect(cellBounds!.x + cellBounds!.width).toBeLessThanOrEqual(contextBounds!.x + contextBounds!.width);
  const selected = await page.getByTestId("table-context").getAttribute("data-selected-case-id");
  await expect(page.getByTestId("repair-boundary-panel")).toHaveAttribute("data-selected-case-id", selected!);
  await page.screenshot({ path: `${screenshots}/ordinary-queue-01-context.png` });
  const result = await proposalAfter(page, () => page.getByRole("button", { name: "Assign NIL", exact: true }).click());
  expect(result.proposal.inference!.proposed_correction!.target_case_id).toBe(selected);
  await page.screenshot({ path: `${screenshots}/ordinary-queue-02-spectrum.png` });
  const ids = result.proposal.inference!.nodes.map(n => n.case_id);
  const next = ids.find(id => id !== selected)!;
  await select(page, next);
  await expect(page.getByTestId("spectrum-active-repair")).toContainText("NIL");
  expect(await page.getByTestId("table-context").getAttribute("data-selected-case-id")).toBe(next);
  writeFileSync(`${directory}/entrypoint.json`, JSON.stringify({ method: "Live normal queue and real-data adapters in a separate fresh isolated SQLite database; no route mocks or explicitly selected audit region. NIL chosen to audit coordination, without claiming this ordinary queue target has NIL gold.", selected_case_id: selected, inspected_case_id: next, region_id: result.proposal.region_id, inference_population_n: ids.length, boundary_inference_visible_ms: result.elapsed_ms, shared_result_key: result.proposal.inference!.result_key, coordinated_selection: true }, null, 2) + "\n");
});
