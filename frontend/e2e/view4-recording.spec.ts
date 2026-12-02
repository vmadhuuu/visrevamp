import { mkdirSync, readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { lockSharedCases, unlockSharedCases } from "./sharedCases";

/**
 * A short recording of View 4's Proposed-entity layout switching A (now) → B (proposed) → A → B on the real Reddit
 * "people" case (recorded contextual answers, replayed). Saved to docs/reference-planner/screenshots/.
 */

test.use({ video: { mode: "on", size: { width: 1440, height: 900 } } });

const API = "/api/reference-plans";
const SHOTS = new URL("../../docs/reference-planner/screenshots/", import.meta.url).pathname;
const spec = JSON.parse(readFileSync(new URL("../../backend/tests/fixtures/conventions/contextual/reddit-el-people-walkthrough.json", import.meta.url), "utf-8"));

// eslint-disable-next-line no-empty-pattern -- no fixture is needed, only testInfo
test.beforeEach(async ({}, testInfo) => lockSharedCases(testInfo));
test.afterEach(async ({ request }) => {
  try {
    const conventions = (await (await request.get(`${API}/cases/reddit-el-people/conventions`)).json()) as Array<{ id: string; version: number; status: string }>;
    for (const convention of conventions.filter((item) => item.status !== "retracted"))
      await request.post(`${API}/conventions/${convention.id}/retract`, { data: { expected_version: convention.version, reason: "e2e cleanup" } });
  } finally {
    await unlockSharedCases();
  }
});

test("Reddit “people”: A → B in Proposed entity (recording)", async ({ page, request }) => {
  test.setTimeout(120_000);
  mkdirSync(SHOTS, { recursive: true });
  const made = await request.post(`${API}/cases/reddit-el-people/convention-drafts/authorize`, {
    data: { convention: spec.convention, body: spec.interpretation, examples: spec.examples, reason: "e2e: recording" } });
  expect(made.status()).toBe(201);
  const { convention } = (await made.json()) as { convention: { id: string } };
  await page.goto("/?dataset=reddit-el&plan=reddit-el-people");
  const panel = page.getByTestId(`interpretation-${convention.id}`);
  await panel.getByTestId("approve-interpretation").click();
  await expect(panel.getByTestId("interpretation-live")).toBeVisible({ timeout: 20_000 });
  const view4 = page.getByTestId("repair-scope-region");
  await view4.getByTestId("overlay-layout-entity").click();
  await view4.getByTestId("overlay-show-A").click();
  await page.waitForTimeout(1800);
  for (const side of ["B", "A", "B"] as const) {
    await view4.getByTestId(`overlay-show-${side}`).click();
    await page.waitForTimeout(2200);
  }
  const video = page.video()!;
  await page.close();
  await video.saveAs(`${SHOTS}view4-people-entity-A-to-B.webm`); // waits until the recording is complete
});
