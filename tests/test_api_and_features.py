"""
Tests for the FastAPI REST API endpoints.

Uses httpx.AsyncClient for testing without starting a real server.
"""

import os
import sys
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from httpx import AsyncClient, ASGITransport
import pytest_asyncio


@pytest_asyncio.fixture
async def client():
    """Create an async test client for the FastAPI app."""
    from api.server import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


class TestHealthEndpoint:
    """Tests for GET /api/v1/health."""

    @pytest.mark.asyncio
    async def test_health_returns_200(self, client):
        response = await client.get("/api/v1/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] in ("healthy", "degraded")
        assert "version" in data
        assert "chromadb" in data

    @pytest.mark.asyncio
    async def test_root_endpoint(self, client):
        response = await client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert "docs" in data


class TestSearchEndpoint:
    """Tests for POST /api/v1/search."""

    @pytest.mark.asyncio
    async def test_search_basic(self, client):
        response = await client.post(
            "/api/v1/search",
            json={"query": "data encryption requirements", "n_results": 3, "rerank": False},
        )
        assert response.status_code == 200
        data = response.json()
        assert "results" in data
        assert "total" in data
        assert "latency_ms" in data

    @pytest.mark.asyncio
    async def test_search_validation_error(self, client):
        response = await client.post(
            "/api/v1/search",
            json={"query": "ab"},  # too short (min_length=3)
        )
        assert response.status_code == 422


class TestDocumentsEndpoint:
    """Tests for /api/v1/documents."""

    @pytest.mark.asyncio
    async def test_list_documents(self, client):
        response = await client.get("/api/v1/documents")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)


class TestKnowledgeGraphEndpoint:
    """Tests for /api/v1/knowledge-graph."""

    @pytest.mark.asyncio
    async def test_kg_stats(self, client):
        response = await client.get("/api/v1/knowledge-graph/stats")
        assert response.status_code == 200
        data = response.json()
        assert "num_nodes" in data
        assert "num_edges" in data

    @pytest.mark.asyncio
    async def test_kg_violations(self, client):
        response = await client.get("/api/v1/knowledge-graph/violations")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, dict)
        assert "violations" in data
        assert isinstance(data["violations"], list)


class TestObservability:
    """Tests for observability modules."""

    def test_trace_id_generation(self):
        from observability.tracing import generate_trace_id

        tid = generate_trace_id()
        assert tid.startswith("trc_")
        assert len(tid) > 8

    def test_metrics_collector(self):
        from observability.metrics import MetricsCollector

        mc = MetricsCollector()
        mc.reset()
        mc.record_latency("test", "search", 150.0)
        mc.record_tool_call("search_regulations")
        mc.record_cache_event(hit=True)
        mc.record_cache_event(hit=False)

        summary = mc.get_summary()
        assert summary["total_requests"] >= 1
        assert summary["cache"]["hit_rate"] == 0.5


class TestPDFGenerator:
    """Tests for PDF report generation."""

    def test_generate_pdf(self, sample_audit_data):
        from reports.pdf_generator import generate_audit_pdf

        pdf_bytes = generate_audit_pdf(sample_audit_data)
        assert isinstance(pdf_bytes, bytes)
        assert len(pdf_bytes) > 100
        # PDF magic bytes
        assert pdf_bytes[:4] == b"%PDF"
