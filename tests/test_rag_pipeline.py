"""
Unit tests for the vector store and RAG pipeline components.
"""

import os
import sys
import shutil
import tempfile
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture
def temp_chroma_dir():
    """Create a temporary directory for ChromaDB."""
    tmp = tempfile.mkdtemp(prefix="chroma_test_")
    yield tmp
    shutil.rmtree(tmp, ignore_errors=True)


class TestComplianceVectorStore:
    """Tests for the ComplianceVectorStore class."""

    def test_init_creates_collection(self, temp_chroma_dir):
        from vector_store import ComplianceVectorStore

        store = ComplianceVectorStore(
            persist_dir=temp_chroma_dir,
            collection_name="test_regulations",
        )
        assert store.count == 0

    def test_index_regulations(self, temp_chroma_dir, sample_regulations):
        from vector_store import ComplianceVectorStore

        store = ComplianceVectorStore(
            persist_dir=temp_chroma_dir,
            collection_name="test_index",
        )
        count = store.index_regulations(sample_regulations)
        assert count == 3  # 2 GDPR + 1 SOC2
        assert store.count == 3

    def test_idempotent_indexing(self, temp_chroma_dir, sample_regulations):
        """Re-indexing should not duplicate documents."""
        from vector_store import ComplianceVectorStore

        store = ComplianceVectorStore(
            persist_dir=temp_chroma_dir,
            collection_name="test_idempotent",
        )
        store.index_regulations(sample_regulations)
        store.index_regulations(sample_regulations)  # second call
        assert store.count == 3  # still 3, not 6

    def test_semantic_search(self, temp_chroma_dir, sample_regulations):
        from vector_store import ComplianceVectorStore

        store = ComplianceVectorStore(
            persist_dir=temp_chroma_dir,
            collection_name="test_search",
        )
        store.index_regulations(sample_regulations)

        results = store.semantic_search("data erasure rights", n_results=2)
        assert len(results) > 0
        assert "framework" in results[0]
        assert "similarity_score" in results[0]
        # Article 17 (right to erasure) should rank highest
        assert results[0]["section"] == "Article 17"

    def test_search_empty_store(self, temp_chroma_dir):
        from vector_store import ComplianceVectorStore

        store = ComplianceVectorStore(
            persist_dir=temp_chroma_dir,
            collection_name="test_empty",
        )
        results = store.semantic_search("anything")
        assert results == []


class TestReranker:
    """Tests for the cross-encoder reranker."""

    @pytest.mark.slow
    def test_rerank_improves_order(self):
        from rag.reranker import CrossEncoderReranker

        reranker = CrossEncoderReranker(top_k=2)
        candidates = [
            {"summary": "Access control policies and procedures", "framework": "SOC 2"},
            {"summary": "Right to erasure of personal data", "framework": "GDPR"},
            {"summary": "Network segmentation requirements", "framework": "PCI-DSS"},
        ]
        results = reranker.rerank("data deletion rights", candidates)
        assert len(results) == 2
        assert "rerank_score" in results[0]
        # GDPR erasure should rank highest for "data deletion rights"
        assert results[0]["framework"] == "GDPR"

    def test_rerank_empty_candidates(self):
        from rag.reranker import CrossEncoderReranker

        reranker = CrossEncoderReranker()
        results = reranker.rerank("test query", [])
        assert results == []


class TestDocumentIngestor:
    """Tests for the document ingestion pipeline."""

    def test_ingest_text_bytes(self, temp_chroma_dir, sample_document_text):
        from rag.document_ingestor import DocumentIngestor

        ingestor = DocumentIngestor(chroma_dir=temp_chroma_dir)
        count = ingestor.ingest_bytes(
            content=sample_document_text.encode("utf-8"),
            filename="test_policy.txt",
            doc_type="txt",
        )
        assert count > 0

    def test_list_ingested_documents(self, temp_chroma_dir, sample_document_text):
        from rag.document_ingestor import DocumentIngestor

        ingestor = DocumentIngestor(chroma_dir=temp_chroma_dir)
        ingestor.ingest_bytes(
            content=sample_document_text.encode("utf-8"),
            filename="policy_v1.txt",
            doc_type="txt",
        )
        docs = ingestor.list_ingested_documents()
        assert len(docs) > 0
        assert any(d["source_file"] == "policy_v1.txt" for d in docs)


class TestSemanticCache:
    """Tests for the semantic cache layer."""

    def test_put_and_get(self, temp_chroma_dir):
        from rag.cache import SemanticCache

        cache = SemanticCache(chroma_dir=temp_chroma_dir)
        cache.put("What is GDPR Article 17?", "The right to erasure...")
        result = cache.get("What is GDPR Article 17?")
        assert result is not None
        assert "right to erasure" in result["response"]

    def test_cache_miss(self, temp_chroma_dir):
        from rag.cache import SemanticCache

        cache = SemanticCache(chroma_dir=temp_chroma_dir)
        result = cache.get("completely unrelated query about astronomy")
        assert result is None

    def test_cache_stats(self, temp_chroma_dir):
        from rag.cache import SemanticCache

        cache = SemanticCache(chroma_dir=temp_chroma_dir)
        cache.put("test query", "test response")
        cache.get("test query")  # hit
        cache.get("unknown query xyz")  # miss
        stats = cache.stats()
        assert "hit_count" in stats
        assert "miss_count" in stats
        assert "total_entries" in stats
