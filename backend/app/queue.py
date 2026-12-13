"""Durable local queue. Fenced leases and atomic SQLite checkpoints."""
import hashlib
import json
import time
from sqlalchemy import select
from sqlalchemy.orm import Session
from .db import write_transaction
from .models import Job, JobEvent, StageCheckpoint, WorkerLease, ModelRun
from .schemas import JobView, EventView, DemoJobInput

TERMINAL = {"completed", "failed", "cancelled", "waiting_review"}
DEV_SCOPE = "development-fixture"


class QueueError(Exception):
    def __init__(self, code, status=409):
        self.code, self.status = code, status


class StageYield(Exception):
    """Release the single worker between provider calls for waiting chat."""


def yield_stage(engine,owner,job_id):
    from .ingestion import fenced
    with write_transaction(engine) as session:
        job=fenced(session,owner,job_id)
        job.state='queued';job.attempts=max(0,job.attempts-1)
        job.lease_owner,job.lease_expires_at=None,None
        emit(session,job,'yielded_to_chat',{'completed_steps':job.progress})


def emit(session, job, kind, data=None):
    session.add(JobEvent(job_id=job.id, kind=kind, data=data or {}))
    job.updated_at = time.time()


def audit_terminal(session, job, state, reason):
    """Keep audit/version ledgers consistent when no worker owns a stopped job."""
    if job.kind == 'at_risk.run':
        from .models import AtRiskRun
        run = session.get(AtRiskRun, job.payload['run_id'])
        if run and run.state not in {'completed', 'failed', 'cancelled'}:
            run.state, run.error, run.finished_at = state, reason, time.time()
        return
    if job.kind=='revision.draft':
        from .models import RevisionDraft,ContractVersion
        revision=session.get(RevisionDraft,job.payload['revision_id'])
        revision.state=state
        session.get(ContractVersion,revision.base_version_id).state='review_required'
        return
    if job.kind != 'audit.run':
        return
    from .models import AuditRun, ContractVersion, ExtractionSection, CoverageRow
    audit = session.get(AuditRun, job.payload['audit_run_id'])
    audit.state = state
    session.get(ContractVersion, audit.contract_version_id).state = 'review_required'
    for row in session.scalars(select(ExtractionSection).where(
            ExtractionSection.audit_run_id == audit.id, ExtractionSection.state == 'in_progress')):
        row.state, row.reason = 'failed', reason
    for row in session.scalars(select(CoverageRow).where(
            CoverageRow.audit_run_id == audit.id, CoverageRow.processing_state == 'in_progress')):
        row.processing_state = 'failed'


def submit(engine, data: DemoJobInput, key: str):
    payload = data.model_dump()
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    with write_transaction(engine) as session:
        job = session.scalar(select(Job).where(Job.scope_key == DEV_SCOPE, Job.idempotency_key == key))
        if job:
            if job.input_hash != digest or job.kind != "demo.counter":
                raise QueueError("idempotency_conflict")
            return JobView.model_validate(job)
        job = Job(scope_key=DEV_SCOPE, kind="demo.counter", payload=payload, input_hash=digest, idempotency_key=key)
        session.add(job)
        session.flush()
        emit(session, job, "queued", {"steps": data.steps})
        return JobView.model_validate(job)


def get_job(engine, job_id):
    with Session(engine) as session:
        job = session.get(Job, job_id)
        if not job or job.scope_key != DEV_SCOPE or job.kind != "demo.counter":
            raise QueueError("job_not_found", 404)
        return JobView.model_validate(job)


def cancel(engine, job_id):
    with write_transaction(engine) as session:
        job = session.get(Job, job_id)
        if not job or job.scope_key != DEV_SCOPE or job.kind != "demo.counter":
            raise QueueError("job_not_found", 404)
        if job.state not in TERMINAL and not job.cancel_requested:
            job.cancel_requested = True
            if job.state != "running":
                job.state = "cancelled"
                emit(session, job, "cancelled")
            else:
                emit(session, job, "cancellation_requested")
        return JobView.model_validate(job)


def events_after(engine, job_id, cursor, limit=100):
    with Session(engine) as session:
        rows = session.scalars(select(JobEvent).where(JobEvent.job_id == job_id, JobEvent.id > cursor).order_by(JobEvent.id).limit(limit)).all()
        return [EventView.model_validate(row) for row in rows]


def acquire_worker(engine, owner, seconds):
    with write_transaction(engine) as session:
        now = time.time()
        lease = session.get(WorkerLease, "primary")
        if lease and lease.owner != owner and lease.expires_at > now:
            return False
        if not lease:
            lease = WorkerLease(name="primary", owner=owner)
            session.add(lease)
        lease.owner, lease.heartbeat_at, lease.expires_at = owner, now, now + seconds
        return True


def release_worker(engine, owner):
    with write_transaction(engine) as session:
        lease = session.get(WorkerLease, "primary")
        if lease and lease.owner == owner:
            lease.expires_at = 0
            # Graceful shutdown makes unfinished work reclaimable immediately.
            for job in session.scalars(select(Job).where(Job.lease_owner == owner, Job.state == "running")):
                job.lease_expires_at = 0


