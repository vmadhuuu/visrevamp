import { expect, test, type Page } from "@playwright/test";

/**
 * Before/after screenshots of Views 1-3 for the UI simplification passes. Opt-in: runs only when
 * UX_SHOTS names an output folder (e.g. UX_SHOTS=/tmp/shots npx playwright test e2e/ux-screens.spec.ts),
 * against the throwaway e2e backend, so saved decisions never reach a real database.
 */
const out = process.env.UX_SHOTS;
test.skip(!out, "set UX_SHOTS to capture screenshots");

async function views(page: Page, name: string) {
  await page.waitForTimeout(1500);
  await page.screenshot({ path: `${out}/${name}-page.png` });
  await page.locator("main > aside").first().screenshot({ path: `${out}/${name}-view1.png` });
  await page.getByTestId("source-diagnosis").screenshot({ path: `${out}/${name}-view2.png` });
  await page.getByTestId("entity-diagnosis-panel").screenshot({ path: `${out}/${name}-view3.png` });
}

test("ordinary correction (one AI source)", async ({ page }) => {
  await page.goto("/?plan=washington");
  await expect(page.getByTestId("source-diagnosis")).toBeVisible();
  await views(page, "ordinary");
});

test("policy disagreement (references disagree)", async ({ page }) => {
  await page.goto("/?plan=wall-street");
  await expect(page.getByTestId("source-diagnosis")).toBeVisible();
  await views(page, "policy");
});

test("exception to a saved broader decision", async ({ page, request }) => {
  const existing = await (await request.get("/api/reference-plans/cases/england/decisions")).json() as unknown[];
  if (!existing.length) await request.post("/api/reference-plans/cases/england/decisions", { data: {
    kind: "select_reference", reference: "cleanconll", rationale: "CleanCoNLL governs this text",
    scope: { kind: "corpus", surface: "England", justification: "one reference for the surface" } } });
  await page.goto("/?plan=england");
  await expect(page.getByTestId("source-diagnosis")).toBeVisible();
  await page.getByTestId("decision-action-exception").click();
  await views(page, "exception");
});

// The table dataset (MAmmoTab25) is captured from the running dev server, which has the real data;
// the throwaway e2e backend has no ingested table dataset.

test("ordinary correction, previewed (not saved)", async ({ page }) => {
  await page.goto("/?plan=washington");
  const panel = page.getByTestId("authority-decision-panel");
  await panel.getByRole("button", { name: "Replace entity" }).click();
  const select = panel.getByRole("combobox", { name: "Replace with" });
  const values = await select.locator("option").evaluateAll((options) => options.map((option) => (option as HTMLOptionElement).value).filter((value) => value && value !== "missing"));
  await select.selectOption(values[values.length - 1]);
  await panel.getByLabel("Rationale").fill("the context names another entity");
  await panel.getByTestId("preview-reference-decision").click();
  await expect(panel.getByTestId("save-reference-decision")).toBeEnabled();
  await views(page, "ordinary-previewed");
});

test("single-reference text dataset", async ({ page }) => {
  await page.goto("/?dataset=msnbc");
  await expect(page.getByTestId("document-reader")).toBeVisible();
  await views(page, "msnbc");
});

test("annotator-panel text dataset", async ({ page }) => {
  await page.goto("/?dataset=reddit-el");
  await expect(page.getByTestId("annotator-panel")).toBeVisible();
  await views(page, "reddit");
});
