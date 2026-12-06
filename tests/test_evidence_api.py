"""API contract tests with real storage, synthetic content and test vectors."""
import pytest
from fastapi.testclient import TestClient
from rag.document_ingestor import DocumentIngestor
from tests.test_evidence_foundation import FakeEmbedder


@pytest.fixture
def client(tmp_path, monkeypatch):
    from api.server import app
    ingestor = DocumentIngestor(data_dir=tmp_path / "data", embedder=FakeEmbedder())
    monkeypatch.setattr("api.routes.documents.get_ingestor", lambda: ingestor)
    monkeypatch.setattr("rag.evidence_service.get_ingestor", lambda: ingestor)
    with TestClient(app) as client:
        yield client


def post_file(client, text=b"Our notice explains retention periods and contact details.", **data):
    return client.post("/api/v1/documents", files={"file": ("notice.txt", text, "text/plain")}, data=data)


def test_upload_version_download_retrieve_and_validate(client):
    first = post_file(client)
    assert first.status_code == 200, first.text
    first = first.json()
    duplicate = post_file(client).json()
    assert duplicate["duplicate"] and duplicate["version_id"] == first["version_id"]
    second = post_file(client, b"Changed notice with new contact details.", document_id=first["document_id"],
                       parent_version_id=first["version_id"]).json()
    assert second["parent_version_id"] == first["version_id"]
    assert len(client.get(f"/api/v1/documents/{first['document_id']}/versions").json()) == 2
    assert client.get(f"/api/v1/document-versions/{first['version_id']}/original").content.startswith(b"Our notice")
    fw = client.get("/api/v1/frameworks").json()[0]
    assert fw["requirements"] == 12 and fw["human_review_status"] == "pending"
    response = client.post("/api/v1/evidence/search", json={"query": "retention", "document_version_id": first["version_id"],
                         "framework_version_id": fw["version_id"]})
    assert response.status_code == 200, response.text
    result = response.json()
    assert {r["version_id"] for r in result["policy_evidence"]} == {first["version_id"]}
    for row in [result["policy_evidence"][0], result["reference_evidence"][0]]:
        citation = {key: row[key] for key in ("source_id", "chunk_id", "version_id", "start", "end")}
        citation["quote"] = row["text"]
        assert client.post("/api/v1/evidence/validate", json=citation).json()["valid"]
        citation["quote"] = "Invented passage."
        assert client.post("/api/v1/evidence/validate", json=citation).status_code == 400


def test_empty_oversize_and_wrong_version_are_explicit(client, monkeypatch):
    assert post_file(client, b" \n ").status_code == 400
    monkeypatch.setattr("api.routes.documents.MAX_UPLOAD_BYTES", 10)
    assert post_file(client, b"x" * 11).status_code == 413
    assert client.get("/api/v1/document-versions/not-real").status_code == 404
    assert client.post("/api/v1/evidence/search", json={"query": "test", "document_version_id": "missing",
                          "framework_version_id": "missing"}).status_code == 400
    assert client.post("/api/v1/evidence/search", json={"query": "test"}).status_code == 422


def test_index_failure_returns_503_and_original_is_preserved(client, monkeypatch):
    from api.routes.documents import get_ingestor
    ingestor = get_ingestor()
    def fail(*args, **kwargs):
        raise RuntimeError("Model unavailable")
    monkeypatch.setattr(ingestor.index.embedder, "encode", fail)
    assert post_file(client).status_code == 503
    docs = client.get("/api/v1/documents").json()
    assert docs[0]["index_status"] == "PRESERVED_NOT_INDEXED"
    assert client.get(f"/api/v1/document-versions/{docs[0]['version_id']}/original").status_code == 200


def test_answer_cache_is_disabled_before_model_call(client, monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("No LLM call should be made")
    monkeypatch.setattr("agent.run_agent_with_events", fail)
    response = client.post("/api/v1/audit", json={"query": "Test policy", "use_cache": True})
    assert response.status_code == 400
    assert "caching is disabled" in response.text


@pytest.mark.parametrize("rerank", [False, True])
def test_search_forwards_rerank_once(client, monkeypatch, rerank):
    calls = []
    class Store:
        def semantic_search(self, **kwargs):
            calls.append(kwargs)
            return []
    monkeypatch.setattr("vector_store.get_vector_store", lambda: Store())
    result = client.post("/api/v1/search", json={"query": "retention", "n_results": 8, "rerank": rerank})
    assert result.status_code == 200
    assert calls == [{"query": "retention", "n_results": 8, "rerank": rerank}]
