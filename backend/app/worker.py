"""One leased worker for deterministic diagnostics and immutable source ingestion."""
import argparse
import signal
import threading
import time
import uuid
from .settings import load_settings
from .db import at_risk_ready, make_engine, schema_ready
from . import queue


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="Process one available job, then exit")
    args = parser.parse_args()
    settings = load_settings()
    from .process_lock import worker_process_lock
    with worker_process_lock(settings.data_dir):
        run_worker(settings,args)


def run_worker(settings,args):
    engine = make_engine(settings)
    if not schema_ready(engine):
        raise SystemExit("Database migration required: python -m backend.app.manage migrate")
    owner, stop = str(uuid.uuid4()), threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    print("PolicyGuard worker: source ingestion, local search, audits and at-risk checks.", flush=True)
    last_schedule_check = 0.0
    try:
        while not stop.is_set():
            if not queue.acquire_worker(engine, owner, settings.lease_seconds):
                if args.once:
                    return
                stop.wait(settings.poll_seconds)
                continue
            now_mono = time.monotonic()
            if now_mono - last_schedule_check >= 30 and at_risk_ready(engine):
                last_schedule_check = now_mono
                try:
                    from .at_risk.service import schedule_due
                    schedule_due(engine)
                except Exception:
                    pass
            job = queue.claim(engine, owner, settings.lease_seconds)
            if not job:
                if args.once:
                    return
                stop.wait(settings.poll_seconds)
                continue
            print(f"claimed {job.id}, attempt {job.attempts}", flush=True)
            if job.kind == 'at_risk.run':
                from .at_risk.service import run_job
                run_job(engine, settings, owner, job.id)
                if args.once: return
                continue
            if job.kind == 'chat.answer':
                from .chat import run_job
                run_job(engine,settings,owner,job.id)
                if args.once: return
                continue
            if job.kind == 'revision.draft':
                from .revisions import run_job
                run_job(engine,settings,owner,job.id)
                if args.once: return
                continue
            if job.kind == 'audit.run':
                from .audit_workflow import run_job
                run_job(engine,settings,owner,job.id)
                if args.once:
                    return
                continue
            if job.kind == 'source.search':
                from .retrieval_jobs import run_job
                run_job(engine, settings, owner, job.id)
                if args.once:
                    return
                continue
            if job.kind == 'document.ingest':
                from .ingestion import run_job
                run_job(engine, settings, owner, job.id)
                if args.once:
                    return
                continue
            while job.state == "running" and not stop.is_set():
                if not queue.heartbeat(engine, owner, job.id, settings.lease_seconds):
                    break
                # Expensive work must be outside DB transactions. This bounded demo
                # step waits at most one second; future long handlers need heartbeats.
                if stop.wait(job.payload["delay_ms"] / 1000):
                    break
                try:
                    job = queue.perform_step(engine, owner, job.id)
                except queue.QueueError:
                    break
                except Exception:
                    queue.fail_attempt(engine, owner, job.id)
                    break
            if args.once:
                return
    finally:
        queue.release_worker(engine, owner)
        engine.dispose()


if __name__ == "__main__":
    main()
