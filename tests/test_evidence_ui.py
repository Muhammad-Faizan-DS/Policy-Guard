"""Streamlit interaction checks; API tests cover actual multipart uploads."""
from streamlit.testing.v1 import AppTest
from rag.document_ingestor import DocumentIngestor
from tests.test_evidence_foundation import FakeEmbedder, upload


def test_selected_versions_and_query_changes_hide_stale_evidence(tmp_path, monkeypatch):
    ingestor = DocumentIngestor(data_dir=tmp_path / "data", embedder=FakeEmbedder())
    first = upload(ingestor, "Old retention period is one year.")
    second = upload(ingestor, "New retention period is two years.", document_id=first.document_id)
    monkeypatch.setattr("ui.documents.get_ingestor", lambda: ingestor)
    monkeypatch.setattr("rag.evidence_service.get_ingestor", lambda: ingestor)
    monkeypatch.setattr("rag.legacy_documents.list_legacy_documents", lambda: [])
    app = AppTest.from_string("from ui.documents import render_documents\nrender_documents()", default_timeout=60).run()
    assert not app.exception
    assert app.selectbox(key="pg_version").value == second.version_id
    app.text_input(key="pg_query").input("retention").run()
    app.button(key="pg_search").click().run()
    assert not app.exception and not app.error
    assert any("Exact source quotation validated" in c.value for c in app.caption)
    app.selectbox(key="pg_version").select(first.version_id).run()
    assert not any("Exact source quotation validated" in c.value for c in app.caption)
    app.button(key="pg_search").click().run()
    assert app.session_state.pg_evidence[1]["scope"]["document_version_id"] == first.version_id
    app.text_input(key="pg_query").input("contact").run()
    assert not any("Exact source quotation validated" in c.value for c in app.caption)
    assert not app.exception


def test_empty_workspace_renders_upload_and_framework(tmp_path, monkeypatch):
    ingestor = DocumentIngestor(data_dir=tmp_path / "data", embedder=FakeEmbedder())
    monkeypatch.setattr("ui.documents.get_ingestor", lambda: ingestor)
    monkeypatch.setattr("rag.legacy_documents.list_legacy_documents", lambda: [])
    app = AppTest.from_string("from ui.documents import render_documents\nrender_documents()", default_timeout=60).run()
    assert not app.exception and not app.error
    assert app.button(key="pg_ingest").disabled
    assert len(app.selectbox(key="pg_framework").options) == 1
