import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import type { PlanDataset, ReferenceDecision } from "../src/types";

/**
 * Text datasets beyond AIDA, against the real test-mode backend (fixtures built by the generic
 * pipeline; nothing is stubbed). The same four views and decision workflow run on
 * - a single-reference dataset: AI links reviewed against one human reference, and
 * - a dataset with an anonymous three-annotator panel: counts per label, never who chose what.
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

test("Single-reference dataset: choose it, see only its opportunities, correct a mention, authorize its document, preview, save, undo", async ({ page, request }) => {
  const single = (await datasets(request)).find((d) => d.annotation_versions.filter((v) => v.kind === "reference").length === 1 && !d.annotator_panel);
  expect(single, "a single-reference text dataset is integrated").toBeTruthy();
  await page.goto("/?dataset=aida-conll-yago");
  await expect(page.getByTestId("governance-overview")).toBeVisible();
  await chooseDataset(page, single!.id);

  // View 1: this dataset's opportunities only, with the AI run under review and one reference.
  const overview = page.getByTestId("governance-overview");
  await expect(page.getByTestId("dataset-strip-name")).toHaveText(single!.name);
  await expect(page.getByTestId("dataset-strip-working")).toContainText("ReFinED");
  await expect(overview.locator("[data-testid^='population-']")).toHaveCount(single!.cases.length);
  const caseId = new URL(page.url()).searchParams.get("plan")!;
  expect(single!.cases).toContain(caseId);

  // View 2: the real document text, and the one reference disagreeing with the AI here.
  await expect(page.getByTestId("source-diagnosis")).toHaveAttribute("data-source-kind", "text");
  await expect(page.getByTestId("document-reader")).toBeVisible();
  await expect(page.getByTestId("evidence-current")).toBeVisible();
  // One alternative target, proposed by the one human reference.
  const disagree = page.locator("[data-testid='interpretation-target']:not([data-current])");
  await expect(disagree).toHaveCount(1);
  const referenceSays = (await disagree.locator("strong").textContent())!;
  await expect(page.getByTestId("annotator-panel")).toHaveCount(0);

  // View 3: an ordinary correction by default (no policy question with one reference).
  await expect(page.getByTestId("decision-action-correct")).toHaveAttribute("aria-pressed", "true");
  const panel = page.getByTestId("authority-decision-panel");
  await panel.getByRole("button", { name: "Replace entity" }).click();
  const target = panel.getByRole("combobox", { name: "Replace with" });
  const option = target.locator("option").filter({ hasText: referenceSays });
  await target.selectOption((await option.first().getAttribute("value"))!);
  await panel.getByLabel("Rationale").fill("the reference names the entity this text means");
  await panel.getByRole("button", { name: "Authorize a wider scope" }).click();
  await panel.getByRole("radio", { name: "This document" }).click();
  await panel.getByTestId("preview-reference-decision").click();

  // View 4 and the plan panel preview the same consequences; nothing is written yet.
  await expect(panel.getByTestId("preview-counts-changed")).not.toHaveAttribute("data-count", "0");
  const changed = await panel.getByTestId("preview-counts-changed").getAttribute("data-count");
  await expect(page.getByTestId("plan-impact")).toHaveAttribute("data-state", "preview");
  await expect(page.getByTestId("plan-impact-count-changed")).toHaveAttribute("data-count", changed!);
  expect(await decisions(request, caseId)).toEqual([]);

  // Save, retract, undo: versioned, with history kept.
  await panel.getByTestId("save-reference-decision").click();
  const saved = panel.locator("[data-testid^='saved-decision-']");
  await expect(saved).toHaveAttribute("data-version", "1");
  await saved.getByRole("button", { name: /^Retract/ }).click();
  await expect(saved).toHaveAttribute("data-status", "retracted");
  await saved.getByRole("button", { name: /^Undo/ }).click();
  await expect(saved).toHaveAttribute("data-version", "3");
  const [decision] = await decisions(request, caseId);
  expect(decision).toMatchObject({ kind: "explicit_label", status: "active", version: 3 });
});

test("Annotator-panel dataset: counts per label, the split named, and no policy assumed from a split", async ({ page, request }) => {
  const paneled = (await datasets(request)).find((d) => d.annotator_panel);
  expect(paneled, "a dataset with an annotator panel is integrated").toBeTruthy();
  await page.goto(`/?dataset=${paneled!.id}`);
  await expect(page).toHaveURL(new RegExp(`[?&]dataset=${paneled!.id}&plan=[\\w-]+`));
  await expect(page.getByTestId("dataset-strip")).toContainText(`${paneled!.annotator_panel!.size} anonymous annotators per text`);
  const overview = page.getByTestId("governance-overview");
  await expect(overview.locator("[data-testid^='population-']")).toHaveCount(paneled!.cases.length);
  await expect(overview.locator("[aria-current='true']")).toContainText(/annotators differ on \d+/);

  // View 2: the selected mention's panel, as counts per label and span.
  const evidence = page.getByTestId("annotator-panel");
  await expect(evidence).toBeVisible();
  await expect(evidence.getByTestId("annotator-detection")).toContainText(`of ${paneled!.annotator_panel!.size} marked it`);
  const votes = page.getByTestId("annotator-vote");
  expect(await votes.count()).toBeGreaterThan(0);
  for (const text of await votes.allTextContents()) expect(text).toMatch(new RegExp(`^\\d of ${paneled!.annotator_panel!.size} annotators`));
  // A split never opens on a policy decision by itself; correcting stays the default.
  await expect(page.getByTestId("decision-action-correct")).toHaveAttribute("aria-pressed", "true");
});
