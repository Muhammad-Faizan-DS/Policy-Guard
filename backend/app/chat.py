"""Version-scoped private chat, authorized record lookups and validated evidence."""
import json
import re
import threading
import time
from uuid import UUID
import yaml
from fastapi import APIRouter,Request
from pydantic import Field
from sqlalchemy import select
from . import queue,security as sec
from .audits import bundle,version_view
from .business_schemas import Input
from .db import write_transaction
from .models import (Job,ChatThread,ChatMessage,CacheEntry,Membership,Assignment,ContractParty,
    Contract,Organization,ModelRun,SourceChunk,ProfileVersion,User,Approval,ApprovalRequest)
from .reviews import readiness,shared_snapshot,approval_view,eligible_approver
from .schemas import JobView
from .settings import models_yaml_path

router=APIRouter(prefix='/api/v1')
PROMPT='chat-v1'
NOTICE='Selected-version evidence only. Contract promises do not prove actual service performance; operational records are needed.'


def context(session,user_id,version_id,settings=None):
    version,documents=bundle(session,user_id,version_id,settings=settings)
    contract,parties=sec.contract_access(session,user_id,version.contract_id,active=True)
    memberships=[(m.id,m.organization_id,m.role,m.active) for m in session.scalars(select(Membership).where(Membership.user_id==user_id))]
    assignments=[(a.id,a.party_id,a.role) for a in session.scalars(select(Assignment).where(Assignment.user_id==user_id,Assignment.party_id.in_([p.id for p in parties])))]
    fingerprint=sec.digest(json.dumps([user_id,version.id,sorted(memberships),sorted(assignments),
        sorted((p.id,p.accepted) for p in parties),sorted((s.id,s.sha256,d.visibility) for d,s in documents)],sort_keys=True))
    return version,documents,fingerprint


def authorize(session,user_id,job,settings=None):
    if job.owner_user_id!=user_id or job.kind!='chat.answer': raise queue.QueueError('not_found',404)
    current=context(session,user_id,job.payload['contract_version_id'],settings)
    if current[0].contract_id!=job.contract_id or current[2]!=job.payload['scope_fingerprint']:
        raise queue.QueueError('chat_scope_changed',409)
    return current


def profiles(session,version):
    approvals=approval_view(session,version)
    if len(approvals)==2 and all(a['approval_id'] for a in approvals):
        return [p for a in approvals for p in a['snapshots']],'at approval'
    return [shared_snapshot(session,p)[1] for p in session.scalars(select(ContractParty).where(ContractParty.contract_id==version.contract_id))],'current shared records'


