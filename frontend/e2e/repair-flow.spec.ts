import { readFileSync } from "node:fs";
import { expect, test, type APIRequestContext, type Locator, type Page } from "@playwright/test";
import { lockSharedCases, unlockSharedCases } from "./sharedCases";

/**
 * View 4's context-to-entity repair flow in a real browser, on genuine cases replayed by the test-mode backend:
 * Reddit "people" (recorded contextual answers), Reddit "money" (with its counterexample refinement), AIDA "England"
 * and BioDivTab "Actinobacteria". Every ribbon is checked against the backend's compiled assessments occurrence by
 * occurrence, in A and in B; a ribbon highlights exactly its glyphs, in both layouts; empty space clears.
 * Screenshots go to docs/reference-planner/screenshots/flow-*.png.
 */

const API = "/api/reference-plans";
const SHOTS = new URL("../../docs/reference-planner/screenshots/", import.meta.url).pathname;
const shot = (name: string) => `${SHOTS}flow-${name}.png`;
const fixture = (path: string) => JSON.parse(readFileSync(new URL(`../../backend/tests/fixtures/${path}`, import.meta.url), "utf-8"));
const CASES = ["reddit-el-people", "reddit-el-money", "england", "biodivtab-actinobacteria"];

type Assessment = { occurrence_id: string; eligibility: { status: string }; current: { kind: string; id?: string | null }; proposal: { kind: string; id?: string | null } | null };
type Outcome = { occurrence_id: string; status: string; current: { kind: string; id?: string | null }; proposed: { kind: string; id?: string | null } | null };
type Plans = { A: Map<string, Outcome>; B: Map<string, Outcome> };
const key = (label: { kind: string; id?: string | null } | null) => (label ? (label.kind === "entity" ? `entity:${label.id}` : `${label.kind}:`) : "");
const caseOf = (occurrenceId: string) => `reference-plan:${occurrenceId}`;

// eslint-disable-next-line no-empty-pattern -- no fixture is needed, only testInfo
test.beforeEach(async ({}, testInfo) => lockSharedCases(testInfo));
test.afterEach(async ({ request }) => {
  try {
    for (const caseId of CASES) {
      const conventions = (await (await request.get(`${API}/cases/${caseId}/conventions`)).json()) as Array<{ id: string; version: number; status: string }>;
      for (const convention of conventions.filter((item) => item.status !== "retracted"))
        await request.post(`${API}/conventions/${convention.id}/retract`, { data: { expected_version: convention.version, reason: "e2e cleanup" } });
    }
  } finally {
    await unlockSharedCases();
  }
});

async function open(page: Page, request: APIRequestContext, caseId: string, dataset: string, spec: { convention: unknown; interpretation: unknown; examples?: unknown[] }) {
  const made = await request.post(`${API}/cases/${caseId}/convention-drafts/authorize`, {
    data: { convention: spec.convention, body: spec.interpretation, examples: spec.examples ?? [], reason: "e2e: the reviewer's convention" } });
  expect(made.status()).toBe(201);
  const { convention } = (await made.json()) as { convention: { id: string } };
  await page.goto(`/?dataset=${dataset}&plan=${caseId}`);
  const panel = page.getByTestId(`interpretation-${convention.id}`);
  await panel.getByTestId("approve-interpretation").click();
  await expect(panel.getByTestId("interpretation-live")).toBeVisible({ timeout: 20_000 });
  const [interpretation] = (await (await request.get(`${API}/conventions/${convention.id}/interpretations`)).json()) as Array<{ id: string }>;
  const compiled = (await (await request.get(`${API}/interpretations/${interpretation.id}/compilation`)).json()) as { assessments: Assessment[]; plan: { outcomes: Outcome[] } };
  // The planner's own outcomes: A is the saved plan (current annotations and any saved decisions), B the compiled plan.
  const saved = (await (await request.get(`${API}/cases/${caseId}/plan`)).json()) as { outcomes: Outcome[] };
  const plans: Plans = { A: new Map(saved.outcomes.map((o) => [o.occurrence_id, o])), B: new Map(compiled.plan.outcomes.map((o) => [o.occurrence_id, o])) };
  return Object.assign(compiled.assessments, { plans });
}
/** Where an occurrence goes under a plan, as the radial field and the flow group it. */
const destination = (o: Outcome) => (o.status === "changed" ? `target:${key(o.proposed)}` : o.status === "retained" || o.status === "blocked" ? `target:${key(o.current)}` : `status:${o.status}`);
const resulting = (o: Outcome) => (o.status === "changed" ? key(o.proposed) : key(o.current));

