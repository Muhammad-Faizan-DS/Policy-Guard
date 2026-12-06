"""Decision-bound model drafts and explicit adoption into a new source/version."""
import difflib
import hashlib
import json
import threading
import time
from uuid import UUID,uuid4
from fastapi import APIRouter,Request
from pydantic import Field
from sqlalchemy import select
from . import security as sec,queue
from .audits import bundle,version_view
from .reviews import latest_version,acting_party,review_items,readiness,canonical_contract,ExpectedVersion
from .business_schemas import Input
from .db import write_transaction
from .models import (Decision,RevisionDraft,ContractVersion,Document,DocumentVersion,VersionSource,
    Finding,PolicyRequirement,CoverageRow,SourceChunk,Job,ModelRun,StageCheckpoint)
from .model_router import ModelRouter
from .model_adapters import ProviderError
from .audit_output import RevisionOutput
from .schemas import JobView

router=APIRouter(prefix='/api/v1')


class RevisionInput(ExpectedVersion):
    request_id:UUID
    decision_ids:list[UUID]=Field(min_length=1,max_length=8)


@router.post('/versions/{version_id}/revisions',status_code=202,response_model=JobView)
def request_revision(version_id:UUID,data:RevisionInput,request:Request):
    with sec.access(request,write=True) as (session,user,_):
        version,documents=bundle(session,user.id,str(version_id),write=True,settings=request.app.state.settings)
        latest_version(session,version)
        if version.content_hash!=data.expected_content_hash: raise queue.QueueError('version_hash_changed',409)
        ids=sorted({str(d) for d in data.decision_ids})
        if len(ids)!=len(data.decision_ids): raise queue.QueueError('duplicate_decisions',422)
        key='revision:'+str(data.request_id)
        prior=session.scalar(select(Job).where(Job.scope_key=='contract:'+version.contract_id,Job.idempotency_key==key))
        if prior:
            if prior.kind!='revision.draft' or prior.payload.get('decision_ids')!=ids or prior.payload.get('contract_version_id')!=version.id:
                raise queue.QueueError('idempotency_conflict',409)
            return JobView.model_validate(prior)
        if version.state!='review_required': raise queue.QueueError('review_required_before_revision',409)
        _,items=review_items(session,version)
        current={i['finding_id'] for i in items if not i['carried']}
        for identifier in ids:
            decision=session.get(Decision,identifier)
            if not decision or decision.contract_version_id!=version.id or decision.finding_id not in current or decision.action!='revise':
                raise queue.QueueError('recorded_revision_decision_required',409)
            newest=session.scalar(select(Decision.id).where(Decision.contract_version_id==version.id,
                Decision.finding_id==decision.finding_id,Decision.party_id==decision.party_id).order_by(Decision.created_at.desc(),Decision.id.desc()).limit(1))
            if newest!=decision.id: raise queue.QueueError('decision_superseded',409)
        _,text=canonical_contract(session,documents)
        job=Job(contract_id=version.contract_id,owner_user_id=user.id,scope_key='contract:'+version.contract_id,
            kind='revision.draft',idempotency_key=key,input_hash=sec.digest(json.dumps([version.content_hash,ids])),
            payload={'contract_version_id':version.id,'decision_ids':ids})
        session.add(job);session.flush()
        revision=RevisionDraft(base_version_id=version.id,job_id=job.id,decision_ids=ids,diff='',before_text=text)
        session.add(revision);session.flush();job.payload={**job.payload,'revision_id':revision.id}
        version.state='revision_pending';queue.emit(session,job,'queued',{'stage':'decision_based_draft','revision_id':revision.id})
        return JobView.model_validate(job)


def apply_edits(text,edits):
    positions=[]
    for edit in edits:
        if text.count(edit.before)!=1: raise queue.QueueError('revision_span_is_ambiguous',409)
        start=text.index(edit.before);positions.append((start,start+len(edit.before),edit.after))
    positions.sort()
    if any(a[1]>b[0] for a,b in zip(positions,positions[1:])): raise queue.QueueError('revision_edits_overlap',409)
    for start,end,after in reversed(positions): text=text[:start]+after+text[end:]
    return text


