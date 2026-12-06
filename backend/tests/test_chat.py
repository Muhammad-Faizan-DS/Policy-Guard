"""Chat permissions and scheduling. Provider/index outputs are explicit test doubles."""
import json
from uuid import uuid4
import pytest
from sqlalchemy import select,func
from sqlalchemy.orm import Session
from backend.tests.test_business import world
from backend.tests.test_audits import audit_world,ScriptedAdapters,start
from backend.tests.test_reviews import reviewed,decision
from backend.app import chat,queue,audit_workflow
from backend.app.db import write_transaction
from backend.app.models import (ModelRun,Job,ChatMessage,Membership,SourceChunk,Document,DocumentVersion,CacheEntry)
from backend.app.audit_output import ChatOutput,validated
from backend.app.model_adapters import Generation


def submit(w,question='Explain the replacement bus deadline.',client=None,version=None,request_id=None):
    return (client or w['school']).post('/api/v1/contracts/'+w['contract']['id']+'/chat/jobs',json={
        'request_id':request_id or str(uuid4()),'contract_version_id':(version or w['version'])['id'],'question':question})


class Index:
    def search(self,query,scope,limit=4): return sorted(scope.chunk_ids)


class Explainer(ScriptedAdapters):
    def __init__(self,invalid=False,callback=None): super().__init__();self.invalid=invalid;self.callback=callback
    async def generate(self,target,messages,schema,on_progress=None,**kwargs):
        self.calls.append(target.model)
        if self.callback: self.callback()
        if on_progress: on_progress(54)
        sources=json.loads(messages[1]['content'])['evidence']
        key,source=next((k,s) for k,s in sources.items() if s['kind']=='contract')
        return Generation(target.model,json.dumps({'answer':'The contract allows 60 minutes.',
            'quotes':[{'source_id':'invented' if self.invalid else key,'quote':source['text']}],'insufficient':False}),{}, {})


def run(w,adapters=None,index=None):
    owner=str(uuid4());assert queue.acquire_worker(w['engine'],owner,30)
    task=queue.claim(w['engine'],owner,30);assert task and task.kind=='chat.answer'
    chat.run_job(w['engine'],w['settings'],owner,task.id,adapters or Explainer(),index or Index())
    queue.release_worker(w['engine'],owner)
    return w['school'].get('/api/v1/jobs/'+task.id)


def test_direct_lookup_history_and_private_party_isolation(audit_world):
    w=audit_world
    result=submit(w,'Official contacts').json()
    assert result['state']=='completed' and result['result']['mode']=='direct_lookup'
    assert result['result']['references'] and result['result']['model'] is None
    assert w['provider'].get('/api/v1/jobs/'+result['id']).status_code==404
    url='/api/v1/contracts/'+w['contract']['id']+'/chat/history?version_id='+w['version']['id']
    assert len(w['school'].get(url).json()['messages'])==2
    assert w['provider'].get(url).json()['messages']==[]
    assert w['outsider'].get(url).status_code==404
    operational=submit(w,'Was the bus late yesterday?').json()['result']
    assert operational['insufficient'] and operational['mode']=='direct_lookup'
    with Session(w['engine']) as s: assert s.scalar(select(func.count()).select_from(ModelRun))==0


def test_cited_generation_cache_and_membership_revocation(audit_world):
    w=audit_world;response=submit(w);assert response.status_code==202
    output=run(w).json()
    assert output['state']=='completed',output
    result=output['result'];assert result['mode']=='fresh_generation' and result['citations']
    assert result['model']['actual_model']=='llama3.1:8b'
    cached=submit(w).json();assert cached['result']['mode']=='cache'
    assert cached['result']['model']==result['model']
    assert submit(w,client=w['provider']).json()['state']=='queued'
    with write_transaction(w['engine']) as s:
        entry=s.scalar(select(CacheEntry).where(CacheEntry.cache_key==cached['payload']['cache_key']))
        entry.expires_at=0
    # The partner's independently queued job is older. Finish it first.
    with Session(w['engine']) as s:
        partner_job=s.scalar(select(Job).where(Job.state=='queued',Job.kind=='chat.answer'))
        partner_id=partner_job.id
    assert w['provider'].post('/api/v1/jobs/'+partner_id+'/cancel').json()['state']=='cancelled'
    assert submit(w).json()['state']=='queued'
    assert run(w).json()['result']['mode']=='fresh_generation'
    assert submit(w).json()['result']['mode']=='cache'
    with write_transaction(w['engine']) as s:
        user_id=s.get(Job,output['id']).owner_user_id
        membership=s.scalar(select(Membership).where(Membership.user_id==user_id,Membership.organization_id==w['org']))
        membership.active=False
    assert submit(w).status_code==404
    assert w['school'].get('/api/v1/jobs/'+cached['id']).status_code==404
    assert w['school'].get('/api/v1/jobs/'+output['id']+'/events').status_code==404


