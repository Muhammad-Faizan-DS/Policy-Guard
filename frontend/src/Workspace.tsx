import React, {useEffect, useState} from 'react'
import {call, setCsrf, uploadRegistration, WorkspaceError, Me, Org, Profile, Contract, Member, Employee} from './workspace-api'
import './workspace.css'
import Sources from './Sources'
import Audits from './Audits'
import Reviews from './Reviews'
import Chat from './Chat'
import AtRiskStudents from './AtRiskStudents'
import PresentationLogins, {initialPresentationLogins} from './PresentationLogins'

const friendly = (value: string) => value.replaceAll('_', ' ')
const errorText = (error: unknown) => error instanceof Error ? error.message : 'Request failed.'
const values = (event: React.FormEvent<HTMLFormElement>) => Object.fromEntries(new FormData(event.currentTarget).entries()) as Record<string,string>
const categories = ['construction','plumbing','electrical','catering','events','security','school_transport','hotel_cleaning','other']

function useAction() {
  const [busy, setBusy] = useState(false), [error, setError] = useState(''), [notice, setNotice] = useState('')
  async function run(action: () => Promise<void>) {
    setBusy(true); setError(''); setNotice('')
    try { await action(); setNotice('Saved successfully.') } catch (e) { setError(errorText(e)) } finally { setBusy(false) }
  }
  return {busy, run, feedback: <>{error && <p className="notice error" role="alert">{error}</p>}{notice && <p role="status" className="save-notice">{notice}</p>}</>}
}

function Field({name, label, value = '', type = 'text', required = false, max = 200}: {name: string; label: string; value?: string; type?: string; required?: boolean; max?: number}) {
  return <label className="field"><span>{label}</span><input name={name} defaultValue={value} type={type} required={required} maxLength={max} autoComplete={type === 'password' ? 'new-password' : undefined}/></label>
}

export default function Workspace({diagnostics}: {diagnostics: React.ReactNode}) {
  const [demoLogins,setDemoLogins]=useState(initialPresentationLogins)
  const loginForm=React.useRef<HTMLFormElement>(null)
  const [me, setMe] = useState<Me | null>(null), [loading, setLoading] = useState(true), [error, setError] = useState('')
  const [status, setStatus] = useState(false)
  const action = useAction()
  useEffect(() => {
    const controller = new AbortController()
    const expire = () => {setCsrf(''); setMe(null)}
    window.addEventListener('pg-session-expired', expire)
    call<Me>('/auth/me', 'GET', undefined, controller.signal).then(next => {setCsrf(next.csrf_token); setMe(next); setError('')})
      .catch(e => {if (!controller.signal.aborted && !(e instanceof WorkspaceError && e.status === 401)) setError(errorText(e))})
      .finally(() => {if (!controller.signal.aborted) setLoading(false)})
    return () => {controller.abort(); window.removeEventListener('pg-session-expired', expire)}
  }, [])
  if (status) return <><button className="back-workspace" onClick={() => setStatus(false)}>← Return to workspace</button>{diagnostics}</>
  if (loading) return <main className="loading-workspace" role="status">Opening your workspace…</main>
  if (!me) return <div className="login-layout"><section className="login-story"><div className="login-brand"><span className="mark" aria-hidden="true">P</span>PolicyGuard</div><div className="folio" aria-hidden="true"><span className="folio-back"/><span className="folio-page"><i/><b>✓</b></span></div><div className="login-caption"><h1>Contract review<br/><em>workspace</em></h1><p>Review agreements, trace findings to their sources and record each party’s approval.</p></div></section>
    <section className="login-form"><h2>Welcome back</h2><p>Sign in with your organization account.</p>{error && <p role="alert" className="error-text">{error}</p>}{action.feedback}
      <form ref={loginForm} onSubmit={e => {e.preventDefault(); const data = values(e); void action.run(async () => {const result = await call<Me>('/auth/login','POST',data); setCsrf(result.csrf_token); setMe(await call<Me>('/auth/me')); setError('')})}}>
        <label className="field"><span>Email</span><input name="email" type="email" required autoComplete="username"/></label>
        <label className="field"><span>Password</span><input name="password" type="password" required autoComplete="current-password"/></label>
        <button disabled={action.busy}>{action.busy ? 'Signing in…' : 'Sign in'}</button></form>
      <PresentationLogins logins={demoLogins} onLoad={setDemoLogins} onUse={account=>{
        const form=loginForm.current
        if(!form)return
        const email=form.elements.namedItem('email') as HTMLInputElement
        const password=form.elements.namedItem('password') as HTMLInputElement
        email.value=account.email
        password.value=account.password
        form.querySelector('button')?.focus()
      }}/>
      <button className="text-button" onClick={() => setStatus(true)}>View service status</button></section></div>
  return <SignedWorkspace key={me.user.id} initialMe={me} onStatus={() => setStatus(true)} onLogout={async () => {await call('/auth/logout','POST'); setCsrf(''); setMe(null); setError('')}}/>
}

