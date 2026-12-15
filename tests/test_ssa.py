import concurrent.futures

import pytest
from pydantic import ValidationError

from ssa import store
from ssa.outreach import DEFAULT, DemoPortal, Settings, classify, validate


@pytest.fixture(autouse=True)
def fresh(tmp_path, monkeypatch):
    monkeypatch.delenv("SSA_HOSTED", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.setenv("SSA_DB", str(tmp_path / "test.sqlite"))
    store.init()


def snapshot():
    with store.database() as db:
        return store.state(db)


def change(**values):
    with store.database(True) as db:
        config = Settings.model_validate({**store.settings(db).model_dump(), **values})
        db.execute("UPDATE config SET data=?", (config.model_dump_json(),))


def check():
    with store.database(True) as db:
        store.enqueue(db)
    assert store.tick()
    return snapshot()


def review(row, action, body=None):
    with store.database(True) as db:
        store.review(db, row["id"], action, body or row["body"], row["body"])


def test_all_sixty():
    roster = DemoPortal().read("Attendance", "attendance@example.test", "None")
    assert len(roster) == 60
    state = check()
    assert not state["history"]
    assert state["reports"][0]["students"] == 11
    expected = [
        (1, "Attendance", "High", "54%"),
        (2, "CGPA", "High", "1.42"),
        (3, "Behaviour", "High", "3 incidents"),
        (4, "Attendance", "Medium", "65%"),
        (5, "CGPA", "Medium", "1.67"),
        (6, "Behaviour", "Medium", "2 incidents"),
        (7, "Attendance", "Medium", "68%"),
        (7, "CGPA", "Low", "1.93"),
        (8, "Attendance", "Low", "73%"),
        (9, "CGPA", "Low", "1.86"),
        (10, "Behaviour", "Low", "1 incident"),
        (11, "Attendance", "Low", "72%"),
        (11, "Behaviour", "Low", "1 incident"),
    ]
    assert (
        sorted(
            (int(r["sid"][-2:]), r["reason"], r["level"], r["figure"])
            for r in state["rows"]
        )
        == expected
    )
    for r in state["rows"]:
        assert r["status"] == "Pending"
        assert r["email"] == "s" + r["sid"][4:] + "@example.test"
        assert r["sender"] == r["reason"].lower() + "@example.test"
        assert r["name"] in r["body"] and r["figure"] in r["body"]
        assert not any(s["name"] in r["body"] for s in roster if s["sid"] != r["sid"])
        minimum = {
            "CGPA": "minimum is 2.",
            "Attendance": "minimum is 75%.",
            "Behaviour": "meet your student adviser",
        }
        assert minimum[r["reason"]] in r["body"]
        review(r, "approve")
    second = check()
    assert len(second["history"]) == 13
    assert second["reports"][0]["skipped"] == 13
    assert second["reports"][1]["sent"] == 13
    assert {r["status"] for r in second["rows"]} == {"Skipped"}


def test_edits_rejection_and_stale_approval():
    first, second, *_ = check()["rows"]
    review(
        first, "save", first["body"].replace("adviser", "coordinator") + " Thank you."
    )
    review(second, "reject")
    with pytest.raises(ValueError):
        review(first, "approve")
    with pytest.raises(ValueError):
        review(second, "approve")
    assert not snapshot()["history"]
    next_run = check()
    assert next_run["rows"][0]["body"].endswith("Thank you.")
    assert next_run["rows"][1]["status"] == "Skipped"
    with pytest.raises(ValueError):
        review(first, "approve")


def test_concurrent_clicks():
    row = check()["rows"][0]

    def approve(_):
        try:
            review(row, "approve")
            return True
        except ValueError:
            return False

    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        assert sum(pool.map(approve, range(2))) == 1
    assert len(snapshot()["history"]) == 1


@pytest.mark.parametrize("simulate", ["Login failure", "Read failure"])
def test_stop(simulate):
    change(simulate=simulate, automatic=True)
    s = check()
    assert not s["history"] and not s["rows"]
    assert s["reports"][0]["failed"] == 1 and s["reports"][0]["problems"]


def test_missing():
    change(simulate="Missing value")
    s = check()
    assert s["reports"][0]["skipped"] == 1
    assert "Attendance" in s["reports"][0]["problems"][0]
    assert not any(r["sid"] == "SSA-24001" for r in s["rows"])


def test_ambiguous():
    roster = DemoPortal().read("Attendance", "attendance@example.test", "None")
    roster[0]["email"] = roster[1]["email"]
    roster[2]["Behaviour"] = True
    roster[3]["CGPA"] = float("nan")
    assert [r["sid"] for r, error in validate(roster) if error] == [
        r["sid"] for r in roster[:4]
    ]


def test_scheduler_auto_and_cooldown(monkeypatch):
    t = 1800000000
    monkeypatch.setattr(store, "now", lambda: t)
    change(automatic=True)
    assert len(check()["history"]) == 13
    change(schedule="00:00")
    assert store.tick()
    assert not store.tick()
    assert snapshot()["reports"][0]["skipped"] == 13
    t += 7 * 86400
    assert store.tick()
    assert len(snapshot()["history"]) == 26


def test_boundaries():
    rule = DEFAULT.rules["Attendance"]
    assert [classify("Attendance", v, rule) for v in (59, 60, 70, 75)] == [
        "High",
        "Medium",
        "Low",
        None,
    ]
    with pytest.raises(ValidationError):
        change(days=0)
    with pytest.raises(ValidationError):
        change(reviewer="unsafe@university.edu")


def test_model_failure_falls_back_to_review(monkeypatch):
    change(ollama=True, automatic=True)
    fallback = store.opening

    def down(config, reason):
        if config.ollama:
            raise ValueError()
        return fallback(config, reason)

    monkeypatch.setattr(store, "opening", down)
    s = check()
    assert not s["history"] and s["reports"][0]["pending"] == 13
    assert "model unavailable" in s["reports"][0]["problems"][0]


def test_private_edits():
    row = check()["rows"][0]
    for text in ["Hamza Ali", "SSA-24002", "s24002@example.test"]:
        with pytest.raises(ValueError):
            review(row, "approve", row["body"] + text)
    assert not snapshot()["history"]


def test_local_model_never_receives_student_data(monkeypatch):
    import json as js

    import httpx

    def reply(client, path, json):
        assert str(client.base_url) == "http://127.0.0.1:11434"
        assert path == "/api/generate"
        assert all(
            r[k] not in json["prompt"]
            for r in DemoPortal().read("Attendance", "a@example.test", "None")
            for k in ("sid", "name", "email")
        )
        output = {k: v["enum"][-1] for k, v in json["format"]["properties"].items()}
        return httpx.Response(
            200,
            json={"response": js.dumps(output)},
            request=httpx.Request("POST", "http://127.0.0.1:11434"),
        )

    monkeypatch.setattr(httpx.Client, "post", reply)
    change(ollama=True)
    row = check()["rows"][0]
    assert row["body"].startswith("Hello Ayesha Khan,")
    assert "54%" in row["body"]


def batch(rows):
    with store.database(True) as db:
        store.approve_batch(db, [(r["id"], r["body"]) for r in rows])


def test_batch_snapshot_and_rollback():
    original = check()["rows"]
    review(original[-1], "save", original[-1]["body"] + " Best of luck.")
    with pytest.raises(ValueError):
        batch(original)
    assert not snapshot()["history"]
    fresh_rows = snapshot()["rows"]
    with pytest.raises(ValueError):
        batch([fresh_rows[0], fresh_rows[0]])
    assert not snapshot()["history"]
    batch(fresh_rows)
    result = snapshot()
    assert result["reports"][0]["sent"] == 13
    assert result["reports"][0]["pending"] == 0
    assert len({r["sid"] for r in result["history"]}) == 11
    assert any("Best of luck." in r["body"] for r in result["history"])
    with pytest.raises(ValueError):
        batch(fresh_rows)
    assert check()["reports"][0]["skipped"] == 13


def test_batch_respects_rejection_and_new_checks():
    original = check()["rows"]
    review(original[-1], "reject")
    with pytest.raises(ValueError):
        batch(original)
    check()
    with pytest.raises(ValueError):
        batch(original[:-1])
    assert not snapshot()["history"]


def test_weekly_pending_and_manual_holds(monkeypatch):
    from datetime import UTC, datetime

    t = int(datetime(2026, 12, 14, 8, tzinfo=UTC).timestamp())  # Monday
    monkeypatch.setattr(store, "now", lambda: t)
    original = check()["rows"]
    review(original[0], "save", original[0]["body"] + " Please call.")
    change(automatic=True, trigger="weekly", weekday=1, schedule="08:00")
    assert store.tick()
    assert not snapshot()["history"]
    t += 86400
    assert not check()["history"]  # manual checks never send weekly mail
    assert store.tick()
    assert not store.tick()
    state = snapshot()
    assert len(state["history"]) == 12
    assert state["rows"][0]["status"] == "Pending"
    assert state["rows"][0]["body"].endswith("Please call.")
    t += 7 * 86400
    assert store.tick()
    assert len(snapshot()["history"]) == 24
    assert snapshot()["reports"][0]["pending"] == 1


def test_minimum_levels_and_auto_off():
    check()
    change(
        automatic=True,
        trigger="threshold",
        schedule="08:00",
        minimums={"Attendance": "Medium", "Behaviour": "Off", "CGPA": "High"},
    )
    result = check()
    assert sorted(r["figure"] for r in result["history"]) == [
        "1.42",
        "54%",
        "65%",
        "68%",
    ]
    assert result["reports"][0]["pending"] == 9
    assert check()["reports"][0]["skipped"] == 4
    change(automatic=False, minimums=dict.fromkeys(DEFAULT.rules, "Low"))
    assert len(check()["history"]) == 4


def test_delivery_validation():
    with pytest.raises(ValidationError):
        change(automatic=True, trigger="weekly", schedule="")
    with pytest.raises(ValidationError):
        change(weekday=7)
    with pytest.raises(ValidationError):
        change(
            automatic=True,
            trigger="threshold",
            schedule="08:00",
            minimums=dict.fromkeys(DEFAULT.rules, "Off"),
        )
    with pytest.raises(ValidationError):
        change(minimums={"Behaviour": "Very High"})


def test_partial_model_failure_holds_all_automatic_mail(monkeypatch):
    change(ollama=True, automatic=True)

    def fail_late(config, reason):
        if reason == "Behaviour" and config.ollama:
            raise ValueError()
        return fallback(DEFAULT, reason)

    fallback = store.opening
    monkeypatch.setattr(store, "opening", fail_late)
    state = check()
    assert not state["history"] and state["reports"][0]["pending"] == 13
