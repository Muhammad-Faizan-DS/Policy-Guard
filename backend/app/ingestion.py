"""Immutable source upload, authorized reads and recoverable ingestion jobs."""
import asyncio
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import threading
import time
from typing import Annotated,Literal
from uuid import UUID,uuid4,uuid5
from fastapi import APIRouter,Header,Query,Request
from fastapi.responses import FileResponse,StreamingResponse
from pydantic import Field
from sqlalchemy import select,func,or_
from sqlalchemy.orm import Session
from . import security as sec,queue
from .business_schemas import Input
from .db import write_transaction
from .models import Document,DocumentVersion,SourceChunk,SourceSection,Job,JobEvent,StageCheckpoint,User,Membership
from .schemas import JobView,EventView
from .parsing import PARSER_VERSION,Section
from .settings import ROOT

router=APIRouter(prefix='/api/v1')

@router.get('/source-limits')
def source_limits(request:Request):
    with sec.access(request):
        settings=request.app.state.settings
        return {'max_bytes':settings.source_max_bytes,'max_pages':settings.source_max_pages,'max_chars':settings.source_max_chars}


def source_access(session,user_id,version_id,*,write=False):
    version=session.get(DocumentVersion,version_id)
    document=session.get(Document,version.document_id) if version else None
    if not document:
        raise queue.QueueError('not_found',404)
    sec.contract_access(session,user_id,document.contract_id,write=write,active=True)
    if document.visibility=='private' or write:
        membership=sec.member(session,user_id,document.owner_organization_id)
        if write and membership.role=='viewer':
            raise queue.QueueError('reviewer_required',403)
    return document,version


def version_view(session,document,version):
    job=session.scalar(select(Job).where(Job.kind=='document.ingest',Job.contract_id==document.contract_id,
        Job.payload['document_version_id'].as_string()==version.id).order_by(Job.created_at.desc()).limit(1))
    return {'id':version.id,'document_id':document.id,'version':version.version,'filename':version.filename,
        'kind':document.kind,'owner_organization_id':document.owner_organization_id,'visibility':document.visibility,
        'cloud_allowed':document.cloud_allowed,'sha256':version.sha256,'byte_count':version.byte_count,
        'parse_state':version.parse_state,'index_state':version.index_state,'error':version.parse_error,
        'job_id':job.id if job else None,'job_state':job.state if job else None}


def stored_path(settings,version):
    root=(settings.data_dir/'sources').resolve()
    path=(settings.data_dir/version.original_path).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise queue.QueueError('source_file_unavailable',409)
    if hashlib.sha256(path.read_bytes()).hexdigest()!=version.sha256:
        raise queue.QueueError('source_integrity_failure',409)
    return path


