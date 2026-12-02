import { expect, test, type APIRequestContext, type Locator, type Page } from "@playwright/test";
import type { PlanCase } from "../src/types";

/**
 * Teach by examples end to end on the real test-mode backend: real BioDivTab cells (table) and real
 * AIDA "England" mentions (text). The reviewer marks occurrences, gets the deterministic suggestion,
 * completes WHEN / THEN with the structured controls (no JSON), previews (View 4 shows the what-if;
 * nothing is written), authorizes explicitly, then approves and compiles the interpretation as on
 * every other path. Wikidata answers are the recorded ones (REFERENCE_KG_REPLAY); no agent is called.
 */

const API = "/api/reference-plans";
const CASES = ["biodivtab-actinobacteria"]; // the England test writes nothing

test.afterEach(async ({ request }) => {
  for (const caseId of CASES) {
    const conventions = (await (await request.get(`${API}/cases/${caseId}/conventions`)).json()) as Array<{ id: string; version: number; status: string }>;
    for (const convention of conventions.filter((item) => item.status !== "retracted"))
      await request.post(`${API}/conventions/${convention.id}/retract`, { data: { expected_version: convention.version, reason: "e2e cleanup" } });
  }
});

const planCase = async (request: APIRequestContext, caseId: string) => (await (await request.get(`${API}/cases/${caseId}`)).json()) as PlanCase;
const live = async (request: APIRequestContext, caseId: string) =>
  ((await (await request.get(`${API}/cases/${caseId}/conventions`)).json()) as Array<{ status: string }>).filter((c) => c.status !== "retracted");
const decisions = async (request: APIRequestContext, caseId: string) => (await (await request.get(`${API}/cases/${caseId}/decisions`)).json()) as unknown[];

const row = (builder: Locator, id: string) => builder.locator(`[data-testid='example-row'][data-occurrence='${id}']`);
async function judge(builder: Locator, id: string, judgment: "applies" | "does_not_apply") {
  const item = row(builder, id);
  if (!(await item.count())) await builder.getByLabel("Show").selectOption("all");
  while (!(await row(builder, id).count())) await builder.getByRole("button", { name: /^Show \d+ more/ }).click();
  await row(builder, id).getByTestId(`judge-${judgment}`).click();
  await expect(row(builder, id)).toHaveAttribute("data-judgment", judgment);
}

async function constraint(builder: Locator, index: number, properties: string, from: string) {
  if (index > 0) await builder.getByTestId("add-constraint").click();
  const item = builder.getByTestId(`then-constraint-${index}`);
  await item.getByLabel("Wikidata properties").fill(properties);
  await item.getByLabel("Value from").selectOption(from);
  return item;
}

/** Map one value of the constraint's field to an entity; other values found in scope are removed. */
async function mapOnly(item: Locator, field: string, when: string, id: string, label: string) {
  await item.getByLabel("Value field").selectOption(field);
  await item.getByTestId("fill-map").click();
  const rows = item.getByTestId("map-row");
  for (let i = (await rows.count()) - 1; i >= 0; i--)
    if ((await rows.nth(i).getByLabel("When the field is").inputValue()) !== when) await rows.nth(i).getByLabel("Remove mapping").click();
  await rows.first().getByLabel("Mapped entity id").fill(id);
  await rows.first().getByLabel("Mapped entity label").fill(label);
}

async function previewThenAuthorize(page: Page, request: APIRequestContext, caseId: string, reason: string) {
  const builder = page.getByTestId("example-builder");
  await expect(builder.getByTestId("example-blocked")).toHaveCount(0);
  const before = await live(request, caseId);
  await builder.getByTestId("preview-example-convention").click();
  const preview = builder.getByTestId("example-preview");
  await expect(preview).toHaveAttribute("data-current", "true");
  const eligible = Number(await builder.getByTestId("example-preview-eligible").getAttribute("data-count"));
  // View 4 and the dock show the same what-if, against the saved plan; nothing is written.
  const view4 = page.getByTestId("repair-scope-region");
  await expect(view4.getByTestId("view4-state")).toHaveText("What-if preview · not authorized");
  await expect(page.getByTestId("plan-impact")).toHaveAttribute("data-state", "preview");
  await expect(view4.getByTestId("overlay-count-changed")).toHaveAttribute("data-count", String(eligible));
  await expect(page.getByTestId("plan-impact-count-changed")).toHaveAttribute("data-count", String(eligible));
  expect(await live(request, caseId)).toEqual(before);
  expect(await decisions(request, caseId)).toEqual([]);
  // Adopting is explicit, with a reason (a disclosure after the preview).
  await builder.getByTestId("example-authorize").locator("summary").first().click();
  await expect(builder.getByTestId("authorize-example-convention")).toBeDisabled();
  await builder.getByLabel("Authorization reason").fill(reason);
  await builder.getByTestId("authorize-example-convention").click();
  const taught = page.getByTestId("taught-convention");
  await expect(taught).toBeVisible();
  const conventionId = (await taught.getAttribute("data-convention"))!;
  await expect(view4.getByTestId("view4-state")).not.toHaveText("What-if preview · not authorized"); // the draft what-if is withdrawn
  return { conventionId, eligible };
}

