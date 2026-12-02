import { readFileSync, writeFileSync, mkdirSync, rmSync } from "node:fs";
import { expect, test, type Locator, type Page } from "@playwright/test";

/**
 * EuroVis final evaluation: the workflow figure and the case studies (evaluation/eurovis/final-eval/case-studies/PLAN.json),
 * RESEARCHER-DRIVEN walkthroughs on recorded inference, replay only. The frozen reading is authorized through View 3's
 * endpoint; every later step is the interface. A walkthrough stops at the authorization boundary: nothing is authorized.
 * Each step saves an element-level screenshot (for the figure) and what the interface and the API returned
 * (case-studies/observed.json), so every annotation in the figure is read off data, not off a picture.
 */
const root = (path: string) => new URL(`../../${path}`, import.meta.url);
const evalDir = (path: string) => root(`evaluation/eurovis/final-eval/${path}`);
const plan = JSON.parse(readFileSync(evalDir("case-studies/PLAN.json"), "utf-8")) as Record<string, Plan>;
const only = process.env.FINAL_EVAL_ONLY;
const observedPath = evalDir("case-studies/observed.json");
const observed: Record<string, Record<string, unknown>> = (() => { try { return JSON.parse(readFileSync(observedPath, "utf-8")); } catch { return {}; } })();
const save = () => writeFileSync(observedPath, JSON.stringify(observed, null, 1) + "\n");

type Plan = { role: string; case: string; dataset: string; readings: string; inspect: string[];
  challenge: { occurrence_id: string; concern: string; expected_action: string; expected_qid?: string; expected_search?: string; reason: string } | null };

function shooter(key: string) {
  const dir = evalDir(`case-studies/screenshots/${key}`).pathname;
  rmSync(dir, { recursive: true, force: true });  // a new capture replaces the old one entirely: no stale screenshots kept
  mkdirSync(dir, { recursive: true });
  return (name: string) => `${dir}/${name}.png`;
}

async function grab(locator: Locator, path: string) {
  if (!(await locator.count())) return false;
  await locator.first().scrollIntoViewIfNeeded();
  await locator.first().screenshot({ path });
  return true;
}

async function open(page: Page, p: Plan) {
  const reading = JSON.parse(readFileSync(root(`${p.readings}/${p.case}.json`), "utf-8"));
  const made = await page.request.post(`/api/reference-plans/cases/${p.case}/convention-drafts/authorize`, {
    data: { convention: reading.convention, body: reading.interpretation, examples: [], reason: "final evaluation: walkthrough" } });
  expect(made.status()).toBe(201);
  const { convention } = (await made.json()) as { convention: { id: string } };
  await page.goto(`/?dataset=${p.dataset}&plan=${p.case}`);
  const panel = page.getByTestId(`interpretation-${convention.id}`);
  await expect(panel.getByTestId("approve-interpretation")).toBeVisible({ timeout: 60_000 });
  return panel;
}

async function card(view4: Locator, oid: string) {
  await view4.getByTestId(`overlay-case-reference-plan:${oid}`).dispatchEvent("click");
  const c = view4.getByTestId("occurrence-card");
  await expect(c).toHaveAttribute("data-occurrence", oid);
  const text = async (id: string) => ((await c.getByTestId(id).count()) ? (await c.getByTestId(id).first().textContent())?.trim() ?? null : null);
  return { action: await c.getAttribute("data-action"), proposed: await text("occurrence-proposed"), current: await text("occurrence-current"), stays: await text("occurrence-stays") };
}

