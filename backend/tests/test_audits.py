"""Deterministic workflow/security tests use explicitly scripted provider outputs."""
import json
import hashlib
import time
from uuid import uuid4
import pytest
from sqlalchemy import select,func
from sqlalchemy.orm import Session
from pydantic import SecretStr
from backend.tests.test_business import world
from backend.app.db import write_transaction
from backend.app import queue,audit_workflow
from backend.app.model_adapters import Generation,ProviderError,GROQ_MODELS,LOCAL_MODELS
from backend.app.models import (Document,DocumentVersion,SourceSection,SourceChunk,Organization,Contract,ContractParty,
    Job,ModelRun,ProviderQuota,WorkerLease)


class ScriptedAdapters:
    def __init__(self,invalid=False,disconnect=False):
        self.calls=[];self.catalogs=[];self.invalid=invalid;self.disconnect=disconnect
    async def catalog(self,provider):
        self.catalogs.append(provider)
        return GROQ_MODELS if provider=='groq' else LOCAL_MODELS
    async def generate(self,target,messages,schema,on_progress=None,**kwargs):
        self.calls.append((target,messages))
        evidence=json.loads(messages[1]['content'])['evidence']
        if target.model=='gemma3:4b' and self.disconnect:
            self.disconnect=False
            raise ProviderError('provider_disconnected',30)
        quotes=[{'source_id':key,'quote':value['text']} for key,value in evidence.items()]
        if target.model=='qwen2.5:3b':
            output={'requirements':quotes,'complete':True,'explanation':'Policy requirement extracted from the original source.'}
            if self.invalid:
                output['requirements'][0]['source_id']='invented'
        else:
            output={'classification':'conflicting','quotes':quotes,'explanation':'The contract deadline exceeds the policy deadline.'}
        return Generation(target.model,json.dumps(output),{'seconds':0.01},{'input_tokens':10,'output_tokens':10})


@pytest.fixture
def audit_world(world):
    w=world
    w['settings'].cloud_enabled=True;w['settings'].free_confirmed=True;w['settings'].groq_key=SecretStr('synthetic-test-key')
    def source(kind,text,visibility='shared',cloud=True):
        with write_transaction(w['engine']) as session:
            doc=Document(contract_id=w['contract']['id'],owner_organization_id=w['org'],kind=kind,visibility=visibility,cloud_allowed=cloud)
            session.add(doc);session.flush()
            identifier=str(uuid4());relative='sources/'+identifier+'.txt'
            path=w['settings'].data_dir/relative;path.parent.mkdir(exist_ok=True);path.write_text(text,encoding='utf-8')
            digest=hashlib.sha256(path.read_bytes()).hexdigest()
            version=DocumentVersion(id=identifier,document_id=doc.id,version=1,sha256=digest,original_path=relative,
                media_type='text/plain',byte_count=path.stat().st_size,filename=kind+'.txt',parse_state='ready',index_state='ready',parser_version='policyguard-text-v1')
            session.add(version);session.flush()
            session.add(SourceSection(document_version_id=version.id,ordinal=0,location={'kind':'txt','line_start':1},text=text))
            session.add(SourceChunk(document_version_id=version.id,ordinal=0,location={'kind':'txt','line_start':1,'section_ordinal':0},text=text,text_hash=digest))
            return version.id
    w['source']=source
    w['policy']=source('policy','A replacement bus must arrive within 30 minutes of a breakdown.')
    w['draft']=source('contract','The provider will supply a replacement bus within 60 minutes of a breakdown.')
    with write_transaction(w['engine']) as session:
        for org in session.scalars(select(Organization)):
            org.cloud_allowed=True
        session.get(Contract,w['contract']['id']).cloud_allowed=True
        for party in session.scalars(select(ContractParty)):
            party.cloud_allowed=True
    data={'request_id':str(uuid4()),'expected_latest':0,'document_version_ids':[w['policy'],w['draft']]}
    response=w['school'].post('/api/v1/contracts/'+w['contract']['id']+'/versions',json=data)
    assert response.status_code==201,response.text
    w['version']=response.json()
    yield w


