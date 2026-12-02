import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import type { PlanDataset, ReferenceDecision } from "../src/types";

/** View 3 opens on the convention: switch to "One mention" before using the one-off decision panel. */
async function openOneOff(page: Page) {
  const tab = page.getByTestId("intent-choice-one-mention");
  if ((await tab.getAttribute("aria-selected")) !== "true") await tab.click();
}

/**
 * Datasets beyond AIDA, against the real test-mode backend (fixtures built by the generic
 * pipelines; nothing is stubbed). The same four views and decision workflow run on
 * - a text dataset whose evaluation gold is withheld: AI links with no reference to compare with, and
 * - a real-table dataset: cells in their source tables with verified headers, gold withheld.
 * The datasets are found through the API and the Dataset menu; no mention or entity is named here.
 * Both run the same convention path: the reviewer writes an annotation convention (recorded text:
 * the plan is unchanged), authorizes it, and a decision cites it; View 2 and View 4 then show it.
 */

const datasets = async (request: APIRequestContext) =>
  (await (await request.get("/api/reference-plans/datasets")).json()) as PlanDataset[];

const decisions = async (request: APIRequestContext, caseId: string) =>
  (await (await request.get(`/api/reference-plans/cases/${caseId}/decisions`)).json()) as ReferenceDecision[];

async function chooseDataset(page: Page, id: string) {
  await page.getByTestId("dataset-selector").click();
  await page.getByTestId(`dataset-option-${id}`).click();
  await expect(page).toHaveURL(new RegExp(`[?&]dataset=${id}&plan=[\\w-]+`));
}

const savedPlan = async (request: APIRequestContext, caseId: string) =>
  (await (await request.get(`/api/reference-plans/cases/${caseId}/plan`)).json()) as { fingerprint: string; counts: Record<string, number> };

/** View 3 A: write a convention and authorize it. Neither writes a decision nor changes the plan. */
async function writeAndAuthorizeConvention(page: Page, request: APIRequestContext, caseId: string) {
  const before = await savedPlan(request, caseId);
  const intent = page.getByTestId("annotation-intent");
  await expect(intent.getByTestId("no-convention")).toBeVisible();
  await intent.getByTestId("write-convention").click();
  await intent.getByLabel("Convention statement").fill("Link this text to the entity its context names");
  await intent.getByLabel("Authority").fill("reviewer judgment from the source context");
  await intent.getByTestId("save-convention").click();
  const card = intent.locator("[data-testid^='convention-conv_']");
  await expect(card.getByTestId("convention-state")).toHaveAttribute("data-state", "draft");
  await card.getByRole("button", { name: "Authorize" }).click();
  await expect(card.getByTestId("convention-state")).toHaveAttribute("data-state", "authorized");
  expect(await savedPlan(request, caseId)).toEqual(before);
  expect(await decisions(request, caseId)).toEqual([]);
  return (await card.getAttribute("data-testid"))!.replace("convention-", "");
}

/** The shared decision flow: pick an AI candidate other than the current link, authorize the
 * container scope, preview (View 3, View 4 and the plan panel agree; nothing written), save, undo. */
