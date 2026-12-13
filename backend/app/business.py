"""Authenticated company and individual-contract workspaces."""
from collections import deque
import hmac
import json
import secrets
import threading
import time
from uuid import UUID
from fastapi import APIRouter, Request, Response
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from . import security as sec
from .business_schemas import (Login, OrganizationCreate, ProfileUpdate, EmployeeInput, OfficeInput,
    MembershipInput, MembershipChange, ContractInput, AssignmentInput, CloudPermission, SharedProfile)
from .db import write_transaction, schema_ready
from .models import (User, UserSession, Organization, Membership, ProfileVersion, Office, Employee,
    Contract, ContractParty, Assignment, RegistrationEvidence)
from .queue import QueueError

router = APIRouter(prefix="/api/v1")


def org_view(org):
    return {"id": org.id, "slug": org.slug, "name": org.name, "industry": org.industry, "cloud_allowed": org.cloud_allowed}


def user_view(user):
    return {"id": user.id, "email": user.email, "display_name": user.display_name}


def latest_profile(session, org_id):
    row = session.scalar(select(ProfileVersion).where(ProfileVersion.organization_id == org_id)
        .order_by(ProfileVersion.version.desc()).limit(1))
    if not row:
        raise QueueError("profile_missing", 409)
    return row


def own_admin(session, user_id, org_id):
    return session.scalar(select(Membership.id).where(Membership.user_id == user_id,
        Membership.organization_id == org_id, Membership.active.is_(True), Membership.role == "org_admin")) is not None


def profile_view(session, user_id, org):
    if not sec.may_read_shared_profile(session, user_id, org.id):
        raise QueueError("not_found", 404)
    profile = latest_profile(session, org.id)
    admin = own_admin(session, user_id, org.id)
    fields = {k: v for k, v in profile.shared_fields.items() if k in SharedProfile.model_fields}
    fields.setdefault("legal_name", org.name)
    employees = []
    for employee in session.scalars(select(Employee).where(Employee.organization_id == org.id).order_by(Employee.name)):
        item = {"id": employee.id, "name": employee.name, "job_title": employee.job_title,
                "office_id": employee.office_id, "shared": employee.shared_fields}
        if admin or employee.user_id == user_id:
            item.update(private=employee.private_fields, user_id=employee.user_id)
        employees.append(item)
    result = {"organization": org_view(org), "version": profile.version, "profile_version_id": profile.id,
        "shared": fields, "can_manage": admin, "employees": employees,
        "offices": [{"id": o.id, "label": o.label, "official_address": o.official_address} for o in
            session.scalars(select(Office).where(Office.organization_id == org.id).order_by(Office.label))],
        "registration_evidence": [{"id": e.id, "status": e.status} for e in session.scalars(
            select(RegistrationEvidence).where(RegistrationEvidence.organization_id == org.id))],
        "registration_notice": "Evidence review is not government verification."}
    if admin:
        result["private"] = profile.private_fields
    return result


def contract_view(session, user_id, contract, parties):
    items = []
    for party in sorted(parties, key=lambda p: p.side):
        org = session.get(Organization, party.organization_id)
        assignments = list(session.scalars(select(Assignment).where(Assignment.party_id == party.id)))
        items.append({"id": party.id, "organization": org_view(org), "side": party.side,
            "accepted": party.accepted, "cloud_allowed": party.cloud_allowed,
            "can_manage": own_admin(session, user_id, org.id),
            "assignments": [{"id": a.id, "user_id": a.user_id, "role": a.role,
                "display_name": session.get(User, a.user_id).display_name} for a in assignments]})
    return {"id": contract.id, "title": contract.title, "category": contract.category,
        "project_site": contract.project_site, "avatar_id": contract.avatar_id,
        "avatar_color": ["#235f4f", "#3e5379", "#655275", "#665c3a", "#8b4f46", "#276272"][int(sec.digest(contract.avatar_id)[:4], 16) % 6],
        "cloud_allowed": contract.cloud_allowed,
        "parties": items, "state": "active" if len(parties) == 2 and all(p.accepted for p in parties) else "invited"}


