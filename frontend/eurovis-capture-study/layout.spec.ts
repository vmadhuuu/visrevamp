import { readFileSync, writeFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";

/**
 * Final study 6.3 verification: the final-corrections layout measurement (eurovis-capture-final/layout.spec.ts, unchanged
 * metrics) rechecked on the final study's two NEW case-study cases (case-studies/PLAN.json), on their recordings.
 * Reported per transition:
 * - frame_relative: Revision 1's metric (glyph centre relative to the field frame): comparable with summary/layout.json there;
 * - layout_coordinates: each glyph's position in the layout's own coordinates (its translate inside the fitted field);
 *   0 means the semantic layout was not recomputed;
 * - fitted_geometry: screen positions mapped back through the field's viewport transform (overlay-fit): every relative
 *   position and distance preserved means 0;
 * - identity: occurrence ids, group membership (data-group), selection (aria-pressed) and encoding (status, current
 *   annotation, applicability, opacity) unchanged.
 * Written to evaluation/eurovis/final-study/summary/layout_recheck.json. Nothing is asserted beyond the measurement.
 */
const fs = (path: string) => new URL(`../../evaluation/eurovis/final-study/${path}`, import.meta.url);
const plan = JSON.parse(readFileSync(fs("case-studies/PLAN.json"), "utf-8")) as Record<string, { case: string; dataset: string }>;
const CASES: Array<[string, string]> = Object.entries(plan).filter(([k]) => k.startsWith("CS-")).map(([, v]) => [v.case, v.dataset]);
const results: Record<string, unknown> = {};

type Snapshot = { frame: [number, number]; fit: { k: number; x: number; y: number }; screen: Record<string, [number, number]>; local: Record<string, [number, number]>; fitted: Record<string, [number, number]>; identity: Record<string, string> };

async function snapshot(page: Page): Promise<Snapshot> {
  await page.waitForTimeout(900); // transitions settle
  return page.evaluate(() => {
    const frame = document.querySelector('[data-testid="consequence-field-frame"]')!.getBoundingClientRect();
    const svg = document.querySelector('[data-testid="consequence-field"] svg')!.getBoundingClientRect();
    const fitNode = document.querySelector('[data-testid="overlay-fit"]');
    const match = /translate\(([-\d.e]+)[ ,]+([-\d.e]+)\) scale\(([-\d.e]+)\)/.exec(fitNode?.getAttribute("transform") ?? "");
    const fit = match ? { x: Number(match[1]), y: Number(match[2]), k: Number(match[3]) } : { x: 0, y: 0, k: 1 };
    const screen: Record<string, [number, number]> = {}, local: Record<string, [number, number]> = {}, fitted: Record<string, [number, number]> = {}, identity: Record<string, string> = {};
    document.querySelectorAll('[data-testid^="overlay-case-"]').forEach((node) => {
      const id = node.getAttribute("data-case-id"); if (!id) return;
      const box = node.getBoundingClientRect();
      const cx = box.x + box.width / 2, cy = box.y + box.height / 2;
      screen[id] = [(cx - frame.x) / frame.width, (cy - frame.y) / frame.height];
      const t = /translate\(([-\d.e]+)[ ,]+([-\d.e]+)\)/.exec(node.getAttribute("transform") ?? "");
      if (t) local[id] = [Number(t[1]), Number(t[2])];
      fitted[id] = [(cx - svg.x - fit.x) / fit.k, (cy - svg.y - fit.y) / fit.k];
      identity[id] = ["data-group", "aria-pressed", "data-status", "data-current", "data-applies", "opacity"].map((a) => `${a}=${node.getAttribute(a)}`).join(";");
    });
    return { frame: [Math.round(frame.width), Math.round(frame.height)] as [number, number], fit, screen, local, fitted, identity };
  });
}

function compare(a: Snapshot, b: Snapshot, layout: { width: number; height: number }) {
  const ids = Object.keys(a.screen).filter((id) => id in b.screen);
  const move = (p: Record<string, [number, number]>, q: Record<string, [number, number]>, sx = 1, sy = 1) =>
    ids.filter((id) => id in p && id in q).map((id) => Math.hypot((p[id][0] - q[id][0]) * sx, (p[id][1] - q[id][1]) * sy));
  const frameMoves = move(a.screen, b.screen);
  const localMoves = move(a.local, b.local);
  const fittedMoves = move(a.fitted, b.fitted);
  const round = (n: number) => Math.round(n * 1000) / 1000;
  return {
    glyphs: ids.length, frame_before: a.frame, frame_after: b.frame, fit_scale_before: round(a.fit.k), fit_scale_after: round(b.fit.k),
    frame_relative: { moved_over_1pct: frameMoves.filter((m) => m > 0.01).length, max_relative: round(Math.max(0, ...frameMoves)) },
    layout_coordinates: { moved: localMoves.filter((m) => m > 0.01).length, max_layout_units: round(Math.max(0, ...localMoves)) },
    fitted_geometry: { moved_over_1pct_of_layout: fittedMoves.filter((m) => m > 0.01 * Math.max(layout.width, layout.height)).length, max_layout_units: round(Math.max(0, ...fittedMoves)) },
    identity: { same_ids: ids.length === Object.keys(a.screen).length && ids.length === Object.keys(b.screen).length,
                changed: ids.filter((id) => a.identity[id] !== b.identity[id]).map((id) => ({ id, before: a.identity[id], after: b.identity[id] })) },
  };
}

for (const [caseId, dataset] of CASES) {
  test(`layout recheck · ${caseId}`, async ({ page }) => {
    test.setTimeout(240_000);
    const reading = JSON.parse(readFileSync(fs(`recordings/readings/${caseId}.json`), "utf-8"));
    const made = await page.request.post(`/api/reference-plans/cases/${caseId}/convention-drafts/authorize`, {
      data: { convention: reading.convention, body: reading.interpretation, examples: [], reason: "final study: layout recheck" } });
    expect(made.status()).toBe(201);
    const { convention } = (await made.json()) as { convention: { id: string } };
    await page.goto(`/?dataset=${dataset}&plan=${caseId}`);
    const panel = page.getByTestId(`interpretation-${convention.id}`);
    await panel.getByTestId("approve-interpretation").click();
    await expect(panel.getByTestId("contextual-status")).toHaveAttribute("data-status", "run", { timeout: 60_000 });
    const view4 = page.getByTestId("repair-scope-region");
    const a = await snapshot(page);
    const layout = { width: a.frame[0], height: a.frame[1] };
    const first = Object.keys(a.screen).sort()[0].replace("reference-plan:", "");
    await view4.getByTestId(`overlay-case-reference-plan:${first}`).dispatchEvent("click");
    await expect(view4.getByTestId("occurrence-card")).toBeVisible();
    const open = await snapshot(page);
    await page.keyboard.press("Escape");
    await expect(view4.getByTestId("challenge-drawer")).toHaveAttribute("data-open", "false");
    const closed = await snapshot(page);
    // Selection state across the transition: the opened occurrence is the selected glyph while the inspector is open.
    results[caseId] = { inspector_open: compare(a, open, layout), inspector_closed_again: compare(a, closed, layout),
      selected_while_open: Object.entries(open.identity).filter(([, v]) => v.includes("aria-pressed=true")).map(([id]) => id) };
    writeFileSync(fs("summary/layout_recheck.json"), JSON.stringify(results, null, 1) + "\n");
  });
}
