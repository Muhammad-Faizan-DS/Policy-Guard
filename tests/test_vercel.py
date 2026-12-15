"""Exercise hosted behavior without ever falling back to deployment credentials."""

import os
import secrets
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest
from fastapi.testclient import TestClient

from ssa.api import app, prepare_hosted


@pytest.fixture
def hosted(monkeypatch):
    for key in ("DATABASE_URL", "POSTGRES_URL", "SSA_PASSWORD", "CRON_SECRET"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("SSA_HOSTED", "1")
    prepare_hosted.cache_clear()
    with TestClient(app) as client:
        yield client
    prepare_hosted.cache_clear()


def test_closed_without_credentials(hosted, monkeypatch):
    assert hosted.get("/api/state").status_code == 503
    assert hosted.get("/api/cron").status_code == 503
    password = secrets.token_urlsafe()
    monkeypatch.setenv("SSA_PASSWORD", password)
    monkeypatch.setenv("CRON_SECRET", secrets.token_urlsafe())
    assert hosted.get("/api/state").status_code == 401
    assert hosted.post("/api/run", headers={"X-SSA": "local"}).status_code == 401
    hosted.auth = ("advisor", password)
    assert hosted.get("/api/cron").status_code == 401
    assert hosted.get("/api/state").status_code == 503


def test_postgres_workflow(hosted, monkeypatch):
    url = os.getenv("SSA_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Requires an empty disposable PostgreSQL database")
    with psycopg.connect(url) as db:
        assert (
            db.execute("SELECT to_regnamespace('ssa_outreach')").fetchone()[0] is None
        ), "Provide a fresh test database"
    password, secret = secrets.token_urlsafe(), secrets.token_urlsafe()
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("SSA_PASSWORD", password)
    monkeypatch.setenv("CRON_SECRET", secret)
    auth = ("advisor", password)
    headers = {"X-SSA": "local"}
    state = hosted.get("/api/state", auth=auth).raise_for_status().json()
    assert state["hosted"] and len(state["rows"]) == 13
    row = state["rows"][0]

    def approve(_):
        return hosted.post(
            f"/api/review/{row['id']}",
            auth=auth,
            headers=headers,
            json={"action": "approve", "body": row["body"], "original": row["body"]},
        ).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(approve, range(2))) == [200, 409]
    prepare_hosted.cache_clear()
    again = (
        hosted.post("/api/run", auth=auth, headers=headers).raise_for_status().json()
    )
    assert not again["busy"] and len(again["history"]) == 1
    assert again["reports"][0]["skipped"] == 1

    def cron():
        return (
            hosted.get("/api/cron", headers={"Authorization": "Bearer " + secret})
            .raise_for_status()
            .json()["processed"]
        )

    assert not cron()
    settings = {**state["settings"], "schedule": "08:00"}
    assert (
        hosted.put(
            "/api/settings", auth=auth, headers=headers, json=settings
        ).status_code
        == 200
    )
    assert cron()
    assert not cron()
    last = hosted.get("/api/state", auth=auth).json()
    assert last["reports"][0]["source"] == "Scheduled"
    assert len(last["reports"]) == 3
    selected = [
        {"id": r["id"], "original": r["body"]}
        for r in last["rows"]
        if r["reason"] == "CGPA"
    ]

    def send_batch(_):
        return hosted.post(
            "/api/approve-batch", auth=auth, headers=headers, json={"drafts": selected}
        ).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(send_batch, range(2))) == [200, 409]
    settings.update(automatic=True, trigger="threshold")
    hosted.put(
        "/api/settings", auth=auth, headers=headers, json=settings
    ).raise_for_status()
    result = (
        hosted.post("/api/run", auth=auth, headers=headers).raise_for_status().json()
    )
    assert len(result["history"]) == 6
    assert result["reports"][0]["sent"] == 1
    assert result["reports"][0]["skipped"] == 5
    assert len(state["courses"]) == 6
    created = (
        hosted.post(
            "/api/courses",
            json={"name": "Logic", "code": "MTH 200", "members": ["SSA-24001"]},
            headers=headers,
            auth=auth,
        )
        .raise_for_status()
        .json()
    )
    assert created["courses"][-1]["name"] == "Logic"
    pdf = hosted.get("/api/reports/1.pdf", auth=auth).raise_for_status()
    assert pdf.content.startswith(b"%PDF")
    assert hosted.get("/api/reports/1.pdf").status_code == 401