function SignedWorkspace({initialMe, onStatus, onLogout}: {initialMe: Me; onStatus: () => void; onLogout: () => Promise<void>}) {
  const [me, setMe] = useState(initialMe), [page, setPage] = useState('contracts'), [orgId, setOrgId] = useState(initialMe.memberships[0]?.organization.id || '')
  const [profileId, setProfileId] = useState(''), [revision, setRevision] = useState(0)
  const action = useAction()
  useEffect(() => {
    const controller = new AbortController()
    const timer = setInterval(() => {void call<Me>('/auth/me','GET',undefined,controller.signal).then(next => {
      if (JSON.stringify(next.memberships) !== JSON.stringify(me.memberships)) {setMe(next); setOrgId(next.memberships[0]?.organization.id || ''); setProfileId(''); setRevision(v => v+1)}
    }).catch(() => undefined)}, 30000)
    return () => {controller.abort(); clearInterval(timer)}
  }, [me.memberships])
  const org = me.memberships.find(m => m.organization.id === orgId)
  return <div className="app business-app"><aside><a className="brand" href="#contracts" onClick={e => {e.preventDefault(); setPage('contracts')}}><span className="mark" aria-hidden="true">P</span><span>PolicyGuard</span></a>
    <p className="nav-label">WORKSPACE</p>{[['contracts','Contracts'],['at_risk','At-risk students'],['company','Company profile'],['people','People & offices'],['access','Account access']].map(([id,label]) => <button key={id} data-nav={id} aria-current={page === id ? 'page' : undefined} className={'nav nav-button '+(page === id ? 'active' : '')} onClick={() => {setPage(id); setProfileId('')}}>{label}</button>)}
    <button className="nav nav-button" data-nav="status" onClick={onStatus}>Service status</button><div className="sidebar-foot"><strong>{me.user.display_name}</strong><p>{me.user.email}</p><button className="text-button light" onClick={() => void action.run(onLogout)} disabled={action.busy}>Sign out</button></div></aside>
    <main><header><span>Workspace / <strong>{friendly(page)}</strong></span><span className="workspace-location">Local workspace</span></header>{action.feedback}
      <section className="intro"><div><h1>{profileId ? 'Partner company' : page === 'contracts' ? 'Your contracts' : page === 'at_risk' ? 'At-risk students' : page === 'company' ? 'Company profile' : page === 'people' ? 'People & offices' : 'Account access'}</h1></div></section>
      {page !== 'contracts' && !profileId && <label className="org-picker">Organization<select value={orgId} onChange={e => setOrgId(e.target.value)}>{me.memberships.map(m => <option key={m.organization.id} value={m.organization.id}>{m.organization.name} · {friendly(m.role)}</option>)}</select></label>}
      <div key={revision}>{profileId ? <><button className="secondary" onClick={() => setProfileId('')}>← Back to contracts</button><ProfilePage key={profileId} id={profileId} mode="company"/></> : page === 'contracts' ? <Contracts me={me} onProfile={setProfileId}/> : !org ? <p className="notice">No active organization membership. Ask your organization administrator to restore access.</p> : page === 'at_risk' ? <AtRiskStudents key={orgId} org={org.organization}/> : page === 'access' ? <AccessPage key={orgId} org={org.organization} admin={org.role === 'org_admin'}/> : <ProfilePage key={orgId + page} id={orgId} mode={page}/>}</div>
      <footer>PolicyGuard AI <span>Evidence review is not government verification. Approval records are not electronic signatures.</span></footer></main></div>
}

