import {test,expect,Page} from '@playwright/test'
import {readFileSync,writeFileSync} from 'node:fs'
import {resolve} from 'node:path'
const offline=process.env.PG_E2E_PHASE07==='true'
const bothPolicies = process.env.PG_E2E_BOTH_POLICIES === 'true'
const output=offline?'../logs/v3-phase07':'../logs/v3-phase06'
const fixture=JSON.parse(readFileSync(resolve(output,'current.json'),'utf8'))
const passwords=JSON.parse(readFileSync(resolve(fixture.directory,'demo-accounts.json'),'utf8')).users as Record<string,string>
const title='Phase 06 fictional transport lifecycle'
async function login(page:Page,email:string){
  await page.goto('/')
  await page.getByLabel('Email',{exact:true}).fill(email)
  await page.getByLabel('Password',{exact:true}).fill(passwords[email])
  const signedIn=page.waitForResponse(r=>r.request().method()==='POST' && r.url().endsWith('/auth/login'),{timeout:60000})
  await page.getByRole('button',{name:'Sign in',exact:true}).click()
  expect((await signedIn).status()).toBe(200)
  await expect(page.getByRole('heading',{name:'Your contracts',exact:true})).toBeVisible({timeout:30000})
}
async function open(page:Page){await page.locator('.contract-card').filter({hasText:title}).click()}
async function orgConsent(page:Page){
  await page.getByRole('button',{name:'Company profile',exact:true}).click()
  await page.getByRole('button',{name:'Permit cloud processing',exact:true}).click()
  await expect(page.getByRole('button',{name:'Disable cloud processing',exact:true})).toBeVisible()
  await page.getByRole('button',{name:'Contracts',exact:true}).click()
}
async function ownParty(page:Page,name:string){
  const party=page.locator('.party-grid > section').filter({has:page.getByRole('heading',{name,exact:true})})
  const account=party.getByRole('combobox',{name:'Account',exact:true})
  await expect(account.locator('option')).toHaveCount(2)
  await account.selectOption({index:1})
  await party.getByRole('combobox',{name:'Contract responsibility',exact:true}).selectOption('approver')
  await party.getByRole('button',{name:'Assign contact',exact:true}).click()
  await expect(party.locator('.record-row')).toHaveCount(1)
  if(offline)return
  await party.getByRole('button',{name:'Permit cloud processing',exact:true}).click()
  await expect(party.getByText('This party permits cloud processing.',{exact:true})).toBeVisible()
}

async function uploadSharedSource(page: Page, kind: string, filename: string, text: string) {
  const panel = page.locator('.sources-panel')
  await panel.getByRole('combobox', {name: 'Document type', exact: true}).selectOption(kind)
  await panel.getByRole('combobox', {name: 'Visibility', exact: true}).selectOption('shared')
  if (!offline) await panel.getByRole('checkbox', {name: 'Permit cloud processing for this document'}).check()
  await panel.getByLabel('File (PDF, DOCX or UTF-8 TXT)', {exact: true}).setInputFiles({
    name: filename, mimeType: 'text/plain', buffer: Buffer.from(text),
  })
  await panel.getByRole('button', {name: 'Upload & process', exact: true}).click()
  await expect(panel.locator('.source-row').filter({hasText: filename}).getByText('Index ready', {exact: true}))
    .toBeVisible({timeout: 120000})
}