@router.post("/auth/login")
def login(data: Login, request: Request, response: Response):
    sec.check_origin(request)
    if not schema_ready(request.app.state.engine):
        raise QueueError("migration_required", 503)
    # Bound local password work. This is process-local throttling, not an internet deployment defence.
    with request.app.state.login_lock:
        attempts = request.app.state.login_attempts
        now = time.monotonic()
        while attempts and attempts[0] < now - 300:
            attempts.popleft()
        if len(attempts) >= 30:
            raise QueueError("login_rate_limited", 429)
        attempts.append(now)
    engine = request.app.state.engine
    with Session(engine) as session:
        user = session.scalar(select(User).where(User.email == data.email.strip().lower()))
        encoded = user.password_hash if user else request.app.state.dummy_password_hash
        user_id = user.id if user else None
        valid = sec.verify_password(data.password, encoded)
    if not valid or not user_id:
        raise QueueError("invalid_credentials", 401)
    expiry = time.time() + request.app.state.settings.session_hours * 3600
    if request.app.state.settings.allow_same_origin:
        token = sec.make_stateless_token(data.email.strip().lower(), expiry, request.app.state.settings.operator_token())
    else:
        token = secrets.token_urlsafe(48)
    csrf = sec.csrf_for(token)
    with write_transaction(engine) as session:
        user = session.get(User, user_id)
        if not user.active or not hmac.compare_digest(user.password_hash, encoded):
            raise QueueError("invalid_credentials", 401)
        previous = request.cookies.get(sec.COOKIE)
        if previous:
            old = session.scalar(select(UserSession).where(UserSession.token_hash == sec.digest(previous)))
            if old:
                old.revoked_at = time.time()
        session.add(UserSession(user_id=user.id, token_hash=sec.digest(token), csrf_hash=sec.digest(csrf), expires_at=expiry))
        result = {"user": user_view(user), "csrf_token": csrf, "expires_at": expiry}
    response.set_cookie(sec.COOKIE, token, httponly=True, secure=request.app.state.settings.secure_cookie,
        samesite="strict", max_age=request.app.state.settings.session_hours * 3600, path="/api")
    return result


@router.get("/auth/demo-logins")
def demo_logins(request: Request):
    sec.check_origin(request)
    settings = request.app.state.settings
    if not (settings.dev_mode and settings.allow_same_origin):
        return []
    path = settings.data_dir / "development.json"
    if not path.is_file():
        return []
    users = json.loads(path.read_text(encoding="utf-8")).get("users", {})
    labels = [("Demo Cedar School", "demo-school@example.test"), ("Demo Blue Bus", "demo-transport@example.test")]
    return [{"name": name, "email": email, "password": users[email]} for name, email in labels if users.get(email)]


@router.get("/auth/me")
def me(request: Request):
    with sec.access(request) as (session, user, auth):
        memberships = list(session.scalars(select(Membership).where(Membership.user_id == user.id, Membership.active.is_(True))))
        return {"user": user_view(user), "csrf_token": sec.csrf_for(request.cookies[sec.COOKIE]), "expires_at": auth.expires_at,
            "memberships": [{"id": m.id, "role": m.role, "organization": org_view(session.get(Organization, m.organization_id))} for m in memberships]}


@router.post("/auth/logout")
def logout(request: Request, response: Response):
    with sec.access(request, write=True) as (_, _, auth):
        auth.revoked_at = time.time()
    response.delete_cookie(sec.COOKIE, path="/api", httponly=True, samesite="strict", secure=request.app.state.settings.secure_cookie)
    return {"logged_out": True}


