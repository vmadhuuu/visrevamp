import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { lockSharedCases, unlockSharedCases } from "./sharedCases";
import type { ReferenceDecision } from "../src/types";

/** View 3 B (one-off repair decisions) is collapsed by default: open it before using its panel. */
async function openOneOff(page: Page) {
  const toggle = page.getByTestId("open-repair-decision");
  if ((await toggle.getAttribute("aria-expanded")) === "false") await toggle.click();
}

/**
 * Reference governance on the two planner cases (AIDA CoNLL dev, recorded labels), opened with
 * `?plan=<case>` against the real test-mode backend; nothing is stubbed. Covers source evidence in
 * View 2 → an authority decision in View 3 → its previewed consequences → a versioned save, undo
 * and retraction, and checks that the entity-correction workflow (Keep / Replace / NIL) is
 * unchanged and separate from the decision ledger.
 */

const decisions = async (request: APIRequestContext, caseId: string) =>
  (await (await request.get(`/api/reference-plans/cases/${caseId}/decisions`)).json()) as ReferenceDecision[];

// The England test saves decisions on a case the convention specs compile: it takes the shared-case lock.
// eslint-disable-next-line no-empty-pattern -- no fixture is needed, only testInfo
test.beforeEach(async ({}, testInfo) => { if (testInfo.title.includes("(England)")) await lockSharedCases(testInfo); });
test.afterEach(async () => unlockSharedCases());

function trackWrites(page: Page) {
  const writes: string[] = [];
  page.on("request", (item) => {
    const path = new URL(item.url()).pathname;
    if (item.method() === "GET") return;
    // Read-only POSTs: plan previews and the experimental verification questions (planned counterfactually, never stored).
    if (/\/preview$/.test(path) || path.endsWith("/verification-questions") || path.endsWith("/region") || path.includes("evidence-questions") || path.includes("interaction-events")
      || path.endsWith("/boundary-proposals") || path.endsWith("/consequence-projections")) return;
    writes.push(`${item.method()} ${path}`);
  });
  return writes;
}

async function openAuthorityTab(page: Page) {
  await openOneOff(page);
  return page.getByTestId("entity-diagnosis-panel").getByTestId("authority-decision-panel");
}


