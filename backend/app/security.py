"""Session authentication and centralized live membership/object authorization."""
import base64
from contextlib import contextmanager
import hashlib
import hmac
import secrets
import time
from urllib.parse import urlsplit
from sqlalchemy import select, and_, or_
from sqlalchemy.orm import Session
from .db import write_transaction, schema_ready
from .models import User, UserSession, Membership, Contract, ContractParty, Assignment
from .queue import QueueError

COOKIE = "policyguard_session"


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def hash_password(password):
    salt = secrets.token_bytes(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600_000)
    return f"pbkdf2_sha256$600000${salt.hex()}${key.hex()}"


def verify_password(password, encoded):
    try:
        algorithm, iterations, salt, expected = encoded.split("$")
        if algorithm != "pbkdf2_sha256" or int(iterations) != 600_000:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations))
        return hmac.compare_digest(actual.hex(), expected)
    except (TypeError, ValueError):
        return False


def csrf_for(token):
    return hmac.new(token.encode(), b"PolicyGuard session CSRF v1", hashlib.sha256).hexdigest()


def make_stateless_token(email: str, expires_at: float, secret: str) -> str:
    raw = f"{email}|{int(expires_at)}".encode()
    body = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    sig = hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()
    return f"st1.{body}.{sig}"


def verify_stateless_token(token: str, secret: str) -> tuple[str, float] | None:
    if not secret or not token.startswith("st1."):
        return None
    parts = token.split(".")
    if len(parts) != 3:
        return None
    _, body, sig = parts
    expected = hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        padded = body + "=" * (-len(body) % 4)
        email, exp_str = base64.urlsafe_b64decode(padded.encode()).decode().split("|", 1)
        exp = float(exp_str)
    except Exception:
        return None
    return (email, exp) if exp > time.time() else None


def check_origin(request):
    origin = request.headers.get("origin")
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise QueueError("origin_denied", 403)
    if origin and origin not in request.app.state.settings.allowed_origins:
        same_host = request.app.state.settings.allow_same_origin and urlsplit(origin).netloc == request.headers.get("host")
        if not same_host:
            raise QueueError("origin_denied", 403)


@contextmanager
def access(request, *, write=False):
    engine = request.app.state.engine
    if not schema_ready(engine):
        raise QueueError("migration_required", 503)
    check_origin(request)
    token = request.cookies.get(COOKIE, "")
    if len(token) < 32 or len(token) > 200:
        raise QueueError("login_required", 401)
    context = write_transaction(engine) if write else Session(engine)
    with context as session:
        auth = session.scalar(select(UserSession).where(UserSession.token_hash == digest(token),
            UserSession.revoked_at.is_(None), UserSession.expires_at > time.time()))
        if not auth and request.app.state.settings.allow_same_origin:
            verified = verify_stateless_token(token, request.app.state.settings.operator_token())
            if verified:
                email, exp = verified
                u = session.scalar(select(User).where(User.email == email))
                if u and u.active:
                    auth = UserSession(user_id=u.id, token_hash=digest(token), csrf_hash=digest(csrf_for(token)), expires_at=exp)
        user = session.get(User, auth.user_id) if auth else None
        if not user or not user.active:
            raise QueueError("session_expired", 401)
        if write and not hmac.compare_digest(auth.csrf_hash, digest(request.headers.get("x-csrf-token", ""))):
            raise QueueError("csrf_required", 403)
        yield session, user, auth


def member(session, user_id, organization_id, *, admin=False):
    row = session.scalar(select(Membership).where(Membership.user_id == user_id,
        Membership.organization_id == organization_id, Membership.active.is_(True)))
    if not row:
        raise QueueError("not_found", 404)
    if admin and row.role != "org_admin":
        raise QueueError("administrator_required", 403)
    return row


def visible_contract_ids(session, user_id):
    return select(ContractParty.contract_id).join(Membership,
        Membership.organization_id == ContractParty.organization_id).outerjoin(Assignment,
        and_(Assignment.party_id == ContractParty.id, Assignment.user_id == user_id)).where(
        Membership.user_id == user_id, Membership.active.is_(True),
        or_(Membership.role == "org_admin", and_(ContractParty.accepted.is_(True), Assignment.id.is_not(None))))


def contract_access(session, user_id, contract_id, *, write=False, active=False):
    contract = session.scalar(select(Contract).where(Contract.id == contract_id,
        Contract.id.in_(visible_contract_ids(session, user_id))))
    if not contract:
        raise QueueError("not_found", 404)
    parties = list(session.scalars(select(ContractParty).where(ContractParty.contract_id == contract.id)))
    if active and (len(parties) != 2 or not all(p.accepted for p in parties)):
        raise QueueError("counterparty_acceptance_required", 409)
    if write:
        permitted = False
        for party in parties:
            membership = session.scalar(select(Membership).where(Membership.user_id == user_id,
                Membership.organization_id == party.organization_id, Membership.active.is_(True)))
            if not membership:
                continue
            if membership.role == "org_admin":
                permitted = True
            elif membership.role == "reviewer" and party.accepted:
                permitted |= session.scalar(select(Assignment.id).where(Assignment.party_id == party.id,
                    Assignment.user_id == user_id, Assignment.role.in_(["reviewer", "approver"]))) is not None
        if not permitted:
            raise QueueError("reviewer_required", 403)
    return contract, parties


def may_read_shared_profile(session, user_id, organization_id):
    own = session.scalar(select(Membership.id).where(Membership.user_id == user_id,
        Membership.organization_id == organization_id, Membership.active.is_(True)))
    if own:
        return True
    candidates = session.scalars(select(ContractParty.contract_id).where(
        ContractParty.organization_id == organization_id, ContractParty.accepted.is_(True),
        ContractParty.contract_id.in_(visible_contract_ids(session, user_id))))
    return any(all(p.accepted for p in session.scalars(select(ContractParty).where(
        ContractParty.contract_id == contract_id))) for contract_id in candidates)
