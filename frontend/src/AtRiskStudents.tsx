import React, {useCallback, useEffect, useRef, useState} from 'react'
import {call, Org} from './workspace-api'
import './at-risk.css'

type Reason = 'behaviour' | 'attendance' | 'cgpa'
type Level = 'high' | 'medium' | 'low'

type Account = {
  label: string; sender_name: string; sender_email: string; portal_username: string
  smtp_host: string; smtp_port: number; smtp_username: string; smtp_starttls: boolean
}
type Template = {subject: string; body: string}
type Config = {
  rules: {
    attendance: {minimum: number; high_below: number; medium_below: number}
    cgpa: {scale_max: number; minimum: number; high_below: number; medium_below: number}
    behaviour: {lookback_days: number; low_incidents: number; medium_incidents: number; high_incidents: number; major_is_high: boolean}
    level_names: Record<Level, string>
  }
  accounts: Record<Reason, Account>
  templates: Record<Reason, Template>
  guidance: Record<Reason, string>
  schedule: {enabled: boolean; time: string}
  delivery: {mode: 'outbox' | 'smtp'; test_recipient: string}
  portal: {kind: 'fixture' | 'ssa'; base_url: string; permission_confirmed: boolean; fixture_login_failures: Reason[]}
  drafting: {mode: 'ollama' | 'template'; model: string}
  review_required: boolean
  cooldown_days: number
  report_recipient: string
  report_account: Reason
}
type SettingsResp = {
  version: number
  config: Config
  secrets: Record<Reason, {portal: boolean; smtp: boolean}>
  can_manage: boolean
  can_review: boolean
}
type Run = {
  id: string; job_id: string; trigger: string; run_date: string; state: string; error: string | null
  counts: Record<string, Record<string, number>>
  totals: Record<string, number>
  issue_count: number; created_at: number; started_at: number | null; finished_at: number | null
  requested_by: string; live: Record<string, number>; report_delivery: Record<string, unknown>
  expected_from_message: number | null; report?: string; issues?: {reason: string; student_ref: string; student_name: string; issue: string}[]
  message?: string
}
type CaseItem = {
  id: string; run_id: string; student_ref: string; student_name: string; student_email: string
  reason: Reason; level: Level; level_name: string; figures: Record<string, unknown>
  account_label: string; sender_email: string; subject: string; body: string
  draft_source: string; state: string; skip_reason: string | null; review_note: string
  edited: boolean; reviewed_at: number | null; sent_at: number | null; created_at: number
  delivery: Record<string, unknown>
}

const REASONS: Reason[] = ['behaviour', 'attendance', 'cgpa']
const LOCAL_MODELS = ['qwen2.5:3b', 'gemma3:4b', 'llama3.2:1b', 'llama3.1:8b', 'phi3:mini', 'granite3.3:2b']
const friendly = (v: string) => v.replaceAll('_', ' ')
const errMsg = (e: unknown) => e instanceof Error ? e.message : 'Request failed.'
const when = (ts: number | null) => ts ? new Date(ts * 1000).toLocaleString() : '—'

function figureText(c: CaseItem) {
  if (c.reason === 'attendance') return `${c.figures.attendance}% (min ${c.figures.attendance_required}%)`
  if (c.reason === 'cgpa') return `CGPA ${c.figures.cgpa} (min ${c.figures.cgpa_required})`
  return `${c.figures.incident_count} incident(s)${c.figures.latest_incident ? ' · ' + c.figures.latest_incident : ''}`
}

