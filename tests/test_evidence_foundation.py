"""Phase 1 invariants. Fake vectors test isolation, not semantic quality."""
import io
import json
import hashlib
import zipfile
from pathlib import Path
import pytest
from domain.evidence import Citation, EvidenceError
from rag.document_ingestor import DocumentIngestor
from rag.reference_catalog import DATA_DIR, load_catalog
from rag.extraction import extract
from storage.evidence import digest


class FakeEmbedder:
    identity = "test-only-hash-vectors-v1"
    def __init__(self):
        self.hits = self.misses = 0
    def encode(self, texts, profile):
        self.misses += len(texts)
        return [[(byte + 1) / 256 for byte in hashlib.sha256(text.encode()).digest()[:8]] for text in texts]


@pytest.fixture
def ingestor(tmp_path):
    return DocumentIngestor(data_dir=tmp_path / "data", embedder=FakeEmbedder())


def upload(ingestor, text="A notice explains retention and access rights.", **kwargs):
    return ingestor.ingest_document(text.encode(), "policy.txt", "txt", **kwargs)


def citation_for(span):
    return Citation(version_id=span.version_id, source_id=span.source_id, chunk_id=span.chunk_id,
                    start=span.start, end=span.end, quote=span.text)


def test_duplicate_preserves_original_and_avoids_embeddings(ingestor):
    first = upload(ingestor)
    calls = ingestor.index.embedder.misses
    second = upload(ingestor)
    assert second.duplicate and first.version_id == second.version_id
    assert ingestor.index.embedder.misses == calls
    assert len(ingestor.repository.versions()) == 1
    assert ingestor.index.collection.count() == first.chunks_indexed
    assert digest(ingestor.repository.original(first.version_id)) == first.content_sha256


def test_new_version_preserves_parent_and_same_filename_is_not_identity(ingestor):
    first = upload(ingestor, "First policy statement.")
    second = upload(ingestor, "Changed policy statement.", document_id=first.document_id,
                    parent_version_id=first.version_id)
    separate = upload(ingestor, "Separate policy with identical filename.")
    assert second.document_id == first.document_id
    assert second.parent_version_id == first.version_id
    assert second.version_id != first.version_id
    assert separate.document_id != first.document_id
    assert ingestor.repository.original(first.version_id) == b"First policy statement."
    with pytest.raises(EvidenceError, match="Stale"):
        upload(ingestor, "Third", document_id=first.document_id, parent_version_id=first.version_id)


def test_scoped_search_and_restart(ingestor):
    first = upload(ingestor, "Old retention policy.")
    second = upload(ingestor, "New retention policy.", document_id=first.document_id)
    for target in (first, second):
        hits = ingestor.search("retention", version_id=target.version_id)
        assert hits and {h["version_id"] for h in hits} == {target.version_id}
    again = DocumentIngestor(data_dir=ingestor.repository.root, embedder=FakeEmbedder())
    hits = again.search("retention", version_id=first.version_id)
    assert hits[0]["text"] == "Old retention policy."
    assert again.index.cache_hits == 1
    assert again.index.embedder.misses == 0
    assert all(h["version_id"] == second.version_id for h in ingestor.search("retention"))


def test_cache_invalidates_on_scope_and_query(ingestor):
    first = upload(ingestor)
    ingestor.search("retention", version_id=first.version_id)
    ingestor.search("retention", version_id=first.version_id)
    assert (ingestor.index.cache_hits, ingestor.index.cache_misses) == (1, 1)
    second = upload(ingestor, "New text.", document_id=first.document_id)
    ingestor.search("retention", version_id=second.version_id)
    ingestor.search("other query", version_id=first.version_id)
    assert ingestor.index.cache_misses == 3


def test_embedding_cache_survives_restart_and_keys_model_and_profile(tmp_path, monkeypatch):
    import numpy as np
    from rag.evidence_index import CachedEmbedder, _models
    from storage.evidence import EvidenceRepository
    repository = EvidenceRepository(tmp_path / "embedding-cache")
    calls = []
    class Model:
        def encode(self, texts, **kwargs):
            calls.append(texts)
            return np.array([[1.0, 0.0] for _ in texts])
    embedder = CachedEmbedder(repository)
    monkeypatch.setitem(_models, embedder.identity, Model())
    assert embedder.encode(["same", "same"], "profile-1") == [[1.0, 0.0]] * 2
    assert calls == [["same"]]
    restarted = CachedEmbedder(repository)
    restarted.encode(["same"], "profile-1")
    assert restarted.hits == 1 and restarted.misses == 0
    restarted.encode(["same"], "profile-2")
    assert restarted.misses == 1
    restarted.identity += ":new-revision"
    monkeypatch.setitem(_models, restarted.identity, Model())
    restarted.encode(["same"], "profile-1")
    assert restarted.misses == 2


