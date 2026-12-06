import {test,expect, type Page} from '@playwright/test'
import {readFileSync} from 'node:fs'
import {join} from 'node:path'
import {DatabaseSync} from 'node:sqlite'
import {execFileSync} from 'node:child_process'

const directory = process.env.PG_SCENARIO_FIXTURE!
const day = '2026-11-29T'

function officialState() {
  const db=new DatabaseSync(join(directory,'records.sqlite3'),{readOnly:true})
  const tables=['contract_versions','version_sources','source_sections','source_chunks','findings','audit_runs','decisions',
    'approvals','approval_requests','profile_snapshots','jobs','model_runs','chat_threads','chat_messages','cache_entries']
  try {return tables.map(table=>db.prepare('SELECT * FROM '+table+' ORDER BY id').all())}
  finally {db.close()}
}
async function login(page:Page,email='demo-school@example.test') {
  const accounts=JSON.parse(readFileSync(join(directory,'development.json'),'utf8'))
  await page.goto('/')
  await page.getByLabel('Email',{exact:true}).fill(email)
  await page.getByLabel('Password',{exact:true}).fill(accounts.users[email])
  await page.getByRole('button',{name:'Sign in',exact:true}).click()
}

test('source-backed clocks and live edits are isolated from the official workspace',async({page})=>{
  test.skip(process.env.PG_SCENARIO_APPROVED==='true','Runs on the fictional two-clock fixture')
  const paths:string[]=[]
  page.on('request',r=>{if(r.url().includes('/api/'))paths.push(r.method()+' '+new URL(r.url()).pathname)})
  await login(page)
  await page.locator('.contract-card').filter({hasText:'Fictional school transport agreement'}).click()
  await page.getByRole('link',{name:'Review',exact:true}).click()
  await page.getByLabel('Review version').selectOption({label:'Version 1 · draft'})
  await expect(page.getByRole('heading',{name:'Version 1 · draft',exact:true})).toBeVisible()
  expect(paths.filter(p=>p.includes('scenario-rules'))).toHaveLength(0)
  const before=officialState()
  await page.getByRole('button',{name:'What-if scenario',exact:true}).click()
  const panel=page.getByRole('region',{name:'Hypothetical scenario',exact:true})
  await expect(panel.getByText('A replacement bus must arrive within 30 minutes of the provider being notified.')).toBeVisible()
  await expect(panel.getByText('A replacement bus must arrive within 30 minutes of a breakdown.')).toBeVisible()
  const openedRuleRequests=paths.filter(p=>p.includes('scenario-rules')).length
  expect(openedRuleRequests).toBeGreaterThan(0)
  const citation=panel.getByRole('link',{name:/school-policy.txt/})
  expect((await page.request.get(await citation.getAttribute('href') as string)).status()).toBe(200)
  const form=panel.locator('form')
  const arrival=form.getByLabel('Replacement bus arrived'), notification=form.getByLabel('Provider was notified')
  await panel.getByRole('button',{name:'Use example times'}).click()
  await form.getByRole('button',{name:'Run scenario'}).click()
  const policy=panel.getByRole('region',{name:'school-policy.txt result',exact:true})
  const contract=panel.getByRole('region',{name:'transport-terms-1.txt result',exact:true})
  await expect(policy).toContainText('Missed')
  await expect(policy).toContainText('2026-11-29 08:30')
  await expect(policy).toContainText('35 minutes')
  await expect(policy).toContainText('5 minutes late')
  await expect(contract).toContainText('2026-11-29 08:40')
  await expect(contract).toContainText('25 minutes')
  await expect(contract).toContainText('5 minutes early')
  await expect(contract).toContainText('Met')
  const editStarted=Date.now()
  await arrival.fill(day+'08:30')
  await expect(policy).toContainText('Exactly on the deadline')
  await expect(policy).toContainText('Met')
  await expect(contract).toContainText('10 minutes early')
  const editMs=Date.now()-editStarted
  await notification.fill('')
  await expect(contract).toContainText('Cannot determine')
  await expect(policy).toContainText('Met')
  await form.getByLabel('Breakdown occurred').fill(day+'23:55')
  await notification.fill('2026-11-30T00:05')
  await arrival.fill('2026-11-30T00:28')
  await expect(policy).toContainText('3 minutes late')
  await expect(contract).toContainText('7 minutes early')
  await arrival.fill(day+'00:28')
  await expect(policy).toContainText('Arrival precedes')
  await form.getByRole('button',{name:'Run scenario'}).click()
  expect(paths.filter(p=>p.includes('scenario-rules'))).toHaveLength(openedRuleRequests)
  expect(paths.filter(p=>p.startsWith('POST') && !p.endsWith('/auth/login'))).toEqual([])
  await page.getByLabel('Review version').selectOption({label:'Version 2 · draft'})
  await expect(panel).toHaveCount(0)
  await page.getByRole('button',{name:'What-if scenario',exact:true}).click()
  await expect(panel.getByText(/does not establish a supported numeric deadline/)).toBeVisible()
  await expect(arrival).toHaveValue('')
  await panel.getByRole('button',{name:'Use example times'}).click()
  await form.getByRole('button',{name:'Run scenario'}).click()
  await expect(panel.getByRole('region',{name:'transport-terms-2.txt result'})).toContainText('Cannot determine')
  await expect(panel.getByRole('region',{name:'transport-terms-2.txt result'})).toContainText('25 minutes')
  expect(officialState()).toEqual(before)
  await test.info().attach('scenario-verification',{contentType:'application/json',
    body:Buffer.from(JSON.stringify({arrivalEditToBothVerifiedMs:editMs,firstVersionRuleRequests:openedRuleRequests,
      stateChangingRequestsAfterLogin:0,officialTablesCompared:before.length}))})
})

