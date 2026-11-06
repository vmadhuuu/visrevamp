import { expect, test, type Page } from "@playwright/test";

/** View 3 B (one-off repair decisions) is collapsed by default: open it before using its panel. */
async function openOneOff(page: Page) {
  const toggle = page.getByTestId("open-repair-decision");
  if ((await toggle.getAttribute("aria-expanded")) === "false") await toggle.click();
}

/**
 * The reported journey on the real test-mode backend: Reddit EL "administration" → read its source in
 * View 2 → specify a repair in View 3 → preview it → View 4 and the dock show the same what-if. A
 * disabled "Preview changes" always says what is missing; a valid preview that changes nothing says so.
 */
test("Reddit administration: disabled preview explains itself; zero-change and real previews are explicit and consistent across Views 3, 4 and the dock", async ({ page, request }) => {
  await page.goto("/?dataset=reddit-el&plan=reddit-el-administration");
  await openOneOff(page);
  const view4 = page.getByTestId("repair-scope-region");
  await expect(view4.getByTestId("view4-state")).toHaveText("Exploring current annotations");
  await expect(page.getByTestId("plan-impact-exploring")).toBeVisible();
  await expect(page.getByTestId("document-reader")).toBeVisible(); // View 2: the source text

  const panel = page.getByTestId("authority-decision-panel");
  const preview = panel.getByTestId("preview-reference-decision");
  // What the user did: chose "every administration" and wrote its justification, without choosing a target.
  await panel.getByTestId("scope-choice-corpus").click();
  await panel.getByLabel("Justification for applying to every mention").fill("every administration");
  await expect(preview).toBeDisabled();
  await expect(panel.getByTestId("preview-blocked-reason")).toContainText("Choose what “administration” should refer to");
  // Choosing the current link (keep): the next missing requirement is said, not hidden.
  await panel.getByTestId("entity-card").first().click();
  await expect(panel.getByTestId("preview-blocked-reason")).toContainText("Give a rationale");
  await panel.getByLabel("Rationale").fill("the current link is what the posts mean");
  await expect(preview).toBeEnabled();
  await preview.click();
  // A valid preview that changes nothing says so explicitly.
  await expect(panel.getByTestId("preview-delta-count")).toContainText("0 mentions would change");
  await expect(panel.getByTestId("preview-no-change")).toContainText("no annotation would change");
  await expect(view4.getByTestId("view4-state")).toHaveText("What-if preview · not authorized");
  await expect(page.getByTestId("plan-impact")).toHaveAttribute("data-state", "preview");
  // A real change: another target; View 3, View 4 and the dock report the planner's same count.
  await panel.getByTestId("other-entity").click();
  const current = await panel.getByTestId("entity-card").first().getAttribute("data-key");
  await panel.locator(`[data-testid='candidate-card']:not([data-key='${current}'])`).first().click();
  await expect(panel.getByTestId("preview-blocked-reason")).toHaveCount(0);
  // Once previewed, an edit that still makes a complete decision is re-previewed automatically.
  await expect(panel.getByTestId("preview-counts-changed")).not.toHaveAttribute("data-count", "0");
  const changed = await panel.getByTestId("preview-counts-changed").getAttribute("data-count");
  expect(Number(changed)).toBeGreaterThan(0);
  await expect(page.getByTestId("plan-impact-count-changed")).toHaveAttribute("data-count", changed!);
  await expect(view4.getByTestId("overlay-count-changed")).toHaveAttribute("data-count", changed!);
  await expect(page.getByTestId("plan-impact-baseline")).toContainText("A · Saved plan");
  expect(await (await request.get("/api/reference-plans/cases/reddit-el-administration/decisions")).json()).toEqual([]); // nothing written
});