async function correctAndAuthorize(page: Page, request: APIRequestContext, caseId: string, scope: string) {
  const conventionId = await writeAndAuthorizeConvention(page, request, caseId);
  await openOneOff(page);
  const panel = page.getByTestId("authority-decision-panel");
  await expect(panel.getByTestId("policy-question")).toHaveCount(0);
  await panel.getByTestId("other-entity").click();
  const current = await panel.getByTestId("entity-card").first().getAttribute("data-key");
  await panel.locator(`[data-testid='candidate-card']:not([data-key='${current}'])`).first().click();
  await panel.getByLabel("Rationale").fill("another candidate fits this context");
  await panel.getByLabel("Convention this decision implements").selectOption(conventionId);
  await panel.getByRole("radio", { name: scope }).click();
  await panel.getByTestId("preview-reference-decision").click();
  await expect(panel.getByTestId("preview-counts-changed")).not.toHaveAttribute("data-count", "0");
  const changed = await panel.getByTestId("preview-counts-changed").getAttribute("data-count");
  await expect(page.getByTestId("plan-impact")).toHaveAttribute("data-state", "preview");
  await expect(page.getByTestId("plan-impact-count-changed")).toHaveAttribute("data-count", changed!);
  const view4 = page.getByTestId("repair-scope-region");
  await expect(view4).toHaveAttribute("data-view4-mode", "consequences");
  await expect(view4.getByTestId("overlay-count-changed")).toHaveAttribute("data-count", changed!);
  expect(await decisions(request, caseId)).toEqual([]);
  await panel.getByTestId("save-reference-decision").click();
  const saved = panel.locator("[data-testid^='saved-decision-']");
  await expect(saved).toHaveAttribute("data-version", "1");
  await saved.getByRole("button", { name: /^Retract/ }).click();
  await expect(saved).toHaveAttribute("data-status", "retracted");
  await saved.getByRole("button", { name: /^Undo/ }).click();
  await expect(saved).toHaveAttribute("data-version", "3");
  const [decision] = await decisions(request, caseId);
  expect(decision).toMatchObject({ kind: "explicit_label", status: "active", version: 3, convention_id: conventionId });
  // The cited convention is referenced by that decision; View 2 and View 4 show the intent.
  await page.getByTestId("intent-choice-convention").click(); // back from the one-off decision to the convention
  await expect(page.getByTestId("annotation-intent").getByTestId("convention-state")).toHaveAttribute("data-state", "referenced");
  await expect(page.getByTestId("view2-conventions").locator("[data-state]").first()).toHaveAttribute("data-state", "referenced");  // no badge in View 2
  await expect(view4.getByTestId("overlay-intent")).toHaveAttribute("data-cited", "1");
  await expect(view4.getByTestId("overlay-tab-verify")).toHaveCount(0);
}

const withheld = (d: PlanDataset) => (d.evaluation_withheld ?? []).length > 0 && !d.annotation_versions.some((v) => v.kind === "reference");

test("No-reference text dataset (gold withheld): choose it, read the document, correct from AI candidates, authorize its document, preview, save, undo", async ({ page, request }) => {
  const dataset = (await datasets(request)).find((d) => d.modality === "text" && withheld(d) && !d.annotator_panel);
  expect(dataset, "a text dataset with its gold withheld is integrated").toBeTruthy();
  await page.goto("/?dataset=aida-stress-tests");
  await expect(page.getByTestId("governance-overview")).toBeVisible();
  await chooseDataset(page, dataset!.id);
  const overview = page.getByTestId("governance-overview");
  await expect(page.getByTestId("dataset-strip-name")).toHaveText(dataset!.name);
  await expect(page.getByTestId("dataset-strip-working")).toContainText("ReFinED");
  await expect(overview.locator("[data-testid^='population-']")).toHaveCount(dataset!.cases.length);
  const caseId = new URL(page.url()).searchParams.get("plan")!;

  // View 2: the real text; nothing to compare the AI link with, and no withheld source anywhere.
  await expect(page.getByTestId("source-diagnosis")).toHaveAttribute("data-source-kind", "text");
  await expect(page.getByTestId("document-reader")).toBeVisible();
  await expect(page.locator("[data-testid='comparison-row']:is([data-state='differs'], [data-state='nil'])")).toHaveCount(0);
  await expect(page.getByTestId("annotator-panel")).toHaveCount(0);
  for (const name of dataset!.evaluation_withheld!) await expect(page.getByText(name)).toHaveCount(0);

  await correctAndAuthorize(page, request, caseId, "This document");
});

test("Table dataset (real headers, gold withheld): the cell in its source table, the same decision, consequences and ledger", async ({ page, request }) => {
  // MAmmoTab (a development fixture, by its kept route). BioDivTab runs its Views 1-4 in
  // example-authoring.spec.ts: specs share one backend, and one file per case avoids races.
  const dataset = (await datasets(request)).find((d) => d.modality === "table" && withheld(d) && d.id === "mammotab");
  expect(dataset, "a table dataset is integrated").toBeTruthy();
  await page.goto(`/?dataset=${dataset!.id}`);
  await expect(page).toHaveURL(new RegExp(`[?&]dataset=${dataset!.id}&plan=[\\w-]+`));
  const overview = page.getByTestId("governance-overview");
  await expect(overview.locator("[data-testid^='population-']")).toHaveCount(dataset!.cases.length);
  const caseId = new URL(page.url()).searchParams.get("plan")!;

  // View 2: the cell's place and evidence, then its real source table with the verified header.
  const source = page.getByTestId("source-diagnosis");
  await expect(source).toHaveAttribute("data-source-kind", "table");
  await expect(page.getByTestId("cell-source")).toContainText("headers from the original table, verified");
  await expect(page.getByTestId("source-header-provenance")).toHaveText("Original header · verified");
  await expect(page.getByTestId("selected-source-cell")).toBeVisible();
  await expect(source.getByRole("tab", { name: /Phrase tree/ })).toHaveCount(0);
  for (const name of dataset!.evaluation_withheld!) await expect(page.getByText(name)).toHaveCount(0);

  // View 4: the same Consequences field, every cell of the population on it.
  const cells = (await (await request.get(`/api/reference-plans/cases/${caseId}`)).json()).occurrences.length;
  await expect(page.getByTestId("consequence-overlay").locator("[data-testid^='overlay-case-']")).toHaveCount(cells);

  await correctAndAuthorize(page, request, caseId, "This table");
});

