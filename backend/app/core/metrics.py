"""Thread-safe in-process operational metrics registry for CargoFlow AI."""

from collections import defaultdict
import threading
from typing import Any


class MetricsRegistry:
    """Tracks operational counters and latencies without storing sensitive payloads."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters: dict[str, int] = defaultdict(int)
        self._latency_totals_ms: dict[str, float] = defaultdict(float)
        self._latency_counts: dict[str, int] = defaultdict(int)

    def increment(self, name: str, amount: int = 1) -> None:
        with self._lock:
            self._counters[name] += amount

    def observe_latency(self, bucket: str, latency_ms: float) -> None:
        with self._lock:
            self._latency_totals_ms[bucket] += max(0.0, latency_ms)
            self._latency_counts[bucket] += 1

    def record_ai_call(
        self,
        *,
        provider: str,
        latency_ms: float,
        token_usage: dict[str, int] | None = None,
        error: bool = False,
        rate_limited: bool = False,
    ) -> None:
        self.increment(f"ai.calls.{provider}")
        self.observe_latency(f"ai.{provider}", latency_ms)
        if error:
            self.increment(f"ai.errors.{provider}")
        if rate_limited:
            self.increment(f"ai.rate_limited.{provider}")
        if token_usage:
            self.increment("ai.tokens.prompt", int(token_usage.get("prompt_tokens") or 0))
            self.increment("ai.tokens.completion", int(token_usage.get("candidates_tokens") or 0))
            self.increment("ai.tokens.total", int(token_usage.get("total_tokens") or 0))

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            avg_latencies = {
                key: round(self._latency_totals_ms[key] / self._latency_counts[key], 2)
                for key in self._latency_totals_ms
                if self._latency_counts[key] > 0
            }
            return {
                "counters": dict(sorted(self._counters.items())),
                "avg_latency_ms": avg_latencies,
            }

    def reset(self) -> None:
        with self._lock:
            self._counters.clear()
            self._latency_totals_ms.clear()
            self._latency_counts.clear()


metrics = MetricsRegistry()