/** The rendered flow's last segment (into the resulting entity): per occurrence, its ribbon's target and whether it is an entity change. */
const ribbons = (flow: Locator, column = "last") => flow.locator(column === "last" ? "[data-testid='flow-ribbon'][data-last='true']" : `[data-testid='flow-ribbon'][data-column='${column}']`).evaluateAll((nodes) => nodes.map((n) => ({
  target: n.getAttribute("data-target")!, source: n.getAttribute("data-source")!, changed: n.getAttribute("data-changed") === "true",
  ids: n.getAttribute("data-ids")!.split("|"), count: Number(n.getAttribute("data-count")) })));
/** A point on a ribbon's own left end (ribbons cross, so its bounding-box centre can lie on another one). */
async function endOf(ribbon: Locator) {
  // The path starts at (x0, sy0) and closes at (x0, sy1).
  const numbers = ((await ribbon.getAttribute("d"))!.match(/-?\d+(?:\.\d+)?/g) ?? []).map(Number);
  const [x0, sy0, sy1] = [numbers[0], numbers[1], numbers[numbers.length - 1]];
  const box = await ribbon.evaluate((node) => { const r = node.ownerSVGElement!.getBoundingClientRect(); return { x: r.x, y: r.y }; });
  return { x: box.x + x0 + 3, y: box.y + (sy0 + sy1) / 2 };
}
/** What the compiled plan does with an occurrence, as the flow's outcome column names it. */
const outcomeKey = (o: Outcome, a: Assessment) => {
  if (o.status !== "retained") return `outcome:${o.status}`;
  const status = a.eligibility.status;
  return status === "no_change" ? "outcome:already" : status === "not_eligible" || status === "needs_review" ? "outcome:held" : status === "not_applicable" ? "outcome:outside" : "?";
};

/** Exact accounting of the shown flow against the backend: each occurrence once, to its planner destination. */
async function checkFlow(page: Page, assessments: Assessment[] & { plans: Plans }, side: "A" | "B") {
  const flow = page.getByTestId("repair-scope-region").getByTestId("repair-flow");
  await page.waitForTimeout(600);
  // Fits its panel: every node lies inside the flow's own box, at exactly its intended geometry (no transition left halfway).
  expect(await flow.locator("[data-flow-key]").evaluateAll((nodes) => nodes.filter((n) => n.getAttribute("d") !== n.getAttribute("data-d")).length)).toBe(0);
  const fit = await flow.evaluate((root) => { const box = root.querySelector("svg")!.getBoundingClientRect();
    const out = [...root.querySelectorAll("[data-testid^='flow-node-']")].map((n) => { const r = n.getBoundingClientRect(); return { key: n.getAttribute("data-key"), top: Math.round(r.top - box.top), bottom: Math.round(r.bottom - box.top), d: n.getAttribute("d") }; })
      .filter((r) => r.top < -1 || r.bottom > box.height + 1);
    return { height: Math.round(box.height), out };
  });
  expect(fit.out, JSON.stringify(fit)).toEqual([]);
  const shown = await ribbons(flow);
  const at = new Map(shown.flatMap((r) => r.ids.map((id) => [id, r] as const)));
  expect(shown.reduce((sum, r) => sum + r.count, 0)).toBe(assessments.length);
  expect(at.size).toBe(assessments.length);
  const { plans } = assessments;
  for (const a of assessments) {
    const ribbon = at.get(caseOf(a.occurrence_id))!;
    const outcome = plans[side].get(a.occurrence_id)!;
    // A folded "other entities" node keeps every occurrence; otherwise the target is the planner's exact destination.
    if (ribbon.target !== "__other_targets__") expect(ribbon.target, a.occurrence_id).toBe(destination(outcome));
    // An entity change is exactly an occurrence whose resulting annotation differs between A and B.
    expect(ribbon.changed, a.occurrence_id).toBe(resulting(plans.A.get(a.occurrence_id)!) !== resulting(plans.B.get(a.occurrence_id)!));
  }
  const nodes = (s: string) => flow.getByTestId(`flow-node-${s}`).evaluateAll((list) => list.reduce((sum, n) => sum + Number(n.getAttribute("data-count")), 0));
  expect([await nodes("source"), await nodes("target")]).toEqual([assessments.length, assessments.length]);
  // Four columns; every segment holds every occurrence once.
  await expect(flow).toHaveAttribute("data-columns", "4");
  for (const column of ["0", "1", "2"]) {
    const segment = await ribbons(flow, column);
    expect(new Set(segment.flatMap((r) => r.ids)).size, `segment ${column}`).toBe(assessments.length);
    expect(segment.reduce((sum, r) => sum + r.count, 0)).toBe(assessments.length);
  }
  // The outcome column under B is the compiled plan's, with the assessment's reason for every kept occurrence.
  if (side === "B") {
    const into = new Map((await ribbons(flow, "1")).flatMap((r) => r.ids.map((id) => [id, r.target] as const)));
    for (const a of assessments) expect(into.get(caseOf(a.occurrence_id)), a.occurrence_id).toBe(outcomeKey(plans.B.get(a.occurrence_id)!, a));
  }
  return shown;
}