test("Reddit “people”, View 2 · Usages: a context clustergram; brushing, a branch, a word or a bar highlights mentions, a dot opens one; nothing written", async ({ page, request }) => {
  const writes: string[] = [];
  page.on("request", (item) => {
    const path = new URL(item.url()).pathname;
    if (item.method() !== "GET" && /\/decisions(?:\/|$)|\/corrections(?:\/|$)|\/conventions(?:\/|$)|\/challenges(?:\/|$)|\/(?:apply|undo)$/.test(path)) writes.push(path);
  });
  const usages = await (await request.get("/api/reference-plans/cases/reddit-el-people/usages")).json() as { basis: string | null; order: string[]; groups: number[]; words: Array<{ word: string; members: string[] }> };
  test.skip(!usages.basis, "no local context-map vectors");
  await page.goto("/?dataset=reddit-el&plan=reddit-el-people");
  const view2 = page.getByTestId("reference-evidence");
  await view2.getByTestId("view2-tab-usages").click();
  const map = view2.getByTestId("usage-clustergram");
  await expect(map).toHaveAttribute("data-rows", /^(?:[3-9]|[12]\d|30)$/);
  // It fills View 2: the drawing is as tall as the panel leaves it.
  const box = (await view2.getByTestId("usage-map").boundingBox())!;
  expect(box.height).toBeGreaterThan(300);
  // One strip tick per mention in the backend's order, a tree of n − 1 merges, one dot per mention around each word.
  const n = usages.order.length;
  expect(await map.getByTestId("usage-strip").locator("rect").evaluateAll((rects) => rects.map((r) => r.getAttribute("data-testid")!.slice(12)))).toEqual(usages.order);
  await expect(map.getByTestId("usage-tree").locator("[data-testid^='usage-node-']")).toHaveCount(n - 1);
  await expect(map).toHaveAttribute("data-groups", String(new Set(usages.groups).size));
  const shown = await map.locator("[data-testid^='usage-row-']").evaluateAll((rows) => rows.map((row) => row.getAttribute("data-testid")!.slice(10)));
  for (const word of shown) await expect(map.getByTestId(`usage-row-${word}`).locator("circle")).toHaveCount(usages.words.find((w) => w.word === word)!.members.length);
  await page.mouse.move(0, 0);
  await view2.screenshot({ path: "../docs/reference-planner/screenshots/usages-reddit-el-people.png" });
  // Brush a run of the strip: those neighbouring contexts are highlighted.
  const strip = (await map.getByTestId("usage-strip").boundingBox())!;
  await page.mouse.move(strip.x + 2, strip.y + strip.height / 2);
  await page.mouse.down();
  await page.mouse.move(strip.x + strip.width * 0.3, strip.y + strip.height / 2, { steps: 6 });
  await page.mouse.up();
  await expect(view2.getByTestId("tab-highlight")).toContainText(/Highlighting \d+: \d+ neighbouring contexts/);
  // A word highlights its mentions; hovering a dot shows its sentence.
  await map.getByTestId(`usage-word-${shown[0]}`).dispatchEvent("click");
  await expect(view2.getByTestId("tab-highlight")).toContainText(`“${shown[0]}”`);
  const dot = map.locator("[data-testid^='usage-dot-']").nth(1);
  await dot.hover();
  await expect(map.getByTestId("usage-tooltip")).toBeVisible();
  const testid = (await dot.getAttribute("data-testid"))!;
  await dot.dispatchEvent("click");
  await expect(map.getByTestId(testid)).toHaveAttribute("stroke", "#0f172a");
  expect(writes).toEqual([]);
});