def test_model_and_chunk_profiles_isolate_indexes_and_retrieval(ingestor):
    first = upload(ingestor)
    ingestor.search("retention", version_id=first.version_id)
    other_model = FakeEmbedder()
    other_model.identity = "different-test-model"
    changed = DocumentIngestor(data_dir=ingestor.repository.root, embedder=other_model)
    changed.search("retention", version_id=first.version_id)
    assert changed.index.identity != ingestor.index.identity
    assert changed.index.cache_hits == 0 and changed.index.cache_misses == 1
    smaller = DocumentIngestor(data_dir=ingestor.repository.root, chunk_size=64, chunk_overlap=12,
                               embedder=FakeEmbedder())
    second = upload(smaller, document_id=first.document_id)
    assert first.version_id != second.version_id
    assert second.parent_version_id == first.version_id
    assert smaller.index.identity != ingestor.index.identity


@pytest.mark.parametrize("field,value", [("quote", "invented"), ("source_id", "fake"),
    ("chunk_id", "fake"), ("version_id", "missing"), ("start", 10000), ("end", 10000)])
def test_citation_forgery_is_rejected(ingestor, field, value):
    result = upload(ingestor)
    span = ingestor.repository.get(result.version_id).spans[0]
    citation = citation_for(span)
    assert ingestor.repository.validate_citation(citation)["valid"]
    with pytest.raises(EvidenceError):
        ingestor.repository.validate_citation(citation.model_copy(update={field: value}))


def test_offsets_survive_repeated_text_and_unicode(ingestor):
    small = DocumentIngestor(data_dir=ingestor.repository.root / "small", chunk_size=64, chunk_overlap=12,
                             embedder=FakeEmbedder())
    text = ("Repeated policy clause. Café 🔐 access.\r\n" * 20)
    result = upload(small, text)
    version = small.repository.get(result.version_id)
    assert len(version.spans) > 2
    for span in version.spans:
        assert version.normalized_text[span.start:span.end] == span.text
        assert small.repository.validate_citation(citation_for(span))["valid"]


@pytest.mark.parametrize("content,name,kind", [
    (b"", "empty.txt", "txt"), (b" \n ", "blank.txt", "txt"),
    (b"\xff", "bad.txt", "txt"), (b"\x00binary", "bad.txt", "txt"),
    (b"text", "../secret.txt", "txt"), (b"text", "C:\\secret.txt", "txt"),
    (b"text", "wrong.pdf", "txt"), (b"not pdf", "bad.pdf", "pdf"),
    (b"%PDF-1.7 malformed", "bad.pdf", "pdf"), (b"not a zip", "bad.docx", "docx"),
    (b"text", "script.exe", "txt"),
])
def test_invalid_uploads_do_not_create_versions(ingestor, content, name, kind):
    with pytest.raises(EvidenceError):
        ingestor.ingest_document(content, name, kind)
    assert ingestor.repository.versions() == []


def test_upload_and_extraction_limits(ingestor, monkeypatch):
    monkeypatch.setattr("rag.extraction.MAX_UPLOAD_BYTES", 10)
    with pytest.raises(EvidenceError, match="limit"):
        upload(ingestor, "x" * 11)
    monkeypatch.setattr("rag.extraction.MAX_UPLOAD_BYTES", 1000)
    monkeypatch.setattr("rag.extraction.MAX_EXTRACTED_CHARS", 10)
    with pytest.raises(EvidenceError, match="character limit"):
        upload(ingestor, "x" * 11)


def test_docx_paragraph_table_locations_and_original(ingestor):
    from docx import Document
    doc = Document()
    doc.add_paragraph("Contact our data officer.")
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Retention"
    table.cell(0, 1).text = "Delete after a stated period."
    buffer = io.BytesIO()
    doc.save(buffer)
    result = ingestor.ingest_document(buffer.getvalue(), "policy.docx", "docx")
    record = ingestor.repository.get(result.version_id)
    kinds = {s.location.kind for s in record.spans}
    assert kinds == {"docx_paragraph", "docx_table_cell"}
    assert all(s.location.page is None for s in record.spans)
    assert any(s.location.column == 2 and "Delete" in s.text for s in record.spans)
    assert ingestor.repository.original(result.version_id) == buffer.getvalue()


