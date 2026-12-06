"""Opt-in, idempotent fictional multi-industry demo; never resets existing records."""
import json
import os
import secrets
from uuid import uuid5, NAMESPACE_URL
from sqlalchemy import select
from .manage import seed
from .db import write_transaction
from .models import User, Organization, Membership, ProfileVersion, Office, Employee, Contract, ContractParty, Assignment
from .security import hash_password

SERVICES = [("construction", "Demo Brickworks"), ("plumbing", "Demo Clear Pipes"),
    ("electrical", "Demo Bright Circuit"), ("catering", "Demo Fresh Table"),
    ("events", "Demo Gather Events"), ("security", "Demo Safe Gate"), ("cleaning", "Demo Clean Rooms"),
    ("unrelated", "Demo Unrelated Company")]


def seed_demo(settings, engine):
    original = json.loads(seed(settings, engine).read_text(encoding="utf-8"))
    path = settings.data_dir / "demo-accounts.json"
    if not path.exists():
        credentials = {"fictional_only": True, "users": {**original["users"], **{
            f"demo-{category}@example.test": secrets.token_urlsafe(20) for category, _ in SERVICES}}}
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(credentials, handle, indent=2)
    credentials = json.loads(path.read_text(encoding="utf-8"))["users"]
    # Hash only absent users; preserve credentials/profiles edited through the UI.
    with write_transaction(engine) as session:
        for category, name in SERVICES:
            slug = "demo-" + category
            email = slug + "@example.test"
            user = session.scalar(select(User).where(User.email == email))
            if not user:
                user = User(email=email, display_name=name + " administrator", password_hash=hash_password(credentials[email]))
                session.add(user)
                session.flush()
            org = session.scalar(select(Organization).where(Organization.slug == slug))
            if not org:
                org = Organization(slug=slug, name=name, industry=category)
                session.add(org)
                session.flush()
                session.add(ProfileVersion(organization_id=org.id, version=1, shared_fields={
                    "legal_name": name, "jurisdiction": "Fictional demo jurisdiction", "registration_id": "DEMO-"+category.upper(),
                    "head_name": "Fictional " + category.title() + " Head", "official_email": email,
                    "official_address": "Fictional business park, Demo City"}, private_fields={}))
                session.add(Office(organization_id=org.id, label="Demo main office", official_address="Fictional business park, Demo City"))
                session.add(Employee(organization_id=org.id, user_id=user.id, name="Fictional " + category.title() + " Coordinator",
                    job_title="Service coordinator", shared_fields={"official_email": email},
                    private_fields={"residential_address": "Fictional restricted home address"}))
            if not session.scalar(select(Membership.id).where(Membership.user_id == user.id, Membership.organization_id == org.id)):
                session.add(Membership(user_id=user.id, organization_id=org.id, role="org_admin"))
        session.flush()
        orgs = {o.slug: o for o in session.scalars(select(Organization).where(Organization.slug.like("demo-%")))}
        pairs = [(category, "demo-school", "demo-"+category) for category, _ in SERVICES[:6]]
        pairs += [("hotel_cleaning", "demo-hotel", "demo-cleaning"), ("school_transport", "demo-school", "demo-transport")]
        for category, first, second in pairs:
            contract_id = str(uuid5(NAMESPACE_URL, "policyguard-v3-demo:"+category))
            if session.get(Contract, contract_id):
                continue
            contract = Contract(id=contract_id, title=f"Fictional {category.replace('_', ' ')} agreement", category=category,
                project_site="Fictional hotel" if first == "demo-hotel" else "Fictional school campus")
            session.add(contract)
            session.flush()
            for side, slug in zip(("a", "b"), (first, second)):
                party = ContractParty(contract_id=contract.id, organization_id=orgs[slug].id, side=side, accepted=True)
                session.add(party)
                session.flush()
                user = session.scalar(select(User).where(User.email == slug+"@example.test"))
                session.add(Assignment(party_id=party.id, user_id=user.id, role="approver"))
    return path
