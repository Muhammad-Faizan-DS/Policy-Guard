import pytest
from fastapi.testclient import TestClient

from ssa import store
from ssa.api import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("SSA_HOSTED", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.setenv("SSA_DB", str(tmp_path / "demo.sqlite"))
    store.init()
    store.tick()
    with TestClient(app, headers={"X-SSA": "local"}) as api:
        yield api


def test_historical_charts_and_pdf(client):
    state = client.get("/api/state").json()
    first = state["reports"][0]
    assert first["reasons"] == {"Attendance": 5, "CGPA": 4, "Behaviour": 4}
    assert first["levels"] == {"High": 3, "Medium": 4, "Low": 6}
    config = state["settings"]
    config["rules"]["Attendance"].update(limit=71)
    client.put("/api/settings", json=config).raise_for_status()
    client.post("/api/run").raise_for_status()
    store.tick()
    recent, old = client.get("/api/state").json()["reports"]
    assert recent["matches"] == 11 and recent["reasons"]["Attendance"] == 3
    assert old == first
    for entry in (recent, old):
        key = entry["job"]
        pdf = client.get(f"/api/reports/{key}.pdf")
        assert pdf.headers["content-type"] == "application/pdf"
        assert f"ssa-report-{key}.pdf" in pdf.headers["content-disposition"]
        assert pdf.content.startswith(b"%PDF") and pdf.content.strip().endswith(
            b"%%EOF"
        )
        assert f"SSA Outreach - Check #{key}".encode() in pdf.content
    assert client.get("/api/reports/999.pdf").status_code == 404


def test_rosters_and_edits(client):
    state = client.get("/api/state").json()
    defaults = state["courses"]
    assert len(defaults) == 6 and all(c["sample"] for c in defaults)
    assert {sid for c in defaults for sid in c["members"]} == {
        s["sid"] for s in state["students"]
    }
    course = {
        "code": "cs 101",
        "name": "Algorithms",
        "members": ["SSA-24001", "SSA-24003"],
    }
    added = client.post("/api/courses", json=course).raise_for_status().json()
    saved = added["courses"][-1]
    assert not saved["sample"] and saved["code"] == "CS 101"
    assert added["courses"][:-1] == defaults
    assert client.post("/api/courses", json=course).status_code == 409
    for members in [["SSA-90000"], ["SSA-24001"] * 2]:
        assert (
            client.post("/api/courses", json={**course, "members": members}).status_code
            == 422
        )
    url = f"/api/courses/{saved['id']}"
    edit = {**course, "members": ["SSA-24003"], "revision": saved["revision"]}
    client.put(url, json=edit).raise_for_status()
    assert client.put(url, json=edit).status_code == 409
    store.init()
    result = client.get("/api/state").json()
    assert result["courses"][-1]["members"] == ["SSA-24003"]
    assert result["reports"] == state["reports"] and result["rows"] == state["rows"]
