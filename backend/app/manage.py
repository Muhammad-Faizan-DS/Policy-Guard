"""Explicit migrations and idempotent, fictional development seed."""
import argparse
import hashlib
import json
import os
import secrets
from alembic import command
from alembic.config import Config
from sqlalchemy import select
from .settings import alembic_ini_path, load_settings
from .db import make_engine, schema_ready, write_transaction
from .models import User, Organization, Membership, ProfileVersion, Office, Contract, ContractParty


def migrate(engine):
    config = Config(str(alembic_ini_path()))
    config.attributes["engine"] = engine
    command.upgrade(config, "head")


def seed(settings, engine):
    if not settings.dev_mode:
        raise ValueError("Seed requires PG_DEV_MODE=true; never use these records in production")
    if not schema_ready(engine):
        raise ValueError("Run migrate first")
    credentials_path = settings.data_dir / "development.json"
    fixtures = [("demo-school", "Demo Cedar School", "education"),
                ("demo-transport", "Demo Blue Bus", "transport"),
                ("demo-hotel", "Demo Garden Hotel", "hospitality")]
    if not credentials_path.exists():
        credentials = {"development_only": True, "operator_token": secrets.token_urlsafe(32),
                       "users": {slug + "@example.test": secrets.token_urlsafe(20) for slug, _, _ in fixtures}}
        # Exclusive creation preserves existing credentials on repeated seed runs.
        descriptor = os.open(credentials_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            json.dump(credentials, output, indent=2)
    credentials = json.loads(credentials_path.read_text(encoding="utf-8"))
    with write_transaction(engine) as session:
        organizations = []
        for slug, name, industry in fixtures:
            email = slug + "@example.test"
            user = session.scalar(select(User).where(User.email == email))
            if not user:
                salt = secrets.token_bytes(16)
                digest = hashlib.pbkdf2_hmac("sha256", credentials["users"][email].encode(), salt, 600_000)
                user = User(email=email, display_name=name + " administrator",
                            password_hash=f"pbkdf2_sha256$600000${salt.hex()}${digest.hex()}")
                session.add(user)
                session.flush()
            org = session.scalar(select(Organization).where(Organization.slug == slug))
            if not org:
                org = Organization(slug=slug, name=name, industry=industry)
                session.add(org)
                session.flush()
                session.add(ProfileVersion(organization_id=org.id, version=1,
                                            shared_fields={"fictional": True, "name": name}, private_fields={}))
                session.add(Office(organization_id=org.id, label="Demo office", official_address="Fictional address for local testing"))
            if not session.scalar(select(Membership).where(Membership.user_id == user.id, Membership.organization_id == org.id)):
                session.add(Membership(user_id=user.id, organization_id=org.id, role="org_admin"))
            organizations.append(org)
        # Fixed fixture UUID makes repeated seed runs safe without title uniqueness.
        contract_id = "f628b85e-7f01-43d3-9cd1-bf533fce3c2a"
        if not session.get(Contract, contract_id):
            contract = Contract(id=contract_id, title="Fictional school transport agreement", category="school_transport")
            session.add(contract)
            session.flush()
            for side, org in zip(("a", "b"), organizations[:2]):
                session.add(ContractParty(contract_id=contract.id, organization_id=org.id, side=side, accepted=True))
    return credentials_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["migrate", "seed", "seed-demo"])
    args = parser.parse_args()
    settings = load_settings()
    engine = make_engine(settings)
    try:
        if args.action == "migrate":
            migrate(engine)
            print("Migration complete.")
        else:
            if args.action == "seed-demo":
                from .demo import seed_demo
                path = seed_demo(settings, engine)
            else:
                path = seed(settings, engine)
            print(f"Fictional development seed ready. Local-only credentials: {path}")
            print("Use these fictional accounts on the local login screen. Never share or commit this file.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
