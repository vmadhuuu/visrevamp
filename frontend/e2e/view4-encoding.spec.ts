import { mkdirSync, readFileSync } from "node:fs";
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { lockSharedCases, unlockSharedCases } from "./sharedCases";

/**
 * View 4's entity-repair encoding in a real browser, on two real cases replayed by the test-mode backend:
 * Reddit "people" (one proposed entity; recorded contextual answers) and MAmmoTab "Los Angeles" (17 repairs, each to a
 * different season entity; reviewer-authored reading). For each: A (now) and B (proposed) are compared occurrence by
 * occurrence with the backend's compiled assessments; Context positions never move; Proposed-entity petals regroup to
 * the actual proposed targets and the receiving petal is emphasised; selection survives the animation; the occurrence
 * card is compact at laptop size. Screenshots and a recording go to docs/reference-planner/screenshots/.
 */

const API = "/api/reference-plans";
const SHOTS = new URL("../../docs/reference-planner/screenshots/", import.meta.url).pathname;
const shot = (name: string) => `${SHOTS}view4-${name}.png`;
const glyph = (occurrenceId: string) => `overlay-case-reference-plan:${occurrenceId}`;
const fixture = (path: string) => JSON.parse(readFileSync(new URL(`../../backend/tests/fixtures/${path}`, import.meta.url), "utf-8"));

type Assessment = { occurrence_id: string; eligibility: { status: string }; current: { kind: string; id?: string | null; title?: string | null }; proposal: { kind: string; id?: string | null } | null };

// eslint-disable-next-line no-empty-pattern -- no fixture is needed, only testInfo
test.beforeEach(async ({}, testInfo) => lockSharedCases(testInfo));
test.afterEach(async ({ request }) => {
  try {
    for (const caseId of ["reddit-el-people", "mammotab-los-angeles"]) {
      const conventions = (await (await request.get(`${API}/cases/${caseId}/conventions`)).json()) as Array<{ id: string; version: number; status: string }>;
      for (const convention of conventions.filter((item) => item.status !== "retracted"))
        await request.post(`${API}/conventions/${convention.id}/retract`, { data: { expected_version: convention.version, reason: "e2e cleanup" } });
    }
  } finally {
    await unlockSharedCases();
  }
});

/** Authorize the convention (and its examples) as View 3's "Authorize convention" does; the page then approves it. */
async function authorize(request: APIRequestContext, caseId: string, spec: { convention: unknown; interpretation: unknown; examples?: unknown[] }) {
  const made = await request.post(`${API}/cases/${caseId}/convention-drafts/authorize`, {
    data: { convention: spec.convention, body: spec.interpretation, examples: spec.examples ?? [], reason: "e2e: the reviewer's convention" } });
  expect(made.status()).toBe(201);
  return ((await made.json()) as { convention: { id: string } }).convention.id;
}

async function approveInView3(page: Page, conventionId: string) {
  const panel = page.getByTestId(`interpretation-${conventionId}`);
  await panel.getByTestId("approve-interpretation").click();
  await expect(panel.getByTestId("interpretation-live")).toBeVisible({ timeout: 20_000 });
}

async function compiledAssessments(request: APIRequestContext, conventionId: string) {
  const [interpretation] = (await (await request.get(`${API}/conventions/${conventionId}/interpretations`)).json()) as Array<{ id: string }>;
  return ((await (await request.get(`${API}/interpretations/${interpretation.id}/compilation`)).json()) as { assessments: Assessment[] }).assessments;
}

const key = (label: { kind: string; id?: string | null } | null) => (label ? (label.kind === "entity" ? `entity:${label.id}` : `${label.kind}:`) : "");

/** Each occurrence's petal (Proposed entity) and each glyph's transform, read from the rendered field. */
const membership = (page: Page) => page.getByTestId("consequence-overlay").evaluate((root) => {
  const out: Record<string, string> = {};
  for (const petal of root.querySelectorAll("[data-testid^='overlay-petal-']")) {
    const group = petal.getAttribute("data-testid")!.replace("overlay-petal-", "");
    for (const id of (petal.getAttribute("data-case-ids") ?? "").split("|").filter(Boolean)) out[id] = group;
  }
  return out;
});
const transforms = (page: Page) => page.getByTestId("consequence-overlay").evaluate((root) =>
  Object.fromEntries([...root.querySelectorAll("[data-testid^='overlay-case-']")].map((g) => [g.getAttribute("data-case-id"), g.getAttribute("transform")])));

