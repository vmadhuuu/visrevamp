import { expect, test, type Page } from "@playwright/test";
import { lockSharedCases, unlockSharedCases } from "./sharedCases";

/**
 * Demo walkthrough: one correction, bounded propagation, on Reddit EL “he” (42 mentions, ReFinED as the working
 * annotation). Real test-mode backend; nothing is stubbed and no model is called. The only external answer is the
 * recorded Wikidata search for “usain bolt” (tests/fixtures/kg/search.json, scripts/record_entity_search.py).
 *
 * The story mention was picked by reading the comment and ReFinED's own links, not the withheld annotator gold:
 * in the comment under “Usain Bolt scores his first professional goal…”, ReFinED links three “he” to Bai He (a
 * Chinese footballer) and leaves a fourth NIL. All four refer to Bolt. The reviewer corrects one, first previews the
 * naive scope (every “he”: 42 change, including Trump, Harden, Musk… — overreach), narrows to “This comment” (exactly
 * the 4), saves (v1), and retracts (v2, history kept). The fifth “he” in the same thread (e7mr94h:0) is the “he”
 * inside “when”, a span artifact; the comment scope correctly leaves it alone.
 * Screenshots: docs/reference-planner/screenshots/reddit-he-*.png.
 */

const CASE = "reddit-el-he";
const COMMENT = "reddit:comment:e7mof4r";
const STORY = `${COMMENT}:7`; // “I hope [he] is successful in this.” ReFinED: Bai He, 0.80
const BOLT = "entity:Q1189";
const IN_COMMENT = [2, 3, 5, 7].map((i) => `reference-plan:${COMMENT}:${i}`);
const shots = (name: string) => new URL(`../../docs/reference-planner/screenshots/reddit-he-${name}.png`, import.meta.url).pathname;

async function settle(page: Page) {
  await page.mouse.move(0, 0);
  await page.waitForTimeout(300);
}

// eslint-disable-next-line no-empty-pattern -- no fixture is needed, only testInfo
test.beforeEach(async ({}, testInfo) => lockSharedCases(testInfo));
test.afterEach(async ({ request }) => {
  try {
    const decisions = (await (await request.get(`/api/reference-plans/cases/${CASE}/decisions`)).json()) as Array<{ id: string; version: number; status: string }>;
    for (const d of decisions.filter((item) => item.status !== "retracted"))
      await request.post(`/api/reference-plans/decisions/${d.id}/retract`, { data: { expected_version: d.version, reason: "e2e cleanup" } });
  } finally {
    await unlockSharedCases();
  }
});