function Contracts({me, onProfile}: {me: Me; onProfile: (id: string) => void}) {
  const [contracts, setContracts] = useState<Contract[]>([]), [selected, setSelected] = useState(''), [error,setError] = useState(''), [loaded,setLoaded] = useState(false)
  const [reviewTarget,setReviewTarget]=useState<{contract:string;version:string;sequence:number}|null>(null)
  const [creating,setCreating] = useState(false), [members,setMembers] = useState<Record<string,Member[]>>({})
  const action = useAction()
  async function refresh(signal?: AbortSignal) {const rows = await call<Contract[]>('/contracts','GET',undefined,signal); setContracts(rows); setLoaded(true); setError('')}
  useEffect(() => {const controller = new AbortController(); void refresh(controller.signal).catch(e => {if (!controller.signal.aborted) {setError(errorText(e));setContracts([])}}); const timer=setInterval(() => {void refresh(controller.signal).catch(e => {if (!controller.signal.aborted) {setContracts([]);setError(errorText(e))}})},30000); return () => {controller.abort();clearInterval(timer)}}, [])
  const contract = contracts.find(c => c.id === selected)
  useEffect(() => {setMembers({}); if (!contract) return; const controller = new AbortController(); for (const party of contract.parties.filter(p => p.can_manage)) void call<Member[]>(`/organizations/${party.organization.id}/memberships`,'GET',undefined,controller.signal).then(rows => setMembers(old => ({...old,[party.id]:rows}))).catch(() => undefined); return () => controller.abort()}, [selected, contract?.id])
  if (error) return <p role="alert" className="notice error">{error} <button className="secondary" onClick={() => void action.run(() => refresh())}>Retry</button></p>
  return <>{action.feedback}<div className="toolbar"><span>{loaded ? `${contracts.length} agreement${contracts.length === 1 ? '' : 's'}` : 'Loading agreements…'}</span><button onClick={() => {setCreating(v => !v);setSelected('')}} disabled={!me.memberships.some(m => m.role === 'org_admin')}>{creating ? 'Close form' : '+ New contract'}</button></div>
    {creating && <section className="panel"><h2>Create an agreement workspace</h2><p>The other organization must accept your invitation before its detailed profile is shared.</p><form className="form-grid" onSubmit={e => {e.preventDefault(); const data = values(e); void action.run(async () => {const next = await call<Contract>('/contracts','POST',data); await refresh();setCreating(false);setSelected(next.id)})}}>
      <Field name="title" label="Agreement title" required/><label className="field">Category<select name="category">{categories.map(c => <option key={c}>{c}</option>)}</select></label><Field name="project_site" label="Project site / official address" max={1000}/>
      <label className="field">Your organization<select name="organization_id">{me.memberships.filter(m => m.role === 'org_admin').map(m => <option value={m.organization.id} key={m.organization.id}>{m.organization.name}</option>)}</select></label>
      <Field name="counterparty_slug" label="Counterparty organization code" required max={100}/><div className="form-end"><button disabled={action.busy}>Create & invite</button></div></form></section>}
    {!loaded && <p>Loading contracts…</p>}{loaded && !contracts.length && <div className="panel empty">No contracts are assigned to your account yet.</div>}
    {contract ? <><button className="secondary" onClick={() => {setReviewTarget(null);setSelected('')}}>← All contracts</button><section className="panel contract-heading"><Avatar contract={contract}/><div><p className="eyebrow">{friendly(contract.category)}</p><h2>{contract.title}</h2><p>{contract.project_site || 'No project site entered'}</p><span className="pill neutral">{contract.state}</span></div></section>
      <div className="notice"><p>This workspace has its own avatar and permissions. Cloud processing requires both parties’ consent, organization permission and permission for every source.</p></div>
      {contract.state === 'active' && <nav className="contract-jumps" aria-label="Contract sections">
        <a href="#contract-parties">Parties</a><a href="#contract-sources">Sources</a><a href="#contract-audit">Audit</a><a className="review-jump" href="#contract-review">Review</a><a href="#contract-chat">Chat</a>
      </nav>}
      <div className="party-grid" id="contract-parties">{contract.parties.map(party => <section className="panel" key={party.id}><p className="eyebrow">PARTY {party.side.toUpperCase()}</p><h2>{party.organization.name}</h2><p>{party.organization.slug} · {party.accepted ? 'Accepted' : 'Invitation pending'}</p>
        {contract.state === 'active' && <button className="secondary" onClick={() => onProfile(party.organization.id)}>View company profile</button>}
        {party.can_manage && !party.accepted && <button onClick={() => void action.run(async () => {await call(`/contracts/${contract.id}/parties/${party.id}/accept`,'POST');await refresh()})} disabled={action.busy}>Accept invitation</button>}
        <h3 className="section-title">Assigned contacts</h3>{party.assignments.length ? party.assignments.map(a => <div className="record-row" key={a.id}><span>{a.display_name}<small>{friendly(a.role)}</small></span>{party.can_manage && <button className="text-button" disabled={action.busy} onClick={() => void action.run(async () => {await call(`/contracts/${contract.id}/parties/${party.id}/assignments/${a.id}`,'DELETE');await refresh()})}>Remove</button>}</div>) : <p className="hint">No contacts assigned.</p>}
        {party.can_manage && party.accepted && <form className="stack-form" onSubmit={e => {e.preventDefault(); const data=values(e);void action.run(async () => {await call(`/contracts/${contract.id}/parties/${party.id}/assignments`,'POST',data);await refresh()})}}><label className="field">Account<select name="user_id" required><option value="">Select a member</option>{members[party.id]?.filter(m => m.active).map(m => <option key={m.id} value={m.user.id}>{m.user.display_name} · {m.role}</option>)}</select></label><label className="field">Contract responsibility<select name="role">{['viewer','reviewer','approver','escalation'].map(role => <option key={role}>{role}</option>)}</select></label><button disabled={action.busy}>Assign contact</button></form>}
        <h3 className="section-title">Cloud consent</h3><p>{party.cloud_allowed ? 'This party permits cloud processing.' : 'This party requires local processing.'}</p>{party.can_manage && <button className="secondary" disabled={action.busy} onClick={() => void action.run(async () => {await call(`/contracts/${contract.id}/parties/${party.id}/cloud-permission`,'PUT',{allowed:!party.cloud_allowed});await refresh()})}>{party.cloud_allowed ? 'Require local processing' : 'Permit cloud processing'}</button>}
      </section>)}</div><Sources key={contract.id} contract={contract} me={me} onReview={(id,version)=>{setSelected(id);setReviewTarget(prev=>({contract:id,version,sequence:(prev?.sequence ?? 0)+1}))}}/><Audits key={'audit-'+contract.id} contract={contract} me={me}/><Reviews key={'review-'+contract.id+'-'+(reviewTarget?.contract===contract.id?reviewTarget.sequence:0)} contract={contract} me={me} initialVersion={reviewTarget?.contract===contract.id?reviewTarget.version:undefined}/><Chat key={'chat-'+contract.id} contract={contract} me={me}/></> : <div className="contract-grid">{contracts.map(c => <button className="contract-card" key={c.id} onClick={() => setSelected(c.id)}><Avatar contract={c}/><span className="pill neutral" data-state={c.state}>{friendly(c.state)}</span><h2>{c.title}</h2><p>{c.parties.map(p => p.organization.name).join(' + ')}</p><span className="card-category">{friendly(c.category)} <b>↗</b></span></button>)}</div>}</>
}

