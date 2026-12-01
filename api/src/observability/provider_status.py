"""Is OpenAI answering? Last known outcome, plus a rate-limited probe.

On 2026-11-30 OpenAI refused every call (429 ``insufficient_quota``) while
``/api/health`` reported healthy, because ``llm_client`` was hard-coded True.
Search, Chat and MCP all embed the question first, so an OpenAI outage takes
all three down.

How it works, without spending money on every health request:

- Every real embedding or chat call records its outcome in one Redis hash
  (``record_success`` / ``record_failure``). Free, and kept fresh by traffic.
- ``/api/health`` trusts that outcome while it is younger than
  ``FRESH_SECONDS``. Otherwise one caller takes a Redis lock (``SET NX EX``)
  and runs a 1-token embedding probe (about $0.00000002), so the probe runs at
  most once per ``FRESH_SECONDS`` however often health is hit.
- A free endpoint such as ``models.list`` would not do: it succeeds with zero
  credits, so it would have missed exactly the outage above.

Only an error code is stored (e.g. ``insufficient_quota``, ``http_503``),
never an error message, which could echo request text.
"""

from time import time as _wall  # bound at import: tests that patch time.time don't shift it
from typing import Any, Callable, Dict, Optional

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    OpenAIError,
)
from redis.exceptions import RedisError

FRESH_SECONDS = 600
SUCCESS_WRITE_INTERVAL_S = 30  # successes are frequent; failures always write
NO_REDIS_CACHE_SECONDS = 60

_KEY = "care_beacon:openai_status"
_LOCK_KEY = "care_beacon:openai_probe_lock"

# HTTP statuses that mean the provider (or our account with it) is not
# serving, as opposed to one bad request (400, 404 on a bad id, 422, ...).
_PROVIDER_DOWN_STATUSES = {401, 403, 429}

# Per-process state: success-write throttle, and the no-Redis fallback cache.
_last_success_write = 0.0
_local_status: Optional[Dict[str, Any]] = None


def _find_openai_error(exc: BaseException) -> Optional[OpenAIError]:
    """Find an OpenAI error in the cause/context chain (callers re-wrap them)."""
    seen = set()
    while exc is not None and id(exc) not in seen:
        if isinstance(exc, OpenAIError):
            return exc
        seen.add(id(exc))
        exc = exc.__cause__ or exc.__context__
    return None


def classify(exc: BaseException) -> Optional[str]:
    """An error code if ``exc`` means OpenAI is not serving us, else None."""
    err = _find_openai_error(exc)
    if err is None:
        return None
    if isinstance(err, APITimeoutError):
        return "timeout"
    if isinstance(err, APIConnectionError):
        return "connection_error"
    if isinstance(err, APIStatusError):
        status = err.status_code
        if status in _PROVIDER_DOWN_STATUSES or status >= 500:
            code = getattr(err, "code", None)
            return code if isinstance(code, str) and code else f"http_{status}"
    return None


def _client(store: Any):
    return getattr(store, "client", None) if store is not None else None


def _write(store: Any, state: Dict[str, Any]) -> None:
    global _local_status
    _local_status = state
    client = _client(store)
    if client is None:
        return
    try:
        client.hset(_KEY, mapping={k: str(v) for k, v in state.items()})
    except RedisError:
        pass


def record_success(store: Any) -> None:
    """Note that an OpenAI call just worked (throttled per process)."""
    global _last_success_write
    now = _wall()
    previous = _local_status or {}
    if previous.get("state") == "ok" and now - _last_success_write < SUCCESS_WRITE_INTERVAL_S:
        return
    _last_success_write = now
    _write(store, {"state": "ok", "code": "", "at": now})


def record_failure(store: Any, exc: BaseException) -> None:
    """Note an OpenAI failure, if ``exc`` is one that means it is down."""
    code = classify(exc)
    if code is not None:
        _write(store, {"state": "error", "code": code, "at": _wall()})


def _read(store: Any) -> Optional[Dict[str, Any]]:
    client = _client(store)
    if client is None:
        return _local_status
    try:
        raw = client.hgetall(_KEY)
    except RedisError:
        return _local_status
    if not raw:
        return None
    raw = {(k.decode() if isinstance(k, bytes) else k): (v.decode() if isinstance(v, bytes) else v)
           for k, v in raw.items()}
    try:
        return {"state": raw["state"], "code": raw.get("code", ""), "at": float(raw["at"])}
    except (KeyError, ValueError):
        return None


def _take_probe_lock(store: Any) -> bool:
    client = _client(store)
    if client is None:
        # No Redis: rely on the in-process cache's shorter freshness instead.
        return True
    try:
        return bool(client.set(_LOCK_KEY, "1", nx=True, ex=FRESH_SECONDS))
    except RedisError:
        return True


def openai_status(store: Any, probe: Callable[[], None]) -> Dict[str, Any]:
    """Return ``{"healthy": bool, "code": str|None, "checked_at": float|None}``.

    Args:
        store: The StatsStore whose Redis client holds the shared status.
        probe: Makes one minimal billable call; raises on failure.
    """
    fresh_for = FRESH_SECONDS if _client(store) is not None else NO_REDIS_CACHE_SECONDS
    status = _read(store)
    now = _wall()
    if status is None or now - status["at"] >= fresh_for:
        if _take_probe_lock(store):
            try:
                probe()
                status = {"state": "ok", "code": "", "at": _wall()}
                _write(store, status)
            except Exception as exc:  # noqa: BLE001 -- any failure is "not serving"
                code = classify(exc) or type(exc).__name__
                status = {"state": "error", "code": code, "at": _wall()}
                _write(store, status)
        # Lock held elsewhere: another caller is probing; use what we have.

    if status is None:
        return {"healthy": True, "code": None, "checked_at": None}  # unknown
    return {
        "healthy": status["state"] == "ok",
        "code": status["code"] or None,
        "checked_at": status["at"],
    }
