import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { lockSharedCases, unlockSharedCases } from "./sharedCases";

/**
 * Paper-flow demo on Reddit “money”: choose the population, author a convention in View 3, review its
 * initial View 4 plan, challenge two overbroad repairs, preview a shared-scope refinement, inspect the
 * eight additional occurrences it reaches, and authorize it. The test-mode backend replays recorded
 * Wikidata/context data; no live model or provider is called. No annotation decisions are applied.
 */

const API = "/api/reference-plans";
const CASE = "reddit-el-money";
const SPEC = JSON.parse(readFileSync(new URL("../../backend/tests/fixtures/conventions/reddit-el-money.json", import.meta.url), "utf-8")) as {
  convention: { statement: string; applies_when: string; granularity: string; authority: string; exceptions: string };
  interpretation: unknown;
};
const shots = (name: string) => new URL(`../../docs/reference-planner/screenshots/reddit-money-demo-${name}.png`, import.meta.url).pathname;
const caseOf = (id: string) => `reference-plan:${id}`;

// eslint-disable-next-line no-empty-pattern -- no fixture is needed, only testInfo
test.beforeEach(async ({}, testInfo) => lockSharedCases(testInfo));
test.afterEach(async ({ request }) => {
  try {
    const conventions = (await (await request.get(`${API}/cases/${CASE}/conventions`)).json()) as Array<{ id: string; version: number; status: string }>;
    for (const convention of conventions.filter((item) => item.status !== "retracted"))
      await request.post(`${API}/conventions/${convention.id}/retract`, { data: { expected_version: convention.version, reason: "demo replay cleanup" } });
  } finally {
    await unlockSharedCases();
  }
});