function Avatar({contract}: {contract: Contract}) {return <span className="contract-avatar" title={'Contract avatar '+contract.avatar_id} style={{backgroundColor:contract.avatar_color}}>{contract.title.split(' ').slice(0,2).map(w => w[0]).join('').toUpperCase()}</span>}

function ProfilePage({id,mode}: {id: string; mode: string}) {
  const [profile,setProfile] = useState<Profile|null>(null), [error,setError] = useState(''), [editing,setEditing] = useState<Employee|null>(null)
  const action = useAction()
  async function refresh(signal?: AbortSignal) {setProfile(await call<Profile>(`/organizations/${id}/profile`,'GET',undefined,signal));setError('')}
  useEffect(() => {const controller = new AbortController(); void refresh(controller.signal).catch(e => {if(!controller.signal.aborted) {setProfile(null);setError(errorText(e))}});return () => controller.abort()}, [id])
  if(error) return <p role="alert" className="notice error">{error}</p>
  if(!profile) return <p>Loading company records…</p>
  const sharedFields = [['legal_name','Legal name'],['jurisdiction','Jurisdiction'],['registration_id','Registration identifier'],['head_name','CEO / head'],['official_email','Official email'],['official_phone','Official phone'],['official_address','Official address']]
  return <>{action.feedback}<section className="panel"><div className="panel-heading"><div><h2>{profile.organization.name}</h2><p>{profile.organization.industry} · organization code: <b>{profile.organization.slug}</b></p></div><span className="pill neutral">PROFILE V{profile.version}</span></div>
    {mode === 'company' ? profile.can_manage ? <form key={profile.version} className="form-grid" onSubmit={e => {e.preventDefault();const data=values(e);void action.run(async () => {await call(`/organizations/${id}/profile`,'PUT',{expected_version:profile.version,shared:Object.fromEntries(sharedFields.map(([key]) => [key,data[key]])),private:{internal_notes:data.internal_notes}});await refresh()})}}>
      {sharedFields.map(([name,label]) => <Field key={name} name={name} label={label} value={profile.shared[name]} max={name==='official_address'?1000:200}/>)}<Field name="internal_notes" label="Private organization notes (administrators only)" value={profile.private?.internal_notes} max={3000}/><div className="form-end"><button disabled={action.busy}>Save new profile version</button></div></form> : <dl className="facts">{sharedFields.map(([key,label]) => <React.Fragment key={key}><dt>{label}</dt><dd>{profile.shared[key] || 'Not entered'}</dd></React.Fragment>)}</dl> : <><h3>Employees & official contacts</h3>{!profile.employees.length && <p className="hint">No employees entered.</p>}{profile.employees.map(employee => <div className="employee-row" key={employee.id}><div><strong>{employee.name}</strong><p>{employee.job_title} · {employee.shared.official_email || 'No official email'}</p>{employee.private && <p className="private-field">Restricted details: {employee.private.residential_address || 'No residential address'} · {employee.private.personal_phone || 'No personal phone'}</p>}</div>{profile.can_manage && <button className="secondary" onClick={() => setEditing(employee)}>Edit</button>}</div>)}
      {profile.can_manage && <form key={editing?.id || 'new'} className="form-grid inset-form" onSubmit={e => {e.preventDefault(); const form=e.currentTarget,data=values(e);void action.run(async () => {await call(`/organizations/${id}/employees${editing ? '/'+editing.id : ''}`, editing?'PUT':'POST', {name:data.name,job_title:data.job_title,office_id:data.office_id || null,user_id:editing?.user_id || null,shared:{official_email:data.official_email,official_phone:data.official_phone},private:{residential_address:data.residential_address,personal_phone:data.personal_phone,internal_notes:data.internal_notes}});form.reset();setEditing(null);await refresh()})}}><h3 className="full-width">{editing?'Edit employee':'Add an employee'}</h3>
        <Field name="name" label="Name" required value={editing?.name}/><Field name="job_title" label="Official role" required value={editing?.job_title}/><Field name="official_email" label="Official email (shared)" value={editing?.shared.official_email}/><Field name="official_phone" label="Official phone (shared)" value={editing?.shared.official_phone}/>
        <label className="field">Work location<select name="office_id" defaultValue={editing?.office_id || ''}><option value="">Not assigned</option>{profile.offices.map(o => <option key={o.id} value={o.id}>{o.label}</option>)}</select></label><Field name="residential_address" label="Residential address (restricted)" value={editing?.private?.residential_address} max={1000}/><Field name="personal_phone" label="Personal phone (restricted)" value={editing?.private?.personal_phone}/><Field name="internal_notes" label="Internal notes (restricted)" value={editing?.private?.internal_notes} max={3000}/>
        <div className="form-end"><button disabled={action.busy}>{editing?'Save employee':'Add employee'}</button>{editing && <button type="button" className="secondary" onClick={() => setEditing(null)}>Cancel edit</button>}</div></form>}</>}
  </section>{mode==='company' && profile.employees.length>0 && <section className="panel"><h2>Official staff contacts</h2>{profile.employees.map(employee => <div className="record-row" key={employee.id}><span><b>{employee.name}</b><small>{employee.job_title} · {employee.shared.official_email || 'No official email'} · {employee.shared.official_phone || 'No official phone'}</small></span></div>)}</section>}<section className="panel"><h2>Offices & branches</h2>{profile.offices.map(office => <div className="record-row" key={office.id}><span><b>{office.label}</b><small>{office.official_address}</small></span></div>)}{profile.can_manage && mode==='people' && <form className="form-grid inset-form" onSubmit={e => {e.preventDefault();const form=e.currentTarget,data=values(e);void action.run(async () => {await call(`/organizations/${id}/offices`,'POST',data);form.reset();await refresh()})}}><Field name="label" label="Office / branch name" required max={100}/><Field name="official_address" label="Official address" required max={1000}/><button disabled={action.busy}>Save office</button></form>}</section>
  {mode === 'company' && <section className="panel"><h2>Evidence & processing permissions</h2><p>{profile.registration_evidence.length ? '' : 'No registration evidence uploaded. '}Evidence review is not government verification.</p>{profile.registration_evidence.map(e => <div className="record-row" key={e.id}><span>{friendly(e.status)}</span>{profile.can_manage && <><a href={`/api/v1/organizations/${id}/registration-evidence/${e.id}/original`} className="text-button">Download original</a>{e.status==='pending_review' && <button className="secondary" disabled={action.busy} onClick={() => void action.run(async () => {await call(`/organizations/${id}/registration-evidence/${e.id}/review`,'POST');await refresh()})}>Record manual review</button>}</>}</div>)}{profile.can_manage && <label className="field section-title">Upload registration evidence (PDF, PNG, JPG or TXT; up to 5 MB)<input type="file" accept=".pdf,.png,.jpg,.jpeg,.txt" disabled={action.busy} onChange={e => {const file=e.target.files?.[0]; if(file) void action.run(async () => {if(file.size>5*1024*1024) throw new Error('File exceeds 5 MB.');await uploadRegistration(id,file);await refresh()});e.target.value=''}}/></label>}<p>Organization cloud processing: <b>{profile.organization.cloud_allowed ? 'Permitted' : 'Disabled'}</b></p>{profile.can_manage && <button className="secondary" disabled={action.busy} onClick={() => void action.run(async () => {await call(`/organizations/${id}/cloud-permission`,'PUT',{allowed:!profile.organization.cloud_allowed});await refresh()})}>{profile.organization.cloud_allowed?'Disable cloud processing':'Permit cloud processing'}</button>}</section>}</>
}

