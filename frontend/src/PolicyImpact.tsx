import {useRef, useState} from 'react'
import {call} from './workspace-api'

type Policy = {id:string; document_id:string; filename:string; version:number; owner_organization_id:string}
type Evidence = {version_id:string; filename:string; version:number; section:number|null; text:string}
type Change = {before:Evidence[]; after:Evidence|null}
type Assessment = {change:number; status:string; reason:string; clause:Evidence; clauses?:Evidence[]}
type Agreement = {agreement_id:string; agreement:string; version_id:string; version:number; matched_policy:Evidence; assessments:Assessment[]}
type Report = {id:string; owner:string; old:Evidence; new:Evidence; changes:Change[]; agreements:Agreement[]}

function SourceEvidence({label, source}:{label:string; source:Evidence}) {
  return <details><summary>{label} · {source.filename} · v{source.version}{source.section && ` · section ${source.section}`}</summary>
    {source.text && <blockquote>{source.text}</blockquote>}
    <a href={`/api/v1/document-versions/${source.version_id}/original`}>Download original source</a>
  </details>
}

export default function PolicyImpact({policies, ownerName, openReview}:{
  policies:Policy[]; ownerName:(id:string)=>string; openReview:(contract:string, version:string)=>void
}) {
  const [oldId,setOld]=useState(''), [newId,setNew]=useState('')
  const [report,setReport]=useState<Report|null>(null), [error,setError]=useState(''), [busy,setBusy]=useState(false)
  const submission=useRef(''), running=useRef(false)
  const old=policies.find(p=>p.id===oldId)
  const newer=policies.filter(p=>p.document_id===old?.document_id && p.version>(old?.version ?? 0))
  const next=newer.find(p=>p.id===newId)
  function reset() { setReport(null); setError(''); submission.current='' }
  async function analyze() {
    if (!old || !next || running.current) return
    running.current=true; setBusy(true); setError('')
    submission.current ||= crypto.randomUUID()
    try {
      setReport(await call<Report>('/policy-impact','POST',{request_id:submission.current,old_id:old.id,new_id:next.id}))
    } catch(e) { setError(e instanceof Error?e.message:'Analysis failed') }
    finally { running.current=false; setBusy(false) }
  }
  const label=(p:Policy)=>`${p.filename} · v${p.version} · ${ownerName(p.owner_organization_id)} · ${p.id.slice(0,8)}`
  const needingReview=report?.agreements.filter(a=>a.assessments.some(i=>i.status==='Review required')).length ?? 0
  const uncertain=report?.agreements.filter(a=>a.assessments.some(i=>i.status==='Insufficient evidence')).length ?? 0
  return <section aria-label="Policy change impact" className="citation-viewer">
    <h3>Policy change impact</h3><p>Compare indexed versions of the same policy against previously approved agreements you can review.</p>
    <label className="field">Old policy version<select value={oldId} disabled={busy} onChange={e=>{reset();setOld(e.target.value);setNew('')}}>
      <option value="">Select old version</option>{policies.map(p=><option key={p.id} value={p.id}>{label(p)}</option>)}</select></label>
    <label className="field">New policy version<select value={newId} disabled={!old || busy} onChange={e=>{reset();setNew(e.target.value)}}>
      <option value="">Select new version</option>{newer.map(p=><option key={p.id} value={p.id}>{label(p)}</option>)}</select></label>
    {old && !newer.length && <p>Use New version on this policy in the source library, then wait for Index ready.</p>}
    {old && next && <details><summary>{ownerName(old.owner_organization_id)} · Version {old.version} → Version {next.version}</summary>
      <p>Old version <code>{old.id}</code></p><p>New version <code>{next.id}</code></p></details>}
    <button disabled={!next || busy} onClick={()=>{if(report) submission.current='';void analyze()}}>{busy?'Analyzing…':report?'Run new analysis':'Run analysis'}</button>
    {error && <p role="alert">{error}</p>}
    {report && <section aria-label="Impact results"><h3>Impact results</h3>
      <a href={`/api/v1/policy-impact/${report.id}`} target="_blank" rel="noreferrer">Open saved analysis record</a>
      <p>{report.agreements.length} approved agreement version(s) in scope. Matching uses the old source content and its owner.</p>
      {!report.agreements.length && <p>No accessible approved agreement versions used this old policy.</p>}
      {report.agreements.length>0 && report.changes.length>0 && <p>{needingReview} version(s) require review.
        {' '}{uncertain} version(s) have changes with insufficient evidence.
        {!needingReview && !uncertain && ' All assessed versions still meet the changed requirements.'}</p>}
      {!report.changes.length && <p>No wording changes found in the extracted policy text.</p>}
      {report.changes.map((c,i)=><article key={i}><h4>Policy change {i+1}</h4>
        {c.before.length?c.before.map((s,j)=><SourceEvidence key={j} label="Previous wording" source={s}/>):<p>New requirement added.</p>}
        {c.after?<SourceEvidence label="New wording" source={c.after}/>:<p>Previous wording removed.</p>}</article>)}
      {report.agreements.map(a=><article key={a.version_id}><h4>{a.agreement} · Version {a.version}</h4>
        <SourceEvidence label="Policy used at approval" source={a.matched_policy}/>
        {a.assessments.map(item=><section key={item.change}><strong>Change {item.change+1} · {item.status}</strong><p>{item.reason}</p>
          {(item.clauses?.length ? item.clauses : [item.clause]).map((source,i)=>
            <SourceEvidence key={i} label="Approved contract evidence" source={source}/>)}</section>)}
        <button className="secondary" onClick={()=>openReview(a.agreement_id,a.version_id)}>Open approved version in Review</button>
      </article>)}</section>}
  </section>
}