test('fresh browser lifecycle with actual five models, private chat, cache and revocation',async({page,browser})=>{
  const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message));const started=Date.now()
  await login(page,'demo-school@example.test');if(!offline)await orgConsent(page)
  await page.getByRole('button',{name:'+ New contract',exact:true}).click()
  await page.getByLabel('Agreement title',{exact:true}).fill(title)
  await page.getByRole('combobox',{name:'Category',exact:true}).selectOption('school_transport')
  await page.getByLabel('Counterparty organization code',{exact:true}).fill('demo-transport')
  await page.getByRole('button',{name:'Create & invite',exact:true}).click()
  await expect(page.getByRole('heading',{name:title,exact:true})).toBeVisible()
  await ownParty(page,'Demo Cedar School')
  await page.getByRole('button',{name:'Sign out',exact:true}).click()
  await login(page,'demo-transport@example.test');if(!offline)await orgConsent(page);await open(page)
  await page.getByRole('button',{name:'Accept invitation',exact:true}).click()
  await ownParty(page,'Demo Blue Bus')
  const servicePolicy = 'The provider must keep a breakdown log.'
  if (bothPolicies) await uploadSharedSource(page, 'policy', 'provider-policy.txt', servicePolicy)
  await page.getByRole('button',{name:'Sign out',exact:true}).click()
  await login(page,'demo-school@example.test');await open(page)
  const contract=(await (await page.request.get('/api/v1/contracts')).json()).find((c:{title:string})=>c.title===title)
  await uploadSharedSource(page, 'policy', 'phase06-policy.txt',
    'School policy: a replacement bus must arrive within 30 minutes of a breakdown.')
  const originalDraft = 'Transport contract: the provider will supply a replacement bus within 60 minutes of a breakdown.'
  await uploadSharedSource(page, 'contract', 'phase06-contract.txt',
    bothPolicies ? originalDraft + ' ' + servicePolicy : originalDraft)
  const audit=page.locator('.audit-panel'),review=page.locator('.review-panel'),chat=page.locator('.chat-panel')
  await expect(audit.locator('.audit-source input')).toHaveCount(bothPolicies ? 3 : 2)
  for(const box of await audit.locator('.audit-source input').all())await box.check()
  await audit.getByRole('button',{name:'Create audit version',exact:true}).click()
  await expect(audit.getByRole('button',{name:'Start audit',exact:true})).toBeEnabled()
  await audit.getByRole('button',{name:'Start audit',exact:true}).click()
  await expect(review.getByRole('heading',{name:'Version 1 · review required',exact:true})).toBeVisible({timeout:offline || bothPolicies?720000:360000})
  const conflict=review.locator('article').filter({has:page.getByRole('heading',{name:'conflicting',exact:true})}).filter({hasText:'30 minutes'})
  await conflict.getByRole('combobox',{name:'Review action',exact:true}).selectOption('revise')
  await conflict.getByLabel('Decision rationale',{exact:true}).fill('Revise the replacement bus deadline to 30 minutes; preserve every other term.')
  await conflict.getByRole('button',{name:'Record decision',exact:true}).click()
  await conflict.getByRole('button',{name:'Generate proposed revision',exact:true}).click()
  await expect(review.getByRole('heading',{name:'Proposed revision · proposed',exact:true})).toBeVisible({timeout:offline?420000:240000})
  await expect(review.locator('.review-diff')).toContainText('60 minutes')
  await expect(review.locator('.review-diff')).toContainText('30 minutes')
  const adoption=page.waitForResponse(r=>r.url().endsWith('/adopt') && r.request().method()==='POST')
  await review.getByRole('button',{name:'Adopt as new version and re-audit',exact:true}).click()
  const adoptedVersion=(await (await adoption).json()).id
  await expect(review.getByRole('combobox',{name:'Review version'}).locator(`option[value="${adoptedVersion}"]`)).toHaveCount(1,{timeout:30000})
  await review.getByRole('combobox',{name:'Review version'}).selectOption(adoptedVersion)
  await expect(review.getByRole('heading',{name:'Version 2 · review required',exact:true})).toBeVisible({timeout:offline || bothPolicies?720000:360000})
  const child=await review.getByRole('combobox',{name:'Review version',exact:true}).inputValue()
  async function acceptIssues(){
    const state=await (await page.request.get(`/api/v1/versions/${child}/review`)).json()
    for(const item of state.items.filter((i:{resolved:boolean})=>!i.resolved)){
      const finding=review.locator(`[data-finding-id="${item.finding_id}"]`)
      await finding.getByRole('combobox',{name:'Review action',exact:true}).selectOption('accept_as_is')
      await finding.getByLabel('Decision rationale',{exact:true}).fill('Reviewed the actual 30-minute clauses, independent Critic and carried issue. Explicitly accept this exact version for this party.')
      const response=page.waitForResponse(r=>r.url().endsWith('/decisions') && r.request().method()==='POST')
      await finding.getByRole('button',{name:'Record decision',exact:true}).click();expect((await response).status()).toBe(201)
    }
  }
  await acceptIssues();await page.getByRole('button',{name:'Sign out',exact:true}).click()
  await login(page,'demo-transport@example.test');await open(page);await acceptIssues()
  await review.getByRole('button',{name:'Request both-party approval',exact:true}).click()
  await review.getByRole('button',{name:'Approve this exact version',exact:true}).click()
  await expect(review.locator('.approval-box')).toContainText('Approved')
  await page.getByRole('button',{name:'Sign out',exact:true}).click()
  await login(page,'demo-school@example.test');await open(page)
  await review.getByRole('button',{name:'Approve this exact version',exact:true}).click()
  await expect(review.getByRole('heading',{name:'Version 2 · approved',exact:true})).toBeVisible()
  await chat.getByRole('combobox',{name:'Chat version',exact:true}).selectOption(child)
  await chat.getByRole('button',{name:'What is the audit status?',exact:true}).click()
  await expect(chat.locator('.chat-message.assistant')).toContainText('Saved record lookup')
  await chat.getByRole('button',{name:'Explain the replacement bus deadline.',exact:true}).click()
  await expect(chat.getByRole('button',{name:'Cancel answer',exact:true})).toBeVisible()
  await page.reload();await open(page)
  await chat.getByRole('combobox',{name:'Chat version',exact:true}).selectOption(child)
  await expect(chat.locator('.chat-message.assistant').filter({hasText:'Fresh model answer'})).toBeVisible({timeout:offline?420000:240000})
  await expect(chat.locator('.chat-message.assistant').last()).toContainText('30 minutes')
  await expect(chat.locator('.chat-message.assistant').last()).toContainText('llama3.1:8b')
  await chat.getByRole('button',{name:/Citation 1/}).first().click()
  await expect(chat.locator('.citation-viewer')).toContainText('30 minutes')
  await chat.getByRole('button',{name:'Close chat citation',exact:true}).click()
  await chat.getByRole('button',{name:'Explain the replacement bus deadline.',exact:true}).click()
  await expect(chat.locator('.chat-message.assistant').last()).toContainText('Cached answer')
  await chat.getByRole('button',{name:'Was the bus late yesterday?',exact:true}).click()
  await expect(chat.locator('.chat-message.assistant').last()).toContainText('No operational evidence')
  await chat.getByLabel('Your question',{exact:true}).fill('What cancellation fee is payable?')
  const submittedFee=page.waitForResponse(r=>r.request().method()==='POST' && r.url().endsWith('/chat/jobs'))
  await chat.getByRole('button',{name:'Ask avatar',exact:true}).click()
  const feeJob=await (await submittedFee).json()
  expect(feeJob.id).toBeTruthy()
  const feeAnswer=chat.locator(`.chat-message.assistant[data-job-id="${feeJob.id}"]`)
  await expect(feeAnswer).toContainText('Evidence insufficient',{timeout:offline?420000:240000})
  await expect(feeAnswer).toContainText('llama3.1:8b')
  const history=await (await page.request.get(`/api/v1/contracts/${contract.id}/chat/history?version_id=${child}`)).json()
  expect(history.messages.find((m:{role:string;job_id:string})=>m.role==='assistant' && m.job_id===feeJob.id)).toMatchObject({job_state:'completed',answer:{mode:'fresh_generation',insufficient:true,version_id:child}})
  const exported=await (await page.request.get(`/api/v1/versions/${child}/exports/json`)).json()
  if (bothPolicies) {
    const policies = exported.sources.filter((source: {kind: string}) => source.kind === 'policy')
    expect(policies.map((source: {filename: string}) => source.filename).sort())
      .toEqual(['phase06-policy.txt', 'provider-policy.txt'])
    expect(exported.sources.filter((source: {kind: string}) => source.kind === 'contract')).toHaveLength(1)
  }
  const actualModels=[...new Set([...exported.models.filter((m:{error:string|null})=>!m.error).map((m:{actual_model:string})=>m.actual_model),...history.messages.filter((m:{answer?:Answer})=>m.answer?.model).map((m:{answer:Answer})=>m.answer.model.actual_model)])]
  expect(actualModels.sort()).toEqual(['gemma3:4b','llama3.1:8b',offline?'phi3:mini':'openai/gpt-oss-120b',offline?'granite3.3:2b':'openai/gpt-oss-20b','qwen2.5:3b'].sort())
  await chat.screenshot({path:resolve(output,'chat-desktop.png')})
  await page.setViewportSize({width:390,height:844});await expect(page.locator('body')).toHaveJSProperty('scrollWidth',390)
  await chat.screenshot({path:resolve(output,'chat-mobile.png')})
  const versions=await (await page.request.get(`/api/v1/contracts/${contract.id}/versions`)).json()
  await chat.getByRole('combobox',{name:'Chat version',exact:true}).selectOption(versions.find((v:{version:number})=>v.version===1).id)
  await expect(chat.getByText('No questions for this version yet.',{exact:true})).toBeVisible()
  await page.getByRole('button',{name:'← All contracts',exact:true}).click()
  await page.locator('.contract-card').filter({hasText:'Fictional school transport agreement'}).first().click()
  await expect(chat.getByText('Create an audit version from indexed sources to start a cited conversation.',{exact:true})).toBeVisible()
  await page.getByRole('button',{name:'← All contracts',exact:true}).click();await open(page)
  const pending=page.waitForEvent('download');await review.getByRole('link',{name:'Download DOCX',exact:true}).click()
  await (await pending).saveAs(resolve(output,'approved-export.docx'))
  if (process.env.PG_E2E_POLICY_IMPACT === 'true') await verifyPolicyImpact(page, child)
  // Separate browser context confirms counterpart cannot read the owner's jobs/history.
  const other=await browser.newContext();const partner=await other.newPage();await login(partner,'demo-transport@example.test')
  expect((await partner.request.get(`/api/v1/contracts/${contract.id}/chat/history?version_id=${child}`)).status()).toBe(200)
  expect((await (await partner.request.get(`/api/v1/contracts/${contract.id}/chat/history?version_id=${child}`)).json()).messages).toEqual([])
  expect((await partner.request.get(`/api/v1/jobs/${history.messages[0].job_id}`)).status()).toBe(404)
  await other.close()
  // Give a second fictional administrator authority, then revoke this user's membership.
  const me=await (await page.request.get('/api/v1/auth/me')).json();const org=me.memberships.find((m:{organization:{slug:string}})=>m.organization.slug==='demo-school').organization.id
  const account=await page.request.post(`/api/v1/organizations/${org}/memberships`,{headers:{'X-CSRF-Token':me.csrf_token},data:{email:'phase06-admin@example.test',display_name:'Fictional second administrator',initial_password:'Fictional-phase06-only-2026',role:'org_admin'}})
  expect(account.status()).toBe(201)
  const admin=await browser.newContext();const auth=await admin.request.post('http://127.0.0.1:5173/api/v1/auth/login',{data:{email:'phase06-admin@example.test',password:'Fictional-phase06-only-2026'}})
  expect(auth.status()).toBe(200)
  const csrf=(await auth.json()).csrf_token
  const members=await (await admin.request.get(`http://127.0.0.1:5173/api/v1/organizations/${org}/memberships`)).json()
  const revoked=members.find((m:{user:{id:string}})=>m.user.id===me.user.id)
  expect((await admin.request.put(`http://127.0.0.1:5173/api/v1/organizations/${org}/memberships/${revoked.id}`,{headers:{'X-CSRF-Token':csrf},data:{role:'org_admin',active:false}})).status()).toBe(200)
  expect((await page.request.get(`/api/v1/contracts/${contract.id}/chat/history?version_id=${child}`)).status()).toBe(404)
  expect((await page.request.get(`/api/v1/jobs/${history.messages[0].job_id}`)).status()).toBe(404)
  expect((await page.request.post(`/api/v1/contracts/${contract.id}/chat/jobs`,{headers:{'X-CSRF-Token':me.csrf_token},data:{request_id:crypto.randomUUID(),contract_version_id:child,question:'Explain the replacement bus deadline.'}})).status()).toBe(404)
  expect((await page.request.get(`/api/v1/sources/${history.messages.find((m:{answer?:Answer})=>m.answer?.citations?.length).answer.citations[0].source_id}`)).status()).toBe(404)
  await admin.close()
  writeFileSync(resolve(output,'browser-evidence.json'),JSON.stringify({seconds:(Date.now()-started)/1000,contract_id:contract.id,version_id:child,actualModels,exported,history,revocation:'history/jobs/sources/cache-submit denied',errors},null,2))
  expect(errors).toEqual([])
})
type Answer={model:{actual_model:string};citations:{source_id:string}[]}

