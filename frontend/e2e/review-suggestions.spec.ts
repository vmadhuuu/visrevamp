import { readFileSync, writeFileSync } from "node:fs";
import { expect, test, type APIRequestContext, type Locator, type Page } from "@playwright/test";
import { lockSharedCases, unlockSharedCases } from "./sharedCases";
import { reviewDiagnostics, wordingNeighbours, type Neighbours, type ReviewInput } from "../src/views/petal-graph/consequence/reviewSuggestions";

/**
 * Boundary-aware contrastive review suggestions (decision 297) on real cases, in a real browser on the test-mode
 * backend (recorded Wikidata and contextual answers; no model is called): Reddit "people" and "money", AIDA
 * "England", MAmmoTab "Los Angeles" (MiniLM similarity) and BioDivTab "Actinobacteria" (no vectors: the labelled
 * wording fallback). Every suggestion is checked against the backend's own data: a contrast's two outcomes really
 * differ and its partner is a similarity neighbour; a boundary suggestion is a real A/B difference; markers sit on
 * existing glyphs and open them; the same snapshot gives the same suggestions. A small diagnostic compares the set with
 * random and priority-order picks (groups covered, near-duplicates): not accuracy, not user performance.
 * Report: docs/reference-planner/review-suggestions-diagnostic.json; screenshots: screenshots/review-*.png.
 */

const API = "/api/reference-plans";
const ROOT = new URL("../../docs/reference-planner/", import.meta.url).pathname;
const fixture = (path: string) => JSON.parse(readFileSync(new URL(`../../backend/tests/fixtures/${path}`, import.meta.url), "utf-8"));
type Spec = { convention: unknown; interpretation: unknown; examples?: Array<{ occurrence_id: string; judgment: string }> };
const CASES: Array<{ id: string; dataset: string; spec: Spec }> = [
  { id: "reddit-el-people", dataset: "reddit-el", spec: fixture("conventions/contextual/reddit-el-people-walkthrough.json") },
  { id: "reddit-el-money", dataset: "reddit-el", spec: fixture("conventions/reddit-el-money.json") },
  { id: "england", dataset: "aida-stress-tests", spec: fixture("conventions/england.json") },
  { id: "mammotab-los-angeles", dataset: "mammotab", spec: fixture("conventions/mammotab-los-angeles.json") },
  { id: "biodivtab-actinobacteria", dataset: "biodivtab-r3", spec: fixture("conventions/biodivtab-actinobacteria.json") },
];
const occurrenceOf = (caseId: string) => caseId.replace(/^reference-plan:/, "");

// eslint-disable-next-line no-empty-pattern -- no fixture is needed, only testInfo
test.beforeEach(async ({}, testInfo) => lockSharedCases(testInfo));
test.afterEach(async ({ request }) => {
  try {
    for (const { id } of CASES) {
      const conventions = (await (await request.get(`${API}/cases/${id}/conventions`)).json()) as Array<{ id: string; version: number; status: string }>;
      for (const convention of conventions.filter((item) => item.status !== "retracted"))
        await request.post(`${API}/conventions/${convention.id}/retract`, { data: { expected_version: convention.version, reason: "e2e cleanup" } });
    }
  } finally {
    await unlockSharedCases();
  }
});

type Assessment = { occurrence_id: string; applicability: { status: string }; contextual?: { status: string } | null };
async function open(page: Page, request: APIRequestContext, item: (typeof CASES)[number]) {
  const made = await request.post(`${API}/cases/${item.id}/convention-drafts/authorize`, {
    data: { convention: item.spec.convention, body: item.spec.interpretation, examples: item.spec.examples ?? [], reason: "e2e: the reviewer's convention" } });
  expect(made.status()).toBe(201);
  const { convention } = (await made.json()) as { convention: { id: string } };
  await page.goto(`/?dataset=${item.dataset}&plan=${item.id}`);
  const panel = page.getByTestId(`interpretation-${convention.id}`);
  await panel.getByTestId("approve-interpretation").click();
  await expect(panel.getByTestId("interpretation-live")).toBeVisible({ timeout: 20_000 });
  const [interpretation] = (await (await request.get(`${API}/conventions/${convention.id}/interpretations`)).json()) as Array<{ id: string }>;
  const compiled = (await (await request.get(`${API}/interpretations/${interpretation.id}/compilation`)).json()) as { assessments: Assessment[] };
  return new Map(compiled.assessments.map((a) => [a.occurrence_id, a]));
}

