"""Review transaction checks; audit model outputs here are scripted."""
from uuid import uuid4
import pytest
from sqlalchemy import select,func
from sqlalchemy.orm import Session
from backend.tests.test_business import world
from backend.tests.test_audits import audit_world,start,report,ScriptedAdapters
from backend.app import audit_workflow
from backend.app.db import write_transaction
from backend.app.models import Assignment,ContractParty,User,Approval,ContractVersion


@pytest.fixture
def reviewed(audit_world):
    w=audit_world;owner,task=start(w);w['owner']=owner
    audit_workflow.run_job(w['engine'],w['settings'],owner,task.id,ScriptedAdapters())
    w['audit']=report(w,task).json()
    w['finding']=w['audit']['coverage'][0]['finding']
    with write_transaction(w['engine']) as s:
        parties=list(s.scalars(select(ContractParty).where(ContractParty.contract_id==w['contract']['id'])))
        w['party_ids']={p.organization_id:p.id for p in parties}
        for org,email in [(w['org'],'demo-school@example.test'),(w['other_org'],'demo-transport@example.test')]:
            user=s.scalar(select(User).where(User.email==email))
            s.add(Assignment(party_id=w['party_ids'][org],user_id=user.id,role='approver'))
    w['review_url']='/api/v1/versions/'+w['version']['id']
    w['expected']={'expected_content_hash':w['version']['content_hash']}
    return w


def decision(w,client,org,action='accept_as_is',rationale='Explicit negotiated acceptance of this version and its known deadline difference.'):
    payload={**w['expected'],'request_id':str(uuid4()),'party_id':w['party_ids'][org],
        'finding_id':w['finding']['id'],'action':action,'rationale':rationale,'source_ids':w['finding']['source_ids']}
    return client.post(w['review_url']+'/decisions',json=payload),payload


def test_two_distinct_parties_exact_version_snapshot_and_duplicate_approval(reviewed):
    w=reviewed
    assert w['school'].post(w['review_url']+'/approval-requests',json=w['expected']).status_code==409
    denied,_=decision(w,w['school'],w['other_org'])
    assert denied.status_code in {403,404}
    first,payload=decision(w,w['school'],w['org'])
    assert first.status_code==201,first.text
    assert w['school'].post(w['review_url']+'/decisions',json=payload).json()['id']==first.json()['id']
    assert w['school'].post(w['review_url']+'/approval-requests',json=w['expected']).status_code==409
    assert decision(w,w['provider'],w['other_org'])[0].status_code==201
    response=w['school'].post(w['review_url']+'/approval-requests',json=w['expected'])
    assert response.status_code==200,response.text
    requests={r['party_id']:r for r in response.json()}
    own='/api/v1/approval-requests/'+requests[w['party_ids'][w['org']]]['id']+'/approve'
    other='/api/v1/approval-requests/'+requests[w['party_ids'][w['other_org']]]['id']+'/approve'
    assert w['school'].post(other,json=w['expected']).status_code==403
    assert w['school'].post(own,json={'expected_content_hash':'0'*64}).status_code==409
    first=w['school'].post(own,json=w['expected'])
    assert first.status_code==200 and first.json()['version_state']=='ready_for_approval',first.text
    duplicate=w['school'].post(own,json=w['expected'])
    assert duplicate.json()['id']==first.json()['id'] and duplicate.json()['already_recorded']
    assert w['provider'].post(other,json=w['expected']).json()['version_state']=='approved'
    before=w['provider'].get(w['review_url']+'/review').json()['approvals']
    assert len(before)==2 and all(r['snapshots'] for r in before)
    url='/api/v1/organizations/'+w['org']+'/profile'
    assert w['school'].put(url,json={'expected_version':1,'shared':{'legal_name':'Changed after approval'},'private':{'internal_notes':'PRIVATE-SNAPSHOT-SECRET'}}).status_code==200
    after=w['provider'].get(w['review_url']+'/review')
    assert after.json()['approvals']==before and 'PRIVATE-SNAPSHOT-SECRET' not in after.text
    assert w['outsider'].get(w['review_url']+'/review').status_code==404
    for format in ('md','json','docx'):
        exported=w['provider'].get(w['review_url']+'/exports/'+format)
        assert exported.status_code==200 and exported.headers['cache-control']=='no-store'
        assert 'PRIVATE-SNAPSHOT-SECRET' not in exported.text if format!='docx' else True
        assert w['outsider'].get(w['review_url']+'/exports/'+format).status_code==404
        if format=='json':
            assert exported.json()['status']=='approved' and exported.json()['version']['id']==w['version']['id']
        if format=='docx':
            from io import BytesIO
            from docx import Document
            document=Document(BytesIO(exported.content))
            paragraphs='\n'.join(p.text for p in document.paragraphs)
            approvals=document.tables[0]
            assert len(approvals.rows)==3
            assert all('Approved' in row.cells[2].text for row in approvals.rows[1:])
            text=paragraphs+'\n'+'\n'.join(cell.text for row in approvals.rows for cell in row.cells)
            assert 'APPROVED' in paragraphs and 'within 60 minutes' in paragraphs
            assert all(value not in text for value in ('PRIVATE-SNAPSHOT-SECRET','Changed after approval','@@',
                       'Model provenance','SHA-256',w['version']['id'],w['expected']['expected_content_hash']))
    with Session(w['engine']) as s: assert s.scalar(select(func.count()).select_from(Approval))==2


