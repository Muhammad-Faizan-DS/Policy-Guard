"""Human review and transactional approval of one immutable contract version."""
from typing import Literal
from uuid import UUID
from fastapi import APIRouter,Request
from pydantic import Field
from sqlalchemy import select,func
from . import security as sec,queue
from .audits import bundle,version_view
from .business_schemas import Input,SharedProfile
from .models import (ContractVersion,ContractParty,Membership,Assignment,User,AuditRun,Job,
    ExtractionSection,CoverageRow,Finding,CriticCheck,PolicyRequirement,Decision,RevisionDraft,
    ApprovalRequest,Approval,ProfileSnapshot,ProfileVersion,Office,SourceSection,SourceChunk,ModelRun)

router=APIRouter(prefix='/api/v1')


def latest_version(session,version):
    latest=session.scalar(select(func.max(ContractVersion.version)).where(ContractVersion.contract_id==version.contract_id))
    if latest!=version.version:
        raise queue.QueueError('version_changed_refresh_required',409)


def acting_party(session,user_id,contract_id,party_id):
    _,parties=sec.contract_access(session,user_id,contract_id,write=True,active=True)
    party=next((p for p in parties if p.id==party_id),None)
    if not party:
        raise queue.QueueError('party_action_denied',403)
    member=sec.member(session,user_id,party.organization_id)
    if member.role=='viewer' or (member.role!='org_admin' and not session.scalar(select(Assignment.id).where(
        Assignment.party_id==party.id,Assignment.user_id==user_id,Assignment.role.in_(['reviewer','approver'])))):
        raise queue.QueueError('party_reviewer_required',403)
    return party


def current_audit(session,version):
    return session.scalar(select(AuditRun).where(AuditRun.contract_version_id==version.id).order_by(AuditRun.created_at.desc(),AuditRun.id).limit(1))


def review_items(session,version):
    audit=current_audit(session,version)
    rows=list(session.execute(select(Finding,PolicyRequirement,CoverageRow).join(CoverageRow,Finding.coverage_row_id==CoverageRow.id)
        .join(PolicyRequirement,PolicyRequirement.id==CoverageRow.requirement_id).where(CoverageRow.audit_run_id==audit.id))) if audit else []
    def critics(identifier):
        return [{'judgment':c.judgment,'explanation':c.explanation,'source_ids':c.source_ids} for c in session.scalars(select(CriticCheck).where(CriticCheck.finding_id==identifier))]
    result=[{'finding_id':f.id,'classification':f.classification,'requirement':r.text,'explanation':f.explanation,
        'source_ids':f.source_ids,'processing_state':c.processing_state,'critics':critics(f.id),'carried':False} for f,r,c in rows]
    for identifier in version.carried_finding_ids:
        f=session.get(Finding,identifier)
        c=session.get(CoverageRow,f.coverage_row_id) if f else None
        original=session.get(AuditRun,c.audit_run_id) if c else None
        parent=session.get(ContractVersion,original.contract_version_id) if original else None
        if not parent or parent.contract_id!=version.contract_id:
            raise queue.QueueError('invalid_review_lineage',409)
        r=session.get(PolicyRequirement,c.requirement_id)
        current_sources=[s for i in result if not i['carried'] and i['requirement']==r.text for s in i['source_ids']]
        result.append({'finding_id':f.id,'classification':f.classification,'requirement':r.text,'explanation':f.explanation,
            'source_ids':list(dict.fromkeys(f.source_ids+current_sources)),'processing_state':c.processing_state,'critics':critics(f.id),'carried':True})
    return audit,result


def decision_view(d):
    return {'id':d.id,'finding_id':d.finding_id,'contract_version_id':d.contract_version_id,'user_id':d.user_id,
        'party_id':d.party_id,'action':d.action,'rationale':d.rationale,'source_ids':d.source_ids,'created_at':d.created_at}


def readiness(session,version):
    audit,items=review_items(session,version)
    parties=list(session.scalars(select(ContractParty).where(ContractParty.contract_id==version.contract_id)))
    decisions=list(session.scalars(select(Decision).where(Decision.contract_version_id==version.id).order_by(Decision.created_at,Decision.id)))
    reasons=[]
    if not audit or session.get(Job,audit.job_id).state!='waiting_review':
        reasons.append('completed_audit_required')
    else:
        inventory=list(session.scalars(select(ExtractionSection).where(ExtractionSection.audit_run_id==audit.id)))
        coverage=list(session.scalars(select(CoverageRow).where(CoverageRow.audit_run_id==audit.id)))
        if not inventory or any(r.state!='processed' for r in inventory): reasons.append('source_inventory_incomplete')
        if not coverage or any(r.processing_state not in {'checked','needs_review'} for r in coverage): reasons.append('audit_processing_incomplete')
        if len([i for i in items if not i['carried']])!=len(coverage): reasons.append('findings_incomplete')
    for item in items:
        history=[d for d in decisions if d.finding_id==item['finding_id']]
        last={d.party_id:d for d in history}
        needs_explicit=item['carried'] or item['classification']!='aligned' or item['processing_state']=='needs_review'
        challenged=any(d.action in {'challenge','clarify','revise'} for d in history)
        allowed={'accept_as_is'} if needs_explicit else {'accept_finding','accept_as_is'}
        resolved=not needs_explicit and not challenged or all(p.id in last and last[p.id].action in allowed for p in parties)
        item['resolved']=resolved
        if not resolved: reasons.append('unresolved_finding:'+item['finding_id'])
    if len(parties)!=2 or not all(p.accepted for p in parties): reasons.append('two_accepted_parties_required')
    return {'ready':not reasons,'reasons':reasons,'audit_id':audit.id if audit else None,'items':items,
        'decisions':[decision_view(d) for d in decisions]}


