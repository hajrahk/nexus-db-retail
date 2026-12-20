"""High-level cache manager with statistics, timing, and invalidation."""

from __future__ import annotations

import time
from typing import Any, Callable

from nexus_db.caching.config import CacheConfig
from nexus_db.caching.policies import (
    AdaptiveCache,
    BaseCachePolicy,
    LFUCache,
    LRUCache,
    TTLCache,
)
from nexus_db.caching.stats import CacheStats


def _build_policy(cfg: CacheConfig, clock: Callable[[], float] | None = None) -> BaseCachePolicy:
    if cfg.policy == "lru":
        return LRUCache(cfg.max_size, clock=clock)
    if cfg.policy == "lfu":
        return LFUCache(cfg.max_size, clock=clock)
    if cfg.policy == "ttl":
        return TTLCache(cfg.max_size, default_ttl_seconds=cfg.default_ttl_seconds, clock=clock)
    if cfg.policy == "adaptive":
        return AdaptiveCache(
            cfg.max_size,
            default_ttl_seconds=cfg.default_ttl_seconds,
            window_size=cfg.adaptive_window,
            switch_threshold=cfg.adaptive_switch_threshold,
            clock=clock,
        )
    raise ValueError(f"Unsupported cache policy '{cfg.policy}'.")


class CacheManager:
    """Manages cache lookups, inserts, invalidation, and performance stats."""

    def __init__(
        self,
        config: CacheConfig | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.config = config or CacheConfig()
        self._policy = _build_policy(self.config, clock=clock)
        self._stats = CacheStats(active_policy=self._policy_label())

    def _policy_label(self) -> str:
        if isinstance(self._policy, AdaptiveCache):
            return f"adaptive({self._policy.active_subpolicy})"
        return self._policy.policy_name

    def get(self, key: str) -> tuple[Any | None, bool, float]:
        """Look up `key`. Return (value_or_None, hit, elapsed_ms)."""
        if not self.config.enabled:
            self._stats.bypasses += 1
            return None, False, 0.0

        t0 = time.perf_counter()
        value, hit, expired = self._policy.get(key)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 4)

        self._stats.expirations += expired
        self._stats.active_policy = self._policy_label()
        self._stats.current_size = self._policy.size()

        if hit:
            self._stats.hits += 1
            self._stats.total_cache_time_ms += elapsed_ms
        else:
            self._stats.misses += 1
        return value, hit, elapsed_ms

    def put(
        self,
        key: str,
        value: Any,
        tables: tuple[str, ...] = (),
        ttl: float | None = None,
    ) -> None:
        """Store `value` in the cache if caching is enabled."""
        if not self.config.enabled:
            return
        evictions, expirations = self._policy.put(key, value, tables=tables, ttl=ttl)
        self._stats.evictions += evictions
        self._stats.expirations += expirations
        self._stats.current_size = self._policy.size()
        self._stats.active_policy = self._policy_label()

    def record_bypass(self) -> None:
        self._stats.bypasses += 1

    def record_db_time(self, duration_ms: float) -> None:
        self._stats.total_db_time_ms += duration_ms
        self._stats.db_queries_recorded += 1

    def invalidate_key(self, key: str) -> bool:
        removed = self._policy.delete(key)
        if removed:
            self._stats.invalidations += 1
            self._stats.current_size = self._policy.size()
        return removed

    def invalidate_table(self, table_name: str) -> int:
        removed = self._policy.invalidate_table(table_name)
        if removed:
            self._stats.invalidations += removed
            self._stats.current_size = self._policy.size()
        return removed

    def clear(self) -> int:
        removed = self._policy.clear()
        if removed:
            self._stats.invalidations += removed
            self._stats.current_size = 0
        return removed

    @property
    def policy(self) -> BaseCachePolicy:
        return self._policy

    def get_stats(self) -> CacheStats:
        self._stats.current_size = self._policy.size()
        self._stats.active_policy = self._policy_label()
        return self._stats
