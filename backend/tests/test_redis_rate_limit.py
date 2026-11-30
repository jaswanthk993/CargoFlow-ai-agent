"""Tests for Redis-backed sliding-window rate limiting, concurrency, expiration, and fail-closed outages."""

from concurrent.futures import ThreadPoolExecutor
import time

import pytest

from app.core.exceptions import AppError
from app.core.metrics import metrics
from app.core.rate_limit import (
    InMemorySlidingWindowRateLimiter,
    RedisSlidingWindowRateLimiter,
)


class _FakeSlidingWindowRedisClient:
    """In-memory mock implementing Redis Lua ZSET sliding-window evaluation."""

    def __init__(self) -> None:
        self._sets: dict[str, list[tuple[int, str]]] = {}
        self.calls = 0

    def eval(self, _script: str, _numkeys: int, key: str, now_ms: int, window_ms: int, max_requests: int, member: str):
        self.calls += 1
        cutoff = int(now_ms) - int(window_ms)
        entries = [(ts, m) for ts, m in self._sets.get(key, []) if ts > cutoff]
        if len(entries) >= int(max_requests):
            self._sets[key] = entries
            return 0
        entries.append((int(now_ms), member))
        self._sets[key] = entries
        return 1

    def scan(self, cursor: int = 0, match: str = "*", count: int = 100):
        del cursor, count
        prefix = match.rstrip("*")
        return 0, [k for k in self._sets if k.startswith(prefix)]

    def delete(self, *keys: str) -> None:
        for k in keys:
            self._sets.pop(k, None)


class _BrokenRedisClient:
    def eval(self, *args, **kwargs):
        raise ConnectionError("Redis connection refused")

    def scan(self, *args, **kwargs):
        raise ConnectionError("Redis connection refused")


def test_redis_rate_limiter_enforces_limit_and_window_expiration(monkeypatch) -> None:
    metrics.reset()
    fake_now = [1000.0]
    monkeypatch.setattr("app.core.rate_limit.time.time", lambda: fake_now[0])

    fake_redis = _FakeSlidingWindowRedisClient()
    limiter = RedisSlidingWindowRateLimiter(client=fake_redis, fail_closed=True)

    limiter.check("login:ip:1.2.3.4", max_requests=2, window_seconds=10)
    limiter.check("login:ip:1.2.3.4", max_requests=2, window_seconds=10)
    with pytest.raises(AppError) as exc:
        limiter.check("login:ip:1.2.3.4", max_requests=2, window_seconds=10)
    assert exc.value.status_code == 429
    assert metrics.snapshot()["counters"]["rate_limit.hits"] == 1

    # Advance clock past 10-second sliding window
    fake_now[0] += 11.0
    limiter.check("login:ip:1.2.3.4", max_requests=2, window_seconds=10)
    limiter.clear()


def test_in_memory_rate_limiter_concurrent_threads() -> None:
    limiter = InMemorySlidingWindowRateLimiter()
    allowed = 0
    rejected = 0

    def _hit(_i: int) -> bool:
        try:
            limiter.check("login:ip:concurrent", max_requests=5, window_seconds=60)
            return True
        except AppError as exc:
            assert exc.status_code == 429
            return False

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(_hit, range(12)))
    allowed = sum(1 for r in results if r)
    rejected = sum(1 for r in results if not r)
    assert allowed == 5
    assert rejected == 7


def test_redis_outage_fails_closed_by_default_and_supports_dev_fallback() -> None:
    metrics.reset()
    broken = _BrokenRedisClient()
    strict_limiter = RedisSlidingWindowRateLimiter(client=broken, fail_closed=True)
    with pytest.raises(AppError) as exc:
        strict_limiter.check("login:ip:10.0.0.1", max_requests=5)
    assert exc.value.status_code == 503
    assert exc.value.code == "rate_limiter_unavailable"
    assert metrics.snapshot()["counters"]["rate_limit.redis_errors"] == 1

    dev_fallback = InMemorySlidingWindowRateLimiter()
    lenient_limiter = RedisSlidingWindowRateLimiter(
        client=broken,
        fail_closed=False,
        fallback=dev_fallback,
    )
    lenient_limiter.check("login:ip:10.0.0.1", max_requests=1)
    with pytest.raises(AppError) as exc2:
        lenient_limiter.check("login:ip:10.0.0.1", max_requests=1)
    assert exc2.value.status_code == 429