def submit(w):
    response=w['school'].post('/api/v1/contracts/'+w['contract']['id']+'/audits',json={
        'contract_version_id':w['version']['id'],'request_id':str(uuid4())})
    assert response.status_code==202,response.text
    return response.json()


def start(w):
    submit(w)
    owner=str(uuid4());assert queue.acquire_worker(w['engine'],owner,30)
    task=queue.claim(w['engine'],owner,30)
    return owner,task


def report(w,task):
    return w['school'].get('/api/v1/audits/'+task.payload['audit_run_id'])


def test_version_bound_three_role_workflow_and_independent_critic(audit_world):
    w=audit_world;adapters=ScriptedAdapters();owner,task=start(w)
    audit_workflow.run_job(w['engine'],w['settings'],owner,task.id,adapters)
    result=report(w,task)
    assert result.status_code==200,result.text
    data=result.json()
    assert data['job']['state']=='waiting_review',data
    assert data['inventory_complete'] and data['coverage_complete']
    assert len(data['coverage'])==1
    assert data['coverage'][0]['finding']['classification']=='conflicting'
    assert data['coverage'][0]['critics'][0]['judgment']=='confirmed'
    assert len({m['actual_model'] for m in data['models']})==3
    critic=next(messages for target,messages in adapters.calls if target.model=='gemma3:4b')
    assert 'auditor' not in critic[1]['content'].lower()
    extraction=next(messages for target,messages in adapters.calls if target.model=='qwen2.5:3b')
    assert set(json.loads(extraction[1]['content']))=={'evidence'}
    assert w['provider'].get('/api/v1/audits/'+data['id']).status_code==200
    assert w['outsider'].get('/api/v1/audits/'+data['id']).status_code==404
    assert w['outsider'].get('/api/v1/jobs/'+task.id).status_code==404
    assert w['provider'].post('/api/v1/jobs/'+task.id+'/resume').status_code==409


@pytest.mark.parametrize('fallback_ready',[False,True])
def test_private_sources_and_local_only_evidence_never_reach_cloud(audit_world,monkeypatch,fallback_ready):
    from backend.app.model_router import ModelRouter
    original=ModelRouter.__init__
    def configured(self,*args,**kwargs):
        original(self,*args,**kwargs)
        self.config['verified_fallback_models']=['phi3:mini'] if fallback_ready else []
    monkeypatch.setattr(ModelRouter,'__init__',configured)
    w=audit_world
    private=w['source']('policy','Private company rule.',visibility='private')
    response=w['school'].post('/api/v1/contracts/'+w['contract']['id']+'/versions',json={
        'request_id':str(uuid4()),'expected_latest':1,'document_version_ids':[private,w['draft']]})
    assert response.status_code==409
    with write_transaction(w['engine']) as session:
        version=session.get(DocumentVersion,w['policy']);session.get(Document,version.document_id).cloud_allowed=False
    adapters=ScriptedAdapters();owner,task=start(w)
    audit_workflow.run_job(w['engine'],w['settings'],owner,task.id,adapters)
    assert not any(t.provider=='groq' for t,m in adapters.calls)
    assert 'groq' not in adapters.catalogs
    data=report(w,task).json()
    if fallback_ready:
        assert data['coverage_complete']
        assert any(m['actual_model']=='phi3:mini' for m in data['models'])
    else:
        assert data['job']['last_error']=='local_fallback_unverified'


def test_fabricated_citation_exhausts_bounded_repairs_and_does_not_complete(audit_world):
    w=audit_world;adapters=ScriptedAdapters(invalid=True);owner,task=start(w)
    audit_workflow.run_job(w['engine'],w['settings'],owner,task.id,adapters)
    data=report(w,task).json()
    assert data['job']['state']=='failed' and len(adapters.calls)==3
    assert not data['inventory_complete'] and not data['coverage_complete']
    assert any(r['state']=='failed' for r in data['inventory'])
    assert data['coverage']==[]
    assert all(m['validation']['valid'] is False for m in data['models'])