test("BioDivTab cells: mark examples, suggest the column, build THEN with structured controls, preview in View 4, authorize, approve, compile", async ({ page, request }) => {
  const caseId = "biodivtab-actinobacteria";
  const data = await planCase(request, caseId);
  const phylum = data.occurrences.filter((o) => o.features.column_header === "phylum").map((o) => o.id);
  const klass = data.occurrences.filter((o) => o.features.column_header === "class").map((o) => o.id);
  await page.goto(`/?dataset=biodivtab-r3&plan=${caseId}`);
  // Views 1, 2 and 4 on BioDivTab: the population, the cell in its verified source table, every cell on the field.
  await expect(page.getByTestId("governance-overview").locator("[data-testid^='population-']")).toHaveCount(1);
  await expect(page.getByTestId("dataset-strip-name")).toHaveText("BioDivTab");
  await expect(page.getByTestId("source-diagnosis")).toHaveAttribute("data-source-kind", "table");
  await expect(page.getByTestId("source-header-provenance")).toHaveText("Original header · verified");
  await expect(page.getByTestId("consequence-overlay").locator("[data-testid^='overlay-case-']")).toHaveCount(data.occurrences.length);
  await expect(page.getByText("BioDivTab CEA ground truth")).toHaveCount(0); // the gold is withheld
  const builder = page.getByTestId("example-builder"); // View 3 A's default composer
  await builder.getByTestId("optional-examples").locator("summary").first().click(); // examples are optional, folded
  await builder.getByTestId("browse-examples").click();
  // The cell, its header and its table provenance (a collected original or its augmented variant).
  await expect(row(builder, phylum[0])).toContainText("phylum:");
  await expect(row(builder, phylum[0])).toContainText(/table [0-9a-f]{8} · row \d+ · (original|augmented) table/);
  await judge(builder, phylum[0], "applies");
  await judge(builder, phylum[1], "applies");
  await judge(builder, klass[0], "does_not_apply");
  await builder.getByTestId("suggest-scope").click();
  const when = builder.getByTestId("when-0");
  await expect(when.getByLabel("Values")).toHaveValue("phylum");
  await expect(when.getByTestId("condition-scope")).toContainText(`matches ${phylum.length} of ${data.occurrences.length}`);
  await expect(when.getByTestId("condition-scope")).toContainText("keeps 2/2 “applies” · leaves out 1/1 “does not apply”");
  await builder.getByLabel("Annotation intent").fill("In a phylum column, a taxon name links to the phylum with that name");
  await builder.getByLabel("Target description").fill("the phylum with that name");
  await constraint(builder, 0, "P225", "surface_text");
  const rank = await constraint(builder, 1, "P105", "field_map");
  await mapOnly(rank, "feature:column_header", "phylum", "Q38348", "phylum");

  const { conventionId, eligible } = await previewThenAuthorize(page, request, caseId, "the rank comes from the column");
  expect(eligible).toBe(phylum.length);
  await expect(page.getByTestId("annotation-intent").getByTestId(`convention-${conventionId}`)).toBeVisible(); // the adopted convention replaces the composer
  // An ordinary authorized convention whose interpretation is proposed, with the examples as provenance.
  const panel = page.getByTestId(`interpretation-${conventionId}`);
  await expect(panel.getByTestId("interpretation-state")).toHaveAttribute("data-state", "proposed");
  await expect(panel.getByTestId("interpretation-examples")).toContainText("3 marked examples · 2 applies · 1 does not apply");
  await expect(panel.getByTestId("clause-ungrounded")).toHaveCount(0); // every element quotes the authorized text
  await panel.getByTestId("approve-interpretation").click();
  await expect(panel.getByTestId("interpretation-state")).toHaveAttribute("data-state", "approved");
  await expect(panel.getByTestId("interpretation-live")).toContainText(`${eligible} repair`); // approving computes them
  await panel.getByTestId("interpretation-details").locator("summary").first().click();
  await expect(panel.getByTestId("compilation-result")).toContainText(`${eligible} eligible proposals`);
  await expect(page.getByTestId("repair-scope-region").getByTestId("view4-state")).toHaveText(/Proposed repairs · authorized interpretation v\d+/);
  expect(await decisions(request, caseId)).toEqual([]); // a compiled proposal saves no decision
  const [interpretation] = (await (await request.get(`${API}/conventions/${conventionId}/interpretations`)).json()) as Array<{ examples: Array<{ occurrence_id: string; judgment: string; origin: string }> }>;
  expect(interpretation.examples.map((e) => [e.occurrence_id, e.judgment])).toEqual([[phylum[0], "applies"], [phylum[1], "applies"], [klass[0], "does_not_apply"]]);
  expect(JSON.stringify(interpretation)).not.toContain("biodivtab-cea"); // never the gold
});

