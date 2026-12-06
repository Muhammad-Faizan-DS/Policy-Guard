"""Persisted LangGraph orchestration; SQL effects/checkpoints remain idempotent."""
import json
import threading
import time
from typing import TypedDict
from uuid import UUID,uuid5
from sqlalchemy import select,func
from langgraph.graph import StateGraph,START,END
from langgraph.checkpoint.sqlite import SqliteSaver
from langsmith import tracing_context
from . import queue
from .db import write_transaction
from .models import (Job,AuditRun,ExtractionSection,SourceSection,SourceChunk,PolicyRequirement,
    CoverageRow,Finding,CriticCheck,StageCheckpoint,ModelRun)
from .model_router import ModelRouter
from .model_adapters import ProviderError
from .audit_output import Extraction,Assessment,WindowAssessment,as_assessment


class State(TypedDict):
    job_id:str
    next_stage:str


def stable(namespace,name):
    return str(uuid5(UUID(namespace),name))


class Workflow:
    def __init__(self,engine,settings,owner,job_id,adapters=None):
        self.engine,self.settings,self.owner,self.job_id=engine,settings,owner,job_id
        self.router=ModelRouter(engine,settings,owner,job_id,adapters)

    def load(self,session):
        job,documents,_=self.router.access(session)
        audit=session.get(AuditRun,job.payload['audit_run_id'])
        return job,audit,documents

    def checkpoint(self,session,job,stage,data):
        if not session.scalar(select(StageCheckpoint.id).where(StageCheckpoint.job_id==job.id,StageCheckpoint.stage==stage)):
            session.add(StageCheckpoint(job_id=job.id,stage=stage,state=data,langgraph_thread_id=job.id))
            job.progress+=1
            queue.emit(session,job,'stage_completed',{'stage':stage,**data})

    def extract(self,state):
        with write_transaction(self.engine) as session:
            job,audit,documents=self.load(session)
            audit.state='running'
            from .audits import bundle
            version,_=bundle(session,job.owner_user_id,audit.contract_version_id)
            version.state='auditing'
            ledger=session.scalar(select(ExtractionSection).where(ExtractionSection.audit_run_id==audit.id,
                ExtractionSection.state.in_(['not_processed','in_progress'])).order_by(ExtractionSection.created_at,ExtractionSection.id))
            if not ledger:
                return {'next_stage':'audit'}
            section=session.get(SourceSection,ledger.source_section_id)
            kind=next(d.kind for d,s in documents if s.id==section.document_version_id)
            ledger.state='in_progress'
            ledger_id,section_id,audit_id=ledger.id,section.id,audit.id
            items=list(session.scalars(select(SourceChunk).where(SourceChunk.document_version_id==section.document_version_id,
                SourceChunk.location['section_ordinal'].as_integer()==section.ordinal).order_by(SourceChunk.ordinal)))
            parts=[{'id':c.id,'text':c.text,'version_id':c.document_version_id} for c in items]
        requirements=[];complete=kind!='evidence';reason='Contract section retained for comparison.' if kind=='contract' else 'Supporting evidence requires manual review; not automatically assessed.'
        if kind=='policy':
            for item in parts:
                sources={'S1':{'kind':'policy','text':item['text']}}
                answer,_=self.router.call('extractor','extract:'+section_id,Extraction,sources)
                complete &= answer.complete
                reason=answer.explanation
                requirements.extend((item,q.quote) for q in answer.requirements)
        with write_transaction(self.engine) as session:
            job,audit,_=self.load(session)
            ledger=session.get(ExtractionSection,ledger_id)
            seen=set()
            for item,text in requirements:
                if text in seen:
                    continue
                seen.add(text)
                identifier=stable(audit.id,section_id+':'+text)
                requirement=session.get(PolicyRequirement,identifier)
                if not requirement:
                    requirement=PolicyRequirement(id=identifier,audit_run_id=audit.id,document_version_id=item['version_id'],
                        source_chunk_id=item['id'],text=text,inventory_state='extracted' if complete else 'needs_review')
                    session.add(requirement);session.flush()
                    session.add(CoverageRow(id=stable(audit.id,identifier),audit_run_id=audit.id,requirement_id=identifier))
            ledger.state='processed' if complete else 'needs_review'
            ledger.reason=reason if parts else 'Empty source section preserved; no text to extract.'
            self.checkpoint(session,job,'extract:'+section_id,{'requirements':len(seen),'inventory_state':ledger.state})
        return {'next_stage':'extract'}

    def assess(self,state):
        from .audit_scope import windows,aggregate
        with write_transaction(self.engine) as session:
            job,audit,documents=self.load(session)
            row=session.scalar(select(CoverageRow).where(CoverageRow.audit_run_id==audit.id,
                CoverageRow.processing_state.in_(['not_checked','in_progress'])).order_by(CoverageRow.created_at,CoverageRow.id))
            if not row:
                return {'next_stage':'finish'}
            row.processing_state='in_progress'
            requirement=session.get(PolicyRequirement,row.requirement_id)
            policy=session.get(SourceChunk,requirement.source_chunk_id)
            contract_ids=[s.id for d,s in documents if d.kind=='contract']
            chunks=[{'id':c.id,'text':c.text} for c in session.scalars(select(SourceChunk).where(
                SourceChunk.document_version_id.in_(contract_ids)).order_by(SourceChunk.ordinal))]
            batches=windows(chunks,requirement.text)
            row_id,policy_id,policy_text=row.id,policy.id,requirement.text
            previous=row.searched_scope.get('windows',[]) if row.searched_scope.get('strategy')=='all_contract_windows_v1' else []
            row.searched_scope={'document_version_ids':contract_ids,'chunk_ids':[c['id'] for c in chunks],
                'total_contract_chunks':len(chunks),'total_windows':len(batches),'windows':previous,
                'exhaustive':False,'strategy':'all_contract_windows_v1'}
        results=list(previous)
        # Each completed pair is persisted before moving on; quota waits/restarts
        # reuse those exact results and cached single-stage provider responses.
        for index,parts in enumerate(batches):
            if index<len(results):
                continue
            sources={'P1':{'kind':'policy','text':policy_text}}
            source_map={'P1':policy_id}
            for n,part in enumerate(parts,1):
                alias='C'+str(n);sources[alias]={'kind':'contract','text':part['text']};source_map[alias]=part['id']
            stage=row_id+':window:'+str(index)
            output_type=WindowAssessment if len(batches)>1 else Assessment
            answer,auditor_run=self.router.call('auditor','audit:'+stage,output_type,sources,
                policy_id='P1',exhaustive=True,window_scope=len(batches)>1)
            answer=as_assessment(answer,sources,'P1')
            with write_transaction(self.engine) as session:
                job,_,_=self.load(session)
                self.checkpoint(session,job,'audit:'+stage,{'window':index,'model_run_id':auditor_run})
            # Original evidence only: no auditor output enters the critic prompt.
            independent,critic_run=self.router.call('critic','critic:'+stage,output_type,sources,
                policy_id='P1',exhaustive=True,window_scope=len(batches)>1)
            independent=as_assessment(independent,sources,'P1')
            def record(value,run_id):
                return {'classification':value.classification,'explanation':value.explanation,
                    'source_ids':list(dict.fromkeys(source_map[q.source_id] for q in value.quotes)),
                    'model_run_id':run_id}
            result={'index':index,'spans':[{'source_id':p['id'],'start':p['start'],'end':p['end']} for p in parts],
                'auditor':record(answer,auditor_run),'critic':record(independent,critic_run)}
            results.append(result)
            with write_transaction(self.engine) as session:
                job,_,_=self.load(session)
                row=session.get(CoverageRow,row_id)
                row.searched_scope={**row.searched_scope,'windows':list(results)}
                self.checkpoint(session,job,'critic:'+stage,{'window':index,'total_windows':len(batches),'model_run_id':critic_run})
        audited=aggregate([r['auditor'] for r in results])
        independent=aggregate([r['critic'] for r in results])
        uncertain=any(r[role]['classification'] in {'unclear','not_applicable'} for r in results for role in ('auditor','critic'))
        disagreed=any(r['auditor']['classification']!=r['critic']['classification'] for r in results)
        judgment='unresolved' if uncertain else 'challenged' if disagreed else 'confirmed'
        with write_transaction(self.engine) as session:
            job,audit,_=self.load(session)
            row=session.get(CoverageRow,row_id)
            # Compatible with an interrupted pre-window audit: replace only the
            # unfinished finding in this run, never historical completed runs.
            finding=session.scalar(select(Finding).where(Finding.coverage_row_id==row.id))
            if not finding:
                finding=Finding(id=stable(row_id,'finding'),coverage_row_id=row_id)
                session.add(finding)
            finding.classification=audited['classification']
            finding.explanation=audited['explanation'];finding.source_ids=audited['source_ids']
            session.flush()
            session.add(CriticCheck(id=stable(row.id,'critic'),finding_id=finding.id,
                model_run_id=results[-1]['critic']['model_run_id'],judgment=judgment,
                explanation=independent['explanation'],source_ids=independent['source_ids']))
            row.searched_scope={**row.searched_scope,'exhaustive':True}
            row.processing_state='checked' if judgment=='confirmed' else 'needs_review'
            self.checkpoint(session,job,'critic:'+row.id,{'judgment':judgment,'coverage_state':row.processing_state})
        return {'next_stage':'audit'}

    def finish(self,state):
        from .audits import bundle
        with write_transaction(self.engine) as session:
            job,audit,_=self.load(session)
            version,_=bundle(session,job.owner_user_id,audit.contract_version_id)
            inventory=list(session.scalars(select(ExtractionSection).where(ExtractionSection.audit_run_id==audit.id)))
            coverage=list(session.scalars(select(CoverageRow).where(CoverageRow.audit_run_id==audit.id)))
            job.result={'audit_run_id':audit.id,'source_sections':len(inventory),'requirements':len(coverage),
                'inventory_complete':bool(inventory) and all(r.state=='processed' for r in inventory),
                'coverage_complete':bool(inventory) and all(r.state=='processed' for r in inventory) and bool(coverage) and all(r.processing_state=='checked' for r in coverage),
                'approval':'human_review_required'}
            self.checkpoint(session,job,'review',job.result)
            job.state='waiting_review'
            audit.state=version.state='review_required'
            job.lease_owner,job.lease_expires_at=None,None
            queue.emit(session,job,'review_required',job.result)
        return {'next_stage':'done'}

    def graph(self,saver):
        graph=StateGraph(State)
        graph.add_node('extract',self.extract)
        graph.add_node('audit',self.assess)
        graph.add_node('finish',self.finish)
        graph.add_edge(START,'extract')
        graph.add_conditional_edges('extract',lambda s:s['next_stage'],{'extract':'extract','audit':'audit'})
        graph.add_conditional_edges('audit',lambda s:s['next_stage'],{'audit':'audit','finish':'finish'})
        graph.add_edge('finish',END)
        return graph.compile(checkpointer=saver)


