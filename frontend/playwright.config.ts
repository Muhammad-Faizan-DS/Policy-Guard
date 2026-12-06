import {defineConfig} from '@playwright/test'
import {resolve} from 'node:path'
import {readFileSync} from 'node:fs'

const repo = resolve('..')
const phase04 = process.env.PG_E2E_PHASE04 === 'true'
const phase05 = process.env.PG_E2E_PHASE05 === 'true'
const offline = process.env.PG_E2E_PHASE07 === 'true'
const phase06 = offline || process.env.PG_E2E_PHASE06 === 'true'
const bothPolicies = phase06 && process.env.PG_E2E_BOTH_POLICIES === 'true'
const phase = offline?'v3-phase07':phase06?'v3-phase06':phase05?'v3-phase05':phase04?'v3-phase04':'v3-phase02'
const runtime = JSON.parse(readFileSync(resolve(repo,`logs/${phase}/${phase04 || phase05 || phase06?'current.json':'browser-current.json'}`),'utf8')).directory as string
const environment = {PG_DATA_DIR: runtime, PG_DEV_MODE: 'true', PG_CLOUD_ENABLED: !offline && (phase04 || phase05 || phase06)?'true':'false', PG_OFFLINE: String(offline),
  ...(offline ? {PYTHONPATH:resolve(repo,'scripts/offline_guard'), PG_NETWORK_LOG:resolve(runtime,'network.jsonl'),
    GROQ_API_KEY:'', HF_HUB_OFFLINE:'1', TRANSFORMERS_OFFLINE:'1', ANONYMIZED_TELEMETRY:'False', OTEL_SDK_DISABLED:'true'} : {})}
export default defineConfig({
  testDir: './e2e', testMatch: phase06?'chat.spec.ts':phase05?'reviews.spec.ts':phase04?'audit.spec.ts':'workspace.spec.ts', workers: 1, retries: 0, timeout: offline || bothPolicies?2400000:phase06?900000:phase04 || phase05?600000:120000,
  outputDir: `../logs/${phase}/browser-results`,
  reporter: [['list'], ['json', {outputFile: `../logs/${phase}/browser-results.json`}]],
  use: {baseURL: 'http://127.0.0.1:5173', channel: 'msedge', headless: true,
    launchOptions: offline ? {args:['--disable-background-networking','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1']} : {},
    actionTimeout: 15000,
    viewport: {width: 1440, height: 1000}, screenshot: 'only-on-failure', trace: 'off'},
  webServer: [
    {command: '".venv-v3\\Scripts\\python.exe" -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8765', cwd: repo,
      env: environment,
      url: 'http://127.0.0.1:8765/api/health/live', reuseExistingServer: false, timeout: 120000},
    {command: '".venv-v3\\Scripts\\python.exe" -m backend.app.worker', cwd: repo,
      env: environment,
      wait: {stdout: /PolicyGuard worker:/}, timeout: 120000},
    {command: 'npm run dev -- --host 127.0.0.1', url: 'http://127.0.0.1:5173', reuseExistingServer: false, timeout: 120000},
  ],
})