def test_version_prompt_cache_isolation_and_source_revocation(audit_world,monkeypatch):
    w=audit_world;submit(w);first=run(w).json()
    monkeypatch.setattr(chat,'PROMPT','chat-test-next')
    assert submit(w).json()['state']=='queued'
    run(w)
    changed=w['school'].post('/api/v1/contracts/'+w['contract']['id']+'/versions',json={
        'request_id':str(uuid4()),'expected_latest':1,'document_version_ids':[w['policy'],w['draft']]}).json()
    assert submit(w,version=changed).json()['state']=='queued'
    with write_transaction(w['engine']) as s:
        source=s.get(DocumentVersion,w['draft']);s.get(Document,source.document_id).visibility='private'
    assert w['school'].get('/api/v1/jobs/'+first['id']).status_code==409
    assert submit(w).status_code==409


def test_revoke_during_generation_persists_no_answer_or_cache(audit_world):
    w=audit_world;submit(w)
    def revoke():
        with write_transaction(w['engine']) as s:
            source=s.get(DocumentVersion,w['draft']);s.get(Document,source.document_id).visibility='private'
    response=run(w,Explainer(callback=revoke))
    assert response.status_code==409
    with Session(w['engine']) as s:
        assert s.scalar(select(func.count()).select_from(CacheEntry))==0
        assert s.scalar(select(func.count()).select_from(ChatMessage).where(ChatMessage.role=='assistant'))==0
        assert s.scalar(select(Job.state).where(Job.kind=='chat.answer'))=='failed'


def test_cancel_resume_duplicate_and_invalid_quotes_fail_closed(audit_world):
    w=audit_world;key=str(uuid4());job=submit(w,request_id=key).json()
    assert submit(w,request_id=key).json()['id']==job['id']
    assert submit(w,'A different question',request_id=key).status_code==409
    assert w['school'].post('/api/v1/jobs/'+job['id']+'/cancel').json()['state']=='cancelled'
    assert w['school'].post('/api/v1/jobs/'+job['id']+'/resume').json()['state']=='queued'
    result=run(w,Explainer(invalid=True)).json()
    assert result['state']=='failed' and result['result'] is None
    with Session(w['engine']) as s:
        assert s.scalar(select(func.count()).select_from(ModelRun))==3
        assert s.scalar(select(func.count()).select_from(ChatMessage).where(ChatMessage.role=='assistant'))==0


def test_chat_priority_yields_audit_between_actual_stages(audit_world):
    w=audit_world;owner,task=start(w)
    class Interleaving(ScriptedAdapters):
        async def generate(self,target,*args,**kwargs):
            value=await super().generate(target,*args,**kwargs)
            if target.model=='qwen2.5:3b': assert submit(w).status_code==202
            return value
    adapters=Interleaving()
    audit_workflow.run_job(w['engine'],w['settings'],owner,task.id,adapters)
    with Session(w['engine']) as s:
        assert s.get(Job,task.id).state=='queued' and s.get(Job,task.id).attempts==0
        assert s.scalar(select(func.count()).select_from(ModelRun).where(ModelRun.job_id==task.id))==1
    next_task=queue.claim(w['engine'],owner,30);assert next_task.kind=='chat.answer'
    chat.run_job(w['engine'],w['settings'],owner,next_task.id,Explainer(),Index())
    assert queue.claim(w['engine'],owner,30).id==task.id
    audit_workflow.run_job(w['engine'],w['settings'],owner,task.id,adapters)
    with Session(w['engine']) as s:
        assert s.get(Job,task.id).state=='waiting_review'
        assert s.scalar(select(func.count()).select_from(ModelRun).where(ModelRun.job_id==task.id))==3


def test_answer_validation_rejects_invented_citations_and_numbers():
    sources={'S1':{'kind':'contract','text':'Replacement bus within 60 minutes.'}}
    base={'answer':'The deadline is 60 minutes.','quotes':[{'source_id':'S1','quote':sources['S1']['text']}],'insufficient':False}
    assert validated(ChatOutput,json.dumps(base),sources).quotes
    base['answer']='The deadline is 99 minutes.'
    with pytest.raises(ValueError,match='unsupported_numeric'): validated(ChatOutput,json.dumps(base),sources)
    base['quotes']=[]
    with pytest.raises(ValueError,match='chat_citations_required'): validated(ChatOutput,json.dumps(base),sources)


