import { defineConfig } from "@playwright/test";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
const baseURL = "http://127.0.0.1:8877";
export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  use: { baseURL, launchOptions: { executablePath: process.env.CHROMIUM } },
  webServer: {
    cwd: "..",
    command: ".venv/bin/python -m uvicorn ssa.api:app --port 8877",
    url: baseURL,
    env: { SSA_DB: join(mkdtempSync(join(tmpdir(), "ssa-")), "check.sqlite") },
  },
});
