import React,{useEffect,useState} from 'react'
import {call,Contract,Me} from './workspace-api'

type Version={id:string;version:number;state:string;document_version_ids:string[]}
type Source={id:string;document_id:string;filename:string;version:number;kind:string;visibility:string;index_state:string}
type AuditRow={id:string;contract_version_id:string;job_id:string;state:string}
type Detail={id:string;state:string;version:Version;inventory_complete:boolean;coverage_complete:boolean;
  job:{id:string;state:string;last_error:string|null;next_attempt_at:number};
  inventory:{id:string;state:string;reason:string;location:Record<string,unknown>}[];
  coverage:{id:string;requirement:string;source_id:string;state:string;searched_scope:{exhaustive:boolean;total_windows?:number;windows?:unknown[]};
    finding:{classification:string;explanation:string;source_ids:string[]}|null;
    critics:{judgment:string;explanation:string;source_ids:string[]}[]}[];
  models:{id:string;role:string;provider:string;requested_model:string;actual_model:string|null;error:string|null}[]}
const human=(text:string)=>text.replaceAll('_',' ')
const terminal=['waiting_review','completed','failed','cancelled']

export default function Audits({contract,me}:{contract:Contract;me:Me}){
  const [versions,setVersions]=useState<Version[]>([]),[sources,setSources]=useState<Source[]>([]),[audits,setAudits]=useState<AuditRow[]>([])
  const [selected,setSelected]=useState<string[]>([]),[versionId,setVersionId]=useState(''),[auditId,setAuditId]=useState('')
  const [detail,setDetail]=useState<Detail|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState('')
  const [citation,setCitation]=useState<{filename:string;text:string;location:Record<string,unknown>}|null>(null)
  const [event,setEvent]=useState('')
  const canWrite=me.memberships.some(m=>m.role!=='viewer' && contract.parties.some(p=>p.organization.id===m.organization.id &&
    (m.role==='org_admin' || p.assignments.some(a=>a.user_id===me.user.id && ['reviewer','approver'].includes(a.role)))))
  async function refresh(signal?:AbortSignal){
    const [v,s,a]=await Promise.all([call<Version[]>(`/contracts/${contract.id}/versions`,'GET',undefined,signal),
      call<Source[]>(`/contracts/${contract.id}/documents`,'GET',undefined,signal),call<AuditRow[]>(`/contracts/${contract.id}/audits`,'GET',undefined,signal)])
    if(signal?.aborted)return
    setVersions(v);setSources(s.filter(x=>x.visibility==='shared' && x.index_state==='ready'));setAudits(a)
  }
  async function action(work:()=>Promise<void>){setBusy(true);setError('');try{await work()}catch(e){setError(e instanceof Error?e.message:'Request failed')}finally{setBusy(false)}}
  useEffect(()=>{if(contract.state!=='active')return;const controller=new AbortController()
    const load=()=>void refresh(controller.signal).catch(e=>{if(!controller.signal.aborted){setError(String(e));setVersions([]);setSources([]);setDetail(null);setCitation(null)}})
    load();const timer=setInterval(load,2500);return()=>{controller.abort();clearInterval(timer)}},[contract.id,contract.state])
  useEffect(()=>{setDetail(null);setCitation(null);if(!auditId)return;const controller=new AbortController()
    const load=()=>void call<Detail>(`/audits/${auditId}`,'GET',undefined,controller.signal).then(d=>{if(!controller.signal.aborted)setDetail(d)})
      .catch(e=>{if(!controller.signal.aborted){setError(String(e));setDetail(null);setCitation(null)}})
    load();const timer=setInterval(load,1500);return()=>{controller.abort();clearInterval(timer)}},[auditId])
  useEffect(()=>{if(!detail || terminal.includes(detail.job.state))return
    const events=new EventSource(`/api/v1/jobs/${detail.job.id}/events`)
    events.addEventListener('job',e=>{try{const item=JSON.parse((e as MessageEvent).data);setEvent(human(item.kind)+(item.data.role?` · ${item.data.role}`:''))}catch{setEvent('Progress update unavailable')}})
    events.addEventListener('access_revoked',()=>{setDetail(null);setCitation(null);events.close()})
    return()=>events.close()
  },[detail?.job.id,detail?.job.state])
  if(contract.state!=='active')return null
  const chosen=versions.find(v=>v.id===versionId)
  const cite=(id:string)=>void action(async()=>setCitation(await call(`/sources/${id}`)))
  return <section id="contract-audit" className="panel audit-panel"><div className="panel-heading"><div><h2>Version-bound audit</h2><p>Extract requirements, compare the contract and obtain an independent Critic check.</p></div><span className="pill neutral">Human approval required</span></div>
    {error && <p role="alert" className="notice error">{error}</p>}
    {canWrite && <form onSubmit={e=>{e.preventDefault();void action(async()=>{const result=await call<Version>(`/contracts/${contract.id}/versions`,'POST',{
      request_id:crypto.randomUUID(),expected_latest:Math.max(0,...versions.map(v=>v.version)),document_version_ids:selected});setVersionId(result.id);setSelected([]);await refresh()})}}>
      <h3>Create an immutable audit version</h3><p className="hint">Select one contract draft and at least one policy. Only indexed, shared documents appear. Use one version of each document.</p>
      {!sources.length && <p>Upload and index shared source documents first.</p>}
      {sources.map(s=><label className="audit-source" key={s.id}><input type="checkbox" disabled={busy} checked={selected.includes(s.id)} onChange={e=>setSelected(old=>e.target.checked?[...old,s.id]:old.filter(id=>id!==s.id))}/><span>{s.filename} · v{s.version} · {s.kind}</span></label>)}
      <button disabled={busy || selected.length<2}>Create audit version</button>
    </form>}
    <div className="audit-controls"><label className="field">Contract version<select value={versionId} onChange={e=>setVersionId(e.target.value)}><option value="">Select a version</option>{versions.map(v=><option key={v.id} value={v.id}>Version {v.version} · {human(v.state)}</option>)}</select></label>
      {canWrite && <button disabled={busy || !chosen || !['draft','review_required'].includes(chosen.state)} onClick={()=>void action(async()=>{const job=await call<{payload:{audit_run_id:string}}>(`/contracts/${contract.id}/audits`,'POST',{contract_version_id:versionId,request_id:crypto.randomUUID()});setAuditId(job.payload.audit_run_id);await refresh()})}>Start audit</button>}
    </div>
    <p className="hint">Cloud processing requires operator, both-party, organization and every-document consent. Otherwise the configured verified local fallback is required.</p>
    {!!audits.length && <label className="field">Audit history<select value={auditId} onChange={e=>setAuditId(e.target.value)}><option value="">Select an audit</option>{audits.map((a,i)=><option key={a.id} value={a.id}>Audit {audits.length-i} · {human(a.state)}</option>)}</select></label>}
    {detail && <div className="audit-results"><h3>Version {detail.version.version} · {human(detail.job.state)}</h3>
      <p role="status">{detail.inventory.filter(x=>x.state==='processed').length}/{detail.inventory.length} source sections processed · {detail.coverage.filter(x=>x.state==='checked').length}/{detail.coverage.length} requirements checked</p>
      {!terminal.includes(detail.job.state) && <p className="hint">{event || 'Waiting for worker progress'}</p>}
      {detail.job.last_error && <p className="notice error">{human(detail.job.last_error)}</p>}
      {detail.job.state==='waiting_quota' && <p>Worker released while waiting. Next attempt after {new Date(detail.job.next_attempt_at*1000).toLocaleTimeString()}.</p>}
      {canWrite && !terminal.includes(detail.job.state) && <button className="secondary" onClick={()=>void action(async()=>{await call(`/jobs/${detail.job.id}/cancel`,'POST')})}>Cancel audit</button>}
      {canWrite && ['failed','cancelled'].includes(detail.job.state) && <button onClick={()=>void action(async()=>{await call(`/jobs/${detail.job.id}/resume`,'POST')})}>Resume audit</button>}
      <p className="hint">{detail.inventory_complete?'All source sections processed.':'Source inventory has unresolved or unprocessed sections.'} {detail.coverage_complete?'All extracted requirements checked.':'Coverage is incomplete or needs review.'} These counts do not establish compliance or approval.</p>
      <details><summary>Source-section inventory</summary>{detail.inventory.map(s=><p key={s.id}>{human(s.state)} · {s.reason}</p>)}</details>
      {detail.coverage.map(c=><article className="audit-finding" key={c.id}><div className="toolbar"><h3>{c.finding?human(c.finding.classification):'Awaiting assessment'}</h3><span className="pill neutral">{human(c.state)}</span></div><p>{c.requirement}</p><button className="text-button" onClick={()=>cite(c.source_id)}>Policy evidence</button>
        {c.finding && <><p>{c.finding.explanation}</p><div className="source-actions">{[...new Set(c.finding.source_ids)].map((id,i)=><button className="text-button" key={id} onClick={()=>cite(id)}>Source {i+1}</button>)}</div></>}
        {c.critics.map((critic,i)=><div key={i}><strong>Independent Critic: {human(critic.judgment)}</strong><p>{critic.explanation}</p></div>)}
        {!!c.searched_scope.total_windows && <p className="hint">{c.searched_scope.windows?.length || 0}/{c.searched_scope.total_windows} contract windows independently checked.</p>}
        {!c.searched_scope.exhaustive && <p className="error-text">Contract search is incomplete; no full-coverage or missing-clause conclusion is available.</p>}
      </article>)}
      <details><summary>Actual model runs</summary>{detail.models.map(m=><p key={m.id}>{m.role} · {m.provider} · {m.actual_model || m.requested_model} {m.error?`· ${human(m.error)}`:''}</p>)}</details>
    </div>}
    {citation && <div className="citation-viewer"><div className="toolbar"><h3>{citation.filename}</h3><button className="text-button" onClick={()=>setCitation(null)}>Close audit citation</button></div><p className="hint">{Object.entries(citation.location).map(([k,v])=>`${human(k)}: ${v}`).join(' · ')}</p><pre>{citation.text}</pre></div>}
  </section>
}