/** A ribbon's click highlights exactly its glyphs, in Context and in Proposed entity; empty flow space clears. */
async function checkHighlight(page: Page, ribbon: { ids: string[]; target: string; source: string; changed: boolean }) {
  const view4 = page.getByTestId("repair-scope-region");
  const flow = view4.getByTestId("repair-flow");
  const emphasised = () => view4.getByTestId("consequence-overlay").evaluate((root) =>
    [...root.querySelectorAll("[data-testid^='overlay-case-'][data-emphasised='true']")].map((g) => g.getAttribute("data-case-id")).sort());
  const at = await endOf(flow.locator(`[data-testid='flow-ribbon'][data-last='true'][data-source='${ribbon.source}'][data-target='${ribbon.target}'][data-changed='${ribbon.changed}']`));
  await page.mouse.click(at.x, at.y);
  // The highlighted occurrences are traced through every column, by exact count.
  const traced = await flow.getByTestId("flow-trace").evaluateAll((nodes) => nodes.map((n) => [n.getAttribute("data-column"), Number(n.getAttribute("data-count"))] as const));
  for (const column of ["0", "1", "2"]) expect(traced.filter(([c]) => c === column).reduce((sum, [, n]) => sum + n, 0)).toBe(ribbon.ids.length);
  await page.screenshot({ path: shot("people-traced") });
  expect(await emphasised()).toEqual([...ribbon.ids].sort());
  await view4.getByTestId("overlay-layout-entity").click();
  await page.waitForTimeout(800);
  expect(await emphasised()).toEqual([...ribbon.ids].sort());
  await view4.getByTestId("overlay-layout-context").click();
  await page.waitForTimeout(500);
  expect(await emphasised()).toEqual([...ribbon.ids].sort());
  await flow.getByTestId("flow-background").click({ position: { x: 3, y: 3 } });
  expect(await emphasised()).toEqual([]);
}

