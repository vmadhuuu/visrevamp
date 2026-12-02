import { expect, test, type Page } from "@playwright/test";

/**
 * Case study on Mewsli-9 English WikiNews (decision 303), against the real test-mode backend; nothing is stubbed and
 * no model is called. “Australia” in 42 news articles: ReFinED links most to the country and some to national teams.
 * The story mention was picked by reading the articles and the AI's own links, never the withheld Mewsli gold:
 * “Australia received its largest medal haul in Commonwealth Games history” is the country's delegation, but the AI
 * links it, with low confidence, to the netball team. The reviewer reads the evidence (View 2, both Usages), writes
 * a convention (View 3), corrects the mention from the AI's own candidates, previews the consequence (View 4), saves.
 * Screenshots go to docs/reference-planner/screenshots/mewsli-australia-*.png.
 */

const CASE = "mewsli9-en-australia";
const STORY = "mewsli:en-37062:4"; // “… Australia received its largest medal haul …”
const COUNTRY = "entity:Q408";
const shots = (name: string) => new URL(`../../docs/reference-planner/screenshots/mewsli-australia-${name}.png`, import.meta.url).pathname;

async function settle(page: Page) {
  await page.mouse.move(0, 0);
  await page.waitForTimeout(300);
}

test("Mewsli-9 “Australia”: read the article and its usages, write a convention, correct the medal-haul mention, preview, save", async ({ page, request }) => {
  test.setTimeout(120_000);
  const writes: string[] = [];
  page.on("request", (item) => {
    if (item.method() !== "GET" && /\/(?:decisions|conventions)(?:\/|$)/.test(new URL(item.url()).pathname)) writes.push(new URL(item.url()).pathname);
  });
  const datasets = (await (await request.get("/api/reference-plans/datasets")).json()) as Array<{ id: string; evaluation_withheld?: string[] }>;
  const mewsli = datasets.find((d) => d.id === "mewsli9-en")!;
  expect(mewsli.evaluation_withheld).toEqual(["Mewsli-9 links"]);

  await page.goto(`/?dataset=mewsli9-en&plan=${CASE}`);
  await expect(page.getByTestId("dataset-strip-working")).toContainText("ReFinED");
  for (const name of mewsli.evaluation_withheld!) await expect(page.getByText(name)).toHaveCount(0); // gold never shown
  const view4 = page.getByTestId("repair-scope-region");
  await expect(view4.locator("[data-testid^='overlay-case-']")).toHaveCount(42);
  await settle(page);
  await page.screenshot({ path: shots("1-overview") });

  // The story mention: selected from View 4's field, read in its article in View 2.
  await view4.getByTestId(`overlay-case-reference-plan:${STORY}`).click();
  const view2 = page.getByTestId("reference-evidence");
  await expect(view2.locator("[data-testid='reader-mention'][data-selected='true']")).toBeVisible();
  await expect(view2.getByTestId("document-reader")).toContainText("largest medal haul");
  await settle(page);
  await view2.screenshot({ path: shots("2-article") });

  // Usages: the clustergram, then the semantic axis poled on the AI's netball link.
  await view2.getByTestId("view2-tab-usages").click();
  await expect(view2.getByTestId("usage-clustergram")).toBeVisible();
  await settle(page);
  await view2.screenshot({ path: shots("3-usages") });
  await view2.getByTestId("view2-tab-usages2").click();
  await expect(view2.getByTestId("usage-axis")).toHaveAttribute("data-mode", "contrast");
  await settle(page);
  await view2.screenshot({ path: shots("4-usages-v2") });

  // View 3: the convention (recorded text; the plan is unchanged), authorized.
  const intent = page.getByTestId("annotation-intent");
  await intent.getByTestId("write-convention").click();
  await intent.getByLabel("Convention statement").fill(
    "A country's name means its national team only when that team is the side playing; a country's medals, people or places mean the country");
  await intent.getByLabel("Authority").fill("reviewer reading of the WikiNews articles");
  await intent.getByTestId("save-convention").click();
  const card = intent.locator("[data-testid^='convention-conv_']");
  await card.getByRole("button", { name: "Authorize" }).click();
  await expect(card.getByTestId("convention-state")).toHaveAttribute("data-state", "authorized");
  const conventionId = (await card.getAttribute("data-testid"))!.replace("convention-", "");
  expect(await (await request.get(`/api/reference-plans/cases/${CASE}/decisions`)).json()).toEqual([]);

  // The one-off correction, from the AI's own candidates: the country.
  const choice = page.getByTestId("intent-choice-one-mention");
  if ((await choice.getAttribute("aria-selected")) !== "true") await choice.click();
  const panel = page.getByTestId("authority-decision-panel");
  await panel.getByTestId("other-entity").click();
  await panel.locator(`[data-testid='candidate-card'][data-key='${COUNTRY}']`).click();
  await panel.getByLabel("Rationale").fill("the medal haul is the country's, across all sports, not the netball team's");
  await panel.getByLabel("Convention this decision implements").selectOption(conventionId);
  await panel.getByRole("radio", { name: "This mention" }).click();
  await panel.getByTestId("preview-reference-decision").click();
  await expect(panel.getByTestId("preview-counts-changed")).toHaveAttribute("data-count", "1");
  await expect(view4).toHaveAttribute("data-view4-mode", "consequences");
  await expect(view4.getByTestId("overlay-count-changed")).toHaveAttribute("data-count", "1");
  expect(await (await request.get(`/api/reference-plans/cases/${CASE}/decisions`)).json()).toEqual([]); // preview wrote nothing
  await settle(page);
  await page.screenshot({ path: shots("5-preview") });

  await panel.getByTestId("save-reference-decision").click();
  await expect(panel.locator("[data-testid^='saved-decision-']")).toHaveAttribute("data-version", "1");
  const [decision] = (await (await request.get(`/api/reference-plans/cases/${CASE}/decisions`)).json()) as Array<Record<string, unknown>>;
  expect(decision).toMatchObject({ kind: "explicit_label", status: "active", convention_id: conventionId });
  await settle(page);
  await page.screenshot({ path: shots("6-saved") });
  expect(writes.length).toBeGreaterThan(0);
});
