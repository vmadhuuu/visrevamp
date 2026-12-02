import { readFileSync, writeFileSync } from "node:fs";
import { expect, test, type Locator, type Page } from "@playwright/test";

/**
 * Revision 1 case studies, as predeclared in evaluation/eurovis/revision1/case-studies/PLAN.json (chosen before any R
 * result was read). RESEARCHER-DRIVEN walkthroughs of the revised system on recorded data: no user study, no claim about
 * human performance. The convention and R's frozen reading are authorized through View 3's endpoint (no accepted
 * examples, as in the evaluation); every later step is the interface. Nothing is authorized after a challenge: the
 * walkthrough stops at the preview, so no refinement is applied. What the interface showed is written to
 * case-studies/observed.json next to the screenshots.
 */
const r1 = (path: string) => new URL(`../../evaluation/eurovis/revision1/${path}`, import.meta.url);
const first = (path: string) => JSON.parse(readFileSync(new URL(`../../evaluation/eurovis/${path}`, import.meta.url), "utf-8"));
const shot = (name: string) => r1(`case-studies/screenshots/${name}.png`).pathname;
const glyph = (id: string) => `overlay-case-reference-plan:${id}`;
const scenarios = first("scenarios_6_2.json").scenarios as Array<{ id: string; challenged: string; kind: string; reason: string }>;
const failures = JSON.parse(readFileSync(r1("sets/failure_types.json"), "utf-8")).items as Array<{ id: string; occurrence_id: string; concern: string; rationale: string }>;
const observed: Record<string, Record<string, unknown>> = (() => {
  try { return JSON.parse(readFileSync(r1("case-studies/observed.json"), "utf-8")); } catch { return {}; }
})();
const save = () => writeFileSync(r1("case-studies/observed.json"), JSON.stringify(observed, null, 1) + "\n");

async function open(page: Page, caseId: string) {
  const reading = JSON.parse(readFileSync(r1(`recorded/R/readings/${caseId}.json`), "utf-8"));
  const made = await page.request.post(`/api/reference-plans/cases/${caseId}/convention-drafts/authorize`, {
    data: { convention: reading.convention, body: reading.interpretation, examples: [], reason: "evaluation revision 1: case study" } });
  expect(made.status()).toBe(201);
  const { convention } = (await made.json()) as { convention: { id: string } };
  await page.goto(`/?dataset=reddit-el&plan=${caseId}`);
  const panel = page.getByTestId(`interpretation-${convention.id}`);
  await expect(panel.getByTestId("approve-interpretation")).toBeVisible();
  return panel;
}

async function approve(page: Page, panel: Locator) {
  await panel.getByTestId("approve-interpretation").click();
  await expect(panel.getByTestId("contextual-status")).toHaveAttribute("data-status", "run", { timeout: 60_000 });
  return page.getByTestId("repair-scope-region");
}

async function card(view4: Locator, oid: string) {
  await view4.getByTestId(glyph(oid)).dispatchEvent("click");
  const c = view4.getByTestId("occurrence-card");
  await expect(c).toHaveAttribute("data-occurrence", oid);
  const text = async (id: string) => ((await c.getByTestId(id).count()) ? (await c.getByTestId(id).first().textContent())?.trim() ?? null : null);
  return { proposed: await text("occurrence-proposed"), current: await text("occurrence-current"), status: await view4.getByTestId(glyph(oid)).getAttribute("data-status") };
}

/** Challenge one occurrence as View 4 does, wait for the routed options (and P3, when routed to it), record them. */
async function challenge(page: Page, view4: Locator, kind: string, reason: string) {
  const drawer = view4.getByTestId("challenge-drawer");
  await drawer.getByTestId(`concern-${kind}`).click();
  await drawer.getByTestId("challenge-feedback").fill(reason);
  await drawer.getByTestId("challenge-this-repair").click();
  const flow = view4.getByTestId("challenge-flow");
  await expect(flow).toBeVisible({ timeout: 30_000 });
  const diagnosis = flow.getByTestId("challenge-diagnosis");
  await expect(diagnosis).toBeVisible({ timeout: 30_000 });
  await expect(flow.getByTestId("p3-pending")).toHaveCount(0, { timeout: 120_000 });
  const options = await flow.locator('[data-testid^="refinement-option-"]').evaluateAll((nodes) => nodes.map((n) => n.getAttribute("data-testid")));
  const text = async (id: string) => ((await flow.getByTestId(id).count()) ? (await flow.getByTestId(id).first().textContent())?.trim() ?? null : null);
  const p3 = {} as Record<string, string | null>;
  for (const id of ["refinement-distinction", "refinement-option-agent_revision", "refinement-option-scope_restriction", "refinement-option-exception", "refinement-option-withhold", "p3-declined"]) p3[id] = await text(id);
  return { flow, record: { diagnosis: { source: await diagnosis.getAttribute("data-source"), route: await diagnosis.getAttribute("data-route"), text: (await diagnosis.textContent())?.trim() },
                           options, shown: p3 } };
}

