"""Acceptance tests for the At-Risk Students agent against 60 made-up students."""
from datetime import date, datetime
from email import message_from_bytes, policy
import json
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app import queue
from backend.app.at_risk.service import run_job, schedule_due
from backend.app.db import make_engine
from backend.app.main import create_app
from backend.app.manage import migrate, seed
from backend.app.model_adapters import Generation, ProviderError
from backend.app.settings import Settings


class FakeOllama:
    def __init__(self, mode="unavailable"):
        self.mode = mode

    async def generate(self, target, messages, schema, on_progress=None, *, cloud_authorized=False):
        assert target.provider == "ollama"
        if self.mode == "unavailable":
            raise ProviderError("provider_unavailable")
        user = json.loads(messages[1]["content"])
        facts = user["facts"]
        reason = user["reason"]
        if self.mode == "hallucinated_number":
            return Generation(target.model, json.dumps({
                "subject": "Check-in",
                "body": f"Dear {facts['first_name']}, your attendance is {facts.get('attendance', '50%')} (min {facts.get('attendance_required', '75%')}) and you missed 999 classes. Kind regards, {facts['sender_name']}"
            }), {}, {})
        if reason == "attendance":
            body = (f"Dear {facts['first_name']}, your attendance is {facts['attendance']} against the required "
                    f"{facts['attendance_required']}. {facts['guidance']}\n\nKind regards,\n{facts['sender_name']}")
        elif reason == "cgpa":
            body = (f"Dear {facts['first_name']}, your CGPA is {facts['cgpa']} against the required "
                    f"{facts['cgpa_required']}. {facts['guidance']}\n\nKind regards,\n{facts['sender_name']}")
        else:
            body = (f"Dear {facts['first_name']}, we noted {facts['incident_count']} conduct concern(s): "
                    f"{facts['latest_incident']}. {facts['guidance']}\n\nKind regards,\n{facts['sender_name']}")
        return Generation(target.model, json.dumps({"subject": f"Follow-up on {reason}", "body": body}), {}, {})


@pytest.fixture
def env(tmp_path):
    settings = Settings(data_dir=tmp_path, dev_mode=True)
    engine = make_engine(settings)
    migrate(engine)
    passwords = json.loads(seed(settings, engine).read_text())["users"]
    app = create_app(settings)
    clients = []

    def connect(email):
        client = TestClient(app)
        clients.append(client)
        res = client.post("/api/v1/auth/login", json={"email": email, "password": passwords[email]})
        assert res.status_code == 200, res.text
        client.headers["X-CSRF-Token"] = res.json()["csrf_token"]
        return client

    school = connect("demo-school@example.test")
    outsider = connect("demo-hotel@example.test")
    org = school.get("/api/v1/organizations").json()[0]["id"]
    yield {"settings": settings, "engine": engine, "app": app, "school": school, "outsider": outsider,
           "org": org, "base": f"/api/v1/organizations/{org}/at-risk", "tmp_path": tmp_path}
    for c in clients:
        c.close()
    app.state.engine.dispose()
    engine.dispose()


def _execute_one_job(env, adapters=None, today=date(2026, 12, 13)):
    owner = str(uuid4())
    assert queue.acquire_worker(env["engine"], owner, env["settings"].lease_seconds)
    try:
        job = queue.claim(env["engine"], owner, env["settings"].lease_seconds)
        assert job is not None and job.kind == "at_risk.run"
        run_job(env["engine"], env["settings"], owner, job.id, adapters=adapters or FakeOllama(), today=today)
    finally:
        queue.release_worker(env["engine"], owner)


def _outbox_files(tmp_path: Path):
    root = tmp_path / "at_risk_outbox"
    return sorted(root.rglob("*.eml")) if root.exists() else []


EXPECTED_CASES = {
    ("SSA-001", "attendance", "high"),
    ("SSA-002", "attendance", "medium"),
    ("SSA-003", "attendance", "low"),
    ("SSA-004", "cgpa", "high"),
    ("SSA-005", "cgpa", "medium"),
    ("SSA-006", "cgpa", "low"),
    ("SSA-007", "behaviour", "high"),
    ("SSA-008", "behaviour", "medium"),
    ("SSA-009", "behaviour", "low"),
    ("SSA-010", "attendance", "medium"),
    ("SSA-010", "cgpa", "high"),
    ("SSA-010", "behaviour", "low"),
    ("SSA-011", "attendance", "high"),
}