async function walkthrough(page: Page, key: string, p: Plan) {
  const shot = shooter(key);
  const record: Record<string, unknown> = { role: p.role, case: p.case, challenge_input: p.challenge, authorized: false, captured_at: new Date().toISOString() };
  const p3: unknown[] = [];
  page.on("response", async (r) => {
    if (r.url().includes("/agent-revision") && r.request().method() === "POST") {
      try {
        const o = await r.json();
        p3.push({ status: r.status(), kind: o.kind, failure: o.failure, distinction: o.distinction, affected: o.affected, extra: o.extra, partition: o.partition,
                  expectation: o.expectation?.status, by_cause: o.preview?.summary?.by_cause, preview_complete: o.preview?.complete, preview_reason: o.preview?.reason,
                  diffs: (o.preview?.diffs ?? []).map((d: { occurrence_id: string; changes: string[]; cause?: string }) => ({ occurrence_id: d.occurrence_id, changes: d.changes, cause: d.cause })) });
      } catch { p3.push({ status: r.status() }); }
    }
  });
  const panel = await open(page, p);
  await page.screenshot({ path: shot("00-workspace") });
  record.view1 = await grab(page.getByTestId("governance-overview").or(page.getByTestId("opportunity-explorer")), shot("01-view1-opportunities"));
  record.view2 = await grab(page.getByTestId("source-diagnosis"), shot("02-view2-source-context"));
  record.view3 = await grab(panel, shot("03-view3-reading"));
  await panel.getByTestId("approve-interpretation").click();
  await expect(panel.getByTestId("contextual-status")).toHaveAttribute("data-status", "run", { timeout: 120_000 });
  const view4 = page.getByTestId("repair-scope-region");
  await grab(view4, shot("04-view4-context-layout"));
  record.glyph_statuses = await view4.locator('[data-testid^="overlay-case-reference-plan:"]').evaluateAll((nodes) =>
    nodes.map((n) => [n.getAttribute("data-testid")?.replace("overlay-case-reference-plan:", ""), n.getAttribute("data-status")]));
  if (await view4.getByTestId("overlay-layout-entity").isEnabled()) {
    await view4.getByTestId("overlay-layout-entity").click();
    await page.waitForTimeout(600);
    await grab(view4, shot("05-view4-proposed-entity-layout"));
    await view4.getByTestId("overlay-layout-context").click();
    await page.waitForTimeout(400);
  }
  const inspected: Record<string, unknown> = {};
  for (const oid of p.inspect) {
    inspected[oid] = await card(view4, oid);
    await grab(view4.getByTestId("occurrence-card"), shot(`06-card-${oid.replace(/[^a-z0-9]+/gi, "_")}`));
  }
  record.inspected = inspected;
  if (!p.challenge) { observed[key] = record; save(); return; }
  record.challenged_before = await card(view4, p.challenge.occurrence_id);
  await grab(view4.getByTestId("occurrence-card"), shot("07-card-challenged"));
  const drawer = view4.getByTestId("challenge-drawer");
  await drawer.getByTestId(`concern-${p.challenge.concern}`).click();
  await drawer.getByTestId("challenge-feedback").fill(p.challenge.reason);
  await drawer.getByTestId(`expect-${p.challenge.expected_action}`).click();
  if (p.challenge.expected_action === "set_entity") {
    await drawer.getByTestId("expected-entity-search").fill(p.challenge.expected_search ?? p.challenge.expected_qid ?? "");
    await drawer.getByTestId("expected-entity-search").press("Enter");
    const select = drawer.getByTestId("expected-entity");
    await expect(select).toBeVisible({ timeout: 30_000 });
    await select.selectOption(p.challenge.expected_qid!);
  }
  await drawer.getByTestId("challenge-feedback").evaluate((el) => { el.scrollTop = 0; });  // the reason reads from its start
  await grab(drawer, shot("08-challenge-with-expected-outcome"));
  await drawer.getByTestId("challenge-this-repair").click();
  const flow = view4.getByTestId("challenge-flow");
  const diagnosis = flow.getByTestId("challenge-diagnosis");
  await expect(diagnosis).toBeVisible({ timeout: 30_000 });
  await expect(flow.getByTestId("p3-pending")).toHaveCount(0, { timeout: 180_000 });
  record.diagnosis = { source: await diagnosis.getAttribute("data-source"), route: await diagnosis.getAttribute("data-route"), text: (await diagnosis.textContent())?.trim() };
  record.options = await flow.locator('[data-testid^="refinement-option-"]').evaluateAll((nodes) => nodes.map((n) => n.getAttribute("data-testid")));
  await grab(flow, shot("09-diagnosis-and-routed-options"));
  if (await flow.getByTestId("reassess").count()) {  // the routed first step of a retrieval diagnosis: search again in context
    await flow.getByTestId("reassess").click();
    await expect(flow.getByTestId("reassess-result")).not.toContainText("Re-read in context", { timeout: 180_000 });
    record.reassessed = (await flow.getByTestId("reassess-result").textContent())?.trim();
    await grab(flow, shot("09b-search-again-result"));
  }
  const previews: Record<string, unknown> = {};
  for (const button of ["preview-rule", "preview-reassess", "preview-nil", "preview-exception", "preview-target", "preview-withhold"]) {
    if (!(await flow.getByTestId(button).count()) || !(await flow.getByTestId(button).isEnabled())) continue;
    const items = page.getByTestId("refinement-history-item");
    const before = await items.count();
    await flow.getByTestId(button).click();
    await expect(items).toHaveCount(before + 1, { timeout: 120_000 });
    await page.waitForTimeout(500);
    const line = flow.getByTestId("preview-expectation");
    previews[button] = { expectation: (await line.count()) ? { status: await line.getAttribute("data-status"), text: (await line.textContent())?.trim() } : null,
                         summary: (await items.last().textContent())?.trim().slice(0, 600),
                         glyphs: await view4.locator('[data-testid^="overlay-case-reference-plan:"]').evaluateAll((nodes) =>
                           nodes.map((n) => [n.getAttribute("data-testid")?.replace("overlay-case-reference-plan:", ""), n.getAttribute("data-status")])) };
    await grab(view4, shot(`10-preview-${button}`));
    await grab(flow, shot(`11-preview-${button}-panel`));
  }
  record.previews = previews;
  record.p3_responses = p3;
  observed[key] = record;
  save();
}

for (const [key, p] of Object.entries(plan).filter(([k, v]) => typeof v === "object" && v && "case" in v && (!only || k === only))) {
  test(`${key} · ${p.case}`, async ({ page }) => {
    test.setTimeout(600_000);
    await walkthrough(page, key, p);
  });
}
