import asyncio
import base64
import os
import secrets
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import courses, reports, store
from .database import hosted, postgres_url
from .outreach import Settings


async def worker():
    while True:
        await asyncio.to_thread(store.tick)
        await asyncio.sleep(1)


@asynccontextmanager
async def lifespan(app):
    if hosted():
        yield
        return
    store.init()
    task = asyncio.create_task(worker())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title="SSA Outreach", lifespan=lifespan)


@lru_cache(maxsize=1)
def prepare_hosted():
    # The function runtime may not emit ASGI lifespan events. Only initialize
    # on an authorized API request, never during Vercel build inspection.
    store.init()
    store.tick()


def authorize(request):
    cron = request.url.path == "/api/cron"
    key = os.getenv("CRON_SECRET" if cron else "SSA_PASSWORD")
    if not key or len(key) < 16:
        return JSONResponse(
            {
                "detail": "Configure "
                + ("CRON_SECRET" if cron else "SSA_PASSWORD")
                + " in Vercel (16+ characters)."
            },
            503,
        )
    expected = (
        "Bearer " + key
        if cron
        else "Basic " + base64.b64encode(f"advisor:{key}".encode()).decode()
    )
    if not secrets.compare_digest(
        request.headers.get("authorization", "").encode(), expected.encode()
    ):
        return JSONResponse(
            {"detail": "Authentication required."},
            401,
            headers={} if cron else {"WWW-Authenticate": 'Basic realm="SSA Outreach"'},
        )
    if not postgres_url():
        return JSONResponse(
            {"detail": "Configure DATABASE_URL for SSA in Vercel."}, 503
        )
    return None


@app.middleware("http")
async def protect(request: Request, call_next):
    if hosted():
        denied = authorize(request)
        if denied is not None:
            denied.headers["Cache-Control"] = "no-store"
            return denied
        if request.url.path.startswith("/api/"):
            await asyncio.to_thread(prepare_hosted)
    if request.method != "GET" and request.headers.get("X-SSA") != "local":
        return JSONResponse({"detail": "Use the local dashboard."}, 403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/state")
def dashboard():
    with store.database() as db:
        result = store.state(db)
    if hosted() and result["busy"]:
        # A previous function may have stopped after persisting a queued job.
        store.tick()
        with store.database() as db:
            return store.state(db)
    return result


@app.post("/api/courses")
@app.put("/api/courses/{key}")
def save_course(course: courses.Course, key: int | None = None):
    try:
        with store.database(True) as db:
            courses.save(db, course, key)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    return dashboard()


@app.get("/api/reports/{job}.pdf")
def report_download(job: int):
    with store.database() as db:
        result = reports.summaries(db, job)
    if not result:
        raise HTTPException(404, "Report not found.")
    return Response(
        reports.pdf(result[0]),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="ssa-report-{job}.pdf"'},
    )


@app.get("/api/cron", include_in_schema=False)
def cron_check():
    if not hosted():
        raise HTTPException(404)
    return {"processed": store.tick(cron=True)}


@app.post("/api/run")
def check():
    with store.database(True) as db:
        store.enqueue(db)
    if hosted():
        store.tick()
    return dashboard()


@app.put("/api/settings")
def configure(config: Settings):
    if hosted() and (config.ollama or config.schedule not in ("", "08:00")):
        raise HTTPException(
            422, "Hosted checks use templates and the fixed daily Vercel cron."
        )

    with store.database(True) as db:
        db.execute("UPDATE config SET data=?", (config.model_dump_json(),))
    return dashboard()


class DraftSnapshot(BaseModel):
    id: int
    original: str = Field(min_length=1, max_length=2500)


class BatchApproval(BaseModel):
    drafts: list[DraftSnapshot] = Field(min_length=1, max_length=180)


@app.post("/api/approve-batch")
def approve_batch(batch: BatchApproval):
    try:
        with store.database(True) as db:
            store.approve_batch(db, [(d.id, d.original) for d in batch.drafts])
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    return dashboard()


class Decision(BaseModel):
    action: Literal["save", "approve", "reject"]
    body: str = Field(max_length=2500)
    original: str


@app.post("/api/review/{key}")
def decide(key: int, decision: Decision):
    try:
        with store.database(True) as db:
            store.review(db, key, **decision.model_dump())
    except ValueError as error:
        raise HTTPException(409, str(error))
    return dashboard()


if Path("frontend/dist").is_dir():
    app.mount("/", StaticFiles(directory="frontend/dist", html=True))
