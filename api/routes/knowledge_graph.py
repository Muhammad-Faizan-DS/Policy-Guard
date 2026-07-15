"""
Knowledge Graph endpoints for the Compliance Audit Agent API.

Provides query, statistics, and violation detection over the
compliance knowledge graph backed by NetworkX.
"""

import logging

from fastapi import APIRouter, HTTPException

from api.schemas import KGQueryRequest, KGStatsResponse
from config import KG_FILE_PATH

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/knowledge-graph", tags=["Knowledge Graph"])


def _get_kg_store():
    """Lazily import and instantiate the KnowledgeGraphStore."""
    from kg_store import KnowledgeGraphStore

    return KnowledgeGraphStore(file_path=KG_FILE_PATH)


@router.post("/query")
async def query_knowledge_graph(request: KGQueryRequest) -> dict:
    """Query the knowledge graph neighborhood of an entity.

    Traverses the compliance knowledge graph up to ``depth`` hops from
    the given entity, returning all triplets in the subgraph.

    Parameters
    ----------
    request : KGQueryRequest
        Contains ``entity`` (node name) and ``depth`` (1–5).

    Returns
    -------
    dict
        ``entity``, ``depth``, ``triplets`` (list of [source, relation, target]),
        and ``count`` (number of triplets found).
    """
    try:
        kg = _get_kg_store()
        neighborhood = kg.query_neighborhood(
            entity=request.entity,
            depth=request.depth,
        )
    except Exception as exc:
        logger.error("Knowledge graph query failed: %s", exc)
        raise HTTPException(
            status_code=500,
            detail=f"Knowledge graph query error: {exc}",
        )

    # Convert list of tuples to list of lists for JSON serialization
    triplets = [
        {"source": src, "relation": rel, "target": tgt}
        for src, rel, tgt in neighborhood
    ]

    return {
        "entity": request.entity,
        "depth": request.depth,
        "triplets": triplets,
        "count": len(triplets),
    }


@router.get("/stats", response_model=KGStatsResponse)
async def knowledge_graph_stats() -> KGStatsResponse:
    """Get statistics about the compliance knowledge graph.

    Returns the number of nodes, edges, and a breakdown of
    relationship types with their counts.

    Returns
    -------
    KGStatsResponse
        Graph statistics including node/edge counts and relation distribution.
    """
    try:
        kg = _get_kg_store()
        stats = kg.get_stats()
    except Exception as exc:
        logger.error("Knowledge graph stats retrieval failed: %s", exc)
        raise HTTPException(
            status_code=500,
            detail=f"Knowledge graph stats error: {exc}",
        )

    return KGStatsResponse(
        num_nodes=stats["num_nodes"],
        num_edges=stats["num_edges"],
        relations=stats["relations"],
    )


@router.get("/violations")
async def detect_violations() -> dict:
    """Detect conflicts and violations in the knowledge graph.

    Scans for contradictory relationships between entities (e.g.,
    an entity both ``REQUIRES`` and ``PROHIBITS`` the same target)
    and indirect constraint conflicts via positive relationship paths.

    Returns
    -------
    dict
        ``violations`` (list of violation detail dicts) and ``count``.
    """
    try:
        kg = _get_kg_store()
        violations = kg.find_violations()
    except Exception as exc:
        logger.error("Knowledge graph violation detection failed: %s", exc)
        raise HTTPException(
            status_code=500,
            detail=f"Violation detection error: {exc}",
        )

    return {
        "violations": violations,
        "count": len(violations),
    }