def canonical_contract(session,documents):
    source=next(s for d,s in documents if d.kind=='contract')
    text='\n\n'.join(session.scalars(select(SourceSection.text).where(SourceSection.document_version_id==source.id).order_by(SourceSection.ordinal)))
    if not text: raise queue.QueueError('contract_text_unavailable',409)
    return source,text


def approval_view(session,version):
    result=[]
    for row in session.scalars(select(ApprovalRequest).where(ApprovalRequest.contract_version_id==version.id)):
        approval=session.scalar(select(Approval).where(Approval.request_id==row.id))
        result.append({'id':row.id,'party_id':row.party_id,'authorized_user_id':row.authorized_user_id,
            'approval_id':approval.id if approval else None,'approved_at':approval.created_at if approval else None,
            'snapshots':[p.snapshot for p in session.scalars(select(ProfileSnapshot).where(ProfileSnapshot.approval_id==approval.id))] if approval else []})
    return result


def revision_explanations(session,revision):
    return [run.output['explanation'] for identifier in revision.model_run_ids
        if (run:=session.get(ModelRun,identifier)) and run.job_id==revision.job_id
        and not run.error_code and isinstance(run.output,dict) and run.output.get('explanation')]


@router.get('/versions/{version_id}/review')
def detail(version_id:UUID,request:Request):
    from .revisions import revision_diff
    with sec.access(request) as (session,user,_):
        version,_=bundle(session,user.id,str(version_id))
        result=readiness(session,version)
        result.update(version=version_view(session,version),parent_version_id=version.parent_version_id,
            approvals=approval_view(session,version),revisions=[{'id':r.id,'state':r.state,'job_id':r.job_id,
                'proposed_version_id':r.proposed_version_id,'decision_ids':r.decision_ids,'diff':revision_diff(r.before_text,r.proposed_text) if r.proposed_text else '',
                'model_run_ids':r.model_run_ids,'explanations':revision_explanations(session,r)} for r in session.scalars(select(RevisionDraft).where(RevisionDraft.base_version_id==version.id).order_by(RevisionDraft.created_at))])
        return result


class DecisionInput(Input):
    request_id:UUID
    party_id:UUID
    finding_id:UUID
    action:Literal['accept_finding','challenge','clarify','revise','accept_as_is']
    rationale:str=Field(min_length=5,max_length=700)
    source_ids:list[UUID]=Field(min_length=1,max_length=256)
    expected_content_hash:str=Field(min_length=64,max_length=64)


@router.post('/versions/{version_id}/decisions',status_code=201)
def decide(version_id:UUID,data:DecisionInput,request:Request):
    with sec.access(request,write=True) as (session,user,_):
        version,_=bundle(session,user.id,str(version_id),write=True)
        acting_party(session,user.id,version.contract_id,str(data.party_id))
        latest_version(session,version)
        if version.content_hash!=data.expected_content_hash: raise queue.QueueError('version_hash_changed',409)
        prior=session.get(Decision,str(data.request_id))
        payload={'contract_version_id':version.id,'finding_id':str(data.finding_id),'party_id':str(data.party_id),
            'user_id':user.id,'action':data.action,'rationale':data.rationale,'source_ids':sorted({str(s) for s in data.source_ids})}
        if prior:
            if any(getattr(prior,k)!=v for k,v in payload.items()): raise queue.QueueError('idempotency_conflict',409)
            return decision_view(prior)
        if version.state!='review_required': raise queue.QueueError('version_not_available_for_review',409)
        _,items=review_items(session,version)
        item=next((i for i in items if i['finding_id']==str(data.finding_id)),None)
        if not item: raise queue.QueueError('finding_not_in_version',404)
        if item['carried'] and data.action=='revise': raise queue.QueueError('revise_current_audit_finding',409)
        if not set(payload['source_ids']).issubset(item['source_ids']): raise queue.QueueError('decision_sources_not_in_finding',422)
        from .ingestion import source_access
        for identifier in payload['source_ids']:
            chunk=session.get(SourceChunk,identifier)
            if not chunk: raise queue.QueueError('source_not_found',404)
            source_access(session,user.id,chunk.document_version_id)
        decision=Decision(id=str(data.request_id),**payload);session.add(decision);session.flush()
        return decision_view(decision)