/** A → B in both layouts, checked occurrence by occurrence against the backend. Returns the changed occurrence ids. */
async function checkAB(page: Page, assessments: Assessment[], name: string) {
  const view4 = page.getByTestId("repair-scope-region");
  const changed = assessments.filter((a) => a.eligibility.status === "eligible");
  // Context: A and B on identical positions; only B carries a repair ring, exactly on the eligible occurrences.
  await view4.getByTestId("overlay-layout-context").click();
  await view4.getByTestId("overlay-show-A").click();
  await page.waitForTimeout(800);
  const contextA = await transforms(page);
  await expect(view4.locator("[data-testid^='overlay-towards-']")).toHaveCount(0);
  await page.screenshot({ path: shot(`${name}-context-A`) });
  await view4.getByTestId("overlay-show-B").click();
  await page.waitForTimeout(800);
  expect(await transforms(page)).toEqual(contextA);
  const rings = await view4.locator("[data-testid^='overlay-towards-']").evaluateAll((nodes) => nodes.map((n) => n.getAttribute("data-testid")!.replace("overlay-towards-reference-plan:", "")));
  expect(rings.sort()).toEqual(changed.map((a) => a.occurrence_id).sort());
  await page.screenshot({ path: shot(`${name}-context-B`) });

  // Proposed entity: A groups by the current entity, B by the actual proposed entity; the others keep their group.
  await view4.getByTestId("overlay-layout-entity").click();
  await view4.getByTestId("overlay-show-A").click();
  await page.waitForTimeout(1600);
  const groupsA = await membership(page);
  for (const a of assessments) expect(groupsA[`reference-plan:${a.occurrence_id}`], a.occurrence_id).toBe(`target:${key(a.current)}`);
  await page.screenshot({ path: shot(`${name}-entity-A`) });
  await view4.getByTestId("overlay-show-B").click();
  // While they move, the receiving petals are emphasised, each with exactly its incoming count.
  const arriving = view4.locator("[data-testid^='overlay-arriving-']");
  await expect(arriving.first()).toBeVisible();
  const incoming = await arriving.evaluateAll((nodes) => nodes.map((n) => [n.getAttribute("data-testid")!.replace("overlay-arriving-", ""), Number(n.getAttribute("data-incoming"))] as [string, number]));
  const expected = new Map<string, number>();
  for (const a of changed) expected.set(`target:${key(a.proposal)}`, (expected.get(`target:${key(a.proposal)}`) ?? 0) + 1);
  expect(new Map(incoming)).toEqual(expected);
  await page.screenshot({ path: shot(`${name}-entity-moving`) });
  await page.waitForTimeout(1600);
  const groupsB = await membership(page);
  for (const a of assessments) expect(groupsB[`reference-plan:${a.occurrence_id}`], a.occurrence_id).toBe(`target:${a.eligibility.status === "eligible" ? key(a.proposal) : key(a.current)}`);
  await expect(arriving).toHaveCount(0); // the emphasis is brief
  await page.screenshot({ path: shot(`${name}-entity-B`) });
  return changed.map((a) => a.occurrence_id);
}

