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
  // The five-field editor is a secondary path below the composer.
  await intent.getByTestId("write-convention").click();
  await intent.getByLabel("Convention statement").fill(convention.statement);
  await intent.getByTestId("save-convention").click();
  // The card just saved is the one draft (earlier, retracted conventions stay listed); follow it by its id.
  const testId = await intent.locator("[data-testid^='convention-conv_'][data-state='draft']").getAttribute("data-testid");
  const card = intent.getByTestId(testId!);
  await card.getByRole("button", { name: "Authorize" }).click();
  const id = (await card.getAttribute("data-testid"))!.replace("convention-", "");
  const panel = page.getByTestId(`interpretation-${id}`);
  await panel.getByTestId("write-interpretation").click();
  await panel.getByLabel("Interpretation (JSON)").fill(JSON.stringify(interpretation));
  await panel.getByTestId("save-interpretation").click();
  // Approving this exact reading is the reviewer's step; its repairs are then computed for View 4.
  await panel.getByTestId("approve-interpretation").click();
  await expect(panel.getByTestId("interpretation-state")).toHaveAttribute("data-state", "approved");
  await expect(panel.getByTestId("interpretation-live")).toBeVisible();
  return panel;
}

/** The field's pixel size: panels and comparisons around it must never resize it. */
const fieldSize = (page: Page) => page.getByTestId("consequence-field").evaluate((root) => {
  const box = root.querySelector("svg")!.getBoundingClientRect();
  return `${Math.round(box.width)}x${Math.round(box.height)}`;
});

/** Every glyph's and petal's position: the radial geometry, which a preview must never move. */
/** The same layout to within a pixel: the same glyphs and petals in the same order, every coordinate within 1 px. Closing
 * the drawer re-measures the field, which can differ from the first measurement by a fraction of a pixel. */
const sameLayout = (a: string, b: string) => {
  const numbers = (text: string) => (text.match(/-?\d+(?:\.\d+)?/g) ?? []).map(Number);
  const shape = (text: string) => text.replace(/-?\d+(?:\.\d+)?/g, "#");
  const [x, y] = [numbers(a), numbers(b)];
  return shape(a) === shape(b) && x.length === y.length && x.every((value, index) => Math.abs(value - y[index]) <= 1);
};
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
  const closedGeometry = await geometry(page);

  // Select: a click, then Shift-click extends the selection; the panel describes exactly those occurrences.
  // By keyboard (a glyph is a button: Enter selects, Shift+Enter extends): in dense petals two glyph centres can
  // nearly coincide, and a pointer click selects the one nearest the pointer.
  await view4.getByTestId(`overlay-case-${caseOf(occurrences[0])}`).focus();
  await page.keyboard.press("Enter");
  for (const occurrence of occurrences.slice(1)) {
    await view4.getByTestId(`overlay-case-${caseOf(occurrence)}`).focus();
    await page.keyboard.press("Shift+Enter");
  }
  if (occurrences.length === 1) await expect(view4.getByTestId("occurrence-card")).toHaveAttribute("data-occurrence", occurrences[0]);
  else for (const occurrence of occurrences) await expect(view4.getByTestId("selection-list").getByTestId(`selected-${occurrence}`)).toBeVisible();
  await expect(view4.getByTestId("challenge-drawer")).toHaveAttribute("data-open", "true");
  await page.waitForTimeout(500); // the drawer pushes the field once; positions then hold through the challenge
  const before = await geometry(page);
  const decisions = await snapshot(request, caseId);
  // Challenge: it should not be repaired by this convention; A is the exact exception for these occurrences.
  await view4.getByTestId("challenge-drawer").getByTestId("challenge-this-repair").click();
  const flow = view4.getByTestId("challenge-flow");
  await expect(flow).toHaveAttribute("data-kind", "outside_scope");
  await expect(flow.getByTestId("refinement-option-exception")).toBeVisible();
  await flow.getByTestId("preview-exception").click();
  await expect(flow.getByTestId("refinement-preview")).toHaveAttribute("data-complete", "true");
  await expect(flow.getByTestId("ripple-total")).toHaveText(String(expected.changed));
  // View 4 compares A (compiled baseline) with B (the reviewer's draft) on the SAME radial layout,
  // marking exactly the challenged occurrences.
  await expect(view4.getByTestId("boundary-challenged")).toHaveAttribute("data-count", String(occurrences.length));
  for (const occurrence of occurrences) await expect(view4.getByTestId(`overlay-case-${caseOf(occurrence)}`)).toHaveAttribute("data-role", "challenged");
  expect(await geometry(page)).toBe(before);
  expect(await snapshot(request, caseId)).toBe(decisions); // previewing wrote nothing
  await expect(dock).toHaveAttribute("data-state", "refinement");
  await expect(dock.getByTestId("plan-impact-state")).toContainText("B · Reviewer-drafted refinement · reviewer draft · not authorized");
  await expect(dock.getByTestId("plan-impact-baseline")).toContainText("A · Compiled baseline");
  // Review in View 3, where only an explicit, reasoned authorization makes it active.
  await view4.getByTestId("review-refinement").click();
  const review = page.getByTestId("refinement-review");
  await expect(review).toBeVisible();
  await expect(review.getByTestId("refinement-change")).toContainText(/exception/i);
  await expect(review.getByTestId("refined-reading").getByTestId("reading-added")).toHaveCount(occurrences.length);
  await expect(review.getByTestId("authorize-refinement")).toBeDisabled();
  await review.getByTestId("authorization-reason").fill("not what the convention means here");
  await review.getByTestId("authorize-refinement").click();
  await expect(review).toHaveCount(0);
  await expect(view4.getByTestId("overlay-shown")).toContainText(expected.after);
  // Authorized: the challenge is closed, the drawer with it, and the field is laid out exactly as before it opened.
  await expect(view4.getByTestId("challenge-drawer")).toHaveAttribute("data-open", "false");
  await page.waitForTimeout(500);
  expect(sameLayout(await geometry(page), closedGeometry), "positions after authorizing").toBe(true);
  await expect(dock).toHaveAttribute("data-state", "compiled");
  await expect(dock.getByTestId("plan-impact-version")).toContainText("interpretation v4");
}

