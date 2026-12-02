import { readFileSync, writeFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";

/**
 * Final corrections, items 1-3, in the real interface on Revision 1's recordings (replay only, provider key blanked):
 * a reviewer states the expected outcome in View 4; the diagnosis's routed fix is offered first; an exclusion is marked as
 * keeping the link; the NIL correction's preview is checked against the expectation; nothing is authorized (the
 * walkthrough stops at the preview). Text (history F13, game F12) and table (armagh). Researcher-driven verification, not a
 * user study. Observations: evaluation/eurovis/final-corrections/summary/challenge_ui.json; screenshots alongside.
 */
const fc = (path: string) => new URL(`../../evaluation/eurovis/final-corrections/${path}`, import.meta.url);
const r1 = (path: string) => JSON.parse(readFileSync(new URL(`../../evaluation/eurovis/revision1/${path}`, import.meta.url), "utf-8"));
const shot = (name: string) => fc(`screenshots/${name}.png`).pathname;
const failures = r1("sets/failure_types.json").items as Array<{ id: string; case: string; occurrence_id: string; concern: string; rationale: string }>;
const observed: Record<string, unknown> = (() => { try { return JSON.parse(readFileSync(fc("summary/challenge_ui.json"), "utf-8")); } catch { return {}; } })();
const save = () => writeFileSync(fc("summary/challenge_ui.json"), JSON.stringify(observed, null, 1) + "\n");

async function open(page: Page, caseId: string, dataset: string) {
  const reading = r1(`recorded/R/readings/${caseId}.json`);
  const made = await page.request.post(`/api/reference-plans/cases/${caseId}/convention-drafts/authorize`, {
    data: { convention: reading.convention, body: reading.interpretation, examples: [], reason: "final corrections: challenge walkthrough" } });
  expect(made.status()).toBe(201);
  const { convention } = (await made.json()) as { convention: { id: string } };
  await page.goto(`/?dataset=${dataset}&plan=${caseId}`);
  const panel = page.getByTestId(`interpretation-${convention.id}`);
  await panel.getByTestId("approve-interpretation").click();
  await expect(panel.getByTestId("contextual-status")).toHaveAttribute("data-status", "run", { timeout: 60_000 });
  return page.getByTestId("repair-scope-region");
}

async function challenge(page: Page, oid: string, concern: string, note: string, expected: string | null) {
  const view4 = page.getByTestId("repair-scope-region");
  await view4.getByTestId(`overlay-case-reference-plan:${oid}`).dispatchEvent("click");
  const card = view4.getByTestId("occurrence-card");
  await expect(card).toHaveAttribute("data-occurrence", oid);
  const action = await card.getAttribute("data-action");
  const drawer = view4.getByTestId("challenge-drawer");
  await drawer.getByTestId(`concern-${concern}`).click();
  await drawer.getByTestId("challenge-feedback").fill(note);
  if (expected) await drawer.getByTestId(`expect-${expected}`).click();
  await drawer.getByTestId("challenge-this-repair").click();
  const flow = view4.getByTestId("challenge-flow");
  const diagnosis = flow.getByTestId("challenge-diagnosis");
  await expect(diagnosis).toBeVisible({ timeout: 30_000 });
  await expect(flow.getByTestId("p3-pending")).toHaveCount(0, { timeout: 60_000 });
  const options = await flow.locator('[data-testid^="refinement-option-"]').evaluateAll((nodes) => nodes.map((n) => n.getAttribute("data-testid")));
  return { flow, record: { occurrence: oid, card_action: action, concern, expected, diagnosis: { source: await diagnosis.getAttribute("data-source"), text: (await diagnosis.textContent())?.trim() }, options } };
}

async function preview(page: Page, flow: ReturnType<Page["getByTestId"]>, button: string) {
  const items = page.getByTestId("refinement-history-item");
  const before = await items.count();
  await flow.getByTestId(button).click();
  await expect(items).toHaveCount(before + 1, { timeout: 60_000 }); // the preview is computed and shown as B
  await page.waitForTimeout(300);
  const line = flow.getByTestId("preview-expectation"); // only when the reviewer stated an expectation
  if (!(await line.count())) return { status: "no expectation stated", text: (await items.last().textContent())?.trim() };
  return { status: await line.getAttribute("data-status"), text: (await line.textContent())?.trim() };
}

test("text · F13 “conversation history”: “No link” leads to the NIL correction; the exclusion is marked as keeping the link", async ({ page }) => {
  test.setTimeout(240_000);
  const f = failures.find((item) => item.id === "F13")!;
  await open(page, f.case, "reddit-el");
  const { flow, record } = await challenge(page, f.occurrence_id, f.concern, f.rationale, "set_nil");
  await page.screenshot({ path: shot("f13-1-routed-options") });
  const keepsLink = await flow.getByTestId("exception-keeps-link").textContent().catch(() => null);
  const exception = await preview(page, flow, "preview-exception");
  const nil = await preview(page, flow, "preview-nil");
  await page.screenshot({ path: shot("f13-2-nil-preview-not-authorized") });
  observed["F13"] = { ...record, exception_keeps_link_note: keepsLink?.trim() ?? null, exception_preview: exception, nil_preview: nil, authorized: false,
    p3_shown: (await flow.getByTestId("no-general-rule").textContent().catch(() => null))?.trim() ?? null };
  save();
});

test("text · F12 “game”: a wrong-entity challenge diagnosed as insufficient evidence offers Withhold first", async ({ page }) => {
  test.setTimeout(240_000);
  const f = failures.find((item) => item.id === "F12")!;
  await open(page, f.case, "reddit-el");
  const { flow, record } = await challenge(page, f.occurrence_id, f.concern, f.rationale, null);
  await page.screenshot({ path: shot("f12-1-withhold-routed") });
  observed["F12"] = { ...record, withhold_preview: await preview(page, flow, "preview-withhold"), authorized: false };
  save();
});

test("table · armagh: “Keep current” on a proposed cell repair is routed and its preview checked against keeping the cell", async ({ page }) => {
  test.setTimeout(240_000);
  await open(page, "mammotab-armagh", "mammotab");
  const { flow, record } = await challenge(page, "mammotab:ALB1TNDZ:2:0", "wrong_target", "the row is the constituency, keep it", "keep_existing");
  await page.screenshot({ path: shot("armagh-1-keep-current") });
  const first = record.options[0]?.replace("refinement-option-", "");
  const button = { exception: "preview-exception", withhold: "preview-withhold", nil_correction: "preview-nil", target_correction: "preview-target" }[first ?? ""] ?? null;
  observed["armagh"] = { ...record, first_option_preview: button && await flow.getByTestId(button).isEnabled() ? await preview(page, flow, button) : null, authorized: false };
  save();
});