export default function AtRiskStudents({org, initialTab = 'list'}: {
  org: Org
  initialTab?: 'list' | 'review' | 'history' | 'settings'
}) {
  const base = `/organizations/${org.id}/at-risk`
  const [tab, setTab] = useState<'list' | 'review' | 'history' | 'settings'>(initialTab)
  const [settings, setSettings] = useState<SettingsResp | null>(null)
  const [runs, setRuns] = useState<Run[]>([])
  const [selectedRunId, setSelectedRunId] = useState('')
  const selectedRunRef = useRef('')
  const [runDetail, setRunDetail] = useState<Run | null>(null)
  const [cases, setCases] = useState<CaseItem[]>([])
  const [pending, setPending] = useState<CaseItem[]>([])
  const [history, setHistory] = useState<CaseItem[]>([])
  const [reasonFilter, setReasonFilter] = useState('')
  const [levelFilter, setLevelFilter] = useState('')
  const [triggerMessage, setTriggerMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const loadAll = useCallback(async (runOverride?: string) => {
    try {
      const [s, r] = await Promise.all([
        call<SettingsResp>(`${base}/settings`),
        call<Run[]>(`${base}/runs`),
      ])
      setSettings(s)
      setRuns(r)
      const activeId = runOverride !== undefined ? runOverride : (selectedRunRef.current || r[0]?.id || '')
      const chosen = activeId && r.some(x => x.id === activeId) ? activeId : (r[0]?.id || '')
      selectedRunRef.current = chosen
      setSelectedRunId(chosen)
      const q = new URLSearchParams()
      if (chosen) q.set('run_id', chosen)
      if (reasonFilter) q.set('reason', reasonFilter)
      if (levelFilter) q.set('level', levelFilter)
      const [detail, listResp, reviewResp, histResp] = await Promise.all([
        chosen ? call<Run>(`${base}/runs/${chosen}`) : Promise.resolve(null),
        call<{cases: CaseItem[]}>(`${base}/cases?${q.toString()}`),
        call<{cases: CaseItem[]}>(`${base}/cases?state=pending_review`),
        call<{cases: CaseItem[]}>(`${base}/cases?history=true`),
      ])
      setRunDetail(detail)
      setCases(listResp.cases)
      setPending(reviewResp.cases)
      setHistory(histResp.cases)
      setError('')
    } catch (e) {
      setError(errMsg(e))
    }
  }, [base, reasonFilter, levelFilter])

  useEffect(() => {
    void loadAll()
  }, [loadAll])

  // Poll while a run is queued or running.
  useEffect(() => {
    const active = runs.some(r => r.state === 'queued' || r.state === 'running')
    if (!active) return
    const timer = setInterval(() => { void loadAll() }, 2500)
    return () => clearInterval(timer)
  }, [runs, loadAll])

  async function startRun(trigger: 'manual' | 'message') {
    setBusy(true); setError(''); setNotice('')
    try {
      const created = await call<Run>(`${base}/runs`, 'POST', {
        trigger,
        message: trigger === 'message' ? triggerMessage : '',
      })
      setTriggerMessage('')
      setNotice('At-risk check queued for the background worker.')
      await loadAll(created.id)
    } catch (e) {
      setError(errMsg(e))
    } finally {
      setBusy(false)
    }
  }

  return <div>
    {error && <p className="notice error" role="alert">{error}</p>}
    {notice && <p className="save-notice" role="status">{notice}</p>}

    <div className="ar-tabs" role="tablist" aria-label="At-risk students views">
      <button role="tab" aria-selected={tab === 'list'} className={'ar-tab ' + (tab === 'list' ? 'active' : '')} onClick={() => setTab('list')}>
        At-risk list ({cases.length})
      </button>
      <button role="tab" aria-selected={tab === 'review'} className={'ar-tab ' + (tab === 'review' ? 'active' : '')} onClick={() => setTab('review')}>
        Draft review ({pending.length})
      </button>
      <button role="tab" aria-selected={tab === 'history'} className={'ar-tab ' + (tab === 'history' ? 'active' : '')} onClick={() => setTab('history')}>
        Sent history ({history.length})
      </button>
      <button role="tab" aria-selected={tab === 'settings'} className={'ar-tab ' + (tab === 'settings' ? 'active' : '')} onClick={() => setTab('settings')}>
        Settings
      </button>
    </div>

    {tab === 'list' && <>
      <section className="panel">
        <div className="panel-heading">
          <div>
            <h2>Daily check</h2>
            <p>Read-only check across Behaviour, Attendance and CGPA accounts. Fixed rules decide who is at risk; the local Ollama model only writes email text.</p>
          </div>
          {settings && <span className="pill neutral">
            {settings.config.review_required ? 'Review mode ON' : 'Automatic sending ON'}
          </span>}
        </div>
        <div className="ar-filters">
          <button disabled={busy || !settings?.can_manage} onClick={() => void startRun('manual')}>
            {busy ? 'Starting…' : 'Run check now'}
          </button>
          <label className="field" style={{flex: 1, minWidth: 240}}>
            <span>Or paste today’s at-risk message</span>
            <input value={triggerMessage} onChange={e => setTriggerMessage(e.target.value)}
              placeholder='e.g. "11 students in your class are at risk"'/>
          </label>
          <button className="secondary" disabled={busy || !settings?.can_manage || !triggerMessage.trim()}
            onClick={() => void startRun('message')}>
            Run from message
          </button>
          <button className="secondary" disabled={busy} onClick={() => void loadAll()}>Refresh</button>
        </div>
        {runs.length > 0 && <label className="field" style={{maxWidth: 420}}>
          <span>Viewing check</span>
          <select value={selectedRunId} onChange={e => void loadAll(e.target.value)}>
            {runs.map(r => <option key={r.id} value={r.id}>
              {r.run_date} · {friendly(r.trigger)} · {friendly(r.state)} ({r.live.students ?? 0} students)
            </option>)}
          </select>
        </label>}
      </section>

      {runDetail && <section className="panel">
        <div className="panel-heading">
          <div>
            <h2>Check report · {runDetail.run_date}</h2>
            <p>State: <b>{friendly(runDetail.state)}</b>{runDetail.error ? ` (${friendly(runDetail.error)})` : ''} · Started by {runDetail.requested_by}</p>
          </div>
          {runDetail.issue_count > 0 && <span className="pill warning">{runDetail.issue_count} issue(s) flagged</span>}
        </div>
        <div className="ar-stats">
          <div className="ar-stat"><small>Students</small><strong>{runDetail.live.students ?? 0}</strong></div>
          <div className="ar-stat"><small>Pending review</small><strong>{runDetail.live.pending_review ?? 0}</strong></div>
          <div className="ar-stat"><small>Sent</small><strong>{runDetail.live.sent ?? 0}</strong></div>
          <div className="ar-stat"><small>Skipped</small><strong>{runDetail.live.skipped ?? 0}</strong></div>
          <div className="ar-stat"><small>Failed</small><strong>{runDetail.live.failed ?? 0}</strong></div>
          <div className="ar-stat"><small>Rejected</small><strong>{runDetail.live.rejected ?? 0}</strong></div>
        </div>
        {runDetail.report && <details open={runDetail.state === 'failed' || runDetail.issue_count > 0}>
          <summary>Full report for Madam</summary>
          <pre className="ar-report">{runDetail.report}</pre>
        </details>}
      </section>}

      <section className="panel">
        <div className="panel-heading">
          <div><h2>At-risk students</h2><p>One row per student per matching reason.</p></div>
        </div>
        <div className="ar-filters">
          <label className="field"><span>Reason</span>
            <select value={reasonFilter} onChange={e => setReasonFilter(e.target.value)}>
              <option value="">All reasons</option>
              <option value="behaviour">Behaviour</option>
              <option value="attendance">Attendance</option>
              <option value="cgpa">CGPA</option>
            </select>
          </label>
          <label className="field"><span>Risk level</span>
            <select value={levelFilter} onChange={e => setLevelFilter(e.target.value)}>
              <option value="">All levels</option>
              <option value="high">{settings?.config.rules.level_names.high ?? 'High'}</option>
              <option value="medium">{settings?.config.rules.level_names.medium ?? 'Medium'}</option>
              <option value="low">{settings?.config.rules.level_names.low ?? 'Low'}</option>
            </select>
          </label>
        </div>
        {!cases.length ? <p className="hint">No at-risk cases match the current filters. Run a check to load records.</p> :
          <div className="ar-table-wrap"><table className="ar-table">
            <thead><tr><th>Student</th><th>Reason</th><th>Level</th><th>Figures</th><th>Account</th><th>Status</th></tr></thead>
            <tbody>{cases.map(c => <tr key={c.id}>
              <td><strong>{c.student_name}</strong><br/><small>{c.student_ref} · {c.student_email || 'missing email'}</small></td>
              <td><span className="ar-reason-tag">{c.reason}</span></td>
              <td><span className={'pill ar-pill-' + c.level}>{c.level_name}</span></td>
              <td>{figureText(c)}</td>
              <td>{c.account_label}<br/><small>{c.sender_email}</small></td>
              <td><span className={'pill neutral ar-pill-' + c.state}>{friendly(c.state)}</span>
                {c.state === 'pending_review' && <> <button type="button" className="text-button" onClick={() => setTab('review')}>Review →</button></>}
                {c.skip_reason && <><br/><small>{friendly(c.skip_reason)}</small></>}</td>
            </tr>)}</tbody>
          </table></div>}
      </section>
    </>}

    {tab === 'review' && <DraftReview base={base} cases={pending} canReview={!!settings?.can_review}
      onChanged={async msg => {setNotice(msg); await loadAll()}} onError={setError}/>}

    {tab === 'history' && <SentHistory cases={history}/>}

    {tab === 'settings' && settings && <SettingsScreen base={base} settings={settings}
      onSaved={async next => {setSettings(next); setNotice('Settings saved.'); await loadAll()}} onError={setError}/>}
  </div>
}

function DraftReview({base, cases, canReview, onChanged, onError}: {
  base: string; cases: CaseItem[]; canReview: boolean
  onChanged: (msg: string) => Promise<void>; onError: (msg: string) => void
}) {
  const [editingId, setEditingId] = useState('')
  const [subject, setSubject] = useState('')
  const [body, setBody] = useState('')
  const [note, setNote] = useState('')
  const [busyId, setBusyId] = useState('')

  function beginEdit(c: CaseItem) {
    setEditingId(c.id); setSubject(c.subject); setBody(c.body); setNote(c.review_note || '')
  }

  async function saveEdit(c: CaseItem) {
    setBusyId(c.id); onError('')
    try {
      await call(`${base}/cases/${c.id}`, 'PUT', {subject, body, review_note: note})
      setEditingId('')
      await onChanged(`Saved edits for ${c.student_name} (${c.reason}).`)
    } catch (e) { onError(errMsg(e)) } finally { setBusyId('') }
  }

  async function approve(c: CaseItem) {
    setBusyId(c.id); onError('')
    try {
      const updated = await call<CaseItem>(`${base}/cases/${c.id}/approve`, 'POST')
      await onChanged(updated.state === 'sent'
        ? `Sent ${c.reason} email to ${c.student_name}.`
        : `Draft for ${c.student_name} is now ${friendly(updated.state)}.`)
    } catch (e) { onError(errMsg(e)) } finally { setBusyId('') }
  }

  async function reject(c: CaseItem) {
    setBusyId(c.id); onError('')
    try {
      await call(`${base}/cases/${c.id}/reject`, 'POST', {review_note: note || 'Rejected during review'})
      setEditingId(''); setNote('')
      await onChanged(`Rejected draft for ${c.student_name} (${c.reason}).`)
    } catch (e) { onError(errMsg(e)) } finally { setBusyId('') }
  }

  return <section className="panel">
    <div className="panel-heading">
      <div><h2>Draft review</h2><p>Nothing is sent until you approve it while review mode is on.</p></div>
      <span className="pill neutral">{cases.length} awaiting review</span>
    </div>
    {!cases.length && <p className="hint">No email drafts are waiting for review.</p>}
    {cases.map(c => {
      const editing = editingId === c.id
      const busy = busyId === c.id
      return <article className="ar-draft-card" key={c.id}>
        <div className="ar-draft-head">
          <div>
            <strong>{c.student_name}</strong> <small>({c.student_ref} · {c.student_email})</small>
            <div><small>From: {c.account_label} &lt;{c.sender_email}&gt; · {figureText(c)}</small></div>
          </div>
          <div className="ar-draft-meta">
            <span className="pill neutral">{c.reason}</span>
            <span className={'pill ar-pill-' + c.level}>{c.level_name}</span>
            <span className="pill neutral">draft: {c.draft_source}</span>
          </div>
        </div>
        {editing ? <>
          <label className="field"><span>Subject</span>
            <input value={subject} onChange={e => setSubject(e.target.value)} maxLength={200}/>
          </label>
          <label className="field"><span>Email body</span>
            <textarea className="ar-textarea" value={body} onChange={e => setBody(e.target.value)} maxLength={4000}/>
          </label>
          <label className="field"><span>Review note (optional)</span>
            <input value={note} onChange={e => setNote(e.target.value)} maxLength={1000}/>
          </label>
          <div className="ar-actions">
            <button disabled={busy} onClick={() => void saveEdit(c)}>Save changes</button>
            <button className="secondary" disabled={busy} onClick={() => setEditingId('')}>Cancel</button>
          </div>
        </> : <>
          <p><strong>Subject:</strong> {c.subject}</p>
          <div className="ar-draft-body">{c.body}</div>
          {canReview && <div className="ar-actions">
            <button className="mint-btn" disabled={busy} onClick={() => void approve(c)}>{busy ? 'Sending…' : 'Approve & send'}</button>
            <button className="secondary" disabled={busy} onClick={() => beginEdit(c)}>Edit</button>
            <button className="danger-btn" disabled={busy} onClick={() => void reject(c)}>Reject</button>
          </div>}
        </>}
      </article>
    })}
  </section>
}

function SentHistory({cases}: {cases: CaseItem[]}) {
  return <section className="panel">
    <div className="panel-heading">
      <div><h2>Sent history</h2><p>Recorded deliveries, skipped duplicates, rejected drafts and failed sends.</p></div>
    </div>
    {!cases.length ? <p className="hint">No completed email records yet.</p> :
      <div className="ar-table-wrap"><table className="ar-table">
        <thead><tr><th>Time</th><th>Student</th><th>Reason / level</th><th>Account</th><th>Result</th><th>Message</th></tr></thead>
        <tbody>{cases.map(c => <tr key={c.id}>
          <td><small>{when(c.sent_at || c.reviewed_at || c.created_at)}</small></td>
          <td><strong>{c.student_name}</strong><br/><small>{c.student_ref} · {c.student_email || '—'}</small></td>
          <td>{c.reason}<br/><span className={'pill ar-pill-' + c.level}>{c.level_name}</span></td>
          <td>{c.account_label}<br/><small>{c.sender_email}</small></td>
          <td><span className={'pill neutral ar-pill-' + c.state}>{friendly(c.state)}</span>
            {c.skip_reason && <><br/><small>{friendly(c.skip_reason)}</small></>}
            {typeof c.delivery?.error === 'string' && <><br/><small>{friendly(c.delivery.error)}</small></>}
            {typeof c.delivery?.outbox_file === 'string' && <><br/><small>outbox saved</small></>}
          </td>
          <td>{c.subject ? <details><summary>{c.subject}</summary><pre className="ar-draft-body">{c.body}</pre></details> : <small>No draft</small>}</td>
        </tr>)}</tbody>
      </table></div>}
  </section>
}

function SettingsScreen({base, settings, onSaved, onError}: {
  base: string; settings: SettingsResp; onSaved: (next: SettingsResp) => Promise<void>; onError: (msg: string) => void
}) {
  const [cfg, setCfg] = useState<Config>(() => structuredClone(settings.config))
  const [busy, setBusy] = useState(false)
  useEffect(() => { setCfg(structuredClone(settings.config)) }, [settings.version])

  async function save(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); onError('')
    try {
      const next = await call<SettingsResp>(`${base}/settings`, 'PUT', {
        expected_version: settings.version, config: cfg,
      })
      await onSaved(next)
    } catch (err) { onError(errMsg(err)) } finally { setBusy(false) }
  }

  const ro = !settings.can_manage
  return <form onSubmit={save} className="panel">
    <div className="panel-heading">
      <div><h2>At-risk settings</h2><p>Thresholds, templates, schedule, accounts and safety controls. Passwords stay in local environment variables only.</p></div>
      <div className="ar-actions" style={{marginTop: 0}}>
        <span className="pill neutral">V{settings.version}</span>
        {!ro && <button disabled={busy}>{busy ? 'Saving…' : 'Save settings'}</button>}
      </div>
    </div>

    <details className="ar-section" open>
      <summary><span>1. Review mode, cool-down &amp; daily schedule</span><small>{cfg.review_required ? 'Review ON' : 'Auto-send ON'} · {cfg.cooldown_days}d cool-down · {cfg.schedule.enabled ? cfg.schedule.time : 'Manual'}</small></summary>
      <fieldset className="ar-fieldset" disabled={ro}>
        <label className="ar-check">
          <input type="checkbox" checked={cfg.review_required}
            onChange={e => setCfg({...cfg, review_required: e.target.checked})}/>
          Require Madam’s approval before sending (uncheck only once drafts are proven reliable)
        </label>
        <div className="form-grid">
          <label className="field"><span>Cool-down days (no repeat email for same reason)</span>
            <input type="number" min={0} max={365} value={cfg.cooldown_days}
              onChange={e => setCfg({...cfg, cooldown_days: Number(e.target.value)})}/>
          </label>
          <label className="field"><span>Report email for Madam (optional)</span>
            <input type="email" value={cfg.report_recipient}
              onChange={e => setCfg({...cfg, report_recipient: e.target.value})}/>
          </label>
          <label className="field"><span>Daily schedule time (24h HH:MM)</span>
            <input value={cfg.schedule.time} onChange={e => setCfg({...cfg, schedule: {...cfg.schedule, time: e.target.value}})}/>
          </label>
          <label className="ar-check">
            <input type="checkbox" checked={cfg.schedule.enabled}
              onChange={e => setCfg({...cfg, schedule: {...cfg.schedule, enabled: e.target.checked}})}/>
            Enable daily automatic check
          </label>
        </div>
      </fieldset>
    </details>

    <details className="ar-section">
      <summary><span>2. Risk thresholds &amp; level names (fixed rules — not decided by AI)</span><small>Attendance &lt; {cfg.rules.attendance.minimum}% · CGPA &lt; {cfg.rules.cgpa.minimum}</small></summary>
      <fieldset className="ar-fieldset" disabled={ro}>
        <div className="form-grid">
          <label className="field"><span>High level label</span>
            <input value={cfg.rules.level_names.high} onChange={e => setCfg({...cfg, rules: {...cfg.rules, level_names: {...cfg.rules.level_names, high: e.target.value}}})}/>
          </label>
          <label className="field"><span>Medium level label</span>
            <input value={cfg.rules.level_names.medium} onChange={e => setCfg({...cfg, rules: {...cfg.rules, level_names: {...cfg.rules.level_names, medium: e.target.value}}})}/>
          </label>
          <label className="field"><span>Third level label</span>
            <input value={cfg.rules.level_names.low} onChange={e => setCfg({...cfg, rules: {...cfg.rules, level_names: {...cfg.rules.level_names, low: e.target.value}}})}/>
          </label>
          <label className="field"><span>Attendance minimum (%)</span>
            <input type="number" step="0.5" value={cfg.rules.attendance.minimum}
              onChange={e => setCfg({...cfg, rules: {...cfg.rules, attendance: {...cfg.rules.attendance, minimum: Number(e.target.value)}}})}/>
          </label>
          <label className="field"><span>Attendance Medium below (%)</span>
            <input type="number" step="0.5" value={cfg.rules.attendance.medium_below}
              onChange={e => setCfg({...cfg, rules: {...cfg.rules, attendance: {...cfg.rules.attendance, medium_below: Number(e.target.value)}}})}/>
          </label>
          <label className="field"><span>Attendance High below (%)</span>
            <input type="number" step="0.5" value={cfg.rules.attendance.high_below}
              onChange={e => setCfg({...cfg, rules: {...cfg.rules, attendance: {...cfg.rules.attendance, high_below: Number(e.target.value)}}})}/>
          </label>
          <label className="field"><span>CGPA minimum</span>
            <input type="number" step="0.05" value={cfg.rules.cgpa.minimum}
              onChange={e => setCfg({...cfg, rules: {...cfg.rules, cgpa: {...cfg.rules.cgpa, minimum: Number(e.target.value)}}})}/>
          </label>
          <label className="field"><span>CGPA Medium below</span>
            <input type="number" step="0.05" value={cfg.rules.cgpa.medium_below}
              onChange={e => setCfg({...cfg, rules: {...cfg.rules, cgpa: {...cfg.rules.cgpa, medium_below: Number(e.target.value)}}})}/>
          </label>
          <label className="field"><span>CGPA High below</span>
            <input type="number" step="0.05" value={cfg.rules.cgpa.high_below}
              onChange={e => setCfg({...cfg, rules: {...cfg.rules, cgpa: {...cfg.rules.cgpa, high_below: Number(e.target.value)}}})}/>
          </label>
          <label className="field"><span>Behaviour lookback (days)</span>
            <input type="number" value={cfg.rules.behaviour.lookback_days}
              onChange={e => setCfg({...cfg, rules: {...cfg.rules, behaviour: {...cfg.rules.behaviour, lookback_days: Number(e.target.value)}}})}/>
          </label>
          <label className="field"><span>Behaviour Medium incidents</span>
            <input type="number" value={cfg.rules.behaviour.medium_incidents}
              onChange={e => setCfg({...cfg, rules: {...cfg.rules, behaviour: {...cfg.rules.behaviour, medium_incidents: Number(e.target.value)}}})}/>
          </label>
          <label className="field"><span>Behaviour High incidents</span>
            <input type="number" value={cfg.rules.behaviour.high_incidents}
              onChange={e => setCfg({...cfg, rules: {...cfg.rules, behaviour: {...cfg.rules.behaviour, high_incidents: Number(e.target.value)}}})}/>
          </label>
        </div>
      </fieldset>
    </details>

    <details className="ar-section">
      <summary><span>3. Portal source, local Ollama model &amp; email delivery</span><small>{cfg.portal.kind === 'fixture' ? '60 test students' : 'SSA portal'} · {cfg.drafting.mode} · {cfg.delivery.mode}</small></summary>
      <fieldset className="ar-fieldset" disabled={ro}>
        <div className="form-grid">
          <label className="field"><span>Portal source</span>
            <select value={cfg.portal.kind} onChange={e => setCfg({...cfg, portal: {...cfg.portal, kind: e.target.value as 'fixture' | 'ssa'}})}>
              <option value="fixture">60 made-up test students (safe fixture)</option>
              <option value="ssa">Real SSA portal (requires permission)</option>
            </select>
          </label>
          <label className="field"><span>SSA portal URL</span>
            <input value={cfg.portal.base_url} onChange={e => setCfg({...cfg, portal: {...cfg.portal, base_url: e.target.value}})}/>
          </label>
          <label className="field"><span>Drafting mode</span>
            <select value={cfg.drafting.mode} onChange={e => setCfg({...cfg, drafting: {...cfg.drafting, mode: e.target.value as 'ollama' | 'template'}})}>
              <option value="ollama">Local Ollama model (with template fallback)</option>
              <option value="template">Templates only</option>
            </select>
          </label>
          <label className="field"><span>Local Ollama model</span>
            <select value={cfg.drafting.model} onChange={e => setCfg({...cfg, drafting: {...cfg.drafting, model: e.target.value}})}>
              {LOCAL_MODELS.map(m => <option key={m} value={m}>{m}</option>)}
            </select>
          </label>
          <label className="field"><span>Email delivery</span>
            <select value={cfg.delivery.mode} onChange={e => setCfg({...cfg, delivery: {...cfg.delivery, mode: e.target.value as 'outbox' | 'smtp'}})}>
              <option value="outbox">Local test outbox (.eml files, no real mail)</option>
              <option value="smtp">SMTP per account</option>
            </select>
          </label>
          <label className="field"><span>Test redirect address (optional)</span>
            <input type="email" value={cfg.delivery.test_recipient}
              onChange={e => setCfg({...cfg, delivery: {...cfg.delivery, test_recipient: e.target.value}})}
              placeholder="Redirect all student emails here while testing"/>
          </label>
        </div>
        <label className="ar-check">
          <input type="checkbox" checked={cfg.portal.permission_confirmed}
            onChange={e => setCfg({...cfg, portal: {...cfg.portal, permission_confirmed: e.target.checked}})}/>
          University permission confirmed in writing before automating real SSA portal login
        </label>
      </fieldset>
    </details>

    <details className="ar-section">
      <summary><span>4. Reason accounts &amp; email templates (Behaviour, Attendance, CGPA)</span><small>3 accounts</small></summary>
      <fieldset className="ar-fieldset" disabled={ro}>
        {REASONS.map(reason => <div key={reason} className="ar-account-card">
          <h3>{reason.toUpperCase()} account</h3>
          <p className="hint">
            Passwords are read from environment variables: <code>PG_AR_{reason.toUpperCase()}_PORTAL_PASSWORD</code> ({settings.secrets[reason].portal ? 'set' : 'not set'}) ·{' '}
            <code>PG_AR_{reason.toUpperCase()}_SMTP_PASSWORD</code> ({settings.secrets[reason].smtp ? 'set' : 'not set'}).
          </p>
          <div className="form-grid">
            <label className="field"><span>Account label</span>
              <input value={cfg.accounts[reason].label} onChange={e => setCfg({...cfg, accounts: {...cfg.accounts, [reason]: {...cfg.accounts[reason], label: e.target.value}}})}/>
            </label>
            <label className="field"><span>Sender name</span>
              <input value={cfg.accounts[reason].sender_name} onChange={e => setCfg({...cfg, accounts: {...cfg.accounts, [reason]: {...cfg.accounts[reason], sender_name: e.target.value}}})}/>
            </label>
            <label className="field"><span>Sender email</span>
              <input type="email" value={cfg.accounts[reason].sender_email} onChange={e => setCfg({...cfg, accounts: {...cfg.accounts, [reason]: {...cfg.accounts[reason], sender_email: e.target.value}}})}/>
            </label>
            <label className="field"><span>Portal username</span>
              <input value={cfg.accounts[reason].portal_username} onChange={e => setCfg({...cfg, accounts: {...cfg.accounts, [reason]: {...cfg.accounts[reason], portal_username: e.target.value}}})}/>
            </label>
            <label className="field"><span>SMTP host</span>
              <input value={cfg.accounts[reason].smtp_host} onChange={e => setCfg({...cfg, accounts: {...cfg.accounts, [reason]: {...cfg.accounts[reason], smtp_host: e.target.value}}})}/>
            </label>
            <label className="field"><span>SMTP port</span>
              <input type="number" value={cfg.accounts[reason].smtp_port} onChange={e => setCfg({...cfg, accounts: {...cfg.accounts, [reason]: {...cfg.accounts[reason], smtp_port: Number(e.target.value)}}})}/>
            </label>
            <label className="field"><span>SMTP username</span>
              <input value={cfg.accounts[reason].smtp_username} onChange={e => setCfg({...cfg, accounts: {...cfg.accounts, [reason]: {...cfg.accounts[reason], smtp_username: e.target.value}}})}/>
            </label>
            <label className="field"><span>Next step / support guidance</span>
              <input value={cfg.guidance[reason]} onChange={e => setCfg({...cfg, guidance: {...cfg.guidance, [reason]: e.target.value}})}/>
            </label>
          </div>
          <label className="field"><span>Template subject</span>
            <input value={cfg.templates[reason].subject} onChange={e => setCfg({...cfg, templates: {...cfg.templates, [reason]: {...cfg.templates[reason], subject: e.target.value}}})}/>
          </label>
          <label className="field"><span>Template body</span>
            <textarea className="ar-textarea" value={cfg.templates[reason].body} onChange={e => setCfg({...cfg, templates: {...cfg.templates, [reason]: {...cfg.templates[reason], body: e.target.value}}})}/>
          </label>
        </div>)}
      </fieldset>
    </details>

    {!ro && <button disabled={busy}>{busy ? 'Saving…' : 'Save settings'}</button>}
  </form>
}
