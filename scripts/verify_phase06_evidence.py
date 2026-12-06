"""Verify browser answers against real model-run records in the fictional fixture."""
import argparse
import json
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parents[1]


def main(offline=False):
    log = ROOT / "logs" / ("v3-phase07" if offline else "v3-phase06")
    browser = json.loads((log / "browser-evidence.json").read_text(encoding="utf-8"))
    runtime = Path(json.loads((log / "current.json").read_text())["directory"]).resolve()
    assert runtime.parent == log.resolve() and runtime.name.startswith("live-")
    database = (runtime / "records.sqlite3").as_uri() + "?mode=ro"
    with sqlite3.connect(database, uri=True) as connection:
        connection.row_factory = sqlite3.Row
        contract_id = browser["contract_id"]
        contract = connection.execute("SELECT title FROM contracts WHERE id=?", (contract_id,)).fetchone()
        assert contract and contract["title"] == "Phase 06 fictional transport lifecycle"
        rows = connection.execute("""
            SELECT m.id, m.job_id, m.role, m.requested_model, m.actual_model, m.provider,
                   m.prompt_version, m.input_hash, m.source_hashes, m.validation, m.output,
                   m.timing, m.error_code
            FROM model_runs AS m JOIN jobs AS j ON j.id=m.job_id
            WHERE j.contract_id=? ORDER BY m.created_at
        """, (contract_id,)).fetchall()
        runs = [dict(row) for row in rows]
        for run in runs:
            for key in ("source_hashes", "validation", "output", "timing"):
                if run[key] is not None:
                    run[key] = json.loads(run[key])
        successful = {r["id"]: r for r in runs if r["validation"].get("valid") and not r["error_code"]}
        actual = sorted({r["actual_model"] for r in successful.values()})
        assert actual == sorted(browser["actualModels"])
        expected_roles = {"phi3:mini", "granite3.3:2b"} if offline else {"openai/gpt-oss-120b", "openai/gpt-oss-20b"}
        assert set(actual) == {"gemma3:4b", "llama3.1:8b", "qwen2.5:3b"} | expected_roles
        messages = browser["history"]["messages"]
        fee_question = next(m for m in messages if m["content"] == "What cancellation fee is payable?" and m["role"] == "user")
        fee_answer = next(m for m in messages if m["role"] == "assistant" and m["job_id"] == fee_question["job_id"])
        fee_run = successful[fee_answer["answer"]["model"]["run_id"]]
        assert fee_answer["job_state"] == "completed" and fee_answer["answer"]["mode"] == "fresh_generation"
        assert fee_run["job_id"] == fee_question["job_id"] and fee_run["output"]["insufficient"]
        assert fee_answer["answer"]["version_id"] == browser["version_id"]
        deadline_answers = [m["answer"] for m in messages if m["role"] == "assistant"
                            and "30 minutes" in m["content"] and m["answer"]["citations"]]
        assert {a["mode"] for a in deadline_answers} == {"fresh_generation", "cache"}
        assert len({a["model"]["run_id"] for a in deadline_answers}) == 1
        for m in messages:
            if m["role"] != "assistant" or not m["answer"]["model"]:
                continue
            answer = m["answer"]
            run = successful[answer["model"]["run_id"]]
            assert run["actual_model"] == "llama3.1:8b"
            if answer["mode"] != "cache":
                assert m["job_id"] == run["job_id"]
            for citation in answer["citations"]:
                chunk = connection.execute("SELECT text,document_version_id FROM source_chunks WHERE id=?", (citation["source_id"],)).fetchone()
                assert chunk and chunk["document_version_id"] == citation["document_version_id"]
                assert citation["quote"] in chunk["text"]
        assert browser["exported"]["status"] == "approved"
        assert len({a["authorized_user_id"] for a in browser["exported"]["approvals"] if a["approval_id"]}) == 2
    result = {"contract_id": contract_id, "version_id": browser["version_id"], "models": actual,
              "fee_question_job_id": fee_question["job_id"], "fee_answer": fee_run["output"], "runs": runs}
    if offline:
        assert all(r["provider"] == "ollama" for r in runs)
        events = [json.loads(line) for line in (runtime / "network.jsonl").read_text().splitlines()]
        assert len({e["pid"] for e in events if e["event"] == "guard_started"}) >= 3
        assert not any(e["event"] == "denied" for e in events)
        result["network"] = {"python_guard_processes":len({e["pid"] for e in events}), "external_attempts":0,
                             "scope":"Guarded Python API, worker and parser. Edge external name resolution disabled."}
    (log / "verified-model-trace.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"Verified {len(successful)} valid runs across five models, citation spans and the fee question's exact job.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Check the Phase 07 local-model browser fixture")
    main(parser.parse_args().offline)
