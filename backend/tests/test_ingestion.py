"""Real API/SQLite/parser checks; missing-model injection is explicitly marked."""
from uuid import uuid4
from sqlalchemy import select,func
from sqlalchemy.orm import Session
from backend.tests.test_business import world
from backend.app import queue
from backend.app.ingestion import run_job
from backend.app.models import SourceSection,StageCheckpoint,DocumentVersion


def upload(w,*,client=None,key=None,document_id=None,body=b'School policy: replacement bus within 30 minutes.',visibility='shared',filename='policy.txt'):
    return (client or w['school']).post('/api/v1/contracts/'+w['contract']['id']+'/documents',
        params={'filename':filename,'owner_organization_id':w['org'],'kind':'policy','visibility':visibility,
            **({'document_id':document_id} if document_id else {})},
        content=body,headers={'Idempotency-Key':key or str(uuid4())})


def test_upload_immutable_versions_idempotency_original_and_scope(world):
    w=world
    key=str(uuid4())
    first=upload(w,key=key)
    assert first.status_code==202,first.text
    version=first.json()
    assert upload(w,key=key).json()['id']==version['id']
    assert upload(w,key=key,body=b'Changed').status_code==409
    assert upload(w,document_id=version['document_id']).json()['id']==version['id']
    second=upload(w,document_id=version['document_id'],body=b'Updated deadline: within 45 minutes.').json()
    assert second['id']!=version['id'] and second['version']==2
    url='/api/v1/document-versions/'+version['id']+'/original'
    assert w['school'].get(url).content==b'School policy: replacement bus within 30 minutes.'
    assert w['provider'].get(url).status_code==200
    assert w['outsider'].get(url).status_code==404
    assert w['outsider'].get('/api/v1/jobs/'+version['job_id']).status_code==404
    assert w['outsider'].post('/api/v1/jobs/'+version['job_id']+'/cancel').status_code==404
    private=upload(w,visibility='private',body=b'Private organization policy.').json()
    assert w['provider'].get('/api/v1/document-versions/'+private['id']+'/original').status_code==404
    assert w['provider'].get('/api/v1/jobs/'+private['job_id']).status_code==404
    assert private['id'] not in {v['id'] for v in w['provider'].get('/api/v1/contracts/'+w['contract']['id']+'/documents').json()}
    assert upload(w,document_id=private['document_id'],visibility='shared').status_code==409


def test_upload_rejects_traversal_wrong_signature_size_and_other_party_mutation(world):
    w=world
    assert upload(w,filename='../secret.txt').status_code==422
    assert upload(w,filename='invalid.pdf').status_code==422
    assert upload(w,body=b'a'*(10*1024*1024+1)).status_code==413
    assert upload(w,client=w['provider']).status_code==404
    assert upload(w,client=w['outsider']).status_code==404
    w['settings'].source_max_bytes=1024
    assert w['school'].get('/api/v1/source-limits').json()['max_bytes']==1024
    assert upload(w,body=b'a'*1025).status_code==413
    w['settings'].source_max_chars=100
    version=upload(w,body=b'a'*101).json()
    owner=str(uuid4());queue.acquire_worker(w['engine'],owner,30)
    job=queue.claim(w['engine'],owner,30)
    run_job(w['engine'],w['settings'],owner,job.id)
    assert w['school'].get('/api/v1/jobs/'+version['job_id']).json()['last_error']=='extracted_text_too_large'


def test_parser_checkpoint_survives_missing_embedding_and_manual_resume(world,monkeypatch):
    from backend.app import local_retrieval
    w=world
    def absent():
        raise local_retrieval.RetrievalFailure('embedding_model_not_installed')
    monkeypatch.setattr(local_retrieval,'LocalMiniLM',absent)
    version=upload(w,body=b'First policy section.\n\nSecond policy section.').json()
    owner=str(uuid4())
    assert queue.acquire_worker(w['engine'],owner,30)
    job=queue.claim(w['engine'],owner,30)
    run_job(w['engine'],w['settings'],owner,job.id)
    result=w['school'].get('/api/v1/jobs/'+job.id).json()
    assert result['state']=='failed' and result['progress']==1
    assert result['last_error']=='embedding_model_not_installed'
    response=w['school'].get('/api/v1/document-versions/'+version['id']+'/sources').json()
    assert len(response['sections'])==3 and response['chunks']==[]
    assert all(s['inventory_state']=='not_processed' for s in response['sections'])
    section_ids=[s['id'] for s in response['sections']]
    assert w['school'].post('/api/v1/jobs/'+job.id+'/resume').status_code==200
    queue.claim(w['engine'],owner,30)
    run_job(w['engine'],w['settings'],owner,job.id)
    response=w['school'].get('/api/v1/document-versions/'+version['id']+'/sources').json()
    assert [s['id'] for s in response['sections']]==section_ids
    with Session(w['engine']) as session:
        assert session.scalar(select(func.count()).select_from(StageCheckpoint).where(StageCheckpoint.job_id==job.id))==1
    stream=w['school'].get('/api/v1/jobs/'+job.id+'/events')
    assert stream.status_code==200 and 'parsed' in stream.text and 'embedding_model_not_installed' in stream.text


def test_corrupt_parse_visible_and_original_preserved(world):
    w=world
    version=upload(w,body=b'%PDF-invalid-content',filename='broken.pdf').json()
    owner=str(uuid4());queue.acquire_worker(w['engine'],owner,30)
    job=queue.claim(w['engine'],owner,30)
    run_job(w['engine'],w['settings'],owner,job.id)
    result=w['school'].get('/api/v1/document-versions/'+version['id']+'/sources').json()
    assert result['document']['parse_state']=='failed'
    assert result['document']['error']=='corrupt_document'
    assert result['sections']==[]
    assert w['school'].get('/api/v1/document-versions/'+version['id']+'/original').content==b'%PDF-invalid-content'