test("Wall Street: identical text, different targets; preview, save, retract and undo a reference decision", async ({ page, request }) => {
  const writes = trackWrites(page);
  await page.goto("/?plan=wall-street");

  // View 2: the source sentence and every reference's label; CleanCoNLL disagrees with AIDA here.
  const strip = page.getByTestId("reference-evidence");
  await expect(strip.getByTestId("reference-source-sentence")).toContainText("Wall Street");
  await expect(strip.getByTestId("reference-label-aida")).toContainText("New York Stock Exchange (Q13677)");
  await expect(strip.getByTestId("reference-label-cleanconll")).toHaveAttribute("data-disagrees", "true");
  await expect(strip.getByTestId("view2-tab-tree")).toContainText("10"); // every mention of the item
  // Text sources are read as text: a document reader, not a synthetic table.
  await expect(page.getByTestId("source-diagnosis")).toHaveAttribute("data-source-kind", "text");
  await expect(page.getByTestId("document-reader")).toContainText("Wall Street");
  await expect(page.getByTestId("selected-source-cell")).toHaveCount(0);

  // View 3: AIDA and CleanCoNLL disagree, so one policy question; adopt CleanCoNLL for every "Wall Street" mention.
  // The corpus scope needs a justification.
  const panel = await openAuthorityTab(page);
  await panel.getByTestId("policy-choice-cleanconll").click();
  await panel.getByRole("radio", { name: "Every “Wall Street”" }).click();
  await panel.getByLabel("Rationale").fill("CleanCoNLL re-annotation governs this surface");
  await expect(panel.getByTestId("decision-form-errors")).toContainText("needs a written justification");
  await expect(panel.getByTestId("save-reference-decision")).toBeDisabled();
  await panel.getByLabel("Justification for applying to every mention").fill("one expert reference for the surface");
  await expect(panel.getByTestId("decision-form-errors")).toHaveCount(0);
  await expect(panel.getByTestId("save-reference-decision")).toBeDisabled();
  await panel.getByTestId("preview-reference-decision").click();

  // Preview: two changes, to two different targets, from the same text. Nothing is written.
  await expect(panel.getByTestId("preview-counts-changed")).toHaveAttribute("data-count", "2");
  const changed = panel.locator("[data-testid^='preview-delta-'][data-status='changed']");
  await expect(changed).toHaveCount(2);
  const targets = await changed.getByTestId("preview-delta-target").allTextContents();
  expect(targets.sort()).toEqual(["New York Stock Exchange (Q13677)", "Wall Street (Q11690)"]);
  expect(await decisions(request, "wall-street")).toEqual([]);
  expect(writes).toEqual([]);

  // Save: version 1 in the ledger; the saved plan now has the two changes.
  await panel.getByTestId("save-reference-decision").click();
  const saved = panel.locator("[data-testid^='saved-decision-']");
  await expect(saved).toHaveAttribute("data-version", "1");
  await expect(panel.getByTestId("saved-counts-changed")).toHaveAttribute("data-count", "2");
  const [decision] = await decisions(request, "wall-street");
  expect(decision).toMatchObject({ kind: "select_reference", reference: "cleanconll", version: 1, status: "active" });

  // Version 1 cannot be undone; retracting writes version 2, and undo restores it as version 3.
  await expect(saved.getByRole("button", { name: /^Undo/ })).toBeDisabled();
  await saved.getByRole("button", { name: /^Retract/ }).click();
  await expect(saved).toHaveAttribute("data-status", "retracted");
  await expect(panel.getByTestId("saved-counts-changed")).toHaveAttribute("data-count", "0");
  await saved.getByRole("button", { name: /^Undo/ }).click();
  await expect(saved).toHaveAttribute("data-version", "3");
  await expect(saved).toHaveAttribute("data-status", "active");
  await saved.getByRole("button", { name: "History" }).click();
  await expect(saved.getByTestId(`decision-history-${decision.id}`)).toContainText("v2 · retracted");
  const history = await (await request.get(`/api/reference-plans/decisions/${decision.id}/versions`)).json() as Array<{ action: string }>;
  expect(history.map((item) => item.action)).toEqual(["created", "retracted", "reverted"]);
  expect(writes.every((write) => write.includes("/api/reference-plans/"))).toBe(true);

  // Keep (the working annotation here is an entity) still defines a correction and its preview,
  // and creates no reference decision.
  const workbench = page.getByTestId("entity-diagnosis-panel");
  await workbench.getByTestId("open-entity-correction").click();
  await expect(workbench.getByText("Working (AIDA)")).toBeVisible();
  const projection = page.waitForResponse((r) => r.url().endsWith("/api/consequence-projections") && r.request().method() === "POST");
  await workbench.getByTestId("entity-diagnosis").getByRole("button", { name: "Keep current" }).click();
  expect((await projection).status()).toBe(200);
  await expect(workbench.getByText("Intended: New York Stock Exchange")).toBeAttached();
  expect(await decisions(request, "wall-street")).toHaveLength(1);
});