type Glyph = { caseId: string; group: string; status: string; towards: string };
const glyphsOf = (view4: Locator) => view4.locator("[data-testid^='overlay-case-']").evaluateAll((nodes) => nodes.map((n) => ({
  caseId: n.getAttribute("data-case-id")!, group: n.getAttribute("data-group") ?? "", status: n.getAttribute("data-status") ?? "", towards: n.getAttribute("data-towards") ?? "" })));
type Marker = { index: number; caseId: string; kind: string; partner: string | null; title: string };
async function markersOf(view4: Locator): Promise<Marker[]> {
  await view4.getByTestId("consequence-field").waitFor();
  await view4.page().waitForTimeout(400);
  return view4.locator("[data-testid^='review-marker-']").evaluateAll((nodes) => nodes.map((n) => ({
    index: Number(n.getAttribute("data-testid")!.split("-").pop()), caseId: n.getAttribute("data-case-id")!, kind: n.getAttribute("data-kind")!,
    partner: n.getAttribute("data-partner"), title: n.querySelector("title")?.textContent ?? "" })));
}
/** The computed outcome, as View 4 keys it: planner outcome, proposed target, applicability, contextual reading. */
const outcomeKey = (glyph: Glyph, a?: Assessment) =>
  [glyph.status, glyph.status === "changed" ? glyph.towards.split("|")[0] : "", a?.applicability.status ?? "", a?.contextual?.status ?? ""].join("|");

/** The same similarity the page used: MiniLM neighbours, or the labelled wording fallback. */
async function similarity(request: APIRequestContext, caseId: string): Promise<{ basis: string; neighbours: Neighbours }> {
  const result = (await (await request.get(`${API}/cases/${caseId}/context-neighbours`)).json()) as { basis: string | null; neighbours?: Record<string, Array<[string, number]>> };
  if (result.basis && result.neighbours) return { basis: "minilm", neighbours: new Map(Object.entries(result.neighbours)) };
  const data = (await (await request.get(`${API}/cases/${caseId}`)).json()) as { occurrences: Array<{ id: string; surface: string; context: { left?: string; right?: string }; cell?: { rows: string[][]; target_row_offset: number } | null }> };
  // The wording fallback reads the same text View 4 does (governance/medium.ts contextParts): a cell's row, or the words around a mention.
  const text = (o: (typeof data.occurrences)[number]) => (o.cell ? o.cell.rows[o.cell.target_row_offset].join(" ") : `${o.context.left ?? ""} ${o.surface} ${o.context.right ?? ""}`);
  const distance = (a: string, b: string) => {
    const x = new Set(a.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? []), y = new Set(b.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? []);
    let shared = 0; x.forEach((t) => { if (y.has(t)) shared += 1; });
    return x.size + y.size ? 1 - shared / (x.size + y.size - shared) : 1;
  };
  return { basis: "wording", neighbours: wordingNeighbours(new Map(data.occurrences.map((o) => [o.id, text(o)])), distance) };
}

