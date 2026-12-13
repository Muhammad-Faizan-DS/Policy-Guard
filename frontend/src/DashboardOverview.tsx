import React, {useEffect, useState} from 'react'
import {call, Contract, Org} from './workspace-api'

type Run = {
  id: string; run_date: string; state: string; issue_count: number
  live: Record<string, number>
}
type SettingsResp = {
  config: {review_required: boolean; portal: {kind: string}}
}

export default function DashboardOverview({org, onNavigate}: {
  org: Org
  onNavigate: (page: string, arTab?: 'list' | 'review' | 'history' | 'settings') => void
}) {
  const [runs, setRuns] = useState<Run[]>([])
  const [pendingCount, setPendingCount] = useState(0)
  const [sentCount, setSentCount] = useState(0)
  const [contractsCount, setContractsCount] = useState(0)
  const [reviewRequired, setReviewRequired] = useState(true)
  const [portalKind, setPortalKind] = useState('fixture')
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')

  async function refresh() {
    const base = `/organizations/${org.id}/at-risk`
    const [r, p, h, s, c] = await Promise.all([
      call<Run[]>(`${base}/runs`).catch(() => []),
      call<{cases: unknown[]}>(`${base}/cases?state=pending_review`).catch(() => ({cases: []})),
      call<{cases: {state: string}[]}>(`${base}/cases?history=true`).catch(() => ({cases: []})),
      call<SettingsResp>(`${base}/settings`).catch(() => null),
      call<Contract[]>('/contracts').catch(() => []),
    ])
    setRuns(r)
    setPendingCount(p.cases.length)
    setSentCount(h.cases.filter(x => x.state === 'sent').length)
    setContractsCount(c.length)
    if (s) {
      setReviewRequired(s.config.review_required)
      setPortalKind(s.config.portal.kind)
    }
  }

  useEffect(() => {
    void refresh()
  }, [org.id])

  async function quickRun() {
    setBusy(true); setNotice(''); setError('')
    try {
      await call(`/organizations/${org.id}/at-risk/runs`, 'POST', {
        trigger: 'message',
        message: '11 students in your class are at risk',
      })
      setNotice('Daily check started! Opening At-risk students…')
      setTimeout(() => onNavigate('at_risk', 'list'), 700)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not start check.')
    } finally {
      setBusy(false)
    }
  }

  const latest = runs[0]
  const atRiskStudents = latest?.live?.students ?? 0

  return <div>
    <h1 className="dash-welcome">
      <span className="dash-accent-word">Welcome</span> to your Admin Dashboard!
    </h1>

    {error && <p className="notice error" role="alert">{error}</p>}
    {notice && <p className="save-notice" role="status">{notice}</p>}

    <div className="dash-status-banner">
      <div className="dash-status-left">
        <span className="dash-check-dot" aria-hidden="true">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
            <polyline points="20 6 9 17 4 12"/>
          </svg>
        </span>
        <span>
          Your At-Risk Student Agent &amp; PolicyGuard workspace are active ({portalKind === 'fixture' ? '60 test students' : 'SSA portal'} · {reviewRequired ? 'review mode ON' : 'auto-send ON'}).
        </span>
      </div>
      <div className="dash-status-right">
        <span className="dash-badge">SSA AGENT</span>
        <button className="mint-btn" disabled={busy} onClick={() => void quickRun()}>
          {busy ? 'Starting…' : 'Run daily check'}
        </button>
      </div>
    </div>

    <div className="dash-stat-grid">
      <button className="dash-stat-card" onClick={() => onNavigate('at_risk', 'list')}>
        <div>
          <div className="dash-stat-number">{atRiskStudents}</div>
          <div className="dash-stat-label">AT-RISK STUDENTS</div>
          <div className="dash-stat-sub">{latest ? `Last check: ${latest.run_date}` : 'Click Run daily check'}</div>
        </div>
        <svg className="dash-stat-art" viewBox="0 0 64 64" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M32 14L6 26l26 12 26-12-26-12z"/>
          <path d="M16 31v13c0 4 7 7 16 7s16-3 16-7V31"/>
          <path d="M54 28v16"/>
        </svg>
      </button>

      <button className="dash-stat-card" onClick={() => onNavigate('at_risk', 'review')}>
        <div>
          <div className="dash-stat-number">{pendingCount}</div>
          <div className="dash-stat-label">DRAFTS TO REVIEW</div>
          <div className="dash-stat-sub">Approve, edit or reject before sending</div>
        </div>
        <svg className="dash-stat-art" viewBox="0 0 64 64" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <rect x="8" y="14" width="48" height="36" rx="4"/>
          <path d="M8 18l24 17 24-17"/>
        </svg>
      </button>

      <button className="dash-stat-card" onClick={() => onNavigate('at_risk', 'history')}>
        <div>
          <div className="dash-stat-number">{sentCount}</div>
          <div className="dash-stat-label">EMAILS SENT</div>
          <div className="dash-stat-sub">Full audit trail &amp; cool-down guard</div>
        </div>
        <svg className="dash-stat-art" viewBox="0 0 64 64" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M54 10L28 36"/>
          <path d="M54 10L38 54l-10-18-18-10 44-16z"/>
        </svg>
      </button>

      <button className="dash-stat-card" onClick={() => onNavigate('contracts')}>
        <div>
          <div className="dash-stat-number">{contractsCount}</div>
          <div className="dash-stat-label">CONTRACTS</div>
          <div className="dash-stat-sub">PolicyGuard compliance agreements</div>
        </div>
        <svg className="dash-stat-art" viewBox="0 0 64 64" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M16 8h22l12 12v36H16z"/>
          <path d="M38 8v12h12"/>
          <path d="M24 32h18M24 40h18M24 48h12"/>
        </svg>
      </button>
    </div>

    <div className="dash-steps">
      <div className="dash-step">
        <div className="dash-step-num">1</div>
        <h3>Check students</h3>
        <p>Fixed rules check Behaviour, Attendance and CGPA across all 60 students. Missing data is flagged, never emailed.</p>
      </div>
      <div className="dash-step">
        <div className="dash-step-num">2</div>
        <h3>Review drafts</h3>
        <p>Local Ollama writes respectful emails with each student’s own figures. Approve, edit or reject before anything is sent.</p>
      </div>
      <div className="dash-step">
        <div className="dash-step-num">3</div>
        <h3>Send &amp; report</h3>
        <p>Emails go from the matching account with duplicate protection, and Madam receives a clear daily summary.</p>
      </div>
    </div>
  </div>
}
