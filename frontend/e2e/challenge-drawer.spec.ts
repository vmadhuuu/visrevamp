import { expect, test, type APIRequestContext, type Locator } from "@playwright/test";
import type { PlanCase } from "../src/types";
import { lockSharedCases, unlockSharedCases } from "./sharedCases";

/**
 * View 4's challenge drawer from a draft, in a real browser on the test-mode backend (recorded Wikidata; no model is
 * called): a convention built in View 3 is previewed; a repair in View 4 opens the drawer beside the field; the
 * reviewer says what is wrong and why, adopts the previewed draft with a reason and the challenge opens; the exact
 * exception is previewed (the field and the flow show it as B); View 3 authorizes it. "View source" flashes the cell
 * in View 2. Every governed step is checked against the backend. Screenshots: docs/reference-planner/screenshots/drawer-*.
 */

const API = "/api/reference-plans";
const CASE = "biodivtab-actinobacteria";
const shot = (name: string) => new URL(`../../docs/reference-planner/screenshots/drawer-${name}.png`, import.meta.url).pathname;

// eslint-disable-next-line no-empty-pattern -- no fixture is needed, only testInfo
test.beforeEach(async ({}, testInfo) => lockSharedCases(testInfo));
test.afterEach(async ({ request }) => {
  try {
    const conventions = (await (await request.get(`${API}/cases/${CASE}/conventions`)).json()) as Array<{ id: string; version: number; status: string }>;
    for (const convention of conventions.filter((item) => item.status !== "retracted"))
      await request.post(`${API}/conventions/${convention.id}/retract`, { data: { expected_version: convention.version, reason: "e2e cleanup" } });
  } finally {
    await unlockSharedCases();
  }
});

const planCase = async (request: APIRequestContext, caseId: string) => (await (await request.get(`${API}/cases/${caseId}`)).json()) as PlanCase;
const row = (builder: Locator, id: string) => builder.locator(`[data-testid='example-row'][data-occurrence='${id}']`);
async function judge(builder: Locator, id: string, judgment: "applies" | "does_not_apply") {
  if (!(await row(builder, id).count())) await builder.getByLabel("Show").selectOption("all");
  while (!(await row(builder, id).count())) await builder.getByRole("button", { name: /^Show \d+ more/ }).click();
  await row(builder, id).getByTestId(`judge-${judgment}`).click();
}
async function constraint(builder: Locator, index: number, properties: string, from: string) {
  if (index > 0) await builder.getByTestId("add-constraint").click();
  const item = builder.getByTestId(`then-constraint-${index}`);
  await item.getByLabel("Wikidata properties").fill(properties);
  await item.getByLabel("Value from").selectOption(from);
  return item;
}

