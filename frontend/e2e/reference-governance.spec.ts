import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import type { ReferenceDecision } from "../src/types";

/**
 * Reference governance on the two planner cases (AIDA CoNLL dev, recorded labels), opened with
 * `?plan=<case>` against the real test-mode backend; nothing is stubbed. Covers source evidence in
 * View 2 → an authority decision in View 3 → its previewed consequences → a versioned save, undo
 * and retraction, and checks that the entity-correction workflow (Keep / Replace / NIL) is
 * unchanged and separate from the decision ledger.
 */

const decisions = async (request: APIRequestContext, caseId: string) =>
  (await (await request.get(`/api/reference-plans/cases/${caseId}/decisions`)).json()) as ReferenceDecision[];

function trackWrites(page: Page) {
  const writes: string[] = [];
  page.on("request", (item) => {
    const path = new URL(item.url()).pathname;
    if (item.method() === "GET") return;
    if (/\/preview$/.test(path) || path.endsWith("/region") || path.includes("evidence-questions") || path.includes("interaction-events")
      || path.endsWith("/boundary-proposals") || path.endsWith("/consequence-projections")) return;
    writes.push(`${item.method()} ${path}`);
  });
  return writes;
}

async function openAuthorityTab(page: Page) {
  const workbench = page.getByTestId("entity-diagnosis-panel");
  await workbench.getByRole("tab", { name: "Reference authority" }).click();
  return workbench.getByTestId("authority-decision-panel");
}

test("Wall Street: identical text, different targets; preview, save, retract and undo a reference decision", async ({ page, request }) => {
  const writes = trackWrites(page);
  await page.goto("/?plan=wall-street");

  // View 2: the source sentence and every reference's label; CleanCoNLL disagrees with AIDA here.
  const strip = page.getByTestId("reference-evidence");
  await expect(strip.getByTestId("reference-source-sentence")).toContainText("Wall Street");
  await expect(strip.getByTestId("reference-label-aida")).toContainText("New York Stock Exchange (Q13677)");
  await expect(strip.getByTestId("reference-label-cleanconll")).toHaveAttribute("data-disagrees", "true");
  await expect(strip.locator("[data-testid^='reference-occurrence-']")).toHaveCount(10);
  // The table context (existing View 2) is still shown below.
  await expect(page.getByTestId("selected-source-cell")).toContainText("Wall Street");

  // View 3: adopt CleanCoNLL for every "Wall Street" mention. The corpus scope needs a justification.
  const panel = await openAuthorityTab(page);
  await panel.getByRole("radio", { name: "Every “Wall Street”" }).click();
  await panel.getByLabel("Rationale").fill("CleanCoNLL re-annotation governs this surface");
  await expect(panel.getByTestId("decision-form-errors")).toContainText("needs a written justification");
  await expect(panel.getByTestId("save-reference-decision")).toBeDisabled();
  await panel.getByLabel("Justification for applying to every mention").fill("one expert reference for the surface");
  await expect(panel.getByTestId("decision-form-errors")).toHaveCount(0);

  // Preview: two changes, to two different targets, from the same text. Nothing is written.
  await expect(panel.getByTestId("preview-counts-changed")).toHaveAttribute("data-count", "2");
  const changed = panel.locator("[data-testid^='preview-delta-'][data-status='changed']");
  await expect(changed).toHaveCount(2);
  const targets = await changed.getByTestId("preview-delta-target").allTextContents();
  expect(targets.sort()).toEqual(["New York Stock Exchange (Q13677)", "Wall Street (Q11690)"]);
  await expect(strip.locator("[data-testid^='plan-status-'][data-status='changed']")).toHaveCount(2);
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
  await workbench.getByRole("tab", { name: "Entity correction" }).click();
  await expect(workbench.getByText("Working (AIDA)")).toBeVisible();
  const projection = page.waitForResponse((r) => r.url().endsWith("/api/consequence-projections") && r.request().method() === "POST");
  await workbench.getByRole("button", { name: "Keep current" }).click();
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
  await expect(page.getByTestId("reference-evidence").locator("[data-testid^='reference-occurrence-']")).toHaveCount(11);

  const panel = await openAuthorityTab(page);
  await expect(panel.getByTestId("saved-counts-changed")).toHaveAttribute("data-count", "8");
  await panel.getByRole("button", { name: "NIL policy" }).click();
  await panel.getByRole("button", { name: "refined" }).click();
  await panel.getByLabel("Rationale").fill("link what ReFinED links");

  // Scope validation: a context scope needs its text.
  await panel.getByRole("radio", { name: "Context contains…" }).click();
  await expect(panel.getByTestId("decision-form-errors")).toContainText("context text");
  await expect(panel.getByTestId("save-reference-decision")).toBeDisabled();

  // At corpus level the NIL policy contradicts the saved authority exactly where CleanCoNLL keeps NIL.
  await panel.getByRole("radio", { name: "Every “OSCE”" }).click();
  await panel.getByLabel("Justification for applying to every mention").fill("one organisation; one policy");
  await expect(panel.getByTestId("preview-counts-conflicting")).toHaveAttribute("data-count", "3");
  await expect(panel.getByTestId("preview-conflicts")).toContainText("wants");
  await expect(page.getByTestId("reference-evidence").locator("[data-testid^='plan-status-'][data-status='conflicting']")).toHaveCount(3);
  expect(writes).toEqual([]);

  // The entity-correction workflow is the default tab and works as before, without touching the ledger.
  const workbench = page.getByTestId("entity-diagnosis-panel");
  await workbench.getByRole("tab", { name: "Entity correction" }).click();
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
