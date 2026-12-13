import React, { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { api, ApiError, Job, JobEvent, Readiness, terminal, watchJob } from './api'
import './style.css'
import Workspace from './Workspace'
import './interface.css'
import './dashboard-theme.css'

const label = (value: string) => value.replaceAll('_', ' ')
const message = (error: unknown) => error instanceof Error ? error.message : 'An unexpected error occurred.'

function App({ onBack }: { onBack?: () => void }) {
  const [health, setHealth] = useState<Readiness | null>(null)
  const [healthError, setHealthError] = useState('')
  const [checked, setChecked] = useState('')
  const [refresh, setRefresh] = useState(0)
  const [token, setToken] = useState('')
  const [activeToken, setActiveToken] = useState('')
  const [job, setJob] = useState<Job | null>(null)
  const [events, setEvents] = useState<JobEvent[]>([])
  const [jobError, setJobError] = useState('')
  const [streamState, setStreamState] = useState('Idle')
  const [busy, setBusy] = useState(false)
  const [resumeId, setResumeId] = useState('')
  const idempotency = useRef('')
  const cursor = useRef(0)
  const jobId = job?.id

  useEffect(() => {
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout>
    async function load() {
      try {
        const state = await api.health(controller.signal)
        if (!controller.signal.aborted) { setHealth(state); setHealthError(''); setChecked(new Date().toLocaleTimeString()) }
      } catch (error) {
        if (!controller.signal.aborted) setHealthError(message(error))
      } finally { if (!controller.signal.aborted) timer = setTimeout(load, 10000) }
    }
    void load()
    return () => { controller.abort(); clearTimeout(timer) }
  }, [refresh])

  useEffect(() => {
    if (!jobId || !activeToken) return
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout>
    let failures = 0
    async function connect() {
      if (controller.signal.aborted) return
      setStreamState(failures ? 'Reconnecting…' : 'Connected')
      try {
        await watchJob(jobId!, activeToken, cursor.current, controller.signal, event => {
          if (controller.signal.aborted || event.id <= cursor.current) return
          cursor.current = event.id
          failures = 0
          setEvents(previous => [...previous.slice(-99), event])
          setJob(previous => previous && previous.id === jobId ? { ...previous,
            ...(event.kind === 'step_completed' ? { progress: Number(event.data.step), result: { sum: Number(event.data.sum) } } : {}),
            ...(['completed', 'cancelled', 'failed'].includes(event.kind) ? { state: event.kind } : {}),
            ...(event.kind === 'claimed' ? { state: 'running', attempts: Number(event.data.attempt) } : {}),
          } : previous)
        })
        const latest = await api.job(jobId!, activeToken, controller.signal)
        if (controller.signal.aborted) return
        setJob(latest)
        if (terminal(latest.state)) { setStreamState('Complete'); return }
      } catch (error) {
        if (controller.signal.aborted) return
        if (error instanceof ApiError && [401, 403, 404].includes(error.status)) {
          setJobError(message(error)); setStreamState('Access denied'); return
        }
        setStreamState('Disconnected · retrying')
      }
      failures++
      timer = setTimeout(connect, Math.min(10000, 500 * 2 ** Math.min(failures, 5)))
    }
    void connect()
    return () => { controller.abort(); clearTimeout(timer) }
  }, [jobId, activeToken])

  function selectJob(next: Job) {
    if (next.id !== job?.id) { cursor.current = 0; setEvents([]) }
    setActiveToken(token); setJob(next)
  }
  async function run(repeat = false) {
    setBusy(true); setJobError('')
    if (!repeat || !idempotency.current) idempotency.current = crypto.randomUUID()
    try { selectJob(await api.submit(token, idempotency.current)) } catch (error) { setJobError(message(error)) }
    finally { setBusy(false) }
  }
  async function resume(event: React.FormEvent) {
    event.preventDefault(); setBusy(true); setJobError('')
    try { selectJob(await api.job(resumeId.trim(), token)) } catch (error) { setJobError(message(error)) }
    finally { setBusy(false) }
  }
  async function cancel() {
    if (!job) return
    setBusy(true); setJobError('')
    try { setJob(await api.cancel(job.id, activeToken)) } catch (error) { setJobError(message(error)) }
    finally { setBusy(false) }
  }

  return <div className="app">
    <aside>
      <a className="brand" href="#status">
        <span className="mark" aria-hidden="true">
          <svg width="28" height="28" viewBox="0 0 28 28" fill="none"><path d="M5 14.5C5 9.8 8.8 6 13.5 6H21v4.5h-7.5a4 4 0 1 0 0 8H18v-3h-4v-3h8.5V22H13.5C8.8 22 5 18.2 5 14.5Z" fill="currentColor"/></svg>
        </span>
        <span>PolicyGuard</span>
      </a>
      <p className="nav-label">SERVICE STATUS</p>
      <a className="nav active" href="#status">Overview</a>
      <a className="nav status-link" href="#providers">Provider readiness</a>
      <a className="nav status-link" href="#queue-diagnostic">Queue diagnostic</a>
      <div className="sidebar-foot"><span className="local-dot"/> Local development</div>
    </aside>
    <main id="status">
      <div className="dash-topbar">
        <div className="dash-topbar-left">
          <span className="dash-avatar" aria-hidden="true">PG</span>
          <div className="dash-user-meta"><strong>System status</strong><span>Local workspace diagnostics</span></div>
        </div>
        <div className="dash-topbar-right">
          {onBack && <button type="button" className="dash-back-btn" onClick={onBack}>← Back to dashboard</button>}
        </div>
      </div>
      <div className="dash-content">
        <section className="intro">
          <div><h1 className="dash-welcome"><span className="dash-accent-word">System</span> status</h1><p>Check the services behind your workspace.</p></div>
          <button className="secondary" onClick={() => setRefresh(v => v + 1)}>↻ Refresh status</button>
        </section>
        {healthError && <div role="alert" className="notice error">{healthError} {health && 'The readings below are stale.'}</div>}
        <section className="cards" aria-label="Service health">
          <article className="card"><p className="card-label">DATABASE</p><h2>{healthError ? 'Unknown' : health?.database === 'ready' ? 'Ready' : health ? 'Migration required' : 'Checking…'}</h2><p>SQLite · persisted records &amp; events</p></article>
          <article className="card"><p className="card-label">WORKER</p><h2>{healthError ? 'Unknown' : health?.worker === 'online' ? 'Online' : health ? label(health.worker) : 'Checking…'}</h2><p>One worker · durable job queue</p></article>
          <article className="card"><p className="card-label">MODEL PIPELINE</p><h2>{healthError ? 'Unknown' : health ? label(health.status) : 'Checking…'}</h2><p>{health?.model_inference_implemented ? 'Audit adapters available; check provider readiness below' : 'Model adapter status unavailable'}</p></article>
        </section>
        <section id="providers" className="panel"><div className="panel-heading"><div><h2>Provider readiness</h2><p>Read directly from the API. No generation requests are made.</p></div><small>{checked ? `Last checked ${checked}` : 'Waiting for API'}</small></div>
          {health ? Object.entries(health.providers).map(([name, provider]) => <div className="provider" key={name}><div className="provider-symbol">{name === 'ollama' ? 'O' : 'G'}</div><div className="provider-info"><h3>{name === 'ollama' ? 'Ollama' : 'Groq'} <span>{name === 'ollama' ? 'LOCAL' : 'CLOUD'}</span></h3><p>{provider.reason}</p>{provider.installed_models.length > 0 && <div className="models">{provider.installed_models.map(model => <code key={model}>{model}</code>)}</div>}</div><span className="pill warning">{healthError ? 'stale' : label(provider.status)}</span></div>) : <p className="empty">{healthError ? 'No current provider readings.' : 'Loading provider readings…'}</p>}
        </section>
        <section id="queue-diagnostic" className="panel"><div className="panel-heading"><div><h2>Queue diagnostic</h2><p>A real, non-LLM job adds 1 through 12. Each step is saved before the next begins.</p></div><span className="pill neutral">DEVELOPMENT ONLY</span></div>
          <div className="diagnostic"><div><label className="field" htmlFor="token"><span>Local development token</span><input id="token" type="password" autoComplete="off" value={token} onChange={event => setToken(event.target.value)} placeholder="Paste operator_token from development.json"/></label><p className="hint">Kept in this tab’s memory. This is not company login.</p>
            <div className="actions"><button disabled={busy || !health?.dev_jobs_enabled || token.length < 32 || (!!job && !terminal(job.state))} onClick={() => void run()}>Run diagnostic <span>↗</span></button><button className="secondary" disabled={busy || !idempotency.current || token.length < 32} onClick={() => void run(true)}>Repeat submission</button>{job && !terminal(job.state) && <button className="secondary" disabled={busy || job.cancel_requested} onClick={() => void cancel()}>Cancel</button>}</div>
            {!health?.dev_jobs_enabled && <p className="hint">Enable local development mode and run the seed command to use this diagnostic.</p>}
            <form onSubmit={resume} className="resume"><label className="field" htmlFor="job-id"><span>Resume viewing an existing job</span></label><div><input id="job-id" value={resumeId} onChange={event => setResumeId(event.target.value)} placeholder="Job ID"/><button className="secondary" disabled={busy || !resumeId.trim() || token.length < 32}>Open</button></div></form>
            {jobError && <p role="alert" className="error-text">{jobError}</p>}
          </div><div className="job-result">{job ? <><div className="job-top"><span className="pill neutral">{label(job.state)}</span><small>{streamState}</small></div><strong className="progress-value">{job.progress}<span> / {job.payload.steps} steps</span></strong><progress value={job.progress} max={job.payload.steps}/><p>Running sum: <b>{job.result?.sum ?? 0}</b> · Attempt {job.attempts} / {job.max_attempts}</p><code className="job-id">{job.id}</code><p className="hint">Keep this ID to reconnect after a page reload.</p></> : <div className="empty-result"><span>↗</span><h3>Ready when you are</h3><p>Run a diagnostic to inspect persisted progress and worker recovery.</p></div>}</div></div>
          {events.length > 0 && <div className="event-list"><h3>Persisted events <small>Last event #{cursor.current}</small></h3><ol>{events.slice(-8).reverse().map(event => <li key={event.id}><code>#{event.id}</code><span>{label(event.kind)}</span><time>{new Date(event.created_at * 1000).toLocaleTimeString()}</time></li>)}</ol></div>}
        </section>
      </div>
      <footer>PolicyGuard AI <span>Local records stay available when a provider is missing.</span></footer>
    </main>
  </div>
}

createRoot(document.getElementById('root')!).render(<React.StrictMode><Workspace diagnostics={(onBack) => <App onBack={onBack}/>}/></React.StrictMode>)
