"""
Bucket — Truth Layer

Stores verifiable execution output. Write only on successful runs.
Fail-closed: rejects writes if trace_id is missing.
Read-only retrieval for verification.
Thread-safe: all mutations are protected by a lock.
"""

import threading

_store: dict[str, dict] = {}
_lock = threading.Lock()


def write(core_output: dict, keshav_output: dict) -> None:
    """
    Persist execution truth. Raises ValueError on missing trace_id (fail-closed).
    No write on failure — caller must not invoke this on failed runs.
    """
    trace_id = core_output.get("trace_id")
    if not trace_id:
        raise ValueError("Bucket: missing trace_id — write rejected")

    with _lock:
        _store[trace_id] = {
            "trace_id": trace_id,
            "keshav_output": keshav_output,
            "core_output": core_output,
        }


def read(trace_id: str) -> dict | None:
    """Retrieve stored truth by trace_id. Returns None if not found."""
    with _lock:
        return _store.get(trace_id)


def clear() -> None:
    """Reset store — for test isolation only."""
    with _lock:
        _store.clear()


def all_trace_ids() -> list[str]:
    """Return all stored trace_ids."""
    with _lock:
        return list(_store.keys())