@router.get("/organizations")
def organizations(request: Request):
    with sec.access(request) as (session, user, _):
        return [org_view(o) for o in session.scalars(select(Organization).join(Membership).where(
            Membership.user_id == user.id, Membership.active.is_(True)).order_by(Organization.name))]


@router.post("/organizations", status_code=201)
def create_organization(data: OrganizationCreate, request: Request):
    with sec.access(request, write=True) as (session, user, _):
        if session.scalar(select(Organization.id).where(Organization.slug == data.slug)):
            raise QueueError("organization_slug_unavailable", 409)
        org = Organization(**data.model_dump())
        session.add(org)
        session.flush()
        session.add(Membership(user_id=user.id, organization_id=org.id, role="org_admin"))
        session.add(ProfileVersion(organization_id=org.id, version=1, shared_fields={"legal_name": org.name}, private_fields={}))
        return org_view(org)


@router.get("/organizations/{organization_id}/profile")
def get_profile(organization_id: UUID, request: Request):
    with sec.access(request) as (session, user, _):
        org = session.get(Organization, str(organization_id))
        if not org:
            raise QueueError("not_found", 404)
        return profile_view(session, user.id, org)


@router.put("/organizations/{organization_id}/profile")
def update_profile(organization_id: UUID, data: ProfileUpdate, request: Request):
    with sec.access(request, write=True) as (session, user, _):
        org_id = str(organization_id)
        sec.member(session, user.id, org_id, admin=True)
        current = latest_profile(session, org_id)
        if current.version != data.expected_version:
            raise QueueError("profile_version_conflict", 409)
        session.add(ProfileVersion(organization_id=org_id, version=current.version + 1,
            shared_fields=data.shared.model_dump(), private_fields=data.private.model_dump()))
        session.flush()
        return profile_view(session, user.id, session.get(Organization, org_id))


@router.put("/organizations/{organization_id}/cloud-permission")
def org_cloud(organization_id: UUID, data: CloudPermission, request: Request):
    with sec.access(request, write=True) as (session, user, _):
        sec.member(session, user.id, str(organization_id), admin=True)
        org = session.get(Organization, str(organization_id))
        org.cloud_allowed = data.allowed
        return org_view(org)


@router.post("/organizations/{organization_id}/offices", status_code=201)
def office(organization_id: UUID, data: OfficeInput, request: Request):
    with sec.access(request, write=True) as (session, user, _):
        org_id = str(organization_id)
        sec.member(session, user.id, org_id, admin=True)
        row = session.scalar(select(Office).where(Office.organization_id == org_id, Office.label == data.label))
        if row:
            row.official_address = data.official_address
        else:
            session.add(Office(organization_id=org_id, **data.model_dump()))
        session.flush()
        return profile_view(session, user.id, session.get(Organization, org_id))


def save_employee(session, user_id, org_id, data, employee_id=None):
    sec.member(session, user_id, org_id, admin=True)
    if data.user_id:
        sec.member(session, str(data.user_id), org_id)
    if data.office_id:
        office = session.get(Office, str(data.office_id))
        if not office or office.organization_id != org_id:
            raise QueueError("office_not_found", 404)
    employee = session.get(Employee, employee_id) if employee_id else Employee(organization_id=org_id)
    if not employee or employee.organization_id != org_id:
        raise QueueError("not_found", 404)
    employee.name, employee.job_title = data.name, data.job_title
    employee.user_id = str(data.user_id) if data.user_id else None
    employee.office_id = str(data.office_id) if data.office_id else None
    employee.shared_fields, employee.private_fields = data.shared.model_dump(), data.private.model_dump()
    session.add(employee)
    session.flush()
    return {"id": employee.id}


@router.post("/organizations/{organization_id}/employees", status_code=201)
def add_employee(organization_id: UUID, data: EmployeeInput, request: Request):
    with sec.access(request, write=True) as (session, user, _):
        return save_employee(session, user.id, str(organization_id), data)


