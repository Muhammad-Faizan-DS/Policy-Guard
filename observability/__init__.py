"""
Observability module for the Compliance Audit Agent.

Provides distributed tracing, structured logging, and metrics collection
for monitoring agent performance and maintaining audit trails.
"""

from observability.tracing import (
    trace,
    generate_trace_id,
    get_current_trace_id,
    set_trace_id,
)
from observability.metrics import MetricsCollector, get_metrics

__all__ = [
    "trace",
    "generate_trace_id",
    "get_current_trace_id",
    "set_trace_id",
    "MetricsCollector",
    "get_metrics",
]