test("Text (AIDA England): challenge the contradicted national-team proposal as outside scope, preview, authorize in View 3", async ({ page, request }) => {
  await page.goto("/?dataset=aida-stress-tests&plan=england");
  const panel = await compiledConvention(page, "england");
  await challengePreviewAuthorize(page, request, "england", ["aida:1113:12"], { changed: 1, after: /interpretation v4 \(approved\)/ });
  // The authorized version carries the exception with its challenge provenance, and the challenge is authorized.
  await expect(panel.getByTestId("reading")).toContainText("“England”"); // the plain reading names the exception
  await expect(panel.getByTestId("reading-full")).toContainText("aida:1113:12"); // its stable id is in Details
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

test("Text (AIDA England): the radial field never moves or resizes while challenging, previewing, switching A/B and revisiting what-if history", async ({ page }) => {
  await page.goto("/?dataset=aida-stress-tests&plan=england");
  await compiledConvention(page, "england");
  const view4 = page.getByTestId("repair-scope-region");
  await expect(view4.getByTestId("overlay-shown")).toContainText("Compiled proposal");
  const closed = { geometry: await geometry(page), size: await fieldSize(page) };
  let open = closed;
  const stable = async (step: string) => {
    expect(await fieldSize(page), `field size after: ${step}`).toBe(open.size);
    expect(await geometry(page), `positions after: ${step}`).toBe(open.geometry);
  };
  /** Closing the drawer restores exactly the field as it was before anything was selected. */
  const restored = async (step: string) => {
    await expect(view4.getByTestId("challenge-drawer")).toHaveAttribute("data-open", "false");
    await page.waitForTimeout(500); // the drawer's width transition
    expect(await fieldSize(page), `field size after: ${step}`).toBe(closed.size);
    expect(sameLayout(await geometry(page), closed.geometry), `positions after: ${step}`).toBe(true);
  };
  // The boundary strip's row and the task panel are reserved before anything is selected.
  await expect(view4.getByTestId("boundary-strip")).toBeVisible();
  await view4.getByTestId(`overlay-case-${caseOf("aida:1113:12")}`).click();
  await expect(view4.getByTestId("occurrence-card")).toHaveAttribute("data-occurrence", "aida:1113:12");
  // The drawer opens beside the field and pushes it right: one re-layout, after which positions hold.
  await expect(view4.getByTestId("challenge-drawer")).toHaveAttribute("data-open", "true");
  await page.waitForTimeout(500);
  open = { geometry: await geometry(page), size: await fieldSize(page) };
  expect(open.size).not.toBe(closed.size);
  // A click on empty field space closes the drawer, and the field is exactly as before.
  await view4.getByTestId("consequence-field").locator("svg[role=img]").click({ position: { x: 20, y: 60 } });
  await expect(view4.getByTestId("occurrence-card")).toHaveCount(0);
  await restored("closing the drawer");
  await view4.getByTestId(`overlay-case-${caseOf("aida:1113:12")}`).click();
  await page.waitForTimeout(500);
  await stable("reopening the drawer");
  await view4.getByTestId("challenge-drawer").getByTestId("challenge-this-repair").click();
  const flow = view4.getByTestId("challenge-flow");
  await expect(flow.getByTestId("refinement-option-exception")).toBeVisible();
  await stable("opening the challenge");
  // B1: the exact exception.
  await flow.getByTestId("preview-exception").click();
  await expect(view4.getByTestId("refinement-history-item")).toHaveCount(1);
  await expect(view4.getByTestId("boundary-challenged")).toHaveAttribute("data-count", "1");
  await expect(view4.getByTestId("review-refinement")).toBeInViewport();
  await stable("previewing B1");
  // B2: the reusable rule the backend also suggests; then back through the history.
  await flow.getByTestId("preview-rule").click();
  await expect(view4.getByTestId("refinement-history-item")).toHaveCount(2);
  await expect(view4.getByTestId("refinement-history-item").nth(1)).toHaveAttribute("aria-pressed", "true");
  await stable("previewing B2");
  await view4.getByTestId("refinement-history-item").first().click();
  await expect(view4.getByTestId("refinement-history-item").first()).toHaveAttribute("aria-pressed", "true");
  await stable("returning to B1 in the history");
  for (const name of ["A", "B", "A", "B"] as const) {
    await view4.getByTestId(`overlay-show-${name}`).click();
    await stable(`showing ${name}`);
  }
  await view4.getByTestId("history-original").click();
  await expect(view4.getByTestId("history-original")).toHaveAttribute("aria-pressed", "true");
  await stable("showing the original");
  await view4.getByTestId("discard-challenge").click();
  await expect(view4.getByTestId("refinement-history")).toHaveCount(0);
  await restored("discarding the challenge");
});
