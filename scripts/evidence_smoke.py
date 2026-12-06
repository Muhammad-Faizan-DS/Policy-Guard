"""Run isolated Phase 1 checks with real cached MiniLM embeddings, no LLM.

From the repository root: python scripts/evidence_smoke.py [--ui]
Model files must already be cached. Never points at normal application stores.
"""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ui", action="store_true", help="Also exercise the actual Streamlit app with AppTest")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    with tempfile.TemporaryDirectory(prefix="policyguard_smoke_", ignore_cleanup_errors=True) as directory:
        for key, relative in {"CHROMA_DIR": "chroma", "CHECKPOINT_DB": "checkpoints.db",
            "KG_FILE": "graph.json", "LOG_DIR": "logs", "REPORTS_DIR": "reports",
            "UPLOAD_DIR": "uploads", "POLICYGUARD_DATA_DIR": "evidence"}.items():
            os.environ[key] = str(Path(directory) / relative)
        os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", LLM_PROVIDER="ollama",
                          ANONYMIZED_TELEMETRY="False")
        from fastapi.testclient import TestClient
        from api.server import app
        from rag.document_ingestor import get_ingestor
        timings = {}
        started = time.perf_counter()
        with TestClient(app) as client:
            def upload(data, **fields):
                response = client.post("/api/v1/documents", files={"file": ("synthetic-notice.txt", data, "text/plain")}, data=fields)
                assert response.status_code == 200, response.text
                return response.json()
            original = b"Synthetic demonstration only. We retain customer records for one year. Contact privacy@example.test for questions."
            first = upload(original)
            timings["first_upload_seconds"] = round(time.perf_counter() - started, 3)
            embedder = get_ingestor().index.embedder
            misses = embedder.misses
            duplicate = upload(original)
            assert duplicate["version_id"] == first["version_id"] and duplicate["duplicate"]
            assert embedder.misses == misses
            second = upload(original.replace(b"one year", b"two years"), document_id=first["document_id"],
                            parent_version_id=first["version_id"])
            assert client.get(f"/api/v1/document-versions/{first['version_id']}/original").content == original
            framework = client.get("/api/v1/frameworks").json()[0]
            query = {"query": "How long will personal data be retained?", "document_version_id": first["version_id"],
                     "framework_version_id": framework["version_id"], "n_results": 3}
            started = time.perf_counter()
            response = client.post("/api/v1/evidence/search", json=query)
            assert response.status_code == 200, response.text
            result = response.json()
            timings["first_retrieval_seconds"] = round(time.perf_counter() - started, 3)
            assert result["policy_evidence"] and result["reference_evidence"]
            for row in result["policy_evidence"] + result["reference_evidence"]:
                citation = {k: row[k] for k in ("version_id", "source_id", "chunk_id", "start", "end")}
                citation["quote"] = row["text"]
                assert client.post("/api/v1/evidence/validate", json=citation).json()["valid"]
            started = time.perf_counter()
            repeat = client.post("/api/v1/evidence/search", json=query).json()
            timings["repeated_retrieval_seconds"] = round(time.perf_counter() - started, 3)
            assert repeat["metrics"]["references"]["retrieval_cache_hits"] == 1
            changed = client.post("/api/v1/evidence/search", json=query | {"document_version_id": second["version_id"]}).json()
            assert {row["version_id"] for row in changed["policy_evidence"]} == {second["version_id"]}
            assert changed["metrics"]["references"]["retrieval_cache_misses"] == 1
        if args.ui:
            from streamlit.testing.v1 import AppTest
            ui = AppTest.from_file(str(root / "app.py"), default_timeout=120).run()
            assert not ui.exception, ui.exception
            ui.text_input(key="pg_query").input("retention").run()
            ui.button(key="pg_search").click().run()
            assert not ui.exception and not ui.error
            assert ui.session_state.pg_evidence[1]["scope"]["document_version_id"] == second["version_id"]
            ui.selectbox(key="pg_version").select(first["version_id"]).run()
            assert not any("Exact source quotation validated" in c.value for c in ui.caption)
        print(json.dumps({"status": "passed", "embedding_model": embedder.identity,
            "duplicate_additional_embeddings": 0, "versions_preserved": 2,
            "top_reference": result["reference_evidence"][0]["requirement_id"],
            "validated_citations": len(result["policy_evidence"]) + len(result["reference_evidence"]),
            "ui_app_test": "passed" if args.ui else "not_requested", "llm_calls": 0,
            "timings": timings, "note": "One synthetic smoke run, not an accuracy or performance benchmark."}, indent=2))


if __name__ == "__main__":
    main()