test("OSCE: a NIL policy that contradicts a saved authority shows conflicts; Keep / Replace / NIL is unchanged", async ({ page, request }) => {
  // A saved CleanCoNLL authority for every OSCE mention (through the API; the UI save is covered above).
  const before = await decisions(request, "osce");
  if (!before.some((item) => item.reference === "cleanconll" && item.status === "active")) {
    const created = await request.post("/api/reference-plans/cases/osce/decisions", { data: {
      kind: "select_reference", reference: "cleanconll", rationale: "CleanCoNLL governs OSCE",
      scope: { kind: "corpus", surface: "OSCE", justification: "one organisation; one policy" } } });
    expect(created.status()).toBe(201);
  }
  const writes = trackWrites(page);
  await page.goto("/?plan=osce");
  await expect(page.getByTestId("reference-evidence").getByTestId("view2-tab-tree")).toContainText("11");

  const panel = await openAuthorityTab(page);
  await expect(panel.getByTestId("saved-counts-changed")).toHaveAttribute("data-count", "8");
  await panel.getByText("Policy & authority").click();
  await panel.getByRole("group", { name: "Decision kind" }).getByRole("button", { name: "NIL policy" }).click();
  await panel.getByRole("button", { name: "refined" }).click();
  await panel.getByLabel("Rationale").fill("link what ReFinED links");

  // Scope validation: a context scope needs its text.
  await panel.getByTestId("scope-more").click();
  await panel.getByRole("radio", { name: "Context contains…" }).click();
  await expect(panel.getByTestId("decision-form-errors")).toContainText("context text");
  await expect(panel.getByTestId("save-reference-decision")).toBeDisabled();

  // At corpus level the NIL policy contradicts the saved authority exactly where CleanCoNLL keeps NIL.
  await panel.getByRole("radio", { name: "Every “OSCE”" }).click();
  await panel.getByLabel("Justification for applying to every mention").fill("one organisation; one policy");
  await panel.getByTestId("preview-reference-decision").click();
  await expect(panel.getByTestId("preview-counts-conflicting")).toHaveAttribute("data-count", "3");
  await expect(panel.getByTestId("preview-conflicts")).toContainText("wants");
  expect(writes).toEqual([]);

  // The entity-correction workflow is the default tab and works as before, without touching the ledger.
  const workbench = page.getByTestId("entity-diagnosis-panel");
  await workbench.getByTestId("open-entity-correction").click();
  await expect(workbench.getByText("Working (AIDA)")).toBeVisible();
  // Replace: the backend proposes a boundary (HarmonyGNN) and projects consequences (Repair Impact).
  const proposal = page.waitForResponse((r) => r.url().endsWith("/api/boundary-proposals") && r.request().method() === "POST");
  let projection = page.waitForResponse((r) => r.url().endsWith("/api/consequence-projections") && r.request().method() === "POST");
  await workbench.getByRole("button", { name: "Use this entity" }).click();
  expect((await proposal).status()).toBe(201);
  expect((await projection).status()).toBe(200);
  await expect(workbench.getByText(/^Intended: Organization for Security and Co-operation in Europe/)).toBeAttached();
  // NIL.
  projection = page.waitForResponse((r) => r.url().endsWith("/api/consequence-projections") && r.request().method() === "POST");
  await workbench.getByRole("button", { name: "No matching entity (NIL)" }).click();
  expect((await projection).status()).toBe(200);
  await expect(workbench.getByText("Intended: NIL")).toBeAttached();
  await expect(page.getByTestId("impact-bar")).toBeVisible();
  expect(writes).toEqual([]);
  expect((await decisions(request, "osce")).length).toBe(Math.max(before.length, 1));
});

