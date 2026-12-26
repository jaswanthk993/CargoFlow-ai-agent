"""Sliding-window rate limiter abstraction with Redis and local in-memory backends."""

from abc import ABC, abstractmethod
from collections import defaultdict, deque
import threading
import time
from typing import Any
import uuid

import redis

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.core.metrics import metrics

logger = get_logger(__name__)

_REDIS_SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local now_ms = tonumber(ARGV[1])
local window_ms = tonumber(ARGV[2])
local max_requests = tonumber(ARGV[3])
local member = ARGV[4]

redis.call('ZREMRANGEBYSCORE', key, 0, now_ms - window_ms)
local count = redis.call('ZCARD', key)
if count >= max_requests then
  return 0
end
redis.call('ZADD', key, now_ms, member)
redis.call('PEXPIRE', key, window_ms)
return 1
"""


class RateLimiterBackend(ABC):
    """Abstract rate-limiter backend for multi-worker or single-process operation."""

    @abstractmethod
    def check(self, key: str, *, max_requests: int, window_seconds: int = 60) -> None:
        """Raise 429 AppError if caller exceeds max_requests within window_seconds."""

    @abstractmethod
    def clear(self) -> None:
        """Reset rate-limiter buckets (used in isolated test fixtures)."""


class InMemorySlidingWindowRateLimiter(RateLimiterBackend):
    """Thread-safe in-memory sliding-window rate limiter for dev/test environments."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, *, max_requests: int, window_seconds: int = 60) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= max_requests:
                metrics.increment("rate_limit.hits")
                raise AppError(
                    "Too many requests. Please wait before retrying.",
                    status_code=429,
                    code="rate_limit_exceeded",
                )
            bucket.append(now)

    def clear(self) -> None:
        with self._lock:
            self._buckets.clear()


class RedisSlidingWindowRateLimiter(RateLimiterBackend):
    """Multi-worker Redis sliding-window rate limiter using atomic Lua sorted-set operations."""

    def __init__(
        self,
        redis_url: str = "",
        *,
        client: Any | None = None,
        socket_timeout_seconds: float = 2.0,
        key_prefix: str = "cargoflow:rl:",
        fail_closed: bool = True,
        fallback: RateLimiterBackend | None = None,
    ) -> None:
        if client is not None:
            self._client = client
        else:
            self._client = redis.Redis.from_url(
                redis_url,
                socket_connect_timeout=socket_timeout_seconds,
                socket_timeout=socket_timeout_seconds,
                decode_responses=True,
            )
        self._key_prefix = key_prefix
        self._fail_closed = fail_closed
        self._fallback = fallback

    def check(self, key: str, *, max_requests: int, window_seconds: int = 60) -> None:
        namespaced_key = f"{self._key_prefix}{key}"
        now_ms = int(time.time() * 1000)
        window_ms = int(window_seconds * 1000)
        member = f"{now_ms}:{uuid.uuid4().hex}"

        try:
            allowed = self._client.eval(
                _REDIS_SLIDING_WINDOW_LUA,
                1,
                namespaced_key,
                now_ms,
                window_ms,
                max_requests,
                member,
            )
        except Exception as exc:
            metrics.increment("rate_limit.redis_errors")
            logger.error(
                "Redis rate limiter unavailable",
                extra={"extra_fields": {"error_type": type(exc).__name__, "fail_closed": self._fail_closed}},
            )
            if self._fail_closed or self._fallback is None:
                raise AppError(
                    "Authentication rate-limit protection is temporarily unavailable.",
                    status_code=503,
                    code="rate_limiter_unavailable",
                ) from exc
            self._fallback.check(key, max_requests=max_requests, window_seconds=window_seconds)
            return

        if int(allowed) == 0:
            metrics.increment("rate_limit.hits")
            raise AppError(
                "Too many requests. Please wait before retrying.",
                status_code=429,
                code="rate_limit_exceeded",
            )

    def clear(self) -> None:
        try:
            cursor = 0
            while True:
                cursor, keys = self._client.scan(cursor=cursor, match=f"{self._key_prefix}*", count=100)
                if keys:
                    self._client.delete(*keys)
                if cursor == 0:
                    break
        except Exception:
            if self._fallback is not None:
                self._fallback.clear()


class ConfiguredRateLimiter(RateLimiterBackend):
    """Routes checks to Redis or InMemory backend according to active Settings."""

    def __init__(self) -> None:
        self._memory = InMemorySlidingWindowRateLimiter()
        self._redis_lock = threading.Lock()
        self._redis_url_cached: str | None = None
        self._redis_limiter: RedisSlidingWindowRateLimiter | None = None

    def _get_backend(self) -> RateLimiterBackend:
        settings = get_settings()
        if settings.effective_rate_limit_backend == "redis":
            if not settings.redis_url.strip():
                raise AppError(
                    "REDIS_URL is required when Redis rate limiting is active.",
                    status_code=503,
                    code="rate_limiter_unavailable",
                )
            with self._redis_lock:
                if self._redis_limiter is None or self._redis_url_cached != settings.redis_url:
                    fail_closed = True if settings.app_env == "production" else settings.rate_limit_fail_closed
                    self._redis_limiter = RedisSlidingWindowRateLimiter(
                        redis_url=settings.redis_url,
                        socket_timeout_seconds=settings.redis_socket_timeout_seconds,
                        fail_closed=fail_closed,
                        fallback=None if fail_closed else self._memory,
                    )
                    self._redis_url_cached = settings.redis_url
                return self._redis_limiter
        return self._memory

    def check(self, key: str, *, max_requests: int, window_seconds: int = 60) -> None:
        backend = self._get_backend()
        backend.check(key, max_requests=max_requests, window_seconds=window_seconds)

    def clear(self) -> None:
        self._memory.clear()
        with self._redis_lock:
            limiter = self._redis_limiter
        if limiter is not None:
            limiter.clear()


login_rate_limiter = ConfiguredRateLimiter()