def test_new_version_blocks_stale_decisions_and_approvals(reviewed):
    w=reviewed
    for client,org in [(w['school'],w['org']),(w['provider'],w['other_org'])]:
        assert decision(w,client,org)[0].status_code==201
    requests=w['school'].post(w['review_url']+'/approval-requests',json=w['expected']).json()
    response=w['school'].post('/api/v1/contracts/'+w['contract']['id']+'/versions',json={
        'request_id':str(uuid4()),'expected_latest':1,'document_version_ids':[w['policy'],w['draft']]})
    assert response.status_code==201,response.text
    own=next(r for r in requests if r['party_id']==w['party_ids'][w['org']])
    assert w['school'].post('/api/v1/approval-requests/'+own['id']+'/approve',json=w['expected']).status_code==409
    assert decision(w,w['school'],w['org'])[0].status_code==409


def test_revision_preserves_original_indexes_new_version_and_full_reaudits_with_carried_issue(reviewed):
    import json
    from backend.app import queue,revisions,ingestion
    from backend.app.models import ProviderQuota,DocumentVersion
    w=reviewed
    result,_=decision(w,w['school'],w['org'],'revise','Revise the replacement bus deadline to 30 minutes; preserve every other term.')
    payload={**w['expected'],'request_id':str(uuid4()),'decision_ids':[result.json()['id']]}
    response=w['school'].post(w['review_url']+'/revisions',json=payload)
    assert response.status_code==202,response.text
    assert w['school'].post(w['review_url']+'/revisions',json=payload).json()['id']==response.json()['id']
    assert w['outsider'].get('/api/v1/jobs/'+response.json()['id']).status_code==404
    class Writer(ScriptedAdapters):
        async def generate(self,target,messages,*args,**kwargs):
            if target.model=='openai/gpt-oss-20b':
                from backend.app.model_adapters import Generation
                evidence=json.loads(messages[1]['content'])['evidence']
                before=evidence['C1']['text']
                return Generation(target.model,json.dumps({'edits':[{'source_id':'C1','before':before,'after':before.replace('60','30')}],
                    'decision_ids':['D1'],'explanation':'Implements the recorded deadline decision.'}),{'seconds':.01},{})
            generated=await super().generate(target,messages,*args,**kwargs)
            if target.model!='qwen2.5:3b':
                output=json.loads(generated.content);output['classification']='aligned';output['explanation']='Both deadlines are 30 minutes.'
                generated.content=json.dumps(output)
            return generated
    with write_transaction(w['engine']) as s: s.get(ProviderQuota,'groq').next_allowed_at=0
    queue.acquire_worker(w['engine'],w['owner'],30)
    task=queue.claim(w['engine'],w['owner'],30)
    revisions.run_job(w['engine'],w['settings'],w['owner'],task.id,Writer())
    review=w['school'].get(w['review_url']+'/review').json()
    draft=review['revisions'][0]
    assert draft['state']=='proposed',review
    assert draft['explanations']==['Implements the recorded deadline decision.']
    assert '\n-The provider' in draft['diff'] and '\n+The provider' in draft['diff']
    with Session(w['engine']) as s:
        original=s.get(DocumentVersion,w['draft']);path=w['settings'].data_dir/original.original_path
        original_bytes=path.read_bytes()
    adopt=w['school'].post('/api/v1/revisions/'+draft['id']+'/adopt',json={**w['expected'],'party_id':w['party_ids'][w['org']]})
    assert adopt.status_code==201,adopt.text
    child=adopt.json()
    assert child['version']==2 and child['parent_version_id']==w['version']['id'] and path.read_bytes()==original_bytes
    queue.acquire_worker(w['engine'],w['owner'],30)
    indexed=queue.claim(w['engine'],w['owner'],30)
    assert indexed.kind=='document.ingest'
    ingestion.run_job(w['engine'],w['settings'],w['owner'],indexed.id)
    assert w['school'].get('/api/v1/jobs/'+indexed.id).json()['state']=='completed'
    with write_transaction(w['engine']) as s: s.get(ProviderQuota,'groq').next_allowed_at=0
    queue.acquire_worker(w['engine'],w['owner'],30)
    audit=queue.claim(w['engine'],w['owner'],30)
    assert audit.kind=='audit.run' and audit.payload['contract_version_id']==child['id']
    audit_workflow.run_job(w['engine'],w['settings'],w['owner'],audit.id,Writer())
    new_url='/api/v1/versions/'+child['id']
    review=w['school'].get(new_url+'/review').json()
    assert not review['ready'] and any(i['carried'] and not i['resolved'] for i in review['items']),review
    assert all(i['classification']=='aligned' for i in review['items'] if not i['carried'])
    assert review['approvals']==[]
    assert w['school'].post(new_url+'/approval-requests',json={'expected_content_hash':child['content_hash']}).status_code==409
    assert 'within 30 minutes' in w['school'].get(new_url+'/exports/json').json()['contract_text']


