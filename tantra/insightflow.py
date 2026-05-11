"""
InsightFlow — Observability Layer

Read-only. Emits structured events from KESHAV output.
Never mutates core output. Exposes traces, failures, and execution visibility.
Thread-safe: event list mutations are protected by a lock.
"""

import logging
import threading

logger = logging.getLogger("insightflow")

_events: list[dict] = []
_lock = threading.Lock()


def emit(keshav_output: dict) -> None:
    """
    Emit a structured observability event from KESHAV output.
    Read-only: does not modify keshav_output.
    """
    if keshav_output.get("status") == "FAIL":
        event = {
            "type": "FAILURE",
            "trace_id": keshav_output.get("trace_id", ""),
            "reason": keshav_output.get("reason"),
        }
    else:
        event = {
            "type": "EXECUTION",
            "trace_id": keshav_output.get("trace_id"),
            "root_cause": keshav_output.get("root_cause"),
            "impact_score": keshav_output.get("impact_score"),
            "severity": keshav_output.get("severity"),
            "resolution_signal": keshav_output.get("resolution_signal"),
        }
    _lock.acquire()
    _events.append(event)
    _lock.release()
    logger.info("insightflow | %s", event)


def get_events() -> list[dict]:
    """Return all emitted events (read-only copy)."""
    with _lock:
        return list(_events)


def get_failures() -> list[dict]:
    """Return only failure events."""
    with _lock:
        return [e for e in _events if e["type"] == "FAILURE"]


def clear() -> None:
    """Reset event log — for test isolation only."""
    with _lock:
        _events.clear()
