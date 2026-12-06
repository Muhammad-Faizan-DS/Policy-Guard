import {test,expect,Page} from '@playwright/test'
import {readFileSync,writeFileSync} from 'node:fs'
import {resolve} from 'node:path'

const fixture=JSON.parse(readFileSync('../logs/v3-phase04/current.json','utf8'))
const passwords=JSON.parse(readFileSync(resolve(fixture.directory,'demo-accounts.json'),'utf8')).users as Record<string,string>
async function login(page:Page,email:string){
  await page.goto('/')
  await page.getByLabel('Email',{exact:true}).fill(email)
  await page.getByLabel('Password',{exact:true}).fill(passwords[email])
  await page.getByRole('button',{name:'Sign in',exact:true}).click()
  await expect(page.getByRole('heading',{name:'Your contracts',exact:true})).toBeVisible()
}

test('actual three-model audit starts in React, persists coverage and opens authorized citations',async({page})=>{
  const errors:string[]=[]
  page.on('pageerror',error=>errors.push(error.message))
  await login(page,'demo-school@example.test')
  await page.locator('.contract-card').filter({hasText:'Fictional school transport agreement'}).first().click()
  const panel=page.locator('.audit-panel')
  await panel.getByRole('combobox',{name:'Contract version',exact:true}).selectOption({label:'Version 1 · review required'})
  const started=Date.now()
  const submitted=page.waitForResponse(r=>r.url().endsWith('/audits') && r.request().method()==='POST')
  await panel.getByRole('button',{name:'Start audit',exact:true}).click()
  const response=await submitted
  expect(response.status(),await response.text()).toBe(202)
  const job=await response.json()
  await expect(panel.getByRole('heading',{name:'Version 1 · waiting review',exact:true})).toBeVisible({timeout:480000})
  await expect(panel.getByRole('status')).toContainText('1/1 requirements checked')
  await expect(panel.getByRole('heading',{name:'conflicting',exact:true})).toBeVisible()
  await expect(panel.getByText('Independent Critic: confirmed',{exact:true})).toBeVisible()
  await panel.getByText('Actual model runs',{exact:true}).click()
  for(const model of ['qwen2.5:3b','openai/gpt-oss-120b','gemma3:4b'])await expect(panel.getByText(model,{exact:false}).first()).toBeVisible()
  await panel.getByRole('button',{name:'Policy evidence',exact:true}).click()
  await expect(panel.locator('.citation-viewer pre')).toContainText('30 minutes')
  await panel.screenshot({path:'../logs/v3-phase04/audit-desktop.png'})
  await page.setViewportSize({width:390,height:844})
  await expect(page.locator('body')).toHaveJSProperty('scrollWidth',390)
  await page.screenshot({path:'../logs/v3-phase04/audit-mobile.png',fullPage:true})
  const detail=await (await page.request.get('/api/v1/audits/'+job.payload.audit_run_id)).json()
  expect(detail.inventory_complete).toBe(true)
  expect(detail.coverage_complete).toBe(true)
  for(const row of detail.coverage){
    expect(row.searched_scope.exhaustive).toBe(true)
    if(row.searched_scope.total_windows)expect(row.searched_scope.windows).toHaveLength(row.searched_scope.total_windows)
  }
  writeFileSync('../logs/v3-phase04/browser-audit-evidence.json',JSON.stringify({fixture:'fictional bus 30/60',seconds:(Date.now()-started)/1000,detail},null,2))
  await page.getByRole('button',{name:'Sign out',exact:true}).click()
  await login(page,'demo-unrelated@example.test')
  expect((await page.request.get('/api/v1/audits/'+job.payload.audit_run_id)).status()).toBe(404)
  expect(errors).toEqual([])
})
