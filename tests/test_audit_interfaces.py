"""Shared API/UI review contracts and legacy checkpoint regressions."""
import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest
from langchain_core.messages import AIMessage
from auditing import service
from tests.test_structured_audit import audit_env, ScriptedRuntime


@pytest.fixture
def scripted_service(audit_env, monkeypatch):
    run = service.run_audit
    monkeypatch.setattr(service, "run_audit", lambda request: run(request, runtime_factory=ScriptedRuntime))
    return audit_env


def test_api_run_read_review_and_reject_stale_scope(scripted_service):
    from api.server import app
    _, request = scripted_service
    with TestClient(app) as client:
        result = client.post("/api/v1/audits", json=request.model_dump())
        assert result.status_code == 200, result.text
        record = result.json()
        assert record["status"] == "NEEDS_REVIEW" and record["findings"][0]["policy_citations"]
        assert client.get(f"/api/v1/audits/{record['audit_id']}").json() == record
        review = {"expected_revision": record["revision"], "document_version_id": request.document_version_id,
            "framework_version_id": request.framework_version_id, "decision": "reject", "rationale": "Needs further review"}
        wrong = review | {"document_version_id": "wrong"}
        assert client.post(f"/api/v1/audits/{record['audit_id']}/review", json=wrong).status_code == 409
        assert client.post(f"/api/v1/audits/{record['audit_id']}/review", json=review).json()["status"] == "REJECTED"
        assert client.post(f"/api/v1/audits/{record['audit_id']}/review", json=review).status_code == 409
        assert client.post("/api/v1/audits", json=request.model_dump() | {"framework_version_id": "unknown"}).status_code == 400
        assert client.post("/api/v1/audits", json=request.model_dump() | {"requirement_ids": ["fake"]}).status_code == 400
        assert client.get("/api/v1/audits/missing").status_code == 404


def test_ui_runs_same_service_and_saves_explicit_review(scripted_service):
    _, request = scripted_service
    code = f'''from ui.audits import render_audits
from rag.reference_catalog import load_catalog
render_audits({request.document_version_id!r}, load_catalog())'''
    ui = AppTest.from_string(code, default_timeout=60).run()
    ui.button(key="pg_run_audit").click().run()
    assert not ui.exception and not ui.error
    record = service.repository().list(request.document_version_id)[0]
    assert record["status"] == "NEEDS_REVIEW"
    assert ui.button(key="pg_review_save").disabled
    ui.text_area(key=f"pg_review_rationale_{record['audit_id']}").input("Reviewed the exact quotations.").run()
    ui.button(key="pg_review_save").click().run()
    assert not ui.exception and not ui.error
    assert service.repository().get(record["audit_id"])["status"] == "REVIEWED"
    ui.button(key="pg_run_audit").click().run()
    assert not ui.exception
    latest = service.repository().list(request.document_version_id)[0]
    assert latest["audit_id"] != record["audit_id"] and latest["status"] == "NEEDS_REVIEW"


def test_legacy_new_input_never_resumes_or_inherits_approval(monkeypatch):
    import agent
    monkeypatch.setattr(agent, "agent_node", lambda state: {"messages": [AIMessage(content="Draft")], "iterations": 1})
    monkeypatch.setattr(agent, "critic_node", lambda state: {"critic_status": "NEEDS_REVIEW", "critic_feedback": "No evidence"})
    first = agent.run_agent_with_events("First input", thread_id="same-session")
    second = agent.run_agent_with_events("Second input", thread_id="same-session")
    assert first["audit_id"] != second["audit_id"]
    assert first["requires_human_review"] and second["requires_human_review"]
    with pytest.raises(ValueError):
        agent.review_legacy_run(first["thread_id"], second["audit_id"], "Wrong review")
    agent.review_legacy_run(first["thread_id"], first["audit_id"], "Explicitly reviewed")
    graph = agent.create_compliance_agent()
    assert "human_gatekeeper" in graph.get_state({"configurable": {"thread_id": second["thread_id"]}}).next
    third = agent.run_agent_with_events("Third input", thread_id=first["thread_id"])
    assert third["requires_human_review"]
    with pytest.raises(ValueError):
        agent.review_legacy_run(first["thread_id"], first["audit_id"], "Repeated review")


def test_legacy_api_exposes_review_and_honors_framework(monkeypatch):
    from api.server import app
    calls = []
    def run(**kwargs):
        calls.append(kwargs)
        return {"response": "Draft", "confidence_score": 0.5, "audit_id": "test-id",
            "status": "NEEDS_REVIEW", "requires_human_review": True,
            "critic_status": "NEEDS_REVIEW", "critic_feedback": "Missing evidence"}
    monkeypatch.setattr("agent.run_agent_with_events", run)
    with TestClient(app) as client:
        response = client.post("/api/v1/audit", json={"query": "Audit this policy", "framework": "GDPR"})
        assert response.status_code == 200, response.text
        assert response.json()["requires_human_review"]
        assert "Target framework: GDPR" in calls[0]["user_input"]
        assert client.post("/api/v1/audit", json={"query": "Audit this policy", "framework": "invented"}).status_code == 400