@router.post('/contracts/{contract_id}/documents',status_code=202)
async def upload(contract_id:UUID,request:Request,
    idempotency_key:Annotated[str,Header(min_length=8,max_length=100,pattern=r'^[A-Za-z0-9_.:-]+$')],
    filename:str=Query(min_length=1,max_length=200),owner_organization_id:UUID=Query(),
    kind:Literal['policy','contract','evidence']=Query(),visibility:Literal['private','shared']='private',
    cloud_allowed:bool=False,document_id:UUID|None=None):
    contract_id,org_id=str(contract_id),str(owner_organization_id)
    def authorize(session,user):
        _,parties=sec.contract_access(session,user.id,contract_id,write=True,active=True)
        membership=sec.member(session,user.id,org_id)
        if membership.role=='viewer' or org_id not in {p.organization_id for p in parties}:
            raise queue.QueueError('source_owner_denied',403)
    with sec.access(request,write=True) as (session,user,_):
        authorize(session,user)
    extension=Path(filename).suffix.lower()
    if any(c in filename for c in ('/','\\')) or any(ord(c)<32 for c in filename) or extension not in {'.pdf','.docx','.txt'}:
        raise queue.QueueError('unsupported_or_invalid_filename',422)
    body=bytearray()
    async for block in request.stream():
        if len(body)+len(block)>request.app.state.settings.source_max_bytes:
            raise queue.QueueError('source_file_size_limit_exceeded',413)
        body.extend(block)
    if not body or (extension=='.pdf' and not body.startswith(b'%PDF-')) or (extension=='.docx' and not body.startswith(b'PK\x03\x04')):
        raise queue.QueueError('file_signature_mismatch',422)
    digest=hashlib.sha256(body).hexdigest()
    signature=sec.digest(json.dumps([digest,filename,org_id,kind,visibility,cloud_allowed,str(document_id)],sort_keys=True))
    created_path=None
    try:
        with sec.access(request,write=True) as (session,user,_):
            authorize(session,user)
            existing=session.scalar(select(Job).where(Job.scope_key=='contract:'+contract_id,Job.idempotency_key==idempotency_key))
            if existing:
                if existing.input_hash!=signature or existing.kind!='document.ingest':
                    raise queue.QueueError('idempotency_conflict',409)
                doc,version=source_access(session,user.id,existing.payload['document_version_id'],write=True)
                return version_view(session,doc,version)
            if document_id:
                doc=session.get(Document,str(document_id))
                if not doc or doc.contract_id!=contract_id or doc.owner_organization_id!=org_id:
                    raise queue.QueueError('not_found',404)
                if (doc.kind,doc.visibility,doc.cloud_allowed)!=(kind,visibility,cloud_allowed):
                    raise queue.QueueError('document_policy_is_immutable',409)
                duplicate=session.scalar(select(DocumentVersion).where(DocumentVersion.document_id==doc.id,DocumentVersion.sha256==digest))
                if duplicate:
                    return version_view(session,doc,duplicate)
            else:
                doc=Document(contract_id=contract_id,owner_organization_id=org_id,kind=kind,visibility=visibility,cloud_allowed=cloud_allowed)
                session.add(doc);session.flush()
            number=(session.scalar(select(func.max(DocumentVersion.version)).where(DocumentVersion.document_id==doc.id)) or 0)+1
            identifier=str(uuid4())
            relative=Path('sources')/doc.id/(identifier+extension)
            path=request.app.state.settings.data_dir/relative
            path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('xb') as handle:
                created_path=path
                handle.write(body)
            version=DocumentVersion(id=identifier,document_id=doc.id,version=number,filename=filename,sha256=digest,
                original_path=relative.as_posix(),media_type={'.pdf':'application/pdf','.docx':'application/vnd.openxmlformats-officedocument.wordprocessingml.document','.txt':'text/plain'}[extension],byte_count=len(body))
            session.add(version);session.flush()
            job=Job(contract_id=contract_id,owner_user_id=user.id,scope_key='contract:'+contract_id,kind='document.ingest',
                idempotency_key=idempotency_key,input_hash=signature,payload={'document_version_id':version.id})
            session.add(job);session.flush();queue.emit(session,job,'queued',{'stage':'parse'})
            return version_view(session,doc,version)
    except BaseException:
        if created_path:
            created_path.unlink(missing_ok=True)
        raise


@router.get('/contracts/{contract_id}/documents')
def list_documents(contract_id:UUID,request:Request):
    with sec.access(request) as (session,user,_):
        sec.contract_access(session,user.id,str(contract_id),active=True)
        own_orgs=select(Membership.organization_id).where(Membership.user_id==user.id,Membership.active.is_(True))
        rows=session.execute(select(Document,DocumentVersion).join(DocumentVersion).where(Document.contract_id==str(contract_id),
            or_(Document.visibility=='shared',Document.owner_organization_id.in_(own_orgs)))
            .order_by(Document.created_at,DocumentVersion.version.desc())).all()
        return [version_view(session,doc,version) for doc,version in rows]


@router.get('/document-versions/{version_id}/original')
def original(version_id:UUID,request:Request):
    with sec.access(request) as (session,user,_):
        _,version=source_access(session,user.id,str(version_id))
        path=stored_path(request.app.state.settings,version)
        return FileResponse(path,filename=version.filename,media_type='application/octet-stream')


@router.get('/document-versions/{version_id}/sources')
def document_sources(version_id:UUID,request:Request):
    with sec.access(request) as (session,user,_):
        doc,version=source_access(session,user.id,str(version_id))
        return {'document':version_view(session,doc,version),'sections':[{'id':s.id,'ordinal':s.ordinal,'location':s.location,
            'text':s.text,'inventory_state':s.inventory_state} for s in session.scalars(select(SourceSection).where(SourceSection.document_version_id==version.id).order_by(SourceSection.ordinal))],
            'chunks':[{'id':c.id,'location':c.location,'text':c.text} for c in session.scalars(select(SourceChunk).where(SourceChunk.document_version_id==version.id).order_by(SourceChunk.ordinal))]}