def test_exact_quote_failure_has_specific_bounded_repair_feedback(audit_world):
    class Repairable(ScriptedAdapters):
        attempts=0
        async def generate(self,target,messages,*args,**kwargs):
            generated=await super().generate(target,messages,*args,**kwargs)
            if target.model=='openai/gpt-oss-120b':
                self.attempts+=1
                if self.attempts==1:
                    value=json.loads(generated.content)
                    value['quotes'][0]['quote']='"'+value['quotes'][0]['quote']+'"'
                    generated.content=json.dumps(value)
                else:
                    assert 'Do not add quotation marks inside the quote value' in messages[-1]['content']
            return generated
    w=audit_world;adapters=Repairable();owner,task=start(w)
    audit_workflow.run_job(w['engine'],w['settings'],owner,task.id,adapters)
    assert report(w,task).json()['job']['state']=='waiting_quota'
    with write_transaction(w['engine']) as session:
        session.get(Job,task.id).next_attempt_at=0
        session.get(ProviderQuota,'groq').next_allowed_at=0
    task=queue.claim(w['engine'],owner,30)
    audit_workflow.run_job(w['engine'],w['settings'],owner,task.id,adapters)
    data=report(w,task).json()
    assert data['coverage_complete'] and adapters.attempts==2,data
    rejected=[m for m in data['models'] if m['error']]
    assert len(rejected)==1 and rejected[0]['validation']['issue']=='fabricated_source_or_quote'


def test_provider_wait_releases_worker_and_reuses_auditor_checkpoint(audit_world):
    w=audit_world;adapters=ScriptedAdapters(disconnect=True);owner,task=start(w)
    audit_workflow.run_job(w['engine'],w['settings'],owner,task.id,adapters)
    assert report(w,task).json()['job']['state']=='waiting_quota'
    with write_transaction(w['engine']) as session:
        session.get(Job,task.id).next_attempt_at=0
    task=queue.claim(w['engine'],owner,30)
    assert task is not None
    audit_workflow.run_job(w['engine'],w['settings'],owner,task.id,adapters)
    data=report(w,task).json()
    assert data['job']['state']=='waiting_review',data
    assert sum(t.model=='openai/gpt-oss-120b' for t,m in adapters.calls)==1
    assert sum(t.model=='gemma3:4b' for t,m in adapters.calls)==2


def test_consent_revoked_before_transmission_blocks_cloud(audit_world):
    w=audit_world
    class Revoke(ScriptedAdapters):
        async def catalog(self,provider):
            result=await super().catalog(provider)
            if provider=='groq':
                with write_transaction(w['engine']) as session:
                    session.get(Contract,w['contract']['id']).cloud_allowed=False
            return result
    adapters=Revoke();owner,task=start(w)
    audit_workflow.run_job(w['engine'],w['settings'],owner,task.id,adapters)
    assert report(w,task).json()['job']['last_error']=='cloud_permission_changed'
    assert not any(t.provider=='groq' for t,m in adapters.calls)


def test_429_uses_only_explicitly_verified_and_available_fallback(audit_world,monkeypatch):
    from backend.app.model_router import ModelRouter
    w=audit_world
    original=ModelRouter.__init__
    def configured(self,*args,**kwargs):
        original(self,*args,**kwargs)
        self.config['verified_fallback_models']=['phi3:mini']
    monkeypatch.setattr(ModelRouter,'__init__',configured)
    class Quota(ScriptedAdapters):
        async def generate(self,target,*args,**kwargs):
            if target.provider=='groq':
                raise ProviderError('quota_limited',120)
            return await super().generate(target,*args,**kwargs)
    adapters=Quota();owner,task=start(w)
    audit_workflow.run_job(w['engine'],w['settings'],owner,task.id,adapters)
    assert report(w,task).json()['job']['last_error']=='local_fallback_scheduled'
    with write_transaction(w['engine']) as session:
        session.get(Job,task.id).next_attempt_at=0
    task=queue.claim(w['engine'],owner,30)
    audit_workflow.run_job(w['engine'],w['settings'],owner,task.id,adapters)
    data=report(w,task).json()
    assert data['job']['state']=='waiting_review',data
    assert any(m['actual_model']=='phi3:mini' and m['requested_model']=='openai/gpt-oss-120b' for m in data['models'])


