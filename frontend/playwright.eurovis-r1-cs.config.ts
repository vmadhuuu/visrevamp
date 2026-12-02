import { defineConfig } from "@playwright/test";

/**
 * EuroVis revision 1 case studies (evaluation/eurovis/revision1/case-studies/PLAN.json) on the REVISED system. The
 * backend replays the revision's recordings (Wikidata snapshot, P2 and recorded P3 answers) from a copy,
 * recorded/R/ui-casestudy. View 4 asks P3 automatically when a challenge is routed to a semantic refinement; a P3 key
 * the recordings lack is asked live ONCE and recorded there (REFERENCE_CONTEXTUAL_RECORD). All three predeclared cases
 * are Reddit (provider inference permitted); no AIDA/MSNBC text is involved.
 * Run: cp -R ../evaluation/eurovis/revision1/recorded/ui-replay ../evaluation/eurovis/revision1/recorded/R/ui-casestudy
 *      npx playwright test -c playwright.eurovis-r1-cs.config.ts
 */
const run = Date.now();
const rec = "../evaluation/eurovis/revision1/recorded";
export default defineConfig({
  testDir: "./eurovis-capture-r1",
  testMatch: /casestudies\.spec\.ts/,
  workers: 1,
  use: { baseURL: "http://127.0.0.1:5186", viewport: { width: 1600, height: 1000 }, trace: "retain-on-failure" },
  webServer: [
    {
      command: `APP_ENV=test REFERENCE_KG_REPLAY=${rec}/ui-kg REFERENCE_CONTEXTUAL_REPLAY=${rec}/R/ui-casestudy REFERENCE_CONTEXTUAL_RECORD=1 DATABASE_URL=sqlite:////private/tmp/visrevamp-r1cs-${run}.db PARQUET_DATA_DIR=/private/tmp/visrevamp-r1cs-parquet-${run} PYTHONPATH=. .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8013`,
      cwd: "../backend",
      url: "http://127.0.0.1:8013/api/health",
      reuseExistingServer: false,
    },
    { command: "VITE_API_PROXY=http://127.0.0.1:8013 npm run dev -- --host 127.0.0.1 --port 5186", url: "http://127.0.0.1:5186", reuseExistingServer: false },
  ],
});
