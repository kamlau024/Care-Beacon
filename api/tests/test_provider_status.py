"""OpenAI status for /api/health: recorded outcomes plus a rate-limited probe."""

from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pytest
from openai import APIConnectionError, BadRequestError, InternalServerError, RateLimitError

from src.observability import provider_status as ps


class FakeRedis:
    def __init__(self):
        self.hashes, self.keys = {}, {}

    def hset(self, key, mapping):
        self.hashes.setdefault(key, {}).update({k.encode(): v.encode() for k, v in mapping.items()})

    def hgetall(self, key):
        return dict(self.hashes.get(key, {}))

    def set(self, key, value, nx=False, ex=None):
        if nx and key in self.keys:
            return None
        self.keys[key] = value
        return True


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    monkeypatch.setattr(ps, "_local_status", None)
    monkeypatch.setattr(ps, "_last_success_write", 0.0)


@pytest.fixture
def store():
    return SimpleNamespace(client=FakeRedis())


def _status_error(cls, status, code):
    request = httpx.Request("POST", "https://api.openai.com/v1/embeddings")
    response = httpx.Response(status, request=request)
    return cls("refused", response=response, body={"code": code} if code else None)


def quota_error():
    return _status_error(RateLimitError, 429, "insufficient_quota")


def test_classify_reports_the_openai_error_code():
    assert ps.classify(quota_error()) == "insufficient_quota"
    assert ps.classify(_status_error(InternalServerError, 503, None)) == "http_503"
    request = httpx.Request("POST", "https://api.openai.com")
    assert ps.classify(APIConnectionError(request=request)) == "connection_error"


def test_classify_ignores_bad_requests_and_non_openai_errors():
    assert ps.classify(_status_error(BadRequestError, 400, "context_length_exceeded")) is None
    assert ps.classify(ValueError("parse error")) is None


def test_classify_finds_an_error_wrapped_by_the_retry_loop():
    try:
        try:
            raise quota_error()
        except Exception as e:
            raise Exception(f"LLM API call failed after 3 attempts: {e}")
    except Exception as wrapped:
        assert ps.classify(wrapped) == "insufficient_quota"


def test_a_recent_real_failure_is_reported_without_probing(store):
    ps.record_failure(store, quota_error())
    probe = pytest.fail  # must not be called
    status = ps.openai_status(store, lambda: probe("probed"))
    assert status["healthy"] is False
    assert status["code"] == "insufficient_quota"


def test_a_recent_real_success_is_reported_without_probing(store):
    ps.record_success(store)
    status = ps.openai_status(store, lambda: pytest.fail("probed"))
    assert status == {"healthy": True, "code": None, "checked_at": status["checked_at"]}


def test_no_recent_outcome_runs_the_probe_once_then_reuses_it(store):
    calls = []

    def probe():
        calls.append(1)
        raise quota_error()

    first = ps.openai_status(store, probe)
    second = ps.openai_status(store, probe)
    assert calls == [1]
    assert first["healthy"] is second["healthy"] is False
    assert second["code"] == "insufficient_quota"


def test_a_stale_outcome_triggers_a_probe(store):
    ps.record_success(store)
    with patch.object(ps, "_wall", return_value=ps._wall() + ps.FRESH_SECONDS + 1):
        status = ps.openai_status(store, lambda: (_ for _ in ()).throw(quota_error()))
    assert status["healthy"] is False


def test_only_one_probe_runs_while_the_lock_is_held(store):
    store.client.set(ps._LOCK_KEY, "1", nx=True)  # another instance is probing
    status = ps.openai_status(store, lambda: pytest.fail("probed"))
    assert status == {"healthy": True, "code": None, "checked_at": None}  # unknown


def test_a_success_after_a_failure_is_written_immediately(store):
    ps.record_success(store)
    ps.record_failure(store, quota_error())
    ps.record_success(store)  # within the throttle window, but state changed
    assert ps.openai_status(store, lambda: None)["healthy"] is True


def test_without_redis_the_status_is_cached_in_process():
    store = SimpleNamespace(client=None)
    calls = []
    ps.openai_status(store, lambda: calls.append(1))
    ps.openai_status(store, lambda: calls.append(1))
    assert calls == [1]


def test_only_the_error_code_is_stored_never_the_message(store):
    err = _status_error(RateLimitError, 429, "insufficient_quota")
    err.message = "quota exceeded for question: my tumour"
    ps.record_failure(store, err)
    stored = b" ".join(store.client.hgetall(ps._KEY).values())
    assert b"tumour" not in stored


def test_the_embedding_client_records_its_outcome(store):
    from src.caching.stats_store import StatsStore
    from src.embeddings.embedding_generator import EmbeddingGenerator

    gen = EmbeddingGenerator(api_key="test", stats_store=StatsStore(store.client))
    gen.max_retries = 1
    with patch.object(gen.client.embeddings, "create", side_effect=quota_error()):
        with pytest.raises(Exception):
            gen.embed_text("hello")
    assert ps.openai_status(store, lambda: pytest.fail("probed"))["code"] == "insufficient_quota"