def test_actual_worker_process_kill_resumes_persisted_graph(audit_world):
    import subprocess
    import sys
    from backend.app.settings import ROOT
    w=audit_world;task=submit(w)
    marker=w['settings'].data_dir/'critic-started'
    command=[sys.executable,str(ROOT/'backend/tests/audit_worker_fixture.py'),str(w['settings'].data_dir)]
    def wait_for_marker(process,path,timeout):
        deadline=time.monotonic()+timeout
        while not path.exists() and process.poll() is None and time.monotonic()<deadline:
            time.sleep(.1)
        assert path.exists(),f'Worker did not reach {path.name} (exit={process.poll()})'

    with (w['settings'].data_dir/'child-errors.txt').open('w') as errors:
        process=subprocess.Popen(command+['pause'],cwd=ROOT,stdout=subprocess.DEVNULL,stderr=errors,
            creationflags=0x08000000 if sys.platform=='win32' else 0)
        try:
            wait_for_marker(process,w['settings'].data_dir/'paused-worker-ready',120)
            wait_for_marker(process,marker,40)
            process.kill();process.wait(timeout=10)
        finally:
            if process.poll() is None:
                process.kill();process.wait(timeout=10)
    with (w['settings'].data_dir/'child-errors.txt').open('a') as errors:
        replacement=subprocess.Popen(command,cwd=ROOT,stdout=subprocess.DEVNULL,stderr=errors,
            creationflags=0x08000000 if sys.platform=='win32' else 0)
        try:
            wait_for_marker(replacement,w['settings'].data_dir/'replacement-ready',120)
            assert replacement.wait(timeout=45)==0
        finally:
            if replacement.poll() is None:
                replacement.kill();replacement.wait(timeout=10)
    result=w['school'].get('/api/v1/audits/'+task['payload']['audit_run_id']).json()
    assert result['job']['state']=='waiting_review',result
    assert sum(m['role']=='auditor' for m in result['models'])==1
    assert result['coverage_complete']


def test_missing_model_fails_without_generation_then_manual_resume(audit_world):
    w=audit_world
    class Missing(ScriptedAdapters):
        async def catalog(self,provider):
            return set()
    adapters=Missing();owner,task=start(w)
    audit_workflow.run_job(w['engine'],w['settings'],owner,task.id,adapters)
    assert report(w,task).json()['job']['last_error']=='model_unavailable'
    assert not adapters.calls
    response=w['school'].post('/api/v1/jobs/'+task.id+'/resume')
    assert response.status_code==200
    assert response.json()['payload']['retry_epoch']==1
    task=queue.claim(w['engine'],owner,30)
    audit_workflow.run_job(w['engine'],w['settings'],owner,task.id,ScriptedAdapters())
    assert report(w,task).json()['coverage_complete']


def test_queued_cancel_updates_audit_version_and_can_resume(audit_world):
    w=audit_world;task=submit(w)
    assert w['school'].post('/api/v1/jobs/'+task['id']+'/cancel').json()['state']=='cancelled'
    detail=w['school'].get('/api/v1/audits/'+task['payload']['audit_run_id']).json()
    assert detail['state']=='cancelled' and detail['version']['state']=='review_required'
    assert not detail['inventory_complete'] and not detail['coverage_complete']
    assert w['school'].post('/api/v1/jobs/'+task['id']+'/resume').json()['state']=='queued'
    owner=str(uuid4());assert queue.acquire_worker(w['engine'],owner,30)
    claimed=queue.claim(w['engine'],owner,30)
    audit_workflow.run_job(w['engine'],w['settings'],owner,claimed.id,ScriptedAdapters())
    assert report(w,claimed).json()['coverage_complete']


