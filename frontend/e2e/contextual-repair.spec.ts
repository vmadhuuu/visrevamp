import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import { lockSharedCases, unlockSharedCases } from "./sharedCases";

/**
 * Intent-grounded contextual repair end to end, on the real test-mode backend with RECORDED answers: the
 * Wikidata answers (REFERENCE_KG_REPLAY) and the model's contextual readings and P3 refinement
 * (REFERENCE_CONTEXTUAL_REPLAY), both recorded from live runs by backend/scripts/contextual_validation.py and
 * contextual_refinement_validation.py on the Reddit "he" population. The reviewer authorizes the sentence and the
 * agent's recorded reading in View 3, View 4 shows which pronouns were read in context and repaired, the reviewer
 * challenges one repair, previews the exact exception (A) and, where recorded, the AI's reusable refinement (B),
 * and authorizes in View 3. Nothing is applied; nothing reaches a live provider.
 */

type Spec = { case_id: string; convention: Record<string, string>; interpretation: unknown };
const specPath = new URL("../../backend/tests/fixtures/conventions/contextual/reddit-el-he.json", import.meta.url);
const spec = JSON.parse(readFileSync(specPath, "utf-8")) as Spec;
// P3's recorded answers are keyed by the exact request (challenge, feedback, accepted examples); the browser flow builds
// a different challenge, so the "Ask the AI" step runs only when the project explicitly allows a live model call.
const caseOf = (occurrenceId: string) => `reference-plan:${occurrenceId}`;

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

async function authorizeAndApprove(page: Page) {
  const intent = page.getByTestId("annotation-intent");
  await intent.getByTestId("write-convention").click();
  await intent.getByLabel("Convention statement").fill(spec.convention.statement);
  for (const [label, key] of [["Applies when", "applies_when"], ["Granularity", "granularity"], ["Authority", "authority"], ["Exceptions", "exceptions"]])
    await intent.getByLabel(label).fill(spec.convention[key] ?? "");
  await intent.getByTestId("save-convention").click();
  const testId = await intent.locator("[data-testid^='convention-conv_'][data-state='draft']").getAttribute("data-testid");
  const card = intent.getByTestId(testId!);
  await card.getByRole("button", { name: "Authorize" }).click();
  const id = (await card.getAttribute("data-testid"))!.replace("convention-", "");
  const panel = page.getByTestId(`interpretation-${id}`);
  await panel.getByTestId("write-interpretation").click();
  await panel.getByLabel("Interpretation (JSON)").fill(JSON.stringify(spec.interpretation));
  await panel.getByTestId("save-interpretation").click();
  // The reading says the target is read from each occurrence's context, and what "in context" means.
  await expect(panel.getByTestId("reading-contextual-target").first()).toBeVisible();
  await expect(panel.getByTestId("reading-requirements").first()).toContainText("person");
  // Approving compiles with contextual inference (the status endpoint says it is available for this case: recorded answers).
  await panel.getByTestId("approve-interpretation").click();
  await expect(panel.getByTestId("interpretation-state")).toHaveAttribute("data-state", "approved");
  await expect(panel.getByTestId("contextual-status")).toHaveAttribute("data-status", "run");
  return panel;
}