async function preview(page: Page, flow: Locator, button: string) {
  if (!(await flow.getByTestId(button).count())) return null;
  await flow.getByTestId(button).click();
  const p = flow.getByTestId("refinement-preview");
  await expect(p).toHaveAttribute("data-complete", "true", { timeout: 60_000 });
  return (await p.textContent())?.trim().slice(0, 600) ?? null;
}

test("CS-A · Reddit “history”: possessor reading and the idiom under the revised reading", async ({ page }) => {
  test.setTimeout(300_000);
  const s = scenarios.find((item) => item.id === "S3-history-general-sense")!;
  const panel = await open(page, "reddit-el-history");
  await page.getByTestId("entity-diagnosis-panel").screenshot({ path: shot("csA-1-view3-reading") });
  const view4 = await approve(page, panel);
  await page.screenshot({ path: shot("csA-2-proposals") });
  const possessor = await card(view4, "reddit:comment:envdwzi:2");
  await view4.screenshot({ path: shot("csA-3-card-possessor") });
  const idiom = await card(view4, s.challenged);
  await view4.screenshot({ path: shot("csA-4-card-idiom-nil") });
  const { flow, record } = await challenge(page, view4, s.kind, s.reason);
  await page.screenshot({ path: shot("csA-5-routed-challenge") });
  const shown = await preview(page, flow, "preview-rule");
  if (shown) await page.screenshot({ path: shot("csA-6-p3-preview-not-authorized") });
  observed["CS-A"] = { case: "reddit-el-history", possessor: { occurrence: "reddit:comment:envdwzi:2", ...possessor },
                       idiom: { occurrence: s.challenged, ...idiom }, challenge: { kind: s.kind, reason: s.reason, ...record, preview: shown, authorized: false } };
  save();
});

test("CS-B · Reddit “love”: “Love Lukaku” under the fidelity-checked reading, and the routed challenge", async ({ page }) => {
  test.setTimeout(300_000);
  const s = scenarios.find((item) => item.id === "S6-love-verb")!;
  const panel = await open(page, "reddit-el-love");
  await page.getByTestId("entity-diagnosis-panel").screenshot({ path: shot("csB-1-view3-reading") });
  const view4 = await approve(page, panel);
  const lukaku = await card(view4, s.challenged);
  await view4.screenshot({ path: shot("csB-2-card") });
  const { flow, record } = await challenge(page, view4, s.kind, s.reason);
  await page.screenshot({ path: shot("csB-3-routed-challenge") });
  const exception = await preview(page, flow, "preview-exception");
  if (exception) await page.screenshot({ path: shot("csB-4-exception-preview-not-authorized") });
  observed["CS-B"] = { case: "reddit-el-love", occurrence: { id: s.challenged, ...lukaku }, challenge: { kind: s.kind, reason: s.reason, ...record, exception_preview: exception, authorized: false } };
  save();
});

test("CS-C · Reddit “game” (failure item F12): a genuine semantic boundary, challenged as View 4 allows", async ({ page }) => {
  test.setTimeout(300_000);
  const f = failures.find((item) => item.id === "F12")!;
  const panel = await open(page, "reddit-el-game");
  const view4 = await approve(page, panel);
  const before = await card(view4, f.occurrence_id);
  await view4.screenshot({ path: shot("csC-1-card") });
  // View 4 has no control for "what it should be": the concern and the note are all the router receives.
  const { flow, record } = await challenge(page, view4, f.concern, f.rationale);
  await page.screenshot({ path: shot("csC-2-routed-challenge") });
  const shown = await preview(page, flow, "preview-rule");
  observed["CS-C"] = { case: "reddit-el-game", item: "F12", occurrence: { id: f.occurrence_id, ...before }, challenge: { kind: f.concern, reason: f.rationale, ...record, preview: shown, authorized: false } };
  save();
});
