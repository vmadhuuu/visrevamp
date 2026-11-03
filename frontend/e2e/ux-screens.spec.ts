import { expect, test, type Page } from "@playwright/test";

/**
 * Before/after screenshots of Views 1-3 for the UI simplification passes. Opt-in: runs only when
 * UX_SHOTS names an output folder (e.g. UX_SHOTS=/tmp/shots npx playwright test e2e/ux-screens.spec.ts),
 * against the throwaway e2e backend, so saved decisions never reach a real database.
 */
const out = process.env.UX_SHOTS;
test.skip(!out, "set UX_SHOTS to capture screenshots");
// UX_VIEWPORT=1920x1080 captures the same scenarios at another size (default 1440x900).
const [width, height] = (process.env.UX_VIEWPORT ?? "1440x900").split("x").map(Number);
test.use({ viewport: { width, height } });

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
  await page.getByTestId("decision-action-correct").click();
  await panel.getByTestId("candidate-card").first().click();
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

// Scenarios for the first-time-reviewer pass: MSNBC ordinary correction, AIDA competing reference,
// Reddit entity disagreement (a mention found from the fixtures, not named here).
const FIXTURES = new URL("../../backend/app/reference_planner/fixtures/", import.meta.url);

test("scenario: MSNBC ordinary correction", async ({ page }) => {
  await page.goto("/?dataset=msnbc");
  await expect(page.getByTestId("document-reader")).toBeVisible();
  await views(page, "msnbc-ordinary");
});

test("scenario: AIDA competing reference", async ({ page }) => {
  await page.goto("/?dataset=aida-conll-yago&plan=wall-street");
  await expect(page.getByTestId("document-reader")).toBeVisible();
  await views(page, "aida-policy");
});

test("scenario: Reddit entity disagreement", async ({ page }) => {
  const { readFileSync } = await import("node:fs");
  const manifest = JSON.parse(readFileSync(new URL("datasets/reddit-el.json", FIXTURES), "utf8")) as { cases: string[] };
  let target: { caseId: string; occurrence: string } | null = null;
  for (const caseId of manifest.cases) {
    const data = JSON.parse(readFileSync(new URL(`${caseId}.json`, FIXTURES), "utf8")) as { occurrences: Array<{ id: string; panel?: { disagreement: string } }> };
    const hit = data.occurrences.find((item) => item.panel?.disagreement === "entity");
    if (hit) { target = { caseId, occurrence: hit.id }; break; }
  }
  expect(target).toBeTruthy();
  await page.goto(`/?dataset=reddit-el&plan=${target!.caseId}`);
  await expect(page.getByTestId("document-reader")).toBeVisible();
  const elsewhere = page.getByTestId("reference-across-contexts");
  await elsewhere.locator("summary").click();
  await elsewhere.getByTestId(`reference-occurrence-${target!.occurrence}`).click();
  await expect(page.getByTestId("annotator-panel")).toHaveAttribute("data-disagreement", "entity");
  await elsewhere.locator("summary").click();
  await page.getByTestId("reference-evidence").evaluate((element) => { element.scrollTop = 0; });
  await views(page, "reddit-entity");
});

test("scenario: MSNBC ordinary correction, previewed", async ({ page }) => {
  await page.goto("/?dataset=msnbc");
  const panel = page.getByTestId("authority-decision-panel");
  const referenceSays = (await page.locator("[data-testid='interpretation-target']:not([data-current])").first().locator("strong").textContent())!;
  await page.getByTestId("decision-action-correct").click();
  await panel.getByTestId("candidate-card").filter({ hasText: referenceSays }).first().click();
  await panel.getByLabel("Rationale").fill("the reference names the entity this text means");
  await panel.getByTestId("preview-reference-decision").click();
  await expect(panel.getByTestId("save-reference-decision")).toBeEnabled();
  await views(page, "msnbc-previewed");
});

test("scenario: AIDA broad policy, previewed", async ({ page }) => {
  await page.goto("/?dataset=aida-conll-yago&plan=wall-street");
  const panel = page.getByTestId("authority-decision-panel");
  await panel.getByTestId("source-chip-cleanconll").click();
  await panel.getByRole("radio", { name: "Every “Wall Street”" }).click();
  await panel.getByLabel("Justification for applying to every mention").fill("CleanCoNLL re-annotated this text consistently");
  await panel.getByLabel("Rationale").fill("Follow the re-annotation for this text");
  await panel.getByTestId("preview-reference-decision").click();
  await expect(panel.getByTestId("consequence-summary")).toBeVisible();
  await views(page, "aida-broad-previewed");
  await panel.getByRole("radiogroup", { name: "Scope" }).scrollIntoViewIfNeeded();
  await page.waitForTimeout(400);
  await page.getByTestId("entity-diagnosis-panel").screenshot({ path: `${out}/aida-broad-scope.png` });
});

test("scenario: phrase tree on a large population", async ({ page }) => {
  await page.goto("/?dataset=reddit-el");
  await expect(page.getByTestId("document-reader")).toBeVisible();
  const elsewhere = page.getByTestId("reference-across-contexts");
  await elsewhere.locator("summary").click();
  await elsewhere.getByTestId("contexts-tree").click();
  await expect(elsewhere.getByTestId("phrase-tree")).toBeVisible();
  const scrollTo = () => page.getByTestId("reference-evidence").evaluate((element) => {
    const target = element.querySelector("[data-testid='reference-across-contexts']") as HTMLElement;
    element.scrollTop = target.offsetTop - element.offsetTop - 8;
  });
  await scrollTo();
  await page.waitForTimeout(600);
  await page.getByTestId("source-diagnosis").screenshot({ path: `${out}/phrase-tree.png` });
  await elsewhere.getByTestId("contexts-lines").click();
  await scrollTo();
  await page.getByTestId("source-diagnosis").screenshot({ path: `${out}/context-lines.png` });
});
