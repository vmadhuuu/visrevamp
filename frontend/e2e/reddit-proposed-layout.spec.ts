import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";

const occurrenceId = "reddit:comment:dvhbgn6:5";
const caseId = `reference-plan:${occurrenceId}`;
const targetId = "Q27809653";

const geometry = (page: import("@playwright/test").Page) => page.getByTestId("consequence-overlay").evaluate((root) => JSON.stringify({
  points: [...root.querySelectorAll<SVGGElement>("[data-testid^='overlay-case-']")].map((item) => [item.dataset.caseId, item.getAttribute("transform")]),
  petals: [...root.querySelectorAll<SVGPathElement>("[data-testid^='overlay-petal-'] > path:first-child")].map((item) => item.getAttribute("d")),
}));

test("Reddit: retrieve an off-list Wikidata entity, preview all mentions, inspect exact arcs, and return to stable Context geometry", async ({ page, request }) => {
  const fixture = JSON.parse(readFileSync(new URL("../../backend/app/reference_planner/fixtures/reddit-el-administration.json", import.meta.url), "utf8")) as {
    occurrences: Array<{ id: string; references: Record<string, { id?: string }>; predictions: Array<{ label: { id?: string }; candidates: Array<{ label: { id?: string } }> }> }>;
  };
  const occurrence = fixture.occurrences.find((item) => item.id === occurrenceId)!;
  expect(occurrence).toBeTruthy();
  expect(JSON.stringify(occurrence)).not.toContain(targetId); // The selected mention's local sources never offered this target.
  const writes: string[] = [];
  page.on("request", (item) => {
    const path = new URL(item.url()).pathname;
    if (item.method() !== "GET" && !path.endsWith("/preview") && /\/decisions(?:\/|$)|\/corrections(?:\/|$)|\/(?:apply|undo)$/.test(path)) writes.push(path);
  });
  await page.goto("/?dataset=reddit-el&plan=reddit-el-administration");
  const field = page.getByTestId("consequence-overlay");
  await expect(field.getByTestId(`overlay-case-${caseId}`)).toBeVisible();
  await field.getByTestId(`overlay-case-${caseId}`).click();
  await expect(page.getByTestId("reference-evidence")).toContainText("administration");
  await page.getByTestId("intent-choice-one-mention").click();
  const panel = page.getByTestId("authority-decision-panel");
  await panel.getByTestId("other-entity").click();
  await panel.getByTestId("candidate-search").fill("first presidency of donald trump");
  const search = page.waitForResponse((response) => response.url().includes("/entity-search") && response.ok());
  await panel.getByTestId("search-wikidata").click();
  const results = await (await search).json() as { results: Array<{ id: string }> };
  expect(results.results.map((item) => item.id)).toContain(targetId);
  await expect(panel.getByTestId("search-note")).toContainText("listed above");
  await panel.locator(`[data-testid='candidate-card'][data-key='entity:${targetId}']`).click();
  await panel.getByTestId("scope-choice-corpus").click();
  await panel.getByLabel("Justification for applying to every mention").fill("The expression refers to the presidential administration in this scope.");
  await panel.getByLabel("Rationale").fill("Use the retrieved presidency entity for applicable administration mentions.");
  await panel.getByTestId("preview-reference-decision").click();
  await expect(field.getByTestId("overlay-count-changed")).toHaveAttribute("data-count", /[1-9]\d*/);
  const legend = field.getByTestId("entity-legend");
  await expect(legend).toContainText("before → after");
  if (await legend.getAttribute("data-open") === "false") await legend.getByRole("button", { name: /Entities/ }).click();
  if (await legend.getByRole("button", { name: /Show all/ }).count()) await legend.getByRole("button", { name: /Show all/ }).click();
  await expect(legend.getByTestId(`legend-entity-entity:${targetId}`)).toContainText(/\d+ → \d+/);
  const contextBefore = await geometry(page);
  await field.getByTestId("overlay-show-A").click();
  expect(await geometry(page)).toBe(contextBefore);
  await field.getByTestId("overlay-show-B").click();
  expect(await geometry(page)).toBe(contextBefore);

  const contextArcs = field.locator("[data-testid^='overlay-arc-']");
  await expect(contextArcs.first()).toBeVisible();
  const changedArc = field.locator("[data-testid^='overlay-arc-'][data-testid$='-changed']").first();
  const changedIds = (await changedArc.getAttribute("data-case-ids"))!.split("|");
  // A thin annular slice has an empty bounding-box centre. Click a point on its filled outer edge.
  const arcPoint = await changedArc.evaluate((path: SVGPathElement) => {
    const along = path.getPointAtLength(path.getTotalLength() * 0.2);
    const radius = Math.hypot(along.x, along.y);
    const screen = new DOMPoint(along.x * (1 - 2 / radius), along.y * (1 - 2 / radius)).matrixTransform(path.getScreenCTM()!);
    return { x: screen.x, y: screen.y };
  });
  await page.mouse.click(arcPoint.x, arcPoint.y);
  await expect(field.getByTestId("inspector-group-occurrences")).toHaveAttribute("open", "");
  expect(await field.getByTestId("inspector-group-occurrences").locator("li").count()).toBe(changedIds.length);

  await field.getByTestId("overlay-layout-entity").click();
  await expect(field.getByTestId("consequence-field")).toHaveAttribute("data-layout-mode", "entity");
  expect(await geometry(page)).not.toBe(contextBefore);
  await expect(field.getByTestId(`overlay-case-${caseId}`)).toHaveCSS("transition-duration", "0.65s");
  const converged = await field.locator("[data-testid^='overlay-petal-'][data-contexts]").evaluateAll((petals) => petals.some((petal) => Number(petal.getAttribute("data-contexts")) > 1));
  expect(converged).toBe(true);
  await expect(field.getByTestId(`overlay-case-${caseId}`)).toBeVisible();
  await field.getByTestId("overlay-layout-context").click();
  await expect(field.getByTestId("consequence-field")).toHaveAttribute("data-layout-mode", "context");
  expect(await geometry(page)).toBe(contextBefore);
  expect(await (await request.get("/api/reference-plans/cases/reddit-el-administration/decisions")).json()).toEqual([]);
  expect(writes).toEqual([]);
});
