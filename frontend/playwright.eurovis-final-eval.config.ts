import { defineConfig } from "@playwright/test";

/**
 * EuroVis final evaluation (evaluation/eurovis/final-eval): the workflow figure and the two case studies in the real
 * interface, REPLAY ONLY. The backend reads recorded model and Wikidata answers from FINAL_EVAL_REPLAY (default: the
 * workflow figure's recorded technical example, final-eval/figure-replay); REFERENCE_CONTEXTUAL_RECORD is set only with FINAL_EVAL_RECORD=1
 * (a first capture that must ask once); otherwise a missing answer fails the capture instead of calling a model.
 * Run: cd frontend && FINAL_EVAL_ONLY=WF-power npx playwright test -c playwright.eurovis-final-eval.config.ts
 */
const run = Date.now();
const replay = process.env.FINAL_EVAL_REPLAY ?? "../evaluation/eurovis/final-eval/figure-replay";
const authorized = process.env.REFERENCE_PROVIDER_AUTHORIZED_DATASETS ?? "";
// FINAL_EVAL_RECORD=1 only for a first capture that must ask the provider once (recorded into the replay folder); never by default.
const record = process.env.FINAL_EVAL_RECORD === "1" ? "REFERENCE_CONTEXTUAL_RECORD=1 " : "";
export default defineConfig({
  testDir: "./eurovis-capture-final-eval",
  workers: 1,
  use: { baseURL: "http://127.0.0.1:5189", viewport: { width: 1600, height: 1000 }, deviceScaleFactor: 2, trace: "retain-on-failure" },
  webServer: [
    {
      command: `${record}APP_ENV=test REFERENCE_KG_REPLAY=${replay}/kg REFERENCE_CONTEXTUAL_REPLAY=${replay}/contextual REFERENCE_PROVIDER_AUTHORIZED_DATASETS=${authorized} DATABASE_URL=sqlite:////private/tmp/visrevamp-final-eval-${run}.db PARQUET_DATA_DIR=/private/tmp/visrevamp-final-eval-parquet-${run} PYTHONPATH=. .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8016`,
      cwd: "../backend",
      url: "http://127.0.0.1:8016/api/health",
      reuseExistingServer: false,
    },
    { command: "VITE_API_PROXY=http://127.0.0.1:8016 npm run dev -- --host 127.0.0.1 --port 5189", url: "http://127.0.0.1:5189", reuseExistingServer: false },
  ],
});