def revision_diff(before,proposed):
    return '\n'.join(difflib.unified_diff(before.splitlines(),proposed.splitlines(),fromfile='selected-version',tofile='proposed-version',lineterm=''))


def run_job(engine,settings,owner,job_id,adapters=None):
    router=ModelRouter(engine,settings,owner,job_id,adapters)
    stop=threading.Event()
    def heartbeat():
        while not stop.wait(max(.5,settings.lease_seconds/3)):
            if not queue.heartbeat(engine,owner,job_id,settings.lease_seconds): return
    thread=threading.Thread(target=heartbeat,daemon=True);thread.start()
    def load(session):
        job,documents,_=router.access(session)
        revision=session.get(RevisionDraft,job.payload['revision_id'])
        version=session.get(ContractVersion,revision.base_version_id)
        latest_version(session,version)
        return job,revision,version,documents
    try:
        with write_transaction(engine) as session:
            job,revision,version,documents=load(session)
            revision.state='generating'
            ids=list(revision.decision_ids);before=revision.before_text
        edits=[];runs=[]
        for identifier in ids:
            with write_transaction(engine) as session:
                job,revision,version,documents=load(session)
                decision=session.get(Decision,identifier)
                finding=session.get(Finding,decision.finding_id)
                requirement=session.get(PolicyRequirement,session.get(CoverageRow,finding.coverage_row_id).requirement_id)
                contracts={s.id for d,s in documents if d.kind=='contract'}
                evidence=[session.get(SourceChunk,s) for s in finding.source_ids]
                evidence=[s for s in evidence if s and s.document_version_id in contracts]
                if not evidence and finding.classification=='missing':
                    # A missing clause can be proposed at an existing anchor;
                    # the exact replacement and placement remain human-reviewed.
                    anchor=session.scalar(select(SourceChunk).where(SourceChunk.document_version_id.in_(contracts)).order_by(SourceChunk.ordinal).limit(1))
                    evidence=[anchor] if anchor else []
                if not evidence: raise queue.QueueError('revision_requires_contract_clause_evidence',409)
                sources={'D1':{'kind':'decision','text':decision.rationale},'P1':{'kind':'policy','text':requirement.text}}
                sources.update({'C'+str(i):{'kind':'contract','text':c.text} for i,c in enumerate(evidence,1)})
            answer,run=router.call('repair_writer','revision:'+identifier,RevisionOutput,sources)
            edits.extend(answer.edits);runs.append(run)
        proposed=apply_edits(before,edits)
        if len(proposed)>settings.source_max_chars: raise queue.QueueError('revised_document_too_large',409)
        diff=revision_diff(before,proposed)
        if not diff: raise queue.QueueError('revision_has_no_visible_text_change',409)
        with write_transaction(engine) as session:
            job,revision,version,_=load(session)
            revision.proposed_text,revision.diff,revision.model_run_ids,revision.state=proposed,diff,runs,'proposed'
            version.state='review_required';job.state='waiting_review';job.progress=len(ids)
            job.result={'revision_id':revision.id,'approval':'human_adoption_required','model_run_ids':runs}
            session.add(StageCheckpoint(job_id=job.id,stage='revision_proposed',state=job.result))
            job.lease_owner,job.lease_expires_at=None,None;queue.emit(session,job,'revision_proposed',job.result)
    except queue.StageYield:
        queue.yield_stage(engine,owner,job_id)
    except Exception as error:
        from .ingestion import fenced
        with write_transaction(engine) as session:
            try: job=fenced(session,owner,job_id)
            except queue.QueueError: return
            waiting=isinstance(error,ProviderError) and error.retry_after>0
            code=getattr(error,'code','revision_failed')
            job.state='cancelled' if job.cancel_requested else 'waiting_quota' if waiting else 'failed'
            job.last_error=code;job.next_attempt_at=time.time()+error.retry_after if waiting else 0
            revision=session.get(RevisionDraft,job.payload['revision_id']);revision.state=job.state
            if not waiting: session.get(ContractVersion,revision.base_version_id).state='review_required'
            for run in session.scalars(select(ModelRun).where(ModelRun.job_id==job.id,ModelRun.finished_at.is_(None))): run.finished_at,run.error_code=time.time(),code
            job.lease_owner,job.lease_expires_at=None,None;queue.emit(session,job,job.state,{'reason':code})
    finally:
        stop.set();thread.join(timeout=2)


