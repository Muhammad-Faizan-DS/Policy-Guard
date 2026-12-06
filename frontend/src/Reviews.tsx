import React,{useEffect,useRef,useState} from 'react'
import {call,Contract,Me} from './workspace-api'
const WhatIfScenario=React.lazy(()=>import('./WhatIfScenario'))

type Version={id:string;version:number;state:string;content_hash:string;parent_version_id:string|null}
type Finding={finding_id:string;classification:string;requirement:string;explanation:string;source_ids:string[];carried:boolean;resolved:boolean;
  processing_state:string;critics:{judgment:string;explanation:string}[]}
type Decision={id:string;finding_id:string;user_id:string;party_id:string;action:string;rationale:string;created_at:number}
type Review={version:Version;ready:boolean;reasons:string[];items:Finding[];decisions:Decision[];
  approvals:{id:string;party_id:string;authorized_user_id:string;approval_id:string|null}[];
  revisions:{id:string;state:string;job_id:string;proposed_version_id:string|null;decision_ids:string[];diff:string;model_run_ids:string[];explanations:string[]}[]}
const human=(text:string)=>text.replaceAll('_',' ')
const actions=[['accept_finding','Accept finding'],['challenge','Challenge'],['clarify','Request clarification'],['revise','Record revision decision'],['accept_as_is','Accept this version as-is / exception']]

