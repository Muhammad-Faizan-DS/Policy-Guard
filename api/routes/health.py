"""
Health check endpoint for the Compliance Audit Agent API.

Pings Ollama, ChromaDB, and the Knowledge Graph store to report
component-level availability. Used by monitoring and load balancers.
"""

import logging
import time

from fastapi import APIRouter

from api.schemas import HealthResponse
from config import KG_FILE_PATH

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["Health"])

# Startup time is set by the server module on application boot
_startup_time: float = time.time()


def set_startup_time(t: float) -> None:
    """Set the application startup time (called once from server.py)."""
    global _startup_time
    _startup_time = t


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """System health check.

    Pings each backend dependency and returns per-component status:
    - **ollama**: Local LLM inference server
    - **chromadb**: Vector store for semantic search
    - **knowledge_graph**: NetworkX graph store for entity-relationship data

    Returns ``"healthy"`` overall if all components are reachable,
    ``"degraded"`` if some are down, or ``"unhealthy"`` if all are down.
    """
    ollama_status = "unknown"
    chromadb_status = "unknown"
    kg_status = "unknown"

    # ── Ollama ────────────────────────────────
    # Healthy requires BOTH the server reachable AND the configured model pulled,
    # since the agent cannot run without the model.
    try:
        from agent import is_ollama_model_ready

        ollama_status = "healthy" if is_ollama_model_ready() else "unhealthy"
    except Exception as exc:
        logger.warning("Ollama health check failed: %s", exc)
        ollama_status = "unhealthy"

    # ── ChromaDB ──────────────────────────────
    try:
        from vector_store import get_vector_store

        vs = get_vector_store()
        _ = vs.count  # Access the property to verify connectivity
        chromadb_status = "healthy"
    except Exception as exc:
        logger.warning("ChromaDB health check failed: %s", exc)
        chromadb_status = "unhealthy"

    # ── Knowledge Graph ───────────────────────
    try:
        from kg_store import KnowledgeGraphStore

        kg = KnowledgeGraphStore(file_path=KG_FILE_PATH)
        _ = kg.get_stats()
        kg_status = "healthy"
    except Exception as exc:
        logger.warning("Knowledge Graph health check failed: %s", exc)
        kg_status = "unhealthy"

    # ── Aggregate status ──────────────────────
    statuses = [ollama_status, chromadb_status, kg_status]
    if all(s == "healthy" for s in statuses):
        overall = "healthy"
    elif all(s == "unhealthy" for s in statuses):
        overall = "unhealthy"
    else:
        overall = "degraded"

    uptime = time.time() - _startup_time

    return HealthResponse(
        status=overall,
        ollama=ollama_status,
        chromadb=chromadb_status,
        knowledge_graph=kg_status,
        version="2.0.0",
        uptime_seconds=round(uptime, 2),
    )
