import React,{lazy,Suspense,useEffect,useLayoutEffect,useRef,useState} from 'react'
import {call,uploadSource,Contract,Me} from './workspace-api'

type SourceVersion={id:string;document_id:string;version:number;filename:string;kind:string;owner_organization_id:string;visibility:string;cloud_allowed:boolean;sha256:string;byte_count:number;parse_state:string;index_state:string;error:string|null;job_id:string|null;job_state:string|null}
type Chunk={id:string;document_version_id?:string;filename?:string;location:Record<string,string|number>;text:string}
type Evidence={document:SourceVersion;sections:{id:string;location:Record<string,string|number>;text:string;inventory_state:string}[];chunks:Chunk[]}
type Limits={max_bytes:number;max_pages:number;max_chars:number}
type SearchJob={id:string;state:string;last_error:string|null;result:{sources:Chunk[]}|null}
const failure=(e:unknown)=>e instanceof Error?e.message:'Request failed.'
const location=(where:Record<string,string|number>)=>where.kind==='pdf'?`Page ${where.page}`:where.kind==='txt'?`Line ${where.line_start}`:`${where.part || 'body'} · ${where.table?`table ${where.table}, row ${where.row}, cell ${where.cell}, `:''}paragraph ${where.paragraph}`

const PolicyImpact=lazy(()=>import('./PolicyImpact'))

type CitationLoad = {status:'loading'} | {status:'ready'; evidence:Evidence} | {status:'error'; message:string}

function SourceCitations({version,onDismiss}:{version:SourceVersion;onDismiss:()=>void}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const heading = React.useId()
  const [load,setLoad] = useState<CitationLoad>({status:'loading'})
  const [attempt,setAttempt] = useState(0)

  useLayoutEffect(() => {
    const element = dialog.current!
    element.showModal()
    return () => element.close()
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    call<Evidence>(`/document-versions/${version.id}/sources`,'GET',undefined,controller.signal)
      .then(evidence => {if (!controller.signal.aborted) setLoad({status:'ready',evidence})})
      .catch(error => {if (!controller.signal.aborted) setLoad({status:'error',message:failure(error)})})
    return () => controller.abort()
  }, [version.id,attempt])

  function reload() {
    setLoad({status:'loading'})
    setAttempt(previous => previous + 1)
  }

  const evidence = load.status === 'ready' ? load.evidence : null
  return <dialog ref={dialog} className="source-citation-dialog" aria-labelledby={heading}
    onCancel={event => {event.preventDefault(); onDismiss()}}>
    <div className="source-citation-heading">
      <h3 id={heading}>Citations · {version.filename} · version {version.version}</h3>
      <button type="button" className="secondary" onClick={onDismiss}>Close citations</button>
    </div>
    <div className="citation-viewer" aria-busy={load.status==='loading'}>
      {load.status === 'loading' && <p role="status">Loading citations…</p>}
      {load.status === 'error' && <><p role="alert">Could not load citations. {load.message}</p>
        <button type="button" className="secondary" onClick={reload}>Retry</button></>}
      {evidence && <>
        <p className="hint">{evidence.sections.length} source sections · {evidence.chunks.length} citation chunks</p>
        {evidence.chunks.map(chunk => <article key={chunk.id}>
          <b>{location(chunk.location)}</b><code>{chunk.id}</code><pre>{chunk.text}</pre>
        </article>)}
        {!evidence.chunks.length && evidence.sections.map(section => <article key={section.id}>
          <b>{location(section.location)}</b><pre>{section.text || '(Empty section)'}</pre>
        </article>)}
        {!evidence.chunks.length && !evidence.sections.length && <>
          <p role="status">No extracted passages are available for this version. Parse status: {evidence.document.parse_state.replaceAll('_',' ')}.</p>
          {evidence.document.error && <p>{evidence.document.error.replaceAll('_',' ')}</p>}
          <button type="button" className="secondary" onClick={reload}>Reload citations</button>
        </>}
      </>}
    </div>
  </dialog>
}

