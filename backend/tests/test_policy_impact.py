"""Offline integration checks using the real SQLite schema and authenticated handlers."""
from io import BytesIO
import json
import secrets
import time
from uuid import uuid4
from zipfile import ZipFile

import pytest
from sqlalchemy import select
from starlette.requests import Request

from backend.app import exports, ingestion, policy_impact, security
from backend.app.db import write_transaction
from backend.app.main import create_app
from backend.app.manage import migrate
from backend.app.models import (Approval, ApprovalRequest, Assignment, Contract, ContractParty,
    ContractVersion, Document, DocumentVersion, Membership, Organization, SourceSection, User,
    UserSession, VersionSource)
from backend.app.policy_comparison import Clause, assess, changes
from backend.app.queue import QueueError
from backend.app.settings import Settings


def insert(session, cls, **values):
    item = cls(**values)
    session.add(item)
    session.flush()
    return item


@pytest.fixture
def portfolio(tmp_path):
    app = create_app(Settings(data_dir=tmp_path, offline=True))
    engine = app.state.engine
    migrate(engine)
    (tmp_path / "sources").mkdir()
    old_text = "A replacement bus must arrive within 30 minutes of a breakdown."
    new_text = old_text.replace("30", "20")
    versions, source_ids, party_ids = {}, {}, {}

    with write_transaction(engine) as db:
        orgs = [insert(db, Organization, name=name, slug=name, industry="transport") for name in ("school","bus","hotel")]
        users = [insert(db, User, email=f"{org.slug}@example.test", display_name=org.name, password_hash="fixture") for org in orgs]
        headers = []
        for org, user in zip(orgs, users):
            insert(db, Membership, organization_id=org.id, user_id=user.id, role="reviewer" if org == orgs[0] else "org_admin")
            token = secrets.token_urlsafe(40)
            csrf = security.csrf_for(token)
            insert(db, UserSession, user_id=user.id, token_hash=security.digest(token),
                   csrf_hash=security.digest(csrf), expires_at=time.time()+3600)
            headers.append([(b"cookie", f"{security.COOKIE}={token}".encode()), (b"x-csrf-token",csrf.encode())])

        def source(document, number, content):
            path = "sources/"+str(uuid4())+".txt"
            (tmp_path / path).write_text(content, encoding="utf8")
            item = insert(db, DocumentVersion, document_id=document.id, version=number,
                sha256=security.digest(content), original_path=path, media_type="text/plain",
                byte_count=len(content.encode()), filename=document.kind+".txt", parse_state="ready", index_state="ready")
            insert(db, SourceSection, document_version_id=item.id, ordinal=0, location={"kind":"txt","line_start":1}, text=content)
            return item

        for title in ("A","B","C","same filename","hidden","different owner"):
            contract = insert(db, Contract, title=title, category="school_transport")
            parties = []
            for side, org, user in zip(("a","b"), orgs, users):
                party = insert(db, ContractParty, side=side, contract_id=contract.id, organization_id=org.id, accepted=True)
                parties.append(party)
                if title != "hidden":
                    insert(db, Assignment, party_id=party.id, user_id=user.id, role="reviewer")
            party_ids[title] = parties[0].id
            policy = insert(db, Document, contract_id=contract.id, owner_organization_id=orgs[int(title=="different owner")].id,
                            kind="policy", visibility="shared")
            old = source(policy, 1, old_text if title!="same filename" else old_text.replace("30","40"))
            if title == "A":
                new = source(policy, 2, new_text)
                pair = dict(old_id=old.id, new_id=new.id, request_id=uuid4())
            draft = insert(db, Document, contract_id=contract.id, owner_organization_id=orgs[0].id,
                           kind="contract", visibility="shared")
            text = old_text.replace("30","15") if title=="B" else old_text
            if title=="C":
                text=text.replace("within 30 minutes of","promptly after")
            original = source(draft, 1, text)
            ver = insert(db, ContractVersion, contract_id=contract.id, version=1,
                         state="superseded" if title=="B" else "approved",
                         relative_path=original.original_path, content_hash=original.sha256)
            for s in (old,original):
                insert(db, VersionSource, contract_version_id=ver.id, document_version_id=s.id)
            for party,user in zip(parties,users):
                req=insert(db, ApprovalRequest, contract_version_id=ver.id, contract_id=contract.id,
                           party_id=party.id, authorized_user_id=user.id)
                insert(db, Approval, request_id=req.id, approver_user_id=user.id, expected_content_hash=ver.content_hash)
            versions[title]=ver.id
            source_ids[title]=original.id
    requests=[Request({"type":"http","app":app,"headers":h}) for h in headers]
    yield requests, pair, versions, source_ids, party_ids
    engine.dispose()


