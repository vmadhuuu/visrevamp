import { defineConfig } from "@playwright/test";

const e2eRunId = Date.now();
const runtimeEnvironment = (globalThis as { process?: { env?: Record<string, string | undefined> } }).process?.env;
const realDataRun = runtimeEnvironment?.VISREVAMP_REAL_DATA_E2E === "1";
const realApiPort = runtimeEnvironment?.VISREVAMP_WORKFLOW_ENTRYPOINT === "1" ? 8002 : 8001;

export default defineConfig({
  testDir: "./e2e",
  use: { baseURL: "http://127.0.0.1:5174", trace: "retain-on-failure", viewport: { width: 1440, height: 900 } },
  webServer: realDataRun ? [
    {
      command: `VITE_API_PROXY=http://127.0.0.1:${realApiPort} npm run dev -- --host 127.0.0.1 --port 5174`,
      url: "http://127.0.0.1:5174",
      reuseExistingServer: true,
    },
  ] : [
    {
      command: `APP_ENV=test REFERENCE_KG_REPLAY=tests/fixtures/kg REFERENCE_CONTEXTUAL_REPLAY=tests/fixtures/contextual DATABASE_URL=sqlite:////private/tmp/visrevamp-e2e-${e2eRunId}.db PARQUET_DATA_DIR=/private/tmp/visrevamp-e2e-parquet-${e2eRunId} PYTHONPATH=. .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8001`,
      cwd: "../backend",
      url: "http://127.0.0.1:8001/api/health",
      reuseExistingServer: false,
    },
    {
      command: "VITE_API_PROXY=http://127.0.0.1:8001 npm run dev -- --host 127.0.0.1 --port 5174",
      url: "http://127.0.0.1:5174",
      reuseExistingServer: true,
    },
  ],
});