test('multiple simulations preserve a previously audited and approved version and its Word export',async({page})=>{
  test.skip(process.env.PG_SCENARIO_APPROVED!=='true','Requires the existing completed fictional lifecycle fixture')
  await login(page,'demo-transport@example.test')
  await page.locator('.contract-card').filter({hasText:'Phase 06 fictional transport lifecycle'}).click()
  await page.getByRole('link',{name:'Review',exact:true}).click()
  await expect(page.getByRole('heading',{name:'Version 2 · approved',exact:true})).toBeVisible()
  const version=await page.getByLabel('Review version').inputValue()
  const base='/api/v1/versions/'+version
  async function snapshot(){
    const review=await page.request.get(base+'/review')
    const json=await page.request.get(base+'/exports/json')
    const word=await page.request.get(base+'/exports/docx')
    for(const response of [review,json,word])expect(response.ok()).toBeTruthy()
    // ZIP container timestamps can vary. Compare the bytes of every document part.
    const digest=execFileSync(join(process.cwd(),'../.venv-v3/Scripts/python.exe'),['-c',
      'import sys,io,zipfile,hashlib,json; z=zipfile.ZipFile(io.BytesIO(sys.stdin.buffer.read())); print(json.dumps({n:hashlib.sha256(z.read(n)).hexdigest() for n in sorted(z.namelist())}))'
    ],{input:await word.body(),encoding:'utf8'})
    return {review:await review.json(),report:await json.json(),docx:digest,records:officialState()}
  }
  const before=await snapshot()
  expect(before.review.items.length).toBeGreaterThan(0)
  expect(before.review.approvals.filter((a:{approval_id:string})=>a.approval_id)).toHaveLength(2)
  await page.getByRole('button',{name:'What-if scenario',exact:true}).click()
  const panel=page.getByRole('region',{name:'Hypothetical scenario',exact:true})
  await panel.getByRole('button',{name:'Use example times'}).click()
  await panel.getByRole('button',{name:'Run scenario'}).click()
  await expect(panel.getByRole('region',{name:'Scenario results'})).toBeVisible()
  await panel.locator('form').getByLabel('Replacement bus arrived').fill(day+'08:30')
  await panel.getByRole('button',{name:'Run scenario'}).click()
  expect(await snapshot()).toEqual(before)
  await test.info().attach('approved-version-verification',{contentType:'application/json',
    body:Buffer.from(JSON.stringify({findings:before.review.items.length,approvals:before.review.approvals.length,
      docxParts:Object.keys(JSON.parse(before.docx)).length,officialTablesCompared:before.records.length}))})
})