/** Seeded picks for the random baseline (mulberry32). */
function seeded(seed: number) {
  return () => { seed |= 0; seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}

test("real cases: every suggestion is grounded in the backend's outcomes and similarity, opens its glyph, and is reproducible; with a small diagnostic", async ({ page, request }) => {
  test.setTimeout(420_000);
  const report: Record<string, unknown> = {};
  for (const item of CASES) {
    const assessments = await open(page, request, item);
    const view4 = page.getByTestId("repair-scope-region");
    await expect(view4.getByTestId("view4-state")).toHaveText(/Proposed repairs · authorized interpretation/);
    const glyphs = new Map((await glyphsOf(view4)).map((g) => [g.caseId, g]));
    const markers = await markersOf(view4);
    const control = view4.getByTestId("review-suggestions");
    if (!markers.length) { await expect(control).toHaveCount(0); report[item.id] = { suggestions: [] }; continue; }
    await expect(control).toHaveAttribute("data-count", String(markers.length));
    expect(markers.length).toBeLessThanOrEqual(3);
    const { basis, neighbours } = await similarity(request, item.id);
    expect(await control.getAttribute("title")).toContain(basis === "minilm" ? "MiniLM context similarity" : "shared wording");
    const confirmed = new Set((item.spec.examples ?? []).filter((e) => e.judgment !== "unsure").map((e) => e.occurrence_id));
    const near = (a: string, b: string, n: number) => (neighbours.get(a) ?? []).slice(0, n).some(([id]) => id === b);
    for (const marker of markers) {
      const glyph = glyphs.get(marker.caseId);
      expect(glyph, `marker ${marker.index} sits on a glyph`).toBeTruthy();
      expect(confirmed.has(occurrenceOf(marker.caseId)), "a confirmed example is never suggested").toBe(false);
      if (marker.kind === "contrast") {
        const partner = glyphs.get(marker.partner!)!;
        expect(partner, "the partner is a glyph").toBeTruthy();
        const [a, b] = [occurrenceOf(marker.caseId), occurrenceOf(marker.partner!)];
        expect(outcomeKey(glyph!, assessments.get(a)), `${a} and ${b} have different computed outcomes`).not.toBe(outcomeKey(partner, assessments.get(b)));
        expect(near(a, b, 5) || near(b, a, 5), `${a} and ${b} are similarity neighbours (${basis})`).toBe(true);
        expect(marker.title).toContain("Similar context, different outcome");
      }
      if (marker.kind === "diversity") expect(markers.filter((m) => m !== marker).map((m) => glyphs.get(m.caseId)!.group)).not.toContain(glyph!.group);
    }
    // The first marker opens its occurrence; a contrast shows its partner, linked, while it is selected.
    const first = markers[0];
    await view4.getByTestId(`review-marker-${first.index}`).dispatchEvent("click");
    await expect(view4.getByTestId("occurrence-card")).toHaveAttribute("data-occurrence", occurrenceOf(first.caseId));
    if (first.kind === "contrast") await expect(view4.getByTestId("review-contrast")).toHaveAttribute("data-partner", first.partner!);
    await page.screenshot({ path: `${ROOT}screenshots/review-${item.id}.png` });
    // Reproducible: the same snapshot, reloaded, gives the same suggestions.
    await page.reload();
    await expect(view4.getByTestId("view4-state")).toHaveText(/Proposed repairs · authorized interpretation/, { timeout: 20_000 });
    expect((await markersOf(view4)).map((m) => [m.caseId, m.kind, m.partner])).toEqual(markers.map((m) => [m.caseId, m.kind, m.partner]));

    // Diagnostic (not accuracy): the selection against random and priority-order picks of the proposed repairs.
    const input: ReviewInput = { neighbours, confirmed: [...confirmed], occurrences: [...glyphs.values()].map((g) => ({ id: occurrenceOf(g.caseId), group: g.group,
      repair: g.status === "changed", outcome: outcomeKey(g, assessments.get(occurrenceOf(g.caseId))) })) };
    const repairs = input.occurrences.filter((o) => o.repair && !confirmed.has(o.id)).map((o) => o.id).sort();
    const ours = reviewDiagnostics(markers.map((m) => occurrenceOf(m.caseId)), input);
    const priority = reviewDiagnostics(repairs.slice(0, markers.length), input);
    const randoms = Array.from({ length: 50 }, (_, seed) => { const next = seeded(seed + 1); const pool = [...repairs]; const pick: string[] = [];
      while (pick.length < markers.length && pool.length) pick.push(pool.splice(Math.floor(next() * pool.length), 1)[0]);
      return reviewDiagnostics(pick, input); });
    const mean = (key: "groups" | "nearDuplicatePairs" | "contrasts") => Math.round((randoms.reduce((sum, d) => sum + d[key], 0) / randoms.length) * 100) / 100;
    report[item.id] = { basis, population: input.occurrences.length, repairs: repairs.length, groups: new Set(input.occurrences.map((o) => o.group)).size,
      suggestions: markers.map((m) => ({ occurrence: occurrenceOf(m.caseId), kind: m.kind, partner: m.partner ? occurrenceOf(m.partner) : null, reason: m.title.replace(/^\d+\. /, "").replace(/ · .*$/, "") })),
      diagnostic: { selected: ours, priority_order: priority, random_mean_of_50: { groups: mean("groups"), nearDuplicatePairs: mean("nearDuplicatePairs"), contrasts: mean("contrasts") } } };
    // Retract before the next case (the shared backend expects no live convention).
    const conventions = (await (await request.get(`${API}/cases/${item.id}/conventions`)).json()) as Array<{ id: string; version: number; status: string }>;
    for (const convention of conventions.filter((c) => c.status !== "retracted"))
      await request.post(`${API}/conventions/${convention.id}/retract`, { data: { expected_version: convention.version, reason: "e2e: next case" } });
  }
  writeFileSync(`${ROOT}review-suggestions-diagnostic.json`, `${JSON.stringify(report, null, 1)}\n`);
  test.info().annotations.push({ type: "diagnostic", description: JSON.stringify(report) });
});

type Full = { occurrence_id: string; eligibility: { status: string }; applicability: { status: string }; proposal: { id?: string | null } | null };
type Compiled = { id: string; assessments: Full[]; plan: { outcomes: Array<{ occurrence_id: string; status: string }> } };
/** Per occurrence, what a refinement can change: eligibility, applicability, proposal and planner outcome. */
const state = (c: Compiled) => {
  const status = new Map(c.plan.outcomes.map((o) => [o.occurrence_id, o.status]));
  return new Map(c.assessments.map((a) => [a.occurrence_id, `${a.eligibility.status}|${a.applicability.status}|${a.proposal?.id ?? ""}|${status.get(a.occurrence_id) ?? ""}`]));
};
/** The occurrences the shown B changes (the field's marks from the backend's exact diffs; a challenged mark counts if it changes). */
const shownChanges = (view4: Locator) => view4.locator("[data-testid^='overlay-role-']").evaluateAll((nodes) => nodes
  .filter((n) => n.getAttribute("data-role") !== "challenged" || n.getAttribute("data-tier")).map((n) => n.getAttribute("data-testid")!.replace("overlay-role-reference-plan:", "")).sort());

test("Reddit “people”: a review pin → challenge the repair → P3 → compare the exact exception with the reusable refinement → authorize in View 3; exact ids, no annotation written", async ({ page, request }) => {
  test.setTimeout(300_000);
  const item = CASES[0];
  await open(page, request, item);
  const view4 = page.getByTestId("repair-scope-region");
  await expect(view4.getByTestId("view4-state")).toHaveText(/Proposed repairs · authorized interpretation/);
  const conventionId = ((await (await request.get(`${API}/cases/${item.id}/conventions`)).json()) as Array<{ id: string; status: string }>).find((c) => c.status === "authorized")!.id;
  const interpretationId = ((await (await request.get(`${API}/conventions/${conventionId}/interpretations`)).json()) as Array<{ id: string }>)[0].id;
  const compiledBefore = (await (await request.get(`${API}/interpretations/${interpretationId}/compilation`)).json()) as Compiled;
  const annotations = async () => JSON.stringify(((await (await request.post(`${API}/cases/${item.id}/region`)).json()) as { cases: Array<{ annotation_id: string; current_predicted_entity: unknown }> })
    .cases.map((c) => [c.annotation_id, c.current_predicted_entity]).sort());
  const annotationsBefore = await annotations();
  type Recorded = { id: string; occurrence_ids: string[]; status: string };
  const recorded = async () => (await (await request.get(`${API}/cases/${item.id}/challenges`)).json()) as Recorded[];
  const earlier = new Set((await recorded()).map((c) => c.id)); // other specs on this backend may have challenged before

  // 1. The suggestion: the first pin is an actionable one (a proposed repair); it opens the ordinary drawer.
  const markers = await markersOf(view4);
  const glyphs = new Map((await glyphsOf(view4)).map((g) => [g.caseId, g]));
  expect(glyphs.get(markers[0].caseId)?.status, "the first suggestion is a proposed repair").toBe("changed");
  const target = occurrenceOf(markers[0].caseId);
  await view4.getByTestId(`review-marker-${markers[0].index}`).dispatchEvent("click");
  const drawer = view4.getByTestId("challenge-drawer");
  await expect(drawer.getByTestId("occurrence-card")).toHaveAttribute("data-occurrence", target);
  expect((await recorded()).filter((c) => !earlier.has(c.id))).toHaveLength(0); // a suggestion records nothing

  // 2. The counterexample: the ordinary explicit challenge with the reviewer's reason, recorded once.
  await drawer.getByTestId("challenge-feedback").fill("“people” here is a population bounded by a place, not people in general");
  await drawer.getByTestId("challenge-this-repair").click();
  const flow = view4.getByTestId("challenge-flow");
  await expect.poll(async () => (await recorded()).filter((c) => !earlier.has(c.id)).map((c) => c.occurrence_ids)).toEqual([[target]]);

  // 3. P3, asked on the recorded challenge (replayed: recorded once from the live model with REFERENCE_CONTEXTUAL_RECORD=true).
  await expect(flow.getByTestId("p3-pending")).toHaveCount(0, { timeout: 120_000 });
  // Wait for P3's answer to render (a reusable rule or "no general rule") before reading which one it is.
  await expect(flow.getByTestId("rule-condition").or(flow.getByTestId("no-general-rule")).first()).toBeVisible({ timeout: 60_000 });
  const reusable = (await flow.getByTestId("rule-condition").count()) > 0 && (await flow.getByTestId("rule-condition").textContent())!.includes("AI-revised reading");
  if (!reusable) await expect(flow.getByTestId("no-general-rule")).toHaveAttribute("data-ai", "true"); // no_generalization: the exception only
  // 4. A: the exact exception (B1): exactly the challenged occurrence changes.
  await flow.getByTestId("preview-exception").click();
  await expect(view4.getByTestId("refinement-history-item")).toHaveCount(1, { timeout: 60_000 });
  await expect(flow.getByTestId("refinement-preview")).toHaveAttribute("data-complete", "true");
  const exceptionIds = await shownChanges(view4);
  expect(exceptionIds).toEqual([target]);
  await page.screenshot({ path: `${ROOT}screenshots/review-p3-exception.png` });
  let chosen = exceptionIds;
  if (reusable) {
    // B: P3's reusable refinement (B2), checked against the accepted examples; its exact reach on the field.
    await expect(flow.getByTestId("refinement-constraints")).toBeVisible();
    await flow.getByTestId("preview-rule").click();
    await expect(view4.getByTestId("refinement-history-item")).toHaveCount(2, { timeout: 120_000 });
    await expect(flow.getByTestId("refinement-preview")).toHaveAttribute("data-complete", "true");
    const ruleIds = await shownChanges(view4);
    expect(ruleIds).toContain(target);
    expect(Number(await flow.getByTestId("ripple-total").textContent())).toBe(ruleIds.length);
    await page.screenshot({ path: `${ROOT}screenshots/review-p3-refinement.png` });
    // Compare through the history: B1 shows the exception's marks again, B2 the refinement's.
    await view4.getByTestId("refinement-history-item").first().click();
    await expect.poll(() => shownChanges(view4)).toEqual(exceptionIds);
    await view4.getByTestId("refinement-history-item").nth(1).click();
    await expect.poll(() => shownChanges(view4)).toEqual(ruleIds);
    chosen = ruleIds;
    test.info().annotations.push({ type: "P3 refinement reach", description: JSON.stringify({ target, exception: exceptionIds, refinement: ruleIds }) });
  }
  expect(await annotations()).toBe(annotationsBefore); // previewing wrote no annotation

  // 5. The selected version goes to View 3, where only an explicit, reasoned authorization makes it active.
  await view4.getByTestId("review-refinement").click();
  const review = page.getByTestId("refinement-review");
  await expect(review).toBeVisible();
  if (await review.getByTestId("acknowledge-beyond").count()) await review.getByTestId("acknowledge-beyond").check();
  await review.getByTestId("authorization-reason").fill("e2e: a counterexample from a review suggestion");
  await review.getByTestId("authorize-refinement").click();
  await expect(review).toHaveCount(0, { timeout: 60_000 });
  // The recompiled proposal changes exactly the previewed occurrences; the challenge is authorized; no annotation is written.
  await expect.poll(async () => ((await (await request.get(`${API}/interpretations/${interpretationId}/compilation`)).json()) as Compiled).id, { timeout: 30_000 }).not.toBe(compiledBefore.id);
  const compiledAfter = (await (await request.get(`${API}/interpretations/${interpretationId}/compilation`)).json()) as Compiled;
  const [a, b] = [state(compiledBefore), state(compiledAfter)];
  expect([...a.keys()].filter((id) => a.get(id) !== b.get(id)).sort()).toEqual(chosen);
  expect((await recorded()).filter((c) => !earlier.has(c.id)).map((c) => c.status)).toEqual(["authorized"]);
  expect(await annotations()).toBe(annotationsBefore);
  await page.screenshot({ path: `${ROOT}screenshots/review-p3-authorized.png` });
});
