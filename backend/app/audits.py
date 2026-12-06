"""Authorized immutable version bundles and shared audit records."""
import json
from uuid import UUID,uuid4
from fastapi import APIRouter,Request
from pydantic import Field
from sqlalchemy import select,func
from . import security as sec,queue
from .business_schemas import Input
from .models import (ContractVersion,VersionSource,AuditRun,Job,SourceSection,SourceChunk,
    ExtractionSection,PolicyRequirement,CoverageRow,Finding,CriticCheck,ModelRun,User)
from .schemas import JobView

router=APIRouter(prefix='/api/v1')


def bundle(session,user_id,version_id,*,write=False,settings=None):
    from .ingestion import source_access,stored_path
    version=session.get(ContractVersion,version_id)
    if not version:
        raise queue.QueueError('not_found',404)
    sec.contract_access(session,user_id,version.contract_id,write=write,active=True)
    documents=[]
    for link in session.scalars(select(VersionSource).where(VersionSource.contract_version_id==version.id)):
        doc,source=source_access(session,user_id,link.document_version_id)
        if doc.contract_id!=version.contract_id or doc.visibility!='shared':
            raise queue.QueueError('shared_audit_requires_shared_sources',409)
        if source.index_state!='ready':
            raise queue.QueueError('source_index_not_ready',409)
        if settings:
            stored_path(settings,source)
        documents.append((doc,source))
    if not documents:
        raise queue.QueueError('version_has_no_source_bundle',409)
    return version,documents


def authorize_job(session,user,job,*,write=False,settings=None):
    return bundle(session,user.id,job.payload['contract_version_id'],write=write,settings=settings)


def version_view(session,version):
    return {'id':version.id,'version':version.version,'state':version.state,'content_hash':version.content_hash,
        'parent_version_id':version.parent_version_id,
        'document_version_ids':list(session.scalars(select(VersionSource.document_version_id).where(VersionSource.contract_version_id==version.id)))}


class VersionInput(Input):
    request_id:UUID
    expected_latest:int=Field(ge=0)
    document_version_ids:list[UUID]=Field(min_length=2,max_length=50)


@router.get('/contracts/{contract_id}/versions')
def versions(contract_id:UUID,request:Request):
    with sec.access(request) as (session,user,_):
        sec.contract_access(session,user.id,str(contract_id),active=True)
        return [version_view(session,v) for v in session.scalars(select(ContractVersion).where(
            ContractVersion.contract_id==str(contract_id)).order_by(ContractVersion.version.desc()))]


@router.post('/contracts/{contract_id}/versions',status_code=201)
def create_version(contract_id:UUID,data:VersionInput,request:Request):
    from .ingestion import source_access,stored_path
    with sec.access(request,write=True) as (session,user,_):
        sec.contract_access(session,user.id,str(contract_id),write=True,active=True)
        source_ids={str(x) for x in data.document_version_ids}
        if len(source_ids)!=len(data.document_version_ids):
            raise queue.QueueError('duplicate_sources',422)
        existing=session.get(ContractVersion,str(data.request_id))
        if existing:
            if existing.contract_id!=str(contract_id) or set(version_view(session,existing)['document_version_ids'])!=source_ids:
                raise queue.QueueError('idempotency_conflict',409)
            return version_view(session,existing)
        latest=session.scalar(select(func.max(ContractVersion.version)).where(ContractVersion.contract_id==str(contract_id))) or 0
        if latest!=data.expected_latest:
            raise queue.QueueError('version_changed_refresh_required',409)
        documents=[]
        for identifier in sorted(source_ids):
            doc,source=source_access(session,user.id,identifier)
            if doc.contract_id!=str(contract_id):
                raise queue.QueueError('not_found',404)
            if doc.visibility!='shared':
                raise queue.QueueError('shared_audit_requires_shared_sources',409)
            if source.index_state!='ready':
                raise queue.QueueError('source_index_not_ready',409)
            stored_path(request.app.state.settings,source)
            documents.append((doc,source))
        drafts=[s for d,s in documents if d.kind=='contract']
        if len(drafts)!=1 or not any(d.kind=='policy' for d,s in documents):
            raise queue.QueueError('select_one_contract_and_at_least_one_policy',422)
        if len({d.id for d,s in documents})!=len(documents):
            raise queue.QueueError('select_one_version_per_document',422)
        parent=session.scalar(select(ContractVersion).where(ContractVersion.contract_id==str(contract_id),ContractVersion.version==latest)) if latest else None
        from .reviews import readiness
        carried=[i['finding_id'] for i in readiness(session,parent)['items'] if not i['resolved']] if parent else []
        version=ContractVersion(id=str(data.request_id),contract_id=str(contract_id),version=latest+1,
            content_hash=drafts[0].sha256,relative_path=drafts[0].original_path,parent_version_id=parent.id if parent else None,
            carried_finding_ids=list(dict.fromkeys(carried)))
        session.add(version);session.flush()
        for identifier in sorted(source_ids):
            session.add(VersionSource(contract_version_id=version.id,document_version_id=identifier))
        session.flush()
        return version_view(session,version)


