import { readFile, unlink, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import type { TestInfo } from "@playwright/test";

/**
 * Specs share ONE test backend database. Those that write conventions or decisions to the shared
 * AIDA "England" and MAmmoTab "Los Angeles" cases (convention-compilation, consequence-steering, and
 * reference-governance's England test) take this lock for each such test, so their writes and their
 * cleanup never interleave; every other spec stays parallel. The lock file names the Playwright
 * runner (the workers' parent process), so a lock left by an earlier, interrupted run is discarded.
 */
const LOCK = join(tmpdir(), "visrevamp-e2e-shared-cases.lock");
const RUNNER = String(process.ppid);
const WAIT = 180_000;

export async function lockSharedCases(testInfo: TestInfo) {
  testInfo.setTimeout(testInfo.timeout + WAIT); // waiting for another spec is not this test's time
  const until = Date.now() + WAIT;
  for (;;) {
    try {
      await writeFile(LOCK, RUNNER, { flag: "wx" });
      return;
    } catch (error) {
      if ((error as NodeJS.ErrnoException).code !== "EEXIST") throw error;
      const holder = await readFile(LOCK, "utf8").catch(() => "");
      if (holder && holder !== RUNNER) await unlink(LOCK).catch(() => undefined); // an earlier run's
      if (Date.now() > until) throw new Error("Timed out waiting for the shared-case lock");
      await new Promise((resolve) => setTimeout(resolve, 150));
    }
  }
}

export async function unlockSharedCases() {
  const holder = await readFile(LOCK, "utf8").catch(() => "");
  if (holder === RUNNER) await unlink(LOCK).catch(() => undefined);
}
