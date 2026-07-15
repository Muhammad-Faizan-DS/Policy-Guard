"""
Semantic search endpoint for the Compliance Audit Agent API.

Provides two-stage retrieval:
  1. Bi-encoder: Fast approximate search via ChromaDB cosine similarity
  2. Cross-encoder (optional): Precise reranking of top candidates
"""

import logging
import time

from fastapi import APIRouter, HTTPException

from api.schemas import SearchRequest, SearchResponse, SearchResult

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["Search"])


@router.post("/search", response_model=SearchResponse)
async def semantic_search(request: SearchRequest) -> SearchResponse:
    """Search the compliance regulation vector store.

    Performs semantic similarity search over indexed regulations.
    When ``rerank=True`` (default), results are refined using a
    cross-encoder model for higher-quality relevance ranking.

    Parameters
    ----------
    request : SearchRequest
        Contains ``query``, ``n_results``, and ``rerank`` flag.

    Returns
    -------
    SearchResponse
        Ranked list of matching regulations with similarity scores.
    """
    start = time.perf_counter()

    try:
        from vector_store import get_vector_store

        vs = get_vector_store()
    except Exception as exc:
        logger.error("Failed to initialize vector store: %s", exc)
        raise HTTPException(
            status_code=503,
            detail=f"Vector store unavailable: {exc}",
        )

    try:
        # Stage 1 — bi-encoder retrieval
        candidates = vs.semantic_search(
            query=request.query,
            n_results=request.n_results if not request.rerank else max(request.n_results, 20),
        )
    except Exception as exc:
        logger.error("Semantic search failed: %s", exc)
        raise HTTPException(
            status_code=500,
            detail=f"Search error: {exc}",
        )

    # Stage 2 — optional cross-encoder reranking
    if request.rerank and candidates:
        try:
            from rag.reranker import get_reranker

            reranker = get_reranker()
            if reranker.is_available:
                candidates = reranker.rerank(
                    query=request.query,
                    candidates=candidates,
                    text_key="summary",
                )
                # Trim to requested count after reranking
                candidates = candidates[: request.n_results]
            else:
                logger.info("Cross-encoder unavailable; returning bi-encoder results.")
                candidates = candidates[: request.n_results]
        except Exception as exc:
            logger.warning("Reranking failed, falling back to bi-encoder results: %s", exc)
            candidates = candidates[: request.n_results]
    else:
        candidates = candidates[: request.n_results]

    # Build response models
    results = [
        SearchResult(
            framework=c.get("framework", ""),
            section=c.get("section", ""),
            title=c.get("title", ""),
            summary=c.get("summary", ""),
            similarity_score=c.get("similarity_score", 0.0),
            rerank_score=c.get("rerank_score"),
        )
        for c in candidates
    ]

    elapsed_ms = (time.perf_counter() - start) * 1000

    return SearchResponse(
        results=results,
        total=len(results),
        latency_ms=round(elapsed_ms, 2),
    )
