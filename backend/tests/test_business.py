import json
import time
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from backend.app.db import make_engine, write_transaction
from backend.app.main import create_app
from backend.app.manage import migrate, seed
from backend.app.models import UserSession, ProfileVersion, Membership, ContractParty, User
from backend.app.settings import Settings


@pytest.fixture
def world(tmp_path):
    settings = Settings(data_dir=tmp_path, dev_mode=True)
    engine = make_engine(settings)
    migrate(engine)
    passwords = json.loads(seed(settings, engine).read_text())["users"]
    app = create_app(settings)
    clients = []
    def connect(email):
        client = TestClient(app)
        clients.append(client)
        result = client.post("/api/v1/auth/login", json={"email": email, "password": passwords[email]})
        assert result.status_code == 200, result.text
        client.headers["X-CSRF-Token"] = result.json()["csrf_token"]
        return client
    school = connect("demo-school@example.test")
    provider = connect("demo-transport@example.test")
    outsider = connect("demo-hotel@example.test")
    org = school.get("/api/v1/organizations").json()[0]["id"]
    other_org = provider.get("/api/v1/organizations").json()[0]["id"]
    contract = school.get("/api/v1/contracts").json()[0]
    yield {"settings": settings, "engine": engine, "app": app, "school": school, "provider": provider,
        "outsider": outsider, "org": org, "other_org": other_org, "contract": contract, "passwords": passwords}
    for client in clients:
        client.close()
    app.state.engine.dispose()
    engine.dispose()


def test_login_cookie_csrf_expiry_logout(world):
    w = world
    c = TestClient(w["app"])
    assert c.get("/api/v1/contracts").status_code == 401
    response = c.post("/api/v1/auth/login", json={"email": "demo-school@example.test", "password": w["passwords"]["demo-school@example.test"]})
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie and "Path=/api" in cookie
    assert c.post("/api/v1/auth/logout").status_code == 403
    c.headers["X-CSRF-Token"] = response.json()["csrf_token"]
    assert c.post("/api/v1/auth/logout").status_code == 200
    assert c.get("/api/v1/auth/me").status_code == 401
    with write_transaction(w["engine"]) as s:
        for row in s.scalars(select(UserSession)):
            row.expires_at = time.time() - 1
    assert w["school"].get("/api/v1/contracts").status_code == 401


def test_cross_origin_and_no_store(world):
    c = world["school"]
    assert c.get("/api/v1/contracts", headers={"Origin": "https://attacker.invalid"}).status_code == 403
    assert c.post("/api/v1/auth/login", headers={"Origin": "null"}, json={"email": "x", "password": "bad"}).status_code == 422
    assert c.post("/api/v1/auth/login", headers={"Origin": "null"}, json={"email": "a@b.c", "password": "bad"}).status_code == 403
    assert c.get("/api/v1/contracts").headers["cache-control"] == "no-store"


def test_private_profiles_and_employee_fields(world):
    w = world
    url = f'/api/v1/organizations/{w["org"]}/profile'
    data = {"expected_version": 1, "shared": {"legal_name": "Fictional school", "head_name": "Example head"},
        "private": {"internal_notes": "PROFILE-SECRET"}}
    assert w["school"].put(url, json=data).status_code == 200
    assert w["school"].put(url, json=data).status_code == 409
    employee = {"name": "Example employee", "job_title": "Coordinator", "shared": {"official_email": "staff@example.test"},
        "private": {"residential_address": "PERSONNEL-SECRET"}}
    assert w["school"].post(f'/api/v1/organizations/{w["org"]}/employees', json=employee).status_code == 201
    own = w["school"].get(url)
    partner = w["provider"].get(url)
    assert "PROFILE-SECRET" in own.text and "PERSONNEL-SECRET" in own.text
    assert partner.status_code == 200 and "SECRET" not in partner.text
    assert "private" not in partner.json() and "private" not in partner.json()["employees"][0]
    assert w["outsider"].get(url).status_code == 404
    assert w["provider"].put(url, json=data).status_code == 404
    with Session(w["engine"]) as s:
        assert s.scalar(select(func.count()).select_from(ProfileVersion).where(ProfileVersion.organization_id == w["org"])) == 2