def lookup(session,version,documents,question):
    # Exact normalized intents deliberately abstain from fuzzy profile matching.
    q=re.sub(r'[^a-z0-9 ]','',question.lower()).strip()
    q=' '.join(q.split())
    intents={'who are the company heads':'heads','who is the ceo':'heads','official contacts':'contacts',
        'official addresses':'addresses','who can approve this contract':'approvers','who is assigned':'assignments',
        'what is the audit status':'status','is this version approved':'status','when was this version approved':'dates',
        'what are the contract dates':'dates'}
    intent=intents.get(q)
    if not intent:
        # A contract alone is never evidence of an actual incident. If supporting
        # records exist, allow retrieval to decide whether they answer it.
        if re.search(r'\b(was|did|has|actually)\b',q) and re.search(r'\b(late|arrive|absent|attend|performed|performance|yesterday|today)\b',q) and not any(d.kind=='evidence' for d,s in documents):
            return {'answer':'No operational evidence is included in this version. Add the relevant trip, attendance or service records; the contract alone cannot establish what happened.','references':[], 'insufficient':True}
        return None
    refs=[{'kind':'contract_version','id':version.id,'label':'Version '+str(version.version)}]
    if intent=='status':
        review=readiness(session,version)
        if review['audit_id']: refs.append({'kind':'audit','id':review['audit_id'],'label':'Saved audit'})
        text='Version '+str(version.version)+' is '+version.state.replace('_',' ')+'. '
        text+=('No completed audit is recorded.' if not review['audit_id'] else str(len(review['items']))+' saved findings; '+str(sum(not i['resolved'] for i in review['items']))+' unresolved. Audit processing is not an approval.')
    elif intent=='dates':
        rows=approval_view(session,version)
        text='Recorded approval times (UTC): '+'; '.join(time.strftime('%Y-%m-%d %H:%M:%S',time.gmtime(a['approved_at'])) for a in rows if a['approved_at']) if any(a['approved_at'] for a in rows) else 'No approval dates are recorded for this version.'
        text+=' Contract effective and expiry dates are not structured fields here; ask about the uploaded clauses to retrieve them.'
        refs.extend({'kind':'approval','id':a['approval_id'],'label':'Approval record'} for a in rows if a['approval_id'])
    else:
        rows,label=profiles(session,version);parts=[]
        for p in rows:
            name=p['shared'].get('legal_name') or session.get(Organization,p['organization_id']).name
            refs.append({'kind':'profile_version','id':p['profile_version_id'],'label':name+' · '+label})
            shared=p['shared']
            if intent=='heads': value=shared.get('head_name') or 'Head not recorded'
            elif intent=='contacts': value=', '.join(filter(None,[shared.get('official_email'),shared.get('official_phone')])) or 'Official contacts not recorded'
            elif intent=='addresses': value='; '.join(filter(None,[shared.get('official_address')]+[o['label']+': '+o['official_address'] for o in p['offices']])) or 'Official address not recorded'
            elif intent=='approvers':
                party=session.get(ContractParty,p['party_id'])
                request=next((r for r in approval_view(session,version) if r['party_id']==party.id),None)
                authorized=[]
                for assignment in p['assignments']:
                    if assignment['role']!='approver':
                        continue
                    user_id=assignment['user_id']
                    if request and request['authorized_user_id']!=user_id:
                        continue
                    if label=='at approval' or eligible_approver(session,user_id,party):
                        authorized.append(assignment['display_name'])
                value=', '.join(authorized) or 'No eligible representative recorded'
            else: value='; '.join(a['display_name']+' ('+a['role']+')' for a in p['assignments']) or 'No assignments recorded'
            parts.append(name+': '+value)
        text='Shared profiles '+label+'.\n'+'\n'.join(parts)
    return {'answer':text,'references':refs,'insufficient':False}


def validate_saved(session,user_id,version,result,documents):
    from .ingestion import source_access
    allowed={s.id for d,s in documents}
    for citation in result.get('citations',[]):
        chunk=session.get(SourceChunk,citation['source_id'])
        if not chunk or chunk.document_version_id not in allowed or citation['quote'] not in chunk.text:
            raise queue.QueueError('chat_citation_scope_changed',409)
        source_access(session,user_id,chunk.document_version_id)
    if result.get('version_id')!=version.id: raise queue.QueueError('chat_version_changed',409)


def cache_key(session,version,fingerprint,question):
    config=yaml.safe_load(models_yaml_path().read_text(encoding='utf-8'))
    review=readiness(session,version)
    profile_rows,_=profiles(session,version)
    return sec.digest(json.dumps([PROMPT,version.id,version.state,fingerprint,question.strip(),
        review,profile_rows,config['roles']['explainer']],sort_keys=True))


class ChatInput(Input):
    request_id:UUID
    contract_version_id:UUID
    question:str=Field(min_length=3,max_length=600)


def finish(session,job,result):
    previous=session.scalar(select(ChatMessage.id).where(ChatMessage.job_id==job.id,ChatMessage.role=='assistant'))
    if not previous:
        session.add(ChatMessage(thread_id=job.payload['thread_id'],role='assistant',content=result['answer'],
            citations=result.get('citations',[]),job_id=job.id,answer_metadata=result))
    job.state='completed';job.result=result;job.progress=1
    job.lease_owner,job.lease_expires_at=None,None
    queue.emit(session,job,'answer',result)
    queue.emit(session,job,'completed',{'mode':result['mode']})