@router.get('/sources/{source_id}')
def source(source_id:UUID,request:Request):
    with sec.access(request) as (session,user,_):
        chunk=session.get(SourceChunk,str(source_id))
        if not chunk:
            raise queue.QueueError('not_found',404)
        _,version=source_access(session,user.id,chunk.document_version_id)
        return {'id':chunk.id,'document_version_id':version.id,'filename':version.filename,'location':chunk.location,'text':chunk.text}


class ReindexInput(Input):
    request_id:UUID


@router.post('/document-versions/{version_id}/reindex',status_code=202)
def reindex(version_id:UUID,data:ReindexInput,request:Request):
    with sec.access(request,write=True) as (session,user,_):
        doc,version=source_access(session,user.id,str(version_id),write=True)
        key='reindex:'+str(data.request_id)
        previous=session.scalar(select(Job).where(Job.scope_key=='contract:'+doc.contract_id,Job.idempotency_key==key))
        if previous:
            if previous.kind!='document.ingest' or previous.payload.get('document_version_id')!=version.id:
                raise queue.QueueError('idempotency_conflict',409)
            return JobView.model_validate(previous)
        pending=session.scalar(select(Job.id).where(Job.kind=='document.ingest',Job.contract_id==doc.contract_id,
            Job.payload['document_version_id'].as_string()==version.id,Job.state.in_(['queued','running'])))
        if pending:
            raise queue.QueueError('source_job_already_pending',409)
        if version.parser_version and version.parser_version!=PARSER_VERSION:
            raise queue.QueueError('parser_changed_upload_as_new_document',409)
        stored_path(request.app.state.settings,version)
        job=Job(contract_id=doc.contract_id,owner_user_id=user.id,scope_key='contract:'+doc.contract_id,
            kind='document.ingest',idempotency_key=key,input_hash=sec.digest(version.id+PARSER_VERSION),
            payload={'document_version_id':version.id})
        session.add(job);session.flush()
        # Reuse the complete, immutable parsing inventory. Index writes are
        # idempotent, including when an earlier worker died after a Chroma write.
        if version.parser_version==PARSER_VERSION and session.scalar(select(SourceSection.id).where(
                SourceSection.document_version_id==version.id).limit(1)):
            job.progress=1
            session.add(StageCheckpoint(job_id=job.id,stage='parse',state={'parser_version':PARSER_VERSION,'reused':True}))
        version.index_state,version.parse_error='pending',None
        queue.emit(session,job,'queued',{'stage':'reindex'})
        return JobView.model_validate(job)


def authorized_job(session,user,job_id,*,write=False):
    job=session.get(Job,job_id)
    if not job:
        raise queue.QueueError('not_found',404)
    if job.kind=='document.ingest':
        source_access(session,user.id,job.payload['document_version_id'],write=write)
    elif job.kind=='source.search':
        from .retrieval_jobs import authorize
        authorize(session,user.id,job)
    elif job.kind=='chat.answer':
        from .chat import authorize
        authorize(session,user.id,job)
    elif job.kind in {'audit.run','revision.draft'}:
        from .audits import authorize_job
        authorize_job(session,user,job,write=write)
    else:
        raise queue.QueueError('not_found',404)
    return job


@router.get('/jobs/{job_id}',response_model=JobView)
def job_status(job_id:UUID,request:Request):
    with sec.access(request) as (session,user,_):
        job=authorized_job(session,user,str(job_id))
        if job.kind=='source.search':
            from .retrieval_jobs import view
            return view(session,user.id,job)
        return JobView.model_validate(job)


@router.post('/jobs/{job_id}/cancel',response_model=JobView)
def cancel(job_id:UUID,request:Request):
    with sec.access(request,write=True) as (session,user,_):
        job=authorized_job(session,user,str(job_id),write=True)
        if job.state not in queue.TERMINAL:
            job.cancel_requested=True
            if job.state!='running':
                job.state='cancelled'
                queue.audit_terminal(session,job,'cancelled','cancelled')
            queue.emit(session,job,'cancellation_requested')
        return JobView.model_validate(job)


