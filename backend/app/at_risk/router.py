"""HTTP endpoints for the At-Risk Students section."""
from datetime import date
import time
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from .. import queue, security as sec
from ..db import at_risk_ready
from ..models import AtRiskCase, AtRiskConfig, AtRiskRun
from ..queue import QueueError
from .config import AtRiskConfigData, secret_status
from .service import (REVIEWER_ROLES, case_view, enqueue, latest_run_id, load_config, role, run_job, run_view, send_case)

router = APIRouter(prefix="/api/v1/organizations/{organization_id}/at-risk", tags=["at-risk"])


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SettingsUpdate(Strict):
    expected_version: int = Field(ge=0)
    config: AtRiskConfigData


class RunCreate(Strict):
    trigger: Literal["manual", "message"] = "manual"
    message: str = Field(default="", max_length=4000)
    idempotency_key: str = Field(default="", max_length=100)


class DraftEdit(Strict):
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=4000)
    review_note: str = Field(default="", max_length=1000)


class RejectInput(Strict):
    review_note: str = Field(default="", max_length=1000)


def _require_ready(request: Request):
    if not at_risk_ready(request.app.state.engine):
        raise QueueError("migration_required", 503)


def _require_reviewer(session, user_id, org_id):
    user_role = role(session, user_id, org_id)
    if not user_role:
        raise QueueError("not_found", 404)
    if user_role not in REVIEWER_ROLES:
        raise QueueError("reviewer_required", 403)
    return user_role


@router.get("/settings")
def get_settings(organization_id: UUID, request: Request):
    _require_ready(request)
    org_id = str(organization_id)
    with sec.access(request) as (session, user, _):
        membership = sec.member(session, user.id, org_id)
        config, row = load_config(session, org_id)
        return {
            "version": row.version if row else 0,
            "config": config.model_dump(mode="json"),
            "secrets": secret_status(),
            "can_manage": membership.role == "org_admin",
            "can_review": membership.role in REVIEWER_ROLES,
        }


@router.put("/settings")
def update_settings(organization_id: UUID, data: SettingsUpdate, request: Request):
    _require_ready(request)
    org_id = str(organization_id)
    with sec.access(request, write=True) as (session, user, _):
        sec.member(session, user.id, org_id, admin=True)
        row = session.scalar(select(AtRiskConfig).where(AtRiskConfig.organization_id == org_id))
        current_version = row.version if row else 0
        if current_version != data.expected_version:
            raise QueueError("settings_version_conflict", 409)
        now = time.time()
        payload = data.config.model_dump(mode="json")
        if row:
            row.config = payload
            row.version = current_version + 1
            row.updated_by = user.id
            row.updated_at = now
        else:
            row = AtRiskConfig(organization_id=org_id, config=payload, version=1, updated_by=user.id, updated_at=now)
            session.add(row)
        session.flush()
        return {
            "version": row.version,
            "config": data.config.model_dump(mode="json"),
            "secrets": secret_status(),
            "can_manage": True,
            "can_review": True,
        }


@router.get("/runs")
def list_runs(organization_id: UUID, request: Request, limit: int = Query(default=20, ge=1, le=100)):
    _require_ready(request)
    org_id = str(organization_id)
    with sec.access(request) as (session, user, _):
        sec.member(session, user.id, org_id)
        rows = session.scalars(select(AtRiskRun).where(AtRiskRun.organization_id == org_id)
                               .order_by(AtRiskRun.created_at.desc()).limit(limit)).all()
        return [run_view(session, r) for r in rows]


def drain_inline(engine, settings):
    owner = f"inline-{uuid4()}"
    if not queue.acquire_worker(engine, owner, settings.lease_seconds):
        return
    try:
        while True:
            job = queue.claim(engine, owner, settings.lease_seconds)
            if not job:
                break
            if job.kind == "at_risk.run":
                run_job(engine, settings, owner, job.id)
    finally:
        queue.release_worker(engine, owner)


@router.post("/runs", status_code=201)
def create_run(organization_id: UUID, data: RunCreate, request: Request):
    _require_ready(request)
    org_id = str(organization_id)
    key = data.idempotency_key.strip() or f"{data.trigger}:{uuid4()}"
    with sec.access(request, write=True) as (session, user, _):
        sec.member(session, user.id, org_id, admin=True)
        run, _ = enqueue(session, org_id, user.id, data.trigger, data.message, key, date.today().isoformat())
        run_id = run.id
        initial = run_view(session, run, detail=True)
    if request.app.state.settings.inline_worker:
        drain_inline(request.app.state.engine, request.app.state.settings)
        with sec.access(request) as (session, _, _):
            return run_view(session, session.get(AtRiskRun, run_id), detail=True)
    return initial