def test_long_cloud_quota_wait_allows_chat_and_bounds_provider_retries(audit_world):
    from backend.app.model_adapters import ProviderError
    from backend.app.models import ProviderQuota
    w=audit_world
    class Limited(ScriptedAdapters):
        async def catalog(self,provider):
            models=await super().catalog(provider)
            return set(models)-{'phi3:mini'} if provider=='ollama' else models
        async def generate(self,target,*args,**kwargs):
            if target.provider=='groq':
                self.calls.append((target,None))
                raise ProviderError('quota_limited',3600)
            return await super().generate(target,*args,**kwargs)
    adapters=Limited()
    owner,task=start(w)
    audit_workflow.run_job(w['engine'],w['settings'],owner,task.id,adapters)
    assert submit(w).status_code==202
    with Session(w['engine']) as session:
        job=session.get(Job,task.id)
        assert job.state=='waiting_quota' and job.lease_owner is None
        assert job.next_attempt_at-job.updated_at>3500
    pending=queue.claim(w['engine'],owner,30)
    assert pending.kind=='chat.answer'
    chat.run_job(w['engine'],w['settings'],owner,pending.id,Explainer(),Index())
    assert w['school'].get('/api/v1/jobs/'+pending.id).json()['state']=='completed'
    for _ in range(3):
        with write_transaction(w['engine']) as session:
            session.get(Job,task.id).next_attempt_at=0
            session.get(ProviderQuota,'groq').next_allowed_at=0
        queue.acquire_worker(w['engine'],owner,30)
        assert queue.claim(w['engine'],owner,30).id==task.id
        audit_workflow.run_job(w['engine'],w['settings'],owner,task.id,adapters)
    with Session(w['engine']) as session:
        job=session.get(Job,task.id)
        assert job.state=='failed' and job.last_error=='model_retry_exhausted'
    assert sum(t.provider=='groq' for t,_ in adapters.calls)==3


def test_approved_profile_lookup_uses_snapshot_and_excludes_private_fields(reviewed):
    w=reviewed
    url='/api/v1/organizations/'+w['org']+'/profile'
    assert w['school'].put(url,json={'expected_version':1,'shared':{'head_name':'Fictional original head'},
        'private':{'internal_notes':'PRIVATE-CHAT-EXCLUSION'}}).status_code==200
    for client,org in [(w['school'],w['org']),(w['provider'],w['other_org'])]: assert decision(w,client,org)[0].status_code==201
    requests=w['school'].post(w['review_url']+'/approval-requests',json=w['expected']).json()
    for client,org in [(w['school'],w['org']),(w['provider'],w['other_org'])]:
        identifier=next(r['id'] for r in requests if r['party_id']==w['party_ids'][org])
        assert client.post('/api/v1/approval-requests/'+identifier+'/approve',json=w['expected']).status_code==200
    assert w['school'].put(url,json={'expected_version':2,'shared':{'head_name':'Fictional changed head'},
        'private':{'internal_notes':'PRIVATE-CHAT-EXCLUSION'}}).status_code==200
    answer=submit(w,'Who is the CEO?',client=w['provider'])
    assert answer.status_code==202
    assert 'Fictional original head' in answer.text and 'Fictional changed head' not in answer.text
    assert 'PRIVATE-CHAT-EXCLUSION' not in answer.text and answer.json()['result']['mode']=='direct_lookup'


def test_private_sources_never_enter_shared_version_chat_and_viewers_can_ask(audit_world):
    w=audit_world
    w['source']('evidence','PRIVATE-CHAT-SOURCE',visibility='private')
    with write_transaction(w['engine']) as s:
        from backend.app.models import Assignment,User,ContractParty
        user=s.scalar(select(User).where(User.email=='demo-school@example.test'))
        member=s.scalar(select(Membership).where(Membership.user_id==user.id,Membership.organization_id==w['org']))
        member.role='viewer'
        party=s.scalar(select(ContractParty).where(ContractParty.contract_id==w['contract']['id'],ContractParty.organization_id==w['org']))
        s.add(Assignment(party_id=party.id,user_id=user.id,role='viewer'))
    class Checked(Explainer):
        async def generate(self,target,messages,*args,**kwargs):
            assert 'PRIVATE-CHAT-SOURCE' not in json.dumps(messages)
            return await super().generate(target,messages,*args,**kwargs)
    assert submit(w).status_code==202
    assert run(w,Checked()).json()['state']=='completed'
    representatives=submit(w,'Who can approve this contract?').json()['result']['answer']
    assert 'No eligible representative recorded' in representatives
    assert user.display_name not in representatives