class AuditInput(Input):
    contract_version_id:UUID
    request_id:UUID


def enqueue_audit(session,user_id,version,documents,key):
    previous=session.scalar(select(Job).where(Job.scope_key=='contract:'+version.contract_id,Job.idempotency_key==key))
    if previous:
        if previous.kind!='audit.run' or previous.payload['contract_version_id']!=version.id:
            raise queue.QueueError('idempotency_conflict',409)
        return previous
    if version.state not in {'draft','review_required'}: raise queue.QueueError('version_not_available_for_audit',409)
    hashes={s.id:s.sha256 for d,s in documents}
    job=Job(contract_id=version.contract_id,owner_user_id=user_id,scope_key='contract:'+version.contract_id,
        kind='audit.run',idempotency_key=key,input_hash=sec.digest(json.dumps(hashes,sort_keys=True)),payload={'contract_version_id':version.id})
    session.add(job);session.flush()
    audit=AuditRun(contract_version_id=version.id,job_id=job.id,state='queued',source_hashes=hashes)
    session.add(audit);session.flush();job.payload={**job.payload,'audit_run_id':audit.id}
    for section in session.scalars(select(SourceSection).where(SourceSection.document_version_id.in_(hashes))):
        session.add(ExtractionSection(audit_run_id=audit.id,source_section_id=section.id))
    version.state='audit_queued';queue.emit(session,job,'queued',{'stage':'inventory','audit_run_id':audit.id})
    return job


@router.post('/contracts/{contract_id}/audits',status_code=202,response_model=JobView)
def start(contract_id:UUID,data:AuditInput,request:Request):
    with sec.access(request,write=True) as (session,user,_):
        version,documents=bundle(session,user.id,str(data.contract_version_id),write=True,settings=request.app.state.settings)
        if version.contract_id!=str(contract_id):
            raise queue.QueueError('not_found',404)
        return JobView.model_validate(enqueue_audit(session,user.id,version,documents,'audit:'+str(data.request_id)))


@router.get('/contracts/{contract_id}/audits')
def list_audits(contract_id:UUID,request:Request):
    with sec.access(request) as (session,user,_):
        sec.contract_access(session,user.id,str(contract_id),active=True)
        return [{'id':a.id,'contract_version_id':a.contract_version_id,'job_id':a.job_id,'state':a.state} for a in
            session.scalars(select(AuditRun).join(ContractVersion).where(ContractVersion.contract_id==str(contract_id)).order_by(AuditRun.created_at.desc()))]


@router.get('/audits/{audit_id}')
def detail(audit_id:UUID,request:Request):
    with sec.access(request) as (session,user,_):
        audit=session.get(AuditRun,str(audit_id))
        if not audit:
            raise queue.QueueError('not_found',404)
        version,documents=bundle(session,user.id,audit.contract_version_id)
        inventory=[]
        for row,section in session.execute(select(ExtractionSection,SourceSection).join(SourceSection).where(ExtractionSection.audit_run_id==audit.id)):
            inventory.append({'id':row.id,'source_section_id':section.id,'document_version_id':section.document_version_id,
                'location':section.location,'state':row.state,'reason':row.reason})
        coverage=[]
        for row,requirement in session.execute(select(CoverageRow,PolicyRequirement).join(PolicyRequirement).where(CoverageRow.audit_run_id==audit.id)):
            finding=session.scalar(select(Finding).where(Finding.coverage_row_id==row.id))
            critics=list(session.scalars(select(CriticCheck).where(CriticCheck.finding_id==finding.id))) if finding else []
            coverage.append({'id':row.id,'requirement':requirement.text,'source_id':requirement.source_chunk_id,
                'state':row.processing_state,'searched_scope':row.searched_scope,
                'finding':{'id':finding.id,'classification':finding.classification,'explanation':finding.explanation,'source_ids':finding.source_ids} if finding else None,
                'critics':[{'judgment':c.judgment,'explanation':c.explanation,'source_ids':c.source_ids} for c in critics]})
        return {'id':audit.id,'state':audit.state,'version':version_view(session,version),'job':JobView.model_validate(session.get(Job,audit.job_id)),
            'inventory':inventory,'coverage':coverage,'inventory_complete':bool(inventory) and all(r['state']=='processed' for r in inventory),
            'coverage_complete':bool(inventory) and all(r['state']=='processed' for r in inventory) and bool(coverage) and all(r['state']=='checked' for r in coverage),
            'models':[{'id':m.id,'role':m.role,'provider':m.provider,'requested_model':m.requested_model,'actual_model':m.actual_model,
                'validation':m.validation,'timing':m.timing,'error':m.error_code} for m in session.scalars(select(ModelRun).where(ModelRun.job_id==audit.job_id))]}
