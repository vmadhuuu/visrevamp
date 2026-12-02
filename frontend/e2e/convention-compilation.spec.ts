import { readFileSync } from "node:fs";
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { lockSharedCases, unlockSharedCases } from "./sharedCases";

/**
 * Intent-to-repair compilation end to end, on the real test-mode backend, for a table case and a
 * text case through the same mechanism: the reviewer writes and authorizes a convention, writes its
 * structured interpretation (reviewer-authored fixtures; the agent is not called), approves it, and
 * compiles it. Compilation reads recorded Wikidata answers (REFERENCE_KG_REPLAY in the Playwright
 * config), proposes planner drafts and verifies them; no decision is written.
 */

type Spec = { case_id: string; convention: Record<string, string>; interpretation: unknown };
const spec = (name: string) => JSON.parse(readFileSync(new URL(`../../backend/tests/fixtures/conventions/${name}.json`, import.meta.url), "utf-8")) as Spec;

/** Leave no authorized convention behind: other specs share this backend and expect none (View 4 and
 * the dock would otherwise, correctly, show its compiled proposal). Retraction is versioned, not a delete. */
// eslint-disable-next-line no-empty-pattern -- no fixture is needed, only testInfo
test.beforeEach(async ({}, testInfo) => lockSharedCases(testInfo));
test.afterEach(async ({ request }) => {
  try {
    for (const caseId of ["england", "mammotab-los-angeles"]) {
      const conventions = (await (await request.get(`/api/reference-plans/cases/${caseId}/conventions`)).json()) as Array<{ id: string; version: number; status: string }>;
      for (const convention of conventions.filter((item) => item.status !== "retracted"))
        await request.post(`/api/reference-plans/conventions/${convention.id}/retract`, { data: { expected_version: convention.version, reason: "e2e cleanup" } });
    }
  } finally {
    await unlockSharedCases(); // only after the cleanup: the next writer starts from no convention
  }
});

async function decisions(request: APIRequestContext, caseId: string) {
  return (await (await request.get(`/api/reference-plans/cases/${caseId}/decisions`)).json()) as unknown[];
}

async function authorizeConvention(page: Page, convention: Record<string, string>) {
  const intent = page.getByTestId("annotation-intent");
  await intent.getByTestId("write-convention").click();
  await intent.getByLabel("Convention statement").fill(convention.statement);
  for (const [label, key] of [["Applies when", "applies_when"], ["Granularity", "granularity"], ["Authority", "authority"], ["Exceptions", "exceptions"]])
    await intent.getByLabel(label).fill(convention[key]);
  await intent.getByTestId("save-convention").click();
  // The card just saved is the one draft (earlier, retracted conventions stay listed); follow it by its id.
  const testId = await intent.locator("[data-testid^='convention-conv_'][data-state='draft']").getAttribute("data-testid");
  const card = intent.getByTestId(testId!);
  await card.getByRole("button", { name: "Authorize" }).click();
  await expect(card.getByTestId("convention-state")).toHaveAttribute("data-state", "authorized");
  return (await card.getAttribute("data-testid"))!.replace("convention-", "");
}

async function interpretApproveCompile(page: Page, conventionId: string, interpretation: unknown) {
  const panel = page.getByTestId(`interpretation-${conventionId}`);
  await panel.getByTestId("write-interpretation").click();
  await panel.getByLabel("Interpretation (JSON)").fill(JSON.stringify(interpretation));
  await panel.getByTestId("save-interpretation").click();
  await expect(panel.getByTestId("interpretation-state")).toHaveAttribute("data-state", "proposed");
  await expect(panel.getByTestId("clause-ungrounded")).toHaveCount(1); // the assumption is shown as inference
  await panel.getByTestId("approve-interpretation").click();
  await expect(panel.getByTestId("interpretation-state")).toHaveAttribute("data-state", "approved");
  await expect(panel.getByTestId("interpretation-live")).toBeVisible(); // approving computes its repairs
  await panel.getByTestId("interpretation-details").locator("summary").first().click();
  const result = panel.getByTestId("compilation-result");
  await expect(result).toBeVisible();
  await expect(result.getByTestId("compilation-stale")).toHaveCount(0);
  return result;
}

test("Table: club versus season-specific entity — interpret, approve, compile; retrieved season targets are verified; nothing saved", async ({ page, request }) => {
  const { case_id, convention, interpretation } = spec("mammotab-los-angeles");
  await page.goto(`/?dataset=mammotab&plan=${case_id}`);
  await expect(page.getByTestId("annotation-intent")).toBeVisible();
  const result = await interpretApproveCompile(page, await authorizeConvention(page, convention), interpretation);
  await expect(result).toContainText("18 in scope · 17 eligible proposals (17 retrieved beyond the linkers' candidates) · 0 need review · 1 not eligible");
  await expect(result.getByTestId("eligibility-eligible-passed")).toHaveText("17");
  await expect(result.getByTestId("eligibility-not_eligible-failed")).toHaveText("1");
  await expect(result.getByTestId("precedence")).toHaveAttribute("data-preserved", "true");
  await expect(result.getByTestId("assessment-mammotab:SDQMMGHJ:13:3")).toContainText("2007 Los Angeles Angels of Anaheim season");
  expect(await decisions(request, case_id)).toEqual([]);
});

test("Text: country versus national team — the same mechanism; a contradicted proposal needs review; nothing saved", async ({ page, request }) => {
  const { case_id, convention, interpretation } = spec("england");
  await page.goto(`/?dataset=aida-stress-tests&plan=${case_id}`);
  await expect(page.getByTestId("annotation-intent")).toBeVisible();
  const result = await interpretApproveCompile(page, await authorizeConvention(page, convention), interpretation);
  await expect(result).toContainText("27 in scope · 1 eligible proposals · 1 need review · 0 not eligible · 25 no change");
  await expect(result.getByTestId("eligibility-no_change-passed")).toHaveText("25");
  // Passes every encoded obligation, yet CleanCoNLL links the country: held back for review, not called correct.
  await expect(result.getByTestId("eligibility-needs_review-passed")).toHaveText("1");
  await expect(result.getByTestId("assessment-aida:1113:12")).toHaveAttribute("data-eligibility", "needs_review");
  await expect(result.getByTestId("semantic-caveat")).toContainText("does not make a link correct");
  expect(await decisions(request, case_id)).toEqual([]);
});
