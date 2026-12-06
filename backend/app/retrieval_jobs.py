"""The single worker owns every embedded Chroma operation, including queries."""
import json
import threading
from sqlalchemy import select
from . import queue,security as sec
from .db import write_transaction
from .models import Job,SourceChunk,User
from .schemas import JobView


def scope(session,user_id,contract_id,version_ids):
    from .ingestion import source_access
    from .local_retrieval import SourceScope
    sec.contract_access(session,user_id,contract_id,active=True)
    versions=set()
    for identifier in version_ids:
        doc,version=source_access(session,user_id,str(identifier))
        if doc.contract_id!=contract_id:
            raise queue.QueueError('not_found',404)
        if version.index_state!='ready':
            raise queue.QueueError('source_index_not_ready',409)
        versions.add(version.id)
    ids=frozenset(session.scalars(select(SourceChunk.id).where(SourceChunk.document_version_id.in_(versions))))
    return SourceScope(contract_id,frozenset(versions),ids)


def authorize(session,user_id,job):
    if job.owner_user_id!=user_id:
        raise queue.QueueError('not_found',404)
    return scope(session,user_id,job.contract_id,job.payload['document_version_ids'])


def view(session,user_id,job):
    allowed=authorize(session,user_id,job)
    result=JobView.model_validate(job)
    if job.state=='completed':
        from .ingestion import source_access
        rows=[]
        for identifier in (job.result or {}).get('source_ids',[]):
            if identifier not in allowed.chunk_ids:
                raise queue.QueueError('source_scope_changed',409)
            chunk=session.get(SourceChunk,identifier)
            _,version=source_access(session,user_id,chunk.document_version_id)
            rows.append({'id':chunk.id,'document_version_id':version.id,'filename':version.filename,
                'location':chunk.location,'text':chunk.text})
        result.result={'sources':rows,'scope':'Selected immutable source versions; retrieval is not a full audit.'}
    return result


def submit(session,user_id,contract_id,data):
    allowed=scope(session,user_id,contract_id,data.document_version_ids)
    payload={'query':data.query,'document_version_ids':sorted(allowed.document_version_ids)}
    digest=sec.digest(json.dumps(payload,sort_keys=True))
    scope_key='search:'+user_id+':'+contract_id
    previous=session.scalar(select(Job).where(Job.scope_key==scope_key,Job.idempotency_key==str(data.request_id)))
    if previous:
        if previous.input_hash!=digest:
            raise queue.QueueError('idempotency_conflict',409)
        return view(session,user_id,previous)
    job=Job(contract_id=contract_id,owner_user_id=user_id,scope_key=scope_key,kind='source.search',priority=5,
        idempotency_key=str(data.request_id),input_hash=digest,payload=payload)
    session.add(job);session.flush()
    queue.emit(session,job,'queued',{'stage':'local_search'})
    return JobView.model_validate(job)


def run_job(engine,settings,owner,job_id):
    from .ingestion import fenced
    from .local_retrieval import LocalMiniLM,LocalIndex
    done=threading.Event()
    def heartbeat():
        while not done.wait(max(0.5,settings.lease_seconds/3)):
            if not queue.heartbeat(engine,owner,job_id,settings.lease_seconds):
                return
    thread=threading.Thread(target=heartbeat,daemon=True);thread.start()
    def load(session):
        job=fenced(session,owner,job_id)
        if job.cancel_requested:
            raise queue.QueueError('cancelled')
        user=session.get(User,job.owner_user_id)
        if not user or not user.active:
            raise queue.QueueError('access_revoked')
        return job,authorize(session,user.id,job)
    try:
        with write_transaction(engine) as session:
            job,allowed=load(session)
            query=job.payload['query']
        found=LocalIndex(settings.data_dir/'chroma',LocalMiniLM()).search(query,allowed)
        with write_transaction(engine) as session:
            job,current=load(session)
            if current!=allowed:
                raise queue.QueueError('source_scope_changed')
            job.state,job.progress,job.result='completed',1,{'source_ids':found}
            job.lease_owner,job.lease_expires_at=None,None
            queue.emit(session,job,'completed',{'source_count':len(found)})
    except Exception as error:
        with write_transaction(engine) as session:
            try:
                job=fenced(session,owner,job_id)
            except queue.QueueError:
                return
            job.state='cancelled' if job.cancel_requested else 'failed'
            job.last_error=getattr(error,'code','local_search_failed')
            job.lease_owner,job.lease_expires_at=None,None
            queue.emit(session,job,job.state,{'reason':job.last_error})
    finally:
        done.set();thread.join(timeout=2)
