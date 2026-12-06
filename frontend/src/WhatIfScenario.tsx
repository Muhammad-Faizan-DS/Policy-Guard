import {useEffect, useState} from 'react'
import {call} from './workspace-api'
import {events, runClock, type Clock, type EventKey, type Incident} from './scenario-clock'
import './what-if.css'

type SourceRule = Clock & {kind:'policy'|'contract'; source_id:string; filename:string; source_version:number;
  passages:{section:number; text:string; location:{page?:number; paragraph?:number; line_start?:number}}[]}
type Rules = {version_id:string; version:number; rules:SourceRule[]}
const example:Incident = {breakdown:'2026-11-29T08:00',notification:'2026-11-29T08:10',arrival:'2026-11-29T08:35'}
const empty:Incident = {breakdown:'',notification:'',arrival:''}
const stamp = (ms:number|null) => ms === null ? '—' : new Date(ms).toISOString().replace('T',' ').split(':').slice(0,2).join(':')

function Outcome({rule,input,name}:{rule:SourceRule;input:Incident;name:string}) {
  const result = runClock(rule,input)
  const margin = result.margin === null ? '—' : result.margin === 0 ? 'Exactly on the deadline'
    : Math.abs(result.margin) + (result.margin > 0 ? ' minutes early' : ' minutes late')
  return <section aria-label={name+' result'} className="scenario-outcome">
    <h5 data-outcome={result.status}>{result.status}</h5><p>{result.reason}</p>
    <dl><dt>Start time</dt><dd>{stamp(result.start)}</dd><dt>Due time</dt><dd>{stamp(result.due)}</dd>
      <dt>Actual arrival</dt><dd>{stamp(result.arrival)}</dd><dt>Elapsed</dt><dd>{result.elapsed === null ? '—' : result.elapsed+' minutes'}</dd>
      <dt>Early or late</dt><dd>{margin}</dd></dl>
  </section>
}

export default function WhatIfScenario({versionId,number}:{versionId:string;number:number}) {
  const [rules,setRules]=useState<Rules|null>(null), [error,setError]=useState(''), [attempt,retry]=useState(0)
  const [input,setInput]=useState<Incident>(empty), [ran,setRan]=useState(false)
  useEffect(()=>{
    const controller=new AbortController()
    setError('')
    call<Rules>('/versions/'+versionId+'/scenario-rules','GET',undefined,controller.signal)
      .then(value=>{if(!controller.signal.aborted && value.version_id===versionId)setRules(value)})
      .catch(e=>{if(!controller.signal.aborted)setError(e instanceof Error ? e.message : 'Could not load scenario rules.')})
    return ()=>controller.abort()
  },[versionId,attempt])
  function caption(rule:SourceRule) {
    const multiple=rules?.rules.some(other=>other!==rule && other.source_id===rule.source_id)
    return multiple && rule.start ? rule.filename+' · '+events[rule.start] : rule.filename
  }
  return <section className="scenario-panel" aria-label="Hypothetical scenario">
    <h3>Hypothetical scenario</h3><p>Version {number} · <code>{versionId}</code>. Times and results stay in this panel.</p>
    {error && <p role="alert">{error} <button className="secondary" onClick={()=>retry(attempt+1)}>Retry</button></p>}
    {!error && !rules && <p role="status">Loading cited clauses…</p>}
    {rules && <>
      <h4>Source-backed clocks</h4><div className="scenario-grid">{rules.rules.map(rule=><article key={rule.source_id+rule.start}>
        <h5>{rule.kind==='policy'?'Policy':'Contract'} · {caption(rule)}</h5>
        {rule.passages.map((s,i)=><div key={s.section+'-'+i}><blockquote>{s.text}</blockquote>
          <a href={'/api/v1/document-versions/'+rule.source_id+'/original'}>{rule.filename} · v{rule.source_version} · section {s.section}{s.location.page ? ' · page '+s.location.page : ''}</a></div>)}
        <dl><dt>Clock starts</dt><dd>{rule.start ? events[rule.start] : 'Undetermined'}</dd>
          <dt>Clock stops</dt><dd>{rule.end ? events[rule.end] : 'Undetermined'}</dd>
          <dt>Allowed duration</dt><dd>{rule.minutes === null ? 'Undetermined' : rule.minutes+' minutes'}</dd></dl>
        {rule.issue && <p>{rule.issue}</p>}
      </article>)}</div>
      <form onSubmit={e=>{e.preventDefault();setRan(true)}}>
        <h4>Incident date and time (UTC)</h4>
        <div className="scenario-inputs">{(Object.keys(events) as EventKey[]).map(key=>
          <label className="field" key={key}>{events[key]}
            <input type="datetime-local" value={input[key]} onChange={e=>setInput({...input,[key]:e.target.value})}/></label>)}</div>
        <div className="source-actions"><button type="submit">Run scenario</button>
          <button type="button" className="secondary" onClick={()=>setInput({...example})}>Use example times</button></div>
      </form>
      {ran && <section aria-label="Scenario results" aria-live="polite"><h4>Scenario results</h4>
        <div className="scenario-grid">{rules.rules.map(rule=><article key={rule.source_id+rule.start}><h5>{rule.kind==='policy'?'Policy':'Contract'} · {caption(rule)}</h5>
          <Outcome rule={rule} input={input} name={caption(rule)}/></article>)}</div></section>}
    </>}
  </section>
}