def test_contract_isolation_invitation_and_avatar(world):
    w = world
    base = f'/api/v1/contracts/{w["contract"]["id"]}'
    assert w["outsider"].get(base).status_code == 404
    assert w["outsider"].get("/api/v1/contracts").json() == []
    data = {"title": "Second separate agreement", "category": "transport", "organization_id": w["org"], "counterparty_slug": "demo-transport"}
    created = w["school"].post("/api/v1/contracts", json=data)
    assert created.status_code == 201
    second = created.json()
    assert second["id"] != w["contract"]["id"] and second["avatar_id"] != w["contract"]["avatar_id"]
    invitation = next(p for p in second["parties"] if p["side"] == "b")
    url = f'/api/v1/contracts/{second["id"]}/parties/{invitation["id"]}/accept'
    assert w["school"].post(url).status_code == 404
    assert w["provider"].post(url).json()["state"] == "active"
    assert w["school"].get(f'/api/v1/contracts/{second["id"]}').json()["avatar_id"] == second["avatar_id"]
    assert w["outsider"].post(url).status_code == 404


def test_invitation_does_not_disclose_detailed_profile(world):
    w = world
    hotel_org = w["outsider"].get("/api/v1/organizations").json()[0]["id"]
    url = f'/api/v1/organizations/{hotel_org}/profile'
    assert w["school"].get(url).status_code == 404
    result = w["school"].post("/api/v1/contracts", json={"title": "Hotel pending invitation", "category": "maintenance",
        "organization_id": w["org"], "counterparty_slug": "demo-hotel"})
    assert result.status_code == 201
    assert w["school"].get(url).status_code == 404
    party = next(p for p in result.json()["parties"] if p["side"] == "b")
    w["outsider"].post(f'/api/v1/contracts/{result.json()["id"]}/parties/{party["id"]}/accept')
    assert w["school"].get(url).status_code == 200


def test_assignments_viewer_denial_revocation_and_own_approver(world):
    w = world
    url = f'/api/v1/organizations/{w["org"]}/memberships'
    added = w["school"].post(url, json={"email": "viewer@example.test", "display_name": "Demo viewer",
        "initial_password": "synthetic-test-password", "role": "viewer"})
    assert added.status_code == 201
    c = TestClient(w["app"])
    result = c.post("/api/v1/auth/login", json={"email": "viewer@example.test", "password": "synthetic-test-password"})
    c.headers["X-CSRF-Token"] = result.json()["csrf_token"]
    assert c.get("/api/v1/contracts").json() == []
    own_party = next(p for p in w["contract"]["parties"] if p["organization"]["id"] == w["org"])
    assignment_url = f'/api/v1/contracts/{w["contract"]["id"]}/parties/{own_party["id"]}/assignments'
    assert w["school"].post(assignment_url, json={"user_id": added.json()["user_id"], "role": "approver"}).status_code == 403
    assert w["provider"].post(assignment_url, json={"user_id": added.json()["user_id"], "role": "viewer"}).status_code == 404
    assert w["school"].post(assignment_url, json={"user_id": added.json()["user_id"], "role": "viewer"}).status_code == 201
    assert len(c.get("/api/v1/contracts").json()) == 1
    assert c.put(f'/api/v1/organizations/{w["org"]}/cloud-permission', json={"allowed": True}).status_code == 403
    assert c.post(assignment_url, json={"user_id": added.json()["user_id"], "role": "approver"}).status_code == 403
    assert w["school"].put(url + "/" + added.json()["id"], json={"role": "viewer", "active": False}).status_code == 200
    assert c.get("/api/v1/contracts").json() == []
    assert c.get(f'/api/v1/contracts/{w["contract"]["id"]}').status_code == 404
    assert w["school"].put(url + "/" + added.json()["id"], json={"role": "viewer", "active": True}).status_code == 200
    assert c.get("/api/v1/contracts").json() == []