def test_acceptance_detection_review_sending_and_no_duplicates(env):
    school, base, tmp_path = env["school"], env["base"], env["tmp_path"]

    # Configure report recipient for Madam so report delivery is verified too.
    s = school.get(f"{base}/settings").json()
    cfg = s["config"]
    cfg["report_recipient"] = "madam@ssa.example.test"
    cfg["drafting"]["mode"] = "template"
    assert school.put(f"{base}/settings", json={"expected_version": s["version"], "config": cfg}).status_code == 200

    # 1. Run check from daily message with review mode ON.
    created = school.post(f"{base}/runs", json={"trigger": "message", "message": "11 students in your class are at risk"})
    assert created.status_code == 201, created.text
    run_id = created.json()["id"]
    _execute_one_job(env)

    detail = school.get(f"{base}/runs/{run_id}").json()
    assert detail["state"] == "completed"
    assert detail["live"]["students"] == 11
    assert detail["expected_from_message"] == 11

    # Missing / unclear values appear in Madam's report.
    issue_pairs = {(i["student_ref"], i["issue"]) for i in detail["issues"]}
    assert ("SSA-011", "missing_email") in issue_pairs
    assert ("SSA-012", "attendance_missing") in issue_pairs
    assert ("SSA-013", "cgpa_unclear") in issue_pairs
    assert "SSA-012" in detail["report"] and "SSA-013" in detail["report"]

    # Every at-risk student in the 60-student test data is found, and no one else, with exact reason & level.
    cases = school.get(f"{base}/cases?run_id={run_id}").json()["cases"]
    actual = {(c["student_ref"], c["reason"], c["level"]) for c in cases}
    assert actual == EXPECTED_CASES

    # Nothing is sent to students without approval while review mode is on (only Madam's report went to outbox).
    student_emails = [p for p in _outbox_files(tmp_path) if "case-" in p.name]
    assert student_emails == []
    assert any("report-" in p.name for p in _outbox_files(tmp_path))

    # Multi-reason student SSA-010 has 3 separate drafts from 3 different accounts, each with only SSA-010's own figures.
    ssa10 = {c["reason"]: c for c in cases if c["student_ref"] == "SSA-010"}
    assert set(ssa10) == {"behaviour", "attendance", "cgpa"}
    assert ssa10["behaviour"]["sender_email"] == "behaviour@ssa.example.test"
    assert ssa10["attendance"]["sender_email"] == "attendance@ssa.example.test"
    assert ssa10["cgpa"]["sender_email"] == "cgpa@ssa.example.test"
    assert "64%" in ssa10["attendance"]["body"] and "75%" in ssa10["attendance"]["body"]
    assert "1.4" in ssa10["cgpa"]["body"] and "2" in ssa10["cgpa"]["body"]
    assert "Amina" not in ssa10["attendance"]["body"]

    # Edit, approve & send one draft; reject another.
    att10 = ssa10["attendance"]
    edited = school.put(f"{base}/cases/{att10['id']}", json={
        "subject": "Attendance follow-up (edited)",
        "body": att10["body"] + "\nPlease reply by Friday.",
        "review_note": "Added Friday deadline",
    })
    assert edited.status_code == 200 and edited.json()["edited"] is True

    sent = school.post(f"{base}/cases/{att10['id']}/approve")
    assert sent.status_code == 200 and sent.json()["state"] == "sent"

    # Verify the .eml file has the right From, To, Subject and figures.
    case_emls = [p for p in _outbox_files(tmp_path) if f"case-{att10['id']}" in p.name]
    assert len(case_emls) == 1
    msg = message_from_bytes(case_emls[0].read_bytes(), policy=policy.default)
    assert "attendance@ssa.example.test" in msg["From"]
    assert msg["To"] == "javed.hussain@students.example.test"
    assert msg["Subject"] == "Attendance follow-up (edited)"
    assert "64%" in msg.get_content()

    # Reject SSA-003 draft -> stays rejected, not sent.
    ssa03 = next(c for c in cases if c["student_ref"] == "SSA-003")
    rej = school.post(f"{base}/cases/{ssa03['id']}/reject", json={"review_note": "Already spoke in person"})
    assert rej.status_code == 200 and rej.json()["state"] == "rejected"

    # 2. Running a second time sends NO duplicates:
    # - SSA-010 attendance was sent within cool-down -> skipped (sent_within_cooldown)
    # - Open pending_review drafts -> skipped (already_awaiting_review)
    run2 = school.post(f"{base}/runs", json={"trigger": "manual"}).json()["id"]
    _execute_one_job(env)
    cases2 = school.get(f"{base}/cases?run_id={run2}").json()["cases"]
    by_key = {(c["student_ref"], c["reason"]): c for c in cases2}
    assert by_key[("SSA-010", "attendance")]["state"] == "skipped"
    assert by_key[("SSA-010", "attendance")]["skip_reason"] == "sent_within_cooldown"
    assert by_key[("SSA-001", "attendance")]["state"] == "skipped"
    assert by_key[("SSA-001", "attendance")]["skip_reason"] == "already_awaiting_review"
    # Still only the 1 approved student email in outbox.
    assert len([p for p in _outbox_files(tmp_path) if "case-" in p.name]) == 1