@router.get("/runs/{run_id}")
def get_run(organization_id: UUID, run_id: UUID, request: Request):
    _require_ready(request)
    org_id = str(organization_id)
    with sec.access(request) as (session, user, _):
        sec.member(session, user.id, org_id)
        run = session.get(AtRiskRun, str(run_id))
        if not run or run.organization_id != org_id:
            raise QueueError("not_found", 404)
        return run_view(session, run, detail=True)


@router.get("/cases")
def list_cases(
    organization_id: UUID,
    request: Request,
    run_id: str | None = Query(default=None),
    reason: Literal["behaviour", "attendance", "cgpa"] | None = Query(default=None),
    level: Literal["high", "medium", "low"] | None = Query(default=None),
    state: Literal["pending_review", "approved", "sending", "sent", "failed", "rejected", "skipped"] | None = Query(default=None),
    history: bool = Query(default=False),
    limit: int = Query(default=250, ge=1, le=500),
):
    _require_ready(request)
    org_id = str(organization_id)
    with sec.access(request) as (session, user, _):
        sec.member(session, user.id, org_id)
        config, _ = load_config(session, org_id)
        query = select(AtRiskCase).where(AtRiskCase.organization_id == org_id)
        effective_run = run_id
        if history:
            query = query.where(AtRiskCase.state.in_(("sent", "failed", "rejected", "skipped")))
        elif not effective_run and state != "pending_review":
            effective_run = latest_run_id(session, org_id)
            if not effective_run:
                return {"run_id": None, "cases": []}
        if effective_run:
            query = query.where(AtRiskCase.run_id == effective_run)
        if reason:
            query = query.where(AtRiskCase.reason == reason)
        if level:
            query = query.where(AtRiskCase.level == level)
        if state:
            query = query.where(AtRiskCase.state == state)
        order = AtRiskCase.sent_at.desc() if history else AtRiskCase.created_at.desc()
        rows = session.scalars(query.order_by(order, AtRiskCase.student_ref, AtRiskCase.reason).limit(limit)).all()
        return {"run_id": effective_run, "cases": [case_view(c, config.rules.level_names) for c in rows]}


@router.put("/cases/{case_id}")
def edit_case(organization_id: UUID, case_id: UUID, data: DraftEdit, request: Request):
    _require_ready(request)
    org_id = str(organization_id)
    with sec.access(request, write=True) as (session, user, _):
        _require_reviewer(session, user.id, org_id)
        case = session.get(AtRiskCase, str(case_id))
        if not case or case.organization_id != org_id:
            raise QueueError("not_found", 404)
        if case.state not in ("pending_review", "failed"):
            raise QueueError("case_not_editable", 409)
        case.subject = " ".join(data.subject.split())
        case.body = data.body.replace("\r\n", "\n").strip()
        case.review_note = data.review_note.strip()
        case.edited = True
        case.updated_at = time.time()
        config, _ = load_config(session, org_id)
        return case_view(case, config.rules.level_names)


@router.post("/cases/{case_id}/approve")
def approve_case(organization_id: UUID, case_id: UUID, request: Request):
    _require_ready(request)
    org_id = str(organization_id)
    with sec.access(request, write=True) as (session, user, _):
        _require_reviewer(session, user.id, org_id)
        user_id = user.id
    cid, _ = send_case(request.app.state.engine, request.app.state.settings, org_id, str(case_id), user_id)
    with sec.access(request) as (session, _, _):
        config, _ = load_config(session, org_id)
        return case_view(session.get(AtRiskCase, cid), config.rules.level_names)


@router.post("/cases/{case_id}/reject")
def reject_case(organization_id: UUID, case_id: UUID, data: RejectInput, request: Request):
    _require_ready(request)
    org_id = str(organization_id)
    with sec.access(request, write=True) as (session, user, _):
        _require_reviewer(session, user.id, org_id)
        case = session.get(AtRiskCase, str(case_id))
        if not case or case.organization_id != org_id:
            raise QueueError("not_found", 404)
        if case.state not in ("pending_review", "failed"):
            raise QueueError("case_not_rejectable", 409)
        now = time.time()
        case.state = "rejected"
        case.review_note = data.review_note.strip()
        case.reviewed_by = user.id
        case.reviewed_at = now
        case.updated_at = now
        config, _ = load_config(session, org_id)
        return case_view(case, config.rules.level_names)
