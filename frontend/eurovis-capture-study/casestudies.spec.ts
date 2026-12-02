import { readFileSync, writeFileSync } from "node:fs";
import { expect, test, type Locator, type Page } from "@playwright/test";

/**
 * Final study 6.3 case studies (evaluation/eurovis/final-study/case-studies/PLAN.json, chosen by the predeclared rule from
 * B2's replayed plans; the challenge chosen by the researcher under amendment 2 BEFORE this capture). RESEARCHER-DRIVEN
 * walkthroughs on genuine data with recorded inference: no participants, no claim about human performance. The frozen B2
 * reading is authorized through View 3's endpoint; every later step is the interface. Each walkthrough stops at the
 * authorization boundary: nothing is authorized after the challenge. What the interface showed goes to
 * case-studies/observed.json, screenshots to case-studies/screenshots/.
 */
const study = (path: string) => new URL(`../../evaluation/eurovis/final-study/${path}`, import.meta.url);
const plan = JSON.parse(readFileSync(study("case-studies/PLAN.json"), "utf-8")) as Record<string, CaseStudy>;
const shot = (name: string) => study(`case-studies/screenshots/${name}.png`).pathname;
const observed: Record<string, Record<string, unknown>> = {};
const save = () => writeFileSync(study("case-studies/observed.json"), JSON.stringify(observed, null, 1) + "\n");

type CaseStudy = { case: string; dataset: string; inspect: string[]; challenge: { occurrence_id: string; concern: string; expected_action: string; expected_qid?: string; expected_search?: string; reason: string } };

async function open(page: Page, cs: CaseStudy) {
  const reading = JSON.parse(readFileSync(study(`recordings/readings/${cs.case}.json`), "utf-8"));
  const made = await page.request.post(`/api/reference-plans/cases/${cs.case}/convention-drafts/authorize`, {
    data: { convention: reading.convention, body: reading.interpretation, examples: [], reason: "final study: case study" } });
  expect(made.status()).toBe(201);
  const { convention } = (await made.json()) as { convention: { id: string } };
  await page.goto(`/?dataset=${cs.dataset}&plan=${cs.case}`);
  const panel = page.getByTestId(`interpretation-${convention.id}`);
  await expect(panel.getByTestId("approve-interpretation")).toBeVisible({ timeout: 60_000 });
  return panel;
}

async function maybeShot(locator: Locator, name: string) {
  if (await locator.count()) { await locator.first().screenshot({ path: shot(name) }); return true; }
  return false;
}

async function card(view4: Locator, oid: string) {
  await view4.getByTestId(`overlay-case-reference-plan:${oid}`).dispatchEvent("click");
  const c = view4.getByTestId("occurrence-card");
  await expect(c).toHaveAttribute("data-occurrence", oid);
  const text = async (id: string) => ((await c.getByTestId(id).count()) ? (await c.getByTestId(id).first().textContent())?.trim() ?? null : null);
  return { action: await c.getAttribute("data-action"), proposed: await text("occurrence-proposed"), current: await text("occurrence-current"), stays: await text("occurrence-stays") };
}