@router.put("/organizations/{organization_id}/employees/{employee_id}")
def edit_employee(organization_id: UUID, employee_id: UUID, data: EmployeeInput, request: Request):
    with sec.access(request, write=True) as (session, user, _):
        return save_employee(session, user.id, str(organization_id), data, str(employee_id))


@router.get("/organizations/{organization_id}/memberships")
def list_members(organization_id: UUID, request: Request):
    with sec.access(request) as (session, user, _):
        sec.member(session, user.id, str(organization_id), admin=True)
        return [{"id": m.id, "user": user_view(session.get(User, m.user_id)), "role": m.role, "active": m.active}
            for m in session.scalars(select(Membership).where(Membership.organization_id == str(organization_id)))]


@router.post("/organizations/{organization_id}/memberships", status_code=201)
def add_member(organization_id: UUID, data: MembershipInput, request: Request):
    # Hash outside the write lock. Never reset an existing account's password.
    with sec.access(request, write=True) as (session, user, _):
        sec.member(session, user.id, str(organization_id), admin=True)
    hashed = sec.hash_password(data.initial_password) if data.initial_password else None
    with sec.access(request, write=True) as (session, user, _):
        org_id = str(organization_id)
        sec.member(session, user.id, org_id, admin=True)
        target = session.scalar(select(User).where(User.email == data.email.lower()))
        if not target:
            if not hashed:
                raise QueueError("initial_password_required", 422)
            target = User(email=data.email.lower(), display_name=data.display_name, password_hash=hashed)
            session.add(target)
            session.flush()
        if session.scalar(select(Membership.id).where(Membership.user_id == target.id, Membership.organization_id == org_id)):
            raise QueueError("membership_exists", 409)
        row = Membership(user_id=target.id, organization_id=org_id, role=data.role)
        session.add(row)
        session.flush()
        return {"id": row.id, "user_id": target.id}


@router.put("/organizations/{organization_id}/memberships/{membership_id}")
def change_member(organization_id: UUID, membership_id: UUID, data: MembershipChange, request: Request):
    with sec.access(request, write=True) as (session, user, _):
        org_id = str(organization_id)
        sec.member(session, user.id, org_id, admin=True)
        row = session.get(Membership, str(membership_id))
        if not row or row.organization_id != org_id:
            raise QueueError("not_found", 404)
        if row.active and row.role == "org_admin" and (not data.active or data.role != "org_admin"):
            admins = session.scalar(select(func.count()).select_from(Membership).where(
                Membership.organization_id == org_id, Membership.active.is_(True), Membership.role == "org_admin"))
            if admins <= 1:
                raise QueueError("last_administrator_required", 409)
        row.role, row.active = data.role, data.active
        # Revocation removes assignments too: rejoining never silently restores access/approval authority.
        if not data.active:
            for assignment in session.scalars(select(Assignment).join(ContractParty).where(
                Assignment.user_id == row.user_id, ContractParty.organization_id == org_id)):
                session.delete(assignment)
        return {"id": row.id, "role": row.role, "active": row.active}


@router.get("/contracts")
def list_contracts(request: Request):
    with sec.access(request) as (session, user, _):
        contracts = session.scalars(select(Contract).where(Contract.id.in_(sec.visible_contract_ids(session, user.id)))
            .order_by(Contract.created_at.desc()))
        return [contract_view(session, user.id, c, list(session.scalars(select(ContractParty).where(ContractParty.contract_id == c.id)))) for c in contracts]