test("Reddit “he”: correct one Bai He link to Usain Bolt, see every-“he” overreach, narrow to the comment (4), save, retract", async ({ page, request }) => {
  test.setTimeout(120_000);
  const before = (await (await request.get(`/api/reference-plans/cases/${CASE}/decisions`)).json()) as Array<{ id: string }>;
  const known = new Set(before.map((d) => d.id));

  // 1 · Overview: 42 “he” mentions, nothing proposed yet.
  await page.goto(`/?dataset=reddit-el&plan=${CASE}`);
  const view4 = page.getByTestId("repair-scope-region");
  await expect(view4.locator("[data-testid^='overlay-case-']")).toHaveCount(42);
  await settle(page);
  await page.screenshot({ path: shots("1-overview") });

  // 2 · Evidence: the selected mention in its comment; ReFinED says Bai He.
  // Points can overlap in the field; select by keyboard (the point's own Enter handler) so the click is never stolen.
  await view4.getByTestId(`overlay-case-reference-plan:${STORY}`).focus();
  await page.keyboard.press("Enter");
  const view2 = page.getByTestId("reference-evidence");
  await expect(view2).toContainText("I hope");
  await expect(view2).toContainText("Bai He");
  await settle(page);
  await page.screenshot({ path: shots("2-evidence") });

  // 3 · Correct it: Usain Bolt is not among ReFinED's candidates, so search Wikidata (recorded answer).
  const choice = page.getByTestId("intent-choice-one-mention");
  if ((await choice.getAttribute("aria-selected")) !== "true") await choice.click();
  const panel = page.getByTestId("authority-decision-panel");
  await panel.getByTestId("other-entity").click();
  await panel.getByTestId("candidate-search").fill("Usain Bolt");
  const search = page.waitForResponse((response) => response.url().includes("/entity-search") && response.ok());
  await panel.getByTestId("search-wikidata").click();
  await search;
  await panel.locator(`[data-testid='candidate-card'][data-key='${BOLT}']`).click();
  await panel.getByLabel("Rationale").fill("The comment is about Usain Bolt; “he” is Bolt, not the footballer Bai He.");

  // 4 · Naive propagation: every “he” in the corpus. The preview shows the overreach; nothing is saved.
  await panel.getByTestId("scope-choice-corpus").click();
  await panel.getByLabel("Justification for applying to every mention").fill("Trying the broadest scope first.");
  await panel.getByTestId("preview-reference-decision").click();
  await expect(panel.getByTestId("preview-counts-changed")).toHaveAttribute("data-count", "42");
  await expect(view4.getByTestId("overlay-count-changed")).toHaveAttribute("data-count", "42");
  await settle(page);
  await page.screenshot({ path: shots("3-overreach") });

  // 5 · Bounded propagation: this comment. Exactly its four “he” change (3 Bai He + 1 NIL → Usain Bolt); 38 untouched.
  await panel.getByTestId("scope-choice-document").click();
  // Once a draft is previewed, a scope change re-previews by itself; otherwise ask for it.
  const again = panel.getByTestId("preview-reference-decision");
  if (await again.isVisible()) await again.click();
  await expect(panel.getByTestId("preview-counts-changed")).toHaveAttribute("data-count", "4");
  await expect(view4.getByTestId("overlay-count-changed")).toHaveAttribute("data-count", "4");
  const changed = await view4.locator("[data-testid^='overlay-case-'][data-status='changed']").evaluateAll((items) => items.map((item) => item.getAttribute("data-case-id")).sort());
  expect(changed).toEqual([...IN_COMMENT].sort());
  // Same thread, other comment: the “he” inside “when” is not reached.
  await expect(view4.getByTestId("overlay-case-reference-plan:reddit:comment:e7mr94h:0")).not.toHaveAttribute("data-status", "changed");
  const after = (await (await request.get(`/api/reference-plans/cases/${CASE}/decisions`)).json()) as Array<{ id: string }>;
  expect(after.length).toBe(before.length); // previews wrote nothing
  await settle(page);
  await page.screenshot({ path: shots("4-bounded-preview") });

  // 6 · Approve: save the decision (v1). The saved plan shows the same four changes.
  await panel.getByTestId("save-reference-decision").click();
  const saved = page.locator("[data-testid^='saved-decision-'][data-status='active']");
  await expect(saved).toHaveCount(1);
  await expect(saved).toHaveAttribute("data-version", "1");
  const decisions = (await (await request.get(`/api/reference-plans/cases/${CASE}/decisions`)).json()) as Array<{ id: string; kind: string; status: string; scope: { kind: string; document_ids: string[] } }>;
  const mine = decisions.find((d) => !known.has(d.id))!;
  expect(mine).toMatchObject({ kind: "explicit_label", status: "active", scope: { kind: "document", document_ids: [COMMENT] } });
  const plan = (await (await request.get(`/api/reference-plans/cases/${CASE}/plan`)).json()) as { counts: Record<string, number> };
  expect(plan.counts).toMatchObject({ changed: 4, retained: 38 });
  await page.getByTestId("saved-decisions").evaluate((el) => ((el as HTMLDetailsElement).open = true));
  await settle(page);
  await page.screenshot({ path: shots("5-saved") });

  // 7 · Retract: the decision stays listed as retracted (v2) and its history keeps v1.
  await page.getByRole("button", { name: `Retract ${mine.id}` }).click();
  await expect(page.getByTestId(`saved-decision-${mine.id}`)).toHaveAttribute("data-status", "retracted");
  await expect(page.getByTestId(`saved-decision-${mine.id}`)).toHaveAttribute("data-version", "2");
  const history = (await (await request.get(`/api/reference-plans/decisions/${mine.id}/versions`)).json()) as Array<{ version: number; action: string }>;
  expect(history.map((v) => v.version)).toEqual([1, 2]);
  await settle(page);
  await page.screenshot({ path: shots("6-retracted") });
});
