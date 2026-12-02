import { defineConfig } from "@playwright/test";

/**
 * EuroVis final corrections (evaluation/eurovis/final-corrections): browser verification of the corrected View 4 on
 * Revision 1's recordings, replay only. The provider key is blanked and the backend reads the recordings read-only
 * (no REFERENCE_CONTEXTUAL_RECORD), so no model is called and nothing under revision1 is written.
 * Run: npx playwright test -c playwright.eurovis-final.config.ts
 */
const run = Date.now();
const rec = "../evaluation/eurovis/revision1/recorded";
export default defineConfig({
  testDir: "./eurovis-capture-final",
  workers: 1,
  use: { baseURL: "http://127.0.0.1:5187", viewport: { width: 1600, height: 1000 }, trace: "retain-on-failure" },
  webServer: [
    {
      command: `APP_ENV=test OPENAI_API_KEY= OPEN_API_KEY= REFERENCE_KG_REPLAY=${rec}/ui-kg REFERENCE_CONTEXTUAL_REPLAY=${rec}/ui-replay DATABASE_URL=sqlite:////private/tmp/visrevamp-final-${run}.db PARQUET_DATA_DIR=/private/tmp/visrevamp-final-parquet-${run} PYTHONPATH=. .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8014`,
      cwd: "../backend",
      url: "http://127.0.0.1:8014/api/health",
      reuseExistingServer: false,
    },
    { command: "VITE_API_PROXY=http://127.0.0.1:8014 npm run dev -- --host 127.0.0.1 --port 5187", url: "http://127.0.0.1:5187", reuseExistingServer: false },
  ],
});
