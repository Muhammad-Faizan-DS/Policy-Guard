"""Scoped review exports; private party/profile fields never enter the report."""
import json
from typing import Literal
from uuid import UUID
from fastapi import APIRouter,Request,Response
from sqlalchemy import select
from . import security as sec
from .audits import bundle,version_view
from .reviews import readiness,approval_view,canonical_contract,shared_snapshot,decision_view,revision_explanations
from .models import Organization,Contract,ContractParty,AuditRun,ModelRun,RevisionDraft,Decision

router=APIRouter(prefix='/api/v1')


def report(session,user_id,version_id,settings):
    from .revisions import revision_diff
    version,documents=bundle(session,user_id,version_id,settings=settings)
    review=readiness(session,version)
    approvals=approval_view(session,version)
    contract=session.get(Contract,version.contract_id)
    _,text=canonical_contract(session,documents)
    audits=list(session.scalars(select(AuditRun).where(AuditRun.contract_version_id==version.id)))
    revisions=list(session.scalars(select(RevisionDraft).where(RevisionDraft.proposed_version_id==version.id)))
    job_ids=[a.job_id for a in audits]+[r.job_id for r in revisions]
    approved=len(approvals)==2 and all(a['approval_id'] for a in approvals)
    profiles=[snapshot for a in approvals for snapshot in a['snapshots']] if approved else [shared_snapshot(session,p)[1] for p in
        session.scalars(select(ContractParty).where(ContractParty.contract_id==version.contract_id))]
    return {'title':contract.title,'version':version_view(session,version),'status':'approved historical' if approved and version.state=='superseded' else 'approved' if approved else 'draft',
        'contract_text':text,'review':review,'approvals':approvals,'party_profiles':profiles,
        'sources':[{'id':s.id,'document_id':d.id,'filename':s.filename,'kind':d.kind,'version':s.version,'sha256':s.sha256} for d,s in documents],
        'revisions':[{'id':r.id,'base_version_id':r.base_version_id,'decision_ids':r.decision_ids,
            'decisions':[decision_view(session.get(Decision,identifier)) for identifier in r.decision_ids],
            'diff':revision_diff(r.before_text,r.proposed_text),'explanations':revision_explanations(session,r),'accepted_by':r.accepted_by} for r in revisions],
        'models':[{'id':m.id,'role':m.role,'provider':m.provider,'requested_model':m.requested_model,'actual_model':m.actual_model,
            'prompt_version':m.prompt_version,'validation':m.validation,'error':m.error_code} for m in session.scalars(select(ModelRun).where(ModelRun.job_id.in_(job_ids)))],
        'notice':'Human review record. Recorded approval is not an electronic signature or legal certification.'}


def sections(data):
    yield 'Selected contract text',[data['contract_text']]
    yield 'Evidence versions',[s['kind']+': '+s['filename']+' (v'+str(s['version'])+')\nSource '+s['id']+'\nSHA-256 '+s['sha256'] for s in data['sources']]
    yield 'Findings and unresolved issues',[i['classification']+' — '+i['requirement']+'\n'+i['explanation']+'\nFinding '+i['finding_id']+
        ''.join('\nIndependent Critic: '+c['judgment']+' — '+c['explanation'] for c in i['critics'])+
        '\n'+('Resolved by recorded review' if i['resolved'] else 'Unresolved')+(' · carried from an earlier version' if i['carried'] else '')+'\nEvidence: '+', '.join(i['source_ids']) for i in data['review']['items']]
    yield 'Human decisions',[d['action']+' — '+d['rationale']+'\nDecision '+d['id']+'\nParty '+str(d['party_id'])+' · actor '+d['user_id']+'\nFinding '+d['finding_id'] for d in data['review']['decisions']]
    yield 'Accepted revision history',[r['diff']+'\nWriter explanation: '+' '.join(r['explanations'])+'\nDecision basis: '+', '.join(r['decision_ids'])+'\n'+'\n'.join(d['rationale'] for d in r['decisions'])+'\nAdopted by '+str(r['accepted_by']) for r in data['revisions']]
    yield 'Approvals',[('Approved' if a['approval_id'] else 'Pending')+' · party '+a['party_id']+'\nAuthorized representative '+a['authorized_user_id'] for a in data['approvals']]
    yield 'Party profiles at approval' if data['status'].startswith('approved') else 'Current shared party profiles',[
        'Organization '+p['organization_id']+'\nProfile version '+p['profile_version_id']+'\n'+
        '\n'.join(k.replace('_',' ').capitalize()+': '+str(v) for k,v in p['shared'].items())+
        '\n'+'\n'.join(o['label']+': '+o['official_address'] for o in p['offices'])+
        '\n'+'\n'.join(a['display_name']+' — '+a['role']+' ('+a['user_id']+')' for a in p['assignments'])
        for p in data['party_profiles']]
    yield 'Model provenance',[m['role']+' · '+m['provider']+' · '+str(m['actual_model'] or m['requested_model'])+'\nRun '+m['id']+' · '+m['prompt_version']+' · '+('rejected: '+m['error'] if m['error'] else 'validated') for m in data['models']]


@router.get('/versions/{version_id}/exports/{format}')
def download(version_id:UUID,format:Literal['md','json','docx'],request:Request):
    with sec.access(request) as (session,user,_):
        data=report(session,user.id,str(version_id),request.app.state.settings)
        if format == 'docx':
            from .word_report import render_word_report
            organization_ids = [p['organization_id'] for p in data['party_profiles']]
            organizations = dict(session.execute(select(Organization.id, Organization.name)
                                                 .where(Organization.id.in_(organization_ids))).all())
            changes = session.execute(select(RevisionDraft.before_text, RevisionDraft.proposed_text)
                                      .where(RevisionDraft.proposed_version_id == str(version_id))).all()
            body = render_word_report(data, organizations, changes)
    label='Version '+str(data['version']['version'])+' · '+data['status'].upper()
    if format=='json':
        body=json.dumps(data,ensure_ascii=False,indent=2).encode();media='application/json'
    elif format=='md':
        lines=['# '+data['title'],label,'Content hash: '+data['version']['content_hash'],data['notice']]
        for heading,paragraphs in sections(data): lines.extend(['## '+heading,*paragraphs])
        body='\n\n'.join(lines).encode();media='text/markdown; charset=utf-8'
    else:
        media='application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    filename='policyguard-v'+str(data['version']['version'])+'-'+data['status'].replace(' ','-')+'.'+format
    return Response(body,media_type=media,headers={'Content-Disposition':'attachment; filename="'+filename+'"','Cache-Control':'no-store'})