def test_pdf_pages_and_scanned_page_warning(ingestor):
    from fpdf import FPDF
    pdf = FPDF()
    for text in ["Page one policy.", "Page two policy.", ""]:
        pdf.add_page()
        if text:
            pdf.set_font("Helvetica", size=12)
            pdf.cell(100, 10, text)
    result = ingestor.ingest_document(bytes(pdf.output()), "policy.pdf", "pdf")
    record = ingestor.repository.get(result.version_id)
    assert {s.location.page for s in record.spans} == {1, 2}
    assert any("Page 3" in warning for warning in record.warnings)
    for span in record.spans:
        assert ingestor.repository.validate_citation(citation_for(span))["valid"]


def test_blank_and_encrypted_pdf_rejected():
    from PyPDF2 import PdfWriter
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    buffer = io.BytesIO()
    writer.write(buffer)
    with pytest.raises(EvidenceError):
        extract(buffer.getvalue(), "blank.pdf", "pdf")
    writer.encrypt("test-password")
    buffer = io.BytesIO()
    writer.write(buffer)
    with pytest.raises(EvidenceError, match="Encrypted"):
        extract(buffer.getvalue(), "locked.pdf", "pdf")


def test_docx_zip_bomb_and_wrong_container_rejected():
    for content, error in [(b"x" * 1000000, "compressed"), (b"word", "not a Word")]:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("fake.txt", content)
        with pytest.raises(EvidenceError, match=error):
            extract(buffer.getvalue(), "bad.docx", "docx")


def test_missing_embedding_model_is_explicit_and_upload_retryable(ingestor, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("embedding model unavailable")
    with monkeypatch.context() as context:
        context.setattr(ingestor.index.embedder, "encode", fail)
        with pytest.raises(RuntimeError, match="unavailable"):
            upload(ingestor)
    assert len(ingestor.repository.versions()) == 1
    assert ingestor.index.collection.count() == 0
    recovered = upload(ingestor)
    assert recovered.duplicate and ingestor.index.collection.count() > 0


def test_reference_catalog_all_quotes_match_snapshot():
    catalog = load_catalog()
    assert len(catalog.requirements) == 12
    assert len({r.requirement_id for r in catalog.requirements}) == 12
    for r in catalog.requirements:
        assert catalog.validate_citation(citation_for(r))["valid"]
        assert r.human_review_status == "pending" and r.verification_status == "source_matched"
        assert "already has the information" in r.applicability_context
    bad = citation_for(catalog.requirements[0]).model_copy(update={"quote": "made up"})
    with pytest.raises(EvidenceError):
        catalog.validate_citation(bad)


def test_reference_checksum_and_version_change(tmp_path):
    raw = (DATA_DIR / "gdpr_article13_adopted.xml").read_bytes()
    manifest = json.loads((DATA_DIR / "manifest.json").read_text(encoding="utf-8-sig"))
    (tmp_path / "gdpr_article13_adopted.xml").write_bytes(raw + b"\n")
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(EvidenceError, match="checksum"):
        load_catalog(tmp_path)
    manifest["source_sha256"] = digest(raw + b"\n")
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert load_catalog(tmp_path).version_id != load_catalog().version_id


def test_joint_scope_in_cache_and_reference_isolation(ingestor, monkeypatch):
    import rag.evidence_service as service
    monkeypatch.setattr(service, "get_ingestor", lambda: ingestor)
    v1 = upload(ingestor)
    catalog = load_catalog()
    r1 = service.search_evidence("retention", v1.version_id, catalog.version_id)
    r2 = service.search_evidence("retention", v1.version_id, catalog.version_id)
    assert r2["metrics"]["references"]["retrieval_cache_hits"] == 1
    v2 = upload(ingestor, "New notice", document_id=v1.document_id)
    r3 = service.search_evidence("retention", v2.version_id, catalog.version_id)
    assert r3["metrics"]["references"]["retrieval_cache_misses"] == 1
    assert {r["version_id"] for r in r1["policy_evidence"]} == {v1.version_id}
    assert {r["version_id"] for r in r3["reference_evidence"]} == {catalog.version_id}
    with pytest.raises(EvidenceError):
        service.search_evidence("retention", v1.version_id, "old-or-invented-version")


def test_original_tampering_is_detected(ingestor):
    result = upload(ingestor)
    (ingestor.repository.originals / result.content_sha256).write_bytes(b"tampered")
    with pytest.raises(EvidenceError, match="integrity"):
        ingestor.repository.original(result.version_id)
