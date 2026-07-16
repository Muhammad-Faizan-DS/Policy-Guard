"""
Health check endpoint for the Compliance Audit Agent API.

Pings Ollama, ChromaDB, and the Knowledge Graph store to report
component-level availability. Used by monitoring and load balancers.
"""

import logging
import time

from fastapi import APIRouter

from api.schemas import HealthResponse
from config import KG_FILE_PATH, LLM_PROVIDER
from llm_factory import active_model_name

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
    - **llm**: The configured LLM backend (see ``llm_provider``/``llm_model``)
    - **chromadb**: Vector store for semantic search
    - **knowledge_graph**: NetworkX graph store for entity-relationship data

    Returns ``"healthy"`` overall if all components are reachable,
    ``"degraded"`` if some are down, or ``"unhealthy"`` if all are down.

    Ollama is only a dependency when ``llm_provider`` is ``ollama``; under
    Gemini it reports ``not_applicable`` and never affects overall status.
    """
    llm_status = "unknown"
    chromadb_status = "unknown"
    kg_status = "unknown"

    # ── LLM backend ───────────────────────────
    # For Ollama, healthy requires BOTH the server reachable AND the configured
    # model pulled. For Gemini, it requires GOOGLE_API_KEY to be present.
    try:
        from llm_factory import is_llm_ready

        llm_status = "healthy" if is_llm_ready() else "unhealthy"
    except Exception as exc:
        logger.warning("LLM health check failed: %s", exc)
        llm_status = "unhealthy"

    ollama_status = llm_status if LLM_PROVIDER == "ollama" else "not_applicable"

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
    # Only real dependencies count: the inactive provider must not drag the
    # overall status down.
    statuses = [llm_status, chromadb_status, kg_status]
    if all(s == "healthy" for s in statuses):
        overall = "healthy"
    elif all(s == "unhealthy" for s in statuses):
        overall = "unhealthy"
    else:
        overall = "degraded"

    uptime = time.time() - _startup_time

    return HealthResponse(
        status=overall,
        llm_provider=LLM_PROVIDER,
        llm_model=active_model_name(),
        llm=llm_status,
        ollama=ollama_status,
        chromadb=chromadb_status,
        knowledge_graph=kg_status,
        version="2.0.0",
        uptime_seconds=round(uptime, 2),
    )
