import { defineConfig } from "@playwright/test";

/**
 * EuroVis case-study captures (evaluation/eurovis/case-studies). A test-mode backend replays ONLY the evaluation's
 * recordings (Wikidata snapshot and model answers); the provider key is blanked so nothing can reach a live model.
 * Run: npx playwright test -c playwright.eurovis.config.ts
 */
const run = Date.now();
const rec = "../evaluation/eurovis/recorded";
export default defineConfig({
  testDir: "./eurovis-capture",
  workers: 1,
  use: { baseURL: "http://127.0.0.1:5184", viewport: { width: 1600, height: 1000 }, trace: "retain-on-failure" },
  webServer: [
    {
      command: `APP_ENV=test OPENAI_API_KEY= OPEN_API_KEY= REFERENCE_KG_REPLAY=${rec}/ui-kg REFERENCE_CONTEXTUAL_REPLAY=${rec}/ui-replay DATABASE_URL=sqlite:////private/tmp/visrevamp-eurovis-${run}.db PARQUET_DATA_DIR=/private/tmp/visrevamp-eurovis-parquet-${run} PYTHONPATH=. .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8011`,
      cwd: "../backend",
      url: "http://127.0.0.1:8011/api/health",
      reuseExistingServer: false,
    },
    { command: "VITE_API_PROXY=http://127.0.0.1:8011 npm run dev -- --host 127.0.0.1 --port 5184", url: "http://127.0.0.1:5184", reuseExistingServer: false },
  ],
});