class ExpectedVersion(Input):
    expected_content_hash:str=Field(min_length=64,max_length=64)


def eligible_approver(session,user_id,party):
    user=session.get(User,user_id)
    member=session.scalar(select(Membership).where(Membership.user_id==user_id,Membership.organization_id==party.organization_id,Membership.active.is_(True)))
    return bool(user and user.active and member and member.role!='viewer' and session.scalar(select(Assignment.id).where(
        Assignment.party_id==party.id,Assignment.user_id==user_id,Assignment.role=='approver')))


@router.post('/versions/{version_id}/approval-requests')
def request_approval(version_id:UUID,data:ExpectedVersion,request:Request):
    with sec.access(request,write=True) as (session,user,_):
        version,_=bundle(session,user.id,str(version_id),write=True,settings=request.app.state.settings)
        latest_version(session,version)
        if version.content_hash!=data.expected_content_hash: raise queue.QueueError('version_hash_changed',409)
        if version.state not in {'review_required','ready_for_approval'}: raise queue.QueueError('version_not_ready_for_approval',409)
        if not readiness(session,version)['ready']: raise queue.QueueError('unresolved_review_blocks_approval',409)
        parties=list(session.scalars(select(ContractParty).where(ContractParty.contract_id==version.contract_id).order_by(ContractParty.side)))
        users=[]
        for party in parties:
            previous=session.scalar(select(ApprovalRequest).where(ApprovalRequest.contract_version_id==version.id,ApprovalRequest.party_id==party.id))
            candidates=[previous.authorized_user_id] if previous else list(session.scalars(select(Assignment.user_id).where(
                Assignment.party_id==party.id,Assignment.role=='approver').order_by(Assignment.created_at,Assignment.id)))
            chosen=next((u for u in candidates if eligible_approver(session,u,party)),None)
            if not chosen: raise queue.QueueError('party_approver_assignment_required',409)
            if chosen in users: raise queue.QueueError('distinct_party_approvers_required',409)
            users.append(chosen)
            if not previous: session.add(ApprovalRequest(contract_id=version.contract_id,contract_version_id=version.id,party_id=party.id,authorized_user_id=chosen))
        version.state='ready_for_approval';session.flush()
        return approval_view(session,version)


def shared_snapshot(session,party):
    profile=session.scalar(select(ProfileVersion).where(ProfileVersion.organization_id==party.organization_id).order_by(ProfileVersion.version.desc()).limit(1))
    if not profile: raise queue.QueueError('party_profile_required',409)
    return profile,{'organization_id':party.organization_id,'party_id':party.id,'profile_version_id':profile.id,
        'shared':{k:v for k,v in profile.shared_fields.items() if k in SharedProfile.model_fields},
        'offices':[{'label':o.label,'official_address':o.official_address} for o in session.scalars(select(Office).where(Office.organization_id==party.organization_id))],
        'assignments':[{'user_id':a.user_id,'display_name':session.get(User,a.user_id).display_name,'role':a.role} for a in session.scalars(select(Assignment).where(Assignment.party_id==party.id))]}


@router.post('/approval-requests/{request_id}/approve')
def approve(request_id:UUID,data:ExpectedVersion,request:Request):
    with sec.access(request,write=True) as (session,user,_):
        row=session.get(ApprovalRequest,str(request_id))
        if not row: raise queue.QueueError('not_found',404)
        version,_=bundle(session,user.id,row.contract_version_id,write=True,settings=request.app.state.settings)
        party=session.get(ContractParty,row.party_id)
        if user.id!=row.authorized_user_id or not eligible_approver(session,user.id,party): raise queue.QueueError('own_party_approver_required',403)
        latest_version(session,version)
        if data.expected_content_hash!=version.content_hash: raise queue.QueueError('version_hash_changed',409)
        previous=session.scalar(select(Approval).where(Approval.request_id==row.id))
        if previous: return {'id':previous.id,'version_state':version.state,'already_recorded':True}
        if version.state!='ready_for_approval' or not readiness(session,version)['ready']: raise queue.QueueError('version_not_ready_for_approval',409)
        approval=Approval(request_id=row.id,approver_user_id=user.id,expected_content_hash=version.content_hash)
        session.add(approval);session.flush()
        profile,snapshot=shared_snapshot(session,party)
        session.add(ProfileSnapshot(approval_id=approval.id,profile_version_id=profile.id,snapshot=snapshot))
        session.flush()
        approvals=approval_view(session,version)
        if len(approvals)==2 and all(a['approval_id'] for a in approvals):
            version.state='approved'
            for older in session.scalars(select(ContractVersion).where(ContractVersion.contract_id==version.contract_id,ContractVersion.version<version.version,ContractVersion.state=='approved')):
                older.state='superseded'
        return {'id':approval.id,'version_state':version.state,'already_recorded':False}
