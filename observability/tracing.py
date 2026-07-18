"""
Distributed tracing module for the Compliance Audit Agent.

Provides trace ID generation, propagation via context variables,
and a decorator for automatic structured JSON logging of function
calls to both a JSONL audit trail file and the Python logger.

Usage:
    from observability.tracing import trace, set_trace_id

    @trace(component="rag")
    def semantic_search(query: str, n_results: int = 5):
        ...

    # Manually set trace ID for a request context
    set_trace_id("trc_custom1234")
"""

from __future__ import annotations

import functools
import json
import logging
import os
import time
import uuid
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional, TypeVar

logger = logging.getLogger("compliance_audit.tracing")

# ---------------------------------------------------------------------------
# Trace ID propagation via contextvars (async & thread safe)
# ---------------------------------------------------------------------------
_current_trace_id: ContextVar[Optional[str]] = ContextVar(
    "current_trace_id", default=None
)

# Path to the JSONL audit trail log. Read from config (LOG_DIR env var) so a
# deployment where the app directory is read-only (e.g. HF Spaces) can point
# logs at /tmp; the local default is unchanged.
from config import LOG_DIR as _CONFIG_LOG_DIR, AUDIT_TRAIL_FILE as _AUDIT_TRAIL_FILE

_LOG_DIR = Path(_CONFIG_LOG_DIR)
_AUDIT_TRAIL_PATH = _LOG_DIR / _AUDIT_TRAIL_FILE


def _ensure_log_dir() -> None:
    """Create the logs directory if it doesn't already exist."""
    _LOG_DIR.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------

def generate_trace_id() -> str:
    """Generate a unique trace ID with a ``trc_`` prefix.

    Returns:
        A string like ``trc_a1b2c3d4`` (8-char hex suffix from uuid4).
    """
    return f"trc_{uuid.uuid4().hex[:8]}"


def get_current_trace_id() -> Optional[str]:
    """Return the trace ID bound to the current execution context, or *None*."""
    return _current_trace_id.get()


def set_trace_id(trace_id: str) -> None:
    """Manually bind a trace ID to the current execution context.

    Args:
        trace_id: The trace ID string to propagate through subsequent calls.
    """
    _current_trace_id.set(trace_id)


# ---------------------------------------------------------------------------
# Internal logging helpers
# ---------------------------------------------------------------------------

def _summarize_args(args: tuple, kwargs: dict) -> str:
    """Return a compact, truncated summary of function arguments.

    Large arguments are truncated to 200 characters to keep log entries
    readable without losing useful context.
    """
    parts: list[str] = []
    for arg in args:
        rep = repr(arg)
        parts.append(rep if len(rep) <= 200 else rep[:197] + "...")
    for key, value in kwargs.items():
        rep = repr(value)
        parts.append(
            f"{key}={rep}" if len(rep) <= 200 else f"{key}={rep[:197]}..."
        )
    return ", ".join(parts)


def _write_log_entry(entry: dict[str, Any]) -> None:
    """Append a structured JSON log entry to the audit trail file.

    Also emits the entry via the Python logger at INFO level (or ERROR
    for failed entries).
    """
    _ensure_log_dir()

    # Write to JSONL file
    try:
        with open(_AUDIT_TRAIL_PATH, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, default=str) + "\n")
    except OSError as exc:
        logger.error("Failed to write audit trail entry: %s", exc)

    # Also emit through the Python logger
    level = logging.ERROR if entry.get("status") == "failed" else logging.INFO
    logger.log(
        level,
        "[%s] %s.%s — %s (%.1fms)",
        entry.get("trace_id", "?"),
        entry.get("component", "?"),
        entry.get("function", "?"),
        entry.get("status", "?"),
        entry.get("latency_ms", 0),
    )


# ---------------------------------------------------------------------------
# @trace decorator
# ---------------------------------------------------------------------------

# Generic type-var to preserve the decorated function's signature
F = TypeVar("F", bound=Callable[..., Any])


def trace(component: str) -> Callable[[F], F]:
    """Decorator that adds distributed tracing to a function.

    On every call the decorator will:

    1. Obtain (or generate) a trace ID for the current context.
    2. Log a *started* entry with timestamp, component, function name,
       and a summary of the arguments.
    3. Execute the wrapped function.
    4. Log a *completed* (or *failed*) entry including latency in
       milliseconds and, on failure, the error message.
    5. Re-raise any exception after logging it.

    Args:
        component: Logical component name (e.g. ``"rag"``, ``"llm"``,
            ``"tools"``).

    Returns:
        A decorator that wraps the target function with tracing logic.

    Example::

        @trace(component="rag")
        def semantic_search(query: str, n_results: int = 5):
            ...
    """

    def decorator(fn: F) -> F:
        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            # --- resolve / generate trace ID ---
            trace_id = _current_trace_id.get()
            token = None
            if trace_id is None:
                trace_id = generate_trace_id()
                token = _current_trace_id.set(trace_id)

            func_name = fn.__qualname__
            args_summary = _summarize_args(args, kwargs)
            start_ts = datetime.now(timezone.utc).isoformat()
            start_mono = time.perf_counter()

            # --- log: started ---
            _write_log_entry(
                {
                    "timestamp": start_ts,
                    "trace_id": trace_id,
                    "component": component,
                    "function": func_name,
                    "status": "started",
                    "latency_ms": 0.0,
                    "args": args_summary,
                }
            )

            try:
                result = fn(*args, **kwargs)
                latency_ms = (time.perf_counter() - start_mono) * 1000

                # --- log: completed ---
                _write_log_entry(
                    {
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "trace_id": trace_id,
                        "component": component,
                        "function": func_name,
                        "status": "completed",
                        "latency_ms": round(latency_ms, 2),
                        "args": args_summary,
                    }
                )
                return result

            except Exception as exc:
                latency_ms = (time.perf_counter() - start_mono) * 1000

                # --- log: failed ---
                _write_log_entry(
                    {
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "trace_id": trace_id,
                        "component": component,
                        "function": func_name,
                        "status": "failed",
                        "latency_ms": round(latency_ms, 2),
                        "args": args_summary,
                        "error": str(exc),
                        "error_type": type(exc).__qualname__,
                    }
                )
                raise  # always re-raise

            finally:
                # Reset trace_id only if *this* call created it
                if token is not None:
                    _current_trace_id.reset(token)

        return wrapper  # type: ignore[return-value]

    return decorator