def run_job(engine,settings,owner,job_id,adapters=None):
    from .ingestion import fenced
    from .models import ContractVersion
    done=threading.Event()
    def heartbeat():
        while not done.wait(max(.5,settings.lease_seconds/3)):
            if not queue.heartbeat(engine,owner,job_id,settings.lease_seconds):
                return
    thread=threading.Thread(target=heartbeat,daemon=True);thread.start()
    try:
        with SqliteSaver.from_conn_string(str(settings.data_dir/'audit-checkpoints.sqlite3')) as saver,tracing_context(enabled=False):
            graph=Workflow(engine,settings,owner,job_id,adapters).graph(saver)
            config={'configurable':{'thread_id':job_id},'recursion_limit':12000}
            snapshot=graph.get_state(config)
            graph.invoke(None if snapshot.values else {'job_id':job_id,'next_stage':'extract'},config)
    except queue.StageYield:
        queue.yield_stage(engine,owner,job_id)
    except Exception as error:
        code=getattr(error,'code','audit_workflow_failed')
        with write_transaction(engine) as session:
            try:
                job=fenced(session,owner,job_id)
            except queue.QueueError:
                return
            audit=session.get(AuditRun,job.payload['audit_run_id'])
            version=session.get(ContractVersion,audit.contract_version_id)
            waiting=isinstance(error,ProviderError) and error.retry_after>0
            job.state='cancelled' if job.cancel_requested else 'waiting_quota' if waiting else 'failed'
            job.last_error=code
            job.next_attempt_at=time.time()+error.retry_after if waiting else 0
            audit.state=job.state
            if not waiting:
                version.state='review_required'
                for row in session.scalars(select(ExtractionSection).where(ExtractionSection.audit_run_id==audit.id,ExtractionSection.state=='in_progress')):
                    row.state,row.reason='failed',code
                for row in session.scalars(select(CoverageRow).where(CoverageRow.audit_run_id==audit.id,CoverageRow.processing_state=='in_progress')):
                    row.processing_state='failed'
            for run in session.scalars(select(ModelRun).where(ModelRun.job_id==job.id,ModelRun.finished_at.is_(None))):
                run.error_code,run.finished_at=code,time.time()
            job.lease_owner,job.lease_expires_at=None,None
            queue.emit(session,job,job.state,{'reason':code,'next_attempt_at':job.next_attempt_at})
    finally:
        done.set();thread.join(timeout=2)