test("Reddit “he”: a contextual target is read per occurrence, shown in View 4, challenged, previewed and authorized in View 3", async ({ page, request }) => {
  await page.goto(`/?dataset=reddit-el&plan=${spec.case_id}`);
  await expect(page.getByTestId("annotation-intent")).toBeVisible();
  const panel = await authorizeAndApprove(page);
  // What the contextual stage did, in View 3's one line and under Details (counts from the backend, never a score).
  const live = panel.getByTestId("interpretation-live");
  await expect(live).toContainText(/\d+ repairs? proposed in View 4/);
  const proposed = Number((await live.textContent())!.match(/(\d+) repairs? proposed/)![1]);
  expect(proposed).toBeGreaterThan(0); // 24 in the recorded run; the recorded answers decide, not this test
  await expect(panel.getByTestId("contextual-status")).toContainText("read in context");
  await panel.getByTestId("interpretation-details").locator("summary").first().click();
  await expect(panel.getByTestId("compilation-contextual")).toHaveAttribute("data-status", "run");
  await expect(panel.getByTestId("compilation-contextual")).toContainText("targets selected among verified candidates");
  // Every assessed occurrence carries its reading: what it means in context and the verified candidate chosen, or why it abstains.
  const readings = panel.locator("[data-testid='assessment-contextual']");
  expect(await readings.count()).toBeGreaterThan(0);

  // View 4: the compiled proposal; an occurrence card reads the pronoun in context.
  const view4 = page.getByTestId("repair-scope-region");
  await expect(view4.getByTestId("overlay-shown")).toContainText("Proposed repairs");
  await expect(view4.getByTestId("overlay-count-changed")).toHaveAttribute("data-count", String(proposed));
  // The compiled assessments (read-only), to pick a repaired pronoun and a withheld one by their recorded readings.
  const conventions = (await (await request.get(`/api/reference-plans/cases/${spec.case_id}/conventions`)).json()) as Array<{ id: string; status: string }>;
  const authorized = conventions.find((c) => c.status === "authorized")!;
  const latest = (await (await request.get(`/api/reference-plans/conventions/${authorized.id}/interpretations`)).json()) as Array<{ id: string }>;
  const compiled = (await (await request.get(`/api/reference-plans/interpretations/${latest[0].id}/compilation`)).json()) as { id: string; assessments: Array<{ occurrence_id: string; eligibility: { status: string }; contextual?: { status: string; selection: string } | null }> };
  const repaired = compiled.assessments.find((a) => a.eligibility.status === "eligible")!;
  const withheld = compiled.assessments.find((a) => a.contextual?.status === "does_not_apply")!;
  await view4.getByTestId(`overlay-case-${caseOf(repaired.occurrence_id)}`).click();
  await expect(view4.getByTestId("occurrence-card")).toHaveAttribute("data-occurrence", repaired.occurrence_id);
  await expect(view4.getByTestId("occurrence-context-reading")).toHaveAttribute("data-status", "applies");
  await expect(view4.getByTestId("occurrence-context-reading")).toHaveAttribute("data-selection", "selected");
  await expect(view4.getByTestId("occurrence-proposed")).toBeVisible();
  // An occurrence the reading withholds says so in context, and has no repair to propose.
  await view4.getByTestId(`overlay-case-${caseOf(withheld.occurrence_id)}`).click();
  await expect(view4.getByTestId("occurrence-context-reading")).toHaveAttribute("data-status", "does_not_apply");
  await expect(view4.getByTestId("occurrence-status")).toHaveAttribute("data-eligibility", "not_applicable");

  // Challenge one repaired pronoun: A, the exact exception, previewed on the same geometry; nothing written.
  await view4.getByTestId(`overlay-case-${caseOf(repaired.occurrence_id)}`).click();
  const decisionsBefore = JSON.stringify(await (await request.get(`/api/reference-plans/cases/${spec.case_id}/decisions`)).json());
  await view4.getByTestId("challenge-this-repair").click();
  const flow = view4.getByTestId("challenge-flow");
  await expect(flow).toHaveAttribute("data-kind", "outside_scope");
  await flow.getByTestId("preview-exception").click();
  await expect(flow.getByTestId("refinement-preview")).toHaveAttribute("data-complete", "true");
  await expect(view4.getByTestId("boundary-challenged")).toHaveAttribute("data-count", "1");
  await expect(view4.getByTestId("boundary-leaves")).toHaveAttribute("data-count", "1");
  expect(JSON.stringify(await (await request.get(`/api/reference-plans/cases/${spec.case_id}/decisions`)).json())).toBe(decisionsBefore);
  // B: P3 where a recorded answer exists for this challenge, else the shared-context conditions; either way A stands.
  await expect(flow.getByTestId("p3-pending")).toHaveCount(0, { timeout: 15_000 });
  // Review in View 3: the original intent, the proposed change, the exact impact, one explicit authorization.
  await view4.getByTestId("review-refinement").click();
  const review = page.getByTestId("refinement-review");
  await expect(review).toBeVisible();
  await expect(review.getByTestId("refinement-change")).toContainText(/exception|Not when|Distinction/i);
  await expect(review.getByTestId("refinement-preview")).toHaveAttribute("data-complete", "true");
  await review.getByTestId("authorization-reason").fill("the pronoun refers to someone the comment never names");
  await review.getByTestId("authorize-refinement").click();
  await expect(review).toHaveCount(0);
  // Recompiled with the pinned judgments reused: one repair fewer, nothing applied.
  await expect(view4.getByTestId("overlay-count-changed")).toHaveAttribute("data-count", String(proposed - 1));
  await expect(page.getByTestId("plan-impact")).toContainText("not available");
});