@router.post('/jobs/{job_id}/resume',response_model=JobView)
def resume(job_id:UUID,request:Request):
    with sec.access(request,write=True) as (session,user,_):
        job=authorized_job(session,user,str(job_id),write=True)
        if job.state not in {'failed','cancelled'}:
            raise queue.QueueError('job_not_resumable',409)
        job.owner_user_id=user.id
        job.state,job.cancel_requested,job.attempts,job.last_error='queued',False,0,None
        job.next_attempt_at=0
        if job.kind=='chat.answer':
            job.payload={**job.payload,'retry_epoch':job.payload.get('retry_epoch',0)+1}
        if job.kind=='revision.draft':
            from .models import RevisionDraft,ContractVersion
            from .reviews import latest_version
            revision=session.get(RevisionDraft,job.payload['revision_id'])
            version=session.get(ContractVersion,revision.base_version_id)
            latest_version(session,version)
            if revision.proposed_version_id or version.state not in {'review_required','revision_pending'}:
                raise queue.QueueError('revision_not_resumable',409)
            job.payload={**job.payload,'retry_epoch':job.payload.get('retry_epoch',0)+1}
            revision.state='queued';version.state='revision_pending'
        if job.kind=='audit.run':
            from .models import ExtractionSection,CoverageRow,AuditRun,ContractVersion
            audit=session.get(AuditRun,job.payload['audit_run_id'])
            latest=session.scalar(select(AuditRun.id).where(AuditRun.contract_version_id==audit.contract_version_id).order_by(AuditRun.created_at.desc()).limit(1))
            if latest!=audit.id:
                raise queue.QueueError('historical_audit_read_only',409)
            job.payload={**job.payload,'retry_epoch':job.payload.get('retry_epoch',0)+1}
            for row in session.scalars(select(ExtractionSection).where(ExtractionSection.audit_run_id==audit.id,ExtractionSection.state=='failed')):
                row.state='not_processed'
            for row in session.scalars(select(CoverageRow).where(CoverageRow.audit_run_id==audit.id,CoverageRow.processing_state=='failed')):
                row.processing_state='not_checked'
            audit.state='queued'
            session.get(ContractVersion,audit.contract_version_id).state='audit_queued'
        queue.emit(session,job,'resumed',{'completed_steps':job.progress})
        return JobView.model_validate(job)


@router.get('/jobs/{job_id}/events')
async def events(job_id:UUID,request:Request,after:int=Query(default=0,ge=0),last_event_id:Annotated[int|None,Header(ge=0)]=None):
    def batch(cursor):
        with sec.access(request) as (session,user,_):
            job=authorized_job(session,user,str(job_id))
            terminal=job.state in queue.TERMINAL
            rows=[EventView.model_validate(e) for e in session.scalars(select(JobEvent).where(JobEvent.job_id==job.id,JobEvent.id>cursor).order_by(JobEvent.id).limit(100))]
            return terminal,rows
    await asyncio.to_thread(batch,max(after,last_event_id or 0))
    async def stream():
        cursor=max(after,last_event_id or 0)
        while not await request.is_disconnected():
            try:
                terminal,rows=await asyncio.to_thread(batch,cursor)
            except queue.QueueError:
                yield 'event: access_revoked\ndata: {}\n\n'
                return
            for row in rows:
                cursor=row.id
                yield f'id: {row.id}\nevent: job\ndata: {json.dumps(row.model_dump())}\n\n'
            if terminal and len(rows)<100:
                return
            if not rows:
                yield ': heartbeat\n\n'
            await asyncio.sleep(1)
    return StreamingResponse(stream(),media_type='text/event-stream',headers={'Cache-Control':'no-store','X-Accel-Buffering':'no'})


class SearchInput(Input):
    query:str=Field(min_length=1,max_length=1000)
    document_version_ids:list[UUID]=Field(min_length=1,max_length=100)
    request_id:UUID=Field(default_factory=uuid4)


@router.post('/contracts/{contract_id}/search',status_code=202,response_model=JobView)
def search(contract_id:UUID,data:SearchInput,request:Request):
    from .retrieval_jobs import submit
    with sec.access(request,write=True) as (session,user,_):
        return submit(session,user.id,str(contract_id),data)


def fenced(session,owner,job_id):
    job=session.get(Job,job_id)
    now=time.time()
    if not queue._worker_owned(session,owner,now) or not job or job.state!='running' or job.lease_owner!=owner or job.lease_expires_at<=now:
        raise queue.QueueError('stale_lease')
    return job


