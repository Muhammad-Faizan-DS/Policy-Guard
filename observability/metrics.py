"""
Metrics collection module for the Compliance Audit Agent.

Provides a thread-safe, singleton ``MetricsCollector`` for recording
latency measurements, tool-call counts, cache hit/miss rates, and
rerank statistics.  Aggregated summaries can be retrieved at any time
for dashboards, reports, or logging.

Usage:
    from observability.metrics import get_metrics

    metrics = get_metrics()
    metrics.record_latency("rag", "semantic_search", 42.5)
    metrics.record_tool_call("web_search")
    metrics.record_cache_event(hit=True)
    summary = metrics.get_summary()
"""

from __future__ import annotations

import threading
from collections import defaultdict
from typing import Any


class MetricsCollector:
    """Thread-safe singleton that aggregates runtime performance metrics.

    Metrics tracked
    ---------------
    * **Latency** — per *(component, operation)* pair: total, count, min, max.
    * **Tool calls** — invocation count per tool name.
    * **Cache** — hit and miss counters (derives hit-rate).
    * **Reranking** — per-query candidate-in / candidate-out counts.

    All public methods acquire an internal ``threading.Lock`` so the
    collector is safe to share across threads.
    """

    _instance: MetricsCollector | None = None
    _lock_cls = threading.Lock()  # class-level lock for singleton creation

    def __new__(cls) -> MetricsCollector:
        """Ensure only one instance exists (singleton pattern)."""
        with cls._lock_cls:
            if cls._instance is None:
                instance = super().__new__(cls)
                instance._initialized = False
                cls._instance = instance
            return cls._instance

    def __init__(self) -> None:
        if self._initialized:
            return
        self._lock = threading.Lock()

        # Latency: keyed by (component, operation)
        self._latencies: dict[tuple[str, str], list[float]] = defaultdict(list)

        # Tool call counts: keyed by tool_name
        self._tool_calls: dict[str, int] = defaultdict(int)

        # Cache hit / miss counters
        self._cache_hits: int = 0
        self._cache_misses: int = 0

        # Rerank records
        self._rerank_records: list[dict[str, Any]] = []

        # Total request counter
        self._total_requests: int = 0

        self._initialized = True

    # ------------------------------------------------------------------
    # Recording methods
    # ------------------------------------------------------------------

    def record_latency(
        self, component: str, operation: str, latency_ms: float
    ) -> None:
        """Record a latency measurement for a component/operation pair.

        Args:
            component: Logical component name (e.g. ``"rag"``).
            operation: Operation name (e.g. ``"semantic_search"``).
            latency_ms: Elapsed time in milliseconds.
        """
        with self._lock:
            self._latencies[(component, operation)].append(latency_ms)
            self._total_requests += 1

    def record_tool_call(self, tool_name: str) -> None:
        """Increment the invocation counter for *tool_name*.

        Args:
            tool_name: Name of the tool that was invoked.
        """
        with self._lock:
            self._tool_calls[tool_name] += 1

    def record_cache_event(self, hit: bool) -> None:
        """Record a cache hit or miss.

        Args:
            hit: ``True`` for a cache hit, ``False`` for a miss.
        """
        with self._lock:
            if hit:
                self._cache_hits += 1
            else:
                self._cache_misses += 1

    def record_rerank(
        self, query: str, candidates_in: int, candidates_out: int
    ) -> None:
        """Record a reranking event.

        Args:
            query: The search query that triggered reranking.
            candidates_in: Number of candidates before reranking.
            candidates_out: Number of candidates after reranking.
        """
        with self._lock:
            self._rerank_records.append(
                {
                    "query": query,
                    "candidates_in": candidates_in,
                    "candidates_out": candidates_out,
                }
            )

    # ------------------------------------------------------------------
    # Summary / reset
    # ------------------------------------------------------------------

    def get_summary(self) -> dict[str, Any]:
        """Return an aggregated snapshot of all collected metrics.

        Returns:
            A dictionary with the following top-level keys:

            * ``total_requests`` — total ``record_latency`` calls.
            * ``latency_by_component`` — nested dict with *avg*, *min*,
              *max*, and *count* per ``(component, operation)`` key.
            * ``tool_calls`` — mapping of tool name → call count.
            * ``cache`` — dict with *hits*, *misses*, and *hit_rate*.
            * ``rerank`` — list of rerank event dicts.
        """
        with self._lock:
            # --- latency aggregation ---
            latency_summary: dict[str, dict[str, Any]] = {}
            for (comp, op), values in self._latencies.items():
                key = f"{comp}.{op}"
                latency_summary[key] = {
                    "avg_ms": round(sum(values) / len(values), 2),
                    "min_ms": round(min(values), 2),
                    "max_ms": round(max(values), 2),
                    "count": len(values),
                }

            # --- cache hit rate ---
            total_cache = self._cache_hits + self._cache_misses
            cache_hit_rate = (
                round(self._cache_hits / total_cache, 4)
                if total_cache > 0
                else 0.0
            )

            return {
                "total_requests": self._total_requests,
                "latency_by_component": latency_summary,
                "tool_calls": dict(self._tool_calls),
                "cache": {
                    "hits": self._cache_hits,
                    "misses": self._cache_misses,
                    "hit_rate": cache_hit_rate,
                },
                "rerank": list(self._rerank_records),
            }

    def reset(self) -> None:
        """Reset all counters and recorded data to zero."""
        with self._lock:
            self._latencies.clear()
            self._tool_calls.clear()
            self._cache_hits = 0
            self._cache_misses = 0
            self._rerank_records.clear()
            self._total_requests = 0


def get_metrics() -> MetricsCollector:
    """Return the global singleton ``MetricsCollector`` instance.

    This is the recommended entry-point for obtaining the collector::

        from observability.metrics import get_metrics
        metrics = get_metrics()
        metrics.record_tool_call("web_search")
    """
    return MetricsCollector()
