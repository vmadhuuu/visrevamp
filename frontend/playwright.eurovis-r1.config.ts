import { defineConfig } from "@playwright/test";

/**
 * EuroVis revision 1 (evaluation/eurovis/revision1): layout measurements and case studies on the REVISED system. A
 * test-mode backend replays only the revision's recordings (R: Wikidata snapshot and model answers); the provider key
 * is blanked so nothing can reach a live model. Run: npx playwright test -c playwright.eurovis-r1.config.ts
 */
const run = Date.now();
const rec = "../evaluation/eurovis/revision1/recorded";
export default defineConfig({
  testDir: "./eurovis-capture-r1",
  testMatch: /layout\.spec\.ts/,
  workers: 1,
  use: { baseURL: "http://127.0.0.1:5185", viewport: { width: 1600, height: 1000 }, trace: "retain-on-failure" },
  webServer: [
    {
      command: `APP_ENV=test OPENAI_API_KEY= OPEN_API_KEY= REFERENCE_KG_REPLAY=${rec}/ui-kg REFERENCE_CONTEXTUAL_REPLAY=${rec}/ui-replay DATABASE_URL=sqlite:////private/tmp/visrevamp-r1-${run}.db PARQUET_DATA_DIR=/private/tmp/visrevamp-r1-parquet-${run} PYTHONPATH=. .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8012`,
      cwd: "../backend",
      url: "http://127.0.0.1:8012/api/health",
      reuseExistingServer: false,
    },
    { command: "VITE_API_PROXY=http://127.0.0.1:8012 npm run dev -- --host 127.0.0.1 --port 5185", url: "http://127.0.0.1:5185", reuseExistingServer: false },
  ],
});
