"""
Pydantic request/response models for the Compliance Audit Agent API.

Defines validated schemas for all API endpoints including audits,
search, document uploads, knowledge graph, and health checks.
"""

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


# ──────────────────────────────────────────────
#  Audit Endpoint Schemas
# ──────────────────────────────────────────────

class AuditRequest(BaseModel):
    """Request body for the compliance audit endpoint."""

    query: str = Field(
        ...,
        min_length=5,
        description="Compliance question or audit request",
    )
    framework: Optional[str] = Field(
        None,
        description="Target compliance framework (e.g., GDPR, SOC 2, HIPAA)",
    )
    use_cache: bool = Field(
        False,
        description="Legacy answer caching is disabled; use version-scoped evidence retrieval instead",
    )


class AuditResponse(BaseModel):
    """Response body returned by the compliance audit endpoint."""

    trace_id: str
    query: str
    response: str
    confidence_score: float
    framework: Optional[str]
    cached: bool = False
    latency_ms: float
    timestamp: datetime
    audit_id: str
    status: str
    requires_human_review: bool
    critic_status: str
    critic_feedback: str
    error: Optional[str] = None


# ──────────────────────────────────────────────
#  Semantic Search Endpoint Schemas
# ──────────────────────────────────────────────

class SearchRequest(BaseModel):
    """Request body for the semantic search endpoint."""

    query: str = Field(..., min_length=3)
    n_results: int = Field(5, ge=1, le=20)
    rerank: bool = Field(
        True,
        description="Apply cross-encoder reranking to improve result relevance",
    )


class SearchResult(BaseModel):
    """A single search result from the vector store."""

    framework: str
    section: str
    title: str
    summary: str
    similarity_score: float
    rerank_score: Optional[float] = None
    provenance: str = "legacy_explanatory_summary"


class SearchResponse(BaseModel):
    """Response body for the semantic search endpoint."""

    results: list[SearchResult]
    total: int
    latency_ms: float


# ──────────────────────────────────────────────
#  Document Upload Endpoint Schemas
# ──────────────────────────────────────────────

class DocumentUploadResponse(BaseModel):
    """Response body returned after a document upload and ingestion."""

    filename: str
    chunks_indexed: int
    doc_type: str
    message: str
    document_id: str
    version_id: str
    parent_version_id: Optional[str] = None
    content_sha256: str
    duplicate: bool
    status: str
    warnings: list[str] = Field(default_factory=list)


class EvidenceSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=10000)
    document_version_id: str
    framework_version_id: str
    n_results: int = Field(default=5, ge=1, le=20)


# ──────────────────────────────────────────────
#  Knowledge Graph Endpoint Schemas
# ──────────────────────────────────────────────

class KGStatsResponse(BaseModel):
    """Statistics about the compliance knowledge graph."""

    num_nodes: int
    num_edges: int
    relations: dict


class KGQueryRequest(BaseModel):
    """Request body for querying the knowledge graph neighborhood."""

    entity: str
    depth: int = Field(1, ge=1, le=5)


# ──────────────────────────────────────────────
#  Health Check Endpoint Schemas
# ──────────────────────────────────────────────

class HealthResponse(BaseModel):
    """System health check response with component statuses."""

    status: str
    # Active LLM backend. `llm` is the provider-neutral status; `ollama` is kept
    # for existing consumers and reports "not_applicable" when the configured
    # provider is not Ollama, so a Gemini deployment is never marked degraded
    # for a local Ollama server being down.
    llm_provider: str
    llm_model: str
    llm: str
    ollama: str
    chromadb: str
    knowledge_graph: str
    version: str
    uptime_seconds: float