test("Reddit “people”: the flow accounts for every occurrence in A and B; ribbons highlight exactly; tooltip is visual", async ({ page, request }) => {
  test.setTimeout(180_000);
  // Before any convention: two columns (context → current entity), and no status strip under View 4.
  await page.goto("/?dataset=reddit-el&plan=reddit-el-people");
  const view4 = page.getByTestId("repair-scope-region");
  await expect(view4.getByTestId("repair-flow")).toHaveAttribute("data-columns", "2");
  await expect(page.getByTestId("plan-impact")).toHaveAttribute("data-state", "exploring");
  expect(await page.getByTestId("plan-impact").evaluate((node) => node.getBoundingClientRect().height)).toBeLessThanOrEqual(1);
  await page.waitForTimeout(600);
  expect(await view4.getByTestId("repair-flow").locator("[data-flow-key]").evaluateAll((nodes) => nodes.filter((n) => n.getAttribute("d") !== n.getAttribute("data-d")).length)).toBe(0);
  await page.screenshot({ path: shot("people-exploring") });
  const assessments = await open(page, request, "reddit-el-people", "reddit-el", fixture("conventions/contextual/reddit-el-people-walkthrough.json"));
  // No strip under View 4 once something is proposed either.
  await expect(page.getByTestId("plan-impact")).toHaveAttribute("data-state", "compiled");
  expect(await page.getByTestId("plan-impact").evaluate((node) => node.getBoundingClientRect().height)).toBeLessThanOrEqual(1);
  const shownB = await checkFlow(page, assessments, "B");
  expect(shownB.filter((r) => r.changed).reduce((sum, r) => sum + r.count, 0)).toBe(17);
  // Eight subreddits: the two smallest fold into one explicitly labelled node that keeps every occurrence.
  const folded = view4.locator("[data-testid='flow-node-source'][data-key='__other_sources__']");
  await expect(folded).toHaveAttribute("data-folds", "2");
  await page.screenshot({ path: shot("people-B") });
  // Hover: source → target and the count, nothing else.
  const changed = shownB.find((r) => r.changed)!;
  const ribbon = view4.locator(`[data-testid='flow-ribbon'][data-last='true'][data-source='${changed.source}'][data-target='${changed.target}'][data-changed='true']`);
  const point = await endOf(ribbon);
  await page.mouse.move(point.x, point.y);
  const tooltip = view4.getByTestId("flow-tooltip");
  await expect(tooltip).toContainText(String(changed.count));
  await expect(tooltip).toContainText("A ≠ B");
  await view4.screenshot({ path: shot("people-tooltip") });
  await checkHighlight(page, changed);
  // A: the same occurrences flow to their current entity; the transition re-flows the same keyed ribbons.
  await view4.getByTestId("overlay-show-A").click();
  await page.waitForTimeout(120);
  await view4.screenshot({ path: shot("people-transition") });
  await checkFlow(page, assessments, "A");
  await page.screenshot({ path: shot("people-A") });
});

test("Reddit “money”: a counterexample refinement redistributes exactly the withdrawn repairs; scope-only is a note", async ({ page, request }) => {
  test.setTimeout(180_000);
  const assessments = await open(page, request, "reddit-el-money", "reddit-el", fixture("conventions/reddit-el-money.json"));
  await checkFlow(page, assessments, "B");
  const view4 = page.getByTestId("repair-scope-region");
  const occurrences = ((await (await request.get(`${API}/cases/reddit-el-money`)).json()) as { occurrences: Array<{ id: string; features: Record<string, string> }> }).occurrences;
  // Two r/Economics repairs from different threads: the context they share is the subreddit (metadata), so the
  // backend suggests "subreddit is Economics" among the general rules.
  const featuresOf = (id: string) => occurrences.find((o) => o.id === id)!.features;
  const economics = assessments.filter((a) => a.eligibility.status === "eligible" && featuresOf(a.occurrence_id).subreddit === "Economics");
  const pair = [economics[0], economics.find((a) => featuresOf(a.occurrence_id).thread !== featuresOf(economics[0].occurrence_id).thread)!];
  expect(pair[1]).toBeTruthy();
  await view4.getByTestId(`overlay-case-${caseOf(pair[0].occurrence_id)}`).click({ force: true });
  // The drawer opens and pushes the field: the second glyph is clicked where it settles.
  const drawer = view4.getByTestId("challenge-drawer");
  await expect(drawer).toHaveAttribute("data-open", "true");
  await drawer.evaluate((node) => Promise.all(node.getAnimations({ subtree: true }).map((animation) => animation.finished)));
  await view4.getByTestId(`overlay-case-${caseOf(pair[1].occurrence_id)}`).click({ force: true, modifiers: ["Shift"] });
  await expect(drawer.getByTestId("selection-list")).toBeVisible();
  await view4.getByTestId("challenge-drawer").getByTestId("challenge-this-repair").click();
  const flowPanel = view4.getByTestId("challenge-flow");
  await expect(flowPanel.getByTestId("refinement-option-scope_restriction")).toBeVisible();
  const choice = flowPanel.getByTestId("rule-choice");
  const options = (await choice.count()) ? await choice.locator("option").allTextContents() : [await flowPanel.getByTestId("rule-condition").textContent() ?? ""];
  const label = options.find((text) => text.includes("subreddit"));
  expect(label, `rules offered: ${options.join(" | ")}`).toBeTruthy();
  if (await choice.count()) await choice.selectOption({ label: label! });
  await flowPanel.getByTestId("preview-rule").click();
  await expect(flowPanel.getByTestId("refinement-preview")).toHaveAttribute("data-complete", "true");
  // The redistribution under B: exactly the backend's repair changes are saturated; scope-only changes are a small note.
  const leaves = Number(await view4.getByTestId("boundary-leaves").getAttribute("data-count"));
  expect(leaves).toBe(8); // decision 275: "subreddit is Economics" withdraws 8 US-dollar repairs
  // The flow below the field shows the refinement as B while the drawer holds the challenge.
  const refinementFlow = view4.getByTestId("task-panel").getByTestId("repair-flow");
  await expect(refinementFlow).toHaveAttribute("data-changed", String(leaves));
  const scope = await view4.locator("[data-testid^='boundary-'][data-count]").evaluateAll((nodes) => nodes
    .filter((n) => ["boundary-unscoped", "boundary-status"].includes(n.getAttribute("data-testid")!)).reduce((sum, n) => sum + Number(n.getAttribute("data-count")), 0));
  if (scope) await expect(refinementFlow.getByTestId("flow-scope-note")).toHaveAttribute("data-count", String(scope));
  else await expect(refinementFlow.getByTestId("flow-scope-note")).toHaveCount(0);
  const changedB = (await ribbons(refinementFlow)).filter((r) => r.changed);
  // Withdrawn repairs go back to the current entity (money), not to the US dollar.
  expect(changedB.every((r) => r.target !== "target:entity:Q4917")).toBe(true);
  expect(changedB.reduce((sum, r) => sum + r.count, 0)).toBe(leaves);
  await refinementFlow.scrollIntoViewIfNeeded();
  await page.screenshot({ path: shot("money-refinement-B") });
  await view4.getByTestId("overlay-show-A").click();
  await page.waitForTimeout(600);
  const changedA = (await ribbons(refinementFlow)).filter((r) => r.changed);
  expect(changedA.reduce((sum, r) => sum + r.count, 0)).toBe(leaves);
  expect(changedA.every((r) => r.target === "target:entity:Q4917")).toBe(true); // under A they were US-dollar repairs
  await page.screenshot({ path: shot("money-refinement-A") });
});

