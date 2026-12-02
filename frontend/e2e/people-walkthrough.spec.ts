import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { lockSharedCases, unlockSharedCases } from "./sharedCases";

/**
 * Case B in a real browser: Reddit "people" → challenge "Get a grip, people." → the AI's reusable refinement →
 * the exact A/B consequences → authorization in View 3. The test-mode backend replays the Wikidata answers and the
 * model's answers recorded by backend/scripts/record_people_walkthrough.py through the same calls (no live model).
 * The convention and its two accepted examples are authorized through the endpoint View 3's "Authorize convention"
 * calls; every later step is the interface. Screenshots go to docs/reference-planner/screenshots/.
 */

type Walkthrough = { case_id: string; convention: Record<string, string>; interpretation: unknown; examples: unknown[]; challenged: string };
const spec = JSON.parse(readFileSync(new URL("../../backend/tests/fixtures/conventions/contextual/reddit-el-people-walkthrough.json", import.meta.url), "utf-8")) as Walkthrough;
const shots = (name: string) => new URL(`../../docs/reference-planner/screenshots/people-${name}.png`, import.meta.url).pathname;
const glyph = (occurrenceId: string) => `overlay-case-reference-plan:${occurrenceId}`;

// eslint-disable-next-line no-empty-pattern -- no fixture is needed, only testInfo
test.beforeEach(async ({}, testInfo) => lockSharedCases(testInfo));
test.afterEach(async ({ request }) => {
  try {
    const conventions = (await (await request.get(`/api/reference-plans/cases/${spec.case_id}/conventions`)).json()) as Array<{ id: string; version: number; status: string }>;
    for (const convention of conventions.filter((item) => item.status !== "retracted"))
      await request.post(`/api/reference-plans/conventions/${convention.id}/retract`, { data: { expected_version: convention.version, reason: "e2e cleanup" } });
  } finally {
    await unlockSharedCases();
  }
});

test("Reddit “people”: challenge “Get a grip, people.”, preview the AI's refinement, authorize it in View 3", async ({ page, request }) => {
  test.setTimeout(120_000);
  const made = await request.post(`/api/reference-plans/cases/${spec.case_id}/convention-drafts/authorize`, {
    data: { convention: spec.convention, body: spec.interpretation, examples: spec.examples, reason: "walkthrough: the reviewer's convention and accepted examples" } });
  expect(made.status()).toBe(201);
  const { convention } = (await made.json()) as { convention: { id: string } };

  await page.goto(`/?dataset=reddit-el&plan=${spec.case_id}`);
  const panel = page.getByTestId(`interpretation-${convention.id}`);
  await expect(panel.getByTestId("approve-interpretation")).toBeVisible();
  await expect(panel.getByTestId("reading-requirements").first()).toBeVisible();
  await page.getByTestId("entity-diagnosis-panel").screenshot({ path: shots("1-view3-reading") });

  // Approve: the reading is compiled with each in-scope occurrence read in context (recorded answers).
  await panel.getByTestId("approve-interpretation").click();
  await expect(panel.getByTestId("contextual-status")).toHaveAttribute("data-status", "run");
  await expect(panel.getByTestId("interpretation-live")).toContainText("17 repairs proposed in View 4");
  const view4 = page.getByTestId("repair-scope-region");
  await expect(view4.getByTestId("overlay-count-changed")).toHaveAttribute("data-count", "17");
  await page.screenshot({ path: shots("2-initial-proposals") });

  // The challenged occurrence, read in context: a proposed repair NIL → people.
  await view4.getByTestId(glyph(spec.challenged)).click();
  const card = view4.getByTestId("occurrence-card");
  await expect(card).toHaveAttribute("data-occurrence", spec.challenged);
  await expect(card.getByTestId("occurrence-context")).toHaveCount(0); // the passage is View 2's, not repeated in the drawer
  await expect(card.getByTestId("occurrence-context-reading")).toHaveAttribute("data-status", "applies");
  // View source: View 2 shows the mention in its comment and flashes it.
  await card.getByTestId("inspect-in-view2").click();
  await expect(page.locator("[data-testid='reader-mention'][data-selected='true']")).toHaveAttribute("data-flash", /\d+/);
  await view4.screenshot({ path: shots("3-occurrence-card") });

  // Challenge it; A is the exact exception, B the AI's reusable refinement (P3, asked as soon as the challenge is recorded), checked by the backend.
  // The drawer beside the field: the card, then what is wrong (default: shouldn't be repaired), then one click.
  await expect(view4.getByTestId("challenge-drawer")).toHaveAttribute("data-open", "true");
  await view4.getByTestId("challenge-drawer").getByTestId("challenge-this-repair").click();
  const flow = view4.getByTestId("challenge-flow");
  await expect(flow.getByTestId("refinement-option-exception")).toBeVisible();
  await expect(flow.getByTestId("refinement-why")).toBeVisible({ timeout: 20_000 });
  await flow.getByTestId("refinement-why").locator("summary").click();  // the AI's distinction is one click away
  await expect(flow.getByTestId("refinement-distinction")).toBeVisible();
  await expect(flow.getByTestId("refinement-changes")).toContainText("in context:");
  await expect(flow.getByTestId("refinement-constraints")).toHaveAttribute("data-supported", "true");
  await flow.getByTestId("preview-rule").click();
  await expect(flow.getByTestId("refinement-preview")).toHaveAttribute("data-complete", "true");
  // The exact consequences: one repair withdrawn (the challenged one), nothing else.
  await expect(view4.getByTestId("boundary-leaves")).toHaveAttribute("data-count", "1");
  await expect(view4.getByTestId("boundary-unchanged")).toContainText("57");
  await expect(flow.getByTestId("ripple-local")).toBeVisible();
  await page.screenshot({ path: shots("4-refinement-preview") });

  // View 3: the original intent, the proposed change, the exact impact, one explicit authorization.
  await view4.getByTestId("review-refinement").click();
  const review = page.getByTestId("refinement-review");
  await expect(review.getByTestId("refinement-distinction")).toBeVisible();
  await expect(review.getByTestId("refinement-constraints")).toHaveAttribute("data-supported", "true");
  await expect(review.getByTestId("refinement-preview")).toContainText("1 repair prevented");
  await expect(review.getByTestId("acknowledge-beyond")).toHaveCount(0); // nothing beyond the challenged occurrence
  await expect(review.getByTestId("refinement-change")).toContainText("In context:");
  await review.getByTestId("authorization-reason").scrollIntoViewIfNeeded();
  await page.screenshot({ path: shots("5-view3-review") });
  await review.getByTestId("authorization-reason").fill("addressing the readers is not a reference to people in general");
  await review.getByTestId("authorize-refinement").click();
  await expect(review).toHaveCount(0);

  // Recompiled from the pinned judgments and the previewed check: exactly the preview, nothing applied.
  await expect(view4.getByTestId("overlay-count-changed")).toHaveAttribute("data-count", "16");
  await page.screenshot({ path: shots("6-authorized") });
  const challenges = (await (await request.get(`/api/reference-plans/cases/${spec.case_id}/challenges`)).json()) as Array<{ status: string }>;
  expect(challenges.map((c) => c.status)).toEqual(["authorized"]);
});