async function runCaseStudy(page: Page, key: string, cs: CaseStudy) {
  const record: Record<string, unknown> = { case: cs.case, challenge_input: cs.challenge, authorized: false };
  const panel = await open(page, cs);
  await page.screenshot({ path: shot(`${key}-0-workspace`) });
  record.view1 = await maybeShot(page.getByTestId("governance-overview").or(page.getByTestId("opportunity-explorer")), `${key}-1-view1-opportunities`);
  record.view2 = await maybeShot(page.getByTestId("source-diagnosis"), `${key}-2-view2-source`);
  await maybeShot(page.getByTestId("entity-diagnosis-panel"), `${key}-3-view3-reading`);
  await panel.getByTestId("approve-interpretation").click();
  await expect(panel.getByTestId("contextual-status")).toHaveAttribute("data-status", "run", { timeout: 90_000 });
  const view4 = page.getByTestId("repair-scope-region");
  await view4.screenshot({ path: shot(`${key}-4-view4-field`) });
  record.glyph_statuses = await view4.locator('[data-testid^="overlay-case-reference-plan:"]').evaluateAll((nodes) => nodes.map((n) => [n.getAttribute("data-testid")?.replace("overlay-case-reference-plan:", ""), n.getAttribute("data-status")]));
  record.inspected = {} as Record<string, unknown>;
  for (const oid of cs.inspect) {
    (record.inspected as Record<string, unknown>)[oid] = await card(view4, oid);
    await view4.screenshot({ path: shot(`${key}-5-card-${oid.replace(/[^a-z0-9]+/gi, "_")}`) });
  }
  const challenged = await card(view4, cs.challenge.occurrence_id);
  record.challenged_before = challenged;
  const drawer = view4.getByTestId("challenge-drawer");
  await drawer.getByTestId(`concern-${cs.challenge.concern}`).click();
  await drawer.getByTestId("challenge-feedback").fill(cs.challenge.reason);
  await drawer.getByTestId(`expect-${cs.challenge.expected_action}`).click();
  if (cs.challenge.expected_action === "set_entity") {
    await drawer.getByTestId("expected-entity-search").fill(cs.challenge.expected_search ?? cs.challenge.expected_qid ?? "");
    await drawer.getByTestId("expected-entity-search").press("Enter");
    const select = drawer.getByTestId("expected-entity");
    await expect(select).toBeVisible({ timeout: 30_000 });
    await select.selectOption(cs.challenge.expected_qid!);
  }
  await view4.screenshot({ path: shot(`${key}-6-challenge-with-expected-outcome`) });
  await drawer.getByTestId("challenge-this-repair").click();
  const flow = view4.getByTestId("challenge-flow");
  const diagnosis = flow.getByTestId("challenge-diagnosis");
  await expect(diagnosis).toBeVisible({ timeout: 30_000 });
  await expect(flow.getByTestId("p3-pending")).toHaveCount(0, { timeout: 180_000 });
  const options = await flow.locator('[data-testid^="refinement-option-"]').evaluateAll((nodes) => nodes.map((n) => n.getAttribute("data-testid")));
  const text = async (id: string) => ((await flow.getByTestId(id).count()) ? (await flow.getByTestId(id).first().textContent())?.trim() ?? null : null);
  record.diagnosis = { source: await diagnosis.getAttribute("data-source"), route: await diagnosis.getAttribute("data-route"), text: (await diagnosis.textContent())?.trim() };
  record.options = options;
  record.option_text = Object.fromEntries(await Promise.all(["refinement-distinction", "option-expectation", "refinement-option-agent_revision", "refinement-option-exception",
    "refinement-option-target_correction", "refinement-option-nil_correction", "refinement-option-withhold", "p3-declined"].map(async (id) => [id, await text(id)])));
  await page.screenshot({ path: shot(`${key}-7-routed-options`) });
  const previews: Record<string, unknown> = {};
  for (const button of ["preview-rule", "preview-exception", "preview-target", "preview-nil", "preview-withhold"]) {
    if (!(await flow.getByTestId(button).count()) || !(await flow.getByTestId(button).isEnabled())) continue;
    const items = page.getByTestId("refinement-history-item");
    const before = await items.count();
    await flow.getByTestId(button).click();
    await expect(items).toHaveCount(before + 1, { timeout: 90_000 });
    await page.waitForTimeout(400);
    const line = flow.getByTestId("preview-expectation");
    previews[button] = { expectation: (await line.count()) ? { status: await line.getAttribute("data-status"), text: (await line.textContent())?.trim() } : null,
                         summary: (await items.last().textContent())?.trim().slice(0, 500) };
    await page.screenshot({ path: shot(`${key}-8-preview-${button}`) });
  }
  record.previews = previews;
  observed[key] = record;
  save();
}

for (const [key, cs] of Object.entries(plan).filter(([k]) => k.startsWith("CS-"))) {
  test(`${key} · ${cs.case}`, async ({ page }) => {
    test.setTimeout(600_000);
    await runCaseStudy(page, key, cs);
  });
}
