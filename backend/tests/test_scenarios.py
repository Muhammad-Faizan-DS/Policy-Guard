from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app.db import write_transaction
from backend.app.models import Document, DocumentVersion, VersionSource
from backend.app.scenarios import interpret, source_clocks
from backend.tests.test_audits import audit_world
from backend.tests.test_business import world


@pytest.mark.parametrize("text,start,minutes", [
    ("A replacement bus must arrive within 30 minutes of a breakdown.", "breakdown", 30),
    ("A replacement bus must arrive within 30 minutes of the provider being notified.", "notification", 30),
    ("The replacement bus shall arrive within 2 hours after the provider was notified.", "notification", 120),
])
def test_complete_clock(text, start, minutes):
    result = interpret([{"text": text}])
    assert result == {"start": start, "end":"arrival", "minutes": minutes, "issue":None}


@pytest.mark.parametrize("text,missing", [
    ("A replacement bus must arrive promptly after a breakdown.", "numeric deadline"),
    ("A replacement bus must arrive within 30 minutes of dispatch.", "start event"),
    ("A replacement bus must depart within 30 minutes of a breakdown.", "arrival event"),
    ("A replacement bus may arrive within 30 minutes of a breakdown.", "mandatory"),
    ("A replacement bus must arrive within 30 minutes of a breakdown unless roads are closed.", "exception"),
    ("A replacement bus must arrive within 30 minutes of a breakdown. Holidays extend the limit.", "scope"),
    ("A replacement bus must arrive within 30 minutes of a breakdown. A replacement bus must arrive within 45 minutes of a breakdown.", "competing"),
    ("", "No extracted clause"),
])
def test_incomplete_or_ambiguous_rule(text, missing):
    result = interpret([{"text": text}])
    assert missing in result["issue"]
    if "promptly" in text:
        assert result["minutes"] is None and result["end"] == "arrival"
    if "dispatch" in text:
        assert result["start"] is None and result["minutes"] == 30


def test_two_explicit_clocks_in_one_document_keep_each_quote_and_section():
    text = "A replacement bus must arrive within 30 minutes of "
    passages = [{"text":text+"a breakdown.", "section":2}, {"text":text+"the provider being notified.", "section":3}]
    rules = source_clocks(passages)
    assert [(r["start"], r["passages"]) for r in rules] == [("breakdown", [passages[0]]), ("notification", [passages[1]])]
    conditional = source_clocks(passages + [{"text":"Exceptions apply during holidays.", "section":4}])
    assert len(conditional) == 1 and conditional[0]["issue"]


def test_authorized_exact_version_and_private_sources(audit_world):
    w = audit_world
    original = w["version"]["id"]
    draft = w["source"]("contract", "A replacement bus must arrive within 30 minutes of the provider being notified.")
    created = w["school"].post('/api/v1/contracts/'+w["contract"]["id"]+'/versions',
        json={"expected_latest":1, "request_id":str(uuid4()), "document_version_ids":[w["policy"], draft]})
    assert created.status_code == 201
    version = created.json()["id"]
    path = "/api/v1/versions/"+version+"/scenario-rules"
    with TestClient(w["app"]) as anonymous:
        assert anonymous.get(path).status_code == 401
    assert w["outsider"].get(path).status_code == 404
    assert w["provider"].get(path.replace(version,str(uuid4()))).status_code == 404
    private = w["source"]("policy", "A PRIVATE deadline", visibility="private")
    response = w["provider"].get(path, params={"document_version_id":private})
    assert response.status_code == 200 and "no-store" in response.headers["cache-control"]
    data = response.json()
    assert data["version_id"] == version and data["version"] == 2
    assert {r["source_id"] for r in data["rules"]} == {w["policy"],draft}
    assert [r["start"] for r in data["rules"]] == ["breakdown","notification"]
    assert private not in response.text and "PRIVATE" not in response.text
    first = w["provider"].get(path.replace(version, original)).json()
    assert draft not in str(first) and first["rules"][1]["issue"]
    with write_transaction(w["engine"]) as db:
        # An invalid historical link still requires source-level authorization.
        db.add(VersionSource(contract_version_id=version,document_version_id=private))
    denied = w["provider"].get(path)
    assert denied.status_code in (403,404) and private not in denied.text and "PRIVATE" not in denied.text
    with write_transaction(w["engine"]) as db:
        doc = db.get(Document, db.get(DocumentVersion,private).document_id)
        assert doc.visibility == "private"