test("AIDA “England” and BioDivTab “Actinobacteria”: the same flow on text and on tables, with explicit aggregation", async ({ page, request }) => {
  test.setTimeout(180_000);
  const england = await open(page, request, "england", "aida-stress-tests", fixture("conventions/england.json"));
  const shownEngland = await checkFlow(page, england, "B");
  expect(shownEngland.filter((r) => r.changed).reduce((sum, r) => sum + r.count, 0))
    .toBe(england.filter((a) => resulting(england.plans.A.get(a.occurrence_id)!) !== resulting(england.plans.B.get(a.occurrence_id)!)).length);
  await page.screenshot({ path: shot("england-B") });
  const biodiv = await open(page, request, "biodivtab-actinobacteria", "biodivtab-r3", fixture("conventions/biodivtab-actinobacteria.json"));
  const shownBiodiv = await checkFlow(page, biodiv, "B");
  // The phylum and the class share the name "Actinobacteria": their target labels keep the identifier.
  const names = await page.getByTestId("repair-scope-region").getByTestId("repair-flow").getByTestId("flow-label-target").allTextContents();
  const targets = await page.getByTestId("repair-scope-region").getByTestId("repair-flow").getByTestId("flow-node-target").evaluateAll((n) => n.map((x) => x.getAttribute("data-key")));
  const ids = names.flatMap((name) => /^Actinobacte.*\((Q\d+)\)/.exec(name)?.[1] ?? []);
  expect(ids.sort(), JSON.stringify({ names, targets })).toEqual(targets.map((key) => key!.split(":").pop()).sort());
  expect(shownBiodiv.filter((r) => r.changed).reduce((sum, r) => sum + r.count, 0)).toBe(52);
  const view4 = page.getByTestId("repair-scope-region");
  const folded = view4.locator("[data-testid='flow-node-source'][data-key='__other_sources__']");
  if (await folded.count()) await expect(folded).toHaveAttribute("data-folds", /\d+/);
  await page.screenshot({ path: shot("biodivtab-B") });
});