export default function Sources({contract,me,onReview}:{contract:Contract;me:Me;onReview:(contract:string,version:string)=>void}) {
  const [showImpact,setShowImpact]=useState(false)
  const [versions,setVersions]=useState<SourceVersion[]>([]),[error,setError]=useState(''),[busy,setBusy]=useState(false)
  const [uploading,setUploading]=useState(false),[bytes,setBytes]=useState<[number,number]>([0,0]),[file,setFile]=useState<File|null>(null)
  const [citationId,setCitationId]=useState(''),[results,setResults]=useState<Chunk[]|null>(null)
  const citedVersion=versions.find(version=>version.id===citationId)
  const [selected,setSelected]=useState<string[]>([]),[newVersion,setNewVersion]=useState<SourceVersion|null>(null)
  const [notice,setNotice]=useState(''),[formRevision,setFormRevision]=useState(0)
  const [limits,setLimits]=useState<Limits>({max_bytes:10485760,max_pages:30,max_chars:50000})
  const [searching,setSearching]=useState(false)
  const [searchJob,setSearchJob]=useState<SearchJob|null>(null)
  const searchRequest=useRef<AbortController|null>(null)
  const key=useRef('')
  const writeOrgs=me.memberships.filter(m=>m.role!=='viewer' && contract.parties.some(p=>p.organization.id===m.organization.id && p.accepted &&
    (m.role==='org_admin' || p.assignments.some(a=>a.user_id===me.user.id && ['reviewer','approver'].includes(a.role)))))
  async function refresh(signal?:AbortSignal){const next=await call<SourceVersion[]>(`/contracts/${contract.id}/documents`,'GET',undefined,signal)
    if(signal?.aborted)return
    setVersions(next)
    const visible=new Set(next.map(v=>v.id)),ready=new Set(next.filter(v=>v.index_state==='ready').map(v=>v.id))
    setSelected(old=>old.filter(id=>ready.has(id)))
    setCitationId(old=>visible.has(old)?old:'')
    setResults(old=>old?.filter(c=>!!c.document_version_id && visible.has(c.document_version_id)) ?? null)
  }
  async function action(work:()=>Promise<void>){setBusy(true);setError('');setNotice('');try{await work()}catch(e){setError(failure(e))}finally{setBusy(false)}}
  async function search(query:string){
    const controller=new AbortController();searchRequest.current=controller
    setSearching(true);setResults(null)
    try{
      let job=await call<SearchJob>(`/contracts/${contract.id}/search`,'POST',{query,document_version_ids:selected,request_id:crypto.randomUUID()},controller.signal)
      setSearchJob(job)
      const deadline=Date.now()+120000
      while(!['completed','failed','cancelled'].includes(job.state)){
        if(Date.now()>deadline){await call(`/jobs/${job.id}/cancel`,'POST',undefined,controller.signal);throw new Error('Search timed out. Check that the local worker is running in Service status.')}
        await new Promise(resolve=>setTimeout(resolve,400))
        job=await call<SearchJob>(`/jobs/${job.id}`,'GET',undefined,controller.signal);setSearchJob(job)
      }
      if(job.state==='cancelled'){setNotice('Source search cancelled.');return}
      if(job.state==='failed')throw new Error((job.last_error || 'Local search failed').replaceAll('_',' '))
      setResults(job.result?.sources || [])
    }finally{searchRequest.current=null;setSearching(false);setSearchJob(null)}
  }
  useEffect(()=>{const controller=new AbortController();setVersions([]);setCitationId('');setResults(null);setSelected([])
    if(contract.state!=='active')return()=>controller.abort()
    void call<Limits>('/source-limits','GET',undefined,controller.signal).then(setLimits).catch(e=>{if(!controller.signal.aborted)setError(failure(e))})
    const load=()=>void refresh(controller.signal).catch(e=>{if(!controller.signal.aborted){setError(failure(e));setVersions([]);setCitationId('');setResults(null)}})
    load();const timer=setInterval(load,2000);return()=>{controller.abort();searchRequest.current?.abort();clearInterval(timer)}},[contract.id,contract.state])
  if(contract.state!=='active')return <section className="panel"><h2>Sources</h2><p>Both parties must accept the invitation before sources can be added.</p></section>
  return <section id="contract-sources" className="panel sources-panel"><div className="panel-heading"><div><h2>Source library</h2><p>Preserved originals, immutable versions and cited source text.</p></div>
    <div className="source-actions"><span className="pill neutral">{versions.length} versions</span>
      {writeOrgs.length>0 && <button className="secondary" aria-expanded={showImpact} onClick={()=>setShowImpact(!showImpact)}>Analyze policy change</button>}
    </div></div>
    {writeOrgs.length>0 && showImpact && <Suspense fallback={<p>Loading comparison…</p>}><PolicyImpact policies={versions.filter(v=>v.kind==='policy' && v.index_state==='ready')}
      ownerName={id=>contract.parties.find(p=>p.organization.id===id)?.organization.name ?? 'Source owner'} openReview={onReview}/></Suspense>}
    {error && <p role="alert" className="notice error">{error}</p>}{notice && <p role="status" className="save-notice">{notice}</p>}
    {writeOrgs.length>0 && <form className="form-grid" key={`${newVersion?.id || 'new-document'}-${formRevision}`} onChange={()=>{key.current=''}} onSubmit={e=>{e.preventDefault();if(!file)return;const form=new FormData(e.currentTarget);const target=file;void action(async()=>{
      if(target.size>limits.max_bytes)throw new Error(`Source files must be no larger than ${limits.max_bytes.toLocaleString()} bytes.`)
      if(!key.current)key.current=crypto.randomUUID();setUploading(true);setBytes([0,target.size])
      const params={filename:target.name,owner_organization_id:newVersion?.owner_organization_id || String(form.get('owner')),
        kind:newVersion?.kind || String(form.get('kind')),visibility:newVersion?.visibility || String(form.get('visibility')),
        cloud_allowed:String(newVersion?.cloud_allowed ?? form.get('cloud')==='on'),...(newVersion?{document_id:newVersion.document_id}:{})}
      try{await uploadSource<SourceVersion>(contract.id,params,target,key.current,(loaded,total)=>setBytes([loaded,total]));key.current='';setNewVersion(null);setFile(null);setFormRevision(old=>old+1);setNotice('Original saved. Parsing and indexing are queued.');await refresh()}
      finally{setUploading(false)}
    })}}><h3 className="full-width">{newVersion?`Add a version of ${newVersion.filename}`:'Add a source document'}</h3>
      <label className="field">File (PDF, DOCX or UTF-8 TXT)<input type="file" accept=".pdf,.docx,.txt" required disabled={busy} onChange={e=>{setFile(e.target.files?.[0] || null);key.current=''}}/></label>
      {newVersion?<p>Ownership, visibility and cloud policy stay the same. The existing version is preserved.</p>:<><label className="field">Owning organization<select name="owner">{writeOrgs.map(m=><option key={m.organization.id} value={m.organization.id}>{m.organization.name}</option>)}</select></label>
        <label className="field">Document type<select name="kind"><option value="policy">Company policy</option><option value="contract">Contract draft</option><option value="evidence">Supporting evidence</option></select></label>
        <label className="field">Visibility<select name="visibility"><option value="private">Private to my organization</option><option value="shared">Shared with both contract parties</option></select></label>
        <label className="check-field full-width"><input name="cloud" type="checkbox"/>Permit cloud processing for this document, subject to both organizations and parties also consenting.</label></>}
      <div className="form-end"><button disabled={busy || !file}>{uploading?'Uploading…':'Upload & process'}</button>{newVersion && <button type="button" className="secondary" onClick={()=>{setNewVersion(null);setFile(null);key.current=''}}>Cancel new version</button>}</div>
      {uploading && <div className="full-width"><progress value={bytes[0]} max={bytes[1] || 1}/><p>{bytes[0].toLocaleString()} / {bytes[1].toLocaleString()} bytes uploaded</p></div>}
      <p className="hint full-width">Up to {(limits.max_bytes/1048576).toLocaleString()} MB, {limits.max_pages} PDF pages and {limits.max_chars.toLocaleString()} extracted characters. Scanned pages require OCR before auditing.</p>
    </form>}
    <div className="source-list" onChange={()=>setResults(null)}>{!versions.length && <p className="empty">No source documents yet.</p>}{versions.map(v=><article className="source-row" key={v.id}>
      <label className="source-title"><input type="checkbox" aria-label={`Search ${v.filename} version ${v.version}`} checked={selected.includes(v.id)} disabled={v.index_state!=='ready'} onChange={e=>setSelected(old=>e.target.checked?[...old,v.id]:old.filter(id=>id!==v.id))}/><span><strong>{v.filename}</strong><small>Version {v.version} · {v.kind} · {v.visibility} · {v.byte_count.toLocaleString()} bytes</small></span></label>
      <div className="source-status"><b>{v.index_state==='ready'?'Index ready':v.job_state || v.parse_state}</b><small>Parse: {v.parse_state} · Index: {v.index_state}</small>{v.error && <span className="error-text">{v.error.replaceAll('_',' ')}</span>}</div>
      <div className="source-actions"><a href={`/api/v1/document-versions/${v.id}/original`} className="text-button">Original</a><button type="button" className="secondary" aria-haspopup="dialog" onClick={()=>setCitationId(v.id)}>View citations</button>
        {writeOrgs.some(m=>m.organization.id===v.owner_organization_id) && v.job_state==='completed' && <button className="text-button" disabled={busy} onClick={()=>void action(async()=>{await call(`/document-versions/${v.id}/reindex`,'POST',{request_id:crypto.randomUUID()});setNotice('Index rebuild queued; original file and source references are preserved.');await refresh()})}>Rebuild index</button>}
        {writeOrgs.some(m=>m.organization.id===v.owner_organization_id) && <><button className="text-button" onClick={()=>{setNewVersion(v);setFile(null);key.current=''}} disabled={busy}>New version</button>{v.job_id && ['failed','cancelled'].includes(v.job_state || '') && <button className="secondary" disabled={busy} onClick={()=>void action(async()=>{await call(`/jobs/${v.job_id}/resume`,'POST');await refresh()})}>Resume</button>}{v.job_id && ['queued','running'].includes(v.job_state || '') && <button className="text-button" disabled={busy} onClick={()=>void action(async()=>{await call(`/jobs/${v.job_id}/cancel`,'POST');await refresh()})}>Cancel job</button>}</>}
      </div></article>)}</div>
    {citedVersion && <SourceCitations key={citedVersion.id} version={citedVersion} onDismiss={()=>setCitationId('')}/>}
    <form className="source-search" onSubmit={e=>{e.preventDefault();const query=String(new FormData(e.currentTarget).get('query'));void action(()=>search(query))}}><h3>Search selected source versions</h3><p className="hint">Select indexed versions above. Search results are evidence passages, not a complete compliance audit.</p><label className="field">Search evidence<input name="query" required disabled={busy} maxLength={1000} placeholder="For example: replacement bus deadline"/></label><button disabled={busy || !selected.length}>{searching?'Searching local sources…':'Find source passages'}</button>{searching && <div><p role="status">{searchJob?.state==='running'?'Searching the selected versions locally.':'Search queued for the local worker.'} The first search may take longer while the model loads.</p>{searchJob && <button type="button" className="secondary" onClick={()=>void call(`/jobs/${searchJob.id}/cancel`,'POST').catch(e=>setError(failure(e)))}>Cancel search</button>}</div>}</form>
    {results && <section className="citation-viewer"><h3>Retrieved evidence</h3>{!results.length && <p>No matching indexed passages. This does not prove a clause is absent.</p>}{results.map(c=><article key={c.id}><b>{c.filename} · version {versions.find(v=>v.id===c.document_version_id)?.version} · {location(c.location)}</b><code>{c.id}</code><pre>{c.text}</pre></article>)}</section>}
  </section>
}