/** Run after both parties have approved the test contract. */
async function verifyPolicyImpact(page:Page, approvedVersionId:string) {
  const url = `/api/v1/versions/${approvedVersionId}/exports/json`
  const before = await (await page.request.get(url)).json()
  const sources = page.locator('#contract-sources')
  await sources.locator('.source-row').filter({hasText:'phase06-policy.txt'}).getByRole('button',{name:'New version',exact:true}).click()
  await sources.getByLabel('File (PDF, DOCX or UTF-8 TXT)',{exact:true}).setInputFiles({
    name:'updated-school-policy.txt',mimeType:'text/plain',
    buffer:Buffer.from('School policy: a replacement bus must arrive within 20 minutes of a breakdown.'),
  })
  await sources.getByRole('button',{name:'Upload & process'}).click()
  await expect(sources.locator('.source-row').filter({hasText:'updated-school-policy.txt'})).toContainText('Index ready',{timeout:120000})
  await sources.getByRole('button',{name:'Analyze policy change'}).click()
  const old = sources.getByLabel('Old policy version')
  const originalOption = old.locator('option').filter({hasText:'phase06-policy.txt · v1'})
  await old.selectOption(await originalOption.getAttribute('value') as string)
  await sources.getByLabel('New policy version').selectOption({index:1})
  await sources.getByRole('button',{name:'Run analysis',exact:true}).click()
  const results = sources.getByRole('region',{name:'Impact results'})
  await expect(results).toContainText('Review required')
  await results.locator('summary').filter({hasText:'New wording'}).click()
  await expect(results.getByText('School policy: a replacement bus must arrive within 20 minutes of a breakdown.',{exact:true})).toBeVisible()
  await results.getByRole('button',{name:'Open approved version in Review'}).click()
  await expect(page.getByRole('heading',{name:'Version 2 · approved',exact:true})).toBeInViewport()
  expect(await (await page.request.get(url)).json()).toEqual(before)
}