def test_cloud_requires_each_party_consent(world):
    w = world
    contract = w["contract"]
    for i, party in enumerate(contract["parties"]):
        c = w["school"] if party["organization"]["id"] == w["org"] else w["provider"]
        url = f'/api/v1/contracts/{contract["id"]}/parties/{party["id"]}/cloud-permission'
        result = c.put(url, json={"allowed": True})
        assert result.status_code == 200
        assert result.json()["cloud_allowed"] == (i == 1)
    result = w["school"].put(f'/api/v1/contracts/{contract["id"]}/parties/{contract["parties"][0]["id"]}/cloud-permission', json={"allowed": False})
    assert result.json()["cloud_allowed"] is False


def test_cross_org_office_and_user_binding_denied(world):
    w = world
    profile = w["provider"].get(f'/api/v1/organizations/{w["other_org"]}/profile').json()
    data = {"name": "Test", "job_title": "Test", "office_id": profile["offices"][0]["id"]}
    url = f'/api/v1/organizations/{w["org"]}/employees'
    assert w["school"].post(url, json=data).status_code == 404
    data.pop("office_id")
    data["user_id"] = w["provider"].get("/api/v1/auth/me").json()["user"]["id"]
    assert w["school"].post(url, json=data).status_code == 404


def test_last_admin_and_inactive_user(world):
    w = world
    url = f'/api/v1/organizations/{w["org"]}/memberships'
    own = w["school"].get(url).json()[0]
    assert w["school"].put(url + "/" + own["id"], json={"role": "viewer", "active": True}).status_code == 409
    with write_transaction(w["engine"]) as s:
        s.get(User, own["user"]["id"]).active = False
    assert w["school"].get("/api/v1/contracts").status_code == 401
    c = TestClient(w["app"])
    assert c.post("/api/v1/auth/login", json={"email": "demo-school@example.test", "password": w["passwords"]["demo-school@example.test"]}).status_code == 401


def test_private_registration_files_validation_and_idempotency(world):
    w = world
    url = f'/api/v1/organizations/{w["org"]}/registration-evidence'
    body = b'Fictional registration certificate. No real registry verification.'
    response = w["school"].post(url + '?filename=demo.txt', content=body)
    assert response.status_code == 201
    evidence = response.json()
    assert evidence["status"] == "pending_review"
    assert w["school"].post(url + '?filename=demo.txt', content=body).json()["id"] == evidence["id"]
    original = url + '/' + evidence["id"] + '/original'
    assert w["school"].get(original).content == body
    assert w["provider"].get(original).status_code == 404
    assert w["outsider"].get(original).status_code == 404
    assert w["school"].post(url + '?filename=../../bad.txt', content=body).status_code == 422
    assert w["school"].post(url + '?filename=bad.pdf', content=body).status_code == 422
    assert w["school"].post(url + '?filename=large.txt', content=b'x'*(5*1024*1024+1)).status_code == 413
    assert w["school"].post(url + '/' + evidence["id"] + '/review').json()["status"] == "evidence_reviewed"
    from backend.app.models import RegistrationEvidence
    with Session(w["engine"]) as session:
        path = w["settings"].data_dir / session.get(RegistrationEvidence, evidence["id"]).relative_path
    path.write_bytes(b'tampered')
    assert w["school"].get(original).status_code == 409


def test_demo_seven_school_categories_hotel_and_unrelated(world):
    from backend.app.demo import seed_demo
    w = world
    path = seed_demo(w["settings"], w["engine"])
    before = path.read_bytes()
    seed_demo(w["settings"], w["engine"])
    assert path.read_bytes() == before
    contracts = w["school"].get('/api/v1/contracts').json()
    assert len(contracts) == 8
    assert {c['category'] for c in contracts} == {'construction','plumbing','electrical','catering','events','security','school_transport'}
    assert len({c['avatar_id'] for c in contracts}) == 8
    assert w['outsider'].get('/api/v1/contracts').json()[0]['category'] == 'hotel_cleaning'
    c = TestClient(w['app'])
    password = json.loads(before)['users']['demo-unrelated@example.test']
    assert c.post('/api/v1/auth/login', json={'email':'demo-unrelated@example.test','password':password}).status_code == 200
    assert c.get('/api/v1/contracts').json() == []