def run_job(engine,settings,owner,job_id):
    """Three durable steps. Remote/model inference is not involved in ingestion."""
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
        doc,version=source_access(session,user.id,job.payload['document_version_id'],write=True)
        return job,doc,version
    try:
        with write_transaction(engine) as session:
            job,doc,version=load(session)
            path=stored_path(settings,version)
            needs_parse=job.progress<1
        if needs_parse:
            process=subprocess.run([sys.executable,'-m','backend.app.parse_job',str(path),
                '--max-bytes',str(settings.source_max_bytes),'--max-pages',str(settings.source_max_pages),
                '--max-chars',str(settings.source_max_chars)],cwd=ROOT,
                capture_output=True,timeout=45,creationflags=0x08000000 if sys.platform=='win32' else 0)
            parsed=json.loads(process.stdout.decode('utf-8'))
            if parsed.get('error'):
                raise queue.QueueError(parsed['error'])
            if process.returncode:
                raise queue.QueueError('parser_failed')
            with write_transaction(engine) as session:
                job,doc,version=load(session)
                for ordinal,section in enumerate(parsed['sections']):
                    identifier=str(uuid5(UUID(version.id),'section:'+str(ordinal)))
                    if not session.get(SourceSection,identifier):
                        session.add(SourceSection(id=identifier,document_version_id=version.id,ordinal=ordinal,
                            location=section['location'],text=section['text']))
                version.parse_state,version.parser_version,version.parse_error='parsed',PARSER_VERSION,None
                job.progress=1
                session.add(StageCheckpoint(job_id=job.id,stage='parse',state={'sections':len(parsed['sections']),'parser_version':PARSER_VERSION}))
                queue.emit(session,job,'parsed',{'sections':len(parsed['sections'])})
        from .local_retrieval import LocalMiniLM,LocalIndex,chunks
        encoder=LocalMiniLM()
        with write_transaction(engine) as session:
            job,doc,version=load(session)
            sections=[Section(row.location,row.text) for row in session.scalars(select(SourceSection).where(SourceSection.document_version_id==version.id).order_by(SourceSection.ordinal))]
            version_id,contract_id=version.id,doc.contract_id
        items=chunks(version_id,sections,encoder)
        with write_transaction(engine) as session:
            job,doc,version=load(session)
            for item in items:
                if not session.get(SourceChunk,item.id):
                    session.add(SourceChunk(id=item.id,document_version_id=version.id,ordinal=item.ordinal,
                        location=item.location,text=item.text,text_hash=item.text_hash))
            version.index_state='indexing'
            if job.progress<2:
                job.progress=2
                session.add(StageCheckpoint(job_id=job.id,stage='chunk',state={'chunks':len(items)}))
                queue.emit(session,job,'chunked',{'chunks':len(items)})
        LocalIndex(settings.data_dir/'chroma',encoder).upsert(contract_id,items)
        with write_transaction(engine) as session:
            job,doc,version=load(session)
            version.parse_state,version.index_state,version.parse_error='ready','ready',None
            if job.payload.get('reaudit_contract_version_id'):
                from .audits import bundle,enqueue_audit
                session.flush()
                revised,documents=bundle(session,job.owner_user_id,job.payload['reaudit_contract_version_id'],write=True,settings=settings)
                enqueue_audit(session,job.owner_user_id,revised,documents,'revision-reaudit:'+revised.id)
            job.progress,job.state,job.result=3,'completed',{'document_version_id':version.id,'sections':len(sections),'chunks':len(items)}
            session.add(StageCheckpoint(job_id=job.id,stage='index',state={'embedding_fingerprint':encoder.fingerprint}))
            job.lease_owner,job.lease_expires_at=None,None
            queue.emit(session,job,'completed',job.result)
    except Exception as error:
        code=getattr(error,'code','ingestion_failed')
        if isinstance(error,subprocess.TimeoutExpired):
            code='parser_timeout'
        with write_transaction(engine) as session:
            try:
                job=fenced(session,owner,job_id)
            except queue.QueueError:
                return
            job.state='cancelled' if job.cancel_requested or code=='cancelled' else 'failed'
            job.last_error=code
            job.lease_owner,job.lease_expires_at=None,None
            version=session.get(DocumentVersion,job.payload['document_version_id'])
            version.parse_error=code
            if job.progress<1:
                version.parse_state='ocr_needed' if code=='ocr_needed' else job.state
            else:
                version.index_state=job.state
            queue.emit(session,job,job.state,{'reason':code})
    finally:
        done.set();thread.join(timeout=2)