test("Reddit “money”: author convention → inspect broad plan → challenge one case → preview and authorize scope refinement", async ({ page, request }) => {
  test.setTimeout(180_000);
  await page.goto(`/?dataset=reddit-el&plan=${CASE}`);
  const view1 = page.getByTestId("governance-overview");
  const view2 = page.getByTestId("document-reader");
  const intent = page.getByTestId("annotation-intent");
  const view4 = page.getByTestId("repair-scope-region");
  await expect(view1).toBeVisible();
  await expect(page.getByTestId("consequence-overlay").locator("[data-testid^='overlay-case-']")).toHaveCount(25);
  await expect(view2).toBeVisible();
  await page.screenshot({ path: shots("1-overview") });

  // Write and authorize the reviewer-authored convention in View 3.
  await intent.getByTestId("write-convention").click();
  await intent.getByLabel("Convention statement").fill(SPEC.convention.statement);
  for (const [label, value] of [
    ["Applies when", SPEC.convention.applies_when],
    ["Granularity", SPEC.convention.granularity],
    ["Authority", SPEC.convention.authority],
    ["Exceptions", SPEC.convention.exceptions],
  ] as const) await intent.getByLabel(label).fill(value);
  await intent.getByTestId("save-convention").click();
  const draftId = await intent.locator("[data-testid^='convention-conv_'][data-state='draft']").getAttribute("data-testid");
  expect(draftId).toBeTruthy();
  const draft = intent.getByTestId(draftId!);
  const conventionId = draftId!.replace("convention-", "");
  await draft.getByRole("button", { name: "Authorize" }).click();

  // Enter the structured reading used for the fixed replay. This is a reviewer-authored reading,
  // not a claim that the compiler or model inferred semantic correctness.
  const interpretation = page.getByTestId(`interpretation-${conventionId}`);
  await interpretation.getByTestId("write-interpretation").click();
  await interpretation.getByLabel("Interpretation (JSON)").fill(JSON.stringify(SPEC.interpretation, null, 2));
  await interpretation.getByTestId("save-interpretation").click();
  await expect(interpretation.getByTestId("reading")).toBeVisible();
  await page.screenshot({ path: shots("2-convention") });

  // Approving the reading computes the initial, intentionally broad candidate plan.
  await interpretation.getByTestId("approve-interpretation").click();
  await expect(interpretation.getByTestId("interpretation-live")).toContainText("22 repairs proposed in View 4", { timeout: 30_000 });
  await expect(view4.getByTestId("overlay-count-changed")).toHaveAttribute("data-count", "22");
  await page.screenshot({ path: shots("3-initial-plan") });

  const data = (await (await request.get(`${API}/cases/${CASE}`)).json()) as {
    occurrences: Array<{ id: string; features: Record<string, string>; context: { left?: string; right?: string } }>;
  };
  const conventions = (await (await request.get(`${API}/cases/${CASE}/conventions`)).json()) as Array<{ id: string; status: string }>;
  const live = conventions.find((item) => item.id === conventionId)!;
  const interpretations = (await (await request.get(`${API}/conventions/${live.id}/interpretations`)).json()) as Array<{ id: string }>;
  const compilation = (await (await request.get(`${API}/interpretations/${interpretations[0].id}/compilation`)).json()) as {
    assessments: Array<{ occurrence_id: string; eligibility: { status: string } }>;
  };
  const eligible = new Set(compilation.assessments.filter((item) => item.eligibility.status === "eligible").map((item) => item.occurrence_id));
  const economics = data.occurrences.filter((item) => item.features.subreddit === "Economics" && eligible.has(item.id));
  const pair = [economics[0], economics.find((item) => item.features.thread !== economics[0]?.features.thread)!];
  expect(pair[0]).toBeTruthy();
  expect(pair[1]).toBeTruthy();
  test.info().annotations.push({ type: "challenged examples", description: JSON.stringify(pair.map((item) => ({ id: item.id, thread: item.features.thread, context: `${item.context.left ?? ""}[money]${item.context.right ?? ""}` }))) });

  // One challenge is enough: the reviewer can choose the shared subreddit condition from the candidate rules.
  const challenged = pair[0];
  await view4.getByTestId(`overlay-case-${caseOf(challenged.id)}`).focus();
  await page.keyboard.press("Enter");
  await expect(view4.getByTestId("occurrence-card")).toHaveAttribute("data-occurrence", challenged.id);
  const drawer = view4.getByTestId("challenge-drawer");
  await drawer.getByTestId("challenge-feedback").fill("This Economics use does not necessarily denote the US dollar; the shared convention is too broad here.");
  await drawer.getByTestId("challenge-this-repair").click();
  const flow = view4.getByTestId("challenge-flow");
  await expect(flow.getByTestId("refinement-option-scope_restriction")).toBeVisible();
  const choice = flow.getByTestId("rule-choice");
  const options = (await choice.count()) ? await choice.locator("option").allTextContents() : [await flow.getByTestId("rule-condition").textContent() ?? ""];
  const rule = options.find((label) => label.includes("subreddit") && label.includes("Economics"));
  expect(rule, `available scope rules: ${options.join(" | ")}`).toBeTruthy();
  if (await choice.count()) await choice.selectOption({ label: rule! });
  await flow.getByTestId("preview-rule").click();
  await expect(flow.getByTestId("refinement-preview")).toHaveAttribute("data-complete", "true");
  await expect(view4.getByTestId("boundary-leaves")).toHaveAttribute("data-count", "8");
  await expect(flow.getByTestId("ripple-total")).toHaveText("10"); // the challenged case plus nine reached by the rule
  await expect(flow.getByTestId("ripple-others")).toHaveText("9");
  await expect(flow.getByTestId("rule-condition")).toContainText("Economics");
  await page.screenshot({ path: shots("4-challenge-preview") });

  // Open the additional occurrences before authorizing. The system shows the trade-off; it does not apply labels.
  const annotationsBefore = JSON.stringify(((await (await request.post(`${API}/cases/${CASE}/region`)).json()) as {
    cases: Array<{ annotation_id: string; current_predicted_entity: unknown }>;
  }).cases.map((item) => [item.annotation_id, item.current_predicted_entity]).sort());
  const decisionsBefore = JSON.stringify(await (await request.get(`${API}/cases/${CASE}/decisions`)).json());
  await view4.getByTestId("review-refinement").click();
  const review = page.getByTestId("refinement-review");
  await expect(review.getByTestId("refinement-beyond")).toContainText("Show the 9 other occurrences");
  await review.getByTestId("refinement-beyond").locator("summary").click();
  await expect(review.getByTestId("refinement-beyond").locator("li")).toHaveCount(9);
  await expect(review.getByTestId("acknowledge-beyond")).toBeVisible();
  await review.getByTestId("acknowledge-beyond").check();
  await review.getByTestId("authorization-reason").fill("The reviewer accepts the Economics exclusion after inspecting all 9 additional occurrences.");
  await expect(review.getByTestId("authorize-refinement")).toBeEnabled();
  await page.screenshot({ path: shots("5-review-before-authorization") });
  await review.getByTestId("authorize-refinement").click();

  // Recompilation changes the proposal from 22 to 14 repairs. No annotation decision was written or applied.
  await expect(review).toHaveCount(0);
  await expect(view4.getByTestId("overlay-count-changed")).toHaveAttribute("data-count", "14");
  expect(JSON.stringify(await (await request.get(`${API}/cases/${CASE}/decisions`)).json())).toBe(decisionsBefore);
  const annotationsAfter = JSON.stringify(((await (await request.post(`${API}/cases/${CASE}/region`)).json()) as {
    cases: Array<{ annotation_id: string; current_predicted_entity: unknown }>;
  }).cases.map((item) => [item.annotation_id, item.current_predicted_entity]).sort());
  expect(annotationsAfter).toBe(annotationsBefore);
  await page.screenshot({ path: shots("6-authorized-plan") });
  const challenges = (await (await request.get(`${API}/cases/${CASE}/challenges`)).json()) as Array<{ status: string; resolution?: { status: string } }>;
  expect(challenges.at(-1)).toMatchObject({ status: "authorized", resolution: { status: "authorized" } });
});