def test_revision_validation_rejects_fabricated_edit_decision_and_unauthorized_number():
    import json
    from backend.app.audit_output import RevisionOutput,validated,ClauseEdit
    from backend.app.revisions import apply_edits
    sources={'C1':{'kind':'contract','text':'Supply a replacement bus within 60 minutes.'},'D1':{'kind':'decision','text':'Change the deadline to 30 minutes.'}}
    value={'edits':[{'source_id':'C1','before':sources['C1']['text'],'after':'Supply a replacement bus within 30 minutes.'}],
        'decision_ids':['D1'],'explanation':'Implements the recorded decision.'}
    assert validated(RevisionOutput,json.dumps(value),sources).edits[0].after.endswith('30 minutes.')
    value['edits'][0]['after']='Supply a replacement bus within 99 minutes.'
    with pytest.raises(ValueError,match='unsupported_numeric'): validated(RevisionOutput,json.dumps(value),sources)
    value['decision_ids']=['invented']
    with pytest.raises(ValueError,match='recorded_decision'): validated(RevisionOutput,json.dumps(value),sources)
    with pytest.raises(Exception,match='ambiguous'):
        apply_edits('same clause. same clause.',[ClauseEdit(source_id='C1',before='same clause.',after='changed clause.')])


def test_revoked_approver_and_concurrent_version_change_fail_closed(reviewed):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from fastapi.testclient import TestClient
    w=reviewed
    for client,org in [(w['school'],w['org']),(w['provider'],w['other_org'])]:
        assert decision(w,client,org)[0].status_code==201
    requests=w['school'].post(w['review_url']+'/approval-requests',json=w['expected']).json()
    own=next(r for r in requests if r['party_id']==w['party_ids'][w['org']])
    own_url='/api/v1/approval-requests/'+own['id']+'/approve'
    with write_transaction(w['engine']) as s:
        assignment=s.scalar(select(Assignment).where(Assignment.party_id==own['party_id'],Assignment.role=='approver'))
        assignment.role='reviewer';assignment_id=assignment.id
    assert w['school'].post(own_url,json=w['expected']).status_code==403
    with write_transaction(w['engine']) as s: s.get(Assignment,assignment_id).role='approver'
    barrier=Barrier(2)
    def competing(action):
        with TestClient(w['app']) as client:
            client.cookies.update(w['school'].cookies);client.headers['X-CSRF-Token']=w['school'].headers['X-CSRF-Token']
            barrier.wait(timeout=10)
            if action=='approve': return client.post(own_url,json=w['expected'])
            return client.post('/api/v1/contracts/'+w['contract']['id']+'/versions',json={
                'request_id':str(uuid4()),'expected_latest':1,'document_version_ids':[w['policy'],w['draft']]})
    with ThreadPoolExecutor(max_workers=2) as pool:
        approval,new_version=list(pool.map(competing,['approve','version']))
    assert new_version.status_code==201,new_version.text
    assert approval.status_code in {200,409},approval.text
    assert w['school'].post(own_url,json=w['expected']).status_code==409
    child=w['school'].get('/api/v1/versions/'+new_version.json()['id']+'/review').json()
    assert child['approvals']==[] and child['version']['state']=='draft'


def test_aligned_auditor_with_unresolved_critic_requires_both_explicit_decisions(reviewed):
    from backend.app.models import Finding,CoverageRow,CriticCheck
    w=reviewed
    with write_transaction(w['engine']) as s:
        finding=s.get(Finding,w['finding']['id']);finding.classification='aligned'
        s.get(CoverageRow,finding.coverage_row_id).processing_state='needs_review'
        critic=s.scalar(select(CriticCheck).where(CriticCheck.finding_id==finding.id))
        critic.judgment='unresolved';critic.explanation='Scripted uncertainty requires an explicit human decision.'
    view=w['school'].get(w['review_url']+'/review').json()
    assert not view['ready'] and view['items'][0]['critics'][0]['judgment']=='unresolved'
    assert decision(w,w['school'],w['org'],'accept_finding')[0].status_code==201
    assert decision(w,w['provider'],w['other_org'],'accept_as_is')[0].status_code==201
    assert not w['school'].get(w['review_url']+'/review').json()['ready']
    assert decision(w,w['school'],w['org'],'accept_as_is')[0].status_code==201
    assert w['school'].get(w['review_url']+'/review').json()['ready']
