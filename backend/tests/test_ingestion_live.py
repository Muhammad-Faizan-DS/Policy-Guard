"""Real local MiniLM, Chroma, SQLite and parser integration; no generated answers."""
from uuid import uuid4
from sqlalchemy import select,func
from sqlalchemy.orm import Session
import pytest
import httpx
from backend.tests.test_business import world
from backend.tests.test_ingestion import upload
from backend.app import queue,ingestion,local_retrieval,retrieval_jobs
from backend.app.db import write_transaction
from backend.app.models import SourceChunk,SourceSection,StageCheckpoint,Membership,User


def test_real_index_recovery_versions_rebuild_and_permission_scoped_search(world,monkeypatch):
    w=world
    first=upload(w,body=b'Policy: a replacement bus must arrive within 30 minutes.\n\nDrivers must hold a valid licence.').json()
    private=upload(w,visibility='private',body=b'PRIVATE-ADDRESS: 9 Fictional Secret Lane.').json()
    owner=str(uuid4())
    assert queue.acquire_worker(w['engine'],owner,30)
    job=queue.claim(w['engine'],owner,30)
    assert job.id==first['job_id']
    class SimulatedCrash(BaseException):
        pass
    real_upsert=local_retrieval.LocalIndex.upsert
    def crash_after_index(self,*args):
        real_upsert(self,*args)
        raise SimulatedCrash()
    with monkeypatch.context() as faults:
        faults.setattr(local_retrieval.LocalIndex,'upsert',crash_after_index)
        with pytest.raises(SimulatedCrash):
            ingestion.run_job(w['engine'],w['settings'],owner,job.id)
    assert w['school'].get('/api/v1/jobs/'+job.id).json()['progress']==2
    queue.release_worker(w['engine'],owner)
    owner=str(uuid4())
    assert queue.acquire_worker(w['engine'],owner,30)
    recovered=queue.claim(w['engine'],owner,30)
    assert recovered.id==job.id and recovered.attempts==2
    with monkeypatch.context() as faults:
        faults.setattr(ingestion.subprocess,'run',lambda *a,**k:pytest.fail('Completed parsing repeated on resume'))
        faults.setattr(local_retrieval.LocalMiniLM,'embed',lambda *a:pytest.fail('Committed vectors embedded twice'))
        ingestion.run_job(w['engine'],w['settings'],owner,job.id)
    assert w['school'].get('/api/v1/jobs/'+job.id).json()['state']=='completed'
    next_job=queue.claim(w['engine'],owner,30)
    assert next_job.id==private['job_id']
    ingestion.run_job(w['engine'],w['settings'],owner,next_job.id)
    assert w['school'].get('/api/v1/jobs/'+next_job.id).json()['state']=='completed'

    base='/api/v1/contracts/'+w['contract']['id']+'/search'
    def search(client,data):
        data={**data,'request_id':str(uuid4())}
        response=client.post(base,json=data)
        if response.status_code!=202:
            return response
        submitted=response.json()
        assert client.post(base,json=data).json()['id']==submitted['id']
        assert client.post(base,json={**data,'query':'different query'}).status_code==409
        other=w['school'] if client is w['provider'] else w['provider']
        assert other.get('/api/v1/jobs/'+submitted['id']).status_code==404
        task=queue.claim(w['engine'],owner,30)
        assert task.id==submitted['id']
        retrieval_jobs.run_job(w['engine'],w['settings'],owner,task.id)
        response=client.get('/api/v1/jobs/'+task.id)
        if response.status_code!=200:
            return response
        assert response.json()['state']=='completed',response.text
        return httpx.Response(200,json=response.json()['result'])
    query={'query':'What is the replacement bus deadline?','document_version_ids':[first['id']]}
    result=search(w['provider'],query)
    assert result.status_code==200,result.text
    assert '30 minutes' in result.text and 'PRIVATE-ADDRESS' not in result.text
    sources=result.json()['sources']
    assert sources and all(c['document_version_id']==first['id'] for c in sources)
    assert sources[0]['location']['kind']=='txt'
    assert w['provider'].get('/api/v1/sources/'+sources[0]['id']).status_code==200
    assert w['outsider'].get('/api/v1/sources/'+sources[0]['id']).status_code==404
    assert search(w['outsider'],query).status_code==404
    secret={'query':'private address','document_version_ids':[private['id']]}
    assert search(w['provider'],secret).status_code==404
    assert 'PRIVATE-ADDRESS' in search(w['school'],secret).text

    second=upload(w,document_id=first['document_id'],body=b'Policy: a replacement bus must arrive within 45 minutes.').json()
    job2=queue.claim(w['engine'],owner,30)
    ingestion.run_job(w['engine'],w['settings'],owner,job2.id)
    new_result=search(w['provider'],{**query,'document_version_ids':[second['id']]})
    assert new_result.status_code==200,new_result.text
    assert '45 minutes' in new_result.text and '30 minutes' not in new_result.text
    assert {s['id'] for s in sources}.isdisjoint(s['id'] for s in new_result.json()['sources'])
    assert '30 minutes' in search(w['provider'],query).text

    created=w['school'].post('/api/v1/contracts',json={'title':'Separate agreement','category':'transport',
        'organization_id':w['org'],'counterparty_slug':'demo-transport'}).json()
    party=next(p for p in created['parties'] if p['side']=='b')
    w['provider'].post(f"/api/v1/contracts/{created['id']}/parties/{party['id']}/accept")
    assert w['school'].post('/api/v1/contracts/'+created['id']+'/search',json=query).status_code==404

    request={'request_id':str(uuid4())}
    url='/api/v1/document-versions/'+first['id']+'/reindex'
    assert w['provider'].post(url,json=request).status_code==404
    rebuild=w['school'].post(url,json=request)
    assert rebuild.status_code==202,rebuild.text
    assert w['school'].post(url,json=request).json()['id']==rebuild.json()['id']
    assert w['provider'].post(base,json=query).status_code==409
    task=queue.claim(w['engine'],owner,30)
    with monkeypatch.context() as faults:
        faults.setattr(ingestion.subprocess,'run',lambda *a,**k:pytest.fail('Unchanged original parsed twice'))
        faults.setattr(local_retrieval.LocalMiniLM,'embed',lambda *a:pytest.fail('Unchanged model/source embedded twice'))
        ingestion.run_job(w['engine'],w['settings'],owner,task.id)
    assert w['school'].get('/api/v1/jobs/'+task.id).json()['state']=='completed'
    assert {s['id'] for s in search(w['provider'],query).json()['sources']}=={s['id'] for s in sources}
    with Session(w['engine']) as session:
        assert session.scalar(select(func.count()).select_from(SourceSection).where(SourceSection.document_version_id==first['id']))==3
        assert session.scalar(select(func.count()).select_from(SourceChunk).where(SourceChunk.document_version_id==first['id']))==2
        assert session.scalar(select(func.count()).select_from(StageCheckpoint).where(StageCheckpoint.job_id==first['job_id']))==3
    # Revocation between ranking and response must discard the result entirely.
    real_search=local_retrieval.LocalIndex.search
    def revoke_during_search(self,*args,**kwargs):
        found=real_search(self,*args,**kwargs)
        with write_transaction(w['engine']) as session:
            user=session.scalar(select(User).where(User.email=='demo-transport@example.test'))
            session.scalar(select(Membership).where(Membership.user_id==user.id)).active=False
        return found
    monkeypatch.setattr(local_retrieval.LocalIndex,'search',revoke_during_search)
    denied=search(w['provider'],query)
    assert denied.status_code==404 and '30 minutes' not in denied.text
    assert w['provider'].get('/api/v1/document-versions/'+first['id']+'/original').status_code==404
    monkeypatch.setattr(local_retrieval.LocalIndex,'search',real_search)
    pending=w['school'].post(base,json=secret).json()
    job_url='/api/v1/jobs/'+pending['id']
    assert w['school'].post(job_url+'/cancel').json()['state']=='cancelled'
    assert w['school'].post(job_url+'/resume').json()['state']=='queued'
    task=queue.claim(w['engine'],owner,30)
    retrieval_jobs.run_job(w['engine'],w['settings'],owner,task.id)
    assert 'PRIVATE-ADDRESS' in w['school'].get(job_url).text
    queue.release_worker(w['engine'],owner)
