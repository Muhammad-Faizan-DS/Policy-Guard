"""Local authenticated business workspace and durable source ingestion."""
import asyncio
import hmac
import json
import time
from urllib.parse import urlsplit
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import UUID
from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.exceptions import HTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware
from . import queue
from .db import make_engine, schema_ready
from .health import readiness
from .schemas import DemoJobInput, JobView, Readiness
from .settings import load_settings


def create_app(settings=None):
    settings = settings or load_settings()
    engine = make_engine(settings)

    @asynccontextmanager
    async def lifespan(app):
        yield
        engine.dispose()

    app = FastAPI(title="PolicyGuard foundation", version="0.1.0", lifespan=lifespan)
    app.state.engine = engine
    from .business import install
    install(app, settings)
    from .registration import router as registration_router
    app.include_router(registration_router)
    from .ingestion import router as ingestion_router
    app.include_router(ingestion_router)
    from .audits import router as audit_router
    app.include_router(audit_router)
    from .reviews import router as review_router
    app.include_router(review_router)
    from .revisions import router as revision_router
    app.include_router(revision_router)
    from .exports import router as export_router
    app.include_router(export_router)
    from .policy_impact import router as impact_router
    app.include_router(impact_router)
    from .scenarios import router as scenario_router
    app.include_router(scenario_router)
    from .chat import router as chat_router
    app.include_router(chat_router)
    from .at_risk.router import router as at_risk_router
    app.include_router(at_risk_router)
    hosts = ["*"] if settings.allow_same_origin else ["localhost", "127.0.0.1", "[::1]", "testserver"]
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)

    def error(code, message, status):
        return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)

    @app.exception_handler(queue.QueueError)
    async def queue_error(_, exc):
        return error(exc.code, exc.code.replace("_", " ").capitalize(), exc.status)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_, exc):
        return error("invalid_request", "Request fields or headers are invalid.", 422)

    @app.exception_handler(HTTPException)
    async def http_error(_, exc):
        return error("http_error", "Request could not be handled.", exc.status_code)

    @app.exception_handler(Exception)
    async def server_error(_, exc):
        return error("service_error", "Service unavailable; inspect local server logs.", 503)

    def development_access(request: Request, x_development_token: Annotated[str, Header()] = ""):
        if not settings.dev_mode or len(settings.operator_token()) < 32:
            raise queue.QueueError("development_jobs_disabled", 403)
        origin = request.headers.get("origin")
        if origin and origin not in settings.allowed_origins:
            if not (settings.allow_same_origin and urlsplit(origin).netloc == request.headers.get("host")):
                raise queue.QueueError("origin_denied", 403)
        if not hmac.compare_digest(x_development_token.encode(), settings.operator_token().encode()):
            raise queue.QueueError("development_token_required", 401)
        if not schema_ready(engine):
            raise queue.QueueError("migration_required", 503)

    @app.get("/api/health/live")
    def live():
        return {"status": "alive", "service": "policyguard-foundation"}

    @app.get("/api/health/ready", response_model=Readiness)
    async def ready():
        state = await readiness(settings, engine)
        return JSONResponse(state.model_dump(), status_code=503 if state.database != "ready" else 200)

    @app.post("/api/dev/jobs", response_model=JobView, dependencies=[Depends(development_access)])
    def submit(data: DemoJobInput, idempotency_key: Annotated[str, Header(min_length=8, max_length=100, pattern=r"^[A-Za-z0-9_.:-]+$")]):
        return queue.submit(engine, data, idempotency_key)

    @app.get("/api/dev/jobs/{job_id}", response_model=JobView, dependencies=[Depends(development_access)])
    def get_job(job_id: UUID):
        return queue.get_job(engine, str(job_id))

    @app.post("/api/dev/jobs/{job_id}/cancel", response_model=JobView, dependencies=[Depends(development_access)])
    def cancel(job_id: UUID):
        return queue.cancel(engine, str(job_id))

    @app.get("/api/dev/jobs/{job_id}/events", dependencies=[Depends(development_access)])
    async def events(request: Request, job_id: UUID, after: int = Query(default=0, ge=0),
                     last_event_id: Annotated[int | None, Header(ge=0)] = None):
        job_id = str(job_id)
        await asyncio.to_thread(queue.get_job, engine, job_id)

        async def stream():
            cursor = max(after, last_event_id or 0)
            heartbeat_at = time.monotonic()
            while not await request.is_disconnected():
                # Read terminal state BEFORE the event batch so a concurrent commit
                # cannot make us exit while omitting its final persisted event.
                job = await asyncio.to_thread(queue.get_job, engine, job_id)
                rows = await asyncio.to_thread(queue.events_after, engine, job_id, cursor)
                for row in rows:
                    cursor = row.id
                    yield f"id: {row.id}\nevent: job\ndata: {json.dumps(row.model_dump())}\n\n"
                if job.state in queue.TERMINAL and len(rows) < 100:
                    return
                if time.monotonic() - heartbeat_at > 10:
                    yield ": heartbeat\n\n"
                    heartbeat_at = time.monotonic()
                await asyncio.sleep(settings.poll_seconds)

        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache, no-store", "X-Accel-Buffering": "no"})

    return app