test("BioDivTab: preview a draft, open the drawer on a repair, adopt and challenge it, preview the exception, authorize in View 3", async ({ page, request }) => {
  test.setTimeout(180_000);
  const data = await planCase(request, CASE);
  const phylum = data.occurrences.filter((o) => o.features.column_header === "phylum").map((o) => o.id);
  const klass = data.occurrences.filter((o) => o.features.column_header === "class").map((o) => o.id);
  await page.goto(`/?dataset=biodivtab-r3&plan=${CASE}`);
  // View 3: the convention, built with the structured controls (as example-authoring.spec.ts does), then previewed.
  const builder = page.getByTestId("example-builder");
  await builder.getByTestId("optional-examples").locator("summary").first().click();
  await builder.getByTestId("browse-examples").click();
  await judge(builder, phylum[0], "applies");
  await judge(builder, phylum[1], "applies");
  await judge(builder, klass[0], "does_not_apply");
  await builder.getByTestId("suggest-scope").click();
  await expect(builder.getByTestId("when-0").getByLabel("Values")).toHaveValue("phylum");
  await builder.getByLabel("Annotation intent").fill("In a phylum column, a taxon name links to the phylum with that name");
  await builder.getByLabel("Target description").fill("the phylum with that name");
  await constraint(builder, 0, "P225", "surface_text");
  const rank = await constraint(builder, 1, "P105", "field_map");
  await rank.getByLabel("Value field").selectOption("feature:column_header");
  await rank.getByTestId("fill-map").click();
  const maps = rank.getByTestId("map-row");
  for (let i = (await maps.count()) - 1; i >= 0; i--) if ((await maps.nth(i).getByLabel("When the field is").inputValue()) !== "phylum") await maps.nth(i).getByLabel("Remove mapping").click();
  await maps.first().getByLabel("Mapped entity id").fill("Q38348");
  await maps.first().getByLabel("Mapped entity label").fill("phylum");
  await builder.getByTestId("preview-example-convention").click();
  await expect(builder.getByTestId("example-preview")).toHaveAttribute("data-current", "true");
  const eligible = Number(await builder.getByTestId("example-preview-eligible").getAttribute("data-count"));
  expect(eligible).toBe(phylum.length);

  // View 4 shows the draft's repairs; the overview says a repair can be adopted and challenged from here.
  const view4 = page.getByTestId("repair-scope-region");
  await expect(view4.getByTestId("view4-state")).toHaveText("What-if preview · not authorized");
  await expect(view4.getByTestId("boundary-overview")).toContainText("click a repair that looks wrong to adopt this draft and challenge it");
  const drawer = view4.getByTestId("challenge-drawer");
  await expect(drawer).toHaveAttribute("data-open", "false");
  const fieldWidth = async () => Math.round((await view4.getByTestId("consequence-field-frame").boundingBox())!.width);
  const fullWidth = await fieldWidth();
  // A repair: the drawer opens beside the field and pushes it right.
  const target = phylum[2];
  await view4.getByTestId(`overlay-case-reference-plan:${target}`).dispatchEvent("click");
  await expect(drawer).toHaveAttribute("data-open", "true");
  await expect(drawer.getByTestId("occurrence-card")).toHaveAttribute("data-occurrence", target);
  // Current and proposed are two taxa named "Actinobacteria": their Wikidata ids tell them apart.
  const ids = [await drawer.getByTestId("occurrence-current").textContent(), await drawer.getByTestId("occurrence-proposed").textContent()].map((t) => /Q\d+/.exec(t ?? "")?.[0]);
  expect(ids[0] && ids[1] && ids[0] !== ids[1]).toBeTruthy();
  await page.waitForTimeout(400);
  expect(await fieldWidth()).toBeLessThan(fullWidth - 200);
  // View source: View 2 shows this cell and flashes it, so the jump is visible.
  await drawer.getByTestId("inspect-in-view2").click();
  await expect(page.getByTestId("cell-source")).toHaveAttribute("data-flash", /\d+/);
  // A draft is adopted first, explicitly and with a reason.
  const starter = drawer.getByTestId("challenge-starter");
  await expect(starter).toHaveAttribute("data-mode", "adopt");
  await expect(drawer.getByTestId("adopt-and-challenge")).toBeDisabled();
  await expect(drawer.getByTestId("concern-outside_scope")).toHaveAttribute("aria-checked", "true");
  await drawer.getByTestId("challenge-feedback").fill("this row's phylum cell is a header artefact, not a taxon");
  await drawer.getByTestId("adopt-reason").fill("the rank comes from the column");
  await page.screenshot({ path: shot("1-draft-adopt") });
  expect(((await (await request.get(`${API}/cases/${CASE}/conventions`)).json()) as unknown[]).length).toBe(0); // nothing written yet
  const started = Date.now();
  await drawer.getByTestId("adopt-and-challenge").click();
  const flow = drawer.getByTestId("challenge-flow");
  await expect(flow).toHaveAttribute("data-kind", "outside_scope", { timeout: 20_000 });
  await expect(flow.getByTestId("refinement-option-exception")).toBeVisible();
  const adoptSeconds = (Date.now() - started) / 1000;
  expect(adoptSeconds).toBeLessThan(10);

  // The backend: one authorized convention, its reading approved and compiled; the challenge recorded with the reviewer's words.
  const conventions = (await (await request.get(`${API}/cases/${CASE}/conventions`)).json()) as Array<{ id: string; status: string }>;
  expect(conventions.map((c) => c.status)).toEqual(["authorized"]);
  const [interpretation] = (await (await request.get(`${API}/conventions/${conventions[0].id}/interpretations`)).json()) as Array<{ id: string; status: string }>;
  expect(interpretation.status).toBe("approved");
  const challenges = (await (await request.get(`${API}/cases/${CASE}/challenges`)).json()) as Array<{ status: string; kind: string; feedback: string; occurrence_ids: string[] }>;
  expect(challenges.map((c) => [c.status, c.kind, c.feedback, c.occurrence_ids])).toEqual([["open", "outside_scope", "this row's phylum cell is a header artefact, not a taxon", [target]]]);
  await expect(view4.getByTestId("view4-state")).toHaveText(/Proposed repairs · authorized interpretation v\d+/);
  const compiled = (await (await request.get(`${API}/interpretations/${interpretation.id}/compilation`)).json()) as { summary: { proposed_changes: number } };
  expect(compiled.summary.proposed_changes).toBe(eligible); // the compiled proposal equals the preview
  await page.screenshot({ path: shot("2-challenge") });

  // A: the exact exception. The field and the flow below show it as B; the drawer lists what it changes.
  await flow.getByTestId("preview-exception").click();
  await expect(flow.getByTestId("refinement-preview")).toHaveAttribute("data-complete", "true");
  await expect(view4.getByTestId("boundary-leaves")).toHaveAttribute("data-count", "1");
  await expect(view4.getByTestId(`overlay-case-reference-plan:${target}`)).toHaveAttribute("data-role", "challenged");
  await expect(view4.getByTestId("task-panel").getByTestId("repair-flow")).toHaveAttribute("data-changed", "1");
  await expect(drawer.getByTestId("refinement-history-item")).toHaveCount(1);
  await page.screenshot({ path: shot("3-preview") });

  // View 3: one explicit, reasoned authorization; the recompiled proposal drops exactly that repair.
  await drawer.getByTestId("review-refinement").click();
  const review = page.getByTestId("refinement-review");
  await expect(review).toBeVisible();
  await review.getByTestId("authorization-reason").fill("a header artefact, not a taxon");
  await review.getByTestId("authorize-refinement").click();
  await expect(review).toHaveCount(0);
  await expect(view4.getByTestId("overlay-count-changed")).toHaveAttribute("data-count", String(eligible - 1));
  await expect(drawer).toHaveAttribute("data-open", "false");
  const after = (await (await request.get(`${API}/cases/${CASE}/challenges`)).json()) as Array<{ status: string }>;
  expect(after.map((c) => c.status)).toEqual(["authorized"]);
  await page.screenshot({ path: shot("4-authorized") });
  test.info().annotations.push({ type: "adopt-to-challenge seconds", description: adoptSeconds.toFixed(1) });
});
