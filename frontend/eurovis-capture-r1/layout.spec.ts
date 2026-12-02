import { readFileSync, writeFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";

/**
 * Revision 1, Phase 3: layout stability of View 4, MEASURED on the revised system's recorded compilations (replay only).
 * For each case, the screen position of every occurrence glyph (its centre, relative to the field frame and divided by
 * the frame's size) is read: (1) A, the compiled proposal; (2) with the occurrence inspector open, which resizes the
 * field; (3) after a Context -> Proposed entity -> Context round trip; (4) B, an exact-exception preview. Displacement
 * is reported per transition as the share of glyphs that move by more than 1% of the frame, and the largest move in
 * pixels. Nothing is asserted beyond the measurement itself: the numbers go to revision1/summary/layout.json.
 */
const r1 = (path: string) => new URL(`../../evaluation/eurovis/revision1/${path}`, import.meta.url);
const rec = (path: string) => JSON.parse(readFileSync(r1(path), "utf-8"));
const glyph = (id: string) => `overlay-case-reference-plan:${id}`;
const CASES: Array<[string, string]> = [["reddit-el-history", "reddit-el"], ["reddit-el-president", "reddit-el"], ["mammotab-armagh", "mammotab"]];
const results: Record<string, unknown> = {};

async function positions(page: Page) {
  await page.waitForTimeout(900); // the field's transitions settle
  return page.evaluate(() => {
    const frame = document.querySelector('[data-testid="consequence-field-frame"]')!.getBoundingClientRect();
    const out: Record<string, [number, number]> = {};
    document.querySelectorAll('[data-testid^="overlay-case-"]').forEach((node) => {
      const id = node.getAttribute("data-case-id"); const box = node.getBoundingClientRect();
      if (id) out[id] = [(box.x + box.width / 2 - frame.x) / frame.width, (box.y + box.height / 2 - frame.y) / frame.height];
    });
    return { frame: [Math.round(frame.width), Math.round(frame.height)], at: out };
  });
}

function displacement(a: Awaited<ReturnType<typeof positions>>, b: Awaited<ReturnType<typeof positions>>) {
  const ids = Object.keys(a.at).filter((id) => id in b.at);
  const moves = ids.map((id) => Math.hypot(a.at[id][0] - b.at[id][0], a.at[id][1] - b.at[id][1]));
  const px = ids.map((id) => Math.hypot((a.at[id][0] - b.at[id][0]) * b.frame[0], (a.at[id][1] - b.at[id][1]) * b.frame[1]));
  return { glyphs: ids.length, moved_over_1pct: moves.filter((m) => m > 0.01).length, max_relative: Math.round(Math.max(0, ...moves) * 1000) / 1000,
           max_px: Math.round(Math.max(0, ...px)), frame_before: a.frame, frame_after: b.frame };
}

for (const [caseId, dataset] of CASES) {
  test(`layout stability · ${caseId}`, async ({ page }) => {
    test.setTimeout(240_000);
    const reading = rec(`recorded/R/readings/${caseId}.json`);
    const made = await page.request.post(`/api/reference-plans/cases/${caseId}/convention-drafts/authorize`, {
      data: { convention: reading.convention, body: reading.interpretation, examples: [], reason: "evaluation revision 1: layout measurement" } });
    expect(made.status()).toBe(201);
    const { convention } = (await made.json()) as { convention: { id: string } };
    await page.goto(`/?dataset=${dataset}&plan=${caseId}`);
    const panel = page.getByTestId(`interpretation-${convention.id}`);
    await panel.getByTestId("approve-interpretation").click();
    await expect(panel.getByTestId("contextual-status")).toHaveAttribute("data-status", "run", { timeout: 60_000 });
    const view4 = page.getByTestId("repair-scope-region");
    const a = await positions(page);
    const first = Object.keys(a.at).sort()[0].replace("reference-plan:", "");
    await view4.getByTestId(glyph(first)).dispatchEvent("click");
    await expect(view4.getByTestId("occurrence-card")).toBeVisible();
    const inspector = await positions(page);
    await page.keyboard.press("Escape");
    await view4.getByTestId("overlay-layout-entity").click();
    await expect(view4.getByTestId("consequence-field")).toHaveAttribute("data-layout-mode", "entity");
    const entity = await positions(page);
    await view4.getByTestId("overlay-layout-context").click();
    await expect(view4.getByTestId("consequence-field")).toHaveAttribute("data-layout-mode", "context");
    const back = await positions(page);
    const record: Record<string, unknown> = { glyphs: Object.keys(a.at).length,
      inspector_open: displacement(a, inspector), round_trip_context: displacement(a, back), entity_regrouping: displacement(a, entity) };
    // B: an exact exception for one occurrence, previewed (no write).
    await view4.getByTestId(glyph(first)).dispatchEvent("click");
    const drawer = view4.getByTestId("challenge-drawer");
    if (await drawer.getByTestId("concern-outside_scope").isVisible().catch(() => false)) {
      await drawer.getByTestId("concern-outside_scope").click();
      await drawer.getByTestId("challenge-this-repair").click();
      const flow = view4.getByTestId("challenge-flow");
      await expect(flow.getByTestId("preview-exception")).toBeVisible({ timeout: 60_000 });
      const beforeB = await positions(page);
      await flow.getByTestId("preview-exception").click();
      await expect(flow.getByTestId("refinement-preview")).toHaveAttribute("data-complete", "true", { timeout: 60_000 });
      record.a_to_b = displacement(beforeB, await positions(page));
    } else {
      record.a_to_b = "not measured: the occurrence cannot be challenged";
    }
    results[caseId] = record;
    writeFileSync(r1("summary/layout.json"), JSON.stringify(results, null, 1) + "\n");
  });
}