export default function Reviews({contract,me,initialVersion}:{contract:Contract;me:Me;initialVersion?:string}){
  const scrollPending=useRef(Boolean(initialVersion))
  const [scenarioVersion,setScenarioVersion]=useState('')
  const [versions,setVersions]=useState<Version[]>([]),[versionId,setVersionId]=useState(initialVersion ?? ''),[review,setReview]=useState<Review|null>(null)
  const [partyId,setPartyId]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState(''),[loadError,setLoadError]=useState(''),[notice,setNotice]=useState('')
  const [citation,setCitation]=useState<{filename:string;text:string}|null>(null)
  const own=contract.parties.filter(p=>me.memberships.some(m=>m.organization.id===p.organization.id && m.role!=='viewer' &&
    (m.role==='org_admin' || p.assignments.some(a=>a.user_id===me.user.id && ['reviewer','approver'].includes(a.role)))))
  useEffect(()=>{setPartyId(own[0]?.id || '')},[contract.id,me.user.id])
  useEffect(()=>{if(contract.state!=='active')return;const controller=new AbortController()
    const load=()=>void call<Version[]>(`/contracts/${contract.id}/versions`,'GET',undefined,controller.signal).then(rows=>{
      if(controller.signal.aborted)return;setVersions(rows);setVersionId(old=>rows.some(r=>r.id===old)?old:rows[0]?.id || '')
    }).catch(e=>{if(!controller.signal.aborted){setError(String(e));setReview(null);setCitation(null)}})
    load();const timer=setInterval(load,2500);return()=>{controller.abort();clearInterval(timer)}
  },[contract.id,contract.state])
  useEffect(()=>{setReview(null);setCitation(null);if(!versionId)return;const controller=new AbortController()
    const load=()=>void call<Review>(`/versions/${versionId}/review`,'GET',undefined,controller.signal).then(value=>{
      if(!controller.signal.aborted){setReview(value);setLoadError('')}
    }).catch(e=>{if(!controller.signal.aborted){setLoadError(String(e));setReview(null);setCitation(null)}})
    load();const timer=setInterval(load,1800);return()=>{controller.abort();clearInterval(timer)}
  },[versionId])
  useEffect(()=>{if(scrollPending.current && review?.version.id===initialVersion && review){
    scrollPending.current=false;document.getElementById('contract-review')?.scrollIntoView()
  }},[review,initialVersion])
  async function action(work:()=>Promise<void>){setBusy(true);setError('');try{await work()}
    catch(e){setError(e instanceof Error?e.message:'Request failed')}finally{setBusy(false)}}
  if(contract.state!=='active' || !versions.length)return null
  const expected={expected_content_hash:review?.version.content_hash}
  const partyName=(id:string)=>contract.parties.find(p=>p.id===id)?.organization.name || 'Recorded party'
  const actorName=(id:string)=>contract.parties.flatMap(p=>p.assignments).find(a=>a.user_id===id)?.display_name || 'Recorded reviewer'
  const canReview=own.some(p=>p.id===partyId) && review?.version.state==='review_required' && versionId===versions[0]?.id
  return <section id="contract-review" className="panel review-panel"><div className="panel-heading"><div><h2>Review, revisions and approval</h2><p>Record each party’s decision, inspect proposed changes and approve an exact version.</p></div>
    <button className="secondary" aria-expanded={scenarioVersion===versionId} disabled={review?.version.id!==versionId || !!loadError}
      onClick={()=>setScenarioVersion(scenarioVersion===versionId?'':versionId)}>What-if scenario</button></div>
    <label className="field">Review version<select value={versionId} onChange={e=>{setScenarioVersion('');setVersionId(e.target.value);setNotice('')}}>{versions.map(v=><option key={v.id} value={v.id}>Version {v.version} · {human(v.state)}</option>)}</select></label>
    {scenarioVersion===versionId && review?.version.id===versionId && !loadError && <React.Suspense fallback={<p>Opening scenario…</p>}>
        <WhatIfScenario key={versionId} versionId={versionId} number={review.version.version}/>
      </React.Suspense>}
    <details><summary>Version timeline</summary>{versions.map(v=><p key={v.id}>Version {v.version} · {human(v.state)}{v.parent_version_id?' · based on an earlier version':''}</p>)}</details>
    {(error || loadError) && <p role="alert" className="notice error">{error || loadError}</p>}{notice && <p role="status">{notice}</p>}
    {!!own.length && <label className="field">Acting for party<select value={partyId} onChange={e=>setPartyId(e.target.value)}>{own.map(p=><option key={p.id} value={p.id}>{p.organization.name}</option>)}</select></label>}
    {review && <><h3>Version {review.version.version} · {human(review.version.state)}</h3>
      <p className="hint">Accepting a finding confirms the review result. A known conflict or unresolved issue requires each party’s explicit acceptance as-is, or a revision followed by another review. Models cannot approve.</p>
      {review.items.map(item=><article className="audit-finding" data-finding-id={item.finding_id} key={item.finding_id}><h3>{human(item.classification)}{item.carried?' · carried issue':''}</h3><p>{item.requirement}</p><p>{item.explanation}</p>
        {item.critics.map((c,i)=><p key={i}><strong>Independent Critic: {human(c.judgment)}.</strong> {c.explanation}</p>)}
        {item.processing_state==='needs_review' && <p className="notice">{item.resolved?'The Critic result remains unresolved. Both parties recorded explicit acceptance of this version below.':'The independent review is unresolved. Each party must review the evidence and explicitly accept this version as-is, or request another revision.'}</p>}
        <p>{item.resolved?'Resolved for this version':'Unresolved for this version'}</p><div className="source-actions">{item.source_ids.map((id,i)=><button className="text-button" key={id} onClick={()=>void action(async()=>setCitation(await call(`/sources/${id}`)))}>Review evidence {i+1}</button>)}</div>
        {canReview && <DecisionForm key={versionId+item.finding_id} disabled={busy} carried={item.carried} onSubmit={(decision,rationale)=>action(async()=>{
          await call(`/versions/${versionId}/decisions`,'POST',{...expected,request_id:crypto.randomUUID(),party_id:partyId,finding_id:item.finding_id,
            action:decision,rationale,source_ids:item.source_ids});setNotice('Decision recorded for this version.')})}/>}
        {review.decisions.filter(d=>d.finding_id===item.finding_id).map(d=><div className="decision-record" key={d.id}><strong>{partyName(d.party_id)} · {human(d.action)}</strong><p>{d.rationale}</p>
          <p className="hint">{new Date(d.created_at*1000).toLocaleString()} · {actorName(d.user_id)}</p>
          {canReview && d.action==='revise' && !item.carried && <button className="secondary" disabled={busy} onClick={()=>void action(async()=>{
            await call(`/versions/${versionId}/revisions`,'POST',{...expected,request_id:crypto.randomUUID(),decision_ids:[d.id]});setNotice('Repair Writer job queued from the recorded decision.')})}>Generate proposed revision</button>}
        </div>)}
      </article>)}
      {review.revisions.map(r=><article className="audit-finding" key={r.id}><h3>Proposed revision · {human(r.state)}</h3>
        {r.explanations.map((text,index)=><p key={index}>Writer explanation: {text}</p>)}
        {!!r.diff && <><p>Exact changes to the extracted contract text. Original files remain available.</p><pre className="review-diff">{r.diff}</pre></>}
        {!!r.model_run_ids.length && <p className="hint">Model-run references: {r.model_run_ids.join(', ')}</p>}
        {canReview && r.state==='proposed' && <button disabled={busy} onClick={()=>void action(async()=>{const child=await call<Version>(`/revisions/${r.id}/adopt`,'POST',{...expected,party_id:partyId});
          setVersionId(child.id);setNotice('New immutable draft created. Indexing and full re-audit are queued; previous approvals do not transfer.')})}>Adopt as new version and re-audit</button>}
        {!!partyId && ['queued','generating','waiting_quota'].includes(r.state) && <button className="secondary" disabled={busy} onClick={()=>void action(async()=>{await call(`/jobs/${r.job_id}/cancel`,'POST')})}>Cancel revision</button>}
        {!!partyId && ['failed','cancelled'].includes(r.state) && <button disabled={busy} onClick={()=>void action(async()=>{await call(`/jobs/${r.job_id}/resume`,'POST')})}>Resume revision</button>}
      </article>)}
      <div className="approval-box"><h3>Exact-version approval</h3><p className="hint">Content hash: {review.version.content_hash}</p>
        {!review.ready && <p>Review required: {review.reasons.map(r=>human(r.split(':')[0])).filter((r,i,all)=>all.indexOf(r)===i).join(', ')}.</p>}
        {canReview && <button disabled={busy || !review.ready} onClick={()=>void action(async()=>{await call(`/versions/${versionId}/approval-requests`,'POST',expected);setNotice('Approval requests recorded for the assigned representative of each party.')})}>Request both-party approval</button>}
        {review.approvals.map(a=><p key={a.id}>{partyName(a.party_id)} · {a.approval_id?'Approved':'Pending'}{' '}{!a.approval_id && a.authorized_user_id===me.user.id &&
          <button disabled={busy || review.version.state!=='ready_for_approval'} onClick={()=>void action(async()=>{await call(`/approval-requests/${a.id}/approve`,'POST',expected);setNotice('Your party’s exact-version approval was recorded.')})}>Approve this exact version</button>}</p>)}
        <p className="hint">Recorded approval is not an electronic signature.</p>
      </div>
      <div className="source-actions" aria-label="Version exports">{(['md','json','docx'] as const).map(format=><a key={format} href={`/api/v1/versions/${versionId}/exports/${format}`}>Download {format.toUpperCase()}</a>)}</div>
    </>}
    {citation && <div className="citation-viewer"><div className="toolbar"><h3>{citation.filename}</h3><button className="text-button" onClick={()=>setCitation(null)}>Close review citation</button></div><pre>{citation.text}</pre></div>}
  </section>
}

function DecisionForm({disabled,carried,onSubmit}:{disabled:boolean;carried:boolean;onSubmit:(action:string,rationale:string)=>Promise<void>}){
  const [action,setAction]=useState('accept_finding'),[rationale,setRationale]=useState('')
  return <form onSubmit={e=>{e.preventDefault();void onSubmit(action,rationale)}}><label className="field">Review action<select value={action} onChange={e=>setAction(e.target.value)}>{actions.filter(([id])=>!carried || id!=='revise').map(([id,label])=><option key={id} value={id}>{label}</option>)}</select></label>
    <label className="field">Decision rationale<textarea minLength={5} maxLength={700} required value={rationale} onChange={e=>setRationale(e.target.value)}/></label>
    <button disabled={disabled || rationale.trim().length<5}>Record decision</button>
  </form>
}
