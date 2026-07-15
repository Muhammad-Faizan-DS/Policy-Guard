"""
Compliance audit endpoint for the Compliance Audit Agent API.

Integrates:
  1. Semantic Caching: Bypasses LLM for similar past queries (TTL/similarity checked)
  2. LangGraph Agent: Executes full ReAct reasoning loop
  3. Observability: Emits trace records and tracks execution metrics
"""

import logging
import time
from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, HTTPException

from agent import LLMUnavailableError
from api.schemas import AuditRequest, AuditResponse
from observability.tracing import trace, get_current_trace_id, set_trace_id, generate_trace_id
from observability.metrics import get_metrics

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["Audit"])


@router.post("/audit", response_model=AuditResponse)
@trace(component="api")
async def run_compliance_audit(request: AuditRequest) -> AuditResponse:
    """Run a compliance audit query against the agent pipeline.

    Processes the user compliance question. Includes:
      - Optional semantic cache lookup to return instant cached responses.
      - LangGraph agent invocation for real-time ReAct loop and reasoning.
      - Automatically logs structured traces and metrics.

    Parameters
    ----------
    request : AuditRequest
        Contains ``query``, target ``framework``, and ``use_cache`` flag.

    Returns
    -------
    AuditResponse
        The audit result containing response text, confidence score, and metrics.
    """
    start = time.perf_counter()
    metrics = get_metrics()

    # Get current trace ID or generate a new one
    trace_id = get_current_trace_id()
    if not trace_id:
        trace_id = generate_trace_id()
        set_trace_id(trace_id)

    # 1. Semantic Cache Lookup
    if request.use_cache:
        try:
            from rag.cache import get_cache
            cache = get_cache()
            cached_item = cache.get(request.query)
            if cached_item:
                elapsed_ms = (time.perf_counter() - start) * 1000
                metrics.record_cache_event(hit=True)
                metrics.record_latency("api", "audit_cached", elapsed_ms)

                return AuditResponse(
                    trace_id=trace_id,
                    query=request.query,
                    response=cached_item["response"],
                    confidence_score=cached_item["metadata"].get("confidence_score", 0.90),
                    framework=request.framework or cached_item["metadata"].get("framework"),
                    cached=True,
                    latency_ms=round(elapsed_ms, 2),
                    timestamp=datetime.now(timezone.utc),
                )
            else:
                metrics.record_cache_event(hit=False)
        except Exception as exc:
            logger.warning("Semantic cache lookup failed: %s", exc)

    # 2. Agent Execution
    try:
        from agent import run_agent_with_events

        # Run the agent graph. Use a unique thread ID per request to avoid session collision.
        thread_id = f"api_thread_{uuid.uuid4().hex}"
        
        # Invoke agent
        agent_result = run_agent_with_events(
            user_input=request.query,
            thread_id=thread_id,
        )

        response_text = agent_result["response"]
        confidence_score = agent_result["confidence_score"]

        # Parse confidence score if needed
        try:
            from agent import parse_self_reported_confidence
            # If the score returned by helper is default, re-parse from response text
            if confidence_score == 1.0 or confidence_score == 0.90:
                confidence_score = parse_self_reported_confidence(response_text)
        except Exception:
            pass

    except LLMUnavailableError:
        # Surface as 503 via the app-level exception handler, not a generic 500.
        metrics.record_latency("api", "audit_failed", (time.perf_counter() - start) * 1000)
        raise
    except Exception as exc:
        logger.error("Agent execution failed: %s", exc)
        metrics.record_latency("api", "audit_failed", (time.perf_counter() - start) * 1000)
        raise HTTPException(
            status_code=500,
            detail=f"Agent workflow error: {exc}",
        )

    # 3. Store in Semantic Cache
    if request.use_cache and response_text and "error" not in response_text.lower():
        try:
            from rag.cache import get_cache
            cache = get_cache()
            cache.put(
                query=request.query,
                response=response_text,
                metadata={
                    "confidence_score": confidence_score,
                    "framework": request.framework,
                    "critic_status": agent_result.get("critic_status", "PASSED"),
                }
            )
        except Exception as exc:
            logger.warning("Failed to write to semantic cache: %s", exc)

    elapsed_ms = (time.perf_counter() - start) * 1000
    metrics.record_latency("api", "audit", elapsed_ms)

    return AuditResponse(
        trace_id=trace_id,
        query=request.query,
        response=response_text,
        confidence_score=confidence_score,
        framework=request.framework,
        cached=False,
        latency_ms=round(elapsed_ms, 2),
        timestamp=datetime.now(timezone.utc),
    )