def _worker_owned(session, owner, now):
    lease = session.get(WorkerLease, "primary")
    return lease and lease.owner == owner and lease.expires_at > now


def claim(engine, owner, seconds):
    with write_transaction(engine) as session:
        now = time.time()
        if not _worker_owned(session, owner, now):
            return None
        expired = session.scalars(select(Job).where(Job.state == "running", Job.lease_expires_at <= now)).all()
        for job in expired:
            if job.kind in {'audit.run','revision.draft','chat.answer'}:
                for run in session.scalars(select(ModelRun).where(ModelRun.job_id==job.id,ModelRun.finished_at.is_(None))):
                    run.finished_at,run.error_code=now,'worker_interrupted'
            job.lease_owner, job.lease_expires_at = None, None
            if job.cancel_requested:
                job.state = "cancelled"
                audit_terminal(session, job, job.state, 'cancelled')
                emit(session, job, "cancelled")
            elif job.attempts >= job.max_attempts:
                job.state, job.last_error = "failed", "lease_retry_exhausted"
                audit_terminal(session, job, job.state, job.last_error)
                emit(session, job, "failed", {"reason": job.last_error})
            else:
                job.state = "queued"
                emit(session, job, "lease_recovered", {"completed_steps": job.progress})
        for waiting in session.scalars(select(Job).where(Job.state=='waiting_quota',Job.next_attempt_at<=now)):
            waiting.state='queued'
        session.flush()
        job = session.scalar(select(Job).where(Job.state == "queued", Job.next_attempt_at <= now).order_by(Job.priority.desc(), Job.created_at).limit(1))
        if not job:
            return None
        supported = (job.kind == "demo.counter" and job.scope_key == DEV_SCOPE) or (
            job.kind == "at_risk.run" and job.owner_user_id and job.scope_key.startswith("at-risk:")) or (
            job.kind in {"document.ingest","source.search","audit.run","revision.draft","chat.answer"} and job.contract_id and job.owner_user_id and job.scope_key != DEV_SCOPE)
        if not supported:
            job.state, job.last_error = "failed", "handler_not_implemented"
            emit(session, job, "failed", {"reason": job.last_error})
            return None
        job.state, job.lease_owner = "running", owner
        job.attempts += 1
        # Recovery can consume part of the worker lease. Start both clocks
        # together while this claim still owns SQLite's write transaction.
        claimed_at = time.time()
        lease = session.get(WorkerLease, "primary")
        lease.heartbeat_at = job.heartbeat_at = claimed_at
        lease.expires_at = job.lease_expires_at = claimed_at + seconds
        emit(session, job, "claimed", {"attempt": job.attempts, "completed_steps": job.progress})
        return JobView.model_validate(job)


def heartbeat(engine, owner, job_id, seconds):
    with write_transaction(engine) as session:
        now = time.time()
        job = session.get(Job, job_id)
        if not _worker_owned(session, owner, now) or not job or job.state != "running" or job.lease_owner != owner or job.lease_expires_at <= now:
            return False
        job.heartbeat_at, job.lease_expires_at = now, now + seconds
        lease = session.get(WorkerLease, "primary")
        lease.heartbeat_at, lease.expires_at = now, now + seconds
        return True


def perform_step(engine, owner, job_id):
    with write_transaction(engine) as session:
        now = time.time()
        job = session.get(Job, job_id)
        if not _worker_owned(session, owner, now) or not job or job.state != "running" or job.lease_owner != owner or job.lease_expires_at <= now:
            raise QueueError("stale_lease")
        if job.cancel_requested:
            job.state = "cancelled"
            emit(session, job, "cancelled")
        else:
            data = DemoJobInput.model_validate(job.payload)
            step = job.progress + 1
            total = (job.result or {}).get("sum", 0) + step
            # The effect, checkpoint, progress and event commit together.
            session.add(StageCheckpoint(job_id=job.id, stage=f"counter:{step}", state={"sum": total}))
            job.progress, job.result = step, {"sum": total}
            emit(session, job, "step_completed", {"step": step, "steps": data.steps, "sum": total})
            if step == data.steps:
                job.state = "completed"
                emit(session, job, "completed", {"sum": total, "steps": step})
        if job.state in TERMINAL:
            job.lease_owner, job.lease_expires_at = None, None
        return JobView.model_validate(job)


def fail_attempt(engine, owner, job_id, retryable=True):
    with write_transaction(engine) as session:
        now = time.time()
        job = session.get(Job, job_id)
        if not _worker_owned(session, owner, now) or not job or job.state != "running" or job.lease_owner != owner or job.lease_expires_at <= now:
            return
        job.last_error = "worker_step_failed"
        job.state = "queued" if retryable and job.attempts < job.max_attempts else "failed"
        job.next_attempt_at = now + min(30, 2 ** job.attempts)
        job.lease_owner, job.lease_expires_at = None, None
        emit(session, job, "retry_scheduled" if job.state == "queued" else "failed", {"reason": job.last_error, "next_attempt_at": job.next_attempt_at})