@router.post('/contracts/{contract_id}/chat/jobs',status_code=202,response_model=JobView)
def submit(contract_id:UUID,data:ChatInput,request:Request):
    with sec.access(request,write=True) as (session,user,_):
        version,documents,fingerprint=context(session,user.id,str(data.contract_version_id),request.app.state.settings)
        if version.contract_id!=str(contract_id): raise queue.QueueError('not_found',404)
        scope_key='chat:'+user.id+':'+version.contract_id
        digest=sec.digest(json.dumps([version.id,data.question]))
        previous=session.scalar(select(Job).where(Job.scope_key==scope_key,Job.idempotency_key==str(data.request_id)))
        if previous:
            authorize(session,user.id,previous,request.app.state.settings)
            if previous.input_hash!=digest: raise queue.QueueError('idempotency_conflict',409)
            return JobView.model_validate(previous)
        thread=session.scalar(select(ChatThread).where(ChatThread.user_id==user.id,ChatThread.contract_version_id==version.id,ChatThread.scope_fingerprint==fingerprint))
        if not thread:
            thread=ChatThread(contract_id=version.contract_id,contract_version_id=version.id,user_id=user.id,scope_fingerprint=fingerprint)
            session.add(thread);session.flush()
        key=cache_key(session,version,fingerprint,data.question)
        job=Job(contract_id=version.contract_id,owner_user_id=user.id,scope_key=scope_key,kind='chat.answer',priority=10,
            idempotency_key=str(data.request_id),input_hash=digest,payload={'contract_version_id':version.id,'question':data.question,
                'scope_fingerprint':fingerprint,'thread_id':thread.id,'cache_key':key})
        session.add(job);session.flush()
        session.add(ChatMessage(thread_id=thread.id,role='user',content=data.question,job_id=job.id))
        direct=lookup(session,version,documents,data.question)
        cached=session.scalar(select(CacheEntry).where(CacheEntry.cache_key==key,CacheEntry.scope_fingerprint==fingerprint,CacheEntry.expires_at>time.time()))
        if direct is not None:
            finish(session,job,{'mode':'direct_lookup','citations':[],'model':None,**direct,'version_id':version.id,'version_state':version.state,'notice':NOTICE})
        elif cached:
            validate_saved(session,user.id,version,cached.value,documents)
            finish(session,job,{**cached.value,'mode':'cache','cached_from_mode':cached.value['mode']})
        else: queue.emit(session,job,'queued',{'stage':'authorized_retrieval','priority':10})
        return JobView.model_validate(job)


@router.get('/contracts/{contract_id}/chat/history')
def history(contract_id:UUID,version_id:UUID,request:Request):
    with sec.access(request) as (session,user,_):
        version,documents,fingerprint=context(session,user.id,str(version_id),request.app.state.settings)
        if version.contract_id!=str(contract_id): raise queue.QueueError('not_found',404)
        threads=select(ChatThread.id).where(ChatThread.user_id==user.id,ChatThread.contract_version_id==version.id,ChatThread.scope_fingerprint==fingerprint)
        result=[]
        for m in session.scalars(select(ChatMessage).where(ChatMessage.thread_id.in_(threads)).order_by(ChatMessage.created_at,ChatMessage.id)):
            if m.role=='assistant': validate_saved(session,user.id,version,m.answer_metadata,documents)
            job=session.get(Job,m.job_id)
            result.append({'id':m.id,'role':m.role,'content':m.content,'created_at':m.created_at,'answer':m.answer_metadata,
                'job_id':m.job_id,'job_state':job.state if job else None,'error':job.last_error if job else None})
        return {'version':version_view(session,version),'messages':result}