@router.post("/contracts", status_code=201)
def create_contract(data: ContractInput, request: Request):
    with sec.access(request, write=True) as (session, user, _):
        org_id = str(data.organization_id)
        sec.member(session, user.id, org_id, admin=True)
        counterparty = session.scalar(select(Organization).where(Organization.slug == data.counterparty_slug))
        if not counterparty or counterparty.id == org_id:
            raise QueueError("counterparty_unavailable", 422)
        contract = Contract(title=data.title, category=data.category, project_site=data.project_site)
        session.add(contract)
        session.flush()
        parties = [ContractParty(contract_id=contract.id, organization_id=org_id, side="a", accepted=True),
            ContractParty(contract_id=contract.id, organization_id=counterparty.id, side="b", accepted=False)]
        session.add_all(parties)
        session.flush()
        return contract_view(session, user.id, contract, parties)


@router.get("/contracts/{contract_id}")
def get_contract(contract_id: UUID, request: Request):
    with sec.access(request) as (session, user, _):
        contract, parties = sec.contract_access(session, user.id, str(contract_id))
        return contract_view(session, user.id, contract, parties)


def manage_party(session, user_id, contract_id, party_id):
    contract, parties = sec.contract_access(session, user_id, contract_id)
    party = next((p for p in parties if p.id == party_id), None)
    if not party:
        raise QueueError("not_found", 404)
    sec.member(session, user_id, party.organization_id, admin=True)
    return contract, parties, party


@router.post("/contracts/{contract_id}/parties/{party_id}/accept")
def accept_party(contract_id: UUID, party_id: UUID, request: Request):
    with sec.access(request, write=True) as (session, user, _):
        contract, parties, party = manage_party(session, user.id, str(contract_id), str(party_id))
        party.accepted = True
        return contract_view(session, user.id, contract, parties)


@router.put("/contracts/{contract_id}/parties/{party_id}/cloud-permission")
def party_cloud(contract_id: UUID, party_id: UUID, data: CloudPermission, request: Request):
    with sec.access(request, write=True) as (session, user, _):
        contract, parties, party = manage_party(session, user.id, str(contract_id), str(party_id))
        party.cloud_allowed = data.allowed
        contract.cloud_allowed = len(parties) == 2 and all(p.accepted and p.cloud_allowed for p in parties)
        return contract_view(session, user.id, contract, parties)


@router.post("/contracts/{contract_id}/parties/{party_id}/assignments", status_code=201)
def assign(contract_id: UUID, party_id: UUID, data: AssignmentInput, request: Request):
    with sec.access(request, write=True) as (session, user, _):
        _, _, party = manage_party(session, user.id, str(contract_id), str(party_id))
        if not party.accepted:
            raise QueueError("party_acceptance_required", 409)
        membership = sec.member(session, str(data.user_id), party.organization_id)
        if data.role in {"reviewer", "approver"} and membership.role == "viewer":
            raise QueueError("viewer_cannot_review_or_approve", 403)
        row = session.scalar(select(Assignment).where(Assignment.party_id == party.id,
            Assignment.user_id == str(data.user_id), Assignment.role == data.role))
        if not row:
            row = Assignment(party_id=party.id, user_id=str(data.user_id), role=data.role)
            session.add(row)
            session.flush()
        return {"id": row.id, "role": row.role, "user_id": row.user_id}


@router.delete("/contracts/{contract_id}/parties/{party_id}/assignments/{assignment_id}")
def unassign(contract_id: UUID, party_id: UUID, assignment_id: UUID, request: Request):
    with sec.access(request, write=True) as (session, user, _):
        _, _, party = manage_party(session, user.id, str(contract_id), str(party_id))
        row = session.get(Assignment, str(assignment_id))
        if not row or row.party_id != party.id:
            raise QueueError("not_found", 404)
        session.delete(row)
        return {"removed": True}


def install(app, settings):
    app.state.settings = settings
    app.state.login_lock = threading.Lock()
    app.state.login_attempts = deque()
    app.state.dummy_password_hash = sec.hash_password(secrets.token_urlsafe(32))
    app.include_router(router)

    @app.middleware("http")
    async def private_responses(request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/v1"):
            response.headers["Cache-Control"] = "no-store"
            response.headers["X-Content-Type-Options"] = "nosniff"
        return response