test("Reddit “people”: A → B regroups exactly the proposed repairs; positions stable; selection kept; compact card", async ({ page, request }) => {
  test.setTimeout(180_000);
  mkdirSync(SHOTS, { recursive: true });
  const spec = fixture("conventions/contextual/reddit-el-people-walkthrough.json");
  const conventionId = await authorize(request, "reddit-el-people", spec);
  await page.goto("/?dataset=reddit-el&plan=reddit-el-people");
  await approveInView3(page, conventionId);
  const assessments = await compiledAssessments(request, conventionId);
  const changed = await checkAB(page, assessments, "people");
  expect(changed).toHaveLength(17);
  const view4 = page.getByTestId("repair-scope-region");

  // Selection survives the animation: the same glyph stays selected while it moves, and after.
  const selected = "reddit:post:7p0qjq:1";
  await view4.getByTestId("overlay-show-A").click();
  await page.waitForTimeout(900);
  // Dispatched to the glyph itself: in a dense petal a neighbour can overlap its centre.
  await view4.getByTestId(glyph(selected)).dispatchEvent("click");
  await view4.getByTestId("overlay-show-B").click();
  await expect(view4.getByTestId(glyph(selected))).toHaveAttribute("aria-pressed", "true");
  await expect(view4.getByTestId(glyph(selected)).getByTestId("overlay-selected-ring")).toHaveCount(1);
  await page.waitForTimeout(900);
  await expect(view4.getByTestId(glyph(selected))).toHaveAttribute("aria-pressed", "true");
  await expect(view4.locator("[data-testid='overlay-selected-ring']")).toHaveCount(1);

  // The card: mention + status, current → proposed with an arrow, View source; why folded; no source passage.
  const card = view4.getByTestId("occurrence-card");
  await expect(card).toHaveAttribute("data-occurrence", selected);
  await expect(card.getByTestId("occurrence-transition")).toHaveAttribute("data-kind", "change");
  await expect(card.getByTestId("occurrence-current")).toContainText("NIL");
  await expect(card.getByTestId("occurrence-proposed")).toContainText("People");
  await expect(view4.getByTestId("challenge-drawer").getByTestId("challenge-this-repair")).toBeVisible();
  await expect(card.getByTestId("inspect-in-view2")).toHaveText("View source");
  await expect(card.getByTestId("occurrence-details")).not.toHaveAttribute("open", "");
  await expect(card.getByTestId("occurrence-context")).toHaveCount(0); // the source passage is in View 2, not repeated here
  const panelFits = await view4.getByTestId("task-panel").evaluate((node) => node.scrollHeight <= node.clientHeight + 1);
  expect(panelFits).toBe(true); // nothing to scroll at 1440 × 900
  await expect(card).not.toContainText(/Q\d{3,}/); // no QIDs by default
  await view4.screenshot({ path: shot("people-card-change") });

  // An occurrence that already has the target: no arrow, it says it stays.
  const stays = assessments.find((a) => a.eligibility.status === "no_change")!;
  await view4.getByTestId(glyph(stays.occurrence_id)).click({ force: true });
  await expect(card).toHaveAttribute("data-occurrence", stays.occurrence_id);
  await expect(card.getByTestId("occurrence-transition")).toHaveAttribute("data-kind", "stays");
  await expect(card.getByTestId("occurrence-proposed")).toHaveCount(0);
  await view4.screenshot({ path: shot("people-card-stays") });
  // One the contextual reading holds back (uncertain): no change arrow either.
  const held = assessments.find((a) => a.eligibility.status === "not_eligible")!;
  await view4.getByTestId(glyph(held.occurrence_id)).click({ force: true });
  await expect(card.getByTestId("occurrence-transition")).not.toHaveAttribute("data-kind", "change");
  await expect(card.getByTestId("occurrence-status")).toHaveAttribute("data-eligibility", "not_eligible");
  await view4.screenshot({ path: shot("people-card-held") });
});

test("MAmmoTab “Los Angeles”: 17 repairs to 17 different season entities regroup exactly; positions stable", async ({ page, request }) => {
  test.setTimeout(180_000);
  const spec = fixture("conventions/mammotab-los-angeles.json");
  const conventionId = await authorize(request, "mammotab-los-angeles", spec);
  await page.goto("/?dataset=mammotab&plan=mammotab-los-angeles");
  await approveInView3(page, conventionId);
  const assessments = await compiledAssessments(request, conventionId);
  const changed = await checkAB(page, assessments, "los-angeles");
  expect(changed).toHaveLength(17);
  expect(new Set(assessments.filter((a) => a.eligibility.status === "eligible").map((a) => a.proposal?.id)).size).toBe(17);
});
