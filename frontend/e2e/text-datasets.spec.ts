import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import type { PlanDataset, ReferenceDecision } from "../src/types";

/**
 * Datasets beyond AIDA, against the real test-mode backend (fixtures built by the generic
 * pipelines; nothing is stubbed). The same four views and decision workflow run on
 * - a text dataset whose evaluation gold is withheld: AI links with no reference to compare with, and
 * - a real-table dataset: cells in their source tables with verified headers, gold withheld.
 * The datasets are found through the API and the Dataset menu; no mention or entity is named here.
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

/** The shared decision flow: pick an AI candidate other than the current link, authorize the
 * container scope, preview (View 3, View 4 and the plan panel agree; nothing written), save, undo. */
async function correctAndAuthorize(page: Page, request: APIRequestContext, caseId: string, scope: string) {
  const panel = page.getByTestId("authority-decision-panel");
  await expect(panel.getByTestId("policy-question")).toHaveCount(0);
  await panel.getByTestId("other-entity").click();
  const current = await panel.getByTestId("entity-card").first().getAttribute("data-key");
  await panel.locator(`[data-testid='candidate-card']:not([data-key='${current}'])`).first().click();
  await panel.getByLabel("Rationale").fill("another candidate fits this context");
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
  expect(decision).toMatchObject({ kind: "explicit_label", status: "active", version: 3 });
}

const withheld = (d: PlanDataset) => (d.evaluation_withheld ?? []).length > 0 && !d.annotation_versions.some((v) => v.kind === "reference");

test("No-reference text dataset (gold withheld): choose it, read the document, correct from AI candidates, authorize its document, preview, save, undo", async ({ page, request }) => {
  const dataset = (await datasets(request)).find((d) => d.modality === "text" && withheld(d) && !d.annotator_panel);
  expect(dataset, "a text dataset with its gold withheld is integrated").toBeTruthy();
  await page.goto("/?dataset=aida-conll-yago");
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
  const dataset = (await datasets(request)).find((d) => d.modality === "table" && withheld(d));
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
