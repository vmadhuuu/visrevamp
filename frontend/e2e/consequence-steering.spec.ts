import { readFileSync } from "node:fs";
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { lockSharedCases, unlockSharedCases } from "./sharedCases";

/**
 * Consequence-driven steering end to end, on the real test-mode backend: select consequences in View 4
 * → challenge an outcome → propose a refinement → preview it (non-destructive, same radial geometry)
 * → authorize it in View 3 → recompiled. Text (AIDA England) and table (MAmmoTab Los Angeles) through
 * the same planner; recorded Wikidata answers (REFERENCE_KG_REPLAY); reviewer-authored interpretations.
 */

type Spec = { case_id: string; convention: Record<string, string>; interpretation: unknown };
const spec = (name: string) => JSON.parse(readFileSync(new URL(`../../backend/tests/fixtures/conventions/${name}.json`, import.meta.url), "utf-8")) as Spec;
const caseOf = (occurrenceId: string) => `reference-plan:${occurrenceId}`;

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

async function compiledConvention(page: Page, name: string) {
  const { convention, interpretation } = spec(name);
  const intent = page.getByTestId("annotation-intent");
  await intent.getByTestId("write-convention").click();
  await intent.getByLabel("Convention statement").fill(convention.statement);
  await intent.getByTestId("save-convention").click();
  // The card just saved is the one draft (earlier, retracted conventions stay listed); follow it by its id.
  const testId = await intent.locator("[data-testid^='convention-conv_'][data-state='draft']").getAttribute("data-testid");
  const card = intent.getByTestId(testId!);
  await card.getByRole("button", { name: "Authorize" }).click();
  const id = (await card.getAttribute("data-testid"))!.replace("convention-", "");
  const panel = page.getByTestId(`interpretation-${id}`);
  await panel.locator("summary").first().click();
  await panel.getByTestId("write-interpretation").click();
  await panel.getByLabel("Interpretation (JSON)").fill(JSON.stringify(interpretation));
  await panel.getByTestId("save-interpretation").click();
  await panel.getByTestId("approve-interpretation").click();
  await expect(panel.getByTestId("interpretation-state")).toHaveAttribute("data-state", "approved");
  await panel.getByTestId("compile-interpretation").click();
  await expect(panel.getByTestId("compilation-result")).toBeVisible();
  return panel;
}

/** Every glyph's and petal's position: the radial geometry, which a preview must never move. */
const geometry = (page: Page) => page.getByTestId("consequence-overlay").evaluate((root) => JSON.stringify({
  glyphs: [...root.querySelectorAll("[data-testid^='overlay-case-']")].map((g) => [g.getAttribute("data-case-id"), g.getAttribute("transform")]),
  petals: [...root.querySelectorAll("[data-testid^='overlay-petal-'] path")].map((p) => p.getAttribute("d")),
}));

const snapshot = async (request: APIRequestContext, caseId: string) =>
  JSON.stringify(await (await request.get(`/api/reference-plans/cases/${caseId}/decisions`)).json());

