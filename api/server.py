"""
FastAPI REST API server for the Compliance Audit Agent.

Configures CORS, registers routes, sets up lifecycle events,
and initializes startup metrics.
"""

import time
import logging
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from config import API_TITLE, API_VERSION, API_HOST, API_PORT
from agent import LLMUnavailableError
from api.routes.health import set_startup_time
from api.routes import health, search, documents, knowledge_graph, audit
from api.routes import evidence
from api.routes import structured_audit

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# Track application boot time
startup_time = time.time()
set_startup_time(startup_time)

app = FastAPI(
    title=API_TITLE,
    version=API_VERSION,
    description=(
        "Production-grade compliance audit agent REST API. "
        "Provides endpoints for compliance auditing, semantic search, "
        "document ingestion, and compliance knowledge graph analysis."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
)

# Enable CORS for frontend integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.exception_handler(LLMUnavailableError)
async def llm_unavailable_handler(request: Request, exc: LLMUnavailableError) -> JSONResponse:
    """Return 503 when the LLM backend (Ollama) is unavailable.

    A compliance audit cannot be produced without a live model, so we fail
    loudly with an actionable message rather than returning fabricated output.
    """
    logger.error("LLM unavailable: %s", exc)
    return JSONResponse(
        status_code=503,
        content={"detail": str(exc)},
    )


# Register routers
app.include_router(health.router)
app.include_router(search.router)
app.include_router(documents.router)
app.include_router(knowledge_graph.router)
app.include_router(audit.router)
app.include_router(evidence.router)
app.include_router(structured_audit.router)


@app.get("/", tags=["Root"])
async def root() -> dict:
    """Root endpoint returning basic API metadata."""
    return {
        "message": "Welcome to the Autonomous Compliance & Audit Agent API",
        "version": API_VERSION,
        "docs": "/docs",
        "status": "online",
    }


if __name__ == "__main__":
    import uvicorn
    logger.info("Starting API server on %s:%d", API_HOST, API_PORT)
    uvicorn.run("api.server:app", host=API_HOST, port=API_PORT, reload=True)
