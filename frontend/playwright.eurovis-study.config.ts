import { defineConfig } from "@playwright/test";

/**
 * EuroVis final study (evaluation/eurovis/final-study): the two predeclared case studies (case-studies/PLAN.json) and the
 * layout recheck, in the real interface on the study's recordings. The backend replays a COPY of the recordings
 * (recordings/ui-casestudy: Wikidata snapshot, P2 answers); a P3 answer a challenge needs and the recordings lack is asked
 * live ONCE and recorded there (REFERENCE_CONTEXTUAL_RECORD), so a rerun replays it. Reddit EL and MAmmoTab only
 * (provider inference permitted); no AIDA/MSNBC text.
 * Run: cd backend && .venv/bin/python -I scripts/eurovis/final_study/make_ui_replay.py
 *      cd frontend && npx playwright test -c playwright.eurovis-study.config.ts
 */
const run = Date.now();
const rec = "../evaluation/eurovis/final-study/recordings";
export default defineConfig({
  testDir: "./eurovis-capture-study",
  workers: 1,
  use: { baseURL: "http://127.0.0.1:5188", viewport: { width: 1600, height: 1000 }, trace: "retain-on-failure" },
  webServer: [
    {
      command: `APP_ENV=test REFERENCE_KG_REPLAY=${rec}/ui-kg REFERENCE_CONTEXTUAL_REPLAY=${rec}/ui-casestudy REFERENCE_CONTEXTUAL_RECORD=1 DATABASE_URL=sqlite:////private/tmp/visrevamp-study-${run}.db PARQUET_DATA_DIR=/private/tmp/visrevamp-study-parquet-${run} PYTHONPATH=. .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8015`,
      cwd: "../backend",
      url: "http://127.0.0.1:8015/api/health",
      reuseExistingServer: false,
    },
    { command: "VITE_API_PROXY=http://127.0.0.1:8015 npm run dev -- --host 127.0.0.1 --port 5188", url: "http://127.0.0.1:5188", reuseExistingServer: false },
  ],
});