async function challengePreviewAuthorize(page: Page, request: APIRequestContext, caseId: string, occurrences: string[], expected: { changed: number; after: RegExp }) {
  const view4 = page.getByTestId("repair-scope-region");
  await expect(view4.getByTestId("overlay-shown")).toContainText("Compiled proposal");
  // The dock shows the same artifact as View 4, with its version and authorization; the saved plan apart.
  const dock = page.getByTestId("plan-impact");
  await expect(dock).toHaveAttribute("data-state", "compiled");
  await expect(dock.getByTestId("plan-impact-state")).toContainText("Compiled proposal · approved interpretation");
  await expect(dock.getByTestId("plan-impact-version")).toContainText("interpretation v2");
  await expect(dock.getByTestId("plan-impact-saved")).toContainText("Saved plan");
  // Select: a click, then Shift-click extends the selection; the inspector lists exactly those occurrences.
  await view4.getByTestId(`overlay-case-${caseOf(occurrences[0])}`).click();
  // A real Shift-click at each glyph's centre. In dense petals another glyph's hit area lies on top
  // there; the click still selects the glyph whose centre is nearest the pointer.
  for (const occurrence of occurrences.slice(1)) {
    const box = (await view4.getByTestId(`overlay-case-${caseOf(occurrence)}`).boundingBox())!;
    await page.keyboard.down("Shift");
    await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
    await page.keyboard.up("Shift");
  }
  const inspector = view4.getByTestId("selection-inspector");
  for (const occurrence of occurrences) await expect(inspector.getByTestId(`selected-${occurrence}`)).toBeVisible();
  await inspector.getByTestId("challenge-outcome").click();
  // Challenge: outside the intended scope, as an exception for exactly these occurrences.
  const flow = view4.getByTestId("challenge-flow");
  await flow.getByTestId("challenge-kind-outside_scope").click();
  await flow.getByLabel("Your feedback").fill("not what the convention means here");
  await flow.getByTestId("challenge-continue").click();
  await expect(flow.getByTestId("refinement-option-exception")).toBeVisible();
  const before = await geometry(page);
  const decisions = await snapshot(request, caseId);
  await flow.getByTestId("preview-refinement").click();
  await expect(flow.getByTestId("refinement-preview")).toHaveAttribute("data-complete", "true");
  await expect(flow.getByTestId("refinement-preview")).toContainText(`${expected.changed} change`);
  // View 4 compares A (compiled baseline) with B (the reviewer's draft) on the SAME radial layout.
  await expect(view4.getByTestId("overlay-differ-count")).toHaveText(`${expected.changed} ${expected.changed === 1 ? "differs" : "differ"}`);
  for (const occurrence of occurrences) await expect(view4.getByTestId(`overlay-case-${caseOf(occurrence)}`)).toHaveAttribute("data-differs", /.+/);
  expect(await geometry(page)).toBe(before);
  expect(await snapshot(request, caseId)).toBe(decisions); // previewing wrote nothing
  await expect(dock).toHaveAttribute("data-state", "refinement");
  await expect(dock.getByTestId("plan-impact-state")).toContainText("B · Reviewer-drafted refinement · reviewer draft · not authorized");
  await expect(dock.getByTestId("plan-impact-baseline")).toContainText("A · Compiled baseline");
  // Review in View 3, where only an explicit authorization makes it active.
  await flow.getByTestId("review-refinement").click();
  const review = page.getByTestId("refinement-review");
  await expect(review).toBeVisible();
  await expect(review.getByTestId("refinement-change")).toContainText("Exception");
  await review.getByTestId("authorize-refinement").click();
  await expect(review).toHaveCount(0);
  await expect(view4.getByTestId("overlay-shown")).toContainText(expected.after);
  expect(await geometry(page)).toBe(before);
  await expect(dock).toHaveAttribute("data-state", "compiled");
  await expect(dock.getByTestId("plan-impact-version")).toContainText("interpretation v4");
}

test("Text (AIDA England): challenge the contradicted national-team proposal as outside scope, preview, authorize in View 3", async ({ page, request }) => {
  await page.goto("/?dataset=aida-conll-yago&plan=england");
  const panel = await compiledConvention(page, "england");
  await challengePreviewAuthorize(page, request, "england", ["aida:1113:12"], { changed: 1, after: /interpretation v4 \(approved\)/ });
  // The authorized version carries the exception with its challenge provenance, and the challenge is authorized.
  await expect(panel.getByTestId("interpretation-body")).toContainText("aida:1113:12");
  await expect(panel.getByTestId("clause-origin")).toContainText("challenge chl_");
  const challenges = await (await request.get("/api/reference-plans/cases/england/challenges")).json();
  expect(challenges.at(-1)).toMatchObject({ status: "authorized", resolution: { status: "authorized" } });
});

test("Table (MAmmoTab Los Angeles): Shift-select two proposals, challenge them, preview the withdrawals, authorize; human decisions untouched", async ({ page, request }) => {
  await page.goto("/?dataset=mammotab&plan=mammotab-los-angeles");
  await compiledConvention(page, "mammotab-los-angeles");
  await challengePreviewAuthorize(page, request, "mammotab-los-angeles", ["mammotab:SDQMMGHJ:14:3", "mammotab:SDQMMGHJ:20:3"],
    { changed: 2, after: /interpretation v4 \(approved\) · 15 eligible/ });
  expect(await snapshot(request, "mammotab-los-angeles")).toBe("[]"); // an interpretation refinement saves no decision
});
