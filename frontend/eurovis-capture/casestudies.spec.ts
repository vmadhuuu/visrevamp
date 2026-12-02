import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";

/**
 * EuroVis 6.4 case studies: RESEARCHER-DRIVEN analytical walkthroughs on held-out cases, replaying the evaluation's
 * recorded Wikidata and model answers (no live call). The convention, the frozen reading and the accepted examples are
 * authorized through the endpoint View 3's "Authorize convention" calls; every later step is the interface.
 * Screenshots go to evaluation/eurovis/case-studies/screenshots/.
 */

const rec = (path: string) => JSON.parse(readFileSync(new URL(`../../evaluation/eurovis/${path}`, import.meta.url), "utf-8"));
const shot = (name: string) => new URL(`../../evaluation/eurovis/case-studies/screenshots/${name}.png`, import.meta.url).pathname;
const glyph = (id: string) => `overlay-case-reference-plan:${id}`;
const scenarios = rec("scenarios_6_2.json").scenarios as Array<{ id: string; case: string; challenged: string; kind: string; reason: string; accepted: string[] }>;

async function authorize(page: Page, caseId: string, dataset: string, accepted: string[]) {
  const reading = rec(`recorded/readings/${caseId}.json`);
  const examples = accepted.map((id) => ({ occurrence_id: id, judgment: "applies", origin: "evaluation: accepted example" }));
  const made = await page.request.post(`/api/reference-plans/cases/${caseId}/convention-drafts/authorize`, {
    data: { convention: reading.convention, body: reading.interpretation, examples, reason: "evaluation 6.4 walkthrough" } });
  expect(made.status()).toBe(201);
  const { convention } = (await made.json()) as { convention: { id: string } };
  await page.goto(`/?dataset=${dataset}&plan=${caseId}`);
  const panel = page.getByTestId(`interpretation-${convention.id}`);
  await expect(panel.getByTestId("approve-interpretation")).toBeVisible();
  return panel;
}

test("Case study A+B · Reddit “history”: context-dependent outcomes, then a challenged boundary", async ({ page }) => {
  test.setTimeout(180_000);
  const s = scenarios.find((item) => item.id === "S3-history-general-sense")!;
  const panel = await authorize(page, s.case, "reddit-el", s.accepted);
  await page.getByTestId("entity-diagnosis-panel").screenshot({ path: shot("history-1-view3-reading") });
  await panel.getByTestId("approve-interpretation").click();
  await expect(panel.getByTestId("contextual-status")).toHaveAttribute("data-status", "run", { timeout: 30_000 });
  const view4 = page.getByTestId("repair-scope-region");
  await expect(view4.getByTestId("overlay-count-changed")).toHaveAttribute("data-count", /\d+/);
  await page.screenshot({ path: shot("history-2-proposals") });
  // A proposal the post-hoc analysis classes as an error: "my country's history" linked to the country.
  await view4.getByTestId(glyph("reddit:comment:envdwzi:2")).click();
  await expect(view4.getByTestId("occurrence-card")).toHaveAttribute("data-occurrence", "reddit:comment:envdwzi:2");
  await view4.screenshot({ path: shot("history-3-card-possessor-error") });
  // The challenged occurrence: read as an idiom, so the convention is withheld and the existing link stays.
  await view4.getByTestId(glyph(s.challenged)).click();
  await expect(view4.getByTestId("occurrence-card")).toHaveAttribute("data-occurrence", s.challenged);
  await view4.screenshot({ path: shot("history-4-card-challenged") });
  const drawer = view4.getByTestId("challenge-drawer");
  await expect(drawer).toHaveAttribute("data-open", "true");
  await drawer.getByTestId(`concern-${s.kind}`).click();
  await drawer.getByTestId("challenge-feedback").fill(s.reason);
  await drawer.getByTestId("challenge-this-repair").click();
  // In the interface a "Wrong entity" challenge offers a per-occurrence entity choice; it does not ask P3 for a reusable
  // refinement (the 6.2 harness reached P3 for this challenge through the API). Captured as it is.
  const fixes = view4.getByTestId("challenge-flow");
  await expect(fixes).toBeVisible({ timeout: 20_000 });
  await expect(fixes.getByTestId("refinement-distinction")).toHaveCount(0);
  await page.screenshot({ path: shot("history-5-wrong-entity-fixes") });
});

test("Case study B (negative) · Reddit “love”: exact exception, incidental conditions, and P3's refusal", async ({ page }) => {
  test.setTimeout(180_000);
  const s = scenarios.find((item) => item.id === "S6-love-verb")!;
  const panel = await authorize(page, s.case, "reddit-el", s.accepted);
  await panel.getByTestId("approve-interpretation").click();
  await expect(panel.getByTestId("contextual-status")).toHaveAttribute("data-status", "run", { timeout: 30_000 });
  const view4 = page.getByTestId("repair-scope-region");
  await view4.getByTestId(glyph(s.challenged)).click();
  await expect(view4.getByTestId("occurrence-card")).toHaveAttribute("data-occurrence", s.challenged);
  await view4.screenshot({ path: shot("love-1-card") });
  const drawer = view4.getByTestId("challenge-drawer");
  await drawer.getByTestId(`concern-${s.kind}`).click();
  await drawer.getByTestId("challenge-feedback").fill(s.reason);
  await drawer.getByTestId("challenge-this-repair").click();
  const flow = view4.getByTestId("challenge-flow");
  await expect(flow.getByTestId("refinement-option-exception")).toBeVisible({ timeout: 60_000 });
  await expect(flow.getByTestId("p3-pending")).toHaveCount(0, { timeout: 60_000 });
  await page.screenshot({ path: shot("love-2-options") });
  await flow.getByTestId("preview-exception").click();
  await expect(flow.getByTestId("refinement-preview")).toHaveAttribute("data-complete", "true");
  await page.screenshot({ path: shot("love-3-exception-preview") });
});

test("Case study C · MAmmoTab “Los Angeles”: one table convention, city versus two teams by column", async ({ page }) => {
  test.setTimeout(180_000);
  const panel = await authorize(page, "mammotab-los-angeles", "mammotab", []);
  await panel.getByTestId("approve-interpretation").click();
  await expect(panel.getByTestId("contextual-status")).toHaveAttribute("data-status", "run", { timeout: 30_000 });
  const view4 = page.getByTestId("repair-scope-region");
  await expect(view4.getByTestId("overlay-count-changed")).toHaveAttribute("data-count", "3");
  await page.screenshot({ path: shot("losangeles-1-proposals") });
  await view4.getByTestId(glyph("mammotab:SDQMMGHJ:13:3")).dispatchEvent("click");
  await expect(view4.getByTestId("occurrence-card")).toHaveAttribute("data-occurrence", "mammotab:SDQMMGHJ:13:3");
  await view4.getByTestId("occurrence-card").getByTestId("inspect-in-view2").click();
  await page.screenshot({ path: shot("losangeles-2-row-in-table") });
  await view4.getByTestId("overlay-layout-entity").click();
  await expect(view4.getByTestId("consequence-field")).toHaveAttribute("data-layout-mode", "entity");
  await page.screenshot({ path: shot("losangeles-3-proposed-entity") });
});
