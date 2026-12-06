import React,{useEffect,useRef,useState} from 'react'
import {call,Contract,Me} from './workspace-api'

type Version={id:string;version:number;state:string}
type Citation={source_id:string;document_version_id:string;filename:string;quote:string;location:Record<string,unknown>}
type Answer={answer:string;mode:string;version_state:string;insufficient:boolean;notice:string;citations:Citation[];
  references:{kind:string;id:string;label:string}[];model:{actual_model:string;provider:string;run_id:string}|null}
type Message={id:string;role:string;content:string;answer:Answer;job_id:string;job_state:string;error:string|null}
type History={version:Version;messages:Message[]}
const terminal=['completed','failed','cancelled']
const human=(value:string)=>value.replaceAll('_',' ')
const labels:Record<string,string>={direct_lookup:'Saved record lookup · no model',fresh_generation:'Fresh model answer',cache:'Cached answer',fallback:'Fallback model answer',retrieval_abstention:'No retrieved evidence'}
const recordQuestions=['What is the audit status?','Who can approve this contract?','Official contacts']

export default function Chat({contract,me}:{contract:Contract;me:Me}){
  const [versions,setVersions]=useState<Version[]>([]),[versionId,setVersionId]=useState(''),[savedHistory,setHistory]=useState<History|null>(null)
  const history=savedHistory?.version.id===versionId?savedHistory:null
  const selectedVersion=useRef(versionId)
  selectedVersion.current=versionId
  const chips=recordQuestions.concat(contract.category==='school_transport' ? ['Explain the replacement bus deadline.','Was the bus late yesterday?'] : ['Explain the main service obligations.'])
  const [question,setQuestion]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState(''),[progress,setProgress]=useState('')
  const [citation,setCitation]=useState<{filename:string;text:string;location:Record<string,unknown>}|null>(null)
  const cursor=useRef(0)
  const active=history?.messages.slice().reverse().find(m=>m.role==='user' && !terminal.includes(m.job_state))
  async function refresh(signal?:AbortSignal){
    if(!versionId)return
    const data=await call<History>(`/contracts/${contract.id}/chat/history?version_id=${versionId}`,'GET',undefined,signal)
    if(!signal?.aborted && selectedVersion.current===versionId)setHistory(data)
  }
  async function openCitation(id:string){
    try{
      const source=await call<NonNullable<typeof citation>>(`/sources/${id}`)
      if(selectedVersion.current===versionId)setCitation(source)
    }catch(e){
      if(selectedVersion.current===versionId){setCitation(null);setError(e instanceof Error?e.message:'Citation unavailable')}
    }
  }
  useEffect(()=>{
    const c=new AbortController()
    const load=()=>void call<Version[]>(`/contracts/${contract.id}/versions`,'GET',undefined,c.signal).then(rows=>{
      if(c.signal.aborted)return;setVersions(rows);setVersionId(old=>rows.some(v=>v.id===old)?old:rows[0]?.id || '')
    }).catch(e=>{if(!c.signal.aborted){setVersions([]);setHistory(null);setError(e.message)}})
    load();const timer=setInterval(load,3000)
    return()=>{c.abort();clearInterval(timer)}
  },[contract.id])
  useEffect(()=>{
    setHistory(null);setCitation(null);setError('');setProgress('');cursor.current=0
    const c=new AbortController()
    const load=()=>void refresh(c.signal).catch(e=>{if(!c.signal.aborted){setHistory(null);setCitation(null);setError(e.message)}})
    load();const timer=setInterval(load,1800)
    return()=>{c.abort();clearInterval(timer)}
  },[contract.id,versionId,me.user.id])
  useEffect(()=>{
    if(!active)return
    const stream=new EventSource(`/api/v1/jobs/${active.job_id}/events?after=${cursor.current}`)
    stream.addEventListener('job',event=>{
      const e=event as MessageEvent
      try{
        const item=JSON.parse(e.data);cursor.current=Number(e.lastEventId)||cursor.current
        setProgress(item.kind==='model_stream'?`Receiving model response · ${item.data.received_characters} characters (validation pending)`:
          human(item.kind)+(item.data.model?` · ${item.data.model}`:''))
        if(['answer','completed','failed','cancelled'].includes(item.kind))void refresh().catch(()=>undefined)
      }catch{setProgress('Progress data unavailable')}
    })
    stream.addEventListener('access_revoked',()=>{setHistory(null);setCitation(null);setError('Access changed. Refresh your contract selection.');stream.close()})
    stream.onerror=()=>setProgress('Reconnecting to saved job events…')
    return()=>stream.close()
  },[active?.job_id])
  async function ask(text:string){
    if(!versionId || busy || active)return
    setBusy(true);setError('');setProgress('Submitting question…');cursor.current=0
    try{
      await call(`/contracts/${contract.id}/chat/jobs`,'POST',{request_id:crypto.randomUUID(),contract_version_id:versionId,question:text})
      setQuestion('');await refresh()
    }catch(e){setError(e instanceof Error?e.message:'Question failed')}finally{setBusy(false)}
  }
  async function jobAction(id:string,action:string){
    setError('');try{await call(`/jobs/${id}/${action}`,'POST');cursor.current=0;await refresh()}catch(e){setError(e instanceof Error?e.message:'Job action failed')}
  }
  if(contract.state!=='active')return null
  const selected=versions.find(v=>v.id===versionId)
  return <section id="contract-chat" className="panel chat-panel" aria-label="Contract avatar chat"><div className="panel-heading"><div className="chat-heading"><span className="chat-avatar" aria-hidden="true">{contract.title.slice(0,1).toUpperCase()}</span><div><h2>Ask this contract</h2><p>Private conversation for your account, using the selected version’s shared evidence.</p></div></div></div>
    <label className="field">Chat version<select value={versionId} onChange={e=>setVersionId(e.target.value)}><option value="">Select a version</option>{versions.map(v=><option key={v.id} value={v.id}>Version {v.version} · {human(v.state)}</option>)}</select></label>
    {selected && <p className="chat-context">Version {selected.version} · <strong>{['approved','superseded'].includes(selected.state)?human(selected.state):'proposed / '+human(selected.state)}</strong></p>}
    <p className="hint">A contract records promises. Trip, attendance or other operational evidence is needed to establish actual service performance. Replies use bounded retrieved passages, not a complete new audit.</p>
    {error && <p className="notice error" role="alert">{error}</p>}
    {!versions.length?<p>Create an audit version from indexed sources to start a cited conversation.</p>:<>
      <div className="question-chips" aria-label="Suggested questions">{chips.map(chip=><button key={chip} className="secondary" disabled={busy || !!active || !versionId} onClick={()=>void ask(chip)}>{chip}</button>)}</div>
      <div className="chat-history" aria-label="Your private chat history">
        {!history?<p>Loading saved conversation…</p>:!history.messages.length?<p>No questions for this version yet.</p>:history.messages.map(m=><article key={m.id} data-job-id={m.job_id} className={'chat-message '+m.role}>
          <strong>{m.role==='user'?'You':labels[m.answer.mode] || human(m.answer.mode)}</strong><p className="chat-answer">{m.content}</p>
          {m.role==='assistant' && <><p className="hint">Answered against {human(m.answer.version_state)} text{m.answer.insufficient?' · Evidence insufficient':''}</p>
            {m.answer.model && <p className="hint">{m.answer.model.provider} · {m.answer.model.actual_model} · run {m.answer.model.run_id}</p>}
            {m.answer.citations.map((c,i)=><div key={c.source_id+i} className="chat-citation"><blockquote>{c.quote}</blockquote><button className="text-button" onClick={()=>void openCitation(c.source_id)}>Citation {i+1} · {c.filename}</button></div>)}
            {m.answer.references.map(r=><p className="hint record-reference" key={r.id}>{r.label} · {human(r.kind)} · {r.id}</p>)}
          </>}
          {m.role==='user' && !terminal.includes(m.job_state) && <p className="hint">{human(m.job_state)}</p>}
          {m.role==='user' && ['failed','cancelled'].includes(m.job_state) && <p className="notice">{human(m.error || m.job_state)} <button className="secondary" onClick={()=>void jobAction(m.job_id,'resume')}>Retry question</button></p>}
        </article>)}
      </div>
      {active && <div role="status" className="notice"><p>{progress || 'Queued for the shared worker'}</p><button className="secondary" onClick={()=>void jobAction(active.job_id,'cancel')}>Cancel answer</button></div>}
      <form onSubmit={e=>{e.preventDefault();void ask(question)}}><label className="field">Your question<textarea value={question} onChange={e=>setQuestion(e.target.value)} minLength={3} maxLength={600} required/></label><button disabled={busy || !!active || !versionId || question.trim().length<3}>{busy?'Submitting…':'Ask avatar'}</button></form>
    </>}
    {citation && <div className="citation-viewer"><h3>{citation.filename}</h3><p className="hint">{Object.entries(citation.location).map(([k,v])=>`${human(k)}: ${v}`).join(' · ')}</p><pre>{citation.text}</pre><button className="secondary" onClick={()=>setCitation(null)}>Close chat citation</button></div>}
  </section>
}
