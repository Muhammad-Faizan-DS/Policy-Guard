import {defineConfig} from '@playwright/test'
import {join,resolve,dirname} from 'node:path'
import {mkdtempSync,readdirSync,writeFileSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {fileURLToPath} from 'node:url'

const frontend=dirname(fileURLToPath(import.meta.url))
const repo=resolve(frontend,'..')
const specs=['scenario.spec.ts','scenario-clock.spec.ts']
const sourceDir=join(frontend,'e2e')
let discovery=sourceDir
// Playwright skips OneDrive reparse-point files during test discovery on Windows.
if(readdirSync(sourceDir,{withFileTypes:true}).some(f=>specs.includes(f.name) && f.isSymbolicLink())){
  discovery=process.env.PG_SCENARIO_DISCOVERY_DIR || mkdtempSync(join(tmpdir(),'policyguard-clock-specs-'))
  if(!process.env.PG_SCENARIO_DISCOVERY_DIR){
    for(const spec of specs) writeFileSync(join(discovery,spec),'require('+JSON.stringify(join(sourceDir,spec))+')')
    process.env.PG_SCENARIO_DISCOVERY_DIR=discovery
  }
}
const directory=process.env.PG_SCENARIO_FIXTURE
if(!directory) throw new Error('Set PG_SCENARIO_FIXTURE to the directory prepared by scripts.prepare_scenario_demo.')
const offline=process.env.PG_OFFLINE!=='false'
export default defineConfig({
  testDir:discovery,testMatch:specs,workers:1,retries:0,outputDir:resolve(directory,'scenario-browser-results'),
  use:{baseURL:'http://127.0.0.1:5173',channel:'msedge',headless:true},
  webServer:[
    {cwd:repo,command:'".venv-v3\\Scripts\\python.exe" -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8765',
     env:{PG_DATA_DIR:resolve(directory),PG_OFFLINE:String(offline),PG_CLOUD_ENABLED:String(!offline),PG_DEV_MODE:'false',GROQ_API_KEY:''},
     url:'http://127.0.0.1:8765/api/health/live',reuseExistingServer:false},
    {cwd:frontend,command:'npm.cmd run dev',url:'http://127.0.0.1:5173',reuseExistingServer:false}
  ]
})