def test_failed_login_stops_run_and_appears_in_report(env):
    school, base = env["school"], env["base"]
    s = school.get(f"{base}/settings").json()
    cfg = s["config"]
    cfg["portal"]["fixture_login_failures"] = ["attendance"]
    cfg["report_recipient"] = "madam@ssa.example.test"
    assert school.put(f"{base}/settings", json={"expected_version": s["version"], "config": cfg}).status_code == 200

    run_id = school.post(f"{base}/runs", json={"trigger": "manual"}).json()["id"]
    _execute_one_job(env)

    detail = school.get(f"{base}/runs/{run_id}").json()
    assert detail["state"] == "failed"
    assert detail["error"] == "portal_login_failed"
    assert any(i["reason"] == "attendance" and i["issue"] == "portal_login_failed" for i in detail["issues"])
    assert "STOPPED" in detail["report"] and "portal login failed" in detail["report"]


def test_auto_send_ollama_validation_schedule_and_security(env):
    school, outsider, base, tmp_path = env["school"], env["outsider"], env["base"], env["tmp_path"]

    # Cross-organization isolation.
    assert outsider.get(f"{base}/settings").status_code == 404

    # Real SSA portal cannot be enabled without university permission confirmed.
    s = school.get(f"{base}/settings").json()
    bad_cfg = json.loads(json.dumps(s["config"]))
    bad_cfg["portal"]["kind"] = "ssa"
    bad_cfg["portal"]["permission_confirmed"] = False
    assert school.put(f"{base}/settings", json={"expected_version": s["version"], "config": bad_cfg}).status_code == 422

    # Switch to automatic sending + local Ollama drafting + schedule enabled.
    cfg = s["config"]
    cfg["review_required"] = False
    cfg["drafting"]["mode"] = "ollama"
    cfg["schedule"] = {"enabled": True, "time": "08:30"}
    assert school.put(f"{base}/settings", json={"expected_version": s["version"], "config": cfg}).status_code == 200

    # Hallucinated Ollama number is rejected and safely falls back to template.
    run1 = school.post(f"{base}/runs", json={"trigger": "manual"}).json()["id"]
    _execute_one_job(env, adapters=FakeOllama("hallucinated_number"))
    cases1 = school.get(f"{base}/cases?run_id={run1}").json()["cases"]
    sent1 = [c for c in cases1 if c["state"] == "sent"]
    assert len(sent1) == 12
    assert all(c["draft_source"] == "template" for c in sent1)
    assert all("999" not in c["body"] for c in sent1)

    # Scheduler triggers once per day after 08:30, and not a second time on the same day.
    due_early = schedule_due(env["engine"], datetime(2026, 12, 14, 8, 15))
    assert due_early == []
    due_now = schedule_due(env["engine"], datetime(2026, 12, 14, 8, 35))
    assert len(due_now) == 1
    assert schedule_due(env["engine"], datetime(2026, 12, 14, 9, 0)) == []

    # Valid Ollama draft is accepted when figures match.
    _execute_one_job(env, adapters=FakeOllama("valid"), today=date(2026, 12, 14))
    # All 12 sent earlier are within 7-day cool-down, so 0 new emails sent on Dec 14!
    assert len([p for p in _outbox_files(tmp_path) if "case-" in p.name]) == 12