def run_job(engine,settings,owner,job_id,adapters=None,index=None):
    from .ingestion import fenced
    from .model_router import ModelRouter
    from .model_adapters import ProviderError
    from .audit_output import ChatOutput
    from .retrieval_jobs import scope
    from .local_retrieval import LocalIndex,worker_encoder
    done=threading.Event()
    def heartbeat():
        while not done.wait(max(.5,settings.lease_seconds/3)):
            if not queue.heartbeat(engine,owner,job_id,settings.lease_seconds): return
    thread=threading.Thread(target=heartbeat,daemon=True);thread.start()
    def load(session):
        job=fenced(session,owner,job_id)
        if job.cancel_requested: raise queue.QueueError('cancelled')
        user=session.get(User,job.owner_user_id)
        if not user or not user.active: raise queue.QueueError('access_revoked')
        version,documents,fingerprint=authorize(session,user.id,job,settings)
        return job,version,documents,fingerprint
    try:
        with write_transaction(engine) as session:
            job,version,documents,fingerprint=load(session)
            allowed=scope(session,job.owner_user_id,job.contract_id,[s.id for d,s in documents])
            question=job.payload['question'];initial_key=cache_key(session,version,fingerprint,question)
            queue.emit(session,job,'retrieval_started',{'stage':'authorized_retrieval'})
        found=(index or LocalIndex(settings.data_dir/'chroma',worker_encoder())).search(question,allowed,limit=4)
        with write_transaction(engine) as session:
            job,version,documents,_=load(session)
            sources={};aliases={};remaining=2400
            for identifier in found:
                if identifier not in allowed.chunk_ids: raise queue.QueueError('source_scope_changed')
                chunk=session.get(SourceChunk,identifier)
                doc,source=next((d,s) for d,s in documents if s.id==chunk.document_version_id)
                # Chat is a bounded passage search, never an exhaustive audit.
                excerpt=chunk.text.encode('utf-8')[:min(900,remaining)].decode('utf-8',errors='ignore')
                if len(excerpt)<3: break
                alias='S'+str(len(sources)+1);sources[alias]={'kind':doc.kind,'text':excerpt};remaining-=len(excerpt.encode('utf-8'))
                aliases[alias]={'source_id':chunk.id,'document_version_id':source.id,'filename':source.filename,'location':chunk.location}
            queue.emit(session,job,'retrieval_completed',{'source_count':len(sources),'scope':'bounded passages'})
        if sources:
            answer,run_id=ModelRouter(engine,settings,owner,job_id,adapters).call('explainer','chat',ChatOutput,sources,question=question)
            text=answer.answer if not answer.insufficient else 'The retrieved passages do not establish the answer. '+answer.answer
            citations=[{**aliases[q.source_id],'quote':q.quote} for q in answer.quotes]
            with write_transaction(engine) as session:
                run=session.get(ModelRun,run_id)
                model={'run_id':run.id,'actual_model':run.actual_model,'provider':run.provider,'prompt_version':run.prompt_version}
                mode='fallback' if run.validation.get('fallback') else 'fresh_generation'
            insufficient=answer.insufficient
        else:
            text='No permitted evidence was retrieved for this version. Add the relevant source and index it before asking again.'
            citations=[];model=None;mode='retrieval_abstention';insufficient=True
        with write_transaction(engine) as session:
            job,version,documents,fingerprint=load(session)
            if cache_key(session,version,fingerprint,question)!=initial_key: raise queue.QueueError('chat_context_changed')
            result={'answer':text,'citations':citations,'references':[],'mode':mode,'model':model,'insufficient':insufficient,
                'version_id':version.id,'version_state':version.state,'notice':NOTICE}
            validate_saved(session,job.owner_user_id,version,result,documents)
            cached=session.scalar(select(CacheEntry).where(CacheEntry.cache_key==initial_key))
            if not cached:
                session.add(CacheEntry(contract_id=version.contract_id,contract_version_id=version.id,cache_key=initial_key,
                    scope_fingerprint=fingerprint,source_hashes={s.id:s.sha256 for d,s in documents},value=result,expires_at=time.time()+86400))
            elif cached.expires_at<=time.time():
                cached.value=result
                cached.expires_at=time.time()+86400
            finish(session,job,result)
    except Exception as error:
        with write_transaction(engine) as session:
            try: job=fenced(session,owner,job_id)
            except queue.QueueError: return
            waiting=isinstance(error,ProviderError) and error.retry_after>0
            job.state='cancelled' if job.cancel_requested else 'waiting_quota' if waiting else 'failed'
            job.last_error=getattr(error,'code','chat_failed');job.next_attempt_at=time.time()+error.retry_after if waiting else 0
            for run in session.scalars(select(ModelRun).where(ModelRun.job_id==job.id,ModelRun.finished_at.is_(None))):
                run.finished_at,run.error_code=time.time(),job.last_error
            job.lease_owner,job.lease_expires_at=None,None
            queue.emit(session,job,job.state,{'reason':job.last_error})
    finally:
        done.set();thread.join(timeout=2)
