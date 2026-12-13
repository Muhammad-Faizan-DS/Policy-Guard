"""Vercel Serverless FastAPI entrypoint for PolicyGuard AI & SSA At-Risk Student Agent.

Bootstraps an isolated SQLite workspace in /tmp with the 60 fictional test students
and demo accounts so every screen works out-of-the-box on Vercel Fluid Compute.
"""
from datetime import date
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import types
import uuid

from pydantic import SecretStr

BACKEND_DIR = Path(__file__).resolve().parent
REPO_ROOT = BACKEND_DIR.parent

if (REPO_ROOT / "backend" / "app").is_dir():
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
else:
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))
    pkg = types.ModuleType("backend")
    pkg.__path__ = [str(BACKEND_DIR)]
    sys.modules.setdefault("backend", pkg)

from sqlalchemy import select
from backend.app.at_risk.router import drain_inline
from backend.app.at_risk.service import enqueue
from backend.app.db import at_risk_ready, make_engine, write_transaction
from backend.app.main import create_app
from backend.app.manage import migrate, seed
from backend.app.models import AtRiskRun, Membership, Office, Organization, ProfileVersion, User
from backend.app import security as sec
from backend.app.settings import Settings

RUNTIME_DIR = Path(os.environ.get("PG_DATA_DIR") or (Path(tempfile.gettempdir()) / "policyguard-vercel-v3"))
DEMO_TOKEN = os.environ.get("PG_DEV_TOKEN") or "VercelDemoOperatorToken-PolicyGuard-2026-LocalFixture"
DEMO_USERS = {
    "demo-school@example.test": os.environ.get("PG_DEMO_SCHOOL_PASSWORD") or "PolicyGuard-School-2026!",
    "demo-transport@example.test": os.environ.get("PG_DEMO_TRANSPORT_PASSWORD") or "PolicyGuard-Bus-2026!",
    "demo-hotel@example.test": os.environ.get("PG_DEMO_HOTEL_PASSWORD") or "PolicyGuard-Hotel-2026!",
}

_BOOT_LOCK = threading.Lock()


def _det_id(kind: str, key: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"policyguard.vercel.{kind}.{key}"))


def _preseed_deterministic(engine):
    fixtures = [
        ("demo-school", "Demo Cedar School", "education"),
        ("demo-transport", "Demo Blue Bus", "transport"),
        ("demo-hotel", "Demo Garden Hotel", "hospitality"),
    ]
    with write_transaction(engine) as session:
        for slug, name, industry in fixtures:
            email = slug + "@example.test"
            user = session.scalar(select(User).where(User.email == email))
            if not user:
                user = User(
                    id=_det_id("user", email),
                    email=email,
                    display_name=name + " administrator",
                    password_hash=sec.hash_password(DEMO_USERS[email]),
                )
                session.add(user)
                session.flush()
            org = session.scalar(select(Organization).where(Organization.slug == slug))
            if not org:
                org = Organization(id=_det_id("org", slug), slug=slug, name=name, industry=industry)
                session.add(org)
                session.flush()
                session.add(ProfileVersion(
                    id=_det_id("profile", slug), organization_id=org.id, version=1,
                    shared_fields={"fictional": True, "name": name}, private_fields={},
                ))
                session.add(Office(
                    id=_det_id("office", slug), organization_id=org.id,
                    label="Demo office", official_address="Fictional address for local testing",
                ))
            if not session.scalar(select(Membership).where(Membership.user_id == user.id, Membership.organization_id == org.id)):
                session.add(Membership(
                    id=_det_id("membership", slug), user_id=user.id, organization_id=org.id, role="org_admin",
                ))


def _bootstrap(settings: Settings):
    with _BOOT_LOCK:
        RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
        creds_path = RUNTIME_DIR / "development.json"
        if not creds_path.is_file():
            creds_path.write_text(json.dumps({
                "development_only": True,
                "operator_token": DEMO_TOKEN,
                "users": DEMO_USERS,
            }, indent=2), encoding="utf-8")
        engine = make_engine(settings)
        try:
            if not at_risk_ready(engine):
                migrate(engine)
            _preseed_deterministic(engine)
            seed(settings, engine)
            with write_transaction(engine) as session:
                has_run = session.scalar(select(AtRiskRun.id).limit(1))
                if not has_run:
                    org = session.scalar(select(Organization).where(Organization.slug == "demo-school"))
                    user = session.scalar(select(User).where(User.email == "demo-school@example.test"))
                    if org and user:
                        enqueue(
                            session, org.id, user.id, "message",
                            "11 students in your class are at risk",
                            "vercel-initial-seed", date.today().isoformat(),
                        )
            drain_inline(engine, settings)
        finally:
            engine.dispose()


_settings = Settings(
    data_dir=RUNTIME_DIR,
    dev_mode=True,
    dev_token=SecretStr(DEMO_TOKEN),
    offline=True,
    secure_cookie=os.environ.get("VERCEL") == "1",
    allow_same_origin=True,
    inline_worker=True,
)
_bootstrap(_settings)
app = create_app(_settings)