class AdoptInput(ExpectedVersion):
    party_id:UUID


@router.post('/revisions/{revision_id}/adopt',status_code=201)
def adopt(revision_id:UUID,data:AdoptInput,request:Request):
    path=None
    try:
        with sec.access(request,write=True) as (session,user,_):
            revision=session.get(RevisionDraft,str(revision_id))
            if not revision: raise queue.QueueError('not_found',404)
            version,documents=bundle(session,user.id,revision.base_version_id,write=True,settings=request.app.state.settings)
            party=acting_party(session,user.id,version.contract_id,str(data.party_id))
            if version.content_hash!=data.expected_content_hash: raise queue.QueueError('version_hash_changed',409)
            if revision.proposed_version_id:
                return version_view(session,session.get(ContractVersion,revision.proposed_version_id))
            latest_version(session,version)
            if revision.state!='proposed' or version.state!='review_required': raise queue.QueueError('reviewed_revision_required',409)
            original,text=canonical_contract(session,documents)
            if text!=revision.before_text: raise queue.QueueError('revision_base_changed',409)
            body=revision.proposed_text.encode('utf-8')
            if not body or len(body)>request.app.state.settings.source_max_bytes: raise queue.QueueError('revised_document_too_large',409)
            source_doc=next(d for d,s in documents if s.id==original.id)
            doc=Document(contract_id=version.contract_id,owner_organization_id=party.organization_id,kind='contract',visibility='shared',cloud_allowed=source_doc.cloud_allowed)
            session.add(doc);session.flush()
            identifier=str(uuid4());relative='sources/'+doc.id+'/'+identifier+'.txt'
            path=request.app.state.settings.data_dir/relative
            path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('xb') as output: output.write(body)
            source=DocumentVersion(id=identifier,document_id=doc.id,version=1,sha256=hashlib.sha256(body).hexdigest(),original_path=relative,
                media_type='text/plain',byte_count=len(body),filename='revision-'+str(version.version+1)+'.txt')
            session.add(source);session.flush()
            unresolved=[i['finding_id'] for i in readiness(session,version)['items'] if not i['resolved']]
            child=ContractVersion(contract_id=version.contract_id,version=version.version+1,content_hash=source.sha256,
                relative_path=relative,parent_version_id=version.id,carried_finding_ids=list(dict.fromkeys(unresolved)))
            session.add(child);session.flush()
            for d,s in documents:
                session.add(VersionSource(contract_version_id=child.id,document_version_id=source.id if d.kind=='contract' else s.id))
            job=Job(contract_id=version.contract_id,owner_user_id=user.id,scope_key='contract:'+version.contract_id,kind='document.ingest',
                idempotency_key='revision-ingest:'+revision.id,input_hash=source.sha256,
                payload={'document_version_id':source.id,'reaudit_contract_version_id':child.id})
            session.add(job);session.flush();queue.emit(session,job,'queued',{'stage':'index_revision_then_full_reaudit'})
            revision.proposed_version_id,revision.accepted_by,revision.state=child.id,user.id,'accepted'
            return {**version_view(session,child),'ingestion_job_id':job.id,'reaudit':'queued_after_indexing'}
    except BaseException:
        # Only the newly allocated revision file may be removed after a failed
        # transaction. Never touch the original source or a prior adopted draft.
        if path is not None and path.exists(): path.unlink()
        raise