test("View 4 consequence overlay: conflicts on stable positions, A/B comparison, preview only (OSCE)", async ({ page, request }) => {
  const before = await decisions(request, "osce");
  if (!before.some((item) => item.reference === "cleanconll" && item.status === "active")) {
    const created = await request.post("/api/reference-plans/cases/osce/decisions", { data: {
      kind: "select_reference", reference: "cleanconll", rationale: "CleanCoNLL governs OSCE",
      scope: { kind: "corpus", surface: "OSCE", justification: "one organisation; one policy" } } });
    expect(created.status()).toBe(201);
  }
  const count = (await decisions(request, "osce")).length;
  const writes = trackWrites(page);
  await page.goto("/?plan=osce");
  const view4 = page.getByTestId("repair-scope-region");
  // Consequences is the default; the HarmonyGNN boundary is a legacy mode.
  await expect(view4).toHaveAttribute("data-view4-mode", "consequences");
  const overlay = view4.getByTestId("consequence-overlay");
  await expect(overlay.locator("[data-testid^='overlay-case-']")).toHaveCount(11);
  await expect(overlay.getByTestId("overlay-count-changed")).toHaveAttribute("data-count", "8");

  // Draft a NIL policy in View 3; View 4 shows its conflicts with the saved authority as candidate B.
  const panel = await openAuthorityTab(page);
  await panel.getByText("Policy & authority").click();
  await panel.getByRole("group", { name: "Decision kind" }).getByRole("button", { name: "NIL policy" }).click();
  await panel.getByRole("button", { name: "refined" }).click();
  await panel.getByLabel("Rationale").fill("link what ReFinED links");
  await panel.getByRole("radio", { name: "Every “OSCE”" }).click();
  await panel.getByLabel("Justification for applying to every mention").fill("one organisation; one policy");
  await panel.getByTestId("preview-reference-decision").click();
  await expect(overlay.getByTestId("overlay-count-conflicting")).toHaveAttribute("data-count", "3");
  const conflicts = overlay.locator("[data-testid^='overlay-case-'][data-status='conflicting']");
  await expect(conflicts).toHaveCount(3);
  await expect(overlay.getByTestId("overlay-diffs")).toContainText("3 occurrences differ between A and B");
  await page.screenshot({ path: "test-results/consequence-overlay-osce.png" });

  // Switching candidates repaints outcomes only: every occurrence keeps its position.
  const positions = async () => overlay.locator("[data-testid^='overlay-case-']").evaluateAll((nodes) => nodes.map((node) => `${node.getAttribute("data-case-id")}@${node.getAttribute("transform")}`).sort());
  const onB = await positions();
  await overlay.getByTestId("overlay-show-A").click();
  await expect(overlay.locator("[data-testid^='overlay-case-'][data-status='conflicting']")).toHaveCount(0);
  expect(await positions()).toEqual(onB);

  // Inspection names the competing decisions.
  await overlay.getByTestId("overlay-show-B").click();
  await conflicts.first().hover();
  await expect(overlay.getByTestId("overlay-card")).toContainText("Conflict:");

  // Nothing was written, and the boundary field is back on switching mode.
  expect(writes).toEqual([]);
  expect((await decisions(request, "osce")).length).toBe(count);
  await view4.getByTestId("view4-mode-boundary").click();
  await expect(view4).toHaveAttribute("data-view4-mode", "boundary");
});

test("Same interface, another problem (England): pattern → context → correct → authorize a context-group scope → consequences → save → undo", async ({ page, request }) => {
  const before = (await decisions(request, "england")).length;
  const writes = trackWrites(page);
  await page.goto("/?plan=england&view4=consequences");

  // View 1: populations and the open population's disagreement patterns; a pattern lights its mentions in View 2.
  const overview = page.getByTestId("governance-overview");
  await expect(overview.locator("[data-testid^='population-']")).toHaveCount(5);
  await overview.getByTestId("opportunity-details").locator("summary").click();
  const patterns = overview.getByTestId("disagreement-pattern");
  await expect(patterns.first()).toBeVisible();
  const mentions = Number(await patterns.first().getAttribute("data-mentions"));
  await patterns.first().getByRole("button").click();
  const strip = page.getByTestId("reference-evidence");

  // View 2's Sources tab marks the pattern's mentions; group them by a label-free feature the data carry; View 4 follows (shared grouping).
  await strip.getByTestId("view2-tab-sources").click();
  await expect(strip.locator("[data-testid='matrix-mention'][data-highlighted]")).toHaveCount(mentions);
  await strip.getByTestId("grouping-select").selectOption("feature:desk");
  const view4 = page.getByTestId("repair-scope-region");
  const groups = await strip.getByTestId("matrix-block").count();
  // View 4 draws one petal per desk, except that tiny desks fold into one "other" petal; every mention is on a petal.
  const petals = view4.locator("[data-testid^='overlay-petal-']");
  await expect.poll(async () => (await petals.evaluateAll((nodes) => nodes.map((node) => Number(node.getAttribute("data-count"))))).reduce((a, b) => a + b, 0)).toBe(37);
  expect(await petals.count()).toBeLessThanOrEqual(groups);
  expect(await petals.count()).toBeGreaterThanOrEqual(2);

  // View 3: an ordinary correction on this mention, then widen it to the mention's context group.
  await openOneOff(page);
  const panel = page.getByTestId("authority-decision-panel");
  // Change entity: an entity card other than the current one and NIL, else one under "Other entity".
  const cards = panel.getByRole("radiogroup", { name: "Entity" }).locator("[data-testid='entity-card']:not([data-current]):not([data-key='nil:'])");
  if (await cards.count()) await cards.first().click();
  else {
    await panel.getByTestId("other-entity").click();
    await panel.getByTestId("candidate-card").first().click();
  }
  await panel.getByLabel("Rationale").fill("this context names a team");
  await panel.getByRole("radio", { name: /^This Desk:/ }).click();
  await panel.getByTestId("preview-reference-decision").click();
  await expect(panel.getByTestId("preview-counts")).toBeVisible();

  // Consequences: the panel and View 4 show the same preview; nothing is written yet.
  const impact = page.getByTestId("plan-impact");
  await expect(impact).toHaveAttribute("data-state", "preview");
  const changed = await impact.getByTestId("plan-impact-count-changed").getAttribute("data-count");
  await expect(view4.getByTestId("overlay-count-changed")).toHaveAttribute("data-count", changed!);
  await page.screenshot({ path: "test-results/governance-england-preview.png" });
  expect(writes).toEqual([]);

  // Save is a versioned ledger write; the panel now shows the saved plan; undo needs a later version.
  await panel.getByTestId("save-reference-decision").click();
  await expect(impact).toHaveAttribute("data-state", "saved");
  await expect(impact.getByTestId("plan-impact-count-changed")).toHaveAttribute("data-count", changed!);
  const saved = panel.locator("[data-testid^='saved-decision-']").last();
  await expect(saved).toHaveAttribute("data-version", "1");
  await saved.getByRole("button", { name: /^Retract/ }).click();
  await expect(impact.getByTestId("plan-impact-count-changed")).toHaveAttribute("data-count", "0");
  await saved.getByRole("button", { name: /^Undo/ }).click();
  await expect(saved).toHaveAttribute("data-version", "3");
  await expect(impact.getByTestId("plan-impact-count-changed")).toHaveAttribute("data-count", changed!);
  expect((await decisions(request, "england")).length).toBe(before + 1);
  expect(writes.every((write) => write.includes("/api/reference-plans/"))).toBe(true);
  await page.screenshot({ path: "test-results/governance-england-saved.png" });
});

