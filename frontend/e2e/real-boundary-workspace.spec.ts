import { expect, test } from "@playwright/test";

const runtimeEnvironment = (
  globalThis as { process?: { env?: Record<string, string | undefined> } }
).process?.env;
const enabled = runtimeEnvironment?.VISREVAMP_REAL_DATA_E2E === "1";
const screenshotDirectory = "../docs/screenshots/real-boundary-workspace";

const datasets = [
  { key: "mammotab25", name: "MAmmoTab25", file: "mammotab25" },
  { key: "toughtables", name: "Tough Tables", file: "tough-tables" },
  { key: "biodivtab", name: "BioDivTab", file: "biodivtab" },
] as const;

test.describe("real-data boundary workspace evidence", () => {
  test.skip(!enabled, "Run explicitly against the local real-data backend");

  for (const dataset of datasets) {
    test(`${dataset.name} opportunity gate and boundary evidence`, async ({
      page,
    }) => {
      const requests: string[] = [];
      page.on("request", (request) => requests.push(request.url()));
      await page.goto(`/boundary-editor?dataset=${dataset.key}`);
      await expect(page.getByTestId("dataset-selector")).toContainText(
        dataset.name,
        { timeout: 120_000 },
      );

      await expect(page.getByTestId("semantic-context-map")).toBeVisible({
        timeout: 120_000,
      });
      await expect(page.getByTestId("review-queue")).toBeVisible();
      await expect(page.getByTestId("repair-context-view")).toBeVisible();
      await expect(page.getByTestId("table-context-panel")).toBeVisible();
      await expect(page.getByTestId("entity-candidates-panel")).toBeVisible();
      await expect(page.getByTestId("repair-boundary-panel")).toBeVisible();
      await expect(
        page.getByTestId("consequence-progress-panel"),
      ).toBeVisible();
      expect(
        await page.evaluate(
          () =>
            document.documentElement.scrollHeight -
            document.documentElement.clientHeight,
        ),
      ).toBeLessThanOrEqual(1);
      await expect(page.getByTestId("corpus-density-legend")).toHaveCount(0);
      await expect(
        page.getByRole("button", { name: "Zoom in semantic map" }),
      ).toHaveCount(0);
      await expect(
        page.getByTestId("corpus-hex-hover-layer").locator("path").first(),
      ).toBeVisible();
      await expect(page.getByTestId("review-queue")).toBeVisible();
      await expect(
        page
          .getByText(
            /(Ambiguous Entity|Conflicting Recurring Link|Missing Candidate \/ NIL)/,
          )
          .first(),
      ).toBeVisible();
      // A rerun may load the latest saved concrete correction for this stable region.
      // Both states are valid: first resolve the entity, or continue teaching its saved boundary.
      await expect(
        page
          .getByText(
            /Choose the intended entity first|Where else should this concrete correction apply\?/,
          )
          .first(),
      ).toBeVisible();
      await expect(page.getByText("Review Context Map")).toBeVisible();
      if (dataset.key === "mammotab25") {
        await expect(
          page.getByText(/\d+ related cases · \d+ tables/),
        ).toBeVisible();
      }
      await expect(
        page.getByText(/related cases · \d+ contextual neighborhoods/),
      ).toHaveCount(0);
      await page.screenshot({
        path: `${screenshotDirectory}/${dataset.file}-region-map.png`,
      });

      await page
        .locator('[data-testid^="semantic-cluster-"]')
        .first()
        .dispatchEvent("click");
      await expect(page.getByTestId("table-context")).toBeVisible();
      await expect(page.getByTestId("entity-candidates")).toBeVisible();
      await expect(page.getByText("Current entity")).toBeVisible();
      await expect(page.getByText("Candidate entities")).toBeVisible();
      for (const action of [
        "Keep current",
        "Choose candidate",
        "Search entity",
        "NIL",
        "Defer",
      ]) {
        await expect(
          page.getByRole("button", { name: action, exact: true }),
        ).toBeVisible();
      }
      await page.screenshot({
        path: `${screenshotDirectory}/${dataset.file}-table-context.png`,
      });

      const keepCurrent = page.getByRole("button", { name: "Keep current" });
      if (await keepCurrent.isEnabled()) await keepCurrent.click();
      else await page.getByRole("button", { name: "NIL", exact: true }).click();
      await expect(
        page.getByText("Where else should this concrete correction apply?"),
      ).toBeVisible();
      await page
        .locator('[data-testid^="pattern-case-"]')
        .first()
        .dispatchEvent("dblclick");
      await expect(page.getByTestId("grouping-evidence")).toBeVisible();
      const deferredNodes = page.locator(
        '[data-testid^="pattern-case-"][aria-label*="deferred"]',
      );
      await expect(deferredNodes.first()).toBeVisible();
      await deferredNodes.first().dispatchEvent("click");
      await page.getByRole("button", { name: "Include", exact: true }).click();
      await page.getByRole("button", { name: "Positive example" }).click();
      await deferredNodes.last().dispatchEvent("click");
      await page.getByRole("button", { name: "Exclude", exact: true }).click();
      await page.getByRole("button", { name: "Counterexample" }).click();
      await page.getByTestId("propose-scope").click();
      await expect(page.getByTestId("proposal-composition")).toBeVisible({
        timeout: 60_000,
      });
      await expect(
        page.locator('[data-testid^="proposal-halo-"]').first(),
      ).toBeVisible();
      await page.screenshot({
        path: `${screenshotDirectory}/${dataset.file}-proposal-overlay.png`,
      });

      const saveBoundary = page.getByRole("button", {
        name: "Save boundary version",
      });
      if (await saveBoundary.isDisabled()) {
        const unresolved = page
          .locator('[data-testid^="pattern-case-"][aria-label*="deferred"]')
          .first();
        await unresolved.dispatchEvent("click");
        await page
          .getByRole("button", { name: "Include", exact: true })
          .click();
      }
      await saveBoundary.click();
      await expect(
        page.getByText(
          /Scope saved as boundary version \d+\. No repair was executed\./,
        ),
      ).toBeVisible();
      expect(requests.some((url) => /\/corrections\/|\/apply$/.test(url))).toBe(
        false,
      );
    });
  }
});