def test_impact_scope_idempotency_and_historical_approval(portfolio):
    (owner,partner,outsider), pair, versions, sources, parties = portfolio
    data=policy_impact.Comparison(**pair)
    def historical():
        record=json.loads(exports.download(versions["A"],"json",owner).body)
        with ZipFile(BytesIO(exports.download(versions["A"],"docx",owner).body)) as archive:
            return record,archive.read("word/document.xml")
    before=historical()
    report=policy_impact.analyze(data,owner)
    results={row["agreement"]:row["assessments"][0]["status"] for row in report["agreements"]}
    assert results=={"A":"Review required","B":"Still aligned","C":"Insufficient evidence"}
    assert "30 minutes" in report["changes"][0]["before"][0]["text"]
    assert "20 minutes" in report["changes"][0]["after"]["text"]
    for row in report["agreements"]:
        cited=row["assessments"][0]["clause"]
        sections=ingestion.document_sources(cited["version_id"],owner)["sections"]
        assert cited["text"] in sections[cited["section"]-1]["text"]
    assert policy_impact.analyze(data,owner)==report
    assert historical()==before
    assert before[0]["status"]=="approved" and len(before[0]["approvals"])==2
    for action in (lambda:policy_impact.analyze(data,outsider),
                   lambda:policy_impact.result(data.request_id,partner),
                   lambda:ingestion.document_sources(sources["hidden"],owner)):
        with pytest.raises(QueueError) as err:
            action()
        assert err.value.status==404
    with write_transaction(owner.app.state.engine) as db:
        db.delete(db.scalar(select(Assignment).where(Assignment.party_id==parties["B"])))
    assert {a["agreement"] for a in policy_impact.result(data.request_id,owner)["agreements"]}=={"A","C"}
    with pytest.raises(QueueError):
        policy_impact.analyze(data.model_copy(update={"new_id":data.old_id}),owner)


@pytest.mark.parametrize("wording",[
    "A replacement bus must arrive within 15 minutes of notification.",
    "A replacement bus may arrive within 15 minutes of a breakdown.",
    "A replacement bus must arrive within 15 minutes of a breakdown unless roads are closed.",
    "A replacement bus must depart within 15 minutes of a breakdown.",
])
def test_uncertain_terms_require_manual_review(wording):
    rule=Clause("A replacement bus must arrive within 20 minutes of a breakdown.",1)
    assert assess(rule,[Clause(wording,1)])[0]=="Insufficient evidence"
    assert changes([rule],[rule])==[]


def test_empty_coverage_and_changed_permissions(portfolio):
    (owner, _, outsider), pair, _, _, parties = portfolio
    request = policy_impact.Comparison(**pair)
    with write_transaction(owner.app.state.engine) as db:
        for row in db.scalars(select(Approval)):
            db.delete(row)
    result = policy_impact.analyze(request, owner)
    assert result["changes"] and result["agreements"] == []
    with pytest.raises(QueueError) as denied:
        policy_impact.result(request.request_id, outsider)
    assert denied.value.status == 404
    with write_transaction(owner.app.state.engine) as db:
        db.delete(db.scalar(select(Assignment).where(Assignment.party_id == parties["A"])))
    with pytest.raises(QueueError) as denied:
        policy_impact.result(request.request_id, owner)
    assert denied.value.status == 404