function AccessPage({org,admin}: {org:Org;admin:boolean}) {
  const [members,setMembers] = useState<Member[]>([]), [error,setError] = useState('')
  const action = useAction()
  async function refresh(signal?: AbortSignal) {setMembers(await call<Member[]>(`/organizations/${org.id}/memberships`,'GET',undefined,signal))}
  useEffect(() => {if (!admin) return;const controller=new AbortController();void refresh(controller.signal).catch(e => {if(!controller.signal.aborted)setError(errorText(e))});return () => controller.abort()},[org.id,admin])
  if(!admin) return <div className="notice">Only your organization administrator can manage account access.</div>
  return <>{action.feedback}{error && <p className="notice error" role="alert">{error}</p>}<section className="panel"><h2>Organization members</h2><p>Contract responsibilities are assigned separately inside each agreement.</p>{members.map(member => <div className="record-row" key={member.id}><span><b>{member.user.display_name}</b><small>{member.user.email} · {friendly(member.role)} · {member.active?'active':'revoked'}</small></span><select aria-label={'Role for '+member.user.display_name} value={member.role} disabled={action.busy} onChange={e => {const role=e.target.value;void action.run(async () => {await call(`/organizations/${org.id}/memberships/${member.id}`,'PUT',{role,active:member.active});await refresh()})}}>{['org_admin','reviewer','viewer'].map(r => <option key={r}>{r}</option>)}</select><button className="secondary" disabled={action.busy} onClick={() => void action.run(async () => {await call(`/organizations/${org.id}/memberships/${member.id}`,'PUT',{role:member.role,active:!member.active});await refresh()})}>{member.active?'Revoke':'Restore'}</button></div>)}</section>
  <section className="panel"><h2>Add an account</h2><p>New accounts need an initial password of at least 12 characters. Existing accounts keep their password.</p><form className="form-grid" onSubmit={e => {e.preventDefault();const form=e.currentTarget,data=values(e);void action.run(async () => {await call(`/organizations/${org.id}/memberships`,'POST',{...data,initial_password:data.initial_password || null});form.reset();await refresh()})}}><Field name="display_name" label="Display name" required/><Field name="email" label="Email" type="email" required max={254}/><Field name="initial_password" label="Initial password (new account only)" type="password" max={256}/><label className="field">Organization role<select name="role"><option>viewer</option><option>reviewer</option><option>org_admin</option></select></label><div className="form-end"><button disabled={action.busy}>Add account</button></div></form></section></>
}