test("Dataset first: the menu names real datasets; View 1 lists only the active dataset's opportunities; links keep their dataset", async ({ page }) => {
  // From any screen (here a large table dataset still loading), choose the text dataset.
  await page.goto("/");
  const selector = page.getByTestId("dataset-selector");
  await expect(selector).toBeVisible();
  await selector.click();
  await expect(page.getByRole("option", { name: /Text populations/ })).toHaveCount(0);
  await page.getByTestId("dataset-option-aida-conll-yago").click();
  // It opens on its top-priority opportunity, with the dataset in the URL.
  await expect(page).toHaveURL(/[?&]dataset=aida-conll-yago&plan=[\w-]+/);
  await expect(page.getByTestId("dataset-strip-name")).toHaveText("AIDA CoNLL-YAGO");
  const overview = page.getByTestId("governance-overview");
  await expect(overview.locator("[data-testid^='population-']")).toHaveCount(5);
  await expect(selector).toContainText("AIDA CoNLL-YAGO");
  // An old opportunity link still opens, and gains its dataset.
  await page.goto("/?plan=osce");
  await expect(page.getByTestId("population-osce")).toHaveAttribute("aria-current", "true");
  await expect(page).toHaveURL(/dataset=aida-conll-yago/);
  // Back to a table dataset: unavailable ones are disabled with their reason; an available one opens by name.
  await selector.click();
  const tables = page.locator("[role='option'][data-testid^='dataset-option-']:not([data-value^='text:'])");
  const disabled = tables.and(page.locator("[aria-disabled='true']"));
  for (const option of await disabled.all()) {
    await expect(option).toHaveText(/unavailable/);
    await expect(option).toHaveAttribute("title", /.+/);
  }
  const available = tables.and(page.locator(":not([aria-disabled='true'])"));
  if (await available.count()) {
    const key = await available.first().getAttribute("data-value");
    await available.first().click();
    await expect(page).toHaveURL(new RegExp(`[?&]dataset=${key}$`));
  } else {
    // The throwaway e2e database ingests no table dataset: all are listed, none can be chosen.
    expect(await disabled.count()).toBe(await tables.count());
    await page.keyboard.press("Escape");
  }
});