test("England mentions: the same composer on text; the suggestion separates the report desks; previewing sends only read-only requests", async ({ page, request }) => {
  const caseId = "england";
  const data = await planCase(request, caseId);
  const cricket = data.occurrences.filter((o) => o.features.desk === "CRICKET").map((o) => o.id);
  const soccer = data.occurrences.filter((o) => o.features.desk === "SOCCER").map((o) => o.id);
  // Other specs share this case and this backend: this test authorizes nothing, and checks that the
  // page itself sent no write (database counts could change under it).
  const writes: string[] = [];
  page.on("request", (r) => { if (r.method() !== "GET") writes.push(new URL(r.url()).pathname); });
  await page.goto(`/?dataset=aida-stress-tests&plan=${caseId}`);
  await expect(page.getByTestId("document-reader")).toBeVisible(); // View 2: the source text
  const builder = page.getByTestId("example-builder");
  await builder.getByTestId("optional-examples").locator("summary").first().click(); // examples are optional, folded
  await builder.getByTestId("browse-examples").click();
  await expect(row(builder, cricket[0]).locator("mark")).toHaveText(data.occurrences.find((o) => o.id === cricket[0])!.surface);
  await judge(builder, cricket[0], "applies");
  await judge(builder, cricket[1], "applies");
  await judge(builder, soccer[0], "does_not_apply");
  await builder.getByLabel("Annotation intent").fill("In cricket reports, England is the England national cricket team");
  await builder.getByTestId("suggest-scope").click();
  await expect(builder.getByTestId("when-0").getByLabel("Values")).toHaveValue("CRICKET");
  await builder.getByLabel("Target description").fill("England's national team in the report's sport");
  for (const [id, label] of [["Q86255944", "national cricket team"], ["Q135408445", "men's national association football team"], ["Q58840819", "national rugby union team"]]) {
    await builder.getByTestId("add-type").click();
    await builder.getByTestId("then-type").last().getByLabel("Type id").fill(id);
    await builder.getByTestId("then-type").last().getByLabel("Type label").fill(label);
  }
  const country = await constraint(builder, 0, "P1532", "literal");
  await country.getByLabel("Entity id").fill("Q21");
  await country.getByLabel("Entity label").fill("England");
  const sport = await constraint(builder, 1, "P641", "field_map");
  await mapOnly(sport, "feature:desk", "CRICKET", "Q5375", "cricket");
  await expect(builder.getByTestId("interpretation-summary")).toContainText("desk is one of “CRICKET”");
  await builder.getByTestId("preview-example-convention").click();
  await expect(builder.getByTestId("example-preview")).toHaveAttribute("data-current", "true");
  const eligible = await builder.getByTestId("example-preview-eligible").getAttribute("data-count");
  const view4 = page.getByTestId("repair-scope-region");
  await expect(view4.getByTestId("view4-state")).toHaveText("What-if preview · not authorized");
  await expect(view4.getByTestId("overlay-count-changed")).toHaveAttribute("data-count", eligible!);
  await expect(builder.getByTestId("example-authorize")).toContainText("Adopt this convention"); // the next step, folded until wanted
  // Read-only POSTs only (as reference-governance.spec.ts counts them): scope, suggestion, previews, region, workspace telemetry.
  const allowed = /\/(examples\/scope|examples\/suggest-scope|convention-drafts\/preview|preview|region|boundary-proposals|boundary-interaction-events|consequence-projections)$/;
  expect(writes.filter((path) => !allowed.test(path))).toEqual([]);
});

test("BioDivTab: the one-off decision path (View 3 B, here NIL for the table) previews in Views 3, 4 and the dock without writing", async ({ page, request }) => {
  const caseId = "biodivtab-actinobacteria";
  await page.goto(`/?dataset=biodivtab-r3&plan=${caseId}`);
  await page.getByTestId("intent-choice-one-mention").click(); // the one-off path is secondary to the convention
  const panel = page.getByTestId("authority-decision-panel");
  // The run stored one candidate per cell (its own link): beyond keep, NIL or "not in the knowledge
  // base", B offers only the targets other cells of this table are linked to, each saying so.
  await panel.getByTestId("other-entity").click();
  const others = panel.locator("[data-testid='candidate-card']");
  for (const origin of await others.locator("[data-testid='candidate-origin']").allTextContents()) expect(origin).toMatch(/^linked on \d+ other mention/);
  expect(await others.locator("[data-testid='candidate-origin']").count()).toBe(await others.count());
  await panel.getByTestId("entity-nil").click();
  await panel.getByLabel("Rationale").fill("these cells name no single taxon here");
  await panel.getByRole("radio", { name: "This table" }).click();
  await panel.getByTestId("preview-reference-decision").click();
  await expect(panel.getByTestId("preview-counts-changed")).not.toHaveAttribute("data-count", "0");
  const changed = await panel.getByTestId("preview-counts-changed").getAttribute("data-count");
  await expect(page.getByTestId("plan-impact-count-changed")).toHaveAttribute("data-count", changed!);
  await expect(page.getByTestId("repair-scope-region").getByTestId("overlay-count-changed")).toHaveAttribute("data-count", changed!);
  expect(await decisions(request, caseId)).toEqual([]);
});