def test_unrelated_duty_and_exception_in_another_section():
    required = Clause("A replacement bus must arrive within 20 minutes of a breakdown.", 1)
    promise = Clause("The provider will supply a replacement bus within 15 minutes of a breakdown.", 1)
    logs = Clause("Drivers must keep a breakdown log.", 2)
    assert assess(required, [promise, logs], [required, logs])[0] == "Still aligned"
    exception = Clause("This deadline is extended on holidays.", 3)
    assert assess(required, [promise, exception])[0] == "Insufficient evidence"
    assert assess(required, [promise], [required, exception])[0] == "Insufficient evidence"
    assert assess(logs, [logs])[0] == "Still aligned"


def test_http_submission_and_owner_scoped_replay(portfolio):
    from fastapi.testclient import TestClient
    (owner, _, outsider), pair, *_ = portfolio
    payload = {key: str(value) for key, value in pair.items()}
    with TestClient(owner.app) as client:
        assert client.post("/api/v1/policy-impact", json=payload).status_code == 401
        assert client.post("/api/v1/policy-impact", json=payload, headers={"cookie": owner.headers["cookie"]}).status_code == 403
        submitted = client.post("/api/v1/policy-impact", json=payload, headers=dict(owner.headers))
        assert submitted.status_code == 200, submitted.text
        saved = "/api/v1/policy-impact/" + submitted.json()["id"]
        assert client.get(saved, headers=dict(owner.headers)).json() == submitted.json()
        assert client.get(saved, headers=dict(outsider.headers)).status_code == 404


def test_upgrade_preserves_existing_records(tmp_path):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import inspect
    from sqlalchemy.orm import Session
    from backend.app.db import make_engine, schema_ready
    from backend.app.settings import ROOT
    engine = make_engine(Settings(data_dir=tmp_path))
    config = Config(str(ROOT / "backend/alembic.ini"))
    config.attributes["engine"] = engine
    try:
        command.upgrade(config, "0006_chat")
        with write_transaction(engine) as db:
            contract = insert(db, Contract, title="Pre-upgrade agreement", category="other")
            identifier = contract.id
        assert schema_ready(engine)
        migrate(engine)
        migrate(engine)
        with Session(engine) as db:
            assert db.get(Contract, identifier).title == "Pre-upgrade agreement"
            assert inspect(db.connection()).has_table("policy_impact_analyses")
    finally:
        engine.dispose()


def test_competing_deadlines_preserve_both_citations(portfolio):
    (owner, _, _), pair, _, sources, _ = portfolio
    with write_transaction(owner.app.state.engine) as db:
        row = db.scalar(select(SourceSection).where(SourceSection.document_version_id == sources["A"]))
        row.text += "\nThis deadline is extended on holidays."
    report = policy_impact.analyze(policy_impact.Comparison(**pair), owner)
    item = next(r for r in report["agreements"] if r["agreement"] == "A")["assessments"][0]
    assert item["status"] == "Insufficient evidence"
    assert [e["text"] for e in item["clauses"]] == [
        "A replacement bus must arrive within 30 minutes of a breakdown.",
        "This deadline is extended on holidays.",
    ]


def test_concurrent_duplicate_runs_comparison_once(portfolio, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    (owner, _, _), pair, *_ = portfolio
    request = policy_impact.Comparison(**pair)
    entered, release = Event(), Event()
    calls = []
    original = policy_impact.build

    def paused_build(*args):
        calls.append(1)
        entered.set()
        assert release.wait(10)
        return original(*args)

    monkeypatch.setattr(policy_impact, "build", paused_build)
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(policy_impact.analyze, request, owner)
        try:
            assert entered.wait(10)
            with pytest.raises(QueueError) as duplicate:
                policy_impact.analyze(request, owner)
            assert duplicate.value.code == "analysis_in_progress_retry"
        finally:
            release.set()
        completed = first.result(timeout=15)
        assert policy_impact.result(request.request_id, owner) == completed
    assert calls == [1]