def test_uncertain_extraction_prevents_full_coverage_claim(audit_world):
    w=audit_world
    class Incomplete(ScriptedAdapters):
        async def generate(self,target,*args,**kwargs):
            result=await super().generate(target,*args,**kwargs)
            if target.model=='qwen2.5:3b':
                value=json.loads(result.content);value['complete']=False
                result.content=json.dumps(value)
            return result
    owner,task=start(w)
    audit_workflow.run_job(w['engine'],w['settings'],owner,task.id,Incomplete())
    data=report(w,task).json()
    assert data['job']['state']=='waiting_review'
    assert data['coverage'][0]['state']=='checked'
    assert not data['inventory_complete'] and not data['coverage_complete']
    assert not data['job']['result']['coverage_complete']


@pytest.mark.parametrize('late_clause,expected',[(True,'conflicting'),(False,'missing')])
def test_all_contract_windows_include_late_clause_and_resume(audit_world,late_clause,expected):
    import re
    w=audit_world
    text=('Administrative records are retained in the office archive. '*65)
    if late_clause:
        text+='The provider will supply a replacement bus within 60 minutes of a breakdown.'
    draft=w['source']('contract',text)
    response=w['school'].post('/api/v1/contracts/'+w['contract']['id']+'/versions',json={
        'request_id':str(uuid4()),'expected_latest':1,'document_version_ids':[w['policy'],draft]})
    assert response.status_code==201
    w['version']=response.json()
    class Windows(ScriptedAdapters):
        critics=0
        async def generate(self,target,messages,*args,**kwargs):
            if target.model=='qwen2.5:3b':
                return await super().generate(target,messages,*args,**kwargs)
            supplied=json.loads(messages[1]['content'])
            assert supplied['complete_supplied_scope'] is True and 'complete_contract_scope' not in supplied
            self.calls.append((target,messages))
            if target.model=='gemma3:4b':
                self.critics+=1
                if self.critics==2:
                    raise ProviderError('provider_disconnected',30)
            with write_transaction(w['engine']) as session:
                quota=session.get(ProviderQuota,'groq')
                if quota: quota.next_allowed_at=0
            evidence=json.loads(messages[1]['content'])['evidence']
            quotes=[{'source_id':'P1','quote':evidence['P1']['text']}]
            for key,value in evidence.items():
                match=re.search(r'replacement bus within 60 minutes',value['text']) if key!='P1' else None
                if match: quotes.append({'source_id':key,'quote':match[0]})
            output={'classification':'conflicting' if len(quotes)>1 else 'missing','quotes':quotes,
                'explanation':'The window contains a conflicting deadline.' if len(quotes)>1 else 'No applicable clause appears in this window.'}
            if 'match' in args[0]['properties']:
                output={'match':{'classification':'conflicting','quotes':quotes[1:]} if len(quotes)>1 else None,'explanation':output['explanation']}
            return Generation(target.model,json.dumps(output),{}, {})
    adapters=Windows();owner,task=start(w)
    audit_workflow.run_job(w['engine'],w['settings'],owner,task.id,adapters)
    partial=report(w,task).json()
    assert partial['job']['state']=='waiting_quota',partial
    assert not partial['coverage_complete']
    assert partial['coverage'][0]['finding'] is None
    assert len(partial['coverage'][0]['searched_scope']['windows'])==1
    with write_transaction(w['engine']) as session:
        session.get(Job,task.id).next_attempt_at=0
    task=queue.claim(w['engine'],owner,30)
    audit_workflow.run_job(w['engine'],w['settings'],owner,task.id,adapters)
    result=report(w,task).json()
    assert result['coverage_complete'],result
    row=result['coverage'][0]
    assert row['finding']['classification']==expected
    scope=row['searched_scope']
    assert scope['exhaustive'] and len(scope['windows'])==scope['total_windows']>1
    assert sum(m['role']=='auditor' for m in result['models'])==scope['total_windows']
